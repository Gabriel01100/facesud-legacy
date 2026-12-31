import { useCallback, useRef, useState } from "react";
import { useVisibleRefresh } from "./useVisibleRefresh";

type Page<Item, Cursor> = { items: Item[]; next: Cursor | null };
type InboxSnapshot<Item, Cursor> = Page<Item, Cursor> & { scope: string; pages: number };
const pollInterval = 12_000;

export function useLiveInbox<Item extends { id: string }, Cursor>(
  scope: string,
  loadPage: (cursor?: Cursor, signal?: AbortSignal) => Promise<Page<Item, Cursor>>,
  paused = false,
  onLoaded?: (items: Item[]) => void,
) {
  const [snapshot, setSnapshot] = useState<InboxSnapshot<Item, Cursor>>();
  const current = snapshot?.scope === scope ? snapshot : undefined;
  const latest = useRef(current);
  latest.current = current;
  const [loadingMore, setLoadingMore] = useState(false);
  const [failure, setFailure] = useState<{ scope: string; message: string }>();
  const error = failure?.scope === scope ? failure.message : "";
  const [paginationError, setPaginationError] = useState<{ scope: string; message: string }>();
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => {
    setPaginationError(undefined);
    setRevision((value) => value + 1);
  }, []);

  const poll = useCallback(async (signal: AbortSignal) => {
    const pageCount = latest.current?.pages ?? 1;
    const rows = new Map<string, Item>();
    let next: Cursor | null = null;
    let loaded = 0;
    try {
      do {
        const page = await loadPage(next ?? undefined, signal);
        if (signal.aborted) return;
        for (const item of page.items) rows.set(item.id, item);
        next = page.next;
        loaded++;
      } while (next !== null && loaded < pageCount);
      const items = [...rows.values()];
      setSnapshot({ scope, items, next, pages: pageCount });
      onLoaded?.(items);
      setFailure(undefined);
    } catch (cause) {
      if (!signal.aborted && !latest.current) {
        setFailure({ scope, message: cause instanceof Error ? cause.message : "No se pudo actualizar la lista." });
      }
    }
  }, [loadPage, onLoaded, scope, revision]);

  useVisibleRefresh(poll, pollInterval * (current?.pages ?? 1), !paused && !loadingMore);

  async function loadMore() {
    if (!current || current.next === null || loadingMore || paused) return;
    setLoadingMore(true);
    setPaginationError(undefined);
    try {
      const page = await loadPage(current.next);
      const rows = new Map(current.items.map((item) => [item.id, item]));
      for (const item of page.items) rows.set(item.id, item);
      const items = [...rows.values()];
      setSnapshot({ scope, items, next: page.next, pages: current.pages + 1 });
      onLoaded?.(items);
    } catch (cause) {
      setPaginationError({ scope, message: cause instanceof Error ? cause.message : "No se pudo cargar la página." });
    } finally {
      setLoadingMore(false);
    }
  }

  function updateItems(update: (items: Item[]) => Item[]) {
    setSnapshot((value) => value?.scope === scope ? { ...value, items: update(value.items) } : value);
  }

  return {
    items: current?.items ?? [], next: current?.next, error: paginationError?.scope === scope ? paginationError.message : error,
    loading: !current && !error,
    loadingMore, loadMore, refresh, updateItems,
  };
}
