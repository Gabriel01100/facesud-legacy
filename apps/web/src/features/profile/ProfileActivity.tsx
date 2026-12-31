import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import PrivateImage from "../../components/PrivateImage";
import PostEditor from "../social/PostEditor";
import type { Post } from "../social/types";
import { publicCollectionUrl } from "../spiritual/PublicCollections";
import PostContent from "../social/PostContent";
import PostOptions from "../social/PostOptions";
import { getProfileCollections, getProfilePosts, ProfileUnavailableError } from "./api";
import type { PostCursor } from "./api";
import type { ProfileTarget } from "./types";

const dateFormat = new Intl.DateTimeFormat("es-AR", { dateStyle: "medium", timeStyle: "short" });
const postUrl = (id: string) => `#inicio/publicacion/${id}`;
const tabs = { posts: "Publicaciones", photos: "Fotos", collections: "Colecciones públicas" } as const;
type Section = keyof typeof tabs;

function ActivityPages<T extends { id: string }, Cursor>({ load, empty, children }: {
  load: (cursor: Cursor | null, signal: AbortSignal) => Promise<{ items: T[]; next: Cursor | null }>;
  empty: string;
  children: (items: T[], replace: (item: T) => void) => ReactNode;
}) {
  const [items, setItems] = useState<T[]>([]);
  const [next, setNext] = useState<Cursor | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const controller = useRef<AbortController | null>(null);

  const fetchPage = useCallback(async (cursor: Cursor | null, signal: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const page = await load(cursor, signal);
      if (signal.aborted) return;
      setItems((current) => {
        if (cursor === null) return page.items;
        const ids = new Set(current.map((item) => item.id));
        return [...current, ...page.items.filter((item) => !ids.has(item.id))];
      });
      setNext(page.next);
    } catch (cause) {
      if (signal.aborted) return;
      if (cause instanceof ProfileUnavailableError) {
        setItems([]);
        setNext(null);
      }
      setError(cause instanceof Error ? cause.message : "No se pudo cargar esta sección.");
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, [load]);

  useEffect(() => {
    const lifecycle = new AbortController();
    controller.current = lifecycle;
    void fetchPage(null, lifecycle.signal);
    return () => lifecycle.abort();
  }, [attempt, fetchPage]);

  return <>
    {items.length > 0 && children(items, (item) => setItems((current) => current.map((previous) => previous.id === item.id ? item : previous)))}
    {loading && <p role="status">Cargando…</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
    {!loading && !error && items.length === 0 && <p className="workspace-panel-copy">{empty}</p>}
    {next !== null && <button className="feed-action" type="button" disabled={loading}
      onClick={() => { if (controller.current) void fetchPage(next, controller.current.signal); }}>
      {error ? "Reintentar" : "Ver más"}
    </button>}
    {error && !items.length && <button className="feed-action" type="button" onClick={() => setAttempt((value) => value + 1)}>Reintentar</button>}
  </>;
}

function PostImages({ post, gallery = false }: { post: Post; gallery?: boolean }) {
  return post.images.map((image, index) => {
    const photo = <PrivateImage key={image.id} {...image} alt={`Foto ${index + 1} de la publicación`} zoomable />;
    return gallery ? <div className="profile-gallery-item" key={image.id}>
      <div className="profile-gallery-tile">{photo}</div>
      <a className="text-button" href={postUrl(post.id)}>Ver publicación</a>
    </div> : photo;
  });
}

export default function ProfileActivity({ target }: { target?: ProfileTarget }) {
  const [section, setSection] = useState<Section>("posts");
  const loadPosts = useCallback((cursor: PostCursor | null, signal: AbortSignal) =>
    getProfilePosts(target, section === "photos", cursor, signal), [target, section]);
  const loadCollections = useCallback((cursor: number | null, signal: AbortSignal) =>
    getProfileCollections(target, cursor, signal), [target]);
  return (
    <section className="workspace-panel full-community-profile profile-activity" aria-label="Actividad del perfil">
      <nav className="community-sections" aria-label="Secciones del perfil">
        {(Object.keys(tabs) as Section[]).map((tab) => <button className="feed-action" type="button" key={tab}
          aria-pressed={tab === section} onClick={() => setSection(tab)}>{tabs[tab]}</button>)}
      </nav>
      {section === "collections" ? (
        <ActivityPages key={section} load={loadCollections}
          empty="Todavía no hay colecciones públicas.">
          {(collections) => <ul className="management-list">{collections.map((collection) => (
            <li key={collection.id}><div><strong>{collection.name}</strong>
              {collection.description && <span className="collection-description">{collection.description}</span>}</div>
              <a className="feed-action" href={publicCollectionUrl(collection.id)}>Abrir colección</a>
            </li>
          ))}</ul>}
        </ActivityPages>
      ) : (
        <ActivityPages key={section} load={loadPosts}
          empty={section === "photos" ? "Todavía no hay fotos para mostrar." : "Todavía no hay publicaciones para mostrar."}>
          {(posts, replace) => section === "photos" ? <div className="profile-gallery">
            {posts.map((post) => <PostImages key={post.id} post={post} gallery />)}
          </div> : <div className="feed-list">{posts.map((post) => (
            <article key={post.id} className="feed-post">
              <header className="feed-post-header">
                <time className="feed-post-date" dateTime={post.created_at}>{dateFormat.format(new Date(post.created_at))}</time>
                <PostOptions post={post} onBlocked={() => { window.location.hash = "#inicio"; }} />
              </header>
              <PostContent post={post}>
                {post.images.length > 0 && <div className="feed-post-images"><PostImages post={post} /></div>}
              </PostContent>
              <footer className="feed-interactions feed-post-footer">
                <a className="feed-action" href={postUrl(post.id)}>Ver publicación</a>
                {post.is_mine && <PostEditor post={post} onSaved={replace} />}
              </footer>
            </article>
          ))}</div>}
        </ActivityPages>
      )}
    </section>
  );
}
