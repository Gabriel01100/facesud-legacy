import { useEffect, useRef, useState } from "react";

import NavIcon from "../../components/NavIcon";
import { getMyAvatarBlob, getMyProfile } from "./api";
import { identityLabel } from "./identity";
import { PROFILE_UPDATED_EVENT } from "./events";

type Props = { email: string; onLogout: () => void; signingOut: boolean };

export default function AccountIdentity({ email, onLogout, signingOut }: Props) {
  const [identity, setIdentity] = useState("");
  const [avatarSrc, setAvatarSrc] = useState<string | null>(null);
  const menu = useRef<HTMLDetailsElement>(null);

  function close() {
    if (menu.current) menu.current.open = false;
  }

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    async function refreshIdentity() {
      try {
        const profile = await getMyProfile();
        if (!active) return;
        setIdentity(identityLabel(profile));

        const blob = profile.avatar_url ? await getMyAvatarBlob() : null;
        if (!active) return;

        const nextUrl = blob ? URL.createObjectURL(blob) : null;
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        objectUrl = nextUrl;
        setAvatarSrc(nextUrl);
      } catch {
        // The account navigation remains usable with its email-based fallback.
      }
    }

    void refreshIdentity();
    window.addEventListener(PROFILE_UPDATED_EVENT, refreshIdentity);

    return () => {
      active = false;
      window.removeEventListener(PROFILE_UPDATED_EVENT, refreshIdentity);
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, []);

  const label = identity || email;
  const initial = label.replace(/^@/, "").charAt(0).toLocaleUpperCase("es-AR");

  return (
    <details className="account-menu" ref={menu}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) close(); }}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !event.currentTarget.open) return;
        close();
        event.currentTarget.querySelector("summary")?.focus();
      }}>
      <summary className="topbar-account" aria-label={`Menú de usuario, ${label}`}>
        {avatarSrc ? (
          <img className="account-avatar-image" src={avatarSrc} alt="" aria-hidden="true" />
        ) : (
          <span className="account-avatar" aria-hidden="true">{initial}</span>
        )}
        <span className="account-email" title={email}>{label}</span>
        <NavIcon name="desplegar" />
      </summary>
      <div className="account-menu-links">
        <a href="#mi-perfil" onClick={close}>Mi perfil</a>
        <a href="#mi-estudio/diario" onClick={close}>Mi diario</a>
        <a href="#configuracion" onClick={close}>Configuración</a>
        <a href="#seguridad" onClick={close}>Seguridad</a>
        <button type="button" disabled={signingOut} onClick={onLogout}>Cerrar sesión</button>
      </div>
    </details>
  );
}
