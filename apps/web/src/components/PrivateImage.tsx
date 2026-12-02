import { useEffect, useRef, useState } from "react";
import { apiUrl, authenticatedFetch } from "../api/client";

export default function PrivateImage({
  url, alt, width, height,
}: { url: string; alt: string; width?: number; height?: number }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [shouldLoad, setShouldLoad] = useState(false);
  const [failed, setFailed] = useState(false);
  const [src, setSrc] = useState("");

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
    let active = true;
    let objectUrl = "";
    void authenticatedFetch(apiUrl(url))
      .then(async (response) => {
        if (!response.ok) throw new Error("No se pudo cargar la imagen.");
        const blob = await response.blob();
        objectUrl = URL.createObjectURL(blob);
        if (active) setSrc(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url, shouldLoad]);

  return (
    <div ref={containerRef} className="feed-image-frame">
      {src
        ? <img className="feed-post-image" src={src} alt={alt} width={width} height={height} />
        : <div className="feed-image-loading" role="status">{failed ? "No se pudo cargar la imagen." : shouldLoad ? "Cargando imagen…" : "Imagen"}</div>}
    </div>
  );
}
