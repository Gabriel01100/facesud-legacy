import { useState } from "react";
import { useLiveInbox } from "../home/useLiveInbox";
import { changeFriendship, getConnections } from "./api";
import FriendSuggestions from "./FriendSuggestions";

const stateLabel = { accepted: "Amistad aceptada", incoming: "Solicitud recibida", outgoing: "Solicitud enviada" };
const removeLabel = { accepted: "Eliminar amistad", incoming: "Rechazar", outgoing: "Cancelar solicitud" };

async function loadConnections(cursor?: string, signal?: AbortSignal) {
  const page = await getConnections(cursor, signal);
  return { items: page.items, next: page.next_after };
}

export default function Friendships({ onClose, onActivityChanged }: {
  onClose: () => void; onActivityChanged: () => void;
}) {
  const [changing, setChanging] = useState(false);
  const [actionError, setActionError] = useState("");
  const [suggestionsRevision, setSuggestionsRevision] = useState(0);
  const { items, next, error, loading, loadingMore, loadMore, refresh, updateItems } =
    useLiveInbox("friends", loadConnections, changing);
  const busy = changing || loadingMore;

  async function change(id: string, action: "accept" | "remove") {
    setChanging(true);
    setActionError("");
    try {
      await changeFriendship(id, action);
      onActivityChanged();
      setSuggestionsRevision((current) => current + 1);
      updateItems((current) => action === "remove"
        ? current.filter((item) => item.id !== id)
        : current.map((item) => item.id === id ? { ...item, state: "accepted" } : item));
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "No se pudo actualizar la amistad.");
    } finally {
      setChanging(false);
    }
  }

  return (
    <section className="feed-section activity-inbox" aria-labelledby="friendships-title">
      <header className="feed-heading">
        <h2 id="friendships-title">Amistades</h2>
        <button className="feed-action" type="button" onClick={onClose}>Volver a Inicio</button>
      </header>
      {(actionError || error) && <p role="alert" className="feedback error">{actionError || error}</p>}
      {loading && <p role="status">Cargando amistades…</p>}
      {!loading && !error && items.length === 0 && <p>Todavía no tenés amistades ni solicitudes.</p>}
      <ul className="activity-grid" role="list">
        {items.map((item) => {
          const name = item.display_name || (item.username ? `@${item.username}` : "Miembro de la comunidad");
          return (
            <li key={item.id} className="feed-post activity-card">
              <div className="activity-person">
                {item.state === "accepted"
                  ? <a className="community-profile-trigger" href={`#perfil/friend/${item.id}`}>{name}</a>
                  : <strong>{name}</strong>}
                {item.display_name && item.username && <span>@{item.username}</span>}
                <p>{stateLabel[item.state]}</p>
              </div>
              <div className="activity-card-actions">
                {item.state === "incoming" && (
                  <button className="feed-action" type="button" disabled={busy} onClick={() => void change(item.id, "accept")}>
                    Aceptar
                  </button>
                )}
                <button className="feed-action" type="button" disabled={busy} onClick={() => void change(item.id, "remove")}>
                  {removeLabel[item.state]}
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      {next && <button className="feed-action" type="button" disabled={busy} onClick={() => void loadMore()}>Ver más</button>}
      <FriendSuggestions revision={suggestionsRevision} onRequestSent={() => {
        refresh();
        onActivityChanged();
      }} />
    </section>
  );
}
