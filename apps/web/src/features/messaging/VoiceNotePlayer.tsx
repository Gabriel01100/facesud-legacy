import { useEffect, useId, useRef, useState } from "react";
import { apiUrl, authenticatedFetch } from "../../api/client";
import NavIcon from "../../components/NavIcon";

const speeds = [0.75, 1, 1.25, 1.5, 2];

function timestamp(seconds: number) {
  const wholeSeconds = Math.floor(seconds);
  return `${Math.floor(wholeSeconds / 60)}:${String(wholeSeconds % 60).padStart(2, "0")}`;
}

export default function VoiceNotePlayer({ url, durationMs, label }: {
  url: string;
  durationMs: number;
  label: string;
}) {
  const optionsId = useId();
  const audio = useRef<HTMLAudioElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const options = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [duration, setDuration] = useState(durationMs / 1000);
  const [showOptions, setShowOptions] = useState(false);
  const [rate, setRate] = useState(1);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (showOptions) options.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [showOptions]);

  async function togglePlayback() {
    const player = audio.current;
    if (!player) return;
    if (!player.paused) {
      player.pause();
      return;
    }
    setError("");
    try {
      if (player.error) player.load();
      await player.play();
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError("No se pudo reproducir el audio.");
    }
  }

  function seek(position: number) {
    if (!audio.current) return;
    audio.current.currentTime = position;
    setElapsed(position);
  }

  async function download() {
    if (downloading) return;
    setDownloading(true);
    setError("");
    try {
      const response = await authenticatedFetch(apiUrl(url));
      if (!response.ok) throw new Error();
      const objectUrl = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = "nota-de-voz.m4a";
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch {
      setError("No se pudo descargar el audio.");
    } finally {
      setDownloading(false);
    }
  }

  const position = Math.min(elapsed, duration);

  return <div className="conversation-voice-player" role="group" aria-label={label}
    onKeyDown={(event) => {
      if (event.key !== "Escape" || !showOptions) return;
      event.stopPropagation();
      setShowOptions(false);
      menuButton.current?.focus();
    }}>
    <audio ref={audio} src={apiUrl(url)} preload="none"
      onDurationChange={(event) => {
        const length = event.currentTarget.duration;
        if (Number.isFinite(length) && length > 0) setDuration(length);
      }}
      onTimeUpdate={(event) => setElapsed(event.currentTarget.currentTime)}
      onPlay={(event) => {
        event.currentTarget.playbackRate = rate;
        setPlaying(true);
      }}
      onPause={() => setPlaying(false)}
      onEnded={() => setPlaying(false)}
      onError={() => {
        setPlaying(false);
        setError("No se pudo reproducir el audio.");
      }} />
    <div className="voice-player-controls">
      <button className="voice-player-play" type="button" onClick={() => void togglePlayback()}
        aria-label={playing ? "Pausar audio" : "Reproducir audio"}>
        <NavIcon name={playing ? "pausa" : "reproducir"} />
      </button>
      <div className="voice-player-timeline">
        <input type="range" min={0} max={duration} step="any" value={position} aria-label="Posición del audio"
          aria-valuetext={`${timestamp(position)} de ${timestamp(duration)}`}
          onChange={(event) => seek(event.currentTarget.valueAsNumber)} />
        <span className="voice-player-time" aria-hidden="true">{timestamp(position)} / {timestamp(duration)}</span>
      </div>
      <button ref={menuButton} className="voice-player-more" type="button" aria-label="Opciones del audio"
        aria-expanded={showOptions} aria-controls={optionsId} onClick={() => setShowOptions((open) => !open)}>
        <NavIcon name="mas-opciones" />
      </button>
    </div>
    <div ref={options} id={optionsId} className="voice-player-options" hidden={!showOptions}>
      <label>Velocidad
        <select value={rate} onChange={(event) => {
          const speed = Number(event.currentTarget.value);
          if (audio.current) {
            audio.current.defaultPlaybackRate = speed;
            audio.current.playbackRate = speed;
          }
          setRate(speed);
        }}>
          {speeds.map((speed) => <option key={speed} value={speed}>{speed.toLocaleString("es-AR")}×</option>)}
        </select>
      </label>
      <label>Volumen
        <input type="range" min={0} max={1} step={0.05} value={volume} aria-valuetext={`${Math.round(volume * 100)}%`}
          onChange={(event) => {
            const level = event.currentTarget.valueAsNumber;
            if (audio.current) audio.current.volume = level;
            setVolume(level);
          }} />
      </label>
      <label className="voice-player-mute">
        <input type="checkbox" checked={muted} onChange={(event) => {
          if (audio.current) audio.current.muted = event.currentTarget.checked;
          setMuted(event.currentTarget.checked);
        }} /> Silenciar
      </label>
      <button className="feed-action" type="button" disabled={downloading} onClick={() => void download()}>
        {downloading ? "Descargando…" : "Descargar audio"}
      </button>
    </div>
    {error && <p className="feedback error" role="alert">{error}</p>}
  </div>;
}
