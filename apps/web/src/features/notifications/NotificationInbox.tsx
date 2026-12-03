import { useEffect, useState } from "react";
import { listNotices, markNoticeRead } from "./api";
import type { CommentNotice } from "./api";

type Cursor = { before: string; before_id: string };

export default function NotificationInbox({
  onClose, onOpenPost,
}: { onClose: () => void; onOpenPost: (postId: string) => void }) {
  const [items, setItems] = useState<CommentNotice[]>([]);
  const [cursor, setCursor] = useState<Cursor>();
  const [request, setRequest] = useState<{ cursor?: Cursor }>({});
  const [loading, setLoading] = useState(true);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    void listNotices(request.cursor).then((page) => {
      if (!current) return;
      setItems((previous) => request.cursor ? [...previous, ...page.items] : page.items);
      setCursor(page.next_before && page.next_before_id
        ? { before: page.next_before, before_id: page.next_before_id }
        : undefined);
    }).catch((cause: unknown) => {
      if (current) setError(cause instanceof Error ? cause.message : "No se pudieron cargar las notificaciones.");
    }).finally(() => {
      if (current) setLoading(false);
    });
    return () => { current = false; };
  }, [request]);

  function loadPage(next?: Cursor) {
    setError("");
    setLoading(true);
    if (!next) {
      setItems([]);
      setCursor(undefined);
    }
    setRequest({ cursor: next });
  }

  async function open(item: CommentNotice) {
    setOpening(item.id);
    setError("");
    try {
      if (await markNoticeRead(item.id)) {
        onOpenPost(item.post_id);
      } else {
        setItems((previous) => previous.filter((notice) => notice.id !== item.id));
        setError("La notificación ya no está disponible.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo abrir la notificación.");
    } finally {
      setOpening(null);
    }
  }

  return (
    <section className="feed-section" aria-labelledby="notifications-title">
      <header className="feed-heading">
        <h2 id="notifications-title">Notificaciones</h2>
        <button className="feed-action" type="button" onClick={onClose} disabled={opening !== null}>Volver al feed</button>
      </header>
      <button className="feed-action" type="button" disabled={loading || opening !== null} onClick={() => loadPage()}>
        Actualizar notificaciones
      </button>
      {error && <p className="feedback error" role="alert">{error}</p>}
      {loading && <p role="status">Cargando notificaciones…</p>}
      {!loading && !error && items.length === 0 && <p className="feed-state">No tenés notificaciones.</p>}
      {items.length > 0 && (
        <ul className="notification-list">
          {items.map((item) => (
            <li key={item.id} className="feed-post">
              <p>{item.read ? "Comentario en tu publicación" : "Nuevo comentario en tu publicación"}</p>
              <time dateTime={item.created_at}>
                {new Date(item.created_at).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" })}
              </time>
              <button className="feed-action" type="button" onClick={() => void open(item)} disabled={loading || opening !== null}>
                {opening === item.id ? "Abriendo…" : "Ver publicación"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {cursor && (
        <button className="feed-more-button" type="button" disabled={loading || opening !== null} onClick={() => loadPage(cursor)}>
          Ver notificaciones anteriores
        </button>
      )}
    </section>
  );
}
