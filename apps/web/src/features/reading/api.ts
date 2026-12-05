import { apiUrl, authenticatedFetch } from "../../api/client";
import type { Reminder, ReminderDraft } from "../study/api";

export type Frequency = "daily" | "weekly" | "weekdays" | "custom";
export type Milestone = { title: string; description: string; reference_ids: number[]; day_offset: number };
export type PlanDraft = {
  title: string; description: string; objective: string; estimated_days: number; preferred_start: string | null;
  frequency: Frequency; weekdays: number[]; milestones: Milestone[];
};
export type Plan = PlanDraft & { id: string; category: "official" | "facesud" | "personal"; source_url: string | null; editable: boolean };
export type Step = Omit<Milestone, "day_offset"> & {
  id: string; position: number; studied_ids: number[]; status: "pending" | "in_progress" | "completed";
  started_at: string | null; completed_at: string | null; scheduled_date: string; overdue: boolean; note: string;
};
export type RunStatus = "active" | "paused" | "completed" | "canceled";
export type Run = {
  id: string; plan_id: string; title: string; description: string; objective: string; status: RunStatus;
  start_date: string; estimated_end: string; ended_at: string | null; completed_count: number; total: number;
  next_step: Step | null; last_completed: Step | null; goal_id: string | null; restart_of: string | null;
};
export type Detail = Run & { steps: Step[]; reminder: Reminder | null };

export const stateLabels = {
  active: "Activo", paused: "En pausa", completed: "Completado", canceled: "Cancelado",
} as const;

export const cadenceLabels = { daily: "Diaria", weekly: "Semanal", weekdays: "Días de la semana", custom: "Personalizada" };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/spiritual/reading/${path}`), init);
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof body?.detail === "string" ? body.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function json(method: "POST" | "PUT", body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const listPlans = (mine: boolean, offset: number, signal: AbortSignal) =>
  request<Plan[]>(`plans?mine=${mine}&offset=${offset}&limit=26`, { signal });
export const getPlan = (id: string, signal: AbortSignal) => request<Plan>(`plans/${id}`, { signal });
export const savePlan = (draft: PlanDraft, id?: string) =>
  request<Plan>(id ? `plans/${id}` : "plans", json(id ? "PUT" : "POST", draft));
export const deletePlan = (id: string) => request<void>(`plans/${id}`, { method: "DELETE" });
export const startPlan = (id: string, date: string | null) => request<Detail>(`plans/${id}/start`, json("POST", { start_date: date }));
export const listRuns = (status: RunStatus | "", offset: number, signal: AbortSignal) => {
  const filters = new URLSearchParams({ offset: String(offset), limit: "26" });
  if (status) filters.set("status", status);
  return request<Run[]>(`runs?${filters}`, { signal });
};
export const getRun = (id: string, signal: AbortSignal) => request<Detail>(`runs/${id}`, { signal });
export const getRunByStep = (id: string, signal: AbortSignal) => request<Detail>(`steps/${id}/run`, { signal });
export const runAction = (id: string, action: "pause" | "resume" | "cancel") =>
  request<Detail>(`runs/${id}/actions`, json("POST", { action }));
export const restartPlan = (id: string, date: string | null) =>
  request<Detail>(`runs/${id}/restart`, json("POST", { start_date: date }));
export const updateStep = (runId: string, stepId: string, data: Partial<Pick<Step, "status" | "scheduled_date" | "note" | "studied_ids">>) =>
  request<Detail>(`runs/${runId}/steps/${stepId}`, json("PUT", data));
export const linkGoal = (runId: string, goalId: string | null) =>
  request<Detail>(`runs/${runId}/goal`, json("PUT", { goal_id: goalId }));
export const saveReadingReminder = (runId: string, data: ReminderDraft) =>
  request<Detail>(`runs/${runId}/reminder`, json("PUT", data));
