import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { getReferences, getScripturesById } from "../spiritual/api";
import ScripturePicker from "../spiritual/ScripturePicker";
import { passageLabel } from "../spiritual/references";
import type { Scripture } from "../spiritual/references";
import { deleteTalk, getTalk, getTalks, pageSize, saveTalk } from "./api";
import type { Talk, TalkDraft, TalkSource } from "./api";
import { message, Pagination, QueryState, studyDate, useStudyQuery } from "./StudyControls";

const base = "#mi-estudio/discursos";
const library = "https://www.churchofjesuschrist.org/study?lang=spa";
const conference = "https://www.churchofjesuschrist.org/study/general-conference?lang=spa";
const emptyDraft: TalkDraft = { title: "", talk_date: null, thoughts: "", body: "", sources: [] };

function TalkSources({ refs, sources, onChange, onAdd, onBusyChange, disabled }: {
  refs: Scripture[]; sources: TalkSource[]; onChange: (sources: TalkSource[]) => void;
  onAdd: (scripture: Scripture) => void; onBusyChange: (busy: boolean) => void; disabled: boolean;
}) {
  const [addingResource, setAddingResource] = useState(false);
  const [resourceTitle, setResourceTitle] = useState("");
  const [resourceUrl, setResourceUrl] = useState("");
  const [sourceError, setSourceError] = useState("");

  function addResource() {
    try {
      const url = new URL(resourceUrl.trim());
      const domain = "churchofjesuschrist.org";
      if (!resourceTitle.trim() || url.protocol !== "https:" || url.username || url.password || url.port ||
        !(url.hostname === domain || url.hostname.endsWith(`.${domain}`))) throw new Error();
      onChange([...sources, { kind: "resource", title: resourceTitle.trim(), url: url.href, note: "" }]);
      setResourceTitle("");
      setResourceUrl("");
      setSourceError("");
      setAddingResource(false);
    } catch {
      setSourceError("Ingresá un título y un enlace HTTPS de la Biblioteca del Evangelio.");
    }
  }

  return <aside className="talk-source-area" aria-labelledby="talk-sources-heading">
    <h3 id="talk-sources-heading">Escrituras y recursos</h3>
    <div className="talk-resource-links">
      <a href={library} target="_blank" rel="noopener noreferrer">Biblioteca del Evangelio</a>
      <a href={conference} target="_blank" rel="noopener noreferrer">Conferencia general</a>
    </div>
    <ol className="talk-source-list">{sources.map((source, index) => {
      const reference = source.kind === "scripture" ? refs.find((ref) => ref.id === source.reference_id) : undefined;
      const title = source.kind === "resource" ? source.title : reference ? passageLabel(reference) : "Escritura vinculada";
      const url = source.kind === "resource" ? source.url : reference?.official_url;
      return <li key={index}>
        <div className="talk-source-title">
          {url ? <a href={url} target="_blank" rel="noopener noreferrer">{title}</a> : <strong>{title}</strong>}
          <button className="text-button" type="button" aria-label={`Quitar ${title}`}
            onClick={() => onChange(sources.filter((_, item) => item !== index))}>Quitar</button>
        </div>
        <label>Nota sobre esta fuente <textarea rows={2} maxLength={2000} value={source.note}
          onChange={(event) => onChange(sources.map((item, position) =>
            position === index ? { ...item, note: event.target.value } : item))} /></label>
      </li>;
    })}</ol>
    {sources.length < 40 && <>
      <ScripturePicker suggestions={refs} savedIds={sources.flatMap((item) => item.kind === "scripture" ? [item.reference_id] : [])}
        onAdd={onAdd} onBusyChange={onBusyChange} disabled={disabled} />
      <div className="spiritual-actions">
        <button type="button" className="text-button" aria-expanded={addingResource} disabled={disabled}
          onClick={() => { setAddingResource(!addingResource); setSourceError(""); }}>Agregar enlace</button>
      </div>
      {addingResource && <div className="talk-add-resource">
        <label>Título del recurso <input value={resourceTitle} maxLength={160}
          onChange={(event) => setResourceTitle(event.target.value)} /></label>
        <label>Enlace oficial <input inputMode="url" value={resourceUrl}
          onChange={(event) => setResourceUrl(event.target.value)} maxLength={2083} /></label>
        {sourceError && <p className="feedback error" role="alert">{sourceError}</p>}
        <button type="button" className="feed-action" disabled={disabled} onClick={addResource}>Añadir a las fuentes</button>
      </div>}
    </>}
  </aside>;
}

