import type { Scripture } from "../spiritual/references";
import { apiUrl, authenticatedFetch } from "../../api/client";

export const reportReasons = {
  spam: "Spam",
  minor_safety: "Riesgo para una persona menor de edad",
  impersonation: "Suplantación",
  harassment: "Acoso",
  inappropriate: "Contenido inapropiado",
  other: "Otro motivo",
};

export type ReportReason = keyof typeof reportReasons;
export type TargetKind = "post" | "comment";
export type ReportTarget = TargetKind | "image" | "sector";
export type Decision = "dismiss" | "hide";

export type ReviewItem = {
  id: string;
  target_kind: TargetKind;
  body: string | null;
  scripture?: Scripture;
  reason: ReportReason;
  note: string | null;
  image_urls: string[];
  video_url?: string | null;
  created_at: string;
};

const basePath = "/api/v1/moderation";

function post(path: string, data: object) {
  return authenticatedFetch(apiUrl(basePath + path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function sendReport(targetKind: ReportTarget, targetId: string, reason: ReportReason, note: string) {
  const response = await post("/reports", { target_kind: targetKind, target_id: targetId, reason, note });
  if (response.status === 404) throw new Error("El contenido ya no está disponible.");
  if (!response.ok) throw new Error("No se pudo enviar el reporte.");
}

export async function reportProfile(kind: string, id: string, reason: ReportReason, note: string) {
  const response = await authenticatedFetch(apiUrl(`/api/v1/profile/report/${kind}/${id}`), {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason, note }),
  });
  if (!response.ok) throw new Error("No se pudo reportar este perfil.");
}

export async function getModerationAccess(): Promise<boolean> {
  const response = await authenticatedFetch(apiUrl(basePath + "/access"));
  if (!response.ok) return false;
  const data = (await response.json()) as { can_review: boolean };
  return data.can_review;
}

export async function getReviewQueue(): Promise<ReviewItem[]> {
  const response = await authenticatedFetch(apiUrl(basePath + "/queue"));
  if (response.status === 403) throw new Error("Ya no tenés permiso para moderar esta unidad.");
  if (!response.ok) throw new Error("No se pudieron cargar los reportes.");
  return response.json() as Promise<ReviewItem[]>;
}

export async function resolveReport(id: string, decision: Decision, note: string) {
  const response = await post(`/queue/${id}/resolve`, { decision, note });
  if (response.status === 409) {
    throw new Error("El reporte o su contenido cambió. Actualizá la lista para continuar.");
  }
  if (!response.ok) throw new Error("No se pudo guardar la resolución.");
}
