import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import type { Scripture } from "../spiritual/references";
import type { Collection } from "../spiritual/api";
import { passageLabel } from "../spiritual/references";
import { deleteEntry, getEntry, pageSize, recordScripture, saveEntry, searchEntries } from "./api";
import type { Entry, EntryDraft, EntryKind, EntrySearch } from "./api";
import { message, Pagination, QueryState, studyDate, useStudyQuery } from "./StudyControls";

export type Library = { references: Scripture[]; collections: Collection[] };
const entryNames = { journal: "Entrada del diario", note: "Nota", question: "Pregunta" };
const entryExamples: Record<EntryKind, string> = {
  journal: "Ej. Hoy aprendí que la paciencia se practica en decisiones pequeñas.",
  note: "Ej. Este versículo me recuerda que puedo pedir ayuda cuando tengo miedo.",
  question: "Ej. ¿Qué me enseña este pasaje sobre perdonar?",
};
const createLabels = { note: "Nueva nota", question: "Nueva pregunta" };
export const entryTitle = (entry: Entry) => entry.title || entry.body.slice(0, 75);

export function EntryForm({ kind, entry, referenceId, library, onSaved, onCancel }: {
  kind: EntryKind; entry?: Entry; referenceId?: number; library: Library;
  onSaved: (entry: Entry) => void; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refs = entry?.reference_ids ?? (referenceId ? [referenceId] : []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const body = String(fields.get("body")).trim();
    if (!body) { setError("Escribí el contenido antes de guardar."); return; }
    const draft: EntryDraft = {
      kind, body, title: String(fields.get("title")), reference_ids: fields.getAll("refs").filter(Boolean).map(Number),
      collection_ids: fields.getAll("collections").map(String),
      question_status: kind === "question" ? fields.get("status") as EntryDraft["question_status"] : null,
      conclusion: String(fields.get("conclusion") ?? ""),
    };
    if (draft.reference_ids.length > 20 || draft.collection_ids.length > 10) {
      setError("Podés vincular hasta 20 escrituras y 10 colecciones por registro.");
      return;
    }
    setBusy(true);
    setError("");
    try { onSaved(await saveEntry(draft, entry?.id)); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  const associations = <>
      {kind === "note" ? <>
        <label htmlFor="study-note-reference">Escritura (opcional)</label>
        <select id="study-note-reference" name="refs" defaultValue={refs[0] ?? ""} disabled={busy}>
          <option value="">Sin escritura</option>
          {library.references.map((ref) => <option key={ref.id} value={ref.id}>{passageLabel(ref)}</option>)}
        </select>
      </> : <fieldset className="study-options" disabled={busy}>
        <legend>Escrituras relacionadas (opcional)</legend>
        {library.references.map((ref) => <label key={ref.id}>
          <input type="checkbox" name="refs" value={ref.id} defaultChecked={refs.includes(ref.id)} /> {passageLabel(ref)}
        </label>)}
      </fieldset>}
      {library.collections.length > 0 && <fieldset className="study-options" disabled={busy}>
        <legend>Colecciones (opcional)</legend>
        {library.collections.map((collection) => <label key={collection.id}>
          <input type="checkbox" name="collections" value={collection.id}
            defaultChecked={entry?.collection_ids.includes(collection.id)} /> {collection.name}
        </label>)}
      </fieldset>}
  </>;

  return <form className={`profile-form spiritual-form study-form${kind === "journal" ? " journal-form" : ""}`} onSubmit={submit}>
    <h3>{entry ? (kind === "journal" ? "Editar entrada" : "Editar registro") : entryNames[kind]}</h3>
    <label htmlFor="study-title">Título (opcional)</label>
    <input id="study-title" name="title" defaultValue={entry?.title} maxLength={120} disabled={busy}
      placeholder={kind === "journal" ? "Si lo dejás en blanco, se usa la fecha de creación" : undefined} />
    <label htmlFor="study-body">{kind === "question" ? "Tu pregunta" : kind === "journal" ? "Tu reflexión" : "Contenido"}</label>
    <textarea id="study-body" name="body" defaultValue={entry?.body} placeholder={entryExamples[kind]} rows={7} maxLength={12000} required disabled={busy} />
    {kind === "question" && <>
      <label htmlFor="study-question-status">Estado</label>
      <select id="study-question-status" name="status" defaultValue={entry?.question_status ?? "pending"} disabled={busy}>
        <option value="pending">Pendiente</option><option value="answered">Investigada o respondida</option>
      </select>
      <label htmlFor="study-conclusion">Conclusión personal (opcional)</label>
      <textarea id="study-conclusion" name="conclusion" placeholder="Ej. Encontré una respuesta en este pasaje y quiero aplicarla así…" rows={4} maxLength={12000} defaultValue={entry?.conclusion} disabled={busy} />
    </>}
    {kind === "journal" ? <details className="journal-associations">
      <summary>Escrituras y colecciones {refs.length + (entry?.collection_ids.length ?? 0) > 0 &&
        <span>· {refs.length + (entry?.collection_ids.length ?? 0)} vinculadas</span>}</summary>
      {associations}
    </details> : associations}
    {kind === "journal" && <p className="journal-muted journal-photo-note">Las fotografías aún no se pueden adjuntar al diario.</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
    <div className="spiritual-actions">
      <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar"}</button>
      <button className="feed-action" type="button" disabled={busy} onClick={onCancel}>Cancelar</button>
    </div>
  </form>;
}

function EntryDetails({ id, library, onClose, onDelete }: {
  id: string; library: Library; onClose: () => void; onDelete: () => void;
}) {
  const load = useCallback((signal: AbortSignal) => getEntry(id, signal), [id]);
  const result = useStudyQuery(load);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function remove() {
    if (!window.confirm("¿Eliminar este registro de estudio?")) return;
    setBusy(true);
    setError("");
    try { await deleteEntry(id); onDelete(); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <>
    <div className="spiritual-actions"><button className="feed-action" disabled={busy || editing} onClick={onClose}>Volver al listado</button></div>
    <QueryState result={result}>{(entry) => editing
      ? <EntryForm kind={entry.kind} entry={entry} library={library} onCancel={() => setEditing(false)}
          onSaved={() => { setEditing(false); result.reload(); }} />
      : <article className="spiritual-card">
        <h3>{entry.title || entryNames[entry.kind]}</h3>
        <p className="workspace-panel-copy">Creado el {studyDate(entry.created_at)} · Actualizado el {studyDate(entry.updated_at)}</p>
        <p className="study-text">{entry.body}</p>
        {entry.kind === "question" && <p>{entry.question_status === "answered" ? "Investigada o respondida" : "Pendiente"}</p>}
        {entry.conclusion && <><h4>Conclusión personal</h4><p className="study-text">{entry.conclusion}</p></>}
        {entry.reference_ids.length > 0 && <ul>{entry.reference_ids.map((refId) => {
          const reference = library.references.find((item) => item.id === refId);
          return reference && <li key={refId}><a href={reference.official_url} target="_blank" rel="noopener noreferrer"
            onClick={() => { void recordScripture(refId).catch(() => undefined); }}>{passageLabel(reference)}</a></li>;
        })}</ul>}
        {entry.collection_ids.length > 0 && <ul>{entry.collection_ids.map((id) => {
          const collection = library.collections.find((item) => item.id === id);
          return collection && <li key={id}><a href={`#espiritualidad/coleccion/${id}`}>{collection.name}</a></li>;
        })}</ul>}
        {error && <p className="feedback error" role="alert">{error}</p>}
        <div className="spiritual-actions">
          <button className="feed-action" disabled={busy} onClick={() => setEditing(true)}>Editar</button>
          <button className="feed-action" disabled={busy} onClick={() => void remove()}>Eliminar</button>
        </div>
      </article>}
    </QueryState>
  </>;
}

export default function StudyEntries({ kind, referenceId, initialEntryId, library, notesRevision }: {
  kind: Exclude<EntryKind, "journal">; referenceId?: number; initialEntryId?: string; library: Library; notesRevision: number;
}) {
  const [open, setOpen] = useState(initialEntryId);
  const [create, setCreate] = useState(false);
  const [criteria, setCriteria] = useState<EntrySearch>({
    kind, text: "", reference_id: referenceId ?? null, collection_id: null, order: "recent", offset: 0,
  });
  const load = useCallback((signal: AbortSignal) => searchEntries(criteria, signal), [criteria]);
  const result = useStudyQuery(load, kind === "note" ? notesRevision : 0);

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setCriteria({
      kind, text: String(form.get("text")), reference_id: Number(form.get("reference_id")) || null,
      collection_id: String(form.get("collection_id")) || null, order: form.get("order") === "oldest" ? "oldest" : "recent", offset: 0,
    });
  }

  if (open) return <EntryDetails id={open} library={library}
    onClose={() => { setOpen(undefined); result.reload(); }}
    onDelete={() => { setOpen(undefined); setCriteria((current) => ({ ...current, offset: 0 })); }} />;

  return <>
    <div className="spiritual-actions"><button className="feed-action" onClick={() => setCreate(true)} disabled={create}>{createLabels[kind]}</button></div>
    {create && <EntryForm kind={kind} referenceId={criteria.reference_id ?? undefined} library={library}
      onCancel={() => setCreate(false)} onSaved={(entry) => { setCreate(false); setOpen(entry.id); }} />}
    <form className="study-filters spiritual-picker" onSubmit={filter}>
      <label>Buscar <input name="text" type="search" placeholder="Palabra del título o contenido" maxLength={120} defaultValue={criteria.text} /></label>
      <label>Escritura
        <select name="reference_id" defaultValue={criteria.reference_id ?? ""}>
          <option value="">Todas</option>
          {library.references.map((ref) => <option key={ref.id} value={ref.id}>{passageLabel(ref)}</option>)}
        </select>
      </label>
      <label>Colección
        <select name="collection_id" defaultValue={criteria.collection_id ?? ""}>
          <option value="">Todas</option>
          {library.collections.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <label>Orden <select name="order" defaultValue={criteria.order}>
        <option value="recent">Más recientes</option><option value="oldest">Más antiguas</option>
      </select></label>
      <button className="feed-action" type="submit">Aplicar filtros</button>
    </form>
    <QueryState result={result}>{(items) => <>
      {items.length === 0 && <p className="workspace-panel-copy">No hay registros para estos filtros.</p>}
      <div className="spiritual-list">{items.slice(0, pageSize).map((item) => (
        <article className="spiritual-card study-list-item" key={item.id}>
          <h3>{entryTitle(item)}</h3>
          <time dateTime={item.created_at}>{studyDate(item.created_at)}</time>
          {item.kind === "question" && <span>{item.question_status === "answered" ? "Respondida" : "Pendiente"}</span>}
          <button className="feed-action" onClick={() => setOpen(item.id)}>Abrir</button>
        </article>
      ))}</div>
      <Pagination offset={criteria.offset} count={items.length} onChange={(offset) => setCriteria((current) => ({ ...current, offset }))} />
    </>}</QueryState>
  </>;
}
