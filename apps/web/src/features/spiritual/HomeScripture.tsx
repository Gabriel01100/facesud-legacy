import { useEffect, useState } from "react";
import NavIcon from "../../components/NavIcon";
import { changeFavorite, getFavorites } from "./api";
import type { DailyVerse } from "./api";
import DailyScripture, { VerseQuotation } from "./DailyScripture";
import ShareScriptureForm from "./ShareScriptureForm";
import { passageLabel, scripturePreview, works } from "./references";
import type { Scripture } from "./references";

export default function HomeScripture({ onShared }: { onShared: () => void }) {
  const [favorites, setFavorites] = useState<number[]>();
  const [favoriteError, setFavoriteError] = useState("");
  const [checking, setChecking] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void getFavorites(controller.signal).then((items) => {
      if (!controller.signal.aborted) {
        setFavorites(items.map((item) => item.id));
        setFavoriteError("");
      }
    }).catch(() => {
      if (!controller.signal.aborted) setFavoriteError("No se pudieron consultar tus favoritas.");
    });
    return () => controller.abort();
  }, [checking]);

  async function toggle(passage: Scripture, save: boolean) {
    if (favorites === undefined) {
      setChecking((current) => current + 1);
      return;
    }
    await changeFavorite(passage.id, save);
    setFavorites((current = []) => save ? [...new Set([...current, passage.id])] : current.filter((id) => id !== passage.id));
  }

  return <aside className="home-scripture" aria-labelledby="home-scripture-title">
    <h2 id="home-scripture-title"><NavIcon name="mi-estudio" /> Escritura del día</h2>
    <DailyScripture showCalendarIcon renderCard={(passage, excerpt) => <PassageActions key={passage.id} passage={passage} excerpt={excerpt}
      saved={favorites?.includes(passage.id) ?? false} canSave={favorites !== undefined || Boolean(favoriteError)}
      favoriteError={favoriteError} toggle={toggle} onShared={onShared} />} />
  </aside>;
}

function PassageActions({ passage, excerpt, saved, canSave, favoriteError, toggle, onShared }: {
  passage: Scripture; excerpt: DailyVerse | null; saved: boolean; canSave: boolean; favoriteError: string;
  toggle: (passage: Scripture, save: boolean) => Promise<void>; onShared: () => void;
}) {
  const [sharing, setSharing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const preview = excerpt ? scripturePreview(excerpt.text) : "";

  async function save() {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await toggle(passage, !saved);
      if (!favoriteError) setNotice(saved ? "Escritura quitada de favoritas." : "Escritura guardada en favoritas.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la escritura.");
    } finally {
      setSaving(false);
    }
  }

  return <>
    <div className="home-scripture-passage">
      <h3>{passageLabel(passage)}</h3>
      <p>{works[passage.work]}</p>
    </div>
    {excerpt && preview && <VerseQuotation excerpt={{ ...excerpt, text: preview }} />}
    <div className="spiritual-actions home-scripture-actions">
      <button className="feed-action" type="button" aria-pressed={saved} disabled={!canSave || saving}
        onClick={() => void save()}><NavIcon name="guardar" />{saved ? "Guardada" : "Guardar"}</button>
      <button className="primary-button" type="button" aria-expanded={sharing}
        onClick={() => { setNotice(""); setSharing(true); }} disabled={sharing}><NavIcon name="compartir" /> Compartir</button>
      <a className="feed-action" href="#espiritualidad" aria-label="Ver más de la escritura del día">
        Ver más <NavIcon name="derecha" />
      </a>
    </div>
    {(error || favoriteError) && <p className="feedback error" role="alert">{error || favoriteError}</p>}
    {notice && <p className="feedback success" role="status">{notice}</p>}
    {sharing && <ShareScriptureForm passage={passage} onCancel={() => setSharing(false)} onPublish={() => {
      setSharing(false);
      setNotice("Escritura compartida en Inicio.");
      onShared();
    }} />}
  </>;
}
