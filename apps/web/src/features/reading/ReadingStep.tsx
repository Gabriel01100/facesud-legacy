import { useState } from "react";
import type { FormEvent } from "react";
import ScriptureCitation from "../spiritual/ScriptureCitation";
import { changeCollectionItem, changeFavorite } from "../spiritual/api";
import type { Collection } from "../spiritual/api";
import { passageLabel } from "../spiritual/references";
import type { Scripture } from "../spiritual/references";
import { recordScripture } from "../study/api";
import { message, studyDate } from "../study/StudyControls";
import { updateStep } from "./api";
import type { Detail, Step } from "./api";

export const stepStates = { pending: "Pendiente", in_progress: "En progreso", completed: "Completado" };

function ReferenceActions({ scripture, collections, favorite, onFavorite }: {
  scripture: Scripture; collections: Collection[]; favorite: boolean; onFavorite: (saved: boolean) => void;
}) {
  const [collectionId, setCollectionId] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  async function perform(action: "favorite" | "collection") {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (action === "favorite") {
        await changeFavorite(scripture.id, !favorite);
        onFavorite(!favorite);
        setNotice(favorite ? "Escritura quitada de favoritas." : "Escritura guardada en favoritas.");
      } else {
        await changeCollectionItem(collectionId, scripture.id, true);
        setNotice("Escritura guardada en la colección.");
      }
    } catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }
  return <div className="reading-reference">
    <ScriptureCitation scripture={scripture} onOpen={() => { void recordScripture(scripture.id).catch(() => undefined); }} />
    <div className="spiritual-actions">
      <button type="button" className="feed-action" disabled={busy} aria-pressed={favorite}
        onClick={() => void perform("favorite")}>{favorite ? "Quitar de favoritas" : "Guardar en favoritas"}</button>
      <a className="feed-action" href={`#mi-estudio/notas/${scripture.id}`}>Mis notas de esta escritura</a>
    </div>
    {collections.length > 0 ? <div className="spiritual-actions reading-collection-picker">
      <label>Colección para {passageLabel(scripture)}
        <select value={collectionId} onChange={(event) => setCollectionId(event.target.value)}>
          <option value="">Seleccioná una colección</option>
          {collections.map((collection) => <option key={collection.id} value={collection.id}>{collection.name}</option>)}
        </select>
      </label>
      <button type="button" className="feed-action" disabled={busy || !collectionId}
        onClick={() => void perform("collection")}>Agregar a colección</button>
    </div> : <a href="#espiritualidad">Crear una colección en Espiritualidad</a>}
    {notice && <p className="feedback success" role="status">{notice}</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
  </div>;
}

export default function ReadingStep({ step, run, references, collections, favorites, onFavorite, mutate }: {
  step: Step; run: Detail; references: Scripture[]; collections: Collection[];
  favorites: number[]; onFavorite: (id: number, saved: boolean) => void; mutate: (action: () => Promise<Detail>) => Promise<Detail>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [status, setStatus] = useState(step.status);
  const canEdit = run.status === "active" || run.status === "paused";
  const canChangeProgress = step.status !== "completed" && run.status === "active";
  const stepRefs = step.reference_ids.flatMap((id) => references.filter((ref) => ref.id === id));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      await mutate(() => updateStep(run.id, step.id, {
        status: canChangeProgress ? status : undefined, note: String(fields.get("note")),
        scheduled_date: step.status === "completed" ? undefined : String(fields.get("date")),
        studied_ids: fields.getAll("studied").map(Number),
      }));
      setNotice("Hito guardado.");
    } catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <article className="spiritual-card reading-step" id={`hito-${step.id}`}>
    <h3>{step.position}. {step.title}</h3>
    <p className="workspace-panel-copy">{studyDate(step.scheduled_date)} · {stepStates[step.status]}{step.overdue && " · Atrasado"}</p>
    {step.description && <p className="study-text">{step.description}</p>}
    {step.completed_at && <p>Completado el {studyDate(step.completed_at)}</p>}
    {step.started_at && !step.completed_at && <p>Iniciado el {studyDate(step.started_at)}</p>}
    {stepRefs.map((ref) => <ReferenceActions key={ref.id} scripture={ref} collections={collections}
      favorite={favorites.includes(ref.id)} onFavorite={(saved) => onFavorite(ref.id, saved)} />)}
    {canEdit ? <form className="profile-form reading-form" onSubmit={submit}>
      <fieldset className="reading-fields" disabled={busy}>
        <legend>Seguimiento personal</legend>
        {step.status !== "completed" && <label>Fecha programada
          <input type="date" name="date" defaultValue={step.scheduled_date} min={run.start_date} required />
        </label>}
        {canChangeProgress && <>
          <label htmlFor="reading-step-status">Estado</label>
          <select id="reading-step-status" value={status} onChange={(event) => setStatus(event.target.value as Step["status"])}>
            {Object.entries(stepStates).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </>}
        <fieldset className="study-options">
          <legend>Escrituras estudiadas</legend>
          {stepRefs.map((ref) => <label key={ref.id}>
            <input type="checkbox" name="studied" value={ref.id} defaultChecked={step.studied_ids.includes(ref.id)} />{passageLabel(ref)}
          </label>)}
        </fieldset>
        <label>Nota privada del hito <textarea name="note" placeholder="Ej. ¿Qué aprendí de estas escrituras?" defaultValue={step.note} maxLength={4000} /></label>
      </fieldset>
      {error && <p role="alert" className="feedback error">{error}</p>}
      {notice && <p role="status" className="feedback success">{notice}</p>}
      <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar hito"}</button>
    </form> : <>
      <p>Escrituras estudiadas: {step.studied_ids.length} de {step.reference_ids.length}</p>
      {step.note && <><h4>Nota privada del hito</h4><p className="study-text">{step.note}</p></>}
    </>}
  </article>;
}
