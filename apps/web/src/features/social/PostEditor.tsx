import { useId, useState } from "react";
import type { FormEvent } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import NavIcon from "../../components/NavIcon";
import PrivateImage from "../../components/PrivateImage";
import PostVideoPicker from "./PostVideoPicker";
import type { Post } from "./types";

const maxPhotos = 4;
const maxPhotoBytes = 5 * 1024 * 1024;

export default function PostEditor({ post, onSaved }: { post: Post; onSaved: (post: Post) => void }) {
  const fieldId = useId();
  const [draft, setDraft] = useState<string>();
  const [kept, setKept] = useState<string[]>([]);
  const [added, setAdded] = useState<File[]>([]);
  const [video, setVideo] = useState<File | null>(null);
  const [keepVideo, setKeepVideo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(post.updated_at);

  function open() {
    setDraft(post.body);
    setKept(post.images.map((image) => image.id));
    setVersion(post.updated_at);
    setAdded([]);
    setVideo(null);
    setKeepVideo(Boolean(post.video));
    setConflict(false);
    setError("");
    setNotice("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft === undefined || busy || conflict) return;
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.set("version", version);
      data.set("body", draft);
      kept.forEach((id) => data.append("keep_image_ids", id));
      added.forEach((file) => data.append("images", file));
      data.set("keep_video", String(keepVideo));
      if (video) data.set("video", video);
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${post.id}`), { method: "PATCH", body: data });
      if (!response.ok) {
        const result = await response.json().catch(() => null) as { detail?: unknown } | null;
        if (response.status === 409) setConflict(true);
        throw new Error(typeof result?.detail === "string" ? result.detail : "No se pudo guardar la publicación.");
      }
      onSaved(await response.json() as Post);
      setDraft(undefined);
      setNotice("Publicación actualizada.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo guardar la publicación.");
    } finally {
      setBusy(false);
    }
  }

  async function reload() {
    setBusy(true);
    setError("");
    try {
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/posts/${post.id}`));
      if (!response.ok) throw new Error("No se pudo cargar la publicación actual.");
      onSaved(await response.json() as Post);
      setDraft(undefined);
      setConflict(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo cargar la publicación actual.");
    } finally {
      setBusy(false);
    }
  }

  if (draft === undefined) return <>
    <button className="feed-action post-edit-trigger" type="button" onClick={open}>
      <NavIcon name="escribir" /> Editar publicación
    </button>
    {notice && <p className="workspace-panel-copy post-edit-status" role="status">{notice}</p>}
  </>;

  return (
    <form className="profile-form post-editor" onSubmit={submit} aria-label="Editar publicación">
      <label htmlFor={fieldId}>{post.scripture ? "Reflexión" : "Texto de la publicación"}</label>
      <textarea id={fieldId} rows={4} maxLength={2000} value={draft} disabled={busy}
        onChange={(event) => setDraft(event.target.value)} />
      {post.images.length > 0 && <fieldset className="post-edit-existing" disabled={busy}>
        <legend>Fotos actuales</legend>
        {post.images.map((image, index) => <div key={image.id}>
          <PrivateImage url={image.url} alt="" />
          <label><input type="checkbox" checked={kept.includes(image.id)} onChange={(event) => {
            const keep = event.target.checked;
            if (keep && kept.length + added.length >= maxPhotos) {
              setError("Podés conservar o agregar hasta cuatro fotos.");
              return;
            }
            setError("");
            setKept((current) => keep ? [...current, image.id] : current.filter((id) => id !== image.id));
          }} />
          Conservar foto {index + 1}</label>
        </div>)}
      </fieldset>}
      <label htmlFor={`${fieldId}-images`}>Agregar fotos</label>
      <input id={`${fieldId}-images`} type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={busy}
        onChange={(event) => {
          const files = Array.from(event.currentTarget.files ?? []);
          event.currentTarget.value = "";
          if (kept.length + added.length + files.length > maxPhotos || files.some((file) => file.size > maxPhotoBytes)) {
            setError("Podés adjuntar hasta cuatro fotos de 5 MB cada una.");
            return;
          }
          setError("");
          setAdded((current) => [...current, ...files]);
        }} />
      {added.length > 0 && <ul className="post-edit-uploads">{added.map((file, index) => <li key={`${index}-${file.name}`}>
        <span>{file.name}</span>
        <button type="button" className="text-button" disabled={busy} onClick={() => {
          setError("");
          setAdded((current) => current.filter((_, position) => position !== index));
        }}>Quitar</button>
      </li>)}</ul>}
      {post.video && <label><input type="checkbox" checked={keepVideo && !video} disabled={busy || Boolean(video)}
        onChange={(event) => setKeepVideo(event.target.checked)} /> Conservar video actual</label>}
      <PostVideoPicker video={video} onChange={setVideo} onError={setError} disabled={busy} />
      {error && <p className="feedback error" role="alert">{error}</p>}
      <div className="feed-interactions">
        <button type="submit" className="primary-button"
          disabled={busy || conflict || (!draft.trim() && !post.scripture && !kept.length && !added.length && !keepVideo && !video)}>
          {busy ? "Guardando…" : "Guardar cambios"}
        </button>
        <button type="button" className="feed-action" disabled={busy} onClick={() => setDraft(undefined)}>Cancelar</button>
        {conflict && <button type="button" className="feed-action" disabled={busy} onClick={() => void reload()}>
          Cargar versión actual
        </button>}
      </div>
    </form>
  );
}
