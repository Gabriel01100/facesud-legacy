import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import NavIcon from "../../components/NavIcon";
import { passageLabel } from "../spiritual/references";
import JournalSidebar, { JournalPassage } from "./JournalSidebar";
import { deleteEntry, getEntry, getHistory, pageSize, searchEntries } from "./api";
import type { Entry, EntrySearch } from "./api";
import { EntryForm, entryTitle } from "./StudyEntries";
import type { Library } from "./StudyEntries";
import { message, Pagination, QueryState, studyDate, useStudyQuery } from "./StudyControls";
import "./journal.css";

const byDayPageSize = 6;
const defaultSearch: EntrySearch = { kind: "journal", text: "", reference_id: null, collection_id: null, order: "recent", offset: 0 };
const journalDay = new Intl.DateTimeFormat("es-AR", { day: "numeric", timeZone: "America/Argentina/Buenos_Aires" });
const journalMonth = new Intl.DateTimeFormat("es-AR", { month: "short", year: "numeric", timeZone: "America/Argentina/Buenos_Aires" });

function JournalEntry({ entry, library, preview }: { entry: Entry; library: Library; preview?: boolean }) {
  const date = new Date(entry.created_at);
  const references = library.references.filter((reference) => entry.reference_ids.includes(reference.id));
  const collections = library.collections.filter((collection) => entry.collection_ids.includes(collection.id));
  return <>
    <header className="journal-entry-header">
      <time className="journal-entry-date" dateTime={entry.created_at} aria-label={studyDate(entry.created_at)}>
        <strong>{journalDay.format(date)}</strong><span>{journalMonth.format(date)}</span>
      </time>
      <h3>{entryTitle(entry)}</h3>
    </header>
    <p className={`journal-entry-body${preview ? " journal-preview" : ""}`}>{entry.body}</p>
    {references.length > 0 && <ul className="journal-entry-scriptures" aria-label="Escrituras relacionadas">
      {references.map((ref) => <li key={ref.id}><JournalPassage reference={ref} /></li>)}
    </ul>}
    {collections.length > 0 && <ul className="journal-entry-collections" aria-label="Colecciones">
      {collections.map((collection) => <li key={collection.id}>
        <a href={`#espiritualidad/coleccion/${collection.id}`}>{collection.name}</a>
      </li>)}
    </ul>}
  </>;
}

function JournalFilters({ library, criteria, onFilter }: {
  library: Library; criteria: EntrySearch; onFilter: (next: EntrySearch) => void;
}) {
  return <details className="journal-filters">
    <summary>Buscar y filtrar</summary>
    <form onSubmit={(event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      onFilter({
        ...defaultSearch, text: String(fields.get("text")).trim(), reference_id: Number(fields.get("reference_id")) || null,
        collection_id: String(fields.get("collection_id")) || null, order: fields.get("order") === "oldest" ? "oldest" : "recent",
      });
    }}>
      <label>Buscar <input name="text" type="search" maxLength={120} placeholder="Palabras de una entrada" defaultValue={criteria.text} /></label>
      <label>Escritura <select name="reference_id" defaultValue={criteria.reference_id ?? ""}>
        <option value="">Todas</option>{library.references.map((ref) => <option key={ref.id} value={ref.id}>{passageLabel(ref)}</option>)}
      </select></label>
      <label>Colección <select name="collection_id" defaultValue={criteria.collection_id ?? ""}>
        <option value="">Todas</option>{library.collections.map((collection) => <option key={collection.id} value={collection.id}>{collection.name}</option>)}
      </select></label>
      <label>Orden <select name="order" defaultValue={criteria.order}>
        <option value="recent">Más recientes</option><option value="oldest">Más antiguas</option>
      </select></label>
      <button className="journal-secondary" type="submit">Aplicar</button>
    </form>
  </details>;
}

function JournalMood() {
  return <section className="journal-mood" aria-labelledby="journal-mood-title">
    <div><h3 id="journal-mood-title">Estado de ánimo</h3>
      <p className="journal-muted">Todavía no se puede guardar con una entrada.</p></div>
    <ul aria-label="Estados previstos">
      {([["☼", "Alegría"], ["≈", "Calma"], ["♡", "Gratitud"], ["✧", "Esperanza"], ["☂", "Tristeza"]] as const).map(([icon, label]) =>
        <li key={label}><span aria-hidden="true">{icon}</span>{label}</li>
      )}
    </ul>
  </section>;
}

