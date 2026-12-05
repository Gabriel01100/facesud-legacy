import { useEffect, useState } from "react";
import { formatEventTime, getEventReminders } from "./api";
import type { CommunityEvent } from "./api";

export default function EventReminders({ revision }: { revision: number }) {
  const [reminders, setReminders] = useState<CommunityEvent[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    let loading = false;
    async function refresh() {
      if (document.hidden || loading) return;
      loading = true;
      try {
        const events = await getEventReminders(controller.signal);
        if (!controller.signal.aborted) setReminders(events);
      } catch {
        if (!controller.signal.aborted) setReminders([]);
      } finally {
        loading = false;
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [revision]);

  if (reminders.length === 0) return null;
  return (
    <aside className="event-reminders" aria-label="Recordatorios de eventos">
      <h2>Recordatorios de eventos</h2>
      <ul>{reminders.map((event) => (
        <li key={event.id}>
          <a href={`#comunidad/eventos/${event.unit_id}${event.sector_id ? `/${event.sector_id}` : ""}`}>{event.title}</a>
          <time dateTime={event.starts_at}>{formatEventTime(event.starts_at)}</time>
        </li>
      ))}</ul>
    </aside>
  );
}
