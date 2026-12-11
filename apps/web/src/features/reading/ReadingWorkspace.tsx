import { useCallback, useRef, useState } from "react";
import type { FormEvent } from "react";
import { getCollections, getFavorites, getReferences } from "../spiritual/api";
import { passageLabel } from "../spiritual/references";
import { getGoals, pageSize } from "../study/api";
import { message, Pagination, QueryState, studyDate, todayInStudyZone, useStudyQuery } from "../study/StudyControls";
import { ReminderForm } from "../study/StudyReminders";
import {
  cadenceLabels, deletePlan, getPlan, getRun, getRunByStep, linkGoal, listPlans, listRuns, restartPlan,
  runAction, saveReadingReminder, startPlan, stateLabels,
} from "./api";
import type { Detail, Plan, Run, RunStatus } from "./api";
import PlanForm from "./PlanForm";
import ReadingStep, { stepStates } from "./ReadingStep";

const root = "#mi-estudio/lectura";
const categoryLabels = { personal: "Plan personal", facesud: "Plan de nexud · referencias oficiales", official: "Plan oficial" };
const runUrl = (id: string) => `${root}/intento/${id}`;
const planUrl = (id: string) => `${root}/plan/${id}`;

async function loadLibrary(signal: AbortSignal) {
  const [references, collections, favorites] = await Promise.all([getReferences(signal), getCollections(signal), getFavorites(signal)]);
  return { references, collections, favorites };
}
type Library = Awaited<ReturnType<typeof loadLibrary>>;

function PlanOverview({ plan, library }: { plan: Plan; library: Library }) {
  const ids = [...new Set(plan.milestones.flatMap((item) => item.reference_ids))];
  const references = ids.flatMap((id) => library.references.filter((ref) => ref.id === id));
  return <>
    <p className="workspace-panel-copy">{categoryLabels[plan.category]} · {plan.estimated_days} días estimados · {plan.milestones.length} hitos</p>
    {plan.description && <p className="study-text">{plan.description}</p>}
    {references.length > 0 && <p className="workspace-panel-copy">{references.map(passageLabel).join(" · ")}</p>}
  </>;
}

function PlanList({ mine, library }: { mine: boolean; library: Library }) {
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => listPlans(mine, offset, signal), [mine, offset]);
  const result = useStudyQuery(load);
  return <QueryState result={result}>{(plans) => <>
    {!plans.length && <p className="workspace-panel-copy">{mine ? "Todavía no creaste planes personales." : "Todavía no hay planes en el catálogo."}</p>}
    <div className="spiritual-list">{plans.slice(0, pageSize).map((plan) => <article className="spiritual-card" key={plan.id}>
      <h3>{plan.title}</h3><PlanOverview plan={plan} library={library} />
      <a href={planUrl(plan.id)}>Ver plan</a>
    </article>)}</div>
    <Pagination offset={offset} count={plans.length} onChange={setOffset} />
  </>}</QueryState>;
}

function RunCard({ run }: { run: Run }) {
  return <article className="spiritual-card study-list-item">
    <h3><a href={runUrl(run.id)}>{run.title}</a></h3>
    <span>{stateLabels[run.status]} · {run.completed_count} de {run.total} hitos</span>
    {run.next_step && <span>Próximo: {run.next_step.title} · {studyDate(run.next_step.scheduled_date)}
      {run.next_step.overdue && " · Atrasado"}</span>}
    {run.last_completed && <span>Último avance: {run.last_completed.title}</span>}
  </article>;
}

