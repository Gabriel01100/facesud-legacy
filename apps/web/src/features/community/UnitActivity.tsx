import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import ReportControl from "../moderation/ReportControl";
import CommunityFeed from "../social/CommunityFeed";
import SectorClasses from "./SectorClasses";
import EventCalendar from "../events/EventCalendar";
import { addSector, getSectors } from "./api";
import type { Sector } from "./api";

export default function UnitActivity({ unitId, mode, reviewer, initialSector, onEventPreferencesChange }: {
  unitId: string; mode: "feed" | "events" | "classes"; reviewer: boolean; initialSector?: string;
  onEventPreferencesChange: () => void;
}) {
  const [sectors, setSectors] = useState<Sector[]>();
  const [activeId, setActiveId] = useState(initialSector ?? "");
  const [loadError, setLoadError] = useState("");
  const [revision, setRevision] = useState(0);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = sectors?.find((sector) => sector.id === activeId);

  useEffect(() => {
    const controller = new AbortController();
    void getSectors(unitId, controller.signal).then((result) => {
      if (!controller.signal.aborted) setSectors(result);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setLoadError(cause instanceof Error ? cause.message : "No se pudieron cargar los sectores.");
    });
    return () => controller.abort();
  }, [unitId, revision]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const sector = await addSector(unitId, { name: String(form.get("name")), description: String(form.get("description")) });
      setSectors((items) => [...(items ?? []), sector].sort((a, b) => a.name.localeCompare(b.name, "es")));
      setActiveId(sector.id);
      setOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo crear el sector.");
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="unit-spaces spiritual-picker">
      <label htmlFor="community-sector">Espacio de la comunidad</label>
      <select id="community-sector" value={active?.id ?? ""} onChange={(event) => setActiveId(event.target.value)}>
        <option value="">Comunidad general</option>
        {sectors?.map((sector) => <option key={sector.id} value={sector.id}>{sector.name}</option>)}
      </select>
      {active && <ReportControl key={active.id} kind="sector" id={active.id} />}
      {active?.description && <p className="workspace-panel-copy">{active.description}</p>}
      {!sectors && !loadError && <p className="workspace-panel-copy" role="status">Cargando sectores…</p>}
      {loadError && <>
        <p className="feedback error" role="alert">{loadError}</p>
        <button className="feed-action" onClick={() => { setLoadError(""); setRevision(revision + 1); }}>Reintentar</button>
      </>}
      {sectors && activeId && !active && <>
        <p className="workspace-panel-copy">El sector seleccionado no está disponible.</p>
        <button className="feed-action" onClick={() => setActiveId("")}>Ir a Comunidad general</button>
      </>}
      {reviewer && sectors && <button className="feed-action" aria-expanded={open} disabled={busy}
        onClick={() => { setOpen(!open); setError(""); }}>{open ? "Cerrar formulario" : "Crear sector"}</button>}
      {reviewer && open && <form className="profile-form spiritual-form" onSubmit={create}>
        <label htmlFor="new-sector-name">Nombre del sector</label>
        <input id="new-sector-name" name="name" minLength={2} maxLength={80} required disabled={busy} />
        <label htmlFor="new-sector-description">Descripción (opcional)</label>
        <textarea id="new-sector-description" name="description" maxLength={300} disabled={busy} />
        {error && <p className="feedback error" role="alert">{error}</p>}
        <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar sector"}</button>
      </form>}
    </div>
    {(!activeId || active) && (mode === "feed" ?
      <CommunityFeed key={active?.id ?? "general"} unitId={unitId} sectorId={active?.id} sectorName={active?.name} /> :
      mode === "classes" ? (active
        ? <SectorClasses key={active.id} unitId={unitId} sectorId={active.id} sectorName={active.name} reviewer={reviewer} />
        : <p className="class-empty">Elegí un sector para ver los temas de clase.</p>) :
      <EventCalendar key={active?.id ?? "general"} unitId={unitId} sectorId={active?.id}
        canCreate={reviewer || active !== undefined} onPreferencesChange={onEventPreferencesChange} />)}
  </>;
}
