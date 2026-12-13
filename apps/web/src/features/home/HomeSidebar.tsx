import { useCallback, useState } from "react";
import type { ReactNode } from "react";
import { getMyUnits } from "../community/api";
import { eventCalendarUrl, formatEventTime, getUpcomingEvents } from "../events/api";
import { useUpcomingEvents } from "../events/useUpcomingEvents";
import { getConnectedFriends } from "../friends/api";
import type { ConnectedFriend } from "../friends/api";
import { useVisibleRefresh } from "./useVisibleRefresh";

type ListState<T> = { status: "loading" | "unavailable" } | { status: "ready"; items: T[] };

function useSidebarList<T>(request: (signal: AbortSignal) => Promise<T[]>, interval?: number) {
  const [state, setState] = useState<ListState<T>>({ status: "loading" });
  const refresh = useCallback(async (signal: AbortSignal) => {
    try {
      const items = await request(signal);
      if (!signal.aborted) setState({ status: "ready", items });
    } catch {
      if (!signal.aborted) setState({ status: "unavailable" });
    }
  }, [request]);
  useVisibleRefresh(refresh, interval);
  return state;
}

function SidebarList<T>({ state, empty, error, children }: {
  state: ListState<T>; empty: ReactNode; error: string; children: (items: T[]) => ReactNode;
}) {
  if (state.status === "ready") return state.items.length > 0 ? children(state.items) : <p>{empty}</p>;
  return <p>{state.status === "loading" ? "Cargando…" : error}</p>;
}

function friendName(friend: ConnectedFriend) {
  return friend.display_name || (friend.username ? `@${friend.username}` : "Miembro de nexud");
}

export default function HomeSidebar() {
  const friends = useSidebarList(getConnectedFriends, 30_000);
  const events = useSidebarList(getUpcomingEvents, 60_000);
  const upcoming = useUpcomingEvents(events.status === "ready" ? events.items : undefined);
  const units = useSidebarList(getMyUnits);
  const [expanded, setExpanded] = useState(false);

  return (
    <aside className="home-sidebar" aria-label="Resumen de Inicio">
      <button className="feed-action home-sidebar-toggle" type="button" aria-expanded={expanded}
        aria-controls="home-sidebar-content" onClick={() => setExpanded(!expanded)}>Resumen de Inicio</button>
      <div id="home-sidebar-content" className={`home-sidebar-content${expanded ? " is-expanded" : ""}`}>
        <section aria-labelledby="online-friends-heading">
          <h2 id="online-friends-heading">Amigos conectados</h2>
          <SidebarList state={friends} empty="No hay amigos conectados ahora." error="No se pudo consultar quién está conectado.">
            {(items) => <ul>{items.map((friend) => (
              <li key={friend.id}><a className="home-sidebar-friend" href={`#perfil/friend/${friend.id}`}>
                <span className="home-online-dot" aria-hidden="true" />
                <span>{friendName(friend)}{friend.display_name && friend.username && <small>@{friend.username}</small>}</span>
              </a></li>
            ))}</ul>}
          </SidebarList>
        </section>
        <section aria-labelledby="upcoming-events-heading">
          <h2 id="upcoming-events-heading">Próximas actividades</h2>
          <SidebarList state={events.status === "ready" ? { ...events, items: upcoming } : events} empty="No hay actividades próximas." error="No se pudieron cargar las actividades.">
            {(items) => <ul>{items.map((event) => (
              <li key={event.id}><a href={eventCalendarUrl(event)}>
                {event.title}<small><time dateTime={event.starts_at}>{formatEventTime(event.starts_at)}</time> · {event.unit_name}</small>
              </a></li>
            ))}</ul>}
          </SidebarList>
        </section>
        <section aria-labelledby="my-communities-heading">
          <h2 id="my-communities-heading">Mis comunidades</h2>
          <SidebarList state={units} empty={<>Todavía no tenés una vinculación aprobada. <a href="#comunidad">Ir a Comunidad</a></>}
            error="No se pudieron cargar tus comunidades.">
            {(items) => <ul>{items.map((unit) => (
              <li key={unit.id}><a href={`#comunidad/unidad/${unit.id}`}>{unit.name}</a></li>
            ))}</ul>}
          </SidebarList>
        </section>
      </div>
    </aside>
  );
}
