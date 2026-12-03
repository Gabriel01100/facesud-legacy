import { useState } from "react";
import type { FormEvent } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import { birthDateLimit } from "../accountAge";

export default function BirthDateForm({ onSaved }: { onSaved: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const response = await authenticatedFetch(apiUrl("/api/v1/auth/me/birth-date"), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ birth_date: form.get("birth_date") }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null) as { detail?: unknown } | null;
        throw new Error(typeof body?.detail === "string" ? body.detail : "No se pudo guardar la fecha.");
      }
      onSaved();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la fecha.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="workspace-panel profile-form" onSubmit={(event) => void submit(event)}>
      <label htmlFor="messaging-birth-date">Fecha de nacimiento</label>
      <p>Es un dato privado que usamos para aplicar las reglas de edad de los mensajes. Revisalo antes de guardar.</p>
      <input id="messaging-birth-date" name="birth_date" type="date" autoComplete="bday" max={birthDateLimit()} required />
      {error && <p className="feedback error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={busy}>
        {busy ? "Guardando…" : "Guardar y abrir Mensajes"}
      </button>
    </form>
  );
}
