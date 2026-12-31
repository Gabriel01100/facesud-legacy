import { apiUrl, authenticatedFetch } from "../../api/client";

export type EventPreference = {
  attendance: "accepted" | "declined" | null;
  reminder_enabled: boolean;
  share_attendance: boolean;
};

export type EventDraft = {
  sector_id?: string | null;
  title: string;
  event_type: string;
  starts_at: string;
  presiding_authority: string;
};

export type EventResult = EventPreference & { accepted_names: string[] };

export type CommunityEvent = EventDraft & EventResult & {
  id: string;
  unit_id: string;
  unit_name: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(apiUrl(`/api/v1/community/${path}`), init);
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof body?.detail === "string" ? body.detail : "No se pudo completar la operación de actividades.");
  }
  return response.json() as Promise<T>;
}

export function getEvents(unitId: string, signal: AbortSignal, sectorId?: string) {
  return request<CommunityEvent[]>(`units/${unitId}/events${sectorId ? `?sector_id=${sectorId}` : ""}`, { signal });
}

export function createEvent(unitId: string, data: EventDraft) {
  return request<CommunityEvent>(`units/${unitId}/events`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
}

export function saveEventResponse(eventId: string, preference: EventPreference) {
  return request<EventResult>(`events/${eventId}/response`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(preference),
  });
}

export const getUpcomingEvents = (signal: AbortSignal) => request<CommunityEvent[]>("events/upcoming", { signal });

export function eventCalendarUrl(event: CommunityEvent) {
  return `#comunidad/actividades/${event.unit_id}${event.sector_id ? `/${event.sector_id}` : ""}`;
}

export function getEventReminders(signal: AbortSignal) {
  return request<CommunityEvent[]>("events/reminders", { signal });
}

export function formatEventTime(value: string) {
  return new Intl.DateTimeFormat("es-AR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}
