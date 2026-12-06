import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import PrivateImage from "../../components/PrivateImage";
import { clearPeopleHistory, findPeople, getPeopleHistory } from "./api";
import type { PersonResult } from "./api";

export default function PeopleSearch() {
  const [draft, setDraft] = useState("");
  const [term, setTerm] = useState("");
  const [people, setPeople] = useState<PersonResult[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const [historyRevision, setHistoryRevision] = useState(0);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    const request = new AbortController();
    void getPeopleHistory(request.signal).then((items) => {
      if (!request.signal.aborted) setHistory(items);
    }).catch(() => undefined);
    return () => request.abort();
  }, [historyRevision]);

  async function clearHistory() {
    setError("");
    try {
      await clearPeopleHistory();
      setHistory([]);
      setHistoryRevision((current) => current + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo borrar el historial.");
    }
  }

  async function load(query: string, offset: number) {
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setLoading(true);
    setError("");
    if (offset === 0) {
      setTerm(query);
      setPeople([]);
      setNext(null);
    }
    try {
      const page = await findPeople(query, offset, request.signal);
      if (request.signal.aborted) return;
      setPeople((current) => offset === 0 ? page.items : [
        ...current, ...page.items.filter((person) => !current.some((previous) => previous.id === person.id)),
      ]);
      setNext(page.next_offset);
      if (offset === 0) setHistoryRevision((current) => current + 1);
    } catch (cause) {
      if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo completar la búsqueda.");
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = draft.trim();
    if (query.replace(/^@/, "").trim().length < 2) {
      setError("Escribí al menos dos caracteres.");
      return;
    }
    void load(query, 0);
  }

  return <section className="workspace-panel people-search" aria-label="Buscador de personas">
    <form className="profile-form" role="search" onSubmit={submit}>
      <label htmlFor="person-search">Nombre o @usuario</label>
      <div className="people-search-fields">
        <input id="person-search" type="search" value={draft} onChange={(event) => setDraft(event.target.value)}
          placeholder="Ej. Ana Pérez o @ana_perez" maxLength={60} aria-describedby="people-search-hint" required />
        <button type="submit" className="primary-button" disabled={loading}>Buscar</button>
      </div>
      <p id="people-search-hint" className="profile-field-hint">Podés buscar por nombre, apellido o @usuario.</p>
    </form>
    {history.length > 0 && <section aria-labelledby="people-history-title" className="people-history">
      <h2 id="people-history-title">Búsquedas recientes</h2>
      <ul>{history.map((item) => <li key={item}>
        <button className="feed-action" type="button" disabled={loading} onClick={() => {
          setDraft(item);
          void load(item, 0);
        }}>{item}</button>
      </li>)}</ul>
      <button className="text-button" type="button" disabled={loading} onClick={() => void clearHistory()}>Borrar historial</button>
    </section>}
    {loading && <p role="status">Buscando…</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
    {term && !loading && !error && !people.length && <p role="status">No encontramos personas con ese nombre o usuario.</p>}
    {people.length > 0 && <ul className="management-list" aria-label="Personas encontradas">
      {people.map((person) => (
        <li key={person.id}>
          <a className="people-result" href={`#perfil/person/${person.id}`}>
            {person.avatar_url && <div className="feed-author-mark">
              <PrivateImage url={person.avatar_url} alt="" width={38} height={38} />
            </div>}
            <span><strong>{person.display_name || `@${person.username}`}</strong>
              {person.display_name && person.username && <small>@{person.username}</small>}</span>
          </a>
        </li>
      ))}
    </ul>}
    {next !== null && <button type="button" className="feed-action" disabled={loading}
      onClick={() => void load(term, next)}>Ver más personas</button>}
  </section>;
}
