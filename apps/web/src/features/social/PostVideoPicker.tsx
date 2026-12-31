import NavIcon from "../../components/NavIcon";

const maxVideoBytes = 20 * 1024 * 1024;

export default function PostVideoPicker({ video, onChange, onError, disabled }: {
  video: File | null;
  onChange: (file: File | null) => void;
  onError: (message: string) => void;
  disabled: boolean;
}) {
  return <div className="post-video-picker">
    <label className="post-image-picker">
      <span className="post-image-picker-action"><NavIcon name="video" /> {video ? "Elegir otro video" : "Elegir video"}</span>
      <small>MP4 o MOV · hasta 20 MB y 2 min</small>
      <input className="sr-only" type="file" accept="video/mp4,video/quicktime,.mp4,.mov" disabled={disabled}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (!file) return;
          if (file.size > maxVideoBytes) {
            onError("El video puede pesar hasta 20 MB.");
            return;
          }
          if (!/\.(mp4|mov)$/i.test(file.name) && !["video/mp4", "video/quicktime"].includes(file.type)) {
            onError("Elegí un video MP4 o MOV.");
            return;
          }
          onError("");
          onChange(file);
        }} />
    </label>
    {video && <div className="post-image-choices">
      <p className="post-image-selection">{video.name}</p>
      <button className="feed-action" type="button" disabled={disabled} onClick={() => {
        onError("");
        onChange(null);
      }}>Quitar video</button>
    </div>}
  </div>;
}
