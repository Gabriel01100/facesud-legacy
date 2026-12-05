import { useCallback, useState } from "react";
import { getPublicCollection, getPublicCollections } from "./api";
import ScriptureCitation from "./ScriptureCitation";
import { Pagination, QueryState, useStudyQuery } from "../study/StudyControls";
import { pageSize } from "../study/api";

export const publicCollectionUrl = (id: string) => `#espiritualidad/coleccion-publica/${id}`;

function Detail({ id }: { id: string }) {
  const load = useCallback((signal: AbortSignal) => getPublicCollection(id, signal), [id]);
  const result = useStudyQuery(load);
  return <QueryState result={result}>{(collection) => <>
    <h3>{collection.name}</h3>
    {collection.description && <p className="collection-description">{collection.description}</p>}
    {!collection.references.length && <p className="workspace-panel-copy">Esta colección todavía está vacía.</p>}
    <div className="spiritual-list">{collection.references.map((scripture) => (
      <article className="spiritual-card" key={scripture.id}><ScriptureCitation scripture={scripture} /></article>
    ))}</div>
  </>}</QueryState>;
}

function Catalog() {
  const [offset, setOffset] = useState(0);
  const load = useCallback((signal: AbortSignal) => getPublicCollections(offset, signal), [offset]);
  const result = useStudyQuery(load);
  return <QueryState result={result}>{(collections) => <>
    {!collections.length && <p className="workspace-panel-copy">No hay colecciones públicas en esta página.</p>}
    <ul className="management-list">{collections.slice(0, pageSize).map((collection) => <li key={collection.id}>
      <div>
        <strong>{collection.name}</strong>
        {collection.description && <span className="collection-description">{collection.description}</span>}
      </div>
      <a className="feed-action" href={publicCollectionUrl(collection.id)}>Abrir colección</a>
    </li>)}</ul>
    <Pagination offset={offset} count={collections.length} onChange={setOffset} />
  </>}</QueryState>;
}

export default function PublicCollections({ selected }: { selected?: string }) {
  if (!selected) return <Catalog />;
  return <>
    <a className="feed-action" href="#espiritualidad/colecciones-publicas">Volver a colecciones públicas</a>
    <Detail id={selected} />
  </>;
}
