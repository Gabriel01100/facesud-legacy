import { useState } from "react";
import { apiUrl } from "../api/client";
import { useNearViewport } from "./useNearViewport";

export default function PrivateVideo({ url, label = "Video de la publicación" }: { url: string; label?: string }) {
  const { ref, nearViewport } = useNearViewport();
  const [failed, setFailed] = useState(false);

  // The temporal fragment asks for the first frame, including on mobile browsers.
  const source = nearViewport ? `${apiUrl(url)}#t=0.001` : undefined;

  return <div ref={ref} className="post-video-player">
    <video src={source} controls playsInline preload="metadata" aria-label={label}
      onError={() => setFailed(true)} />
    {failed && <p role="status" className="feedback error">No se pudo reproducir el video.</p>}
  </div>;
}
