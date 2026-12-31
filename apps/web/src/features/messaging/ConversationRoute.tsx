import "./messaging.css";
import { useCallback, useEffect, useId, useState } from "react";
import NavIcon from "../../components/NavIcon";
import Conversation from "./Conversation";
import ConversationIdentity from "./ConversationIdentity";
import { getConversation } from "./api";
import type { MessageRequest } from "./api";

export const conversationPath = (id: string) => `#mensajes/conversacion/${id}`;

export default function ConversationRoute({ id, compact, onToggleLayout, onClose, onActivityChanged }: {
  id: string;
  compact: boolean;
  onToggleLayout: () => void;
  onClose: () => void;
  onActivityChanged: () => void;
}) {
  const titleId = useId();
  const [conversation, setConversation] = useState<MessageRequest>();
  const [error, setError] = useState("");
  const markUnavailable = useCallback(() => {
    setConversation(undefined);
    setError("La conversación ya no está disponible.");
    onActivityChanged();
  }, [onActivityChanged]);

  useEffect(() => {
    const controller = new AbortController();
    void getConversation(id, controller.signal).then((item) => {
      if (!controller.signal.aborted) setConversation(item);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo abrir la conversación.");
    });
    return () => controller.abort();
  }, [id]);

  return (
    <section className={compact ? "conversation-window is-compact" : "conversation-window"} aria-labelledby={titleId}>
      <header className="conversation-header">
        {conversation ? <ConversationIdentity request={conversation} headingId={titleId} /> : <h2 id={titleId}>Conversación</h2>}
        <div className="conversation-header-actions">
          <button type="button" className="feed-action" onClick={onClose}
            aria-label={compact ? "Cerrar chat" : undefined} title={compact ? "Cerrar chat" : undefined}>
            <NavIcon name={compact ? "cerrar" : "atras"} />{!compact && "Volver a Mensajes"}
          </button>
          {(compact || conversation) && <button type="button" className="feed-action" onClick={onToggleLayout}
            aria-label={compact ? "Ampliar chat" : undefined} title={compact ? "Ampliar chat" : undefined}>
            <NavIcon name={compact ? "abrir-pestana" : "compactar"} />{!compact && "Ventana pequeña"}
          </button>}
        </div>
      </header>
      {error ? <p role="alert" className="feedback error">{error}</p> : conversation
        ? <Conversation request={conversation} compact={compact} onUnavailable={markUnavailable} onActivityChanged={onActivityChanged} />
        : <p role="status">Cargando conversación…</p>}
    </section>
  );
}
