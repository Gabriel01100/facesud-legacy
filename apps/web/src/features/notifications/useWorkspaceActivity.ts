import { useCallback, useEffect, useState } from "react";
import { useVisibleRefresh } from "../home/useVisibleRefresh";
import { getWorkspaceActivity } from "./api";
import type { WorkspaceActivity } from "./api";

export function useWorkspaceActivity(accountId?: string) {
  const [current, setCurrent] = useState<{ accountId: string; activity: WorkspaceActivity }>();
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((previous) => previous + 1), []);
  const load = useCallback(async (signal: AbortSignal) => {
    if (!accountId) return;
    const activity = await getWorkspaceActivity(signal);
    if (!signal.aborted) setCurrent({ accountId, activity });
  }, [accountId, revision]);

  useVisibleRefresh(load, 30_000, Boolean(accountId));
  useEffect(() => { if (!accountId) setCurrent(undefined); }, [accountId]);

  return { activity: current?.accountId === accountId ? current?.activity : undefined, refresh };
}
