import ScriptureCitation from "../spiritual/ScriptureCitation";
import { useCallback, useEffect, useId, useState } from "react";
import type { FormEvent } from "react";
import PrivateVideo from "../../components/PrivateVideo";
import PrivateImage from "../../components/PrivateImage";
import { getReviewQueue, reportReasons, resolveReport } from "./api";
import type { Decision, ReviewItem } from "./api";

export default function ModerationQueue({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const refresh = useCallback(() => {
    setLoading(true);
    setError("");
    setVersion((current) => current + 1);
  }, []);

  useEffect(() => {
    let active = true;
    void getReviewQueue()
      .then((reports) => { if (active) setItems(reports); })
      .catch((cause: unknown) => {
        if (active) {
          setItems([]);
          setError(cause instanceof Error ? cause.message : "No se pudieron cargar los reportes.");
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [version]);

  return (
    <section className="feed-section" aria-labelledby="moderation-title">
      <header className="feed-heading">
        <div>
          <h2 id="moderation-title">Moderación de tu unidad</h2>
          <p>Reportes pendientes de publicaciones y comentarios.</p>
        </div>
        <button className="feed-action" type="button" onClick={onClose}>Volver al feed</button>
      </header>
      <button className="feed-action" type="button" onClick={refresh} disabled={loading}>
        Actualizar reportes
      </button>
      {notice && <p className="feedback success" role="status">{notice}</p>}
      {error && <p className="feedback error" role="alert">{error}</p>}
      {loading ? (
        <p role="status">Cargando reportes…</p>
      ) : !error && (
        items.length === 0 ? <p className="feed-state">No hay reportes pendientes.</p> : (
          <div className="feed-list">
            {items.map((item) => <ReportReview key={item.id} item={item} onResolved={() => {
              setNotice("Resolución guardada.");
              refresh();
            }} />)}
          </div>
        )
      )}
    </section>
  );
}

function ReportReview({ item, onResolved }: { item: ReviewItem; onResolved: () => void }) {
  const decisionId = useId();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const note = String(form.get("note") ?? "").trim();
    if (!note) {
      setError("Ingresá el motivo de la resolución.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await resolveReport(item.id, form.get("decision") as Decision, note);
      onResolved();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la resolución.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="feed-post">
      <h3>{item.target_kind === "post" ? "Publicación" : "Comentario"} · {reportReasons[item.reason]}</h3>
      <time dateTime={item.created_at}>
        {new Date(item.created_at).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" })}
      </time>
      {item.scripture && <ScriptureCitation scripture={item.scripture} />}
      {item.body !== "" && <p className="feed-post-body">{item.body ?? "El contenido fue eliminado."}</p>}
      {item.video_url && <PrivateVideo url={item.video_url} label="Video de la publicación reportada" />}
      {item.image_urls.length > 0 && (
        <div className="feed-post-images">
          {item.image_urls.map((url) => <PrivateImage key={url} url={url} alt="Imagen de la publicación reportada" />)}
        </div>
      )}
      {item.note && <p className="feed-post-body"><strong>Nota del reporte</strong> {item.note}</p>}
      <form className="moderation-form" onSubmit={(event) => void submit(event)}>
        <div className="moderation-field">
          <label htmlFor={decisionId}>Resolución</label>
          <select id={decisionId} name="decision" required defaultValue="">
            <option value="" disabled>Elegí una acción</option>
            <option value="dismiss">Desestimar reporte</option>
            {item.body !== null && <option value="hide">Ocultar contenido</option>}
          </select>
        </div>
        <label>
          Motivo de la resolución
          <textarea name="note" required maxLength={500} rows={2} />
        </label>
        {error && <p className="feedback error" role="alert">{error}</p>}
        <button className="primary-button" type="submit" disabled={busy}>
          {busy ? "Guardando…" : "Guardar resolución"}
        </button>
      </form>
    </article>
  );
}
