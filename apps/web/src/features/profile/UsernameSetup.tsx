import { useState } from "react";
import type { FormEvent } from "react";
import { updateMyProfile } from "./api";
import DisplayNameField from "./DisplayNameField";
import UsernameField from "./UsernameField";

export default function UsernameSetup({ onSaved, onLogout, signingOut, sessionError }: {
  onSaved: (username: string) => void;
  onLogout: () => void;
  signingOut: boolean;
  sessionError: string;
}) {
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const profile = await updateMyProfile({ username, display_name: displayName.trim() || undefined });
      if (!profile.username) throw new Error("No se pudo guardar el nombre de usuario.");
      onSaved(profile.username);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar el nombre de usuario.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="auth-card username-setup" aria-labelledby="username-setup-title">
      <div className="card-heading">
        <h2 id="username-setup-title">Elegí tu nombre de usuario</h2>
        <p>Tu @usuario identifica tu cuenta en nexud.</p>
      </div>
      <form onSubmit={save}>
        <UsernameField value={username} onChange={setUsername} disabled={saving || signingOut} />
        <DisplayNameField value={displayName} onChange={setDisplayName} disabled={saving || signingOut} />
        {(error || sessionError) && <p className="feedback error" role="alert">{error || sessionError}</p>}
        <button className="primary-button" type="submit" disabled={saving || signingOut}>
          {saving ? "Guardando…" : "Guardar y continuar"}
        </button>
      </form>
      <div className="secondary-actions">
        <a className="text-button" href="#seguridad">Opciones de seguridad</a>
        <button className="text-button muted" type="button" disabled={saving || signingOut} onClick={onLogout}>
          Cerrar sesión
        </button>
      </div>
    </section>
  );
}
