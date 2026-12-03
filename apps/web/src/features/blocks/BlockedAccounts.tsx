import { useEffect, useState } from "react";
import { listBlocks, unblock } from "./api";
import type { BlockItem } from "./api";

export default function BlockedAccounts({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<BlockItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    void listBlocks(null).then((page) => {
      if (!active) return;
      setItems(page.items);
      setNext(page.next_after);
    }).catch((cause: Error) => {
      if (active) setError(cause.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  async function loadMore() {
    setLoading(true);
    setError("");
    try {
      const page = await listBlocks(next);
      setItems((current) => [...current, ...page.items]);
      setNext(page.next_after);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudieron cargar los bloqueos.");
    } finally {
      setLoading(false);
    }
  }

  async function remove(id: string) {
    setBusy(id);
    setError("");
    setNotice("");
    try {
      await unblock(id);
      setItems((current) => current.filter((item) => item.id !== id));
      setNotice("Bloqueo eliminado.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo eliminar el bloqueo.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="feed-section" aria-labelledby="blocks-title">
      <header className="feed-heading">
        <h2 id="blocks-title">Cuentas bloqueadas</h2>
        <button type="button" className="feed-action" onClick={onClose}>Volver al feed</button>
      </header>
      {notice && <p className="feedback success" role="status">{notice}</p>}
      {error && <p className="feedback error" role="alert">{error}</p>}
      {loading && <p role="status">Cargando bloqueos…</p>}
      {!loading && !error && items.length === 0 && !next && <p>No tenés cuentas bloqueadas.</p>}
      {items.length > 0 && (
        <ul className="blocked-accounts">
          {items.map((item) => (
            <li key={item.id}>
              <strong>{item.display_name || (item.username ? `@${item.username}` : "Miembro de la comunidad")}</strong>
              <button type="button" className="feed-action" disabled={busy !== null} onClick={() => void remove(item.id)}>
                {busy === item.id ? "Desbloqueando…" : "Desbloquear"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {(next || (error && items.length === 0 && !notice)) && (
        <button type="button" className="feed-action" disabled={loading} onClick={() => void loadMore()}>
          {next ? "Ver más bloqueos" : "Reintentar"}
        </button>
      )}
    </section>
  );
}
