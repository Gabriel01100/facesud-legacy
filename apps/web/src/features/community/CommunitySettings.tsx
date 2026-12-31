import { useEffect, useState } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import type { Unit } from "./api";

export default function CommunitySettings({ unit, canLeave, leaving, onLeave, onActivityChanged }: {
  unit: Unit;
  canLeave: boolean;
  leaving: boolean;
  onLeave: () => void;
  onActivityChanged: () => void;
}) {
  const [enabled, setEnabled] = useState<boolean>();
  const [saving, setSaving] = useState(false);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState("");
  const path = apiUrl(`/api/v1/community/units/${unit.id}/preferences`);

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    void authenticatedFetch(path, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error();
      const data = await response.json() as { notify_posts: boolean };
      if (!controller.signal.aborted) setEnabled(data.notify_posts);
    }).catch(() => {
      if (!controller.signal.aborted) setError("No se pudo cargar la configuración.");
    });
    return () => controller.abort();
  }, [path, retry]);

  async function change(next: boolean) {
    setSaving(true);
    setError("");
    try {
      const response = await authenticatedFetch(path, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notify_posts: next }),
      });
      if (!response.ok) throw new Error();
      const data = await response.json() as { notify_posts: boolean };
      setEnabled(data.notify_posts);
      onActivityChanged();
    } catch {
      setError("No se pudo guardar tu preferencia. Intentá de nuevo.");
    } finally {
      setSaving(false);
    }
  }

  return <div className="community-settings">
    <fieldset disabled={saving || leaving}>
      <legend>Notificaciones</legend>
      {enabled !== undefined ? (
        <label className="community-notification-option">
          <input type="checkbox" checked={enabled} onChange={(event) => void change(event.currentTarget.checked)} />
          Avisarme de nuevas publicaciones en {unit.name}
        </label>
      ) : error ? (
        <button className="feed-action" type="button" onClick={() => setRetry((current) => current + 1)}>Reintentar</button>
      ) : <p role="status">Cargando notificaciones…</p>}
      {saving && <p role="status">Guardando preferencia…</p>}
      {error && <p className="feedback error" role="alert">{error}</p>}
    </fieldset>
    <fieldset disabled={saving || leaving}>
      <legend>Vinculación</legend>
      {canLeave ? <>
        <p>Si dejás {unit.name}, quitás tu vinculación directa. Para recuperarla vas a tener que solicitarla de nuevo.</p>
        <button className="feed-action community-leave-button" type="button" onClick={onLeave}>
          {leaving ? "Dejando comunidad…" : "Dejar comunidad"}
        </button>
      </> : <p>Tenés acceso por una vinculación con una unidad de esta comunidad. Podés administrar esa vinculación desde la unidad correspondiente.</p>}
    </fieldset>
  </div>;
}
