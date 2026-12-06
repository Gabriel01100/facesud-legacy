import { useEffect, useState } from "react";
import Conversation from "./Conversation";
import { getConversation } from "./api";
import type { MessageRequest } from "./api";

export default function ConversationRoute({ id }: { id: string }) {
  const [conversation, setConversation] = useState<MessageRequest>();
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getConversation(id, controller.signal).then((item) => {
      if (!controller.signal.aborted) setConversation(item);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo abrir la conversación.");
    });
    return () => controller.abort();
  }, [id]);

  if (error) return <><p role="alert" className="feedback error">{error}</p><a href="#mensajes">Volver a Mensajes</a></>;
  if (!conversation) return <p role="status">Cargando conversación…</p>;
  return <Conversation request={conversation} onClose={() => { window.location.hash = "#mensajes"; }} />;
}
