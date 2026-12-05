import { publicCollectionUrl } from "./PublicCollections";
import { recordCollection } from "../study/api";
import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { changeCollectionItem, deleteCollection, getCollectionItems, saveCollection } from "./api";
import type { Collection } from "./api";
import { passageLabel } from "./references";
import type { Scripture } from "./references";

type RenderCard = (scripture: Scripture) => ReactNode;

function CollectionForm({ selected, onSaved, onCancel }: {
  selected?: Collection; onSaved: (collection: Collection) => void; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const name = String(fields.get("name")).trim();
    if (!name) { setError("Ingresá un nombre para la colección."); return; }
    setBusy(true);
    setError("");
    try {
      onSaved(await saveCollection({ name, description: String(fields.get("description")).trim(), visibility: fields.get("visibility") === "public" ? "public" : "private" }, selected?.id));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="profile-form spiritual-form" onSubmit={submit}>
      <label htmlFor="collection-name">Nombre</label>
      <input id="collection-name" name="name" defaultValue={selected?.name} required maxLength={80} disabled={busy} />
      <label htmlFor="collection-description">Descripción (opcional)</label>
      <textarea id="collection-description" name="description" defaultValue={selected?.description} maxLength={300} disabled={busy} />
      <label htmlFor="collection-visibility">Visibilidad</label>
      <select id="collection-visibility" name="visibility" defaultValue={selected?.visibility ?? "private"} disabled={busy}>
        <option value="private">Privada · solo vos</option>
        <option value="public">Pública · cuentas de FaceSud</option>
      </select>
      {error && <p role="alert" className="feedback error">{error}</p>}
      <div className="spiritual-actions">
        <button className="primary-button" disabled={busy}>Guardar colección</button>
        <button className="feed-action" type="button" onClick={onCancel} disabled={busy}>Cancelar</button>
      </div>
    </form>
  );
}

function CollectionContents({ collection, references, renderCard, onDelete }: {
  collection: Collection; references: Scripture[]; renderCard: RenderCard; onDelete: () => void;
}) {
  const [items, setItems] = useState<Scripture[]>();
  const [chosenId, setChosenId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void getCollectionItems(collection.id, controller.signal).then((loaded) => {
      if (!controller.signal.aborted) {
        setItems(loaded);
        void recordCollection(collection.id, controller.signal).catch(() => undefined);
      }
    }).catch((cause: Error) => { if (!controller.signal.aborted) setError(cause.message); });
    return () => controller.abort();
  }, [collection.id, retry]);

  async function change(scripture: Scripture, save: boolean) {
    setBusy(true);
    setError("");
    try {
      await changeCollectionItem(collection.id, scripture.id, save);
      setItems((current = []) => save ? [...current, scripture] : current.filter((item) => item.id !== scripture.id));
      if (save) setChosenId("");
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`¿Eliminar la colección «${collection.name}»?`)) return;
    setBusy(true);
    setError("");
    try {
      await deleteCollection(collection.id);
      onDelete();
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const available = references.filter((reference) => !items?.some((item) => item.id === reference.id));
  const chosen = available.find((item) => String(item.id) === chosenId);
  return (
    <div className="collection-contents">
      {collection.visibility === "public" && <div className="spiritual-actions">
        <a className="feed-action" href={publicCollectionUrl(collection.id)}>Abrir vista pública</a>
      </div>}
      {collection.description && <p className="collection-description">{collection.description}</p>}
      {error && <p role="alert" className="feedback error">{error}</p>}
      {items === undefined ? (error ? <button className="feed-action" onClick={() => { setError(""); setRetry(retry + 1); }}>Reintentar</button>
        : <p role="status">Cargando colección…</p>) : (
        <>
          {available.length > 0 && <div className="spiritual-picker">
            <label htmlFor="collection-reference">Añadir una escritura</label>
            <select id="collection-reference" value={chosenId} onChange={(e) => setChosenId(e.target.value)} disabled={busy}>
              <option value="">Seleccioná una referencia</option>
              {available.map((item) => <option key={item.id} value={item.id}>{passageLabel(item)}</option>)}
            </select>
            <button className="feed-action" disabled={busy || !chosen} onClick={() => { if (chosen) void change(chosen, true); }}>Añadir</button>
          </div>}
          {items.length === 0 && <p className="workspace-panel-copy">Esta colección todavía está vacía.</p>}
          <div className="spiritual-list">{items.map((item) => (
            <div className="collection-entry" key={item.id}>
              {renderCard(item)}
              <button className="feed-action" disabled={busy} onClick={() => void change(item, false)}>Quitar de la colección</button>
            </div>
          ))}</div>
        </>
      )}
      <button className="feed-action" onClick={() => void remove()} disabled={busy}>Eliminar colección</button>
    </div>
  );
}

export default function Collections({ collections, references, renderCard, onChange, onRemove, initialCollectionId }: {
  initialCollectionId?: string; collections: Collection[]; references: Scripture[]; renderCard: RenderCard;
  onChange: (item: Collection) => void; onRemove: (id: string) => void;
}) {
  const [selectedId, setSelectedId] = useState(initialCollectionId ?? "");
  const [form, setForm] = useState<"new" | "edit">();
  const selected = collections.find((item) => item.id === selectedId);

  return (
    <>
      <p className="workspace-panel-copy">Elegí si querés mantener cada colección privada o compartirla con otras cuentas de FaceSud.</p>
      <div className="spiritual-actions">
        <button className="feed-action" onClick={() => setForm("new")}>Nueva colección</button>
        {selected && <button className="feed-action" onClick={() => setForm("edit")}>Editar colección</button>}
      </div>
      {form && <CollectionForm key={form === "edit" ? selected?.id : "new"} selected={form === "edit" ? selected : undefined}
        onCancel={() => setForm(undefined)} onSaved={(item) => { onChange(item); setSelectedId(item.id); setForm(undefined); }} />}
      {collections.length === 0 ? <p className="workspace-panel-copy">Todavía no creaste colecciones.</p> :
        <div className="spiritual-picker">
          <label htmlFor="scripture-collection">Elegí una colección</label>
          <select id="scripture-collection" value={selectedId} onChange={(e) => { setSelectedId(e.target.value); setForm(undefined); }}>
            <option value="">Seleccioná una colección</option>
            {collections.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </div>}
      {selectedId && !selected && <p className="workspace-panel-copy">La colección no está disponible.</p>}
      {selected && <CollectionContents key={selected.id} collection={selected} references={references} renderCard={renderCard}
        onDelete={() => { onRemove(selected.id); setSelectedId(""); setForm(undefined); }} />}
    </>
  );
}
