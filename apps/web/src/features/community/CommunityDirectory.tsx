import { useEffect, useState } from "react";
import { getDirectory, unitLabel } from "./api";
import type { DirectoryMember, Unit } from "./api";

const pageSize = 25;

function MemberList({ unitId }: { unitId: string }) {
  const [page, setPage] = useState(0);
  const [members, setMembers] = useState<DirectoryMember[]>();
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void getDirectory(unitId, page * pageSize, controller.signal).then((result) => {
      if (!controller.signal.aborted) setMembers(result);
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "No se pudo cargar el directorio.");
    });
    return () => controller.abort();
  }, [unitId, page, revision]);

  function changePage(next: number) {
    setMembers(undefined);
    setError("");
    setPage(next);
  }

  if (error) return <>
    <p className="feedback error" role="alert">{error}</p>
    <button className="feed-action" onClick={() => { setError(""); setRevision(revision + 1); }}>Reintentar</button>
  </>;
  if (!members) return <p role="status">Cargando miembros…</p>;
  return <>
    {!members.length && <p className="workspace-panel-copy">No hay miembros para mostrar en esta página.</p>}
    <ul className="management-list">{members.slice(0, pageSize).map((member, index) => <li key={member.username ?? index}>
      <div><strong>{member.display_name ?? (member.username ? `@${member.username}` : "Miembro de la comunidad")}</strong>
        {member.display_name && member.username && <span>@{member.username}</span>}</div>
    </li>)}</ul>
    {(page > 0 || members.length > pageSize) && <div className="spiritual-actions" aria-label="Paginación de miembros">
      <button className="feed-action" disabled={page === 0} onClick={() => changePage(page - 1)}>Anterior</button>
      <button className="feed-action" disabled={members.length <= pageSize} onClick={() => changePage(page + 1)}>Siguiente</button>
    </div>}
  </>;
}

export default function CommunityDirectory({ units, defaultId }: { units: Unit[]; defaultId: string }) {
  const [choice, setChoice] = useState("");
  const unitId = units.some((unit) => unit.id === choice) ? choice : defaultId || units[0]?.id || "";

  return <section className="workspace-panel account-management" aria-labelledby="directory-heading">
    <h2 id="directory-heading">Ver miembros</h2>
    {units.length > 0 ? <>
      <div className="spiritual-picker">
        <label htmlFor="directory-unit">Comunidad del directorio</label>
        <select id="directory-unit" value={unitId} onChange={(event) => setChoice(event.target.value)}>
          {units.map((unit) => <option key={unit.id} value={unit.id}>{unitLabel[unit.unit_type]} · {unit.name}</option>)}
        </select>
      </div>
      {unitId && <MemberList key={unitId} unitId={unitId} />}
    </> : <p className="workspace-panel-copy">No hay comunidades disponibles.</p>}
  </section>;
}
