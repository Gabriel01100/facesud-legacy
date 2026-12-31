import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import PrivateVideo from "../../components/PrivateVideo";
import PrivateImage from "../../components/PrivateImage";
import { reportReasons } from "../moderation/api";
import { adminRequest, send } from "./api";
import type { Access, Account, Audit, Group, Page, Report, Verification } from "./api";
import { ActionForm, AuditTrail, dateText, Load, Paging, panelUrl, states, Table, useAdminQuery } from "./AdminControls";

const accountStates = ["active", "pending_email", "suspended", "disabled"];
const verificationStates = ["pending", "in_review", "needs_info", "approved", "rejected", "revoked"];
const reportStates = ["pending", "in_review", "needs_info", "resolved", "dismissed"];
const labels = (value: string) => states[value] ?? value;
const targetLabels: Record<string, string> = {
  post: "Publicación", comment: "Comentario", account: "Perfil", image: "Imagen", sector: "Sector",
};
const reason = (value: string) => reportReasons[value as keyof typeof reportReasons] ?? value;

export function AccountLink({ entry }: { entry: Account }) {
  return <a href={panelUrl(`usuarios/${entry.id}`)}>{entry.display_name || (entry.username ? `@${entry.username}` : entry.id)}</a>;
}

export function ReportLink({ entry }: { entry: Report }) {
  return <a href={panelUrl(`reportes/${entry.id}`)}>{reason(entry.reason)}</a>;
}

export function VerificationLink({ entry }: { entry: Verification }) {
  return <a href={panelUrl(`verificaciones/${entry.id}`)}>{entry.unit_name}</a>;
}

export function Accounts({ access }: { access: Access }) {
  const [filters, setFilters] = useState({ q: "", status: "", verified: "", since: "", until: "" });
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => adminRequest<Page<Account>>(`accounts/search?offset=${offset}`, {
    ...send("POST", { q: filters.q, status: filters.status || null,
      verified: filters.verified ? filters.verified === "true" : null,
      since: filters.since || null, until: filters.until || null }), signal,
  }), [filters, offset]);
  const result = useAdminQuery("accounts", load);

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setFilters({ q: String(data.get("q")), status: String(data.get("status")),
      verified: String(data.get("verified")), since: String(data.get("since")), until: String(data.get("until")) });
    setOffset(0);
  }

  const seeEmail = access.permissions.includes("accounts.email");
  return <>
    <form className="admin-filters" onSubmit={filter}>
      <label>Buscar <input name="q" type="search" maxLength={320} placeholder={seeEmail ? "Nombre, usuario, correo o ID" : "Nombre, usuario o ID"} /></label>
      <label>Estado <select name="status"><option value="">Todos</option>{accountStates.map((state) =>
        <option key={state} value={state}>{labels(state)}</option>)}</select></label>
      <label>Correo confirmado <select name="verified"><option value="">Todos</option><option value="true">Sí</option><option value="false">No</option></select></label>
      <label>Registro desde <input name="since" type="date" /></label>
      <label>Hasta <input name="until" type="date" /></label>
      <button className="feed-action">Aplicar filtros</button>
    </form>
    <Load result={result}>{(page) => <>
      <Table headings={["Cuenta", ...(seeEmail ? ["Correo"] : []), "Estado", "Registro", "Última actividad"]}
        rows={page.items.map((entry) => ({ key: entry.id, cells: [
          <><AccountLink entry={entry} />{entry.username && <small>@{entry.username}</small>}</>,
          ...(seeEmail ? [entry.email] : []), labels(entry.status), dateText(entry.created_at), dateText(entry.last_seen_at),
        ] }))} />
      <Paging offset={offset} next={page.next_offset} change={setOffset} />
    </>}</Load>
  </>;
}

