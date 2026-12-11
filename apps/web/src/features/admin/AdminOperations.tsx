import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { getReferences } from "../spiritual/api";
import { passageLabel } from "../spiritual/references";
import type { Scripture } from "../spiritual/references";
import PilotInvitations from "../security/PilotInvitations";
import { AccountLink, ReportLink, VerificationLink } from "./AdminResources";
import { adminRequest, send } from "./api";
import type { Audit, Page, Search } from "./api";
import { AuditTrail, errorMessage, Load, Paging, panelUrl, states, Table, useAdminQuery } from "./AdminControls";

type Roles = { roles: Record<string, string[]>; assignments: { id: string; role: string; username: string | null }[] };
const loadRoles = (signal: AbortSignal) => adminRequest<Roles>("roles", { signal });
const permissionNames: Record<string, string> = {
  metrics: "Métricas", accounts: "Cuentas", "accounts.email": "Correos de cuentas", "accounts.manage": "Gestión de cuentas",
  "accounts.discipline": "Medidas disciplinarias limitadas", verification: "Vinculaciones", reports: "Reportes",
  "reports.sensitive": "Reportes sensibles", catalog: "Directorio de sectores", "content.edit": "Programación espiritual pública",
};
const alertLabels: Record<string, { label: string; path: string }> = {
  verification_reply: { label: "Respuestas de vinculación recibidas", path: "verificaciones" },
  verification_pending: { label: "Solicitudes de vinculación sin revisar", path: "verificaciones" },
  report_priority: { label: "Reportes prioritarios abiertos", path: "reportes" },
  report_assigned: { label: "Reportes a tu cargo", path: "reportes" },
};

export function Roles() {
  const result = useAdminQuery("roles", loadRoles);
  const [accountId, setAccountId] = useState("");
  const [role, setRole] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (busy || !window.confirm("¿Confirmás el cambio de acceso para esta cuenta?")) return;
    setBusy(true);
    setError("");
    try {
      await adminRequest(`roles/${accountId.trim()}`, send("PUT", { role: role || null, reason: form.get("reason") }));
      setAccountId("");
      setRole("");
      result.reload();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  return <Load result={result}>{(data) => <>
    <section className="admin-card"><h2>Equipo interno</h2>
      <Table headings={["Cuenta", "Rol", "Acción"]} rows={data.assignments.map((entry) => ({ key: entry.id, cells: [
        <a href={panelUrl(`usuarios/${entry.id}`)}>{entry.username ? `@${entry.username}` : entry.id}</a>, states[entry.role],
        <button type="button" className="feed-action" onClick={() => { setAccountId(entry.id); setRole(entry.role); }}>Preparar cambio</button>,
      ] }))} />
    </section>
    <form className="admin-card admin-form" onSubmit={submit}>
      <h2>Asignar o revocar acceso</h2>
      <label>ID de cuenta <input required value={accountId} onChange={(event) => setAccountId(event.target.value)}
        placeholder="Copiá el identificador desde Usuarios" pattern="[a-fA-F0-9\-]{36}" /></label>
      <label>Rol <select value={role} onChange={(event) => setRole(event.target.value)}>
        <option value="">Sin acceso al panel</option>
        {Object.keys(data.roles).map((value) => <option key={value} value={value}>{states[value]}</option>)}
      </select></label>
      <label>Motivo <textarea name="reason" required maxLength={500} rows={3} /></label>
      {error && <p className="feedback error" role="alert">{error}</p>}
      <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar asignación"}</button>
    </form>
    <section className="admin-card"><h2>Permisos por rol</h2>
      <Table headings={["Rol", "Permisos"]} rows={Object.entries(data.roles).map(([name, permissions]) => ({ key: name, cells: [
        states[name], permissions.map((value) => permissionNames[value] ?? value).join(" · "),
      ] }))} />
    </section>
  </>}</Load>;
}

export function AuditLog() {
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => adminRequest<Page<Audit>>(`audit?offset=${offset}`, { signal }), [offset]);
  const result = useAdminQuery("audit", load);
  return <Load result={result}>{(page) => <>
    <AuditTrail rows={page.items} global />
    <Paging offset={offset} next={page.next_offset} change={setOffset} />
  </>}</Load>;
}

const loadAlerts = (signal: AbortSignal) => adminRequest<{ kind: string; count: number }[]>("alerts", { signal });
export function Alerts() {
  const result = useAdminQuery("alerts", loadAlerts);
  return <Load result={result}>{(items) => <section className="admin-card">
    <div className="admin-section-heading"><h2>Pendientes operativos</h2>
      <button type="button" className="feed-action" onClick={result.reload}>Actualizar</button></div>
    {items.length ? <ul className="admin-event-list">{items.map((item) => {
      const notice = alertLabels[item.kind];
      return notice && <li key={item.kind}><a href={panelUrl(notice.path)}>{notice.label}</a><strong>{item.count}</strong></li>;
    })}</ul> : <p>No hay avisos para tus permisos.</p>}
  </section>}</Load>;
}

