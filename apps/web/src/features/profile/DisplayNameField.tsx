import { useId } from "react";

export default function DisplayNameField({ value, onChange, disabled, showHint = true }: {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  showHint?: boolean;
}) {
  const id = useId();
  return <>
    <label htmlFor={id}>Nombre visible (opcional)</label>
    <input id={id} value={value} onChange={(event) => onChange(event.target.value)}
      minLength={2} maxLength={60} autoComplete="nickname" placeholder="Ej. Ana Pérez"
      disabled={disabled} aria-describedby={showHint ? `${id}-hint` : undefined} />
    {showHint && <p id={`${id}-hint`} className="profile-field-hint">Usá el nombre con el que querés que te encuentren.</p>}
  </>;
}
