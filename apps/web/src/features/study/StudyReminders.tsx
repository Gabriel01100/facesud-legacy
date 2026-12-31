import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { deleteReminder, getDueReminders, getReminders, saveReminder } from "./api";
import type { Reminder, ReminderDraft } from "./api";
import { message, QueryState, studyDate, todayInStudyZone, useStudyQuery } from "./StudyControls";

const frequencies = { once: "Una vez", daily: "A diario", weekly: "Todas las semanas" };

export function ReminderForm({ reminder, onSave, onCancel, onPersist, title }: {
  reminder?: Reminder; onSave: () => void; onCancel: () => void;
  onPersist?: (draft: ReminderDraft) => Promise<unknown>; title?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const draft: ReminderDraft = {
      title: String(fields.get("title")).trim(), start_date: String(fields.get("date")), at_time: String(fields.get("time")),
      frequency: fields.get("frequency") as ReminderDraft["frequency"], enabled: fields.has("enabled"),
    };
    if (!draft.title) { setError("Ingresá un título para el recordatorio."); return; }
    setBusy(true);
    setError("");
    try { await (onPersist ? onPersist(draft) : saveReminder(draft, reminder?.id)); onSave(); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <form className="profile-form spiritual-form study-form" onSubmit={submit}>
    <h3>{reminder ? "Editar recordatorio" : "Nuevo recordatorio"}</h3>
    <label htmlFor="study-reminder-title">Título</label>
    <input id="study-reminder-title" name="title" placeholder="Ej. Retomar mi lectura" defaultValue={reminder?.title ?? title} maxLength={120} required disabled={busy} />
    <label htmlFor="study-reminder-date">Primera fecha</label>
    <input id="study-reminder-date" name="date" type="date" defaultValue={reminder?.start_date ?? todayInStudyZone()} required disabled={busy} />
    <label htmlFor="study-reminder-time">Hora de Buenos Aires</label>
    <input id="study-reminder-time" name="time" type="time" defaultValue={reminder?.at_time.slice(0, 5)} required disabled={busy} />
    <label htmlFor="study-reminder-frequency">Frecuencia</label>
    <select id="study-reminder-frequency" name="frequency" defaultValue={reminder?.frequency ?? "once"} disabled={busy}>
      {Object.entries(frequencies).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
    <label className="study-check"><input type="checkbox" name="enabled" defaultChecked={reminder?.enabled ?? true} disabled={busy} /> Activado</label>
    {error && <p className="feedback error" role="alert">{error}</p>}
    <div className="spiritual-actions">
      <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar recordatorio"}</button>
      <button className="feed-action" type="button" disabled={busy} onClick={onCancel}>Cancelar</button>
    </div>
  </form>;
}

export default function StudyReminders({ onChange }: { onChange: () => void }) {
  const result = useStudyQuery(getReminders);
  const [editing, setEditing] = useState<Reminder | "new">();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function changed() { setEditing(undefined); result.reload(); onChange(); }
  async function remove(reminder: Reminder) {
    if (!window.confirm("¿Eliminar este recordatorio?")) return;
    setBusy(true);
    setError("");
    try { await deleteReminder(reminder.id); changed(); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <>
    <p className="workspace-panel-copy">Los recordatorios aparecen en nexud durante una hora a partir del horario elegido.</p>
    <div className="spiritual-actions"><button className="feed-action" disabled={!!editing || busy} onClick={() => setEditing("new")}>
      Crear recordatorio
    </button></div>
    {error && <p className="feedback error" role="alert">{error}</p>}
    {editing && <ReminderForm key={editing === "new" ? "new" : editing.id}
      reminder={editing === "new" ? undefined : editing} onSave={changed} onCancel={() => setEditing(undefined)} />}
    <QueryState result={result}>{(reminders) => reminders.length ? <div className="spiritual-list">{reminders.map((reminder) => (
      <article className="spiritual-card study-list-item" key={reminder.id}>
        <h3>{reminder.title}</h3>
        <p>{studyDate(reminder.start_date)} · {reminder.at_time.slice(0, 5)} · {frequencies[reminder.frequency]} · {reminder.enabled ? "Activado" : "Desactivado"}</p>
        <div className="spiritual-actions">
          <button className="feed-action" disabled={busy || !!editing} onClick={() => setEditing(reminder)}>Editar</button>
          <button className="feed-action" disabled={busy || !!editing} onClick={() => void remove(reminder)}>Eliminar</button>
        </div>
      </article>
    ))}</div> : <p className="workspace-panel-copy">Todavía no configuraste recordatorios.</p>}</QueryState>
  </>;
}

export function StudyReminderBanner({ revision }: { revision: number }) {
  const [reminders, setReminders] = useState<Reminder[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    async function refresh() {
      if (document.hidden || pending) return;
      pending = true;
      try {
        const items = await getDueReminders(controller.signal);
        if (!controller.signal.aborted) setReminders(items);
      } catch {
        if (!controller.signal.aborted) setReminders([]);
      } finally { pending = false; }
    }
    void refresh();
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [revision]);
  if (!reminders.length) return null;
  return <aside className="event-reminders" aria-label="Recordatorios de estudio">
    <h2>Recordatorios de estudio</h2>
    <ul>{reminders.map((item) => <li key={item.id}><a href={item.reading_run_id ? `#mi-estudio/lectura/intento/${item.reading_run_id}` : "#mi-estudio/recordatorios"}>{item.title}</a></li>)}</ul>
  </aside>;
}
