import PrivateImage from "../../components/PrivateImage";
import { sendMessageRequest } from "../messaging/api";
import { useEffect, useId, useState } from "react";
import { sendFriendship } from "../friends/api";
import { getCommunityProfile } from "./api";
import type { CommunityProfile } from "./types";

type Card = { status: "loading" } | { status: "ready"; profile: CommunityProfile } | { status: "error"; message: string };

export default function CommunityProfileLink({
  kind, contentId, label, canOpen,
}: { kind: "post" | "comment"; contentId: string; label: string; canOpen: boolean }) {
  const id = useId();
  const [requestState, setRequestState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [messageState, setMessageState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [open, setOpen] = useState(false);
  const [card, setCard] = useState<Card>({ status: "loading" });

  useEffect(() => {
    if (!open || !canOpen) return;
    let active = true;
    void getCommunityProfile(kind, contentId)
      .then((profile) => { if (active) setCard({ status: "ready", profile }); })
      .catch((cause: unknown) => {
        if (active) {
          setCard({ status: "error", message: cause instanceof Error ? cause.message : "No se pudo cargar el perfil." });
        }
      });
    return () => { active = false; };
  }, [canOpen, open, kind, contentId]);

  async function sendRequest() {
    setRequestState("sending");
    try {
      await sendFriendship(kind, contentId);
      setRequestState("sent");
    } catch {
      setRequestState("error");
    }
  }

  async function requestMessage() {
    setMessageState("sending");
    try {
      await sendMessageRequest(kind, contentId);
      setMessageState("sent");
    } catch {
      setMessageState("error");
    }
  }

  if (!canOpen) return <strong>{label}</strong>;

  return (
    <div className="community-profile">
      <button
        type="button"
        className="community-profile-trigger"
        aria-label={`Perfil comunitario de ${label}`}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          if (!open) setCard({ status: "loading" });
          setOpen((current) => !current);
        }}
      >
        {label}
      </button>
      {open && (
        <div className="community-profile-card" id={id} aria-live="polite">
          {card.status === "loading" && <span>Cargando perfil…</span>}
          {card.status === "error" && <span>{card.message}</span>}
          {card.status === "ready" && (
            <>
              {card.profile.avatar_url && (
                <div className="community-profile-avatar">
                  <PrivateImage url={card.profile.avatar_url} alt="" width={72} height={72} />
                </div>
              )}
              <strong>{card.profile.display_name || "Miembro de la comunidad"}</strong>
              {card.profile.username && <span>@{card.profile.username}</span>}
              {card.profile.bio && <div className="community-profile-bio">{card.profile.bio}</div>}
              {messageState === "sent" ? <a href="#mensajes">Solicitud registrada. Ver Mensajes</a> : (
                <button className="feed-action" type="button" disabled={messageState === "sending"} onClick={() => void requestMessage()}>
                  {messageState === "sending" ? "Enviando…" : "Solicitar conversación"}
                </button>
              )}
              {messageState === "error" && (
                <span role="alert">No se pudo enviar la solicitud. <a href="#mensajes">Revisá tus datos en Mensajes</a>.</span>
              )}
              {requestState === "sent" ? <span role="status">Solicitud registrada. Consultá Amistades en Inicio.</span> : (
                <button className="feed-action" type="button" disabled={requestState === "sending"} onClick={() => void sendRequest()}>
                  {requestState === "sending" ? "Enviando…" : "Solicitar amistad"}
                </button>
              )}
              {requestState === "error" && <span role="alert">No se pudo registrar la solicitud.</span>}
            </>
          )}
        </div>
      )}
    </div>
  );
}
