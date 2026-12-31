import { useEffect, useRef, useState } from "react";
import NavIcon from "../../components/NavIcon";

const maxDurationMs = 120_000;
const maxBytes = 4 * 1024 * 1024;
const formats = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

type Capture = {
  recorder?: MediaRecorder;
  stream?: MediaStream;
  clock?: number;
  timeout?: number;
};

function release(capture: Capture) {
  window.clearInterval(capture.clock);
  window.clearTimeout(capture.timeout);
  capture.stream?.getTracks().forEach((track) => track.stop());
}

function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export default function VoiceNoteComposer({ busy, onSend }: {
  busy: boolean;
  onSend: (audio: Blob) => Promise<boolean>;
}) {
  const active = useRef<Capture | null>(null);
  const [phase, setPhase] = useState<"idle" | "permission" | "recording" | "finishing">("idle");
  const [elapsed, setElapsed] = useState(0);
  const [preview, setPreview] = useState<{ audio: Blob; url: string }>();
  const [error, setError] = useState("");

  useEffect(() => () => {
    const capture = active.current;
    active.current = null;
    if (capture) release(capture);
  }, []);

  useEffect(() => {
    if (preview) return () => URL.revokeObjectURL(preview.url);
  }, [preview]);

  function cancel() {
    const capture = active.current;
    active.current = null;
    if (capture) {
      if (capture.recorder?.state === "recording") capture.recorder.stop();
      release(capture);
    }
    setPhase("idle");
    setPreview(undefined);
    setError("");
  }

  function stop() {
    const capture = active.current;
    if (capture?.recorder?.state !== "recording") return;
    setPhase("finishing");
    capture.recorder.stop();
    release(capture);
  }

  async function start() {
    if (busy || active.current) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError("Este navegador no permite grabar audio. Abrí nexud en un navegador compatible mediante HTTPS.");
      return;
    }
    const capture: Capture = {};
    active.current = capture;
    setPhase("permission");
    setError("");
    setElapsed(0);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      capture.stream = stream;
      if (active.current !== capture) {
        release(capture);
        return;
      }
      const mimeType = formats.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      capture.recorder = recorder;
      const chunks: Blob[] = [];
      let size = 0;

      recorder.ondataavailable = ({ data }) => {
        if (active.current !== capture || data.size === 0) return;
        size += data.size;
        if (size > maxBytes) {
          cancel();
          setError("La grabación superó los 4 MB. Probá con una nota más corta.");
        } else {
          chunks.push(data);
        }
      };
      recorder.onstop = () => {
        if (active.current !== capture) return;
        active.current = null;
        release(capture);
        setPhase("idle");
        const audio = new Blob(chunks, { type: recorder.mimeType || chunks[0]?.type });
        if (!audio.size) {
          setError("La grabación quedó vacía. Probá grabar de nuevo.");
          return;
        }
        setPreview({ audio, url: URL.createObjectURL(audio) });
      };
      recorder.onerror = () => {
        if (active.current !== capture) return;
        cancel();
        setError("La grabación se interrumpió. Probá de nuevo.");
      };
      recorder.start(250);
      setPhase("recording");
      const startedAt = performance.now();
      capture.clock = window.setInterval(() => setElapsed(Math.floor((performance.now() - startedAt) / 1000)), 250);
      capture.timeout = window.setTimeout(stop, maxDurationMs);
    } catch (cause) {
      if (active.current !== capture) return;
      cancel();
      const permissionDenied = cause instanceof DOMException && cause.name === "NotAllowedError";
      setError(permissionDenied ? "Habilitá el permiso del micrófono para grabar."
        : "No se pudo acceder al micrófono. Comprobá que esté disponible.");
    }
  }

  async function send() {
    if (!preview || busy) return;
    if (await onSend(preview.audio)) setPreview(undefined);
  }

  if (preview) return <div className="conversation-voice-draft">
    <audio controls preload="metadata" src={preview.url} aria-label="Escuchar grabación antes de enviar" />
    <div className="conversation-voice-actions">
      <button type="button" className="feed-action" disabled={busy} onClick={cancel}>Descartar</button>
      <button type="button" className="feed-action" disabled={busy} onClick={() => void send()}>
        {busy ? "Enviando…" : "Enviar audio"}
      </button>
    </div>
  </div>;

  if (phase !== "idle") return <div className="conversation-voice-draft">
    {phase === "recording" ? <p><span role="status">Grabando audio</span> · <span>{clock(elapsed)}</span></p>
      : <p role="status">{phase === "permission" ? "Solicitando permiso del micrófono…" : "Preparando grabación…"}</p>}
    <div className="conversation-voice-actions">
      <button type="button" className="feed-action" onClick={cancel}>Descartar</button>
      {phase === "recording" && <button type="button" className="feed-action" onClick={stop}>Detener grabación</button>}
    </div>
  </div>;

  return <>
    <button type="button" className="conversation-voice-trigger" aria-label="Grabar audio" title="Grabar audio"
      disabled={busy} onClick={() => void start()}><NavIcon name="microfono" /></button>
    {error && <p className="feedback error conversation-voice-error" role="alert">{error}</p>}
  </>;
}
