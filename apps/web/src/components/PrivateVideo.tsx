import { useEffect, useRef, useState } from "react";
import { apiUrl } from "../api/client";

export default function PrivateVideo({ url, label = "Video de la publicación" }: { url: string; label?: string }) {
  const container = useRef<HTMLDivElement>(null);
  const [previewReady, setPreviewReady] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    if (typeof IntersectionObserver === "undefined") {
      setPreviewReady(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      setPreviewReady(true);
      observer.disconnect();
    }, { rootMargin: "200px" });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // The temporal fragment asks for the first frame, including on mobile browsers.
  const source = previewReady ? `${apiUrl(url)}#t=0.001` : undefined;

  return <div ref={container} className="post-video-player">
    <video src={source} controls playsInline preload="metadata" aria-label={label}
      onError={() => setFailed(true)} />
    {failed && <p role="status" className="feedback error">No se pudo reproducir el video.</p>}
  </div>;
}
