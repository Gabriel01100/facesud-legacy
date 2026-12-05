import { useEffect, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import {
  deleteMyAvatar,
  getMyAvatarBlob,
  getMyProfile,
  updateMyProfile,
  uploadMyAvatar,
} from "./api";
import { activityLabels, maritalLabels, memberLabels } from "./types";
import type { MemberLabel, Profile } from "./types";
import { notifyProfileUpdated } from "./events";
import { toProfileUpdate } from "./form";
import { getAvatarFileSizeError } from "./avatar-validation";

export default function ProfileEditor() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [username, setUsername] = useState("");
  const [bio, setBio] = useState("");
  const [avatarSrc, setAvatarSrc] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const result = await getMyProfile();
        if (!active) return;
        setProfile(result);
        setDisplayName(result.display_name ?? "");
        setUsername(result.username ?? "");
        setBio(result.bio ?? "");
        if (result.avatar_url) {
          const blob = await getMyAvatarBlob();
          if (active && blob) setAvatarSrc(URL.createObjectURL(blob));
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : "No se pudo cargar tu perfil.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => () => {
    if (avatarSrc) URL.revokeObjectURL(avatarSrc);
  }, [avatarSrc]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const place = String(data.get("mission_place") ?? "").trim();
      const start = String(data.get("mission_start") ?? "");
      const end = String(data.get("mission_end") ?? "");
      if ((place || start || end) && (!place || !start || !end || end < start)) {
        throw new Error("Completá el lugar y las dos fechas de misión. La fecha final debe ser igual o posterior a la inicial.");
      }
      const age = String(data.get("presentation_age") ?? "");
      const recommend = data.get("temple_recommend");
      const updated = await updateMyProfile({
        ...toProfileUpdate({ displayName, username, bio }),
        calling: String(data.get("calling") ?? "").trim() || null,
        member_label: data.get("member_label") as MemberLabel,
        mission: place ? { place, start, end } : null,
        presentation: {
          member_activity: (data.get("member_activity") || null) as keyof typeof activityLabels | null,
          presentation_age: age ? Number(age) : null,
          temple_recommend: recommend === "yes" ? true : recommend === "no" ? false : null,
          marital_status: (data.get("marital_status") || null) as keyof typeof maritalLabels | null,
          presentation_visibility: data.get("presentation_visibility") === "friends" ? "friends" : "private",
        },
      });
      setProfile(updated);
      setDisplayName(updated.display_name ?? "");
      setUsername(updated.username ?? "");
      setBio(updated.bio ?? "");
      notifyProfileUpdated();
      setNotice("Tu perfil se guardó correctamente.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron guardar los cambios.");
    } finally {
      setSaving(false);
    }
  }

  async function saveAvatar(file: File) {
    const validationError = getAvatarFileSizeError(file);
    if (validationError) {
      setError(validationError);
      return;
    }
    setAvatarBusy(true);
    setError("");
    setNotice("");
    try {
      await uploadMyAvatar(file);
      const blob = await getMyAvatarBlob();
      setAvatarSrc(blob ? URL.createObjectURL(blob) : null);
      setProfile((current) => current ? { ...current, avatar_url: blob ? "/api/v1/profile/me/avatar" : null } : current);
      notifyProfileUpdated();
      setNotice("Tu fotografía de perfil se guardó correctamente.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la fotografía de perfil.");
    } finally {
      setAvatarBusy(false);
    }
  }

  async function removeAvatar() {
    setAvatarBusy(true);
    setError("");
    setNotice("");
    try {
      await deleteMyAvatar();
      setAvatarSrc(null);
      setProfile((current) => current ? { ...current, avatar_url: null } : current);
      notifyProfileUpdated();
      setNotice("Tu fotografía de perfil se eliminó.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo eliminar la fotografía de perfil.");
    } finally {
      setAvatarBusy(false);
    }
  }

  function handleAvatarChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) void saveAvatar(file);
  }

  const createdAt = profile
    ? new Intl.DateTimeFormat("es-AR", { dateStyle: "long" }).format(new Date(profile.account_created_at))
    : "";

  return (
    <section className="workspace-panel profile-editor" aria-labelledby="profile-editor-title">
      <div className="workspace-panel-heading">
        <div>
          <div className="eyebrow">TU PERFIL</div>
          <h2 id="profile-editor-title">Información personal</h2>
        </div>
        <span className="status-pill">Acceso limitado</span>
      </div>

      {loading ? (
        <p className="workspace-panel-copy" role="status">Cargando tu perfil…</p>
      ) : (
        <>
          <div className="profile-summary">
            {avatarSrc ? (
              <img className="profile-avatar-image" src={avatarSrc} alt="Tu fotografía de perfil" />
            ) : (
              <div className="profile-avatar-placeholder" aria-hidden="true">
                {(displayName || username || "F").charAt(0).toUpperCase()}
              </div>
            )}
            <div>
              <strong>{displayName || "Tu nombre visible"}</strong>
              <span>{username ? `@${username}` : "Elegí tu nombre de usuario"}</span>
            </div>
          </div>

          <div className="profile-avatar-controls">
            <label htmlFor="profile-avatar-file">Fotografía de perfil</label>
            <input
              id="profile-avatar-file"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleAvatarChange}
              disabled={avatarBusy}
              aria-describedby="profile-avatar-hint"
            />
            <p id="profile-avatar-hint" className="profile-field-hint">
              JPEG, PNG o WebP. Máximo 5 MiB. La imagen se procesa en el servidor y se comparte dentro de los perfiles autorizados.
            </p>
            {profile?.avatar_url && (
              <button className="profile-avatar-remove" type="button" onClick={() => void removeAvatar()} disabled={avatarBusy}>
                {avatarBusy ? "Procesando…" : "Eliminar fotografía"}
              </button>
            )}
          </div>

          <form className="profile-form" onSubmit={save}>
            <label htmlFor="profile-display-name">Nombre visible</label>
            <input
              id="profile-display-name"
              type="text"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              minLength={2}
              maxLength={60}
              placeholder="Cómo querés que te vean"
            />

            <label htmlFor="profile-username">Nombre de usuario</label>
            <div className="profile-username-field">
              <span aria-hidden="true">@</span>
              <input
                id="profile-username"
                type="text"
                value={username}
                onChange={(event) => setUsername(event.target.value.replace(/^@/, ""))}
                minLength={3}
                maxLength={24}
                pattern="[A-Za-z0-9_]{3,24}"
                autoCapitalize="none"
                autoCorrect="off"
                placeholder="tu_usuario"
                aria-describedby="profile-username-hint"
              />
            </div>
            <p id="profile-username-hint" className="profile-field-hint">Entre 3 y 24 caracteres: letras, números o guion bajo. Es único.</p>

            <label htmlFor="profile-bio">Biografía</label>
            <textarea
              id="profile-bio"
              value={bio}
              onChange={(event) => setBio(event.target.value)}
              maxLength={280}
              rows={3}
              placeholder="Contá brevemente algo sobre vos"
            />
            <div className="profile-bio-count">{bio.length}/280</div>

            <p className="profile-field-hint">Estos datos se muestran a tus amistades y a quienes puedan abrir tu perfil desde contenido visible.</p>
            <label htmlFor="profile-calling">Llamamiento</label>
            <input id="profile-calling" name="calling" defaultValue={profile?.calling ?? ""} maxLength={100} />

            <label htmlFor="profile-member-label">Etiqueta</label>
            <select id="profile-member-label" name="member_label" defaultValue={profile?.member_label ?? "member"}>
              {Object.entries(memberLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>

            <fieldset className="profile-mission">
              <legend>Misión</legend>
              <label htmlFor="profile-mission-place">Lugar</label>
              <input id="profile-mission-place" name="mission_place" defaultValue={profile?.mission?.place ?? ""} maxLength={120} />
              <label htmlFor="profile-mission-start">Desde</label>
              <input id="profile-mission-start" name="mission_start" type="date" defaultValue={profile?.mission?.start ?? ""} />
              <label htmlFor="profile-mission-end">Hasta</label>
              <input id="profile-mission-end" name="mission_end" type="date" defaultValue={profile?.mission?.end ?? ""} />
            </fieldset>

            <fieldset className="profile-mission">
              <legend>Presentación opcional</legend>
              <label htmlFor="presentation-visibility">Quién puede ver estos datos</label>
              <select id="presentation-visibility" name="presentation_visibility"
                defaultValue={profile?.presentation?.presentation_visibility ?? "private"}>
                <option value="private">Solo vos</option>
                <option value="friends">Tus amistades aceptadas</option>
              </select>
              <label htmlFor="presentation-activity">Actividad como miembro</label>
              <select id="presentation-activity" name="member_activity" defaultValue={profile?.presentation?.member_activity ?? ""}>
                <option value="">Sin indicar</option>
                {Object.entries(activityLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              <label htmlFor="presentation-age">Edad de presentación</label>
              <input id="presentation-age" name="presentation_age" type="number" min={12} max={120}
                defaultValue={profile?.presentation?.presentation_age ?? ""} />
              <label htmlFor="presentation-recommend">Recomendación para el templo</label>
              <select id="presentation-recommend" name="temple_recommend"
                defaultValue={profile?.presentation?.temple_recommend === true ? "yes" : profile?.presentation?.temple_recommend === false ? "no" : ""}>
                <option value="">Sin indicar</option><option value="yes">Sí</option><option value="no">No</option>
              </select>
              <label htmlFor="presentation-marital">Estado civil</label>
              <select id="presentation-marital" name="marital_status" defaultValue={profile?.presentation?.marital_status ?? ""}>
                <option value="">Sin indicar</option>
                {Object.entries(maritalLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </fieldset>
            <div className="profile-readonly-grid">
              <div>
                <span>Cuenta creada</span>
                <strong>{createdAt}</strong>
              </div>
              <div>
                <span>Unidad comunitaria</span>
                <strong>{profile?.community_unit ? `${profile.community_unit.kind === "branch" ? "Rama" : profile.community_unit.kind === "ward" ? "Barrio" : "Estaca"} · ${profile.community_unit.name}` : "Sin unidad aprobada"}</strong>
              </div>
            </div>
            {!profile?.community_unit && (
              <p className="profile-field-hint">La unidad (rama, barrio o estaca) aparecerá cuando exista una vinculación comunitaria aprobada.</p>
            )}

            {error && <div className="feedback error" role="alert">{error}</div>}
            {notice && <div className="feedback success" role="status">{notice}</div>}
            <button className="primary-button" type="submit" disabled={saving}>
              {saving ? "Guardando…" : "Guardar perfil"}
            </button>
          </form>
        </>
      )}
    </section>
  );
}