export function AccountDetail({ id, access }: { id: string; access: Access }) {
  const load = useCallback((signal: AbortSignal) => adminRequest<{ account: Account; history?: Audit[]; reports?: Report[] }>(
    `accounts/${id}`, { signal },
  ), [id]);
  const result = useAdminQuery(id, load);
  const manage = access.permissions.includes("accounts.manage");
  const discipline = access.permissions.includes("accounts.discipline");
  return <Load result={result}>{({ account, history, reports }) => {
    const actions: Record<string, string> = {};
    if (account.manageable && (manage || discipline)) {
      if (account.status === "active") actions.warn = "Enviar advertencia";
      if (access.permissions.includes("accounts.erase")) actions.delete = "Eliminar cuenta y sus datos";
      if (account.status === "active") actions.suspend = manage ? "Suspender" : "Suspender hasta 7 días";
      if (manage && ["suspended", "disabled"].includes(account.status)) actions.reactivate = "Reactivar";
      if (manage && ["active", "suspended"].includes(account.status)) actions.disable = "Desactivar";
      if (account.status === "active") {
        if (account.posting_restricted) actions.restore_posting = "Restaurar publicaciones";
        else actions.restrict_posting = "Restringir nuevas publicaciones y comentarios";
      }
    }
    return <>
      <a href={panelUrl("usuarios")}>Volver a usuarios</a>
      <section className="admin-card"><h2>{account.display_name || account.username || "Cuenta"}</h2>
        <dl className="admin-facts">
          <div><dt>Identificador</dt><dd><code>{account.id}</code></dd></div>
          <div><dt>Usuario</dt><dd>{account.username ? `@${account.username}` : "—"}</dd></div>
          {account.email && <div><dt>Correo</dt><dd>{account.email}</dd></div>}
          <div><dt>Estado</dt><dd>{labels(account.status)}</dd></div>
          <div><dt>Correo confirmado</dt><dd>{account.email_verified ? "Sí" : "No"}</dd></div>
          <div><dt>Registro</dt><dd>{dateText(account.created_at)}</dd></div>
          <div><dt>Última actividad</dt><dd>{dateText(account.last_seen_at)}</dd></div>
          {account.suspended_until && <div><dt>Fin de suspensión</dt><dd>{dateText(account.suspended_until)}</dd></div>}
          {account.posting_restricted && <div><dt>Restricción</dt><dd>Publicaciones y comentarios nuevos</dd></div>}
        </dl>
      </section>
      <ActionForm endpoint={`accounts/${id}/actions`} actions={actions} onDone={result.reload}>
        {(action) => action === "suspend" && <label>Fin de suspensión {manage ? "(opcional)" : ""}
          <input type="datetime-local" name="until" required={!manage} /></label>}
      </ActionForm>
      {history && <section className="admin-card"><h2>Antecedentes administrativos</h2><AuditTrail rows={history} /></section>}
      {reports && <section className="admin-card"><h2>Reportes relacionados</h2>
        {reports.length ? <ul>{reports.map((entry) => <li key={entry.id}><ReportLink entry={entry} /> · {labels(entry.state)}</li>)}</ul>
          : <p>Sin reportes visibles.</p>}
      </section>}
    </>;
  }}</Load>;
}

export function Queue({ kind }: { kind: "verifications" | "reports" }) {
  const isVerification = kind === "verifications";
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => adminRequest<Page<Report | Verification>>(
    `${kind}?offset=${offset}${status ? `&status=${status}` : ""}`, { signal },
  ), [kind, offset, status]);
  const result = useAdminQuery(kind, load);
  return <>
    <div className="admin-filters"><label>Estado <select value={status} onChange={(event) => {
      setStatus(event.target.value); setOffset(0);
    }}>
      <option value="">Todos</option>{(isVerification ? verificationStates : reportStates).map((state) =>
        <option key={state} value={state}>{labels(state)}</option>)}
    </select></label></div>
    <Load result={result}>{(page) => <>
      <Table headings={isVerification ? ["Comunidad", "Usuario", "Estado", "Solicitud"] : ["Motivo", "Tipo", "Estado", "Prioridad", "Fecha"]}
        rows={page.items.map((entry) => ({ key: entry.id, cells: "unit_name" in entry ? [
          <VerificationLink entry={entry} />, entry.username ? `@${entry.username}` : "—", labels(entry.state), dateText(entry.requested_at),
        ] : [<ReportLink entry={entry} />, targetLabels[entry.target_kind] ?? entry.target_kind, labels(entry.state),
          labels(entry.priority), dateText(entry.created_at)] }))} />
      <Paging offset={offset} next={page.next_offset} change={setOffset} />
    </>}</Load>
  </>;
}

export function VerificationDetail({ id }: { id: string }) {
  const load = useCallback((signal: AbortSignal) => adminRequest<{ verification: Verification; history: Audit[]; reply: string | null }>(
    `verifications/${id}`, { signal },
  ), [id]);
  const result = useAdminQuery(id, load);
  return <Load result={result}>{({ verification, history, reply }) => <>
    <a href={panelUrl("verificaciones")}>Volver a verificaciones</a>
    <section className="admin-card"><h2>{verification.unit_name}</h2>
      <p>{verification.username ? `@${verification.username} · ` : ""}{labels(verification.state)} · {dateText(verification.requested_at)}</p>
      <p>Vinculación comunitaria provisional.</p>
      {reply && <><h3>Respuesta del solicitante</h3><p className="study-text">{reply}</p></>}
    </section>
    <ActionForm endpoint={`verifications/${id}/actions`} onDone={result.reload}
      actions={["pending", "in_review", "needs_info"].includes(verification.state)
        ? { in_review: "Tomar para revisión", needs_info: "Pedir información adicional", approve: "Aprobar vinculación",
          reject: "Rechazar solicitud", note: "Registrar observación" }
        : { note: "Registrar observación" }} />
    <section className="admin-card"><h2>Historial de decisiones</h2><AuditTrail rows={history} /></section>
  </>}</Load>;
}

