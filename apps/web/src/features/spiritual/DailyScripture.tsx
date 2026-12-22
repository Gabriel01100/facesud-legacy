import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import NavIcon from "../../components/NavIcon";
import { getDaily } from "./api";
import type { DailyScripture as DailyItem, DailyVerse } from "./api";
import type { Scripture } from "./references";

export default function DailyScripture({ renderCard, showCalendarIcon = false }: {
  renderCard: (item: Scripture, excerpt: DailyVerse | null) => ReactNode;
  showCalendarIcon?: boolean;
}) {
  const [daily, setDaily] = useState<DailyItem>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    async function load() {
      if (document.hidden || pending) return;
      pending = true;
      try {
        const item = await getDaily(controller.signal);
        if (!controller.signal.aborted) { setDaily(item); setError(""); }
      } catch (cause) {
        if (!controller.signal.aborted) setError((cause as Error).message);
      } finally {
        pending = false;
      }
    }
    void load();
    const timer = window.setInterval(load, 60_000);
    document.addEventListener("visibilitychange", load);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [version]);

  if (error) return <><p role="alert" className="feedback error">{error}</p>
    <button className="feed-action" onClick={() => { setError(""); setVersion(version + 1); }}>Reintentar</button></>;
  if (!daily) return <p role="status">Cargando escritura del día…</p>;

  return (
    <>
      <time className="spiritual-day" dateTime={daily.day}>
        {showCalendarIcon && <NavIcon name="calendario" />}
        {new Intl.DateTimeFormat("es-AR", { dateStyle: "long", timeZone: "UTC" }).format(new Date(daily.day))}
      </time>
      {renderCard(daily.scripture, daily.excerpt)}
    </>
  );
}

export function VerseQuotation({ excerpt }: { excerpt: DailyVerse }) {
  return <figure className="daily-verse">
    <blockquote cite={excerpt.source_url}>{excerpt.text}</blockquote>
    <figcaption>{excerpt.edition}</figcaption>
  </figure>;
}
