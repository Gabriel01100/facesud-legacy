import { apiUrl, authenticatedFetch } from "../../api/client";

export type Unit = {
  id: string; parent_id: string | null; unit_type: "branch" | "ward" | "stake";
  name: string; country_code: string; administrative_area: string | null; locality: string | null;
};
export type UnitDetails = Pick<Unit, "name" | "administrative_area" | "locality">;
export type Sector = { id: string; name: string; description: string };
export type DirectoryMember = { display_name: string | null; username: string | null };
export const unitLabel = { branch: "Rama", ward: "Barrio", stake: "Estaca" } as const;

async function request<T>(path: string, init?: RequestInit) {
  const response = await authenticatedFetch(apiUrl(`/api/v1/community/${path}`), init);
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof data?.detail === "string" ? data.detail : "No se pudo completar la operación.");
  }
  return await response.json() as T;
}

const json = (method: "POST" | "PUT", data: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

export const getMyUnits = (signal: AbortSignal) => request<Unit[]>("units/me", { signal });
export const getSuggestedUnits = (signal: AbortSignal) => request<Unit[]>("units/suggested", { signal });
export const getDirectory = (unit: string, offset: number, signal: AbortSignal) =>
  request<DirectoryMember[]>(`units/${unit}/members?offset=${offset}&limit=26`, { signal });
export const updateCommunity = (unit: string, data: UnitDetails) =>
  request<Unit>(`units/${unit}`, json("PUT", data));
export const getSectors = (unit: string, signal: AbortSignal) => request<Sector[]>(`units/${unit}/sectors`, { signal });
export const addSector = (unit: string, data: Pick<Sector, "name" | "description">) =>
  request<Sector>(`units/${unit}/sectors`, json("POST", data));
