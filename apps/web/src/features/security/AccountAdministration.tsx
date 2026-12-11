import PilotInvitations from "./PilotInvitations";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getAccountAdminAccess, getManagedAccounts, performAccountAction } from "./accountManagement";
import type { AccountAction, ManagedAccount } from "./accountManagement";

const states = { active: "Activa", suspended: "Suspendida", pending_email: "Correo pendiente", disabled: "Deshabilitada" };
const labels = { suspend: "Suspender", reactivate: "Reactivar", delete: "Eliminar" };
const pageSize = 25;

function AccountList() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [accounts, setAccounts] = useState<ManagedAccount[]>();
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void getManagedAccounts(query, offset, controller.signal).then((result) => {
      if (!controller.signal.aborted) setAccounts(result);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudieron cargar las cuentas.");
    });
    return () => controller.abort();
  }, [query, offset, reload]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("q")).trim();
    setError("");
    setAccounts(undefined);
    setQuery(text);
    setOffset(0);
    setReload((value) => value + 1);
  }

  async function act(account: ManagedAccount, action: AccountAction) {
    const text = action === "delete"
      ? `¿Eliminar permanentemente la cuenta de ${account.email} y sus datos de nexud?`
      : `¿${labels[action]} la cuenta de ${account.email}?`;
    if (!window.confirm(text)) return;
    setBusy(true);
    setError("");
    try {
      await performAccountAction(account.id, action);
      setOffset(0);
      setAccounts(undefined);
      setReload((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo actualizar la cuenta.");
    } finally {
      setBusy(false);
    }
  }

  function page(next: number) {
    setAccounts(undefined);
    setError("");
    setOffset(next);
  }

  return <section className="workspace-panel account-management" aria-labelledby="account-admin-title">
    <h2 id="account-admin-title">Administración de cuentas</h2>
    <form className="spiritual-picker" onSubmit={search}>
      <label htmlFor="admin-account-search">Buscar por correo</label>
      <input id="admin-account-search" name="q" type="search" maxLength={320} />
      <button type="submit" className="feed-action" disabled={busy}>Buscar</button>
    </form>
    {error && <p className="feedback error" role="alert">{error}</p>}
    {!accounts && !error && <p role="status">Cargando cuentas…</p>}
    {!accounts && error && <button className="feed-action" onClick={() => {
      setError(""); setReload((value) => value + 1);
    }}>Reintentar</button>}
    {accounts && <>
      {!accounts.length && <p className="workspace-panel-copy">No hay cuentas para esta búsqueda.</p>}
      <ul className="management-list">{accounts.slice(0, pageSize).map((account) => <li key={account.id}>
        <div><strong>{account.email}</strong><span>{states[account.status]}</span></div>
        {account.manageable ? <div className="spiritual-actions">
          {account.status === "active" && <button className="feed-action" disabled={busy} onClick={() => void act(account, "suspend")}>Suspender</button>}
          {account.status === "suspended" && <button className="feed-action" disabled={busy} onClick={() => void act(account, "reactivate")}>Reactivar</button>}
          <button className="feed-action danger-action" disabled={busy} onClick={() => void act(account, "delete")}>Eliminar</button>
        </div> : <span>Administración global</span>}
      </li>)}</ul>
      {(offset > 0 || accounts.length > pageSize) && <div className="spiritual-actions" aria-label="Paginación de cuentas">
        <button className="feed-action" disabled={busy || !offset} onClick={() => page(offset - pageSize)}>Anterior</button>
        <button className="feed-action" disabled={busy || accounts.length <= pageSize} onClick={() => page(offset + pageSize)}>Siguiente</button>
      </div>}
    </>}
  </section>;
}

export default function AccountAdministration() {
  const [access, setAccess] = useState<{ can_manage_accounts: boolean; can_manage_invites: boolean }>();
  useEffect(() => {
    const controller = new AbortController();
    void getAccountAdminAccess(controller.signal).then((result) => {
      if (!controller.signal.aborted) setAccess(result);
    }).catch(() => undefined);
    return () => controller.abort();
  }, []);
  return access?.can_manage_accounts ? <>
    {access.can_manage_invites && <PilotInvitations />}
    <AccountList />
  </> : null;
}