export default function StudyJournal({ initialEntryId, library }: { initialEntryId?: string; library: Library }) {
  const [entryId, setEntryId] = useState(initialEntryId);
  const [editor, setEditor] = useState<"new" | "edit" | null>(null);
  const [criteria, setCriteria] = useState(defaultSearch);
  const [selectedDay, setSelectedDay] = useState("");
  const [dayOffset, setDayOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pageHeading = useRef<HTMLHeadingElement>(null);
  const shouldFocus = useRef(false);

  const load = useCallback(async (signal: AbortSignal) => {
    if (!selectedDay) {
      const entries = await searchEntries(criteria, signal);
      return { entries: entries.slice(0, pageSize), count: entries.length };
    }
    const rows = await getHistory({ kind: "journal_created", start: selectedDay, end: selectedDay, offset: dayOffset },
      signal, byDayPageSize + 1);
    const entries = await Promise.all(rows.slice(0, byDayPageSize).map((row) => getEntry(row.target_id, signal)));
    return { entries, count: rows.length };
  }, [criteria, selectedDay, dayOffset]);
  const loadEntry = useCallback(async (signal: AbortSignal) => {
    if (!entryId) return null;
    const entry = await getEntry(entryId, signal);
    if (entry.kind !== "journal") throw new Error("Esta entrada no pertenece al diario.");
    return entry;
  }, [entryId]);
  const results = useStudyQuery(load, revision);
  const detail = useStudyQuery(loadEntry, revision);
  const viewed = entryId ? [detail.data].filter((entry) => entry !== undefined && entry !== null) : results.data?.entries ?? [];
  const refs = new Set(viewed.flatMap((entry) => entry.reference_ids));
  const related = library.references.filter((reference) => refs.has(reference.id)).slice(0, 6);

  useEffect(() => {
    if (shouldFocus.current) {
      pageHeading.current?.focus();
      shouldFocus.current = false;
    }
  }, [entryId, editor, selectedDay]);

  function openEntry(id: string) {
    shouldFocus.current = true;
    setEditor(null);
    setError("");
    setEntryId(id);
    if (entryId === id) { pageHeading.current?.focus(); shouldFocus.current = false; }
  }

  function writeEntry() {
    shouldFocus.current = true;
    setError("");
    setEditor("new");
  }

  function saved(entry: Entry) {
    setRevision((previous) => previous + 1);
    openEntry(entry.id);
  }

  function closeEntry() {
    shouldFocus.current = true;
    setEntryId(undefined);
    setError("");
    if (initialEntryId) window.location.replace("#mi-estudio/diario");
  }

  async function removeEntry(id: string) {
    if (!window.confirm("¿Eliminar esta entrada del diario?")) return;
    setBusy(true);
    setError("");
    try {
      await deleteEntry(id);
      closeEntry();
      setDayOffset(0);
      setCriteria((previous) => ({ ...previous, offset: 0 }));
      setRevision((previous) => previous + 1);
    } catch (cause) {
      shouldFocus.current = false;
      setError(message(cause));
    } finally { setBusy(false); }
  }

  function selectDay(day: string) {
    shouldFocus.current = true;
    setEntryId(undefined);
    setEditor(null);
    setError("");
    setDayOffset(0);
    setSelectedDay(day);
    if (day === selectedDay && !entryId && !editor) {
      pageHeading.current?.focus();
      shouldFocus.current = false;
    }
  }

  const title = editor === "new" ? "Nueva entrada" : editor === "edit" ? "Editar entrada" : entryId ? "Leer entrada"
    : selectedDay ? studyDate(selectedDay) : "Tus entradas";
  const draftOpen = editor !== null || busy;

  return <section className="journal-workspace" aria-labelledby="journal-title">
    <header className="journal-cover">
      <div className="journal-cover-copy">
        <div className="journal-private"><NavIcon name="candado" /> Solo vos podés verlo</div>
        <h2 id="journal-title">Mi diario</h2>
        <p>Un lugar para guardar lo vivido y escribir lo que vas aprendiendo.</p>
        <button className="journal-primary" type="button" disabled={draftOpen} onClick={writeEntry}>
          <NavIcon name="escribir" /> Escribir una entrada
        </button>
      </div>
    </header>
    <div className="journal-layout">
      <div className="journal-pages">
        {!editor && !entryId && <JournalMood />}
        <div className="journal-pages-heading">
          <h3 ref={pageHeading} tabIndex={-1}>{title}</h3>
          {!entryId && !editor && <button type="button" className="journal-calendar-jump journal-secondary"
            onClick={() => document.getElementById("journal-calendar")?.focus()}>Ir al calendario</button>}
        </div>
        {editor === "new" ? <EntryForm kind="journal" library={library} onSaved={saved} onCancel={() => {
          shouldFocus.current = true; setEditor(null);
        }} /> : entryId ? <>
          {!editor && <button className="journal-secondary" type="button" disabled={busy} onClick={closeEntry}>Volver a las entradas</button>}
          <QueryState result={detail}>{(entry) => entry && (editor === "edit"
            ? <EntryForm kind="journal" entry={entry} library={library} onSaved={saved} onCancel={() => {
                shouldFocus.current = true; setEditor(null);
              }} />
            : <article className="journal-entry">
                <JournalEntry entry={entry} library={library} />
                {error && <p className="feedback error" role="alert">{error}</p>}
                <div className="journal-entry-actions">
                  <button type="button" className="journal-secondary" disabled={busy} onClick={() => {
                    shouldFocus.current = true; setEditor("edit");
                  }}>Editar entrada</button>
                  <button type="button" className="journal-secondary danger-action" disabled={busy}
                    onClick={() => void removeEntry(entry.id)}>{busy ? "Eliminando…" : "Eliminar"}</button>
                </div>
              </article>)}</QueryState>
        </> : <>
          {selectedDay ? <button type="button" className="journal-secondary" onClick={() => selectDay("")}>Ver todas las entradas</button>
            : <JournalFilters library={library} criteria={criteria} onFilter={setCriteria} />}
          <QueryState result={results}>{({ entries, count }) => entries.length || criteria.offset || dayOffset ? <>
            {entries.map((entry) => <article className="journal-entry" key={entry.id}>
              <JournalEntry entry={entry} library={library} preview />
              <button type="button" className="journal-secondary journal-read" aria-label={`Leer entrada: ${entryTitle(entry)}`}
                onClick={() => openEntry(entry.id)}>Leer entrada <span aria-hidden="true">→</span></button>
            </article>)}
            {selectedDay ? (count > byDayPageSize || dayOffset > 0) && <div className="journal-entry-actions" aria-label="Páginas del día">
              <button type="button" className="journal-secondary" disabled={!dayOffset} onClick={() => setDayOffset(dayOffset - byDayPageSize)}>Anterior</button>
              <button type="button" className="journal-secondary" disabled={count <= byDayPageSize} onClick={() => setDayOffset(dayOffset + byDayPageSize)}>Siguiente</button>
            </div> : <Pagination offset={criteria.offset} count={count} onChange={(offset) => setCriteria((previous) => ({ ...previous, offset }))} />}
          </> : <div className="journal-empty">
            <NavIcon name="mi-estudio" />
            <h4>{selectedDay ? "No hay entradas para este día" : criteria.text || criteria.reference_id || criteria.collection_id
              ? "No hay resultados con estos filtros" : "Todavía no hay entradas"}</h4>
            {!selectedDay && !criteria.text && !criteria.reference_id && !criteria.collection_id &&
              <button type="button" className="journal-secondary" onClick={writeEntry}>Escribir mi primera entrada</button>}
          </div>}</QueryState>
        </>}
      </div>
      <div className="journal-sidebar-area" inert={draftOpen || undefined}>
        <JournalSidebar revision={revision} selectedDay={selectedDay} references={related} onSelectDay={selectDay} onOpen={openEntry} />
      </div>
    </div>
  </section>;
}
