import PostContent from "../social/PostContent";
import { recordScripture } from "../study/api";
import { useEffect, useState } from "react";
import {
  changeFavorite, getCollections, getFavorites, getReferences, getSpiritualPosts,
} from "./api";
import type { Collection, SpiritualPostPage } from "./api";
import Collections from "./Collections";
import PublicCollections from "./PublicCollections";
import DailyScripture, { VerseQuotation } from "./DailyScripture";
import ShareScriptureForm from "./ShareScriptureForm";
import { filterScriptures, passageLabel, works } from "./references";
import type { Scripture, Work } from "./references";
import ScriptureCitation from "./ScriptureCitation";

const sections = {
  daily: "Escritura del día",
  explore: "Explorar escrituras",
  favorites: "Mis favoritas",
  collections: "Mis colecciones",
  public: "Colecciones públicas",
  posts: "Mis publicaciones espirituales",
} as const;
type Section = keyof typeof sections;

function MySpiritualPosts() {
  const [page, setPage] = useState<SpiritualPostPage>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void getSpiritualPosts(controller.signal).then((loaded) => {
      if (!controller.signal.aborted) setPage(loaded);
    }).catch((cause: Error) => { if (!controller.signal.aborted) setError(cause.message); });
    return () => controller.abort();
  }, [version]);

  async function loadMore() {
    setBusy(true);
    setError("");
    try {
      const next = await getSpiritualPosts(undefined, page);
      setPage((current) => ({ ...next, items: [...(current?.items ?? []), ...next.items] }));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {error && <p role="alert" className="feedback error">{error}</p>}
      {!page ? (error
        ? <button className="feed-action" onClick={() => { setError(""); setVersion(version + 1); }}>Reintentar</button>
        : <p role="status">Cargando publicaciones…</p>)
        : page.items.length === 0 ? <p className="workspace-panel-copy">Todavía no compartiste escrituras.</p>
        : <div className="spiritual-list">
          {page.items.map((post) => (
            <article key={post.id} className="feed-post">
              <PostContent post={post} />
              <footer className="feed-interactions feed-post-footer">
                <a className="feed-action" href={`#inicio/publicacion/${post.id}`}>Ver publicación</a>
              </footer>
            </article>
          ))}
          {page.next_before && <button className="feed-action" disabled={busy} onClick={() => void loadMore()}>
            {busy ? "Cargando…" : "Ver más publicaciones"}
          </button>}
        </div>}
    </>
  );
}

