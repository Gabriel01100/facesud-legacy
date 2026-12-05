import HomeScripture from "../spiritual/HomeScripture";
import ScriptureCitation from "../spiritual/ScriptureCitation";
import type { Scripture } from "../spiritual/references";
import Friendships from "../friends/Friendships";
import CommunityProfileLink from "../profile/CommunityProfileLink";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import BlockControl from "../blocks/BlockControl";
import NotificationInbox from "../notifications/NotificationInbox";
import { getModerationAccess } from "../moderation/api";
import ModerationQueue from "../moderation/ModerationQueue";
import ReportControl from "../moderation/ReportControl";
import PrivateImage from "../../components/PrivateImage";
import { apiUrl, authenticatedFetch } from "../../api/client";
import { latestComments, useLiveInteractions } from "./liveInteractions";
import type { Comment, InteractionSummary, InteractionUpdate } from "./liveInteractions";

type Author = { display_name: string | null; username: string | null; avatar_url: string | null };
type PostImage = {
  id: string;
  url: string;
  width: number;
  height: number;
  byte_size: number;
};
type Post = {
  id: string;
  body: string;
  scripture: Scripture | null;
  created_at: string;
  author: Author;
  is_mine: boolean;
  comment_count: number;
  reaction_count: number;
  is_reacted: boolean;
  images: PostImage[];
};
type FeedCursor = { before: string; before_id: string; as_of?: string; before_score?: number };
type FeedPage = {
  items: Post[];
  next_before: string | null;
  next_before_id: string | null;
  next_cursor?: FeedCursor | null;
  can_publish?: boolean;
};
function authorLabel(author: Author) {
  const username = author.username ? `@${author.username}` : null;
  if (author.display_name && username) return `${author.display_name} · ${username}`;
  return author.display_name || username || "Miembro de la comunidad";
}

function AuthorAvatar({ author }: { author: Author }) {
  return (
    <div className="feed-author-mark" aria-hidden="true">
      {author.avatar_url
        ? <PrivateImage key={author.avatar_url} url={author.avatar_url} alt="" width={38} height={38} />
        : (author.display_name || author.username || "M").charAt(0).toUpperCase()}
    </div>
  );
}

export default function CommunityFeed({ unitId, sectorId, sectorName, initialPostId }: { unitId?: string; sectorId?: string; sectorName?: string; initialPostId?: string }) {
  const isHome = !unitId;
  const [canReview, setCanReview] = useState(false);
  const [view, setView] = useState<"feed" | "moderation" | "notifications" | "friends">("feed");
  const [focusedPost, setFocusedPost] = useState(initialPostId);
  const [feedVersion, setFeedVersion] = useState(0);
  const [blockNotice, setBlockNotice] = useState("");

  useEffect(() => {
    let active = true;
    void getModerationAccess().then((allowed) => {
      if (active) setCanReview(allowed);
    }).catch(() => {
      if (active) setCanReview(false);
    });
    return () => { active = false; };
  }, []);

  if (view === "friends") return <Friendships onClose={() => setView("feed")} />;
  if (view === "moderation") return <ModerationQueue onClose={() => setView("feed")} />;
  if (view === "notifications") {
    return (
      <NotificationInbox
        onClose={() => setView("feed")}
        onOpenPost={(postId) => { setFocusedPost(postId); setView("feed"); }}
      />
    );
  }
  return (
    <Feed
      key={`${feedVersion}-${focusedPost ?? "feed"}`}
      focusedPost={focusedPost}
      directPost={initialPostId !== undefined}
      unitId={unitId}
      sectorId={sectorId}
      sectorName={sectorName}
      isHome={isHome}
      onFriends={() => setView("friends")}
      onNotifications={() => { setFocusedPost(undefined); setView("notifications"); }}
      blockNotice={blockNotice}
      onReview={canReview ? () => setView("moderation") : undefined}
      onBlocked={() => {
        setBlockNotice("Cuenta bloqueada.");
        setFeedVersion((version) => version + 1);
      }}
    />
  );
}

