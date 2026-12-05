import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/friends";

export type Connection = {
  id: string;
  display_name: string | null;
  username: string | null;
  state: "accepted" | "incoming" | "outgoing";
};

export async function getConnections(after?: string) {
  const response = await authenticatedFetch(apiUrl(path + (after ? `?after=${encodeURIComponent(after)}` : "")));
  if (!response.ok) throw new Error("No se pudieron cargar las amistades.");
  return response.json() as Promise<{ items: Connection[]; next_after: string | null }>;
}

export async function sendFriendship(kind: "post" | "comment", contentId: string) {
  const response = await authenticatedFetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, content_id: contentId }),
  });
  if (!response.ok) throw new Error("No se pudo enviar la solicitud de amistad.");
}

export async function changeFriendship(id: string, action: "accept" | "remove") {
  const suffix = action === "accept" ? "/accept" : "";
  const response = await authenticatedFetch(apiUrl(`${path}/${id}${suffix}`), {
    method: action === "accept" ? "PUT" : "DELETE",
  });
  if (!response.ok) throw new Error("No se pudo actualizar la amistad.");
}

export type ConnectedFriend = Pick<Connection, "id" | "display_name" | "username">;

export async function getConnectedFriends(signal: AbortSignal) {
  const response = await authenticatedFetch(apiUrl(`${path}/online`), { signal });
  if (!response.ok) throw new Error("No se pudieron cargar las amistades conectadas.");
  return response.json() as Promise<ConnectedFriend[]>;
}

export async function reportPresence(signal: AbortSignal) {
  await authenticatedFetch(apiUrl(`${path}/presence`), { method: "PUT", signal });
}
