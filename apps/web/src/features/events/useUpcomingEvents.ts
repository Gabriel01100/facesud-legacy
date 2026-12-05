import { useEffect, useReducer } from "react";

const MAX_TIMEOUT_MS = 2_147_483_647;

export function useUpcomingEvents<T extends { starts_at: string }>(events: T[] | undefined): T[] {
  const [revision, refresh] = useReducer((previous: number) => previous + 1, 0);
  const now = Date.now();
  const upcoming = events?.filter((event) => Date.parse(event.starts_at) > now) ?? [];
  const nextStart = upcoming.reduce((earliest, event) => Math.min(earliest, Date.parse(event.starts_at)), Infinity);

  useEffect(() => {
    if (!Number.isFinite(nextStart)) return;
    const delay = Math.min(MAX_TIMEOUT_MS, Math.max(0, nextStart - Date.now()));
    const timer = window.setTimeout(refresh, delay);
    function refreshWhenVisible() {
      if (!document.hidden) refresh();
    }
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, [nextStart, revision]);

  return upcoming;
}
