import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/notifications";

export type CommentNotice = {
  id: string;
  post_id: string;
  created_at: string;
  read: boolean;
};

type Cursor = { before: string; before_id: string };
type NoticePage = { items: CommentNotice[]; next_before: string | null; next_before_id: string | null };

export async function listNotices(cursor?: Cursor): Promise<NoticePage> {
  const suffix = cursor ? `?${new URLSearchParams(cursor)}` : "";
  const response = await authenticatedFetch(apiUrl(path + suffix));
  if (!response.ok) throw new Error("No se pudieron cargar las notificaciones.");
  return response.json() as Promise<NoticePage>;
}

export async function markNoticeRead(id: string): Promise<boolean> {
  const response = await authenticatedFetch(apiUrl(`${path}/${id}/read`), { method: "PUT" });
  if (response.status === 404) return false;
  if (!response.ok) throw new Error("No se pudo abrir la notificación. Volvé a intentar.");
  return true;
}
