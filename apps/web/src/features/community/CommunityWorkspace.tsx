import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import UnitActivity from "./UnitActivity";
import UnitEditor from "./UnitEditor";
import CommunitySettings from "./CommunitySettings";
import CommunityDirectory from "./CommunityDirectory";
import { unitLabel } from "./api";
import type { Unit } from "./api";
import { authenticatedFetch, apiUrl } from "../../api/client";

type Membership = { id: string; unit: Unit; status: "pending" | "approved" | "rejected" | "revoked"; requested_at: string; reviewed_at: string | null; review_stage: string | null; follow_up: string | null; provisional: boolean };
type ReviewItem = { id: string; unit: Unit; status: "pending"; requested_at: string; account_reference: string };

const statusLabel: Record<Membership["status"], string> = {
  pending: "Pendiente de revisión", approved: "Vinculación aprobada", rejected: "Solicitud rechazada", revoked: "Vinculación revocada",
};

async function readError(response: Response): Promise<string> {
  const body = await response.json().catch(() => null) as { detail?: string } | null;
  return body?.detail ?? "No se pudo completar la operación.";
}

export default function CommunityWorkspace({ initialUnit, initialSector, showEvents, showMemberships, initialMembershipUnit, showAdministration, onEventPreferencesChange, onActivityChanged }: {
  initialUnit?: string; initialSector?: string; showEvents: boolean; showMemberships: boolean; initialMembershipUnit?: string;
  showAdministration: boolean; onEventPreferencesChange: () => void; onActivityChanged: () => void;
}) {
  const [section, setSection] = useState<"feed" | "events" | "classes" | "memberships" | "directory" | "settings" | "admin">(showAdministration ? "admin" : showMemberships ? "memberships" : showEvents ? "events" : "feed");
  const [units, setUnits] = useState<Unit[]>([]);
  const [accessibleUnits, setAccessibleUnits] = useState<Unit[]>();
  const [feedUnit, setFeedUnit] = useState(initialUnit ?? "");
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [selectedUnit, setSelectedUnit] = useState(initialMembershipUnit ?? "");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [reviewerMode, setReviewerMode] = useState(false);
  const [unitName, setUnitName] = useState("");
  const [unitType, setUnitType] = useState<Unit["unit_type"]>("branch");
  const [parentUnit, setParentUnit] = useState("");
  const [countryCode, setCountryCode] = useState("AR");
  const [locality, setLocality] = useState("");
  const [area, setArea] = useState("");

  const refresh = useCallback(async () => {
    const [unitResponse, membershipResponse, accessibleResponse] = await Promise.all([
      fetch(apiUrl("/api/v1/community/units"), { credentials: "include" }),
      authenticatedFetch(apiUrl("/api/v1/community/membership/me")),
      authenticatedFetch(apiUrl("/api/v1/community/units/me")),
    ]);
    if (!unitResponse.ok || !membershipResponse.ok || !accessibleResponse.ok) throw new Error("No se pudo cargar la información comunitaria.");
    setUnits(await unitResponse.json() as Unit[]);
    const links = await membershipResponse.json() as Membership[];
    const available = await accessibleResponse.json() as Unit[];
    const direct = links.find((item) => item.status === "approved")?.unit.id;
    setMemberships(links);
    setAccessibleUnits(available);
    setFeedUnit((current) => available.some((unit) => unit.id === current) ? current
      : available.find((unit) => unit.id === direct)?.id ?? available[0]?.id ?? "");
  }, []);

  const refreshReviews = useCallback(async () => {
    const response = await authenticatedFetch(apiUrl("/api/v1/community/review/requests"));
    if (response.status === 403) { setReviewerMode(false); setReviews([]); setSection((current) => current === "admin" ? "feed" : current); return; }
    if (!response.ok) throw new Error(await readError(response));
    setReviews(await response.json() as ReviewItem[]);
    setReviewerMode(true);
  }, []);

  useEffect(() => {
    void refresh().catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Error de carga."));
    void authenticatedFetch(apiUrl("/api/v1/community/access"))
      .then(async (response) => {
        if (response.ok && (await response.json() as { can_review: boolean }).can_review === true) {
          await refreshReviews();
        } else {
          setSection((current) => current === "admin" ? "feed" : current);
        }
      })
      .catch(() => {
        setReviewerMode(false);
        setSection((current) => current === "admin" ? "feed" : current);
      });
  }, [refresh, refreshReviews]);

  async function perform(action: () => Promise<Response>, success: string | ((response: Response) => Promise<string>)) {
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await action();
      if (!response.ok) throw new Error(await readError(response));
      setNotice(typeof success === "function" ? await success(response) : success);
      await refresh();
      if (reviewerMode) await refreshReviews();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ocurrió un error inesperado.");
    } finally { setBusy(false); }
  }

  function replyToRequest(event: FormEvent<HTMLFormElement>, id: string) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void perform(() => authenticatedFetch(apiUrl(`/api/v1/community/membership-requests/${id}/reply`), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: form.get("message") }),
    }), "Respuesta enviada para revisión.");
  }

  function requestLink() {
    if (!selectedUnit) return;
    void perform(() => authenticatedFetch(apiUrl("/api/v1/community/membership-requests"), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ unit_id: selectedUnit }),
    }), "Solicitud enviada. Quedará pendiente hasta que un responsable la revise.");
  }

  function createUnit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform(() => authenticatedFetch(apiUrl("/api/v1/community/units"), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: unitName, unit_type: unitType, country_code: countryCode, parent_id: parentUnit || null, locality: locality || null, administrative_area: area || null }),
    }), async (response) => {
      const unit = await response.json() as Unit;
      setUnitName("");
      setFeedUnit(unit.id);
      return "Unidad creada. Tu vinculación aprobada ya está disponible en Publicaciones.";
    });
  }

  function decide(id: string, decision: "approved" | "rejected") {
    void perform(() => authenticatedFetch(apiUrl(`/api/v1/community/review/requests/${id}`), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    }), decision === "approved" ? "Vinculación aprobada administrativamente." : "Solicitud rechazada.");
  }

  function leave(unit: Unit) {
    if (!window.confirm(`¿Querés dejar ${unit.name}? Para recuperar tu vinculación directa vas a tener que solicitarla de nuevo.`)) return;
    void perform(() => authenticatedFetch(apiUrl(`/api/v1/community/units/${unit.id}/membership`), {
      method: "DELETE",
    }), async () => {
      onActivityChanged();
      onEventPreferencesChange();
      return `Dejaste ${unit.name}.`;
    });
  }

  const settingsUnit = accessibleUnits?.find((unit) => unit.id === feedUnit);
  const selectedUnitAvailable = units.some((unit) => unit.id === selectedUnit);
  return (
    <>
      <nav className="community-sections" aria-label="Secciones de Comunidad">
        <button className="feed-action" type="button" aria-pressed={section === "feed"} onClick={() => setSection("feed")}>Publicaciones</button>
        <button className="feed-action" type="button" aria-pressed={section === "events"} onClick={() => setSection("events")}>Actividades</button>
        <button className="feed-action" type="button" aria-pressed={section === "classes"} onClick={() => setSection("classes")}>Temas de clase</button>
        <button className="feed-action" type="button" aria-pressed={section === "memberships"} onClick={() => setSection("memberships")}>Mis vinculaciones</button>
        <button className="feed-action" type="button" aria-pressed={section === "directory"} onClick={() => setSection("directory")}>Ver miembros</button>
        <button className="feed-action" type="button" aria-pressed={section === "settings"}
          onClick={() => setSection("settings")}>Configuración</button>
        {reviewerMode && <button className="feed-action" type="button" aria-pressed={section === "admin"} onClick={() => setSection("admin")}>Administración</button>}
      </nav>
      {error && <div className="feedback error" role="alert">{error}</div>}
      {notice && <div className="feedback success" role="status">{notice}</div>}
      {(section === "feed" || section === "events" || section === "classes") && (!accessibleUnits ? (!error && <p className="workspace-panel-copy" role="status">Cargando comunidades…</p>)
        : accessibleUnits.some((unit) => unit.id === feedUnit) ? (
        <section className="community-feed-picker" aria-label="Comunidad seleccionada">
          <label htmlFor="community-feed-unit">Elegí qué comunidad querés ver</label>
          <select id="community-feed-unit" value={feedUnit} onChange={(event) => setFeedUnit(event.target.value)}>
            {accessibleUnits.map((unit) => <option key={unit.id} value={unit.id}>{unitLabel[unit.unit_type]} · {unit.name}</option>)}
          </select>
          <UnitActivity key={feedUnit} unitId={feedUnit} mode={section} reviewer={reviewerMode}
            initialSector={feedUnit === initialUnit ? initialSector : undefined} onEventPreferencesChange={onEventPreferencesChange} />
        </section>
      ) : (
        <p className="feed-state">Para acceder a esta sección, solicitá una vinculación en <button className="feed-action" type="button" onClick={() => setSection("memberships")}>Mis vinculaciones</button>.</p>
      ))}
      {section === "settings" && <section className="workspace-panel community-workspace" aria-labelledby="community-settings-title">
        <h2 id="community-settings-title">Configuración de comunidad</h2>
        {!accessibleUnits ? (!error && <p role="status">Cargando comunidades…</p>) : settingsUnit ? <>
          <div className="community-feed-picker">
            <label htmlFor="community-settings-unit">Comunidad</label>
            <select id="community-settings-unit" value={settingsUnit.id} disabled={busy}
              onChange={(event) => setFeedUnit(event.currentTarget.value)}>
              {accessibleUnits.map((unit) => <option key={unit.id} value={unit.id}>{unitLabel[unit.unit_type]} · {unit.name}</option>)}
            </select>
          </div>
          <CommunitySettings key={settingsUnit.id} unit={settingsUnit} leaving={busy}
            canLeave={memberships.some((item) => item.status === "approved" && item.unit.id === settingsUnit.id)}
            onLeave={() => leave(settingsUnit)} onActivityChanged={onActivityChanged} />
        </> : <p>Todavía no tenés comunidades para configurar.</p>}
      </section>}
      {section === "directory" && <CommunityDirectory units={units} defaultId={feedUnit} />}
      {section === "memberships" && (
        <section className="workspace-panel community-workspace" aria-labelledby="community-title">
          <h2 id="community-title">Tu vinculación comunitaria</h2>
          <p className="workspace-panel-copy">Elegí la unidad a la que pertenecés para solicitar una vinculación en nexud. La revisión administrativa no verifica la membresía institucional.</p>

          <div className="community-request">
            <label htmlFor="community-unit">Unidad comunitaria</label>
            <select id="community-unit" value={selectedUnitAvailable ? selectedUnit : ""} onChange={(event) => setSelectedUnit(event.target.value)}>
              <option value="">Seleccioná una rama, barrio o estaca</option>
              {units.map((unit) => <option key={unit.id} value={unit.id}>{unitLabel[unit.unit_type]} · {unit.name}{unit.locality ? ` — ${unit.locality}` : ""}</option>)}
            </select>
            <button className="primary-button" type="button" onClick={requestLink} disabled={busy || !selectedUnitAvailable || memberships.some((item) => item.unit.id === selectedUnit && (item.status === "pending" || item.status === "approved"))}>Solicitar vinculación</button>
          </div>

          <div className="community-memberships">
            <h3>Estado de tus solicitudes</h3>
            {memberships.length === 0 ? <p className="workspace-panel-copy">Todavía no tenés solicitudes de vinculación.</p> : memberships.map((item) => (
              <article className="community-membership-item" key={item.id}>
                <div><strong>{unitLabel[item.unit.unit_type]} · {item.unit.name}</strong><span>{item.review_stage === "needs_info" ? "Se necesita información adicional" : item.review_stage === "in_review" ? "En revisión" : statusLabel[item.status]}</span></div>
                {item.follow_up && <p>{item.follow_up}</p>}
                {item.review_stage === "needs_info" && <form className="profile-form" onSubmit={(event) => replyToRequest(event, item.id)}>
                  <label htmlFor={`membership-reply-${item.id}`}>Respuesta para el equipo de vinculación</label>
                  <textarea id={`membership-reply-${item.id}`} name="message" required rows={3} maxLength={500}
                    placeholder="Evitá incluir documentos o números de miembro" />
                  <button className="feed-action" disabled={busy}>Enviar respuesta</button>
                </form>}
                <small>{new Date(item.requested_at).toLocaleDateString("es-AR")}</small>
              </article>
            ))}
          </div>

          <p className="community-disclaimer">La vinculación aprobada habilita la participación en nexud y tiene carácter provisional.</p>
        </section>
      )}
      {section === "admin" && reviewerMode && (
        <section className="workspace-panel community-workspace" aria-labelledby="community-admin-title">
          <h2 id="community-admin-title">Administración de Comunidad</h2>
          <div className="community-review">
            <h3>Solicitudes para revisar</h3>
            {reviews.length === 0 ? <p className="workspace-panel-copy">No hay solicitudes pendientes.</p> : reviews.map((item) => (
              <article className="community-review-item" key={item.id}>
                <div><strong>{item.account_reference}</strong><span>{unitLabel[item.unit.unit_type]} · {item.unit.name}</span></div>
                <div className="community-review-actions">
                  <button type="button" className="primary-button" disabled={busy} onClick={() => decide(item.id, "approved")}>Aprobar</button>
                  <button type="button" className="text-button" disabled={busy} onClick={() => decide(item.id, "rejected")}>Rechazar</button>
                </div>
              </article>
            ))}
          </div>

          <UnitEditor units={units} onSaved={(updated) => {
            setUnits((current) => current.map((item) => item.id === updated.id ? updated : item));
            setAccessibleUnits((current) => current?.map((item) => item.id === updated.id ? updated : item));
            setMemberships((current) => current.map((item) => item.unit.id === updated.id ? { ...item, unit: updated } : item));
            setReviews((current) => current.map((item) => item.unit.id === updated.id ? { ...item, unit: updated } : item));
          }} />
          <section className="community-unit-admin" aria-labelledby="unit-admin-title">
            <h3 id="unit-admin-title">Crear unidad</h3>
            <form className="profile-form" onSubmit={createUnit}>
              <label htmlFor="unit-name">Nombre de la unidad</label>
              <input id="unit-name" value={unitName} onChange={(event) => setUnitName(event.target.value)} minLength={2} maxLength={120} required />
              <label htmlFor="unit-type">Tipo</label>
              <select id="unit-type" value={unitType} onChange={(event) => setUnitType(event.target.value as Unit["unit_type"])}>
                <option value="branch">Rama</option><option value="ward">Barrio</option><option value="stake">Estaca</option>
              </select>
              <label htmlFor="unit-parent">Unidad superior (opcional)</label>
              <select id="unit-parent" value={parentUnit} onChange={(event) => setParentUnit(event.target.value)}>
                <option value="">Sin unidad superior</option>
                {units.filter((unit) => unit.country_code === countryCode.toUpperCase()).map((unit) => <option key={unit.id} value={unit.id}>{unitLabel[unit.unit_type]} · {unit.name}</option>)}
              </select>
              <label htmlFor="unit-country">País (código ISO)</label>
              <input id="unit-country" value={countryCode} onChange={(event) => setCountryCode(event.target.value.toUpperCase())} minLength={2} maxLength={2} required />
              <label htmlFor="unit-area">Provincia / área administrativa (opcional)</label>
              <input id="unit-area" value={area} onChange={(event) => setArea(event.target.value)} maxLength={120} />
              <label htmlFor="unit-locality">Localidad (opcional)</label>
              <input id="unit-locality" value={locality} onChange={(event) => setLocality(event.target.value)} maxLength={120} />
              <p className="workspace-panel-copy">Al crear una unidad, quedás vinculado provisionalmente y conservás tus vinculaciones anteriores.</p>
              <button className="primary-button" type="submit" disabled={busy}>Crear unidad</button>
            </form>
          </section>
        </section>
      )}
    </>
  );
}
