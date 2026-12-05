import { apiUrl, authenticatedFetch } from "../../api/client";

export type AccountAction = "suspend" | "reactivate" | "delete";
export type ManagedAccount = {
  id: string; email: string; status: "active" | "suspended" | "pending_email" | "disabled"; manageable: boolean;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/auth/${path}`), init);
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof data?.detail === "string" ? data.detail : "No se pudo completar la operación.");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const deleteOwnAccount = (password: FormDataEntryValue | null) => request<void>("me", {
  method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ current_password: password }),
});

export const getAccountAdminAccess = (signal: AbortSignal) =>
  request<{ can_manage_accounts: boolean }>("admin/access", { signal });

export function getManagedAccounts(query: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ q: query, offset: String(offset), limit: "26" });
  return request<ManagedAccount[]>(`admin/accounts?${params}`, { signal });
}

export const performAccountAction = (id: string, action: AccountAction) => request<void>(`admin/accounts/${id}/actions`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action }),
});
