import { useState } from "react";
import type { FormEvent } from "react";
import NavIcon from "../../components/NavIcon";
import { adminAccess, adminRequest, send } from "./api";
import type { Access } from "./api";
import { errorMessage, Load, panelUrl, states, useAdminQuery } from "./AdminControls";
import { AccountDetail, Accounts, Groups, Queue, ReportDetail, VerificationDetail } from "./AdminResources";
import { Alerts, AuditLog, Operations, PublicContent, Roles, SearchResults } from "./AdminOperations";
import AdminOverview from "./AdminOverview";
import "./admin.css";

const navigation = [
  { path: "resumen", label: "Resumen", permission: "metrics", icon: "inicio" },
  { path: "usuarios", label: "Usuarios", permission: "accounts", icon: "comunidad" },
  { path: "verificaciones", label: "Verificaciones", permission: "verification", icon: "seguridad" },
  { path: "reportes", label: "Moderación", permission: "reports", icon: "mensajes" },
  { path: "grupos", label: "Sectores", permission: "catalog", icon: "personas" },
  { path: "contenido", label: "Contenido público", permission: "content.edit", icon: "mi-estudio" },
  { path: "roles", label: "Roles y permisos", permission: "roles", icon: "configuracion" },
  { path: "auditoria", label: "Auditoría", permission: "audit", icon: "nota-rapida" },
  { path: "operacion", label: "Operación", permission: "operations", icon: "espiritualidad" },
] as const;