function RunList({ summary = false }: { summary?: boolean }) {
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState<RunStatus | "">("");
  const load = useCallback(async (signal: AbortSignal) => {
    if (!summary) return listRuns(filter, offset, signal);
    const [active, completed] = await Promise.all([listRuns("active", 0, signal), listRuns("completed", 0, signal)]);
    return [...active.slice(0, 4), ...completed.slice(0, 4)];
  }, [filter, offset, summary]);
  const result = useStudyQuery(load);
  return <>
    {!summary && <div className="spiritual-picker"><label htmlFor="reading-run-filter">Estado del intento</label>
      <select id="reading-run-filter" value={filter} onChange={(event) => { setFilter(event.target.value as RunStatus | ""); setOffset(0); }}>
        <option value="">Todos</option>
        {Object.entries(stateLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </div>}
    <QueryState result={result}>{(runs) => <>
      {!runs.length && <p className="workspace-panel-copy">Todavía no hay intentos para mostrar.</p>}
      <div className="spiritual-list">{runs.slice(0, pageSize).map((run) => <RunCard key={run.id} run={run} />)}</div>
      {!summary && <Pagination offset={offset} count={runs.length} onChange={setOffset} />}
    </>}</QueryState>
  </>;
}

function DefinitionView({ id, library }: { id: string; library: Library }) {
  const load = useCallback((signal: AbortSignal) => getPlan(id, signal), [id]);
  const result = useStudyQuery(load);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const date = String(new FormData(event.currentTarget).get("date")) || null;
    setBusy(true);
    setError("");
    try { window.location.hash = runUrl((await startPlan(id, date)).id); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!window.confirm("¿Eliminar este borrador de plan?")) return;
    setBusy(true);
    try { await deletePlan(id); window.location.hash = `${root}/mis-planes`; }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }

  return <QueryState result={result}>{(plan) => editing ?
    <PlanForm plan={plan} references={library.references} onSave={() => { setEditing(false); result.reload(); }}
      onCancel={() => setEditing(false)} /> : <>
      <h3>{plan.title}</h3>
      <PlanOverview plan={plan} library={library} />
      {plan.objective && <p>Objetivo: {plan.objective}</p>}
      <p>{cadenceLabels[plan.frequency]}</p>
      {plan.source_url && <a href={plan.source_url} target="_blank" rel="noopener noreferrer">Abrir fuente del plan oficial</a>}
      <ol className="reading-milestones">{plan.milestones.map((item, index) => <li key={index}>
        <strong>{item.title}</strong>{item.description && <p>{item.description}</p>}
      </li>)}</ol>
      {error && <p role="alert" className="feedback error">{error}</p>}
      {plan.milestones.length === 0 ? <p className="workspace-panel-copy">Agregá un hito para iniciar este plan.</p>
        : <form className="spiritual-actions reading-date" onSubmit={submit}>
        <label>Fecha de inicio <input name="date" type="date" defaultValue={plan.preferred_start ?? todayInStudyZone()} disabled={busy} /></label>
        <button className="primary-button" disabled={busy}>Iniciar o ver mi intento</button>
      </form>}
      {plan.editable && <div className="spiritual-actions">
        <button className="feed-action" disabled={busy} onClick={() => setEditing(true)}>Editar plan e hitos</button>
        <button className="feed-action" disabled={busy} onClick={() => void remove()}>Eliminar borrador</button>
      </div>}
    </>
  }</QueryState>;
}

function GoalPicker({ run, onLink }: { run: Detail; onLink: (id: string | null) => Promise<void> }) {
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback((signal: AbortSignal) => getGoals(offset, signal), [offset]);
  const result = useStudyQuery(load);
  async function link(id: string | null) {
    setBusy(true);
    setError("");
    try { await onLink(id); }
    catch (cause) { setError(message(cause)); }
    finally { setBusy(false); }
  }
  return <div className="spiritual-list">
    <p className="workspace-panel-copy">Podés vincular un objetivo activo sin avances con una meta de {run.total} hitos.</p>
    <QueryState result={result}>{(goals) => {
      const eligible = goals.slice(0, pageSize).filter((goal) => goal.status === "active" && goal.progress === 0 &&
        goal.target === run.total && !goal.reading_run_id);
      return <>
        {eligible.length > 0 ? <div className="spiritual-picker">
          <label htmlFor="reading-goal">Objetivo existente</label>
          <select id="reading-goal" value={selected} disabled={busy} onChange={(event) => setSelected(event.target.value)}>
            <option value="">Seleccioná un objetivo</option>
            {eligible.map((goal) => <option key={goal.id} value={goal.id}>{goal.title}</option>)}
          </select>
          <button className="feed-action" disabled={busy || !selected} onClick={() => void link(selected)}>Vincular objetivo</button>
        </div> : <p className="workspace-panel-copy">No hay objetivos compatibles en esta página.</p>}
        <Pagination offset={offset} count={goals.length} onChange={(value) => { setSelected(""); setOffset(value); }} />
      </>;
    }}</QueryState>
    <div className="spiritual-actions"><button className="feed-action" disabled={busy} onClick={() => void link(null)}>
      Crear objetivo asociado
    </button></div>
    {error && <p className="feedback error" role="alert">{error}</p>}
  </div>;
}

function RunBody({ initial, selectedStep, library, onRemindersChange }: {
  initial: Detail; selectedStep?: string; library: Library; onRemindersChange: () => void;
}) {
  const [run, setRun] = useState(initial);
  const [favorites, setFavorites] = useState(() => library.favorites.map((ref) => ref.id));
  const [open, setOpen] = useState(selectedStep ?? initial.next_step?.id);
  const [filter, setFilter] = useState("all");
  const [goalPicker, setGoalPicker] = useState(false);
  const [reminderForm, setReminderForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const currentStep = run.steps.find((step) => step.id === open);
  const pagedSteps = [...run.steps].sort((first, second) =>
    first.scheduled_date.localeCompare(second.scheduled_date) || first.position - second.position,
  ).filter((step) => filter === "all" || (filter === "overdue" && step.overdue) ||
    (filter === "pending" && step.status !== "completed") || filter === step.status);
  const ongoing = run.status === "active" || run.status === "paused";

  async function mutate(action: () => Promise<Detail>) {
    if (pending.current) throw new Error("Esperá a que se guarde el cambio anterior.");
    pending.current = true;
    setBusy(true);
    try {
      const result = await action();
      setRun(result);
      onRemindersChange();
      return result;
    } finally { pending.current = false; setBusy(false); }
  }

  async function act(action: "pause" | "resume" | "cancel") {
    if (action === "cancel" && !window.confirm("¿Cancelar este intento? Su avance quedará en el historial.")) return;
    setError("");
    try { await mutate(() => runAction(run.id, action)); }
    catch (cause) { setError(message(cause)); }
  }

  async function restart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const date = String(new FormData(event.currentTarget).get("date")) || null;
    setError("");
    try { window.location.hash = runUrl((await mutate(() => restartPlan(run.id, date))).id); }
    catch (cause) { setError(message(cause)); }
  }

  return <>
    <h3>{run.title}</h3>
    {run.description && <p className="study-text">{run.description}</p>}
    {run.objective && <p>Objetivo: {run.objective}</p>}
    <p>{stateLabels[run.status]} · Inicio {studyDate(run.start_date)} · Fin estimado {studyDate(run.estimated_end)}</p>
    <label className="study-progress" htmlFor="reading-run-progress">Progreso: {run.completed_count} de {run.total} hitos</label>
    <progress id="reading-run-progress" value={run.completed_count} max={run.total} />
    {error && <p className="feedback error" role="alert">{error}</p>}
    {ongoing ? <div className="spiritual-actions">
      <button className="feed-action" disabled={busy} onClick={() => void act(run.status === "active" ? "pause" : "resume")}>
        {run.status === "active" ? "Pausar plan" : "Reanudar plan"}
      </button>
      <button className="feed-action" disabled={busy} onClick={() => void act("cancel")}>Cancelar intento</button>
    </div> : <form className="reading-date spiritual-actions" onSubmit={restart}>
      <label>Fecha del nuevo intento <input name="date" type="date" defaultValue={todayInStudyZone()} disabled={busy} /></label>
      <button className="feed-action" disabled={busy}>Reiniciar y conservar historial</button>
    </form>}
    <section className="spiritual-card spiritual-list" aria-labelledby="reading-calendar">
      <h3 id="reading-calendar">Calendario de lectura</h3>
      <div className="spiritual-picker"><label htmlFor="reading-calendar-filter">Ver hitos</label>
        <select id="reading-calendar-filter" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option value="all">Todos</option><option value="pending">Pendientes y en progreso</option>
          <option value="overdue">Atrasados</option><option value="completed">Completados</option>
        </select>
      </div>
      {run.next_step && <p className="workspace-panel-copy">Próximo hito: {run.next_step.title} · {studyDate(run.next_step.scheduled_date)}</p>}
      {pagedSteps.length > 0 ? <ul className="reading-calendar-list">{pagedSteps.map((step) => <li key={step.id}>
        <div><strong>{step.title}</strong><span><time dateTime={step.scheduled_date}>{studyDate(step.scheduled_date)}</time>
          {" · "}{stepStates[step.status]}{step.overdue && " · Atrasado"}</span></div>
        <button className="feed-action" aria-expanded={open === step.id} aria-controls="reading-open-step"
          onClick={() => setOpen(open === step.id ? undefined : step.id)}>{open === step.id ? "Cerrar hito" : "Abrir hito"}</button>
      </li>)}</ul> : <p className="workspace-panel-copy">No hay hitos en este estado.</p>}
    </section>
    <div id="reading-open-step">
      {currentStep && <ReadingStep key={currentStep.id} step={currentStep} run={run} references={library.references}
        collections={library.collections} favorites={favorites} mutate={mutate}
        onFavorite={(id, saved) => setFavorites((current) => saved ? [...new Set([...current, id])] : current.filter((item) => item !== id))} />}
    </div>
    <section className="spiritual-card spiritual-list">
      <h3>Objetivo relacionado</h3>
      {run.goal_id ? <a href={`#mi-estudio/objetivos/${run.goal_id}`}>Ver objetivo en Mi estudio</a> : ongoing && <div>
        <button className="feed-action" aria-expanded={goalPicker} onClick={() => setGoalPicker(!goalPicker)}>Vincular o crear objetivo</button>
        {goalPicker && <GoalPicker run={run} onLink={async (id) => { await mutate(() => linkGoal(run.id, id)); }} />}
      </div>}
      {!run.goal_id && !ongoing && <p className="workspace-panel-copy">Este intento quedó sin objetivo asociado.</p>}
    </section>
    <section className="spiritual-card spiritual-list">
      <h3>Recordatorio de lectura</h3>
      {run.reminder && <p>{run.reminder.enabled ? "Activado" : "Desactivado"} · {run.reminder.at_time.slice(0, 5)} · <a href="#mi-estudio/recordatorios">Mis recordatorios</a></p>}
      {ongoing && <div><button className="feed-action" disabled={busy || reminderForm} onClick={() => setReminderForm(true)}>
        {run.reminder ? "Editar recordatorio" : "Configurar recordatorio"}
      </button></div>}
      {ongoing && reminderForm && <ReminderForm title={run.title} reminder={run.reminder ?? undefined}
        onPersist={(draft) => mutate(() => saveReadingReminder(run.id, draft))}
        onSave={() => setReminderForm(false)} onCancel={() => setReminderForm(false)} />}
      {!ongoing && <p className="workspace-panel-copy">Los avisos aparecen mientras el intento está activo.</p>}
    </section>
  </>;
}

function RunView({ id, fromStep, library, onRemindersChange }: {
  id: string; fromStep: boolean; library: Library; onRemindersChange: () => void;
}) {
  const load = useCallback((signal: AbortSignal) => (fromStep ? getRunByStep : getRun)(id, signal), [id, fromStep]);
  const result = useStudyQuery(load);
  return <QueryState result={result}>{(run) => <RunBody initial={run} selectedStep={fromStep ? id : undefined}
    library={library} onRemindersChange={onRemindersChange} />}</QueryState>;
}

const pages = { resumen: "Resumen", "mis-planes": "Mis planes", explorar: "Explorar", crear: "Crear plan" } as const;
const pageHelp: Record<keyof typeof pages, string> = {
  resumen: "Retomá tus planes activos y consultá cuáles completaste. Cada hito es un paso de lectura con una o más escrituras.",
  "mis-planes": "Abrí un intento para ver tu progreso. Cada vez que empezás de nuevo un plan, se crea un intento con su propio calendario.",
  explorar: "Buscá un recorrido en el catálogo, revisá sus lecturas y elegí cuándo empezar.",
  crear: "Armá un plan privado y elegí el ritmo de lectura. Podés agregar los hitos más adelante.",
};

export default function ReadingWorkspace({ path, onRemindersChange }: { path: string; onRemindersChange: () => void }) {
  const [segment, id] = path.split("/");
  const detail = /^[0-9a-f-]{36}$/i.test(id ?? "") && ["plan", "intento", "hito"].includes(segment);
  const page = Object.hasOwn(pages, segment) ? segment as keyof typeof pages : "resumen";
  const library = useStudyQuery(loadLibrary);
  return <>
    <nav className="community-sections study-sections" aria-label="Planes de lectura">
      <a className="feed-action" href="#mi-estudio">Volver a Mi estudio</a>
      {Object.entries(pages).map(([key, label]) => <a className="feed-action" key={key}
        aria-current={!detail && page === key ? "page" : undefined} href={`${root}/${key}`}>{label}</a>)}
    </nav>
    <section className="workspace-panel spiritual-panel reading-panel" aria-labelledby="reading-title" aria-describedby="reading-page-help">
      <h2 id="reading-title">{detail ? "Detalle del plan" : pages[page]}</h2>
      <p id="reading-page-help" className="workspace-panel-copy">{detail
        ? segment === "plan"
          ? "Revisá los hitos del plan y elegí la fecha para iniciar tu recorrido personal."
          : "Cada hito reúne las escrituras de un paso. Abrilo para marcar qué estudiaste, guardar una nota y registrar el avance."
        : pageHelp[page]}</p>
      <QueryState result={library}>{(data) => detail ? (segment === "plan" ? <DefinitionView id={id} library={data} />
        : <RunView id={id} fromStep={segment === "hito"} library={data} onRemindersChange={onRemindersChange} />) :
        <>
          {page === "resumen" && <><RunList summary /><a href={`${root}/mis-planes`}>Ver todos mis planes</a></>}
          {page === "mis-planes" && <><RunList /><h3>Definiciones personales</h3><PlanList mine library={data} /></>}
          {page === "explorar" && <PlanList mine={false} library={data} />}
          {page === "crear" && <PlanForm references={data.references}
            onSave={(plan) => { window.location.hash = planUrl(plan.id); }}
            onCancel={() => { window.location.hash = `${root}/mis-planes`; }} />}
        </>
      }</QueryState>
    </section>
  </>;
}
