import { apiUrl, authenticatedFetch } from "../../api/client";

export type EntryKind = "journal" | "note" | "question";
export type EntryDraft = {
  kind: EntryKind; title: string; body: string; reference_ids: number[]; collection_ids: string[];
  question_status: "pending" | "answered" | null; conclusion: string;
};
export type Entry = EntryDraft & { id: string; created_at: string; updated_at: string };
export type EntrySearch = {
  kind: EntryKind; text: string; reference_id: number | null; collection_id: string | null;
  order: "recent" | "oldest"; offset: number;
};
export type GoalDraft = {
  title: string; description: string; start_date: string; target_date: string | null;
  frequency: "none" | "daily" | "weekly"; target: number;
};
export type Goal = GoalDraft & { id: string; status: "active" | "paused" | "completed"; progress: number; reading_run_id: string | null };
export type GoalAction = "pause" | "resume" | "advance" | "complete";
export const activityLabels = {
  scripture_opened: "Escritura consultada", favorite_saved: "Escritura guardada en favoritas",
  journal_created: "Entrada de diario creada", note_created: "Nota creada", question_created: "Pregunta creada",
  collection_opened: "Colección consultada", collection_updated: "Colección modificada", goal_completed: "Objetivo completado",
  plan_started: "Plan de lectura iniciado", milestone_completed: "Hito de lectura completado", plan_paused: "Plan de lectura en pausa",
  plan_resumed: "Plan de lectura reanudado", plan_completed: "Plan de lectura completado", plan_canceled: "Plan de lectura cancelado",
} as const;
export type ActivityKind = keyof typeof activityLabels;
export type Activity = { day: string; kind: ActivityKind; target_id: string; occurred_at: string };
export type ReminderDraft = {
  title: string; start_date: string; at_time: string; frequency: "once" | "daily" | "weekly"; enabled: boolean;
};
export type Reminder = ReminderDraft & { id: string; reading_run_id: string | null };
export type Summary = { journal: Entry[]; notes: Entry[]; questions: Entry[]; goals: Goal[]; activity: Activity[] };

export const pageSize = 25;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/spiritual/study/${path}`), init);
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof body?.detail === "string" ? body.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function json(method: "POST" | "PUT", body: unknown, signal?: AbortSignal): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal };
}

export const getSummary = (signal: AbortSignal) => request<Summary>("summary", { signal });
export const searchEntries = (criteria: EntrySearch, signal: AbortSignal) =>
  request<Entry[]>(`entries/search?limit=${pageSize + 1}`, json("POST", criteria, signal));
export const getEntry = (id: string, signal: AbortSignal) => request<Entry>(`entries/${id}`, { signal });
export const saveEntry = (draft: EntryDraft, id?: string) =>
  request<Entry>(id ? `entries/${id}` : "entries", json(id ? "PUT" : "POST", draft));
export const deleteEntry = (id: string) => request<void>(`entries/${id}`, { method: "DELETE" });

export function getHistory(filters: { kind: string; start: string; end: string; offset: number }, signal: AbortSignal, limit = pageSize + 1) {
  const query = new URLSearchParams({ offset: String(filters.offset), limit: String(limit) });
  if (filters.kind) query.set("kind", filters.kind);
  if (filters.start) query.set("start", filters.start);
  if (filters.end) query.set("end", filters.end);
  return request<Activity[]>(`history?${query}`, { signal });
}

export const recordScripture = (id: number) => request<void>("visits", json("POST", { kind: "scripture", reference_id: id }));
export const recordCollection = (id: string, signal: AbortSignal) =>
  request<void>("visits", json("POST", { kind: "collection", collection_id: id }, signal));
export const getGoals = (offset: number, signal: AbortSignal) =>
  request<Goal[]>(`goals?offset=${offset}&limit=${pageSize + 1}`, { signal });
export const getGoal = (id: string, signal: AbortSignal) => request<Goal>(`goals/${id}`, { signal });
export const saveGoal = (draft: GoalDraft, id?: string) =>
  request<Goal>(id ? `goals/${id}` : "goals", json(id ? "PUT" : "POST", draft));
export const changeGoal = (id: string, action: GoalAction, amount?: number, expectedProgress?: number) =>
  request<Goal>(`goals/${id}/actions`, json("POST", { action, amount, expected_progress: expectedProgress }));
export const deleteGoal = (id: string) => request<void>(`goals/${id}`, { method: "DELETE" });
export const getReminders = (signal: AbortSignal) => request<Reminder[]>("reminders", { signal });
export const getDueReminders = (signal: AbortSignal) => request<Reminder[]>("reminders/due", { signal });
export const saveReminder = (draft: ReminderDraft, id?: string) =>
  request<Reminder>(id ? `reminders/${id}` : "reminders", json(id ? "PUT" : "POST", draft));
export const deleteReminder = (id: string) => request<void>(`reminders/${id}`, { method: "DELETE" });

export type TalkSource =
  | { kind: "scripture"; reference_id: number; note: string }
  | { kind: "resource"; title: string; url: string; note: string };
export type TalkDraft = { title: string; talk_date: string | null; thoughts: string; body: string; sources: TalkSource[] };
export type Talk = TalkDraft & { id: string };
export type TalkSummary = Pick<Talk, "id" | "title" | "talk_date">;

export const getTalks = (offset: number, signal: AbortSignal) =>
  request<TalkSummary[]>(`talks?offset=${offset}&limit=${pageSize + 1}`, { signal });
export const getTalk = (id: string, signal: AbortSignal) => request<Talk>(`talks/${id}`, { signal });
export const saveTalk = (draft: TalkDraft, id?: string) =>
  request<Talk>(id ? `talks/${id}` : "talks", json(id ? "PUT" : "POST", draft));
export const deleteTalk = (id: string) => request<void>(`talks/${id}`, { method: "DELETE" });
