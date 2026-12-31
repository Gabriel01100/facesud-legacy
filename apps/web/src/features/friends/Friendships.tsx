import { useEffect, useState } from "react";
import { changeFriendship, getConnections } from "./api";
import type { Connection } from "./api";

const stateLabel = { accepted: "Amistad aceptada", incoming: "Solicitud recibida", outgoing: "Solicitud enviada" };
const removeLabel = { accepted: "Eliminar amistad", incoming: "Rechazar", outgoing: "Cancelar solicitud" };

export default function Friendships({ onClose, onActivityChanged }: {
  onClose: () => void; onActivityChanged: () => void;
}) {
  const [items, setItems] = useState<Connection[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void getConnections()
      .then((page) => {
        if (!active) return;
        setItems(page.items);
        setNext(page.next_after);
      })
      .catch(() => { if (active) setError("No se pudieron cargar las amistades."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function loadMore() {
    if (!next) return;
    setBusy(true);
    setError("");
    try {
      const page = await getConnections(next);
      setItems((current) => [...current, ...page.items]);
      setNext(page.next_after);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron cargar las amistades.");
    } finally {
      setBusy(false);
    }
  }

  async function change(id: string, action: "accept" | "remove") {
    setBusy(true);
    setError("");
    try {
      await changeFriendship(id, action);
      onActivityChanged();
      setItems((current) => action === "remove"
        ? current.filter((item) => item.id !== id)
        : current.map((item) => item.id === id ? { ...item, state: "accepted" } : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo actualizar la amistad.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="feed-section activity-inbox" aria-labelledby="friendships-title">
      <header className="feed-heading">
        <h2 id="friendships-title">Amistades</h2>
        <button className="feed-action" type="button" onClick={onClose}>Volver a Inicio</button>
      </header>
      {error && <p role="alert" className="feedback error">{error}</p>}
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
    </section>
  );
}
