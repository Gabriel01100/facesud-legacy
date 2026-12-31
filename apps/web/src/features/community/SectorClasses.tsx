import { identityLabel } from "../profile/identity";
import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import { message, Pagination, QueryState, studyDate, useStudyQuery } from "../study/StudyControls";
import { pageSize } from "../study/api";

type Topic = { id: string; title: string; class_date: string; body: string; author: string; is_mine: boolean };
type Member = { id: string; username: string | null; display_name: string | null };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(path), init);
  if (!response.ok) {
    const problem = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof problem?.detail === "string" ? problem.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function post(data: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

function ClassMembers({ path, onChange }: { path: string; onChange: () => void }) {
  const load = useCallback((signal: AbortSignal) => request<Member[]>(`${path}/members`, { signal }), [path]);
  const result = useStudyQuery(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function change(init: RequestInit, id?: string) {
    setBusy(true);
    setError("");
    try {
      await request<void>(`${path}/members${id ? `/${id}` : ""}`, init);
      result.reload();
      onChange();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void change(post({ username: new FormData(event.currentTarget).get("username") }));
  }

  return <details className="class-access">
    <summary>Administrar acceso a los temas</summary>
    {error && <p className="feedback error" role="alert">{error}</p>}
    <QueryState result={result}>{(members) => <>
      <form className="profile-form class-add-member" onSubmit={add}>
        <label>Usuario de la comunidad <input name="username" placeholder="@usuario" maxLength={25} required /></label>
        <button className="feed-action" disabled={busy}>Dar acceso</button>
      </form>
      {members.length === 0 ? <p>Todavía no hay integrantes con acceso.</p> :
        <ul className="class-members">{members.map((member) => <li key={member.id}>
          <span>{identityLabel(member) || "Cuenta sin nombre visible"}</span>
          <button type="button" className="text-button" disabled={busy}
            onClick={() => void change({ method: "DELETE" }, member.id)}>Quitar acceso</button>
        </li>)}</ul>}
    </>}</QueryState>
  </details>;
}

export default function SectorClasses({ unitId, sectorId, sectorName, reviewer }: {
  unitId: string; sectorId: string; sectorName: string; reviewer: boolean;
}) {
  const path = `/api/v1/community/units/${unitId}/sectors/${sectorId}/classes`;
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => request<Topic[]>(`${path}?offset=${offset}`, { signal }), [path, offset]);
  const result = useStudyQuery(load);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await request<Topic>(path, post(Object.fromEntries(fields)));
      setOpen(false);
      setOffset(0);
      result.reload();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!window.confirm("¿Eliminar este tema del sector?")) return;
    setBusy(true);
    setError("");
    try {
      await request<void>(`${path}/${id}`, { method: "DELETE" });
      setOffset(0);
      result.reload();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  return <section className="class-board" aria-labelledby="class-topics-title">
    <header className="class-board-header">
      <div><h2 id="class-topics-title">Temas de la próxima clase</h2><p>{sectorName} · Solo integrantes con acceso</p></div>
      {result.data && <button type="button" className="primary-button" aria-expanded={open}
        onClick={() => setOpen(!open)}>{open ? "Cerrar formulario" : "Compartir tema"}</button>}
    </header>
    {reviewer && <ClassMembers path={path} onChange={result.reload} />}
    {error && <p className="feedback error" role="alert">{error}</p>}
    <QueryState result={result}>{(topics) => <>
      {open && <form className="profile-form class-compose" onSubmit={publish}>
        <label>Tema <input name="title" required maxLength={120} /></label>
        <label>Fecha de la clase <input type="date" name="class_date" required /></label>
        <label>Material o puntos para preparar <textarea name="body" rows={4} maxLength={4000} /></label>
        <button className="primary-button" disabled={busy}>Publicar en {sectorName}</button>
      </form>}
      {topics.length === 0 && <p className="class-empty">Todavía no se compartieron temas en este sector.</p>}
      <ol className="class-timeline">{topics.slice(0, pageSize).map((topic) => <li key={topic.id}>
        <time dateTime={topic.class_date}>{studyDate(topic.class_date)}</time>
        <article>
          <h3>{topic.title}</h3><small>{topic.author}</small>
          {topic.body && <p>{topic.body}</p>}
          {topic.is_mine && <button type="button" className="text-button" disabled={busy}
            onClick={() => void remove(topic.id)}>Eliminar tema</button>}
        </article>
      </li>)}</ol>
      <Pagination offset={offset} count={topics.length} onChange={setOffset} />
    </>}</QueryState>
  </section>;
}
