import { adminAccess } from "../admin/api";
import { panelUrl, useAdminQuery } from "../admin/AdminControls";
import DeleteAccount from "./DeleteAccount";
import { useState } from "react";
import type { FormEvent } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import BlockedAccounts from "../blocks/BlockedAccounts";

export default function SecurityWorkspace({ email, onPasswordChanged, onDeleted }: {
  email: string;
  onPasswordChanged: () => void;
  onDeleted: () => void;
}) {
  const admin = useAdminQuery("admin-link", adminAccess);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const response = await authenticatedFetch(apiUrl("/api/v1/auth/password/change"), {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          current_password: form.get("current_password"),
          new_password: form.get("new_password"),
        }),
      });
      if (!response.ok) throw new Error("No se pudo cambiar la contraseña. Verificá la contraseña actual.");
      onPasswordChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo cambiar la contraseña.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workspace-security">
      <section className="workspace-panel account-settings" aria-labelledby="account-settings-title">
        <h2 id="account-settings-title">Tu cuenta</h2>
        <p className="workspace-panel-copy">Sesión iniciada con <strong>{email}</strong>.</p>
        {error && <div className="feedback error" role="alert">{error}</div>}
        <form onSubmit={changePassword} className="password-change-form">
          <h3>Cambiar contraseña</h3>
          <label htmlFor="current-password">Contraseña actual</label>
          <input id="current-password" name="current_password" type="password" autoComplete="current-password" required />
          <label htmlFor="new-password">Nueva contraseña</label>
          <input id="new-password" name="new_password" type="password" autoComplete="new-password" minLength={12} required />
          <button className="primary-button" type="submit" disabled={busy}>
            {busy ? "Actualizando…" : "Cambiar contraseña"}
          </button>
        </form>
      </section>
      <BlockedAccounts />
      {admin.data?.role && <a className="feed-action" href={panelUrl()}>Abrir panel interno</a>}
      <DeleteAccount onDeleted={onDeleted} />
    </div>
  );
}
