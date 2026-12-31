import { useCallback, useId, useState } from "react";
import { passageLabel } from "../spiritual/references";
import type { Scripture } from "../spiritual/references";
import { getEntry, getHistory, pageSize, recordScripture } from "./api";
import type { Entry } from "./api";
import { entryTitle } from "./StudyEntries";
import { QueryState, studyDate, todayInStudyZone, useStudyQuery } from "./StudyControls";

const monthLabel = new Intl.DateTimeFormat("es-AR", { month: "long", year: "numeric", timeZone: "UTC" });
const weekdays = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];

function monthStart(month: string) {
  return new Date(`${month}-01T12:00:00Z`);
}

function monthShift(month: string, amount: number) {
  const date = monthStart(month);
  date.setUTCMonth(date.getUTCMonth() + amount);
  return date.toISOString().slice(0, 7);
}

function lastDay(month: string) {
  const date = monthStart(monthShift(month, 1));
  date.setUTCDate(0);
  return date.getUTCDate();
}

async function readMonth(month: string, signal: AbortSignal) {
  const days = new Set<string>();
  const start = `${month}-01`;
  const end = `${month}-${lastDay(month)}`;
  for (let offset = 0; ; offset += pageSize) {
    const rows = await getHistory({ kind: "journal_created", start, end, offset }, signal);
    for (const row of rows.slice(0, pageSize)) days.add(row.day);
    if (rows.length <= pageSize) return days;
  }
}

export function JournalPassage({ reference }: { reference: Scripture }) {
  return <a href={reference.official_url} target="_blank" rel="noopener noreferrer"
    onClick={() => { void recordScripture(reference.id).catch(() => undefined); }}>
    {passageLabel(reference)} <span aria-hidden="true">↗</span>
  </a>;
}

function Calendar({ revision, selectedDay, onSelectDay }: {
  revision: number; selectedDay: string; onSelectDay: (day: string) => void;
}) {
  const today = todayInStudyZone();
  const latestMonth = today.slice(0, 7);
  const [month, setMonth] = useState(selectedDay.slice(0, 7) || latestMonth);
  const heading = useId();
  const load = useCallback((signal: AbortSignal) => readMonth(month, signal), [month]);
  const result = useStudyQuery(load, revision);
  const first = monthStart(month);
  const blanks = (first.getUTCDay() + 6) % 7;
  return <section className="journal-margin-panel" aria-labelledby={heading}>
    <h3 id={heading}>Calendario</h3>
    <div className="journal-month">
      <button type="button" className="journal-icon-button" aria-label="Mes anterior"
        onClick={() => setMonth((previous) => monthShift(previous, -1))}>‹</button>
      <strong aria-live="polite">{monthLabel.format(first)}</strong>
      <button type="button" className="journal-icon-button" aria-label="Mes siguiente" disabled={month >= latestMonth}
        onClick={() => setMonth((previous) => monthShift(previous, 1))}>›</button>
    </div>
    <div className="journal-week" aria-hidden="true">{weekdays.map((day) => <span key={day}>{day}</span>)}</div>
    <div className="journal-days" aria-label={`Días de ${monthLabel.format(first)}`}>
      {Array.from({ length: blanks }, (_, index) => <span key={`blank-${index}`} aria-hidden="true" />)}
      {Array.from({ length: lastDay(month) }, (_, index) => {
        const day = index + 1;
        const value = `${month}-${String(day).padStart(2, "0")}`;
        return result.data?.has(value) ? <button className="journal-day journal-day-entry" type="button" key={day}
          aria-label={`Ver entradas del ${studyDate(value)}`} aria-pressed={selectedDay === value}
          aria-current={value === today ? "date" : undefined} onClick={() => onSelectDay(value)}>{day}</button>
          : <span className="journal-day" key={day} aria-current={value === today ? "date" : undefined}>{day}</span>;
      })}
    </div>
    <QueryState result={result}>{(days) => <p className="journal-muted journal-calendar-key">
      {days.size ? <><span aria-hidden="true" /> Días con entradas</> : "Todavía no hay entradas en este mes."}
    </p>}</QueryState>
  </section>;
}

async function loadMemories(signal: AbortSignal) {
  const year = Number(todayInStudyZone().slice(0, 4));
  const rows = await getHistory({
    kind: "journal_created", start: "", end: `${year - 1}-12-31`, offset: 0,
  }, signal, 2);
  return Promise.all(rows.map((row) => getEntry(row.target_id, signal)));
}

export default function JournalSidebar({ revision, selectedDay, references, onSelectDay, onOpen }: {
  revision: number; selectedDay: string; references: Scripture[];
  onSelectDay: (day: string) => void; onOpen: (id: string) => void;
}) {
  const memories = useStudyQuery(loadMemories, revision);
  return <aside className="journal-margin" id="journal-calendar" tabIndex={-1} aria-label="Calendario, recuerdos y escrituras">
    <Calendar revision={revision} selectedDay={selectedDay} onSelectDay={onSelectDay} />
    <section className="journal-margin-panel journal-memories" aria-labelledby="journal-memories-title">
      <h3 id="journal-memories-title">Recuerdos</h3>
      <QueryState result={memories}>{(items) => items.length ? <ul>
        {items.map((entry: Entry) => <li key={entry.id}>
          <time dateTime={entry.created_at}>{studyDate(entry.created_at)}</time>
          <button type="button" onClick={() => onOpen(entry.id)}>{entryTitle(entry)}</button>
          <p className="journal-preview">{entry.body}</p>
        </li>)}
      </ul> : <p className="journal-muted">Las entradas de años anteriores van a aparecer acá.</p>}</QueryState>
    </section>
    <section className="journal-margin-panel journal-margin-scriptures" aria-labelledby="journal-passages-title">
      <h3 id="journal-passages-title">Escrituras relacionadas</h3>
      {references.length ? <ul>{references.map((reference) =>
        <li key={reference.id}><JournalPassage reference={reference} /></li>
      )}</ul> : <p className="journal-muted">Vinculá un pasaje a una entrada para tenerlo a mano.</p>}
    </section>
  </aside>;
}
