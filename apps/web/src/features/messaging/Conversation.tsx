import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { getMessages, markMessagesRead, sendMessage } from "./api";
import type { Message, MessageRequest } from "./api";
import { conversationName } from "./ConversationIdentity";

const hourFormat = new Intl.DateTimeFormat("es-AR", { timeStyle: "short" });
const dayFormat = new Intl.DateTimeFormat("es-AR", { dateStyle: "medium" });

function MessageTime({ value }: { value: string }) {
  const date = new Date(value);
  return <span className="conversation-timestamp">
    <time dateTime={value}><span className="sr-only">{dayFormat.format(date)}, </span>{hourFormat.format(date)}</time>
    <span className="conversation-date" aria-hidden="true">{dayFormat.format(date)}</span>
  </span>;
}

function sortableDate(value: string) {
  // The API sends UTC. Ensure second-aligned dates sort before fractional dates.
  return value.replace(/(?:\.(\d+))?Z$/, (_, fraction: string | undefined) => `.${(fraction ?? "").padEnd(6, "0")}Z`);
}

function mergeMessages(current: Message[], received: Message[]) {
  const rows = new Map(current.map((item) => [item.id, item]));
  for (const item of received) rows.set(item.id, { ...item, is_read: item.is_read || Boolean(rows.get(item.id)?.is_read) });
  return [...rows.values()].sort((left, right) => sortableDate(left.created_at).localeCompare(sortableDate(right.created_at)) || left.id.localeCompare(right.id));
}

export default function Conversation({ request, compact, onUnavailable, onActivityChanged }: {
  request: MessageRequest; compact: boolean; onUnavailable: () => void; onActivityChanged: () => void;
}) {
  const inputId = useId();
  const [seenId, setSeenId] = useState<string | null>(null);
  const messageList = useRef<HTMLOListElement>(null);
  const followBottom = useRef(true);
  const olderPosition = useRef<{ height: number; top: number } | null>(null);
  const pendingRead = useRef(new Set<string>());
  const [items, setItems] = useState<Message[]>([]);
  const [before, setBefore] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [olderLoading, setOlderLoading] = useState(false);
  const accessLost = useRef(false);
  const [error, setError] = useState("");
  const title = conversationName(request);

  const markUnavailable = useCallback(() => {
    accessLost.current = true;
    onUnavailable();
  }, [onUnavailable]);

  useEffect(() => {
    const controller = new AbortController();
    let cursor: string | null | undefined;
    let inFlight = false;
    let failures = 0;
    let timer: ReturnType<typeof window.setTimeout>;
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
        failures = 0;
        setItems((current) => mergeMessages(current, page.items));
        setSeenId(page.seen_message_id);
        if (cursor === undefined) setBefore(page.next_before);
        cursor = page.items.at(-1)?.id ?? cursor ?? null;
        setError((current) => current === "No se pudieron cargar los mensajes." ? "" : current);
      } catch {
        failures = Math.min(failures + 1, 3);
        if (cursor === undefined && !controller.signal.aborted && !accessLost.current) {
          setError("No se pudieron cargar los mensajes.");
        }
      } finally {
        inFlight = false;
      }
    }
    async function poll() {
      await refresh();
      if (!controller.signal.aborted) {
        const delay = 4000 * 2 ** failures * (0.8 + Math.random() * 0.4);
        timer = window.setTimeout(() => void poll(), delay);
      }
    }

    function refreshVisible() {
      if (document.hidden || inFlight) return;
      window.clearTimeout(timer);
      void poll();
    }

    void poll();
    document.addEventListener("visibilitychange", refreshVisible);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
    };
  }, [request.id, markUnavailable]);

  useLayoutEffect(() => {
    const list = messageList.current;
    if (!list) return;
    if (olderPosition.current) {
      const position = olderPosition.current;
      list.scrollTop = position.top + list.scrollHeight - position.height;
      olderPosition.current = null;
    } else if (followBottom.current) {
      list.scrollTop = list.scrollHeight;
    }
  }, [items.length, compact]);

  const readController = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    readController.current = controller;
    return () => controller.abort();
  }, [request.id]);

  useEffect(() => {
    const list = messageList.current;
    const controller = readController.current;
    if (!list || !controller) return;
    const observer = new IntersectionObserver((entries) => {
      if (document.hidden || controller.signal.aborted || accessLost.current) return;
      const ids = entries.flatMap((entry) => {
        const id = (entry.target as HTMLElement).dataset.unread;
        return entry.isIntersecting && entry.intersectionRatio >= 0.1 && id && !pendingRead.current.has(id) ? [id] : [];
      }).slice(0, 50);
      if (!ids.length) return;
      for (const id of ids) pendingRead.current.add(id);
      void markMessagesRead(request.id, ids, controller.signal).then((available) => {
        if (controller.signal.aborted || accessLost.current) return;
        if (!available) { markUnavailable(); return; }
        setItems((current) => current.map((item) => ids.includes(item.id) ? { ...item, is_read: true } : item));
        onActivityChanged();
      }).catch(() => {
        // The next successful poll re-observes messages that remain unread.
      }).finally(() => { for (const id of ids) pendingRead.current.delete(id); });
    }, { threshold: 0.1 });
    for (const item of list.querySelectorAll("[data-unread]")) observer.observe(item);
    return () => observer.disconnect();
  }, [items, request.id, compact, markUnavailable, onActivityChanged]);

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
      if (messageList.current && page.items.length > 0) {
        olderPosition.current = { height: messageList.current.scrollHeight, top: messageList.current.scrollTop };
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
      followBottom.current = true;
      setItems((current) => mergeMessages(current, [message]));
      setDraft((current) => current === sentDraft ? "" : current);
    } catch {
      setError("No se pudo enviar el mensaje.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="conversation-body">
      {error && <p role="alert" className="feedback error">{error}</p>}
      {before && (
        <button className="feed-action conversation-older" type="button" disabled={olderLoading} onClick={() => void loadOlder()}>
          Ver mensajes anteriores
        </button>
      )}
      <ol ref={messageList} className="conversation-messages" aria-label="Mensajes de la conversación"
        onScroll={(event) => {
          const list = event.currentTarget;
          followBottom.current = list.scrollHeight - list.clientHeight - list.scrollTop <= 24;
        }}>
        {items.map((item) => (
          <li key={item.id} data-unread={!item.is_mine && !item.is_read ? item.id : undefined}
            className={item.is_mine ? "conversation-own" : undefined}>
            <span className="sr-only">{item.is_mine ? "Vos" : title}</span>
            <p>{item.body}</p>
            <MessageTime value={item.created_at} />
            {item.is_mine && item.id === seenId && <span className="conversation-seen">Visto</span>}
          </li>
        ))}
      </ol>
      <form className="feed-comment-form" onSubmit={(event) => void submit(event)}>
        <label className="sr-only" htmlFor={inputId}>Escribí un mensaje</label>
        <input id={inputId} placeholder="Escribí un mensaje…" value={draft}
          onChange={(event) => setDraft(event.target.value)} maxLength={2000} required />
        <button type="submit" disabled={busy || !draft.trim()}>Enviar</button>
      </form>
    </div>
  );
}
