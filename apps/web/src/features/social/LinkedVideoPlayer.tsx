import { useEffect, useState } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import NavIcon from "../../components/NavIcon";
import { useNearViewport } from "../../components/useNearViewport";
import type { LinkedVideo } from "./videoLinks";

export default function LinkedVideoPlayer({ video }: { video: LinkedVideo }) {
  const { ref, nearViewport } = useNearViewport();
  const [gospelSource, setGospelSource] = useState("");
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!nearViewport || video.kind !== "gospel") return;
    const controller = new AbortController();
    const query = new URLSearchParams({ url: video.original });

    async function resolve() {
      try {
        const response = await authenticatedFetch(apiUrl(`/api/v1/social/video-links/gospel?${query}`), { signal: controller.signal });
        if (!response.ok) throw new Error();
        const data = await response.json() as { src: string };
        if (!controller.signal.aborted) setGospelSource(data.src);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }

    void resolve();
    return () => controller.abort();
  }, [nearViewport, video.kind, video.original]);

  const source = video.kind === "gospel" ? gospelSource : video.source;
  const label = `Video de ${video.provider}`;

  return <div ref={ref} className="linked-video">
    {error ? (
      <p className="feedback error" role="status">No se pudo reproducir el video acá. Podés abrir el enlace original.</p>
    ) : !nearViewport || !source ? (
      <div className="linked-video-screen linked-video-placeholder" role={nearViewport ? "status" : undefined}
        aria-hidden={!nearViewport || undefined}>
        {nearViewport ? "Cargando vista previa…" : null}
      </div>
    ) : video.kind === "iframe" ? (
      <iframe className="linked-video-screen" src={source} title={label}
        sandbox="allow-scripts allow-same-origin allow-presentation"
        allow="autoplay 'none'; fullscreen; encrypted-media; picture-in-picture" allowFullScreen
        referrerPolicy="strict-origin-when-cross-origin" />
    ) : (
      // Ask the browser for a frame while keeping the player paused.
      <video className="linked-video-screen" src={source.includes("#") ? source : `${source}#t=0.001`}
        controls playsInline preload="metadata" aria-label={label} onError={() => setError(true)} />
    )}
    <a className="linked-video-original" href={video.original} target="_blank" rel="noopener noreferrer">Abrir video original <NavIcon name="abrir-pestana" /></a>
  </div>;
}
