import { useState } from "react";
import type { FormEvent } from "react";
import { deleteOwnAccount } from "./accountManagement";

export default function DeleteAccount({ onDeleted }: { onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!window.confirm("¿Eliminar tu cuenta de FaceSud permanentemente? Esta acción no se puede deshacer.")) return;
    setBusy(true);
    setError("");
    try {
      await deleteOwnAccount(form.get("password"));
      onDeleted();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo eliminar tu cuenta.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="workspace-panel account-management" aria-labelledby="delete-account-title">
    <h2 id="delete-account-title">Eliminar mi cuenta</h2>
    <p className="workspace-panel-copy">Se eliminarán tu perfil, publicaciones y datos de estudio. También se cerrarán todas tus sesiones.</p>
    {!open ? <button className="feed-action danger-action" onClick={() => setOpen(true)}>Eliminar mi cuenta</button> :
      <form className="profile-form spiritual-form" onSubmit={submit}>
        <label htmlFor="delete-account-password">Confirmá tu contraseña</label>
        <input id="delete-account-password" name="password" type="password" autoComplete="current-password" maxLength={1024}
          disabled={busy} required />
        {error && <p className="feedback error" role="alert">{error}</p>}
        <div className="spiritual-actions">
          <button className="feed-action danger-action" type="submit" disabled={busy}>{busy ? "Eliminando…" : "Eliminar permanentemente"}</button>
          <button className="feed-action" type="button" disabled={busy} onClick={() => { setOpen(false); setError(""); }}>Cancelar</button>
        </div>
      </form>}
  </section>;
}
