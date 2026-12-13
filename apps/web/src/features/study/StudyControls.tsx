import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { pageSize } from "./api";

export function useStudyQuery<T>(load: (signal: AbortSignal) => Promise<T>, revision = 0) {
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<{ load: typeof load; refresh: number; revision: number; data?: T; error?: string }>();
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal).then((data) => {
      if (!controller.signal.aborted) setResult({ load, refresh, revision, data });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setResult({ load, refresh, revision, error: message(error) });
    });
    return () => controller.abort();
  }, [load, refresh, revision]);
  const current = result?.load === load && result.refresh === refresh && result.revision === revision ? result : undefined;
  return { data: current?.data, error: current?.error, reload: () => setRefresh((value) => value + 1) };
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : "No se pudo completar la operación.";
}

export function QueryState<T>({ result, children }: {
  result: ReturnType<typeof useStudyQuery<T>>; children: (data: T) => ReactNode;
}) {
  if (result.error) return <div>
    <p className="feedback error" role="alert">{result.error}</p>
    <button className="feed-action" onClick={result.reload}>Reintentar</button>
  </div>;
  if (result.data === undefined) return <p role="status">Cargando…</p>;
  return children(result.data);
}

export function Pagination({ offset, count, onChange }: { offset: number; count: number; onChange: (offset: number) => void }) {
  if (offset === 0 && count <= pageSize) return null;
  return <div className="spiritual-actions" aria-label="Paginación">
    <button className="feed-action" disabled={offset === 0} onClick={() => onChange(offset - pageSize)}>Anterior</button>
    <button className="feed-action" disabled={count <= pageSize} onClick={() => onChange(offset + pageSize)}>Siguiente</button>
  </div>;
}

export function studyDate(value: string) {
  return new Intl.DateTimeFormat("es-AR", { dateStyle: "medium", timeZone: "America/Argentina/Buenos_Aires" })
    .format(new Date(value.length === 10 ? `${value}T12:00:00Z` : value));
}

export function todayInStudyZone() {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Argentina/Buenos_Aires" }).format(new Date());
}
