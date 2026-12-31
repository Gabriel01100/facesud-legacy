import { useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import NavIcon from "../../components/NavIcon";
import PostVideoPicker from "./PostVideoPicker";
import { firstLinkedVideo, splitPostLinks } from "./videoLinks";
import type { Post } from "./types";

export default function PostComposer({ unitId, sectorId, sectorName, onPublished, onDenied }: {
  unitId?: string; sectorId?: string; sectorName?: string; onPublished: (post: Post) => void; onDenied?: () => void;
}) {
  const bodyId = useId();
  const isHome = !unitId;
  const [body, setBody] = useState("");
  const [selectedImages, setSelectedImages] = useState<File[]>([]);
  const [video, setVideo] = useState<File | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const [posting, setPosting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const linked = firstLinkedVideo(splitPostLinks(body));

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPosting(true);
    setError("");
    setNotice("");
    try {
      const draft = { body, unit_id: unitId, sector_id: sectorId, audience: isHome ? "members" : "community" };
      const hasMedia = selectedImages.length > 0 || video !== null;
      const form = new FormData();
      if (hasMedia) {
        form.set("body", body);
        form.set("audience", draft.audience);
        if (unitId) form.set("unit_id", unitId);
        if (sectorId) form.set("sector_id", sectorId);
        for (const image of selectedImages) form.append("images", image);
        if (video) form.set("video", video);
      }
      const response = await authenticatedFetch(apiUrl(video ? "/api/v1/social/posts/with-media" : hasMedia ? "/api/v1/social/posts/with-images" : "/api/v1/social/posts"), {
        method: "POST",
        headers: hasMedia ? undefined : { "Content-Type": "application/json", Accept: "application/json" },
        body: hasMedia ? form : JSON.stringify(draft),
      });
      if (!isHome && response.status === 403) {
        onDenied?.();
        throw new Error("Necesitás una vinculación comunitaria aprobada para publicar.");
      }
      if (!response.ok) {
        const failure = await response.json().catch(() => null) as { detail?: unknown } | null;
        throw new Error(hasMedia && typeof failure?.detail === "string"
          ? failure.detail : "No se pudo publicar. Revisá el contenido e intentá nuevamente.");
      }
      const post = (await response.json()) as Post;
      onPublished(post);
      setBody("");
      setSelectedImages([]);
      setVideo(null);
      if (imageInputRef.current) imageInputRef.current.value = "";
      setNotice(isHome ? "Tu publicación se compartió en Inicio."
        : sectorName ? "Tu publicación se compartió en este sector." : "Tu publicación se compartió con tu unidad.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo publicar.");
    } finally {
      setPosting(false);
    }
  }

  return <>
    <form className="post-composer" onSubmit={publish}>
      <label htmlFor={bodyId}>¿Qué querés compartir?</label>
      <textarea
        id={bodyId}
        value={body}
        onChange={(event) => setBody(event.target.value)}
        maxLength={2000}
        rows={4}
        placeholder={isHome ? "Escribí una publicación para los miembros de nexud…" : "Escribí una publicación para tu comunidad…"}
        disabled={posting}
      />
      {linked && <p className="linked-video-draft" role="status">
        <NavIcon name="video" /> Video de {linked.provider} incluido
      </p>}
      <div className="post-composer-controls">
        <label className="post-image-picker">
          <span className="post-image-picker-action"><NavIcon name="foto" /> Elegir fotos</span>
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
        <PostVideoPicker video={video} onChange={setVideo} onError={setError} disabled={posting} />
        <div className="post-composer-footer">
          <span>{body.length}/2000</span>
          <button className="primary-button" type="submit" disabled={posting || (!body.trim() && selectedImages.length === 0 && !video)}>
            {posting ? "Publicando…" : "Publicar"}
          </button>
        </div>
      </div>
      {selectedImages.length > 0 && (
        <div className="post-image-choices">
          <p className="post-image-selection">{selectedImages.map((file) => file.name).join(" · ")}</p>
          <button className="feed-action" type="button" disabled={posting} onClick={() => {
            setSelectedImages([]);
            if (imageInputRef.current) imageInputRef.current.value = "";
          }}>Quitar fotos</button>
        </div>
      )}
    </form>
    {error && <p className="feedback error" role="alert">{error}</p>}
    {notice && <p className="feedback success" role="status">{notice}</p>}
  </>;
}
