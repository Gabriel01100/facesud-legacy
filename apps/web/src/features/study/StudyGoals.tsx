import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { changeGoal, deleteGoal, getGoal, getGoals, pageSize, saveGoal } from "./api";
import type { Goal, GoalAction, GoalDraft } from "./api";
import { message, Pagination, QueryState, studyDate, todayInStudyZone, useStudyQuery } from "./StudyControls";

const states = { active: "Activo", paused: "En pausa", completed: "Completado" };
const frequencies = { none: "Sin frecuencia", daily: "Diaria", weekly: "Semanal" };

function GoalForm({ goal, onSave, onClose }: { goal?: Goal; onSave: (goal: Goal) => void; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const draft: GoalDraft = {
      title: String(fields.get("title")).trim(), description: String(fields.get("description")),
      start_date: String(fields.get("start")), target_date: String(fields.get("end")) || null,
      frequency: fields.get("frequency") as GoalDraft["frequency"], target: Number(fields.get("target")),
    };
    if (!draft.title || (draft.target_date && draft.target_date < draft.start_date)) {
      setError("Ingresá un título y una fecha objetivo posterior o igual al inicio."); return;
    }
    setBusy(true);
    setError("");
    try { onSave(await saveGoal(draft, goal?.id)); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <form className="profile-form spiritual-form study-form" onSubmit={submit}>
    <h3>{goal ? "Editar objetivo" : "Nuevo objetivo"}</h3>
    <label htmlFor="goal-title">Título</label>
    <input id="goal-title" name="title" placeholder="Ej. Leer cinco veces esta semana" maxLength={120} required defaultValue={goal?.title} disabled={busy} />
    <label htmlFor="goal-description">Descripción (opcional)</label>
    <textarea id="goal-description" name="description" maxLength={2000} defaultValue={goal?.description} disabled={busy} />
    <label htmlFor="goal-start">Fecha de inicio</label>
    <input id="goal-start" name="start" type="date" required defaultValue={goal?.start_date ?? todayInStudyZone()} disabled={busy} />
    <label htmlFor="goal-end">Fecha objetivo (opcional)</label>
    <input id="goal-end" name="end" type="date" defaultValue={goal?.target_date ?? ""} disabled={busy} />
    <label htmlFor="goal-frequency">Frecuencia</label>
    <select id="goal-frequency" name="frequency" defaultValue={goal?.frequency ?? "none"} disabled={busy}>
      {Object.entries(frequencies).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
    <label htmlFor="goal-target">Cantidad de avances para completar</label>
    <input id="goal-target" name="target" type="number" min={1} max={10000} required defaultValue={goal?.target ?? 1}
      readOnly={goal?.status === "completed" || Boolean(goal?.reading_run_id)} disabled={busy}
      aria-describedby="goal-target-hint" />
    <p id="goal-target-hint" className="profile-field-hint">Si tu meta es estudiar cinco veces, ingresá 5. Podés registrar cada sesión como un avance.</p>
    {error && <p className="feedback error" role="alert">{error}</p>}
    <div className="spiritual-actions">
      <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar objetivo"}</button>
      <button className="feed-action" type="button" disabled={busy} onClick={onClose}>Cancelar</button>
    </div>
  </form>;
}

function GoalDetail({ id, onClose, onDelete }: { id: string; onClose: () => void; onDelete: () => void }) {
  const load = useCallback((signal: AbortSignal) => getGoal(id, signal), [id]);
  const result = useStudyQuery(load);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");

  async function perform(action: GoalAction | "delete", amount?: number, expectedProgress?: number) {
    if (action === "delete" && !window.confirm("¿Eliminar este objetivo y su progreso?")) return;
    setBusy(true);
    setError("");
    try {
      if (action === "delete") { await deleteGoal(id); onDelete(); }
      else { await changeGoal(id, action, amount, expectedProgress); result.reload(); }
    } catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <>
    <div className="spiritual-actions"><button className="feed-action" onClick={onClose} disabled={busy || editing}>Volver al listado</button></div>
    <QueryState result={result}>{(goal) => editing
      ? <GoalForm goal={goal} onClose={() => setEditing(false)} onSave={() => { setEditing(false); result.reload(); }} />
      : <article className="spiritual-card">
        <h3>{goal.title}</h3>
        {goal.description && <p className="study-text">{goal.description}</p>}
        <p>{states[goal.status]} · {frequencies[goal.frequency]}</p>
        <p>Inicio {studyDate(goal.start_date)}{goal.target_date && ` · Fecha objetivo ${studyDate(goal.target_date)}`}</p>
        {goal.reading_run_id && <p><a href={`#mi-estudio/lectura/intento/${goal.reading_run_id}`}>Administrar avance en el plan de lectura</a></p>}
        <label className="study-progress" htmlFor="goal-progress">Progreso {goal.progress} de {goal.target}</label>
        <progress id="goal-progress" value={goal.progress} max={goal.target} />
        {error && <p className="feedback error" role="alert">{error}</p>}
        {goal.status === "active" && !goal.reading_run_id && <form className="spiritual-actions study-advance" onSubmit={(event) => {
          event.preventDefault();
          void perform("advance", Number(new FormData(event.currentTarget).get("amount")), goal.progress);
        }}>
          <label htmlFor="study-amount">Avance</label>
          <input id="study-amount" name="amount" type="number" defaultValue={1} min={1} max={goal.target - goal.progress} required disabled={busy} />
          <button className="feed-action" disabled={busy}>Registrar avance</button>
        </form>}
        <div className="spiritual-actions">
          {goal.status === "active" && !goal.reading_run_id && <>
            <button className="feed-action" disabled={busy} onClick={() => void perform("pause")}>Pausar</button>
            <button className="feed-action" disabled={busy} onClick={() => void perform("complete")}>Completar</button>
          </>}
          {goal.status === "paused" && !goal.reading_run_id && <button className="feed-action" disabled={busy} onClick={() => void perform("resume")}>Reactivar</button>}
          <button className="feed-action" disabled={busy} onClick={() => { setError(""); setEditing(true); }}>Editar</button>
          {!goal.reading_run_id && <button className="feed-action" disabled={busy} onClick={() => void perform("delete")}>Eliminar</button>}
        </div>
      </article>}
    </QueryState>
  </>;
}

export default function StudyGoals({ initialGoalId }: { initialGoalId?: string }) {
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState(initialGoalId);
  const [creating, setCreating] = useState(false);
  const load = useCallback((signal: AbortSignal) => getGoals(offset, signal), [offset]);
  const result = useStudyQuery(load);
  if (open) return <GoalDetail id={open}
    onClose={() => { setOpen(undefined); result.reload(); }}
    onDelete={() => { setOpen(undefined); setOffset(0); result.reload(); }} />;

  return <>
    <div className="spiritual-actions"><button className="feed-action" disabled={creating} onClick={() => setCreating(true)}>Crear objetivo</button></div>
    {creating && <GoalForm onClose={() => setCreating(false)} onSave={(goal) => { setCreating(false); setOpen(goal.id); }} />}
    <QueryState result={result}>{(items) => <>
      {!items.length && <p className="workspace-panel-copy">Todavía no hay objetivos en esta página.</p>}
      <div className="spiritual-list">{items.slice(0, pageSize).map((goal) => <article className="spiritual-card study-list-item" key={goal.id}>
        <h3>{goal.title}</h3><span>{states[goal.status]} · {goal.progress} de {goal.target}</span>
        <button className="feed-action" onClick={() => setOpen(goal.id)}>Abrir objetivo</button>
      </article>)}</div>
      <Pagination offset={offset} count={items.length} onChange={setOffset} />
    </>}</QueryState>
  </>;
}
