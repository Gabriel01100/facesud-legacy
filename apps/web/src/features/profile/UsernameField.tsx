import { useId } from "react";

export default function UsernameField({ value, onChange, disabled }: {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>Nombre de usuario</label>
      <div className="profile-username-field">
        <span aria-hidden="true">@</span>
        <input
          id={id}
          type="text"
          value={value}
          onChange={(event) => onChange(event.target.value.replace(/^@/, ""))}
          minLength={3}
          maxLength={24}
          pattern="[A-Za-z0-9_]{3,24}"
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          placeholder="tu_usuario"
          aria-describedby={`${id}-hint`}
          required
          disabled={disabled}
        />
      </div>
      <p id={`${id}-hint`} className="profile-field-hint">De 3 a 24 caracteres. Usá letras de la A a la Z, números o guiones bajos.</p>
    </>
  );
}