export default function SpiritualWorkspace({ initialCollectionId, publicRoute }: { initialCollectionId?: string; publicRoute?: { id?: string } }) {
  const [section, setSection] = useState<Section>(publicRoute ? "public" : initialCollectionId ? "collections" : "daily");
  const [references, setReferences] = useState<Scripture[]>();
  const [favorites, setFavorites] = useState<Scripture[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [mutating, setMutating] = useState<number>();
  const [composer, setComposer] = useState<number>();
  const [published, setPublished] = useState<string>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [work, setWork] = useState<Work | "">("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([getReferences(controller.signal), getFavorites(controller.signal), getCollections(controller.signal)])
      .then(([passages, saved, owned]) => {
        if (!controller.signal.aborted) { setReferences(passages); setFavorites(saved); setCollections(owned); }
      }).catch((cause: Error) => { if (!controller.signal.aborted) setLoadError(cause.message); });
    return () => controller.abort();
  }, [attempt]);

  async function toggleFavorite(passage: Scripture, saved: boolean) {
    setError("");
    setNotice("");
    setMutating(passage.id);
    try {
      await changeFavorite(passage.id, !saved);
      setFavorites((current) => saved ? current.filter((item) => item.id !== passage.id) : [...current, passage]);
      setNotice(saved ? "Escritura quitada de favoritas." : "Escritura guardada en favoritas.");
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setMutating(undefined);
    }
  }

  function renderCard(passage: Scripture) {
    const saved = favorites.some((item) => item.id === passage.id);
    return (
      <article className="spiritual-card" key={passage.id} aria-label={passageLabel(passage)}>
        <ScriptureCitation scripture={passage} onOpen={() => { void recordScripture(passage.id).catch(() => undefined); }} />
        <div className="spiritual-actions">
          <a className="feed-action" href={`#mi-estudio/notas/${passage.id}`}>Mis notas de esta escritura</a>
          <button className="feed-action" aria-pressed={saved} disabled={mutating !== undefined}
            onClick={() => void toggleFavorite(passage, saved)}>{saved ? "Quitar de favoritas" : "Guardar en favoritas"}</button>
          <button className="feed-action" aria-expanded={composer === passage.id}
            onClick={() => {
              setPublished(undefined);
              setComposer((current) => current === passage.id ? undefined : passage.id);
            }}>Compartir</button>
        </div>
        {composer === passage.id && <ShareScriptureForm passage={passage} onCancel={() => setComposer(undefined)}
          onPublish={(id) => { setComposer((current) => current === passage.id ? undefined : current); setPublished(id); }} />}
      </article>
    );
  }

  const filtered = filterScriptures(references ?? [], work, search);
  return (
    <>
      <nav className="community-sections spiritual-sections" aria-label="Secciones de Espiritualidad">
        {(Object.entries(sections) as [Section, string][]).map(([id, label]) => (
          <button className="feed-action" key={id} aria-pressed={section === id} onClick={() => {
            setSection(id); setComposer(undefined); setError(""); setNotice("");
          }}>{label}</button>
        ))}
      </nav>
      <section className="workspace-panel spiritual-panel" aria-labelledby="spiritual-title">
        <h2 id="spiritual-title">{sections[section]}</h2>
        {published && <p className="feedback success" role="status">
          Escritura compartida. <a href={`#inicio/publicacion/${published}`}>Ver publicación</a>
        </p>}
        {notice && <p className="feedback success" role="status">{notice}</p>}
        {error && <p className="feedback error" role="alert">{error}</p>}
        {section === "posts" ? <MySpiritualPosts /> : section === "public" ? <PublicCollections selected={publicRoute?.id} /> : !references ? (
          loadError ? <><p className="feedback error" role="alert">{loadError}</p>
            <button className="feed-action" onClick={() => { setLoadError(""); setAttempt(attempt + 1); }}>Reintentar</button></>
            : <p role="status">Cargando escrituras…</p>
        ) : (
          <>
            {section === "daily" && <DailyScripture renderCard={(passage, excerpt) => <>{excerpt && <VerseQuotation excerpt={excerpt} />}{renderCard(passage)}</>} />}
            {section === "explore" && <>
              <div className="spiritual-filters">
                <div className="spiritual-picker">
                  <label htmlFor="scripture-work">Obra</label>
                  <select id="scripture-work" value={work} onChange={(e) => setWork(e.target.value as Work | "")}>
                    <option value="">Todas las obras</option>
                    {Object.entries(works).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </select>
                </div>
                <div className="spiritual-picker">
                  <label htmlFor="scripture-search">Buscar por referencia</label>
                  <input type="search" id="scripture-search" value={search} onChange={(e) => setSearch(e.target.value)} />
                </div>
              </div>
              {filtered.length > 0 ? <div className="spiritual-list">{filtered.map(renderCard)}</div>
                : <p className="workspace-panel-copy">No encontramos referencias con esos filtros.</p>}
            </>}
            {section === "favorites" && (favorites.length > 0 ? <div className="spiritual-list">{favorites.map(renderCard)}</div>
              : <p className="workspace-panel-copy">Todavía no guardaste escrituras favoritas.</p>)}
            {section === "collections" && <Collections initialCollectionId={initialCollectionId} collections={collections} references={references} renderCard={renderCard}
              onChange={(item) => setCollections((current) => [...current.filter((entry) => entry.id !== item.id), item]
                .sort((a, b) => a.name.localeCompare(b.name, "es")))}
              onRemove={(id) => setCollections((current) => current.filter((item) => item.id !== id))} />}
          </>
        )}
      </section>
    </>
  );
}
