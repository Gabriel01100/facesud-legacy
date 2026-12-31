import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import NavIcon from "../../components/NavIcon";
import { getCollections, getReferences, getScripturesById } from "../spiritual/api";
import { passageLabel } from "../spiritual/references";
import { activityLabels, getHistory, getSummary, pageSize, recordScripture } from "./api";
import type { Activity, Entry, EntryKind } from "./api";
import StudyEntries, { entryTitle } from "./StudyEntries";
import type { Library } from "./StudyEntries";
import StudyJournal from "./StudyJournal";
import StudyGoals from "./StudyGoals";
import StudyReminders from "./StudyReminders";
import StudyTalks from "./StudyTalks";
import { Pagination, QueryState, studyDate, useStudyQuery } from "./StudyControls";

const sections = {
  resumen: "Resumen", diario: "Diario espiritual", notas: "Mis notas", discursos: "Discursos", preguntas: "Mis preguntas",
  historial: "Historial", objetivos: "Mis objetivos", recordatorios: "Recordatorios",
} as const;
const primarySections = ["discursos", "diario", "preguntas", "lectura", "notas"] as const;
const moreSections = ["resumen", "historial", "objetivos", "recordatorios"] as const;

const sectionHelp: Record<keyof typeof sections, string> = {
  resumen: "Retomá tus entradas, notas y preguntas pendientes, y revisá el avance de tus objetivos.",
  diario: "Anotá en privado lo que aprendiste, sentiste o querés recordar de tu estudio. Podés vincular escrituras o colecciones.",
  notas: "Guardá ideas y reflexiones breves. Si la nota se relaciona con una escritura, podés vincularla a ese pasaje.",
  preguntas: "Guardá en privado las dudas que querés investigar. Cuando llegues a una conclusión, anotala y marcá la pregunta como investigada o respondida.",
  discursos: "Prepará tus discursos en privado y reuní las fuentes que querés citar.",
  historial: "Volvé a las lecturas y registros de tu actividad. Podés filtrar por fechas o tipo de actividad.",
  objetivos: "Definí una meta de estudio y registrá tus avances. Por ejemplo, completar cinco sesiones de lectura.",
  recordatorios: "Programá avisos dentro de nexud para retomar tu estudio. Elegí la fecha, la hora y si querés repetirlos.",
};
const entryKinds = { notas: "note", preguntas: "question" } as const;
const entrySections = { journal: "diario", note: "notas", question: "preguntas" } as const;

async function loadLibrary(signal: AbortSignal, referenceId?: number): Promise<Library> {
  const [references, collections, linked] = await Promise.all([
    getReferences(signal), getCollections(signal), getScripturesById(referenceId ? [referenceId] : [], signal),
  ]);
  return { references: [...references, ...linked.filter((ref) => !references.some((item) => item.id === ref.id))], collections };
}

function ActivityList({ items, library }: { items: Activity[]; library: Library }) {
  if (!items.length) return <p className="workspace-panel-copy">No hay actividades para mostrar.</p>;

  function link(item: Activity) {
    const id = item.target_id;
    switch (item.kind) {
      case "scripture_opened":
      case "favorite_saved": {
        const ref = library.references.find((record) => record.id === Number(id));
        if (ref) return <a href={ref.official_url} target="_blank" rel="noopener noreferrer"
          onClick={() => { void recordScripture(ref.id).catch(() => undefined); }}>{passageLabel(ref)}</a>;
        return null;
      }
      case "collection_opened":
      case "collection_updated": {
        const collection = library.collections.find((record) => record.id === id);
        return collection && <a href={`#espiritualidad/coleccion/${id}`}>{collection.name}</a>;
      }
      case "plan_started":
      case "plan_paused":
      case "plan_resumed":
      case "plan_completed":
      case "plan_canceled": return <a href={`#mi-estudio/lectura/intento/${id}`}>Ver plan de lectura</a>;
      case "milestone_completed": return <a href={`#mi-estudio/lectura/hito/${id}`}>Ver hito</a>;
      case "goal_completed": return <a href={`#mi-estudio/objetivos/${id}`}>Ver objetivo</a>;
      default: {
        const kind = item.kind.split("_")[0] as EntryKind;
        return <a href={`#mi-estudio/${entrySections[kind]}/${id}`}>Ver registro</a>;
      }
    }
  }

  return <ul className="study-activity">{items.map((item) => <li key={`${item.day}-${item.kind}-${item.target_id}`}>
    <time dateTime={item.day}>{studyDate(item.day)}</time>
    <strong>{activityLabels[item.kind]}</strong>{link(item)}
  </li>)}</ul>;
}