function Feed({
  blockNotice, focusedPost, directPost, unitId, sectorId, sectorName, isHome, onFriends, onNotifications, onReview, onBlocked,
}: {
  blockNotice: string;
  focusedPost?: string;
  directPost: boolean;
  unitId?: string;
  sectorId?: string;
  sectorName?: string;
  isHome: boolean;
  onFriends: () => void;
  onNotifications: () => void;
  onReview?: () => void;
  onBlocked: () => void;
}) {
  const [items, setItems] = useState<Post[]>([]);
  const [body, setBody] = useState("");
  const [selectedImages, setSelectedImages] = useState<File[]>([]);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const [nextCursor, setNextCursor] = useState<FeedCursor | null>(null);
  const [loading, setLoading] = useState(true);
  const [posting, setPosting] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [eligible, setEligible] = useState<boolean | null>(null);
  const [canPublish, setCanPublish] = useState(!isHome);
  const [openComments, setOpenComments] = useState<Record<string, boolean>>({});
  const [comments, setComments] = useState<Record<string, Comment[]>>({});
  const [commentDrafts, setCommentDrafts] = useState<Record<string, string>>({});
  const [busyPosts, setBusyPosts] = useState<Record<string, boolean>>({});

  const applyInteractionUpdate = useCallback(({ accessDenied, checkedIds, summaries, comments }: InteractionUpdate) => {
    if (accessDenied) {
      setEligible(false);
      setNextCursor(null);
    }
    const checked = new Set(checkedIds);
    setItems((current) => current.flatMap((item) => {
      if (!checked.has(item.id)) return [item];
      const summary = summaries[item.id];
      return summary ? [{ ...item, ...summary }] : [];
    }));
    setComments((current) => {
      const updated = { ...current, ...comments };
      for (const id of checked) {
        if (!summaries[id]) delete updated[id];
      }
      return updated;
    });
    if (focusedPost && !summaries[focusedPost]) setError("La publicación ya no está disponible.");
  }, [focusedPost]);

  const beginLocalUpdate = useLiveInteractions(
    items.map((item) => item.id),
    items.filter((item) => openComments[item.id]).map((item) => item.id),
    applyInteractionUpdate,
  );

  const loadFeed = useCallback(async (cursor?: FeedCursor) => {
    if (focusedPost) {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${focusedPost}`));
      if (response.status === 404) {
        setItems([]);
        setError("La publicación ya no está disponible.");
        return;
      }
      if (!response.ok) throw new Error("No se pudo cargar la publicación.");
      setItems([await response.json() as Post]);
      setEligible(true);
      return;
    }
    const params = new URLSearchParams({ limit: "20" });
    if (unitId) params.set("unit_id", unitId);
    if (sectorId) params.set("sector_id", sectorId);
    if (cursor) {
      params.set("before", cursor.before);
      params.set("before_id", cursor.before_id);
      if (cursor.as_of && cursor.before_score !== undefined) {
        params.set("as_of", cursor.as_of);
        params.set("before_score", String(cursor.before_score));
      }
    }
    const response = await authenticatedFetch(apiUrl(`/api/v1/social/${isHome ? "home-feed" : "feed"}?${params}`));
    if (response.status === 403) {
      setEligible(false);
      setItems([]);
      setNextCursor(null);
      return;
    }
    if (!response.ok) throw new Error("No se pudo cargar el feed.");
    const page = (await response.json()) as FeedPage;
    setEligible(true);
    setCanPublish(page.can_publish ?? !isHome);
    setItems((current) => {
      if (!cursor) return page.items;
      const loadedIds = new Set(current.map((post) => post.id));
      return [...current, ...page.items.filter((post) => !loadedIds.has(post.id))];
    });
    setNextCursor(isHome ? page.next_cursor ?? null
      : page.next_before && page.next_before_id ? { before: page.next_before, before_id: page.next_before_id } : null);
  }, [focusedPost, isHome, unitId, sectorId]);

  useEffect(() => {
    let active = true;
    void loadFeed()
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "No se pudo cargar el feed.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [loadFeed]);

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPosting(true);
    setError("");
    setNotice("");
    const finishUpdate = beginLocalUpdate();
    try {
      const draft = { body, unit_id: unitId, sector_id: sectorId, audience: isHome ? "members" : "community" };
      const hasImages = selectedImages.length > 0;
      const form = new FormData();
      if (hasImages) {
        form.set("body", body);
        form.set("audience", draft.audience);
        if (unitId) form.set("unit_id", unitId);
        if (sectorId) form.set("sector_id", sectorId);
        for (const image of selectedImages) form.append("images", image);
      }
      const response = await authenticatedFetch(apiUrl(hasImages ? "/api/v1/social/posts/with-images" : "/api/v1/social/posts"), {
        method: "POST",
        headers: hasImages ? undefined : { "Content-Type": "application/json", Accept: "application/json" },
        body: hasImages ? form : JSON.stringify(draft),
      });
      if (response.status === 403) {
        if (isHome) setCanPublish(false);
        else setEligible(false);
        throw new Error("Necesitás una vinculación comunitaria aprobada para publicar.");
      }
      if (!response.ok) {
        const failure = await response.json().catch(() => null) as { detail?: unknown } | null;
        throw new Error(hasImages && typeof failure?.detail === "string"
          ? failure.detail : "No se pudo publicar. Revisá el contenido e intentá nuevamente.");
      }
      const post = (await response.json()) as Post;
      setItems((current) => [post, ...current.filter((item) => item.id !== post.id)]);
      setBody("");
      setSelectedImages([]);
      if (imageInputRef.current) imageInputRef.current.value = "";
      setNotice(isHome ? "Tu publicación se compartió en Inicio."
        : sectorName ? "Tu publicación se compartió en este sector." : "Tu publicación se compartió con tu unidad.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo publicar.");
    } finally {
      finishUpdate();
      setPosting(false);
    }
  }

  async function loadMore() {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    setError("");
    const finishUpdate = beginLocalUpdate();
    try {
      await loadFeed(nextCursor);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo cargar más contenido.");
    } finally {
      finishUpdate();
      setLoadingMore(false);
    }
  }

  async function removePost(postId: string) {
    setError("");
    const finishUpdate = beginLocalUpdate();
    try {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${postId}`), { method: "DELETE" });
      if (!response.ok) throw new Error("No se pudo eliminar la publicación.");
      setItems((current) => current.filter((item) => item.id !== postId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo eliminar la publicación.");
    } finally {
      finishUpdate();
    }
  }

  async function toggleReaction(post: Post) {
    setBusyPosts((current) => ({ ...current, [post.id]: true }));
    setError("");
    const finishUpdate = beginLocalUpdate();
    try {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${post.id}/reaction`), {
        method: post.is_reacted ? "DELETE" : "PUT",
      });
      if (!response.ok) throw new Error("No se pudo actualizar la reacción.");
      const summary = (await response.json()) as InteractionSummary;
      setItems((current) => current.map((item) => item.id === post.id ? { ...item, ...summary } : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo actualizar la reacción.");
    } finally {
      finishUpdate();
      setBusyPosts((current) => ({ ...current, [post.id]: false }));
    }
  }

  async function toggleComments(postId: string) {
    const shouldOpen = !openComments[postId];
    setOpenComments((current) => ({ ...current, [postId]: shouldOpen }));
    if (!shouldOpen) {
      setComments((current) => {
        const remaining = { ...current };
        delete remaining[postId];
        return remaining;
      });
      return;
    }
    const finishUpdate = beginLocalUpdate();
    try {
      const latest = await latestComments(postId);
      if (latest === null) {
        setItems((current) => current.filter((item) => item.id !== postId));
        setError("La publicación ya no está disponible.");
        return;
      }
      setComments((current) => ({ ...current, [postId]: latest }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron cargar los comentarios.");
    } finally {
      finishUpdate();
    }
  }

  async function submitComment(event: FormEvent<HTMLFormElement>, postId: string) {
    event.preventDefault();
    const draft = commentDrafts[postId] || "";
    if (!draft.trim()) return;
    setBusyPosts((current) => ({ ...current, [postId]: true }));
    setError("");
    const finishUpdate = beginLocalUpdate();
    try {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${postId}/comments`), {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ body: draft }),
      });
      if (!response.ok) throw new Error("No se pudo publicar el comentario.");
      const comment = (await response.json()) as Comment;
      setComments((current) => ({ ...current, [postId]: [...(current[postId] || []), comment].slice(-50) }));
      setCommentDrafts((current) => current[postId] === draft ? { ...current, [postId]: "" } : current);
      setItems((current) => current.map((item) => item.id === postId
        ? { ...item, comment_count: item.comment_count + 1 } : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo publicar el comentario.");
    } finally {
      finishUpdate();
      setBusyPosts((current) => ({ ...current, [postId]: false }));
    }
  }

  async function removeComment(postId: string, commentId: string) {
    setError("");
    const finishUpdate = beginLocalUpdate();
    try {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/comments/${commentId}`), { method: "DELETE" });
      if (!response.ok) throw new Error("No se pudo eliminar el comentario.");
      setComments((current) => ({
        ...current,
        [postId]: (current[postId] || []).filter((comment) => comment.id !== commentId),
      }));
      setItems((current) => current.map((item) => item.id === postId
        ? { ...item, comment_count: Math.max(0, item.comment_count - 1) } : item));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo eliminar el comentario.");
    } finally {
      finishUpdate();
    }
  }

  return (
    <section className="feed-section" aria-labelledby="feed-title">
      {isHome && !focusedPost && <HomeScripture onShared={() => {
        const finish = beginLocalUpdate();
        void loadFeed().catch(() => setError("La escritura se compartió. No se pudo actualizar el feed.")).finally(finish);
      }} />}
      <header className="feed-heading">
        <div>
          <h2 id="feed-title">{focusedPost ? "Publicación" : isHome ? "Para vos" : sectorName ? `Publicaciones de ${sectorName}` : "Publicaciones de la comunidad"}</h2>
          {!focusedPost && <p>{isHome ? "Publicaciones de miembros de FaceSud, con prioridad para tus amistades." : sectorName ? "Contenido compartido en este sector." : "Contenido compartido en la comunidad seleccionada."}</p>}
        </div>
        <div>
          {isHome && !focusedPost && <button className="feed-action" type="button" onClick={onFriends}>Amistades</button>}
          {directPost ? <a className="feed-action" href="#inicio">Volver a Inicio</a> :
            isHome && <button className="feed-action" type="button" onClick={onNotifications}>
              {focusedPost ? "Volver a notificaciones" : "Notificaciones"}
            </button>}
          {!focusedPost && onReview && <button className="feed-action" type="button" onClick={onReview}>Moderación</button>}
        </div>
      </header>

      {eligible && canPublish && !focusedPost && (
        <form className="post-composer" onSubmit={publish}>
          <label htmlFor="post-body">¿Qué querés compartir?</label>
          <textarea
            id="post-body"
            value={body}
            onChange={(event) => setBody(event.target.value)}
            maxLength={2000}
            rows={4}
            placeholder={isHome ? "Escribí una publicación para los miembros de FaceSud…" : "Escribí una publicación para tu comunidad…"}
            disabled={posting}
          />
          <label className="post-image-picker">
            <span className="post-image-picker-action">Elegir fotos</span>
            <small>Hasta 4 imágenes de 5 MB cada una</small>
            <input
              ref={imageInputRef}
              className="sr-only"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              disabled={posting}
              onChange={(event) => {
                const files = Array.from(event.currentTarget.files || []);
                if (files.length > 4) {
                  setError("Podés adjuntar hasta 4 imágenes por publicación.");
                  event.currentTarget.value = "";
                  setSelectedImages([]);
                  return;
                }
                const oversized = files.some((file) => file.size > 5 * 1024 * 1024);
                if (oversized) {
                  setError("Cada imagen debe pesar como máximo 5 MB.");
                  event.currentTarget.value = "";
                  setSelectedImages([]);
                  return;
                }
                setError("");
                setSelectedImages(files);
              }}
            />
          </label>
          {selectedImages.length > 0 && (
            <div className="post-image-choices">
              <p className="post-image-selection">{selectedImages.map((file) => file.name).join(" · ")}</p>
              <button className="feed-action" type="button" disabled={posting} onClick={() => {
                setSelectedImages([]);
                if (imageInputRef.current) imageInputRef.current.value = "";
              }}>Quitar fotos</button>
            </div>
          )}
          <div className="post-composer-footer">
            <span>{body.length}/2000</span>
            <button className="primary-button" type="submit" disabled={posting || (!body.trim() && selectedImages.length === 0)}>
              {posting ? "Publicando…" : "Publicar"}
            </button>
          </div>
        </form>
      )}

      {eligible && isHome && !focusedPost && !canPublish && (
        <div className="feed-state feed-gated">
          <h3>Completá tu vinculación comunitaria</h3>
          <p>Con una vinculación aprobada podés descubrir publicaciones de otros miembros y publicar en Inicio.</p>
          <a href="#comunidad">Ver mi vinculación comunitaria</a>
        </div>
      )}
      {error && <div className="feedback error" role="alert">{error}</div>}
      {blockNotice && <p className="feedback success" role="status">{blockNotice}</p>}
      {notice && <div className="feedback success" role="status">{notice}</div>}

      {loading ? (
        <p className="feed-state">Cargando publicaciones…</p>
      ) : eligible === false ? (
        <div className="feed-state feed-gated">
          <h3>Tu comunidad todavía no está habilitada</h3>
          <p>Para ver y compartir publicaciones necesitás una vinculación comunitaria aprobada.</p>
          <a href="#comunidad">Ver mi vinculación comunitaria</a>
        </div>
      ) : focusedPost && items.length === 0 ? null : items.length === 0 ? (
        <div className="feed-state">
          <h3>Tu feed está listo</h3>
          {isHome ? (
            <p>Todavía no hay publicaciones disponibles en Inicio.</p>
          ) : <p>Todavía no hay publicaciones en esta comunidad. Podés compartir la primera.</p>}
        </div>
      ) : (
        <div className="feed-list">
          {items.map((post) => (
            <article className="feed-post" key={post.id}>
              <header className="feed-post-header">
                <AuthorAvatar author={post.author} />
                <div className="feed-author">
                  <CommunityProfileLink
                    kind="post" contentId={post.id} label={authorLabel(post.author)}
                    canOpen={!post.is_mine}
                  />
                  <time dateTime={post.created_at}>{new Date(post.created_at).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" })}</time>
                </div>
                {post.is_mine && <button className="feed-delete" type="button" onClick={() => void removePost(post.id)} aria-label="Eliminar publicación" title="Eliminar publicación">Eliminar</button>}
              </header>
              {post.scripture && <ScriptureCitation scripture={post.scripture} />}
              {post.body && <>
                {post.scripture && <h3 className="reflection-label">Reflexión personal</h3>}
                <p className="feed-post-body">{post.body}</p>
              </>}
              {post.images.length > 0 && (
                <div className="feed-post-images">
                  {post.images.map((image) => <PrivateImage key={image.id} {...image} alt="Imagen de la publicación" />)}
                </div>
              )}
              <div className="feed-interactions">
                <button
                  className={post.is_reacted ? "feed-action is-active" : "feed-action"}
                  type="button"
                  onClick={() => void toggleReaction(post)}
                  disabled={Boolean(busyPosts[post.id])}
                  aria-pressed={post.is_reacted}
                >
                  {post.is_reacted ? "Te gusta" : "Me gusta"} · {post.reaction_count}
                </button>
                <button
                  className="feed-action"
                  type="button"
                  onClick={() => void toggleComments(post.id)}
                  aria-expanded={Boolean(openComments[post.id])}
                >
                  Comentarios · {post.comment_count}
                </button>
                <ReportControl kind="post" id={post.id} />
                {!post.is_mine && <BlockControl kind="post" id={post.id} onBlocked={onBlocked} />}
              </div>
              {openComments[post.id] && (
                <div className="feed-comments">
                  <div className="feed-comment-list">
                    {(comments[post.id] || []).map((comment) => (
                      <div className="feed-comment" key={comment.id}>
                        <AuthorAvatar author={comment.author} />
                        <div className="feed-comment-content">
                          <CommunityProfileLink
                            kind="comment" contentId={comment.id} label={authorLabel(comment.author)}
                            canOpen={!comment.is_mine}
                          />
                          <p>{comment.body}</p>
                        </div>
                        <div className="comment-actions">
                          <ReportControl kind="comment" id={comment.id} />
                          {!comment.is_mine && <BlockControl kind="comment" id={comment.id} onBlocked={onBlocked} />}
                          {comment.is_mine && (
                            <button type="button" className="feed-delete" onClick={() => void removeComment(post.id, comment.id)}>
                              Eliminar
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                    {comments[post.id]?.length === 0 && <p className="feed-comment-empty">Todavía no hay comentarios.</p>}
                  </div>
                  <form className="feed-comment-form" onSubmit={(event) => void submitComment(event, post.id)}>
                    <label className="sr-only" htmlFor={`comment-${post.id}`}>Escribir un comentario</label>
                    <input
                      id={`comment-${post.id}`}
                      value={commentDrafts[post.id] || ""}
                      onChange={(event) => setCommentDrafts((current) => ({ ...current, [post.id]: event.target.value }))}
                      maxLength={1000}
                      placeholder="Escribí un comentario…"
                      required
                    />
                    <button type="submit" disabled={Boolean(busyPosts[post.id]) || !(commentDrafts[post.id] || "").trim()}>
                      Comentar
                    </button>
                  </form>
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      {nextCursor && eligible && (
        <button className="feed-more-button" type="button" onClick={() => void loadMore()} disabled={loadingMore}>
          {loadingMore ? "Cargando…" : "Ver publicaciones anteriores"}
        </button>
      )}
    </section>
  );
}
