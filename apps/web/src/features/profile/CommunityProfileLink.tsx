import { useEffect, useId, useState } from "react";
import { getCommunityProfile } from "./api";
import type { CommunityProfile } from "./types";

type Card = { status: "loading" } | { status: "ready"; profile: CommunityProfile } | { status: "error"; message: string };

export default function CommunityProfileLink({
  kind, contentId, label, canOpen,
}: { kind: "post" | "comment"; contentId: string; label: string; canOpen: boolean }) {
  const id = useId();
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
              <strong>{card.profile.display_name || "Miembro de la comunidad"}</strong>
              {card.profile.username && <span>@{card.profile.username}</span>}
            </>
          )}
        </div>
      )}
    </div>
  );
}