export function ReportDetail({ id, access }: { id: string; access: Access }) {
  const load = useCallback((signal: AbortSignal) => adminRequest<{
    report: Report; body: string | null; note: string | null; resolution: string | null; images: string[]; video_url?: string | null; history: Audit[]; target_account_id: string | null;
  }>(`reports/${id}`, { signal }), [id]);
  const result = useAdminQuery(id, load);
  return <Load result={result}>{({ report, body, note, resolution, images, video_url, history, target_account_id }) => <>
    <a href={panelUrl("reportes")}>Volver a reportes</a>
    <section className="admin-card"><h2>{reason(report.reason)}</h2>
      <p>{labels(report.state)} · Prioridad {labels(report.priority).toLowerCase()} · {dateText(report.created_at)}</p>
      <dl className="admin-facts">
        <div><dt>Identificador</dt><dd><code>{report.id}</code></dd></div>
        <div><dt>Responsable</dt><dd><code>{report.assignee_id ?? "Sin asignar"}</code></dd></div>
        {report.resolver_id && <div><dt>Resolución a cargo de</dt><dd><code>{report.resolver_id}</code></dd></div>}
      </dl>
      {note && <p className="study-text">{note}</p>}
      {body !== null && <blockquote className="study-text">{body}</blockquote>}
      {body === null && (report.target_kind === "post" || report.target_kind === "comment") &&
        <p>El contenido reportado ya no está disponible.</p>}
      {target_account_id && <a href={panelUrl(`usuarios/${target_account_id}`)}>Ver cuenta involucrada</a>}
      {video_url && <PrivateVideo url={video_url} label="Video de la publicación reportada" />}
      {images.length > 0 && <div className="admin-report-images">{images.map((url) =>
        <PrivateImage key={url} url={url} alt="Imagen de la publicación reportada" />)}</div>}
      {resolution && <p className="study-text">{resolution}</p>}
    </section>
    {!report.resolved_at && <ActionForm endpoint={`reports/${id}/actions`} onDone={() => {
      if (access.permissions.includes("reports.sensitive")) result.reload();
      else window.location.hash = panelUrl("reportes");
    }}
      actions={{ claim: "Asignarme el caso",
        ...(access.permissions.includes("reports.sensitive") ? { assign: "Asignar a otro integrante" } : {}),
        pending: "Volver a pendiente", in_review: "Pasar a revisión",
        needs_info: "Esperar información", escalate: "Escalar",
        ...(report.priority !== "sensitive" ? { escalate_sensitive: "Elevar como caso sensible" } : {}), ...(body !== null && ["post", "comment"].includes(report.target_kind) ? { hide: "Ocultar contenido y resolver" }
          : images.length && report.target_kind === "image" ? { hide: "Ocultar la publicación que contiene la imagen" } : {}),
        dismiss: "Desestimar y cerrar" }}>
        {(action) => action === "assign" && <label>ID del responsable
          <input name="assignee_id" required maxLength={36} /></label>}
      </ActionForm>}
    <section className="admin-card"><h2>Actividad del caso</h2><AuditTrail rows={history} /></section>
  </>}</Load>;
}

export function Groups() {
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState("");
  const load = useCallback((signal: AbortSignal) => adminRequest<Page<Group>>(
    `catalog?${new URLSearchParams({ q: query, offset: String(offset) })}`, { signal },
  ), [query, offset]);
  const result = useAdminQuery("groups", load);
  return <>
    <form className="admin-filters" onSubmit={(event) => {
      event.preventDefault(); setOffset(0); setQuery(String(new FormData(event.currentTarget).get("q")));
    }}><label>Nombre del sector o comunidad <input name="q" type="search" maxLength={320} /></label>
      <button className="feed-action">Buscar</button></form>
    <Load result={result}>{(page) => <>
      <Table headings={["Sector", "Comunidad"]} rows={page.items.map((entry) => ({
        key: entry.id, cells: [entry.name, entry.unit_name],
      }))} />
      <Paging offset={offset} next={page.next_offset} change={setOffset} />
    </>}</Load>
  </>;
}
