import { useState } from "react";
import { blockAuthor } from "./api";

export default function BlockControl({
  kind, id, onBlocked,
}: { kind: "post" | "comment"; id: string; onBlocked: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await blockAuthor(kind, id);
      onBlocked();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo bloquear a la persona.");
      setBusy(false);
    }
  }

  if (!confirming) {
    return <button className="feed-action" type="button" onClick={() => setConfirming(true)}>Bloquear autor</button>;
  }

  return (
    <div className="block-confirmation">
      <p>Sus publicaciones y comentarios dejarán de aparecerte. Esa persona tampoco verá los tuyos.</p>
      <button type="button" className="feed-action" disabled={busy} onClick={() => void confirm()}>
        {busy ? "Bloqueando…" : "Confirmar bloqueo"}
      </button>
      <button
        type="button" className="feed-action" disabled={busy}
        onClick={() => { setConfirming(false); setError(""); }}
      >
        Cancelar
      </button>
      {error && <p className="feedback error" role="alert">{error}</p>}
    </div>
  );
}
