import { useCallback, useEffect, useRef } from "react";
import { markNoticesRead } from "./api";
import type { Notice } from "./api";

export function useNotificationVisit(accountId: string | undefined, open: boolean, refreshActivity: () => void) {
  const visit = useRef<{ accountId: string; ids: Set<string> } | undefined>(undefined);
  const pending = useRef<Promise<void> | undefined>(undefined);

  const rememberNotices = useCallback((items: Notice[]) => {
    if (!accountId) return;
    if (visit.current?.accountId !== accountId) visit.current = { accountId, ids: new Set() };
    for (const item of items) {
      if (item.read) visit.current.ids.delete(item.id);
      else visit.current.ids.add(item.id);
    }
  }, [accountId]);

  const finishVisit = useCallback(() => {
    const current = visit.current;
    visit.current = undefined;
    if (!accountId || current?.accountId !== accountId || current.ids.size === 0) {
      return pending.current ?? Promise.resolve();
    }
    const save = (pending.current ?? Promise.resolve())
      .then(() => markNoticesRead([...current.ids]))
      .catch(() => undefined)
      .finally(() => {
        if (pending.current === save) pending.current = undefined;
        refreshActivity();
      });
    pending.current = save;
    return save;
  }, [accountId, refreshActivity]);

  useEffect(() => {
    if (!accountId) visit.current = undefined;
    else if (!open) void finishVisit();
  }, [accountId, open, finishVisit]);

  return { rememberNotices, finishVisit };
}