function TalkEditor({ talk, refs, onSaved }: { talk?: Talk; refs: Scripture[]; onSaved: () => void }) {
  const [draft, setDraft] = useState<TalkDraft>(() => talk ? {
    title: talk.title, talk_date: talk.talk_date, thoughts: talk.thoughts, body: talk.body, sources: talk.sources,
  } : emptyDraft);
  const [busy, setBusy] = useState(false);
  const [addingScripture, setAddingScripture] = useState(false);
  const [addedReferences, setAddedReferences] = useState<Scripture[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (addingScripture) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await saveTalk(draft, talk?.id);
      if (talk) {
        setDraft(saved);
        setNotice("Discurso guardado.");
      } else {
        window.location.hash = `${base}/${saved.id}`;
      }
      onSaved();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!talk || !window.confirm("¿Eliminar este discurso y sus notas?")) return;
    setBusy(true);
    setError("");
    try {
      await deleteTalk(talk.id);
      window.location.hash = base;
      onSaved();
    } catch (cause) {
      setError(message(cause));
      setBusy(false);
    }
  }

  return <form className="talk-editor" onSubmit={submit}>
    <fieldset className="talk-fields" disabled={busy}>
      <div className="talk-manuscript profile-form">
        <label>Título <input required maxLength={120} value={draft.title}
          onChange={(event) => setDraft({ ...draft, title: event.target.value })} /></label>
        <label>Fecha del discurso <input type="date" value={draft.talk_date ?? ""}
          onChange={(event) => setDraft({ ...draft, talk_date: event.target.value || null })} /></label>
        <label>Pensamientos <textarea rows={4} maxLength={12000} value={draft.thoughts}
          onChange={(event) => setDraft({ ...draft, thoughts: event.target.value })} /></label>
        <label>Discurso <textarea className="talk-body" rows={12} maxLength={30000} value={draft.body}
          onChange={(event) => setDraft({ ...draft, body: event.target.value })} /></label>
      </div>
      <TalkSources refs={[...refs, ...addedReferences]} sources={draft.sources}
        disabled={addingScripture} onBusyChange={setAddingScripture}
        onChange={(sources) => setDraft((current) => ({ ...current, sources }))}
        onAdd={(scripture) => {
          if (!refs.some((item) => item.id === scripture.id)) {
            setAddedReferences((current) => [...current.filter((item) => item.id !== scripture.id), scripture]);
          }
          setDraft((current) => ({
            ...current, sources: [...current.sources, { kind: "scripture", reference_id: scripture.id, note: "" }],
          }));
        }} />
    </fieldset>
    {error && <p className="feedback error" role="alert">{error}</p>}
    {notice && <p className="feedback success" role="status">{notice}</p>}
    <div className="spiritual-actions">
      <button className="primary-button" disabled={busy || addingScripture}>{busy ? "Guardando…" : "Guardar discurso"}</button>
      {talk && <button className="text-button" type="button" disabled={busy || addingScripture} onClick={() => void remove()}>Eliminar discurso</button>}
    </div>
  </form>;
}

function ExistingTalk({ id, refs, onSaved }: { id: string; refs: Scripture[]; onSaved: () => void }) {
  const load = useCallback(async (signal: AbortSignal) => {
    const talk = await getTalk(id, signal);
    const missing = [...new Set(talk.sources.flatMap((source) =>
      source.kind === "scripture" && !refs.some((item) => item.id === source.reference_id) ? [source.reference_id] : [],
    ))];
    const linked = await getScripturesById(missing, signal);
    return { talk, linked };
  }, [id, refs]);
  const result = useStudyQuery(load);
  return <QueryState result={result}>{({ talk, linked }) =>
    <TalkEditor talk={talk} refs={[...refs, ...linked]} onSaved={onSaved} />
  }</QueryState>;
}

export default function StudyTalks({ selection }: { selection?: string }) {
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => getTalks(offset, signal), [offset]);
  const result = useStudyQuery(load);
  const references = useStudyQuery(getReferences);

  function saved() {
    setOffset(0);
    result.reload();
  }

  return <div className="talk-workspace">
    <nav className="talk-index" aria-label="Tus discursos">
      <a className="primary-button" href={`${base}/nuevo`}>Nuevo discurso</a>
      <QueryState result={result}>{(talks) => <>
        {talks.length === 0 && <p>Todavía no hay discursos guardados.</p>}
        <ul>{talks.slice(0, pageSize).map((talk) => <li key={talk.id}>
          <a href={`${base}/${talk.id}`} aria-current={selection === talk.id ? "page" : undefined}>
            <strong>{talk.title}</strong>
            {talk.talk_date && <time dateTime={talk.talk_date}>{studyDate(talk.talk_date)}</time>}
          </a>
        </li>)}</ul>
        <Pagination offset={offset} count={talks.length} onChange={setOffset} />
      </>}</QueryState>
    </nav>
    {selection ? <QueryState result={references}>{(refs) => selection === "nuevo"
      ? <TalkEditor key="nuevo" refs={refs} onSaved={saved} />
      : <ExistingTalk key={selection} id={selection} refs={refs} onSaved={saved} />}</QueryState>
      : <div className="talk-empty"><p>Elegí un discurso para continuar o empezá uno nuevo.</p></div>}
  </div>;
}
