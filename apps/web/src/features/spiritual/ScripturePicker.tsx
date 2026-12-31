import { useEffect, useState } from "react";
import { getScriptureBooks, selectScripture } from "./api";
import type { ScriptureBook } from "./api";
import { passageLabel, works } from "./references";
import type { Scripture, Work } from "./references";

type PickerProps = {
  suggestions: Scripture[];
  savedIds: number[];
  onAdd: (scripture: Scripture) => void | Promise<void>;
  onBusyChange: (busy: boolean) => void;
  disabled?: boolean;
};

function CustomScripture({ onSelect, disabled }: {
  onSelect: (getScripture: () => Promise<Scripture>) => Promise<void>;
  disabled: boolean;
}) {
  const [books, setBooks] = useState<ScriptureBook[]>([]);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [work, setWork] = useState<Work | "">("");
  const [code, setCode] = useState("");
  const [chapter, setChapter] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const book = books.find((entry) => entry.code === code);
  const chapterLabel = work === "doctrine_covenants" ? "Sección" : "Capítulo";

  useEffect(() => {
    const controller = new AbortController();
    void getScriptureBooks(controller.signal).then((result) => {
      if (!controller.signal.aborted) setBooks(result);
    }).catch((cause: Error) => {
      if (!controller.signal.aborted) setLoadError(cause.message);
    });
    return () => controller.abort();
  }, [attempt]);

  async function add() {
    await onSelect(async () => {
      const firstVerse = Number(start.trim());
      const lastVerse = end.trim() ? Number(end.trim()) : null;
      if (!/^\d+$/.test(start.trim()) || firstVerse < 1 || firstVerse > 176 ||
        (lastVerse !== null && (!/^\d+$/.test(end.trim()) || lastVerse < firstVerse || lastVerse > 176))) {
        throw new Error("Ingresá un versículo inicial y, si querés un rango, un versículo final igual o mayor.");
      }
      return selectScripture({ book_code: code, chapter: Number(chapter), verse_start: firstVerse, verse_end: lastVerse });
    });
  }

  if (loadError) return <div>
    <p className="feedback error" role="alert">{loadError}</p>
    <button type="button" className="feed-action" onClick={() => { setLoadError(""); setAttempt(attempt + 1); }}>Reintentar libros</button>
  </div>;
  if (!books.length) return <p role="status">Cargando libros…</p>;

  return <div className="scripture-custom-fields">
    <label>Obra
      <select value={work} disabled={disabled} onChange={(event) => {
        const next = event.target.value as Work | "";
        const available = books.filter((entry) => entry.work === next);
        setWork(next);
        setCode(available.length === 1 ? available[0].code : "");
        setChapter("");
      }}>
        <option value="">Seleccioná una obra</option>
        {Object.entries(works).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select>
    </label>
    {work !== "doctrine_covenants" && <label>Libro
      <select value={code} disabled={disabled || !work} onChange={(event) => {
        const value = event.target.value;
        setCode(value);
        setChapter(books.find((entry) => entry.code === value)?.chapters === 1 ? "1" : "");
      }}>
        <option value="">Seleccioná un libro</option>
        {books.filter((entry) => entry.work === work).map((entry) => <option key={entry.code} value={entry.code}>{entry.name}</option>)}
      </select>
    </label>}
    <label>{chapterLabel}
      <select value={chapter} disabled={disabled || !book} onChange={(event) => setChapter(event.target.value)}>
        <option value="">{`Seleccioná ${chapterLabel.toLocaleLowerCase("es")}`}</option>
        {Array.from({ length: book?.chapters ?? 0 }, (_, index) =>
          <option key={index + 1} value={index + 1}>{index + 1}</option>)}
      </select>
    </label>
    <label>Versículo inicial
      <input inputMode="numeric" maxLength={3} value={start} disabled={disabled} onChange={(event) => setStart(event.target.value)} />
    </label>
    <label>Versículo final (opcional)
      <input inputMode="numeric" maxLength={3} value={end} disabled={disabled} onChange={(event) => setEnd(event.target.value)} />
    </label>
    <button type="button" className="feed-action" disabled={disabled || !chapter || !start.trim()}
      onClick={() => void add()}>Agregar referencia</button>
  </div>;
}

export default function ScripturePicker({ suggestions, savedIds, onAdd, onBusyChange, disabled = false }: PickerProps) {
  const [custom, setCustom] = useState(false);
  const [chosen, setChosen] = useState("");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const available = suggestions.filter((item) => !savedIds.includes(item.id));
  const selected = available.find((item) => item.id === Number(chosen));
  const busy = disabled || adding;

  async function add(getScripture: () => Scripture | Promise<Scripture>) {
    if (busy) return;
    setAdding(true);
    onBusyChange(true);
    setError("");
    try {
      const scripture = await getScripture();
      if (savedIds.includes(scripture.id)) throw new Error("Ya agregaste esa referencia.");
      await onAdd(scripture);
      setChosen("");
      setCustom(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo agregar la escritura.");
    } finally {
      setAdding(false);
      onBusyChange(false);
    }
  }

  return <div className="spiritual-picker scripture-picker">
    {available.length > 0 && !custom && <label>Escrituras sugeridas
      <select value={chosen} onChange={(event) => setChosen(event.target.value)} disabled={busy}>
        <option value="">Seleccioná una referencia</option>
        {available.map((item) => <option key={item.id} value={item.id}>{passageLabel(item)}</option>)}
      </select>
    </label>}
    <div className="spiritual-actions">
      {selected && !custom && <button type="button" className="feed-action" disabled={busy}
        onClick={() => void add(() => selected)}>Agregar escritura</button>}
      <button type="button" className="feed-action" aria-expanded={custom} disabled={busy}
        onClick={() => { setCustom(!custom); setError(""); }}>{custom ? "Cerrar selector" : "Elegir otra escritura"}</button>
    </div>
    {custom && <CustomScripture onSelect={add} disabled={busy} />}
    {adding && <p role="status">Agregando escritura…</p>}
    {error && <p className="feedback error" role="alert">{error}</p>}
  </div>;
}
