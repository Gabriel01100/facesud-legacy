import { useId, useState } from "react";
import type { FormEvent } from "react";
import { reportReasons, sendReport } from "./api";
import type { ReportReason, TargetKind } from "./api";

export default function ReportControl({ kind, id }: { kind: TargetKind; id: string }) {
  const formId = useId();
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await sendReport(kind, id, data.get("reason") as ReportReason, String(data.get("note") ?? ""));
      setSent(true);
      setOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo enviar el reporte.");
    } finally {
      setBusy(false);
    }
  }

  if (sent) return <span role="status">Reporte enviado</span>;

  return (
    <div className="report-control">
      <button
        type="button"
        className="feed-action"
        aria-expanded={open}
        aria-controls={open ? formId : undefined}
        onClick={() => { setOpen(!open); setError(""); }}
        disabled={busy}
      >
        {open ? "Cancelar reporte" : kind === "post" ? "Reportar publicación" : "Reportar comentario"}
      </button>
      {open && (
        <form className="moderation-form" id={formId} onSubmit={(event) => void submit(event)}>
          <div className="moderation-field">
            <label htmlFor={`${formId}-reason`}>Motivo</label>
            <select id={`${formId}-reason`} name="reason" required defaultValue="">
              <option value="" disabled>Elegí un motivo</option>
              {Object.entries(reportReasons).map(([value, label]) => (
                <option value={value} key={value}>{label}</option>
              ))}
            </select>
          </div>
          <label>
            Nota opcional
            <textarea name="note" maxLength={500} rows={2} />
          </label>
          {error && <p className="feedback error" role="alert">{error}</p>}
          <button className="primary-button" type="submit" disabled={busy}>
            {busy ? "Enviando…" : "Enviar reporte"}
          </button>
        </form>
      )}
    </div>
  );
}