function Panel({ path, email, onLogout, signingOut, access, sessionError }: {
  path: string; email: string; onLogout: () => void; signingOut: boolean; access: Access; sessionError: string;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const [query, setQuery] = useState("");
  const [showConfirm, setShowConfirm] = useState(false);
  const [writeReady, setWriteReady] = useState(access.write_ready);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const items = navigation.filter((section) => access.permissions.includes(section.permission));
  const [segment, rawId] = path.split("/");
  const page = segment || items[0]?.path || "avisos";
  const id = rawId && /^[a-f0-9-]{36}$/i.test(rawId) ? rawId : undefined;
  const current = items.find((item) => item.path === page);
  const searchAvailable = items.some((item) => ["usuarios", "grupos", "verificaciones", "reportes"].includes(item.path));
  const title = current?.label ?? ({ avisos: "Avisos internos", buscar: "Resultados de búsqueda" }[page] || "Panel interno");

  async function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setActionError("");
    try {
      await adminRequest("session", send("POST", { password: new FormData(form).get("password") }));
      form.reset();
      setWriteReady(true);
      setShowConfirm(false);
    } catch (cause) {
      setActionError(errorMessage(cause));
    } finally { setBusy(false); }
  }

  async function leave(destination: string) {
    if (busy) return;
    setBusy(true);
    setActionError("");
    try {
      await adminRequest("session", send("DELETE"));
      window.location.hash = destination;
    } catch (cause) {
      setActionError(errorMessage(cause));
      setBusy(false);
    }
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const q = String(new FormData(event.currentTarget).get("q")).trim();
    if (q.length < 2) return;
    setQuery(q);
    window.location.hash = panelUrl("buscar");
  }

  function content() {
    if (page === "avisos") return <Alerts />;
    if (page === "buscar" && searchAvailable) return <SearchResults q={query} leaving={busy} onOpenPost={(id) => void leave(`#inicio/publicacion/${id}`)} />;
    if (!current) return <p className="admin-empty">Esta sección no está disponible para tu rol.</p>;
    switch (current.path) {
      case "resumen": return <AdminOverview />;
      case "usuarios": return id ? <AccountDetail key={id} id={id} access={access} /> : <Accounts access={access} />;
      case "verificaciones": return id ? <VerificationDetail key={id} id={id} /> : <Queue key={page} kind="verifications" />;
      case "reportes": return id ? <ReportDetail key={id} id={id} access={access} /> : <Queue key={page} kind="reports" />;
      case "grupos": return <Groups />;
      case "contenido": return <PublicContent />;
      case "roles": return <Roles />;
      case "auditoria": return <AuditLog />;
      case "operacion": return <Operations />;
    }
  }

  return <div className={`admin-shell${collapsed ? " admin-collapsed" : ""}`}>
    <aside className="admin-side">
      <div className="admin-brand"><img src="/nexud-n.svg" alt="" width={36} height={36} /><strong>nexud</strong></div>
      <button className="feed-action admin-toggle" type="button" aria-label={collapsed ? "Ampliar navegación" : "Contraer navegación"}
        aria-expanded={!collapsed} aria-controls="admin-nav" onClick={() => setCollapsed((value) => !value)}>
        <span aria-hidden="true">☰</span><span className="admin-nav-text">Menú</span>
      </button>
      <nav id="admin-nav" aria-label="Administración">
        {items.map((item) => <a key={item.path} aria-label={item.label} title={item.label}
          aria-current={item.path === page ? "page" : undefined} href={panelUrl(item.path)}>
          <NavIcon name={item.icon} /><span className="admin-nav-text">{item.label}</span>
        </a>)}
      </nav>
    </aside>
    <div className="admin-layout">
      <header className="admin-header">
        {searchAvailable && <form className="admin-search" onSubmit={search}>
          <input type="search" name="q" aria-label="Buscador administrativo" placeholder="Buscar en el panel" required minLength={2} maxLength={320} />
          <button className="feed-action" type="submit" aria-label="Buscar"><NavIcon name="personas" /></button>
        </form>}
        <div className="admin-header-actions">
          <a className="feed-action admin-alert-link" aria-label="Avisos internos" title="Avisos internos"
            aria-current={page === "avisos" ? "page" : undefined} href={panelUrl("avisos")}><NavIcon name="notificaciones" /></a>
          <details className="admin-account-menu">
            <summary className="feed-action" aria-label="Menú de cuenta"><NavIcon name="mi-perfil" /><span>Cuenta</span></summary>
            <div><strong>{email}</strong><small>{states[access.role ?? ""]}</small>
              <button type="button" className="feed-action" onClick={() => { setShowConfirm(true); setActionError(""); }}>
                {writeReady ? "Renovar autorización" : "Confirmar contraseña"}
              </button>
              <button type="button" className="feed-action" onClick={() => void leave("#inicio")} disabled={busy}>Volver a nexud</button>
              <button type="button" className="feed-action" onClick={onLogout} disabled={signingOut}>Cerrar sesión</button>
            </div>
          </details>
        </div>
      </header>
      <main className="admin-main">
        <h1>{title}</h1>
        {(actionError || sessionError) && <p className="feedback error" role="alert">{actionError || sessionError}</p>}
        {showConfirm ? <form className="admin-card admin-form" onSubmit={confirm}>
          <h2>Confirmar identidad</h2>
          <label>Contraseña actual <input name="password" type="password" required maxLength={1024} autoComplete="current-password" /></label>
          <div className="admin-actions"><button className="primary-button" disabled={busy}>Confirmar</button>
            <button className="feed-action" type="button" onClick={() => { setShowConfirm(false); setActionError(""); }} disabled={busy}>Cancelar</button></div>
        </form> : !writeReady && access.permissions.some((value) => ["roles", "reports", "verification", "accounts.manage", "accounts.discipline", "content.edit"].includes(value)) &&
          <p className="admin-access-notice">Para aplicar cambios, <button className="text-button" type="button" onClick={() => setShowConfirm(true)}>confirmá tu contraseña</button>.</p>}
        {content()}
      </main>
    </div>
  </div>;
}

export default function AdminWorkspace(props: { path: string; email: string; onLogout: () => void; signingOut: boolean; sessionError: string }) {
  const result = useAdminQuery("admin", adminAccess);
  return <Load result={result}>{(access) => access.role && access.permissions.length
    ? <Panel {...props} access={access} />
    : <main className="admin-denied"><h1>Acceso restringido</h1><a href="#inicio">Volver a nexud</a></main>
  }</Load>;
}
