import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/messaging/requests";

export type MessageRequest = {
  id: string;
  display_name: string | null;
  username: string | null;
  state: "incoming" | "outgoing" | "accepted";
};

export async function listMessageRequests(after?: string) {
  const query = after ? `?${new URLSearchParams({ after })}` : "";
  const response = await authenticatedFetch(apiUrl(path + query));
  if (!response.ok) throw new Error("No se pudieron cargar las solicitudes.");
  return response.json() as Promise<{ items: MessageRequest[]; next_after: string | null }>;
}

export async function sendMessageRequest(kind: "post" | "comment", contentId: string) {
  const response = await authenticatedFetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, content_id: contentId }),
  });
  if (!response.ok) throw new Error("No se pudo enviar la solicitud de mensaje.");
}

export async function decideMessageRequest(id: string, accept: boolean) {
  const response = await authenticatedFetch(apiUrl(`${path}/${id}${accept ? "/accept" : ""}`), {
    method: accept ? "PUT" : "DELETE",
  });
  if (!response.ok) throw new Error("No se pudo actualizar la solicitud.");
}
