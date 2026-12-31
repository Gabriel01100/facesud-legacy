import { useState } from "react";
import { apiUrl } from "../api/client";

export default function PrivateVideo({ url, label = "Video de la publicación" }: { url: string; label?: string }) {
  const [failed, setFailed] = useState(false);

  return <div className="post-video-player">
    <video src={apiUrl(url)} controls playsInline preload="none" aria-label={label}
      onError={() => setFailed(true)} />
    {failed && <p role="status" className="feedback error">No se pudo reproducir el video.</p>}
  </div>;
}
