import { useEffect, useRef, useState } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import NavIcon from "../../components/NavIcon";
import type { LinkedVideo } from "./videoLinks";

export default function LinkedVideoPlayer({ video }: { video: LinkedVideo }) {
  const [source, setSource] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => () => request.current?.abort(), []);

  async function open() {
    setError(false);
    if (video.kind !== "gospel") {
      setSource(video.source);
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    try {
      const query = new URLSearchParams({ url: video.original });
      const response = await authenticatedFetch(apiUrl(`/api/v1/social/video-links/gospel?${query}`), { signal: controller.signal });
      if (!response.ok) throw new Error();
      const data = await response.json() as { src: string };
      if (!controller.signal.aborted) setSource(data.src);
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return <div className="linked-video">
    {source ? video.kind === "iframe" ? (
      <iframe className="linked-video-screen" src={source} title={`Video de ${video.provider}`}
        sandbox="allow-scripts allow-same-origin allow-presentation"
        allow="autoplay; fullscreen; encrypted-media; picture-in-picture" allowFullScreen
        referrerPolicy="strict-origin-when-cross-origin" />
    ) : (
      <video className="linked-video-screen" src={source} controls playsInline autoPlay aria-label={`Video de ${video.provider}`}
        onError={() => { setSource(""); setError(true); }} />
    ) : (
      <button className="linked-video-cover" type="button" disabled={loading} onClick={() => void open()}>
        <NavIcon name="reproducir" />
        <span>{loading ? "Cargando video…" : `Reproducir video de ${video.provider}`}</span>
      </button>
    )}
    {error && <p className="feedback error" role="status">No se pudo reproducir el video acá. Podés abrir el enlace original.</p>}
    <a className="linked-video-original" href={video.original} target="_blank" rel="noopener noreferrer">Abrir video original <NavIcon name="abrir-pestana" /></a>
  </div>;
}
