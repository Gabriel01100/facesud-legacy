import { useEffect, useRef } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";

const REFRESH_MS = 5_000;
const BATCH_SIZE = 50;

export type InteractionSummary = {
  comment_count: number;
  reaction_count: number;
  is_reacted: boolean;
};

export type Comment = {
  id: string;
  body: string;
  created_at: string;
  is_mine: boolean;
  author: { display_name: string | null; username: string | null; avatar_url: string | null };
};

export async function latestComments(postId: string, signal?: AbortSignal): Promise<Comment[] | null> {
  const params = new URLSearchParams({ latest: "true" });
  if (signal) params.set("background", "true");
  const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${postId}/comments?${params}`), { signal });
  if (response.status === 404 || response.status === 403) return null;
  if (!response.ok) throw new Error("No se pudieron cargar los comentarios.");
  const page = (await response.json()) as { items: Comment[] };
  return page.items;
}

export type InteractionUpdate = {
  accessDenied?: boolean;
  checkedIds: string[];
  summaries: Record<string, InteractionSummary>;
  comments: Record<string, Comment[]>;
};

async function pollInteractions(postIds: string[], openIds: Set<string>, signal: AbortSignal): Promise<InteractionUpdate> {
  const summaries: InteractionUpdate["summaries"] = {};
  const comments: InteractionUpdate["comments"] = {};

  for (let offset = 0; offset < postIds.length; offset += BATCH_SIZE) {
    const batch = postIds.slice(offset, offset + BATCH_SIZE);
    const params = new URLSearchParams(batch.map((id) => ["post_ids", id]));
    const response = await authenticatedFetch(apiUrl(`/api/v1/social/interactions?${params}`), { signal });
    if (response.status === 403) return { accessDenied: true, checkedIds: postIds, summaries: {}, comments: {} };
    if (!response.ok) throw new Error("No se pudieron actualizar las interacciones.");
    Object.assign(summaries, await response.json());
  }

  for (const id of openIds) {
    if (!summaries[id]) continue;
    try {
      const latest = await latestComments(id, signal);
      if (latest) comments[id] = latest;
      else delete summaries[id];
    } catch {
      // Keep the current comments through a transient error and retry on the next tick.
    }
  }
  return { checkedIds: postIds, summaries, comments };
}

export function useLiveInteractions(
  postIds: string[], openIds: string[], applyUpdate: (update: InteractionUpdate) => void,
) {
  const state = useRef({ pending: 0, revision: 0 });
  const postKey = postIds.join(",");
  const openKey = openIds.join(",");

  useEffect(() => {
    if (!postKey) return;
    const controller = new AbortController();
    let inFlight = false;
    let failures = 0;
    let timer: number;

    async function refresh() {
      if (inFlight || document.hidden || state.current.pending > 0) return;
      inFlight = true;
      const { revision } = state.current;
      try {
        const update = await pollInteractions(
          postKey.split(","), new Set(openKey ? openKey.split(",") : []), controller.signal,
        );
        failures = 0;
        if (!controller.signal.aborted && state.current.revision === revision && state.current.pending === 0) {
          applyUpdate(update);
        }
      } catch {
        failures = Math.min(failures + 1, 3);
      } finally {
        inFlight = false;
      }
    }

    function schedule() {
      const delay = REFRESH_MS * 2 ** failures * (0.8 + Math.random() * 0.4);
      timer = window.setTimeout(async () => {
        await refresh();
        if (!controller.signal.aborted) schedule();
      }, delay);
    }

    schedule();
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [postKey, openKey, applyUpdate]);

  return function beginLocalUpdate() {
    state.current.pending += 1;
    state.current.revision += 1;
    return () => { state.current.pending -= 1; };
  };
}
