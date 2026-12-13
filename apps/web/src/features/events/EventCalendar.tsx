import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { createEvent, formatEventTime, getEvents, saveEventResponse } from "./api";
import type { CommunityEvent, EventPreference, EventResult } from "./api";
import { useUpcomingEvents } from "./useUpcomingEvents";

function EventCreation({ unitId, sectorId, onCreate }: { unitId: string; sectorId?: string; onCreate: (event: CommunityEvent) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const start = new Date(String(data.get("starts_at")));
    if (!Number.isFinite(start.getTime()) || start.getTime() <= Date.now()) {
      setError("Elegí una fecha de inicio futura.");
      return;
    }

    setError("");
    setBusy(true);
    try {
      const created = await createEvent(unitId, {
        sector_id: sectorId,
        title: String(data.get("title")),
        event_type: String(data.get("event_type")),
        presiding_authority: String(data.get("presiding_authority")),
        starts_at: start.toISOString(),
      });
      onCreate(created);
      setOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo crear la actividad.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="feed-action" type="button" aria-expanded={open} aria-controls="new-event"
        disabled={busy} onClick={() => { setOpen(!open); setError(""); }}>
        {open ? "Cerrar formulario" : "Crear actividad"}
      </button>
      <div id="new-event" hidden={!open}>
        {open && (
          <form className="profile-form event-form" onSubmit={submit}>
            <label htmlFor="event-title">Nombre</label>
            <input id="event-title" name="title" maxLength={120} required disabled={busy} />
            <label htmlFor="event-type">Tipo</label>
            <input id="event-type" name="event_type" maxLength={60} required disabled={busy} />
            <label htmlFor="event-start">Fecha y hora de inicio</label>
            <input id="event-start" name="starts_at" type="datetime-local" aria-describedby="event-timezone" required disabled={busy} />
            <small id="event-timezone">Hora local del dispositivo ({Intl.DateTimeFormat().resolvedOptions().timeZone})</small>
            <label htmlFor="event-authority">Autoridad que preside</label>
            <input id="event-authority" name="presiding_authority" maxLength={120} required disabled={busy} />
            {error && <p className="feedback error" role="alert">{error}</p>}
            <button className="primary-button" disabled={busy}>{busy ? "Publicando…" : "Publicar actividad"}</button>
          </form>
        )}
      </div>
    </>
  );
}

function EventCard({ event, onChange }: { event: CommunityEvent; onChange: (id: string, preference: EventResult) => void }) {
  const [pending, setPending] = useState<EventPreference>();
  const [error, setError] = useState("");
  const preference = pending ?? event;

  async function save(next: EventPreference) {
    setError("");
    setPending(next);
    try {
      onChange(event.id, await saveEventResponse(event.id, next));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar tu respuesta.");
    } finally {
      setPending(undefined);
    }
  }

  return (
    <article className="event-card" aria-labelledby={`event-${event.id}`}>
      <time dateTime={event.starts_at}>{formatEventTime(event.starts_at)}</time>
      <h3 id={`event-${event.id}`}>{event.title}</h3>
      <p className="event-meta">{event.event_type} · {event.unit_name}</p>
      <p className="event-meta">Preside {event.presiding_authority}</p>
      <details className="event-attendees">
        <summary>Asistencia compartida ({event.accepted_names.length})</summary>
        {event.accepted_names.length ? <ul>{event.accepted_names.map((name, index) =>
          <li key={index}>{name}</li>)}</ul> : <p>Todavía nadie compartió su asistencia.</p>}
      </details>
      <fieldset disabled={pending !== undefined} className="event-preferences">
        <legend>Tu respuesta</legend>
        <div className="event-rsvp">
          <button className="feed-action" type="button" aria-pressed={event.attendance === "accepted" && event.share_attendance}
            onClick={() => void save({ attendance: "accepted", reminder_enabled: event.reminder_enabled, share_attendance: true })}>Aceptar y compartir</button>
          <button className="feed-action" type="button" aria-pressed={event.attendance === "declined"}
            onClick={() => void save({ attendance: "declined", reminder_enabled: event.reminder_enabled, share_attendance: false })}>Declinar</button>
        </div>
        <small>Al compartir, tu nombre aparece para quienes pueden ver esta actividad.</small>
        <button className="text-button" type="button"
          disabled={event.attendance === "accepted" && !event.share_attendance}
          onClick={() => void save({
            attendance: "accepted", reminder_enabled: event.reminder_enabled, share_attendance: false,
          })}>{event.attendance === "accepted" && !event.share_attendance ? "Aceptaste en privado"
              : event.share_attendance ? "Ocultar mi asistencia" : "Aceptar en privado"}</button>
        <label className="event-reminder-option">
          <input type="checkbox" checked={preference.reminder_enabled}
            onChange={(change) => void save({ attendance: event.attendance, reminder_enabled: change.target.checked, share_attendance: event.share_attendance })} />
          Recibir recordatorio en nexud
        </label>
      </fieldset>
      {error && <p className="feedback error" role="alert">{error}</p>}
    </article>
  );
}

export default function EventCalendar({ unitId, sectorId, canCreate, onPreferencesChange }: {
  unitId: string; sectorId?: string; canCreate: boolean; onPreferencesChange: () => void;
}) {
  const [events, setEvents] = useState<CommunityEvent[]>();
  const upcoming = useUpcomingEvents(events);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void getEvents(unitId, controller.signal, sectorId).then((items) => {
      if (!controller.signal.aborted) setEvents(items);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo cargar la agenda.");
    });
    return () => controller.abort();
  }, [unitId, sectorId, attempt]);

  return (
    <section className="workspace-panel event-calendar" aria-labelledby="calendar-title">
      <h2 id="calendar-title">Próximas actividades</h2>
      {canCreate && events && <EventCreation unitId={unitId} sectorId={sectorId} onCreate={(event) => {
        setEvents((current) => [...(current ?? []), event].sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at)));
        setNotice("Actividad publicada.");
      }} />}
      {notice && <p className="feedback success" role="status">{notice}</p>}
      {error ? (
        <>
          <p className="feedback error" role="alert">{error}</p>
          <button className="feed-action" type="button" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Reintentar</button>
        </>
      ) : !events ? <p className="workspace-panel-copy" role="status">Cargando actividades…</p>
        : upcoming.length === 0 ? <p className="workspace-panel-copy">No hay próximas actividades en esta comunidad.</p>
        : <div className="event-list">{upcoming.map((event) => <EventCard key={event.id} event={event} onChange={(id, preference) => {
          setEvents((current) => current?.map((item) => item.id === id ? { ...item, ...preference } : item));
          onPreferencesChange();
        }} />)}</div>}
    </section>
  );
}
