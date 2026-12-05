import { passageLabel, works } from "./references";
import type { Scripture } from "./references";

export default function ScriptureCitation({ scripture }: { scripture: Scripture }) {
  return (
    <div className="scripture-citation">
      <div>
        <span>{works[scripture.work]}</span>
        <strong>{passageLabel(scripture)}</strong>
      </div>
      <a href={scripture.official_url} target="_blank" rel="noopener noreferrer">Abrir en Biblioteca del Evangelio</a>
    </div>
  );
}
