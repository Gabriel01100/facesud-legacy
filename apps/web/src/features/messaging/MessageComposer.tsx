import { useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import NavIcon from "../../components/NavIcon";
import VoiceNoteComposer from "./VoiceNoteComposer";

const emojiChoices = [
  ["😀", "Sonrisa"], ["😊", "Feliz"], ["😂", "Risa con lágrimas"], ["🥹", "Emoción"],
  ["😉", "Guiño"], ["😍", "Ojos de corazón"], ["🤔", "Pensativo"], ["😢", "Triste"],
  ["👋", "Saludo"], ["👍", "Pulgar arriba"], ["🙌", "Manos arriba"], ["👏", "Aplausos"],
  ["🙏", "Manos juntas"], ["🤝", "Apretón de manos"], ["💪", "Fuerza"], ["🫶", "Corazón con las manos"],
  ["❤️", "Corazón rojo"], ["💙", "Corazón azul"], ["🎉", "Celebración"], ["✨", "Destellos"],
  ["🌟", "Estrella brillante"], ["🔥", "Fuego"], ["📖", "Libro abierto"], ["🌻", "Girasol"],
] as const;
const maxMessageLength = 2000;

export default function MessageComposer({ draft, busy, onChange, onSubmit, onSendVoice }: {
  draft: string;
  busy: boolean;
  onChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onSendVoice: (audio: Blob) => Promise<boolean>;
}) {
  const inputId = useId();
  const pickerTitleId = useId();
  const input = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLDialogElement>(null);
  const selection = useRef({ start: 0, end: 0 });
  const [space, setSpace] = useState(maxMessageLength);

  function openPicker() {
    const field = input.current;
    if (!field) return;
    const start = field.selectionStart ?? draft.length;
    const end = field.selectionEnd ?? start;
    selection.current = { start, end };
    setSpace(maxMessageLength - draft.length + end - start);
    picker.current?.showModal();
  }

  function insertEmoji(emoji: string) {
    const field = input.current;
    if (!field || emoji.length > space) return;
    const { start, end } = selection.current;
    field.setRangeText(emoji, start, end, "end");
    onChange(field.value);
    picker.current?.close();
    field.focus({ preventScroll: true });
  }

  return (
    <>
      <form className="feed-comment-form conversation-composer" onSubmit={onSubmit}>
        <label className="sr-only" htmlFor={inputId}>Escribí un mensaje</label>
        <input ref={input} id={inputId} placeholder="Escribí un mensaje…" value={draft}
          onChange={(event) => onChange(event.target.value)} maxLength={maxMessageLength} required />
        <button className="conversation-emoji-trigger" type="button" aria-label="Agregar emoji"
          title="Agregar emoji" aria-haspopup="dialog" disabled={busy} onClick={openPicker}>
          <NavIcon name="emoji" />
        </button>
        <VoiceNoteComposer busy={busy} onSend={onSendVoice} />
        <button type="submit" disabled={busy || !draft.trim()}>Enviar</button>
      </form>
      <dialog ref={picker} className="conversation-emoji-picker" aria-labelledby={pickerTitleId}>
        <div className="conversation-emoji-heading">
          <h2 id={pickerTitleId}>Emojis</h2>
          <button className="feed-action" type="button" aria-label="Cerrar emojis" onClick={() => picker.current?.close()}>
            <NavIcon name="cerrar" />
          </button>
        </div>
        {space < 2 && <p>Seleccioná o borrá texto para hacer espacio para un emoji.</p>}
        <div className="conversation-emoji-grid">
          {emojiChoices.map(([emoji, label]) => (
            <button key={emoji} className="feed-action" type="button" aria-label={label} title={label}
              disabled={emoji.length > space} onClick={() => insertEmoji(emoji)}>
              <span aria-hidden="true">{emoji}</span>
            </button>
          ))}
        </div>
      </dialog>
    </>
  );
}
