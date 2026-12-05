import { useState } from "react";
import type { FormEvent } from "react";
import { unitLabel, updateCommunity } from "./api";
import type { Unit } from "./api";

function UnitForm({ unit, onSaved }: { unit: Unit; onSaved: (unit: Unit) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      onSaved(await updateCommunity(unit.id, {
        name: String(form.get("name")),
        administrative_area: String(form.get("area")) || null,
        locality: String(form.get("locality")) || null,
      }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo actualizar la comunidad.");
    } finally {
      setBusy(false);
    }
  }

  return <form className="profile-form" onSubmit={submit}>
    <label htmlFor="edit-unit-name">Nombre</label>
    <input id="edit-unit-name" name="name" defaultValue={unit.name} minLength={2} maxLength={120} disabled={busy} required />
    <label htmlFor="edit-unit-area">Provincia / área administrativa</label>
    <input id="edit-unit-area" name="area" defaultValue={unit.administrative_area ?? ""} maxLength={120} disabled={busy} />
    <label htmlFor="edit-unit-locality">Localidad</label>
    <input id="edit-unit-locality" name="locality" defaultValue={unit.locality ?? ""} maxLength={120} disabled={busy} />
    {error && <p className="feedback error" role="alert">{error}</p>}
    <button className="primary-button" disabled={busy}>{busy ? "Guardando…" : "Guardar cambios de la comunidad"}</button>
  </form>;
}

export default function UnitEditor({ units, onSaved }: { units: Unit[]; onSaved: (unit: Unit) => void }) {
  const [id, setId] = useState("");
  const [notice, setNotice] = useState("");
  const unit = units.find((item) => item.id === id);
  return <section className="community-unit-admin" aria-labelledby="edit-unit-title">
    <h3 id="edit-unit-title">Editar comunidad</h3>
    <div className="spiritual-picker">
      <label htmlFor="edit-unit-select">Comunidad para editar</label>
      <select id="edit-unit-select" value={id} onChange={(event) => { setId(event.target.value); setNotice(""); }}>
        <option value="">Seleccioná una comunidad</option>
        {units.map((item) => <option key={item.id} value={item.id}>{unitLabel[item.unit_type]} · {item.name}</option>)}
      </select>
    </div>
    {unit && <UnitForm key={unit.id} unit={unit} onSaved={(saved) => { onSaved(saved); setNotice("Comunidad actualizada."); }} />}
    {notice && <p className="feedback success" role="status">{notice}</p>}
  </section>;
}
