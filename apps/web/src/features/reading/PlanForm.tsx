import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { passageLabel } from "../spiritual/references";
import type { Scripture } from "../spiritual/references";
import { message } from "../study/StudyControls";
import { cadenceLabels, savePlan } from "./api";
import type { Frequency, Milestone, Plan, PlanDraft } from "./api";

type DraftMilestone = Milestone & { key: number };
const weekdays = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

export default function PlanForm({ plan, references, onSave, onCancel }: {
  plan?: Plan; references: Scripture[]; onSave: (plan: Plan) => void; onCancel: () => void;
}) {
  const [items, setItems] = useState<DraftMilestone[]>(() => (plan?.milestones ?? [
    { title: "", description: "", reference_ids: [], day_offset: 0 },
  ]).map((item, index) => ({ ...item, key: index })));
  const nextKey = useRef(items.length);
  const [frequency, setFrequency] = useState<Frequency>(plan?.frequency ?? "daily");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function move(index: number, direction: -1 | 1) {
    setItems((current) => {
      const copy = [...current];
      const adjacent = index + direction;
      [copy[index], copy[adjacent]] = [copy[adjacent], copy[index]];
      return copy;
    });
  }

  function edit(key: number, patch: Partial<Milestone>) {
    setItems((current) => current.map((item) => item.key === key ? { ...item, ...patch } : item));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const selectedDays = fields.getAll("weekday").map(Number);
    const duration = Number(fields.get("estimated_days"));
    if (frequency === "weekdays" && selectedDays.length === 0) { setError("Elegí al menos un día de la semana."); return; }
    if (items.some((item) => !item.title.trim() || !item.reference_ids.length || item.reference_ids.length > 20)) {
      setError("Cada hito necesita un título y entre 1 y 20 escrituras."); return;
    }
    if (frequency === "custom" && items.some((item, index) => item.day_offset >= duration ||
          (index > 0 && item.day_offset < items[index - 1].day_offset))) {
      setError("Ordená los días personalizados dentro de la duración del plan."); return;
    }
    const draft: PlanDraft = {
      title: String(fields.get("title")), description: String(fields.get("description")), objective: String(fields.get("objective")),
      estimated_days: duration, preferred_start: String(fields.get("preferred_start")) || null, frequency,
      weekdays: frequency === "weekdays" ? selectedDays : [],
      milestones: items.map(({ title, description, reference_ids, day_offset }) => ({ title, description, reference_ids, day_offset })),
    };
    setBusy(true);
    setError("");
    try { onSave(await savePlan(draft, plan?.id)); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <form className="profile-form study-form reading-form" onSubmit={submit}>
    <fieldset className="reading-fields" disabled={busy}>
      <legend>Datos del plan</legend>
      <label>Título <input name="title" placeholder="Ej. Una semana de estudio sobre la fe" defaultValue={plan?.title} maxLength={120} required /></label>
      <label>Descripción <textarea name="description" maxLength={2000} defaultValue={plan?.description} /></label>
      <label>Objetivo <input name="objective" placeholder="Ej. Entender cómo practicar la fe cada día" maxLength={300} defaultValue={plan?.objective} /></label>
      <label>Duración estimada en días <input name="estimated_days" type="number" min={1} max={3650} defaultValue={plan?.estimated_days ?? 7} required /></label>
      <label>Fecha de inicio sugerida (opcional) <input name="preferred_start" type="date" defaultValue={plan?.preferred_start ?? ""} /></label>
      <label>Frecuencia <select value={frequency} onChange={(event) => setFrequency(event.target.value as Frequency)}>
        {Object.entries(cadenceLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      {frequency === "weekdays" && <fieldset className="study-options">
        <legend>Días de lectura</legend>
        {weekdays.map((day, index) => <label key={day}><input type="checkbox" name="weekday" value={index}
          defaultChecked={plan?.weekdays.includes(index)} />{day}</label>)}
      </fieldset>}
    </fieldset>
    <div className="spiritual-list">
      <p className="workspace-panel-copy">Un hito es un paso de lectura. Dale un título y elegí una o más escrituras que quieras estudiar juntas.</p>
      {items.map((item, index) => <fieldset className="reading-fields" key={item.key} disabled={busy}>
        <legend>Hito {index + 1}</legend>
        <label>Título del hito <input placeholder="Ej. La fe al tomar decisiones" value={item.title} onChange={(event) => edit(item.key, { title: event.target.value })} maxLength={120} required /></label>
        <label>Descripción del hito <textarea value={item.description} maxLength={1000}
          onChange={(event) => edit(item.key, { description: event.target.value })} /></label>
        {frequency === "custom" && <label>Día del plan (el inicio es el día 1)
          <input type="number" min={1} max={3651} value={item.day_offset + 1}
            onChange={(event) => edit(item.key, { day_offset: Math.max(0, Number(event.target.value) - 1) })} required />
        </label>}
        <fieldset className="study-options">
          <legend>Escrituras del hito</legend>
          {references.map((ref) => <label key={ref.id}>
            <input type="checkbox" checked={item.reference_ids.includes(ref.id)} onChange={(event) => edit(item.key, {
              reference_ids: event.target.checked ? [...item.reference_ids, ref.id] : item.reference_ids.filter((id) => id !== ref.id),
            })} />{passageLabel(ref)}
          </label>)}
        </fieldset>
        <div className="spiritual-actions">
          <button className="feed-action" type="button" disabled={index === 0} onClick={() => move(index, -1)}>Subir</button>
          <button className="feed-action" type="button" disabled={index === items.length - 1} onClick={() => move(index, 1)}>Bajar</button>
          <button className="feed-action" type="button" disabled={items.length === 1}
            onClick={() => setItems((current) => current.filter((value) => value.key !== item.key))}>Quitar hito</button>
        </div>
      </fieldset>)}
    </div>
    {error && <p role="alert" className="feedback error">{error}</p>}
    <div className="spiritual-actions">
      <button type="button" className="feed-action" disabled={busy || items.length >= 60} onClick={() => {
        const key = nextKey.current++;
        setItems((current) => [...current, { key, title: "", description: "", reference_ids: [], day_offset: current.at(-1)!.day_offset + 1 }]);
      }}>Agregar hito</button>
      <button className="primary-button" disabled={busy || !references.length}>{busy ? "Guardando…" : "Guardar plan"}</button>
      {onCancel && <button type="button" className="feed-action" disabled={busy} onClick={onCancel}>Cancelar</button>}
    </div>
  </form>;
}
