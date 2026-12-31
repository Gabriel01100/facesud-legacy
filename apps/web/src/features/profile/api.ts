import { apiUrl, authenticatedFetch } from "../../api/client";
import type { Post } from "../social/types";
import type { Collection } from "../spiritual/api";
import type { CommunityProfile, Profile, ProfileTarget, ProfileUpdate } from "./types";

const PROFILE_URL = apiUrl("/api/v1/profile/me");
const AVATAR_URL = apiUrl("/api/v1/profile/me/avatar");

export async function getMyProfile(signal?: AbortSignal): Promise<Profile> {
  const response = await authenticatedFetch(PROFILE_URL, {
    signal, headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(response.status === 401 ? "Tu sesión venció. Iniciá sesión nuevamente." : "No se pudo cargar tu perfil.");
  }
  return response.json() as Promise<Profile>;
}

export async function updateMyProfile(changes: ProfileUpdate): Promise<Profile> {
  const response = await authenticatedFetch(PROFILE_URL, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(changes),
  });
  if (response.status === 409) throw new Error("Ese nombre de usuario ya está en uso.");
  if (response.status === 422) throw new Error("Revisá los datos: el usuario debe tener entre 3 y 24 caracteres y la biografía hasta 280.");
  if (!response.ok) throw new Error("No se pudieron guardar los cambios del perfil.");
  return response.json() as Promise<Profile>;
}

export async function getMyAvatarBlob(): Promise<Blob | null> {
  const response = await authenticatedFetch(AVATAR_URL, {
    headers: { Accept: "image/webp" },
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("No se pudo cargar tu fotografía de perfil.");
  return response.blob();
}

export async function uploadMyAvatar(file: File): Promise<void> {
  const body = new FormData();
  body.append("file", file);
  const response = await authenticatedFetch(AVATAR_URL, {
    method: "POST",
    body,
  });
  if (response.status === 413) throw new Error("La fotografía supera el límite de 5 MiB.");
  if (response.status === 422) throw new Error("El archivo no es una imagen JPEG, PNG o WebP válida.");
  if (!response.ok) throw new Error("No se pudo guardar la fotografía de perfil.");
}

export async function deleteMyAvatar(): Promise<void> {
  const response = await authenticatedFetch(AVATAR_URL, { method: "DELETE" });
  if (!response.ok) throw new Error("No se pudo eliminar la fotografía de perfil.");
}

export async function getCommunityProfile(kind: ProfileTarget["kind"], id: string, signal?: AbortSignal) {
  const source = kind === "person" ? "from-directory" : kind === "friend" ? "from-friend" : `from-content/${kind}`;
  const response = await authenticatedFetch(apiUrl(`/api/v1/profile/${source}/${encodeURIComponent(id)}`), { signal });
  if (response.status === 404) throw new Error("El perfil ya no está disponible.");
  if (!response.ok) throw new Error("No se pudo cargar el perfil.");
  return response.json() as Promise<CommunityProfile>;
}

export class ProfileUnavailableError extends Error {}

export type PostCursor = { before: string; before_id: string };

async function activity<T>(section: "posts" | "collections", target: ProfileTarget | undefined,
  params: URLSearchParams, signal: AbortSignal) {
  if (target) {
    params.set("kind", target.kind);
    params.set("source_id", target.id);
  }
  const response = await authenticatedFetch(apiUrl(`/api/v1/profile/activity/${section}?${params}`), { signal });
  if (response.status === 404) throw new ProfileUnavailableError("El perfil ya no está disponible.");
  if (!response.ok) throw new Error("No se pudo cargar esta sección.");
  return response.json() as Promise<T>;
}

export async function getProfilePosts(target: ProfileTarget | undefined, photosOnly: boolean, cursor: PostCursor | null, signal: AbortSignal) {
  const params = new URLSearchParams(cursor ?? {});
  if (photosOnly) params.set("photos_only", "true");
  const page = await activity<{ items: Post[]; next_before: string | null; next_before_id: string | null }>("posts", target, params, signal);
  return {
    items: page.items,
    next: page.next_before && page.next_before_id ? { before: page.next_before, before_id: page.next_before_id } : null,
  };
}

export async function getProfileCollections(target: ProfileTarget | undefined, offset: number | null, signal: AbortSignal) {
  const page = await activity<{ items: Collection[]; next_offset: number | null }>(
    "collections", target, new URLSearchParams({ offset: String(offset ?? 0) }), signal,
  );
  return { items: page.items, next: page.next_offset };
}

export type PersonResult = { id: string; display_name: string | null; username: string | null; avatar_url: string | null };

export type PersonSuggestion = PersonResult & { mutual_friends: boolean; related_community: boolean };

export async function getPersonSuggestions(signal: AbortSignal) {
  const response = await authenticatedFetch(apiUrl("/api/v1/profile/people/suggestions"), { signal });
  if (!response.ok) throw new Error("No se pudieron cargar las sugerencias de amigos.");
  return response.json() as Promise<PersonSuggestion[]>;
}

export async function findPeople(term: string, offset: number, signal: AbortSignal) {
  const response = await authenticatedFetch(apiUrl(`/api/v1/profile/people/search?offset=${offset}`), {
    method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ term }),
  });
  if (!response.ok) throw new Error("No se pudo completar la búsqueda.");
  return response.json() as Promise<{ items: PersonResult[]; next_offset: number | null }>;
}

export async function getPeopleHistory(signal: AbortSignal) {
  const response = await authenticatedFetch(apiUrl("/api/v1/profile/people/history"), { signal });
  if (!response.ok) throw new Error("No se pudo cargar el historial.");
  return response.json() as Promise<string[]>;
}

export async function clearPeopleHistory() {
  const response = await authenticatedFetch(apiUrl("/api/v1/profile/people/history"), { method: "DELETE" });
  if (!response.ok) throw new Error("No se pudo borrar el historial.");
}

type ContactState = "unavailable" | "none" | "incoming" | "outgoing" | "accepted";
export type ProfileContact = { friendship: ContactState; messaging: ContactState; conversation_id: string | null };
export type ProfileContactAction = "friendship" | "accept_friendship" | "message";

export async function getProfileContact(target: ProfileTarget, signal: AbortSignal) {
  const query = new URLSearchParams({ kind: target.kind, source_id: target.id });
  const response = await authenticatedFetch(apiUrl(`/api/v1/profile/contact?${query}`), { signal });
  if (!response.ok) throw new Error("No se pudieron cargar las opciones de contacto.");
  return response.json() as Promise<ProfileContact>;
}

export async function changeProfileContact(target: ProfileTarget, action: ProfileContactAction) {
  const response = await authenticatedFetch(apiUrl("/api/v1/profile/contact"), {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind: target.kind, source_id: target.id, action }),
  });
  if (!response.ok) throw new Error("La solicitud ya no está disponible.");
  return response.json() as Promise<ProfileContact>;
}
