import { useEffect, useId, useState } from "react";
import { changeProfileContact, getPersonSuggestions } from "../profile/api";
import type { PersonSuggestion } from "../profile/api";
import PersonLink from "../profile/PersonLink";

export default function FriendSuggestions({ onRequestSent, revision = 0 }: {
  onRequestSent: () => void;
  revision?: number;
}) {
  const headingId = useId();
  const [suggestions, setSuggestions] = useState<PersonSuggestion[]>();
  const [sending, setSending] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (sending !== null) return;
    const controller = new AbortController();
    void getPersonSuggestions(controller.signal).then((people) => {
      if (!controller.signal.aborted) {
        setSuggestions(people);
        setLoadError("");
      }
    }).catch((cause: Error) => {
      if (!controller.signal.aborted) setLoadError(cause.message);
    });
    return () => controller.abort();
  }, [revision, retry, sending]);

  async function send(id: string) {
    setSending(id);
    setActionError("");
    setNotice("");
    try {
      const contact = await changeProfileContact({ kind: "person", id }, "friendship");
      if (contact.friendship === "outgoing") setNotice("Solicitud de amistad enviada.");
      else if (contact.friendship === "incoming") setNotice("Ya tenés una solicitud de esta persona.");
      else if (contact.friendship === "accepted") setNotice("Ya son amigos.");
      setSuggestions((current) => current?.filter((item) => item.id !== id));
      onRequestSent();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "No se pudo enviar la solicitud.");
    } finally {
      setSending(null);
    }
  }

  return <section className="friend-suggestions" aria-labelledby={headingId}>
    <h2 id={headingId}>Sugerencias de amigos</h2>
    {notice && <p role="status" className="feedback success">{notice}</p>}
    {actionError && <p role="alert" className="feedback error">{actionError}</p>}
    {loadError ? <div className="friend-suggestions-retry">
      <p role="alert" className="feedback error">{loadError}</p>
      <button className="feed-action" type="button" onClick={() => {
        setLoadError("");
        setRetry((value) => value + 1);
      }}>Reintentar sugerencias</button>
    </div> : !suggestions ? <p role="status">Buscando sugerencias…</p>
      : !suggestions.length && <p className="workspace-panel-copy">Por ahora no hay sugerencias de amigos.</p>}
    {suggestions && suggestions.length > 0 && <ul className="friend-suggestion-list" role="list">
      {suggestions.map((person) => (
        <li className="feed-post friend-suggestion-card" key={person.id}>
          <PersonLink person={person} />
          <p>{person.mutual_friends
            ? person.related_community ? "Amistades en común y comunidades relacionadas" : "Amistades en común"
            : "Comunidades relacionadas"}</p>
          <button className="feed-action" type="button" disabled={sending !== null}
            aria-label={`Enviar solicitud de amistad a ${person.display_name || `@${person.username}`}`}
            onClick={() => void send(person.id)}>
            {sending === person.id ? "Enviando…" : "Enviar solicitud"}
          </button>
        </li>
      ))}
    </ul>}
  </section>;
}
