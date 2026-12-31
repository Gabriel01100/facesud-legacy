import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/notifications";

export type NoticeKind = "comment" | "community_request" | "community_accepted"
  | "community_rejected" | "community_needs_info" | "community_post" | "reaction"
  | "message" | "message_request" | "message_accepted" | "friend_request" | "friend_accepted";

export type Notice = {
  id: string;
  kind: NoticeKind;
  post_id: string | null;
  conversation_id: string | null;
  unit_name: string | null;
  created_at: string;
  read: boolean;
};

type Cursor = { before: string; before_id: string };
type NoticePage = { items: Notice[]; next_before: string | null; next_before_id: string | null };

export async function listNotices(cursor?: Cursor, signal?: AbortSignal): Promise<NoticePage> {
  const params = new URLSearchParams(cursor);
  if (signal) params.set("passive", "true");
  const response = await authenticatedFetch(apiUrl(`${path}?${params}`), { signal });
  if (!response.ok) throw new Error("No se pudieron cargar las notificaciones.");
  return response.json() as Promise<NoticePage>;
}

export async function markNoticeRead(id: string): Promise<boolean> {
  const response = await authenticatedFetch(apiUrl(`${path}/${id}/read`), { method: "PUT" });
  if (response.status === 404) return false;
  if (!response.ok) throw new Error("No se pudo abrir la notificación. Volvé a intentar.");
  return true;
}


const readBatchLimit = 50;

export async function markNoticesRead(ids: string[]): Promise<void> {
  for (let start = 0; start < ids.length; start += readBatchLimit) {
    const response = await authenticatedFetch(apiUrl(`${path}/read`), {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notification_ids: ids.slice(start, start + readBatchLimit) }),
    });
    if (!response.ok) throw new Error("No se pudieron marcar las notificaciones como leídas.");
  }
}

export type Warning = { id: string; message: string; created_at: string };
export async function listWarnings(signal?: AbortSignal): Promise<Warning[]> {
  const response = await authenticatedFetch(apiUrl(`${path}/warnings${signal ? "?passive=true" : ""}`), { signal });
  if (!response.ok) throw new Error("No se pudieron cargar las advertencias.");
  return response.json() as Promise<Warning[]>;
}

export type WorkspaceActivity = {
  unread_notifications: boolean;
  pending_friend_requests: boolean;
  unread_messages: boolean;
};

export async function getWorkspaceActivity(signal: AbortSignal): Promise<WorkspaceActivity> {
  const response = await authenticatedFetch(apiUrl(`${path}/summary`), { signal });
  if (!response.ok) throw new Error("No se pudo consultar la actividad pendiente.");
  return response.json() as Promise<WorkspaceActivity>;
}
