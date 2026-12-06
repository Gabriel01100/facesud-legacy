import { useCallback, useState } from "react";
import { useVisibleRefresh } from "../home/useVisibleRefresh";
import { changeProfileContact, getProfileContact } from "./api";
import type { ProfileContact, ProfileContactAction } from "./api";
import type { ProfileTarget } from "./types";

export default function ProfileContactActions({ target }: { target: ProfileTarget }) {
  const [contact, setContact] = useState<ProfileContact>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");

  const refresh = useCallback(async (signal: AbortSignal) => {
    try {
      const state = await getProfileContact(target, signal);
      if (!signal.aborted) { setContact(state); setLoadError(""); }
    } catch (cause) {
      if (!signal.aborted) setLoadError(cause instanceof Error ? cause.message : "No se pudo cargar el contacto.");
    }
  }, [target]);
  useVisibleRefresh(refresh, 15_000, !busy);

  async function act(action: ProfileContactAction) {
    setBusy(true);
    setError("");
    try {
      setContact(await changeProfileContact(target, action));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo continuar.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="feed-interactions profile-contact">
    {contact?.friendship === "none" && <button type="button" className="feed-action" disabled={busy}
      onClick={() => void act("friendship")}>Solicitar amistad</button>}
    {contact?.friendship === "incoming" && <button type="button" className="feed-action" disabled={busy}
      onClick={() => void act("accept_friendship")}>Aceptar amistad</button>}
    {contact?.friendship === "outgoing" && <span role="status">Solicitud de amistad enviada</span>}
    {contact?.messaging === "accepted" && contact.conversation_id &&
      <a className="feed-action" href={`#mensajes/conversacion/${contact.conversation_id}`}>Mensajes</a>}
    {contact?.messaging === "none" && <button type="button" className="feed-action" disabled={busy}
      onClick={() => void act("message")}>Solicitar conversación</button>}
    {contact?.messaging === "incoming" && <a className="feed-action" href="#mensajes/solicitudes">Ver solicitud de conversación</a>}
    {contact?.messaging === "outgoing" && <span role="status">Solicitud de conversación enviada</span>}
    {contact?.messaging === "unavailable" && contact.friendship !== "unavailable" &&
      <span>La conversación no está disponible para estas cuentas.</span>}
    {(error || loadError) && <p className="feedback error" role="alert">{error || loadError}</p>}
  </div>;
}
