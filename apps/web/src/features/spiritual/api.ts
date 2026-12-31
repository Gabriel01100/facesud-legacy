import { apiUrl, authenticatedFetch } from "../../api/client";
import type { Scripture, Work } from "./references";

export type DailyVerse = { text: string; edition: string; source_url: string };
export type DailyScripture = { day: string; timezone: string; scripture: Scripture; excerpt: DailyVerse | null };
export type CollectionDraft = { name: string; description: string; visibility: "private" | "public" };
export type Collection = CollectionDraft & { id: string };
type SpiritualPost = { id: string; scripture: Scripture; body: string };
export type SpiritualPostPage = { items: SpiritualPost[]; next_before: string | null; next_before_id: string | null };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/${path}`), init);
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof data?.detail === "string" ? data.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function spiritual<T>(path: string, init?: RequestInit) {
  return request<T>(`spiritual/${path}`, init);
}

function json(method: "POST" | "PUT", data: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

export type ScriptureBook = { code: string; work: Work; name: string; chapters: number };
export type ScriptureSelection = { book_code: string; chapter: number; verse_start: number; verse_end: number | null };

export const getScriptureBooks = (signal: AbortSignal) => spiritual<ScriptureBook[]>("books", { signal });
export const selectScripture = (selection: ScriptureSelection) => spiritual<Scripture>("references", json("POST", selection));
export function getScripturesById(ids: number[], signal: AbortSignal) {
  if (!ids.length) return Promise.resolve([]);
  const params = new URLSearchParams();
  for (const id of ids) params.append("ids", String(id));
  return spiritual<Scripture[]>(`references?${params}`, { signal });
}

export const getDaily = (signal: AbortSignal) => spiritual<DailyScripture>("daily", { signal });
export const getReferences = (signal: AbortSignal) => spiritual<Scripture[]>("references", { signal });
export const getFavorites = (signal: AbortSignal) => spiritual<Scripture[]>("favorites", { signal });
export const getCollections = (signal: AbortSignal) => spiritual<Collection[]>("collections", { signal });
export const getPublicCollections = (offset: number, signal: AbortSignal) =>
  spiritual<Collection[]>(`public-collections?offset=${offset}&limit=26`, { signal });
export const getPublicCollection = (id: string, signal: AbortSignal) =>
  spiritual<Collection & { references: Scripture[] }>(`public-collections/${id}`, { signal });
export const getCollectionItems = (id: string, signal: AbortSignal) => spiritual<Scripture[]>(`collections/${id}/references`, { signal });
export const changeFavorite = (id: number, saved: boolean) => spiritual<void>(`favorites/${id}`, { method: saved ? "PUT" : "DELETE" });
export const changeCollectionItem = (id: string, reference: number, saved: boolean) =>
  spiritual<void>(`collections/${id}/references/${reference}`, { method: saved ? "PUT" : "DELETE" });
export const saveCollection = (data: CollectionDraft, id?: string) =>
  spiritual<Collection>(id ? `collections/${id}` : "collections", json(id ? "PUT" : "POST", data));
export const deleteCollection = (id: string) => spiritual<void>(`collections/${id}`, { method: "DELETE" });

export function shareScripture(scriptureId: number, body: string) {
  return request<SpiritualPost>("social/posts", json("POST", { audience: "members", scripture_id: scriptureId, body }));
}

export function getSpiritualPosts(signal?: AbortSignal, cursor?: SpiritualPostPage) {
  const query = new URLSearchParams({ mine_scriptures: "true" });
  if (cursor?.next_before && cursor.next_before_id) {
    query.set("before", cursor.next_before);
    query.set("before_id", cursor.next_before_id);
  }
  return request<SpiritualPostPage>(`social/feed?${query}`, { signal });
}
