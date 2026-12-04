import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { getMessages, sendMessage } from "./api";
import type { Message, MessageRequest } from "./api";

function sortableDate(value: string) {
  // The API sends UTC. Ensure second-aligned dates sort before fractional dates.
  return value.replace(/(?:\.(\d+))?Z$/, (_, fraction: string | undefined) => `.${(fraction ?? "").padEnd(6, "0")}Z`);
}

function mergeMessages(current: Message[], received: Message[]) {
  const rows = new Map(current.map((item) => [item.id, item]));
  for (const item of received) rows.set(item.id, item);
  return [...rows.values()].sort((left, right) => sortableDate(left.created_at).localeCompare(sortableDate(right.created_at)) || left.id.localeCompare(right.id));
}

export default function Conversation({ request, onClose }: {
  request: MessageRequest; onClose: () => void;
}) {
  const [items, setItems] = useState<Message[]>([]);
  const [before, setBefore] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [olderLoading, setOlderLoading] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const accessLost = useRef(false);
  const [error, setError] = useState("");
  const title = request.display_name || (request.username ? `@${request.username}` : "Miembro de la comunidad");

  function markUnavailable() {
    accessLost.current = true;
    setItems([]);
    setUnavailable(true);
  }

  useEffect(() => {
    const controller = new AbortController();
    let cursor: string | null | undefined;
    let inFlight = false;
    async function refresh() {
      if (inFlight || accessLost.current || controller.signal.aborted || document.hidden) return;
      inFlight = true;
      try {
        const page = await getMessages(request.id, { after: cursor, signal: controller.signal });
        if (controller.signal.aborted || accessLost.current) return;
        if (!page) {
          markUnavailable();
          controller.abort();
          return;
        }
        setItems((current) => mergeMessages(current, page.items));
        if (cursor === undefined) setBefore(page.next_before);
        cursor = page.items.at(-1)?.id ?? cursor ?? null;
        setError((current) => current === "No se pudieron cargar los mensajes." ? "" : current);
      } catch {
        if (cursor === undefined && !controller.signal.aborted && !accessLost.current) {
          setError("No se pudieron cargar los mensajes.");
        }
      } finally {
        inFlight = false;
      }
    }
    void refresh();
    const timer = window.setInterval(() => void refresh(), 4000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [request.id]);

  async function loadOlder() {
    if (!before) return;
    setOlderLoading(true);
    setError("");
    try {
      const page = await getMessages(request.id, { before });
      if (accessLost.current) return;
      if (!page) {
        markUnavailable();
        return;
      }
      setItems((current) => mergeMessages(current, page.items));
      setBefore(page.next_before);
    } catch {
      setError("No se pudieron cargar los mensajes anteriores.");
    } finally {
      setOlderLoading(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.trim() || busy || accessLost.current) return;
    const sentDraft = draft;
    setBusy(true);
    setError("");
    try {
      const message = await sendMessage(request.id, sentDraft);
      if (accessLost.current) return;
      if (!message) {
        markUnavailable();
        return;
      }
      setItems((current) => mergeMessages(current, [message]));
      setDraft((current) => current === sentDraft ? "" : current);
    } catch {
      setError("No se pudo enviar el mensaje.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="feed-section" aria-labelledby="conversation-title">
      <header className="feed-heading">
        <h2 id="conversation-title">{title}</h2>
        <button type="button" className="feed-action" onClick={onClose}>Volver a Mensajes</button>
      </header>
      {unavailable ? <p role="alert">La conversación ya no está disponible.</p> : (
        <>
          {error && <p role="alert" className="feedback error">{error}</p>}
          {before && (
            <button className="feed-action" type="button" disabled={olderLoading} onClick={() => void loadOlder()}>
              Ver mensajes anteriores
            </button>
          )}
          <ol className="conversation-messages" aria-label="Mensajes de la conversación">
            {items.map((item) => (
              <li key={item.id} className={item.is_mine ? "conversation-own" : undefined}>
                <span className="sr-only">{item.is_mine ? "Vos" : title}</span>
                <p>{item.body}</p>
                <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString("es-AR", {
                  dateStyle: "short", timeStyle: "short",
                })}</time>
              </li>
            ))}
          </ol>
          <form className="feed-comment-form" onSubmit={(event) => void submit(event)}>
            <label className="sr-only" htmlFor="conversation-message">Escribí un mensaje</label>
            <input id="conversation-message" value={draft} onChange={(event) => setDraft(event.target.value)} maxLength={2000} required />
            <button type="submit" disabled={busy || !draft.trim()}>Enviar</button>
          </form>
        </>
      )}
    </section>
  );
}