type Status = { postgres: boolean; redis: boolean; registration_invite_only: boolean };
const loadOperations = (signal: AbortSignal) => adminRequest<Status>("operations", { signal });
export function Operations() {
  const result = useAdminQuery("operations", loadOperations);
  return <Load result={result}>{(status) => <>
    <section className="admin-card">
      <div className="admin-section-heading"><h2>Estado de servicios</h2>
        <button className="feed-action" onClick={result.reload}>Comprobar de nuevo</button></div>
      <Table headings={["Servicio", "Estado"]} rows={[
        { key: "database", cells: ["PostgreSQL", status.postgres ? "Disponible" : "Sin respuesta"] },
        { key: "cache", cells: ["Redis", status.redis ? "Disponible" : "Sin respuesta"] },
        { key: "registration", cells: ["Registro", status.registration_invite_only ? "Por invitación" : "Abierto"] },
      ]} />
    </section>
    {status.registration_invite_only && <PilotInvitations />}
  </>}</Load>;
}

export function SearchResults({ q, leaving, onOpenPost }: {
  q: string; leaving: boolean; onOpenPost: (id: string) => void;
}) {
  const load = useCallback((signal: AbortSignal) => adminRequest<Search>("search", { ...send("POST", { q }), signal }), [q]);
  const result = useAdminQuery(q, load);
  const categories = [
    ["accounts", "Usuarios"], ["verifications", "Vinculaciones"], ["reports", "Reportes"], ["groups", "Sectores"], ["posts", "Publicaciones"],
  ] as const;
  if (!q) return <p className="admin-empty">Ingresá al menos dos caracteres en el buscador.</p>;
  return <Load result={result}>{(found) => <>
    {categories.map(([key, label]) => found[key]?.length ? <section className="admin-card" key={key}>
      <h2>{label}</h2>
      <ul className="admin-event-list">{found[key]?.map((entry) => <li key={entry.id}>{("status" in entry)
        ? <AccountLink entry={entry} /> : ("requested_at" in entry) ? <VerificationLink entry={entry} />
        : ("target_kind" in entry) ? <ReportLink entry={entry} />
        : ("snippet" in entry) ? <button className="text-button admin-open-post" type="button" disabled={leaving}
          onClick={() => onOpenPost(entry.id)}>{entry.snippet}</button>
        : <span>{entry.name} · {entry.unit_name}</span>}</li>)}</ul>
    </section> : null)}
    {!categories.some(([key]) => found[key]?.length) && <p className="admin-empty">No hay coincidencias para tus permisos.</p>}
  </>}</Load>;
}


const loadSchedule = (signal: AbortSignal) => Promise.all([
  adminRequest<{ day: string; scripture: Scripture }[]>("daily", { signal }), getReferences(signal),
]);

export function PublicContent() {
  const result = useAdminQuery("daily-schedule", loadSchedule);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    if (busy || !window.confirm("¿Confirmás la programación de esta escritura?")) return;
    setBusy(true);
    setError("");
    try {
      await adminRequest(`daily/${fields.get("day")}`, send("PUT", {
        reference_id: Number(fields.get("reference_id")), reason: fields.get("reason"),
      }));
      result.reload();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  return <Load result={result}>{([days, references]) => <>
    <form className="admin-card admin-form" onSubmit={submit}>
      <h2>Programar escritura del día</h2>
      <label>Fecha en Buenos Aires <input type="date" name="day" required /></label>
      <label>Pasaje <select name="reference_id" required defaultValue="">
        <option value="">Elegí una referencia del catálogo</option>
        {references.map((ref) => <option key={ref.id} value={ref.id}>{passageLabel(ref)}</option>)}
      </select></label>
      <label>Motivo <textarea name="reason" rows={3} maxLength={500} required /></label>
      {error && <p className="feedback error" role="alert">{error}</p>}
      <button className="primary-button" disabled={busy || !references.length}>{busy ? "Guardando…" : "Programar"}</button>
    </form>
    <section className="admin-card"><h2>Programación guardada</h2>
      <Table headings={["Fecha", "Pasaje"]} rows={days.map((entry) => ({
        key: entry.day, cells: [entry.day, passageLabel(entry.scripture)],
      }))} />
    </section>
  </>}</Load>;
}
