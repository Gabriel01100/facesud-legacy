import { apiUrl, authenticatedFetch } from "../../api/client";

export type Access = { role: string | null; permissions: string[]; write_ready: boolean };
export type Page<T> = { items: T[]; next_offset: number | null };
export type Account = {
  id: string; display_name: string | null; username: string | null; email: string | null;
  status: string; email_verified: boolean; created_at: string; last_seen_at: string | null;
  suspended_until: string | null; manageable: boolean; posting_restricted: boolean;
};
export type Verification = {
  id: string; unit_name: string; username: string | null; state: string;
  requested_at: string; reviewed_at: string | null;
};
export type Report = {
  id: string; target_kind: string; reason: string; created_at: string; state: string; priority: string;
  assignee_id: string | null; resolver_id: string | null; resolved_at: string | null;
};
export type Audit = {
  id: string; action: string; actor_id: string; resource: string; resource_id: string | null;
  outcome: string; reason: string | null; created_at: string;
};
export type Group = { id: string; name: string; unit_name: string };
export type Search = {
  accounts?: Account[]; verifications?: Verification[]; reports?: Report[]; groups?: Group[];
  posts?: { id: string; snippet: string }[];
};
export const seriesKeys = ["registrations", "activity", "posts", "reports_opened", "reports_resolved"] as const;
export type Overview = {
  metrics: Record<string, number>;
  series: ({ day: string } & Record<(typeof seriesKeys)[number], number>)[];
  recent: { at: string; kind: string }[];
};

export function send(method: "POST" | "PUT" | "DELETE", body?: object): RequestInit {
  return { method, ...(body ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}) };
}

export async function adminRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/admin/${path}`), init);
  if (!response.ok) {
    const error = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof error?.detail === "string" ? error.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const adminAccess = (signal?: AbortSignal) => adminRequest<Access>("access", { signal });
