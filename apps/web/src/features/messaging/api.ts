import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/messaging/requests";

export type MessageRequest = {
  id: string;
  display_name: string | null;
  username: string | null;
  state: "incoming" | "outgoing" | "accepted";
};

export type MessageSection = "conversations" | "requests";

export async function listMessageRequests(section: MessageSection, after?: string) {
  const query = new URLSearchParams({ section });
  if (after) query.set("after", after);
  const response = await authenticatedFetch(apiUrl(`${path}?${query}`));
  if (!response.ok) throw new Error("No se pudieron cargar las solicitudes.");
  return response.json() as Promise<{ items: MessageRequest[]; next_after: string | null; needs_birth_date: boolean }>;
}

export async function sendMessageRequest(kind: "post" | "comment", contentId: string) {
  const response = await authenticatedFetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, content_id: contentId }),
  });
  if (response.status === 404) {
    throw new Error("La solicitud no está disponible. Revisá tus datos en Mensajes y los requisitos de acceso.");
  }
  if (!response.ok) throw new Error("No se pudo enviar la solicitud de mensaje.");
}

export async function decideMessageRequest(id: string, accept: boolean) {
  const response = await authenticatedFetch(apiUrl(`${path}/${id}${accept ? "/accept" : ""}`), {
    method: accept ? "PUT" : "DELETE",
  });
  if (!response.ok) throw new Error("No se pudo actualizar la solicitud.");
}

export type Message = {
  id: string;
  body: string;
  created_at: string;
  is_mine: boolean;
  is_read: boolean;
};

export async function getMessages(requestId: string, options: { before?: string; after?: string | null; signal?: AbortSignal } = {}) {
  const query = new URLSearchParams();
  if (options.before) query.set("before", options.before);
  if (options.after === null) query.set("forward", "true");
  else if (options.after) query.set("after", options.after);
  const response = await authenticatedFetch(apiUrl(`${path}/${requestId}/messages?${query}`), { signal: options.signal });
  if (response.status === 403 || response.status === 404) return null;
  if (!response.ok) throw new Error("No se pudieron cargar los mensajes.");
  return response.json() as Promise<{ items: Message[]; next_before: string | null; next_after: string | null; seen_message_id: string | null }>;
}

export async function sendMessage(requestId: string, body: string) {
  const response = await authenticatedFetch(apiUrl(`${path}/${requestId}/messages`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  if (response.status === 403 || response.status === 404) return null;
  if (!response.ok) throw new Error("No se pudo enviar el mensaje.");
  return response.json() as Promise<Message>;
}

export async function markMessagesRead(requestId: string, ids: string[], signal: AbortSignal) {
  const response = await authenticatedFetch(apiUrl(`${path}/${requestId}/messages/read`), {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message_ids: ids }), signal,
  });
  if (response.status === 403 || response.status === 404) return false;
  if (!response.ok) throw new Error("No se pudo registrar la lectura.");
  return true;
}
