import { useState } from "react";
import type { FormEvent } from "react";
import { shareScripture } from "./api";
import { passageLabel } from "./references";
import type { Scripture } from "./references";

export default function ShareScriptureForm({ passage, onCancel, onPublish }: {
  passage: Scripture; onCancel: () => void; onPublish: (id: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = String(new FormData(event.currentTarget).get("reflection")).trim();
    setError("");
    setBusy(true);
    try {
      onPublish((await shareScripture(passage.id, body)).id);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="profile-form spiritual-form" onSubmit={submit} aria-label={`Compartir ${passageLabel(passage)}`}>
      <label htmlFor="scripture-reflection">Reflexión personal (opcional)</label>
      <textarea id="scripture-reflection" name="reflection" maxLength={2000} disabled={busy} />
      <p className="workspace-panel-copy">La escritura y tu reflexión se publicarán en Inicio para los miembros de FaceSud.</p>
      {error && <p className="feedback error" role="alert">{error}</p>}
      <div className="spiritual-actions">
        <button className="primary-button" disabled={busy}>{busy ? "Publicando…" : "Publicar en Inicio"}</button>
        <button className="feed-action" type="button" disabled={busy} onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  );
}
