import { useEffect, useRef, useState } from "react";
import { apiUrl, authenticatedFetch } from "../api/client";
import PhotoViewer from "./PhotoViewer";

type PrivateImageProps = { url: string; alt: string; width?: number; height?: number; zoomable?: boolean };

export default function PrivateImage(props: PrivateImageProps) {
  return <PrivateImageContent key={props.url} {...props} />;
}

function PrivateImageContent({ url, alt, width, height, zoomable }: PrivateImageProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const [shouldLoad, setShouldLoad] = useState(false);
  const [failed, setFailed] = useState(false);
  const [src, setSrc] = useState("");
  const [viewerOpen, setViewerOpen] = useState(false);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    if (typeof IntersectionObserver === "undefined") {
      setShouldLoad(true);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setShouldLoad(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!shouldLoad) return;
    const request = new AbortController();
    let objectUrl = "";
    void authenticatedFetch(apiUrl(url), { signal: request.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("No se pudo cargar la imagen.");
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        if (!request.signal.aborted) setSrc(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (!request.signal.aborted) setFailed(true);
      });
    return () => {
      request.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url, shouldLoad]);

  const picture = <img className="feed-post-image" src={src || undefined} alt={alt} width={width} height={height}
    onError={() => { setFailed(true); setViewerOpen(false); }} />;

  return (
    <div ref={containerRef} className="feed-image-frame">
      {src && !failed
        ? zoomable ? <button ref={trigger} className="photo-viewer-trigger" type="button" aria-haspopup="dialog"
            aria-label={alt ? `Ampliar ${alt.toLocaleLowerCase("es")}` : "Ampliar foto"} title="Ampliar foto"
            onClick={() => setViewerOpen(true)}>{picture}</button> : picture
        : <div className="feed-image-loading" role="status">{failed ? "No se pudo cargar la imagen." : shouldLoad ? "Cargando imagen…" : "Imagen"}</div>}
      {viewerOpen && <PhotoViewer src={src} alt={alt || "Foto ampliada"} onClose={() => {
        setViewerOpen(false);
        trigger.current?.focus({ preventScroll: true });
      }} />}
    </div>
  );
}
