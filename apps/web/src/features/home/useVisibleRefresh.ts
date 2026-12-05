import { useEffect } from "react";

export function useVisibleRefresh(load: (signal: AbortSignal) => Promise<void>, interval?: number, enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let busy = false;
    async function refresh() {
      if (document.hidden || busy || controller.signal.aborted) return;
      if (!interval) document.removeEventListener("visibilitychange", refreshVisible);
      busy = true;
      try {
        await load(controller.signal);
      } finally {
        busy = false;
      }
    }
    const refreshVisible = () => void refresh().catch(() => undefined);
    document.addEventListener("visibilitychange", refreshVisible);
    refreshVisible();
    const timer = interval ? window.setInterval(refreshVisible, interval) : undefined;
    return () => {
      controller.abort();
      if (timer !== undefined) window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
    };
  }, [enabled, interval, load]);
}
