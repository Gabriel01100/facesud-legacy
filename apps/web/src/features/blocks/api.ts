import { apiUrl, authenticatedFetch } from "../../api/client";

const path = "/api/v1/safety/blocks";

export type BlockItem = {
  id: string;
  display_name: string | null;
  username: string | null;
};

export type BlockPage = { items: BlockItem[]; next_after: string | null };

export async function blockAuthor(kind: "post" | "comment", id: string) {
  const response = await authenticatedFetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_kind: kind, target_id: id }),
  });
  if (response.status === 404) throw new Error("El contenido ya no está disponible.");
  if (!response.ok) throw new Error("No se pudo bloquear a la persona.");
}

export async function listBlocks(after: string | null) {
  const suffix = after ? `?after=${encodeURIComponent(after)}` : "";
  const response = await authenticatedFetch(apiUrl(path + suffix));
  if (!response.ok) throw new Error("No se pudieron cargar los bloqueos.");
  return response.json() as Promise<BlockPage>;
}

export async function unblock(id: string) {
  const response = await authenticatedFetch(apiUrl(`${path}/${id}`), { method: "DELETE" });
  if (!response.ok) throw new Error("No se pudo desbloquear a la persona.");
}
