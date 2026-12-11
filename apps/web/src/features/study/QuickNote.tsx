import { useRef, useState } from "react";
import type { FormEvent } from "react";
import NavIcon from "../../components/NavIcon";
import { saveEntry } from "./api";
import { message } from "./StudyControls";

export default function QuickNote({ onSaved }: { onSaved: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !body.trim()) return;
    setBusy(true);
    setError("");
    try {
      await saveEntry({
        kind: "note", body: body.trim(), title: "", reference_ids: [], collection_ids: [],
        question_status: null, conclusion: "",
      });
      setBody("");
      setSaved(true);
      onSaved();
    } catch (cause) {
      setError(message(cause));
    } finally {
      setBusy(false);
    }
  }

  return <>
    <button type="button" className="feed-action topbar-action quick-note-trigger"
      aria-label="Nota rápida" aria-haspopup="dialog" title="Nota rápida"
      onClick={() => { setSaved(false); dialog.current?.showModal(); }}>
      <NavIcon name="nota-rapida" />
    </button>
    <dialog ref={dialog} className="quick-note-dialog" aria-labelledby="quick-note-title"
      onCancel={(event) => { if (busy) event.preventDefault(); }}>
      <h2 id="quick-note-title">Nota rápida</h2>
      <form className="profile-form" onSubmit={submit}>
        <label htmlFor="quick-note-body">Escribí una nota privada</label>
        <textarea id="quick-note-body" value={body} onChange={(event) => {
          setBody(event.target.value);
          setSaved(false);
        }} rows={5} maxLength={12000} required readOnly={busy} />
        {error && <p className="feedback error" role="alert">{error}</p>}
        <p className="quick-note-status" role="status">{saved ? "Nota guardada en Mis notas." : ""}</p>
        <div className="spiritual-actions">
          <button className="primary-button" disabled={busy || !body.trim()}>{busy ? "Guardando…" : "Guardar nota"}</button>
          <button className="feed-action" type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cerrar</button>
          {!busy && <a href="#mi-estudio/notas" onClick={() => dialog.current?.close()}>Ver mis notas</a>}
        </div>
      </form>
    </dialog>
  </>;
}
