import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { adminRequest, send } from "./api";
import type { Audit } from "./api";

export const panelUrl = (path = "") => `#interno${path ? `/${path}` : ""}`;
export const dateText = (value: string | null) => value
  ? new Date(value).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" })
  : "—";

export const states: Record<string, string> = {
  pending_email: "Correo sin confirmar", active: "Activa", suspended: "Suspendida", disabled: "Desactivada",
  pending: "Pendiente", in_review: "En revisión", needs_info: "Falta información", approved: "Aprobada",
  rejected: "Rechazada", revoked: "Revocada", resolved: "Resuelto", dismissed: "Desestimado",
  high: "Alta", normal: "Normal", sensitive: "Sensible",
  superadministrator: "Superadministrador", administrator: "Administrador", moderator: "Moderador", support: "Soporte",
  verifier: "Verificador", editor: "Editor de contenido", analyst: "Analista",
};
const auditLabels: Record<string, string> = {
  panel_enter: "Acceso al panel", panel_exit: "Salida del panel", panel_logout: "Cierre de sesión", panel_reauthentication: "Confirmación de identidad",
  suspend: "Suspensión de cuenta", reactivation: "Reactivación de cuenta", reactivate: "Reactivación de cuenta", disable: "Desactivación de cuenta",
  restrict_posting: "Restricción de publicaciones", restore_posting: "Restauración de publicaciones",
  role_changed: "Cambio de rol", warn: "Advertencia", self_delete: "Eliminación solicitada por el titular",
  daily_scheduled: "Escritura programada", invitation_created: "Invitación creada", invitation_revoked: "Invitación revocada", delete: "Eliminación de cuenta", suspension_expired: "Suspensión vencida",
  verification_in_review: "Vinculación en revisión", verification_needs_info: "Información solicitada",
  verification_approved: "Vinculación aprobada", verification_rejected: "Vinculación rechazada", verification_note: "Observación de vinculación",
  report_claim: "Caso tomado", report_assign: "Caso asignado", report_escalate: "Caso escalado", report_escalate_sensitive: "Escalación sensible", report_hide: "Contenido ocultado",
  report_dismiss: "Reporte desestimado", report_pending: "Reporte pendiente", report_in_review: "Reporte en revisión",
  report_needs_info: "Información pendiente",
};
export const auditLabel = (value: string) => auditLabels[value] ?? value;

type Result<T> = { data?: T; error?: string };

export function useAdminQuery<T>(key: string, load: (signal: AbortSignal) => Promise<T>) {
  const [revision, setRevision] = useState(0);
  const [stored, setStored] = useState<Result<T> & { key: string; revision: number }>();
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal).then((data) => {
      if (!controller.signal.aborted) setStored({ key, revision, data });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setStored({ key, revision, error: errorMessage(error) });
    });
    return () => controller.abort();
  }, [key, revision, load]);
  const result = stored?.key === key && stored.revision === revision ? stored : undefined;
  return { ...result, reload: () => setRevision((number) => number + 1) };
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "No se pudo completar la operación.";
}

export function Load<T>({ result, children }: { result: Result<T> & { reload: () => void }; children: (data: T) => ReactNode }) {
  if (result.error) return <div className="admin-card">
    <p className="feedback error" role="alert">{result.error}</p>
    <button className="feed-action" onClick={result.reload}>Reintentar</button>
  </div>;
  if (result.data === undefined) return <p role="status">Cargando…</p>;
  return children(result.data);
}

export function Table({ headings, rows, empty = "No hay resultados." }: {
  headings: string[]; rows: { key: string; cells: ReactNode[] }[]; empty?: string;
}) {
  if (!rows.length) return <p className="admin-empty">{empty}</p>;
  return <div className="admin-table-wrap"><table className="admin-table">
    <thead><tr>{headings.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead>
    <tbody>{rows.map((row) => <tr key={row.key}>{row.cells.map((cell, index) => <td key={index}>{cell}</td>)}</tr>)}</tbody>
  </table></div>;
}

export function Paging({ offset, next, change }: { offset: number; next: number | null; change: (offset: number) => void }) {
  if (!offset && next === null) return null;
  return <div className="admin-actions" aria-label="Paginación">
    <button type="button" className="feed-action" disabled={!offset} onClick={() => change(Math.max(0, offset - 25))}>Anterior</button>
    <button type="button" className="feed-action" disabled={next === null} onClick={() => next !== null && change(next)}>Siguiente</button>
  </div>;
}

export function AuditTrail({ rows, global = false }: { rows: Audit[]; global?: boolean }) {
  return <Table empty="Todavía no hay acciones registradas." headings={["Fecha", "Acción", "Responsable", ...(global ? ["Recurso"] : []), "Resultado", "Motivo"]}
    rows={rows.map((item) => ({ key: item.id, cells: [
      dateText(item.created_at), auditLabel(item.action), <code>{item.actor_id}</code>,
      ...(global ? [<span>{item.resource}<br /><code>{item.resource_id ?? "—"}</code></span>] : []),
      item.outcome === "success" ? "Confirmada" : "Denegada", item.reason ?? "—",
    ] }))} />;
}

export function ActionForm({ endpoint, actions, children, onDone }: {
  endpoint: string; actions: Record<string, string>; children?: (action: string) => ReactNode;
  onDone: () => void;
}) {
  const [action, setAction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (!action || busy || !window.confirm(`¿Confirmás esta acción? ${actions[action]}.`)) return;
    const reason = String(data.get("reason")).trim();
    if (!reason) { setError("Indicá el motivo."); return; }
    const until = data.get("until");
    const assignee = data.get("assignee_id");
    setBusy(true);
    setError("");
    try {
      await adminRequest(endpoint, send("POST", { action, reason,
        ...(typeof until === "string" && until ? { until: new Date(until).toISOString() } : {}),
        ...(typeof assignee === "string" && assignee.trim() ? { assignee_id: assignee.trim() } : {}),
      }));
      setAction("");
      onDone();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }
  if (!Object.keys(actions).length) return null;
  return <form className="admin-form admin-card" onSubmit={submit}>
    <label>Acción <select required value={action} onChange={(event) => setAction(event.target.value)} disabled={busy}>
      <option value="">Elegí una acción</option>
      {Object.entries(actions).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
    </select></label>
    {children?.(action)}
    <label>Motivo <textarea required name="reason" maxLength={500} rows={3} disabled={busy}
      placeholder={action === "warn" || action === "needs_info" && endpoint.startsWith("verifications/")
        ? "Este mensaje será visible para la persona" : "Registrá la decisión sin datos personales innecesarios"} /></label>
    {error && <p className="feedback error" role="alert">{error}</p>}
    <button className="primary-button" disabled={busy || !action}>{busy ? "Aplicando…" : "Confirmar acción"}</button>
  </form>;
}
