import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getMessages, sendMessage } from "./api";
import type { Message, MessageRequest } from "./api";

function mergeMessages(current: Message[], received: Message[]) {
  const rows = new Map(current.map((item) => [item.id, item]));
  for (const item of received) rows.set(item.id, item);
  return [...rows.values()].sort((left, right) => left.created_at.localeCompare(right.created_at) || left.id.localeCompare(right.id));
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
  const [error, setError] = useState("");
  const title = request.display_name || (request.username ? `@${request.username}` : "Miembro de la comunidad");

  useEffect(() => {
    const controller = new AbortController();
    let first = true;
    let inFlight = false;
    async function refresh() {
      if (inFlight || controller.signal.aborted || document.hidden) return;
      inFlight = true;
      try {
        const page = await getMessages(request.id, undefined, controller.signal);
        if (controller.signal.aborted) return;
        if (!page) {
          setItems([]);
          setUnavailable(true);
          controller.abort();
          return;
        }
        setItems((current) => mergeMessages(current, page.items));
        if (first) setBefore(page.next_before);
        first = false;
      } catch {
        if (first && !controller.signal.aborted) setError("No se pudieron cargar los mensajes.");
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
      const page = await getMessages(request.id, before);
      if (!page) {
        setItems([]);
        setUnavailable(true);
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
    if (!draft.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const message = await sendMessage(request.id, draft);
      if (!message) {
        setItems([]);
        setUnavailable(true);
        return;
      }
      setItems((current) => mergeMessages(current, [message]));
      setDraft("");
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
