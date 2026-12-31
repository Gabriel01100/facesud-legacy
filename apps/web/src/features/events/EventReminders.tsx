import { useEffect, useState } from "react";
import { eventCalendarUrl, formatEventTime, getEventReminders } from "./api";
import type { CommunityEvent } from "./api";
import { useUpcomingEvents } from "./useUpcomingEvents";

export default function EventReminders({ revision }: { revision: number }) {
  const [reminders, setReminders] = useState<CommunityEvent[]>([]);
  const upcoming = useUpcomingEvents(reminders);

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

  if (upcoming.length === 0) return null;
  return (
    <aside className="event-reminders" aria-label="Recordatorios de actividades">
      <h2>Recordatorios de actividades</h2>
      <ul>{upcoming.map((event) => (
        <li key={event.id}>
          <a href={eventCalendarUrl(event)}>{event.title}</a>
          <time dateTime={event.starts_at}>{formatEventTime(event.starts_at)}</time>
        </li>
      ))}</ul>
    </aside>
  );
}
