import { useEffect, useState } from "react";
import { listNotices, listWarnings, markNoticeRead } from "./api";
import type { Notice, Warning } from "./api";

type Cursor = { before: string; before_id: string };

function noticeAction(item: Notice): { label: string; action: string; hash: string } {
  switch (item.kind) {
    case "community_request":
      return { label: `Nueva solicitud de vinculación a ${item.unit_name}`, action: "Revisar solicitudes", hash: "#comunidad/administracion" };
    case "community_accepted":
      return { label: `Aceptaron tu vinculación a ${item.unit_name}`, action: "Ver mis vinculaciones", hash: "#comunidad/vinculaciones" };
    case "message_request":
      return { label: "Recibiste una solicitud de mensaje", action: "Ver solicitudes", hash: "#mensajes/solicitudes" };
    case "message_accepted":
      return {
        label: "Aceptaron tu solicitud de mensaje", action: "Abrir conversación",
        hash: `#mensajes/conversacion/${item.conversation_id}`,
      };
    case "friend_request":
      return { label: "Recibiste una solicitud de amistad", action: "Ver amistades", hash: "#amistades" };
    case "friend_accepted":
      return { label: "Aceptaron tu solicitud de amistad", action: "Ver amistades", hash: "#amistades" };
    default:
      return {
        label: item.read ? "Comentario en tu publicación" : "Nuevo comentario en tu publicación",
        action: "Ver publicación", hash: `#inicio/publicacion/${item.post_id}`,
      };
  }
}

export default function NotificationInbox({ onClose, onActivityChanged, onNoticesLoaded }: {
  onClose: () => void; onActivityChanged: () => void; onNoticesLoaded: (items: Notice[]) => void;
}) {
  const [warnings, setWarnings] = useState<Warning[]>([]);
  const [warningsError, setWarningsError] = useState(false);
  const [items, setItems] = useState<Notice[]>([]);
  const [cursor, setCursor] = useState<Cursor>();
  const [request, setRequest] = useState<{ cursor?: Cursor }>({});
  const [loading, setLoading] = useState(true);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    if (!request.cursor) {
      setWarningsError(false);
      void listWarnings().then((rows) => { if (current) setWarnings(rows); })
        .catch(() => { if (current) setWarningsError(true); });
    }
    void listNotices(request.cursor).then((page) => {
      if (!current) return;
      onNoticesLoaded(page.items);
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
  }, [request, onNoticesLoaded]);

  function loadPage(next?: Cursor) {
    setError("");
    setLoading(true);
    if (!next) {
      setItems([]);
      setCursor(undefined);
    }
    setRequest({ cursor: next });
  }

  async function open(id: string, hash: string) {
    setOpening(id);
    setError("");
    try {
      const available = await markNoticeRead(id);
      onActivityChanged();
      if (available) {
        window.location.hash = hash;
      } else {
        setItems((previous) => previous.filter((notice) => notice.id !== id));
        setError("La notificación ya no está disponible.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo abrir la notificación.");
    } finally {
      setOpening(null);
    }
  }

  return (
    <section className="feed-section activity-inbox" aria-labelledby="notifications-title">
      <header className="feed-heading">
        <h2 id="notifications-title">Notificaciones</h2>
        <button className="feed-action" type="button" onClick={onClose} disabled={opening !== null}>Volver al feed</button>
      </header>
      <button className="feed-action" type="button" disabled={loading || opening !== null} onClick={() => loadPage()}>
        Actualizar notificaciones
      </button>
      {error && <p className="feedback error" role="alert">{error}</p>}
      {warningsError && <p className="feedback error" role="alert">No se pudieron consultar las advertencias.</p>}
      {warnings.length > 0 && <section className="activity-warnings" aria-labelledby="notification-warnings-title">
        <h3 id="notification-warnings-title">Advertencias de moderación</h3>
        <ul className="notification-list activity-grid" role="list">{warnings.map((warning) => <li className="feed-post activity-card" key={warning.id}>
          <p className="study-text">{warning.message}</p>
          <time dateTime={warning.created_at}>{new Date(warning.created_at).toLocaleString("es-AR")}</time>
        </li>)}</ul>
      </section>}
      {loading && <p role="status">Cargando notificaciones…</p>}
      {!loading && !error && items.length === 0 && warnings.length === 0 && <p className="feed-state">No tenés notificaciones.</p>}
      {items.length > 0 && (
        <ul className="notification-list activity-grid" role="list">
          {items.map((item) => {
            const { label, action, hash } = noticeAction(item);
            return (
              <li key={item.id} className="feed-post activity-card" data-unread={!item.read || undefined}>
                <p>{item.read ? label : <strong>{label}</strong>}</p>
                <time dateTime={item.created_at}>
                  {new Date(item.created_at).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" })}
                </time>
                <button className="feed-action" type="button" onClick={() => void open(item.id, hash)} disabled={loading || opening !== null}>
                  {opening === item.id ? "Abriendo…" : action}
                </button>
              </li>
            );
          })}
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
