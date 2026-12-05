import { useEffect, useState } from "react";
import PrivateImage from "../../components/PrivateImage";
import { sendFriendship } from "../friends/api";
import { sendMessageRequest } from "../messaging/api";
import ProfileActivity from "./ProfileActivity";
import { getCommunityProfile, getMyProfile } from "./api";
import { activityLabels, maritalLabels, memberLabels } from "./types";
import type { CommunityProfile, ProfileTarget } from "./types";

type Feedback = { action: "friendship" | "message"; state: "sending" | "done" | "failed" };

function formatDate(value: string) {
  return new Intl.DateTimeFormat("es-AR", { dateStyle: "long", timeZone: "UTC" }).format(new Date(value));
}

export default function ProfileView({ target }: { target?: ProfileTarget }) {
  const kind = target?.kind;
  const id = target?.id;
  const [profile, setProfile] = useState<CommunityProfile>();
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState<Feedback>();
  useEffect(() => {
    const controller = new AbortController();
    const load = kind && id ? getCommunityProfile(kind, id, controller.signal) : getMyProfile(controller.signal);
    void load.then((data) => { if (!controller.signal.aborted) setProfile(data); })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo cargar el perfil.");
      });
    return () => controller.abort();
  }, [kind, id]);

  async function request(action: Feedback["action"]) {
    if ((kind !== "post" && kind !== "comment") || !id) return;
    setFeedback({ action, state: "sending" });
    try {
      if (action === "friendship") await sendFriendship(kind, id);
      else await sendMessageRequest(kind, id);
      setFeedback({ action, state: "done" });
    } catch {
      setFeedback({ action, state: "failed" });
    }
  }

  if (error) return <p className="feedback error" role="alert">{error}</p>;
  if (!profile) return <p role="status">Cargando perfil…</p>;

  return (
    <>
      <section className="workspace-panel full-community-profile" aria-labelledby="community-profile-title">
        <header className="profile-summary">
          {profile.avatar_url && (
            <div className="community-profile-avatar">
              <PrivateImage url={profile.avatar_url} alt="" width={72} height={72} />
            </div>
          )}
          <div>
            <h2 id="community-profile-title">{profile.display_name || (profile.username ? `@${profile.username}` : "Miembro de la comunidad")}</h2>
            {profile.display_name && profile.username && <span>@{profile.username}</span>}
            {!target && <a className="feed-action profile-edit-link" href="#configuracion">Editar perfil</a>}
          </div>
        </header>
        <section className="profile-about" aria-labelledby="profile-about-title">
          <h3 id="profile-about-title">Biografía</h3>
          <p className="community-profile-bio">{profile.bio || "Todavía no hay una biografía."}</p>
        </section>
        <dl className="profile-readonly-grid">
          <div><dt>Etiqueta</dt><dd>{memberLabels[profile.member_label]}</dd></div>
          {profile.presentation?.member_activity && <div><dt>Actividad como miembro</dt><dd>{activityLabels[profile.presentation.member_activity]}</dd></div>}
          {profile.presentation?.presentation_age && <div><dt>Edad</dt><dd>{profile.presentation.presentation_age} años</dd></div>}
          {typeof profile.presentation?.temple_recommend === "boolean" &&
            <div><dt>Recomendación para el templo</dt><dd>{profile.presentation.temple_recommend ? "Sí" : "No"}</dd></div>}
          {profile.presentation?.marital_status && <div><dt>Estado civil</dt><dd>{maritalLabels[profile.presentation.marital_status]}</dd></div>}
          {profile.calling && <div><dt>Llamamiento</dt><dd>{profile.calling}</dd></div>}
          {profile.mission && (
            <div>
              <dt>Misión</dt>
              <dd>{profile.mission.place}</dd>
              <dd><time dateTime={profile.mission.start}>{formatDate(profile.mission.start)}</time> a{" "}
                <time dateTime={profile.mission.end}>{formatDate(profile.mission.end)}</time></dd>
            </div>
          )}
        </dl>
        {(kind === "post" || kind === "comment") && (
          <div className="feed-interactions">
            <button type="button" className="feed-action" disabled={feedback?.state === "sending"}
              onClick={() => void request("friendship")}>Solicitar amistad</button>
            <button type="button" className="feed-action" disabled={feedback?.state === "sending"}
              onClick={() => void request("message")}>Solicitar conversación</button>
            {feedback?.state === "done" && <p role="status">Solicitud registrada.</p>}
            {feedback?.state === "failed" && <p role="alert">No se pudo registrar la solicitud.</p>}
          </div>
        )}
      </section>
      <ProfileActivity target={target} />
    </>
  );
}
