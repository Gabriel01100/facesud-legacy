import BirthDateForm from "./BirthDateForm";
import ConversationIdentity from "./ConversationIdentity";
import { conversationPath } from "./ConversationRoute";
import NavIcon from "../../components/NavIcon";
import { useCallback, useState } from "react";
import { useLiveInbox } from "../home/useLiveInbox";
import { decideMessageRequest, listMessageRequests } from "./api";
import type { MessageRequest, MessageSection } from "./api";

const status = { incoming: "Recibida", outgoing: "Enviada", accepted: "Aceptada" };
const removeLabel = { incoming: "Rechazar", outgoing: "Cancelar", accepted: "Retirar permiso" };

export default function MessageRequests({ initialSection = "conversations", onConversationRemoved, onActivityChanged }: {
  initialSection?: MessageSection;
  onConversationRemoved: (id: string) => void;
  onActivityChanged: () => void;
}) {
  const [section, setSection] = useState<MessageSection>(initialSection);
  const [needsBirthDate, setNeedsBirthDate] = useState(false);
  const [actionError, setActionError] = useState("");
  const [deciding, setDeciding] = useState(false);
  const loadRequests = useCallback(async (cursor?: string, signal?: AbortSignal) => {
    const page = await listMessageRequests(section, cursor, signal);
    if (!signal?.aborted) setNeedsBirthDate(page.needs_birth_date);
    return { items: page.items, next: page.next_after };
  }, [section]);
  const { items, next, error, loading, loadingMore, loadMore, refresh, updateItems } =
    useLiveInbox(section, loadRequests, deciding);
  const busy = deciding || loadingMore;

  async function decide(item: MessageRequest, accept: boolean) {
    if (item.state === "accepted" && !accept && !window.confirm(
      "Retirar el permiso elimina la conversación y sus mensajes para ambas personas. ¿Querés continuar?",
    )) return;
    const id = item.id;
    setDeciding(true);
    setActionError("");
    try {
      await decideMessageRequest(id, accept);
      onActivityChanged();
      if (accept) changeSection("conversations");
      else {
        updateItems((current) => current.filter((item) => item.id !== id));
        if (item.state === "accepted") onConversationRemoved(id);
      }
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "No se pudo actualizar la solicitud.");
    } finally {
      setDeciding(false);
    }
  }

  function changeSection(nextSection: MessageSection) {
    setActionError("");
    setSection(nextSection);
  }

  if (needsBirthDate) {
    return <BirthDateForm onSaved={() => {
      setNeedsBirthDate(false);
      refresh();
    }} />;
  }

  return (
    <section className={section === "conversations" ? "feed-section message-inbox" : "feed-section"} aria-labelledby="message-requests-title">
      <nav className="community-sections" aria-label="Secciones de Mensajes">
        <button type="button" className="feed-action" aria-pressed={section === "conversations"} disabled={busy}
          onClick={() => { if (section !== "conversations") changeSection("conversations"); }}>Conversaciones</button>
        <button type="button" className="feed-action" aria-pressed={section === "requests"} disabled={busy}
          onClick={() => { if (section !== "requests") changeSection("requests"); }}>Solicitudes</button>
      </nav>
      <header className="feed-heading">
        <div>
          <h2 id="message-requests-title">{section === "conversations" ? "Conversaciones" : "Solicitudes de mensajes"}</h2>
        </div>
        <button type="button" className="feed-action" disabled={loading || busy} onClick={() => {
          setActionError("");
          refresh();
        }}>Actualizar</button>
      </header>
      {(actionError || error) && <p className="feedback error" role="alert">{actionError || error}</p>}
      {loading && <p role="status">Cargando mensajes…</p>}
      {!loading && !error && items.length === 0 && <p>{section === "conversations" ? "No tenés conversaciones." : "No tenés solicitudes pendientes."}</p>}
      <ul className="conversation-list">
        {items.map((item) => (
          <li className="conversation-list-item" key={item.id}>
            <ConversationIdentity request={item} />
            {section === "requests" && <p className="conversation-request-status">{status[item.state]}</p>}
            <div className="conversation-list-actions">
              {item.state === "incoming" && (
                <button className="feed-action" type="button" disabled={busy || loading} onClick={() => void decide(item, true)}>Aceptar</button>
              )}
              {item.state === "accepted" && (
                <button className="feed-action" type="button" disabled={busy || loading} onClick={() => {
                  window.location.hash = conversationPath(item.id);
                }}>
                  <NavIcon name="mensajes" /> Abrir conversación
                </button>
              )}
              <button className="feed-action conversation-permission" type="button" disabled={busy || loading}
                onClick={() => void decide(item, false)}>{removeLabel[item.state]}</button>
            </div>
          </li>
        ))}
      </ul>
      {next && <button className="feed-action" type="button" disabled={loading || busy} onClick={() => void loadMore()}>Ver más</button>}
    </section>
  );
}
