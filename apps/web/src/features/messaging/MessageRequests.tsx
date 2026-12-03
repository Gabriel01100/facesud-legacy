import BirthDateForm from "./BirthDateForm";
import Conversation from "./Conversation";
import { useEffect, useState } from "react";
import { decideMessageRequest, listMessageRequests } from "./api";
import type { MessageRequest } from "./api";

const status = { incoming: "Recibida", outgoing: "Enviada", accepted: "Aceptada" };
const removeLabel = { incoming: "Rechazar", outgoing: "Cancelar", accepted: "Retirar permiso" };

export default function MessageRequests() {
  const [needsBirthDate, setNeedsBirthDate] = useState(false);
  const [conversation, setConversation] = useState<MessageRequest>();
  const [items, setItems] = useState<MessageRequest[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    void listMessageRequests().then((page) => {
      if (!active) return;
      setNeedsBirthDate(page.needs_birth_date);
      setItems(page.items);
      setNext(page.next_after);
    }).catch(() => { if (active) setError("No se pudieron cargar las solicitudes."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);

  async function loadMore() {
    if (!next) return;
    setBusy(true);
    setError("");
    try {
      const page = await listMessageRequests(next);
      setNeedsBirthDate(page.needs_birth_date);
      setItems((current) => [...current, ...page.items]);
      setNext(page.next_after);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron cargar las solicitudes.");
    } finally {
      setBusy(false);
    }
  }

  async function decide(id: string, accept: boolean) {
    setBusy(true);
    setError("");
    try {
      await decideMessageRequest(id, accept);
      setItems((current) => accept
        ? current.map((item) => item.id === id ? { ...item, state: "accepted" } : item)
        : current.filter((item) => item.id !== id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo actualizar la solicitud.");
    } finally {
      setBusy(false);
    }
  }

  if (needsBirthDate) {
    return <BirthDateForm onSaved={() => {
      setNeedsBirthDate(false);
      setLoading(true);
      setVersion((current) => current + 1);
    }} />;
  }

  if (conversation) {
    return <Conversation key={conversation.id} request={conversation} onClose={() => setConversation(undefined)} />;
  }

  return (
    <section className="feed-section" aria-labelledby="message-requests-title">
      <header className="feed-heading">
        <div>
          <h2 id="message-requests-title">Solicitudes de mensajes</h2>
          <p>Abrí una conversación después de aceptar su solicitud.</p>
        </div>
        <button type="button" className="feed-action" disabled={loading || busy} onClick={() => {
          setError("");
          setLoading(true);
          setVersion((current) => current + 1);
        }}>Actualizar</button>
      </header>
      {error && <p className="feedback error" role="alert">{error}</p>}
      {loading && <p role="status">Cargando solicitudes…</p>}
      {!loading && !error && items.length === 0 && <p>No tenés solicitudes de mensajes.</p>}
      <ul className="notification-list">
        {items.map((item) => (
          <li className="feed-post" key={item.id}>
            <strong>{item.display_name || (item.username ? `@${item.username}` : "Miembro de la comunidad")}</strong>
            {item.display_name && item.username && <span> · @{item.username}</span>}
            <p>{status[item.state]}</p>
            {item.state === "incoming" && (
              <button className="feed-action" type="button" disabled={busy || loading} onClick={() => void decide(item.id, true)}>Aceptar</button>
            )}
            {item.state === "accepted" && (
              <button className="feed-action" type="button" disabled={busy || loading} onClick={() => setConversation(item)}>
                Abrir conversación
              </button>
            )}
            <button className="feed-action" type="button" disabled={busy || loading} onClick={() => void decide(item.id, false)}>
              {removeLabel[item.state]}
            </button>
          </li>
        ))}
      </ul>
      {next && <button className="feed-action" type="button" disabled={loading || busy} onClick={() => void loadMore()}>Ver más</button>}
    </section>
  );
}