function History({ library, notesRevision }: { library: Library; notesRevision: number }) {
  const [filters, setFilters] = useState({ kind: "", start: "", end: "", offset: 0 });
  const [error, setError] = useState("");
  const load = useCallback((signal: AbortSignal) => getHistory(filters, signal), [filters]);
  const result = useStudyQuery(load, notesRevision);

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const start = String(form.get("start"));
    const end = String(form.get("end"));
    if (start && end && start > end) { setError("La fecha final debe ser posterior o igual a la inicial."); return; }
    setError("");
    setFilters({ kind: String(form.get("kind")), start, end, offset: 0 });
  }

  return <>
    <form className="study-filters spiritual-picker" onSubmit={apply}>
      <label>Tipo de actividad <select name="kind">
        <option value="">Todos los tipos</option>
        {Object.entries(activityLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Desde <input type="date" name="start" /></label>
      <label>Hasta <input type="date" name="end" /></label>
      <button className="feed-action">Aplicar filtros</button>
    </form>
    {error && <p className="feedback error" role="alert">{error}</p>}
    <QueryState result={result}>{(items) => <>
      <ActivityList items={items.slice(0, pageSize)} library={library} />
      <Pagination offset={filters.offset} count={items.length} onChange={(offset) => setFilters((current) => ({ ...current, offset }))} />
    </>}</QueryState>
  </>;
}

function Summary({ library, notesRevision }: { library: Library; notesRevision: number }) {
  const result = useStudyQuery(getSummary, notesRevision);
  const groups: { key: "journal" | "notes" | "questions"; title: string }[] = [
    { key: "journal", title: "Últimas entradas del diario" },
    { key: "notes", title: "Notas recientes" },
    { key: "questions", title: "Preguntas pendientes" },
  ];
  function entries(items: Entry[]) {
    return items.length ? <ul>{items.map((item) => <li key={item.id}>
      <a href={`#mi-estudio/${entrySections[item.kind]}/${item.id}`}>{entryTitle(item)}</a>
    </li>)}</ul> : <p className="workspace-panel-copy">Todavía no hay registros.</p>;
  }
  return <QueryState result={result}>{(summary) => <>
    <div className="study-summary">{groups.map((group) => <section className="spiritual-card" key={group.key}>
      <h3>{group.title}</h3>{entries(summary[group.key])}
    </section>)}
    <section className="spiritual-card">
      <h3>Objetivos activos</h3>
      {summary.goals.length ? <ul>{summary.goals.map((goal) => <li key={goal.id}>
        <a href={`#mi-estudio/objetivos/${goal.id}`}>{goal.title}</a> · {goal.progress} de {goal.target}
      </li>)}</ul> : <p className="workspace-panel-copy">Todavía no hay objetivos activos.</p>}
    </section></div>
    <section className="spiritual-card"><h3>Actividad reciente</h3><ActivityList items={summary.activity} library={library} /></section>
  </>}</QueryState>;
}

export default function StudyWorkspace({ path, notesRevision, onRemindersChange }: {
  path: string; notesRevision: number; onRemindersChange: () => void;
}) {
  const [page, id] = path.split("/");
  const section = Object.hasOwn(sections, page) ? page as keyof typeof sections : "discursos";
  const kind = Object.hasOwn(entryKinds, section) ? entryKinds[section as keyof typeof entryKinds] : undefined;
  const recordId = /^[0-9a-f-]{36}$/i.test(id ?? "") ? id : undefined;
  const referenceId = section === "notas" && /^[1-9][0-9]{0,9}$/.test(id ?? "") && Number(id) <= 2_147_483_647
    ? Number(id) : undefined;
  const load = useCallback((signal: AbortSignal) => loadLibrary(signal, referenceId), [referenceId]);
  const library = useStudyQuery(load);
  function studyLink(key: keyof typeof sections) {
    return <a className="feed-action" key={key} aria-current={key === section ? "page" : undefined}
      href={`#mi-estudio/${key}`}>{sections[key]}</a>;
  }

  return <>
    <nav className="community-sections study-sections study-navigation" aria-label="Secciones de Mi estudio">
      {primarySections.map((key) => key === "lectura" ? (
        <a className="feed-action" key={key} href="#mi-estudio/lectura" target="_blank" rel="noopener"
          title="Abre en una pestaña nueva">
          Planes de lectura <NavIcon name="abrir-pestana" />
          <span className="sr-only"> (abre en una pestaña nueva)</span>
        </a>
      ) : studyLink(key))}
      <details className="study-more" onKeyDown={(event) => {
        if (event.key !== "Escape" || !event.currentTarget.open) return;
        event.preventDefault();
        event.currentTarget.open = false;
        event.currentTarget.querySelector("summary")?.focus();
      }}>
        <summary className="feed-action"><NavIcon name="menu" /> Más</summary>
        <div className="study-more-links">{moreSections.map(studyLink)}</div>
      </details>
    </nav>
    {section === "diario" ? <QueryState result={library}>{(data) =>
      <StudyJournal library={data} initialEntryId={recordId} />
    }</QueryState> : <section className="workspace-panel spiritual-panel" aria-labelledby="personal-study-title" aria-describedby="study-section-help">
      <h2 id="personal-study-title">{sections[section]}</h2>
      <p id="study-section-help" className="workspace-panel-copy">{sectionHelp[section]}</p>
      {section === "discursos" && <StudyTalks selection={id === "nuevo" ? id : recordId} />}
      {section === "objetivos" && <StudyGoals initialGoalId={recordId} />}
      {section === "recordatorios" && <StudyReminders onChange={onRemindersChange} />}
      {(kind || section === "resumen" || section === "historial") && <QueryState result={library}>{(data) =>
        kind ? <StudyEntries kind={kind} library={data} initialEntryId={recordId} referenceId={referenceId} notesRevision={notesRevision} />
          : section === "historial" ? <History library={data} notesRevision={notesRevision} /> : <Summary library={data} notesRevision={notesRevision} />
      }</QueryState>}
    </section>}
  </>;
}
