import { useEffect, useState } from "react";
import { createInvitation, getInvitations, revokeInvitation } from "./accountManagement";
import type { IssuedInvitation, RegistrationInvitation } from "./accountManagement";

const dateTime = new Intl.DateTimeFormat("es", { dateStyle: "medium", timeStyle: "short" });

export default function PilotInvitations() {
  const [pending, setPending] = useState<RegistrationInvitation[]>();
  const [latest, setLatest] = useState<IssuedInvitation>();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copyNotice, setCopyNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getInvitations(controller.signal).then((invitations) => {
      if (!controller.signal.aborted) setPending(invitations);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : "No se pudieron cargar las invitaciones.");
      }
    });
    return () => controller.abort();
  }, [revision]);

  async function generate() {
    setBusy(true);
    setError("");
    setCopyNotice("");
    try {
      setLatest(await createInvitation());
      setRevision((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo generar el enlace.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    setBusy(true);
    setError("");
    try {
      await revokeInvitation(id);
      if (latest?.id === id) {
        setLatest(undefined);
        setCopyNotice("");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo revocar la invitación.");
    } finally {
      setRevision((value) => value + 1);
      setBusy(false);
    }
  }

  async function copy(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      setCopyNotice("Enlace copiado.");
    } catch {
      setCopyNotice("Seleccioná el enlace y copialo manualmente.");
    }
  }

  return <section className="workspace-panel account-management" aria-labelledby="pilot-invitations-title">
    <h2 id="pilot-invitations-title">Invitaciones al piloto</h2>
    <p className="workspace-panel-copy">Cada enlace permite registrar una cuenta y vence después de 7 días.</p>
    <button type="button" className="primary-button" disabled={busy} onClick={() => void generate()}>Generar enlace</button>
    {latest && <div className="spiritual-picker">
      <label htmlFor="pilot-invitation-url">Enlace de invitación</label>
      <input id="pilot-invitation-url" readOnly value={latest.url} onFocus={(event) => event.currentTarget.select()} />
      <button type="button" className="feed-action" onClick={() => void copy(latest.url)}>Copiar enlace</button>
    </div>}
    {copyNotice && <p role="status">{copyNotice}</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
    {!pending && !error && <p role="status">Cargando invitaciones…</p>}
    {pending?.length === 0 && <p className="workspace-panel-copy">No hay invitaciones pendientes.</p>}
    {!!pending?.length && <ul className="management-list">
      {pending.map((invite) => <li key={invite.id}>
        <div>
          <strong>{latest?.id === invite.id ? "Última invitación generada" : "Invitación pendiente"}</strong>
          <span>Creada el {dateTime.format(new Date(invite.created_at))} · Vence el {dateTime.format(new Date(invite.expires_at))}</span>
        </div>
        <button type="button" className="feed-action danger-action" disabled={busy} onClick={() => void revoke(invite.id)}>Revocar</button>
      </li>)}
    </ul>}
  </section>;
}
