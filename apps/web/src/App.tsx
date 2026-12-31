import "./features/identity/templeAuth.css";
import ReadingWorkspace from "./features/reading/ReadingWorkspace";
import QuickNote from "./features/study/QuickNote";
import StudyWorkspace from "./features/study/StudyWorkspace";
import { StudyReminderBanner } from "./features/study/StudyReminders";
import SpiritualWorkspace from "./features/spiritual/SpiritualWorkspace";
import HomeSidebar from "./features/home/HomeSidebar";
import { useVisibleRefresh } from "./features/home/useVisibleRefresh";
import { reportPresence } from "./features/friends/api";
import EventReminders from "./features/events/EventReminders";
import NavIcon from "./components/NavIcon";
import PeopleSearch from "./features/profile/PeopleSearch";
import ProfileView from "./features/profile/ProfileView";
import type { ProfileTarget } from "./features/profile/types";
import { birthDateLimit } from "./features/accountAge";
import ConversationRoute, { conversationPath } from "./features/messaging/ConversationRoute";
import MessageRequests from "./features/messaging/MessageRequests";
import SecurityWorkspace from "./features/security/SecurityWorkspace";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { FormEvent, MouseEvent } from "react";
import { authenticatedFetch, getApiHealth, setCsrfToken, setUnauthorizedHandler } from "./api/client";
import ProfileEditor from "./features/profile/ProfileEditor";
import AccountIdentity from "./features/profile/AccountIdentity";
import DisplayNameField from "./features/profile/DisplayNameField";
import UsernameField from "./features/profile/UsernameField";
import UsernameSetup from "./features/profile/UsernameSetup";
import CommunityWorkspace from "./features/community/CommunityWorkspace";
import CommunityFeed from "./features/social/CommunityFeed";
import Friendships from "./features/friends/Friendships";
import NotificationInbox from "./features/notifications/NotificationInbox";
import { useNotificationVisit } from "./features/notifications/useNotificationVisit";
import { useWorkspaceActivity } from "./features/notifications/useWorkspaceActivity";
import "./features/notifications/activity.css";

type ApiState = "loading" | "connected" | "error";
type SessionCheck = "checking" | "ready" | "unavailable";
type AuthMode = "login" | "register" | "verify" | "reset-request" | "reset-confirm";
type Account = { id: string; email: string; username: string | null };

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const AUTH_URL = `${API_BASE_URL}/api/v1/auth`;
const NAVIGATION_COMPACT_SCROLL = 160;
const AdminWorkspace = lazy(() => import("./features/admin/AdminWorkspace"));

const workspaceViews = [
  { id: "inicio", name: "Inicio" },
  { id: "mensajes", name: "Mensajes" },
  { id: "comunidad", name: "Comunidad" },
  { id: "personas", name: "Buscar personas" },
  { id: "espiritualidad", name: "Espiritualidad" },
  { id: "mi-estudio", name: "Mi estudio" },
  { id: "mi-perfil", name: "Mi perfil" },
  { id: "configuracion", name: "Configuración" },
  { id: "seguridad", name: "Seguridad" },
] as const;

function currentWorkspaceView() {
  const id = window.location.hash.slice(1);
  if (id === "interno" || id.startsWith("interno/")) return { id: "interno" as const, name: "Panel interno", path: id.slice(8) };
  if (id === "amistades") return { id, name: "Amistades" } as const;
  if (id === "notificaciones") return { id, name: "Notificaciones" } as const;
  if (id === "mi-estudio/lectura" || id.startsWith("mi-estudio/lectura/")) {
    return { id: "mi-estudio" as const, name: "Planes de lectura", readingPath: id.slice(19) };
  }
  if (id.startsWith("mi-estudio/")) return { id: "mi-estudio" as const, name: "Mi estudio", studyPath: id.slice(11) };
  const publicCollection = /^espiritualidad\/coleccion-publica\/([0-9a-f-]{36})$/i.exec(id);
  if (id === "espiritualidad/colecciones-publicas" || publicCollection) {
    return { id: "espiritualidad" as const, name: "Espiritualidad", publicCollections: { id: publicCollection?.[1] } };
  }
  const collection = /^espiritualidad\/coleccion\/([0-9a-f-]{36})$/i.exec(id);
  if (collection) return { id: "espiritualidad" as const, name: "Espiritualidad", collectionId: collection[1] };
  const publication = /^inicio\/publicacion\/([0-9a-f-]{36})$/i.exec(id);
  if (publication) return { id: "inicio" as const, name: "Inicio", postId: publication[1] };
  const membership = /^comunidad\/vinculaciones(?:\/([0-9a-f-]{36}))?$/i.exec(id);
  if (membership) return { id: "comunidad" as const, name: "Comunidad", membershipUnit: membership[1] };
  if (id === "comunidad/administracion") return { id: "comunidad" as const, name: "Comunidad", showAdministration: true };
  const activity = /^comunidad\/(actividades|eventos|unidad)\/([0-9a-f-]{36})(?:\/([0-9a-f-]{36}))?$/i.exec(id);
  if (activity) return {
    id: "comunidad" as const, name: "Comunidad", activityUnit: activity[2],
    activitySector: activity[3], showEvents: activity[1].toLowerCase() !== "unidad",
  };
  const conversation = /^mensajes\/conversacion\/([0-9a-f-]{36})$/i.exec(id);
  if (conversation) return { id: "mensajes" as const, name: "Mensajes", conversationId: conversation[1] };
  if (id === "mensajes/solicitudes") return { id: "mensajes" as const, name: "Mensajes", incomingRequests: true };
  const details = /^perfil\/(post|comment|friend|person)\/([0-9a-f-]{36})$/i.exec(id);
  if (details) {
    return { id: "perfil" as const, name: "Perfil", target: { kind: details[1] as ProfileTarget["kind"], id: details[2] } };
  }
  return workspaceViews.find((view) => view.id === id) ?? workspaceViews[0];
}

function reloadHome(href: string) {
  if (window.location.href !== href) window.history.pushState(null, "", href);
  window.scrollTo({ top: 0, behavior: "instant" });
  window.location.reload();
}

export default function App() {
  const [view, setView] = useState(currentWorkspaceView);
  const [compactChat, setCompactChat] = useState<{ id: string; accountId: string }>();
  const [homeRevision, setHomeRevision] = useState(0);
  const [navigationCompact, setNavigationCompact] = useState(() => window.scrollY >= NAVIGATION_COMPACT_SCROLL);
  const [reminderRevision, setReminderRevision] = useState(0);
  const [notesRevision, setNotesRevision] = useState(0);
  const [studyReminderRevision, setStudyReminderRevision] = useState(0);

  useEffect(() => {
    const updateView = () => {
      const next = currentWorkspaceView();
      setView(next);
      if ("conversationId" in next || next.id === "interno") setCompactChat(undefined);
      window.scrollTo({ top: 0 });
      setNavigationCompact(false);
    };
    const updateNavigation = () => {
      if (window.scrollY >= NAVIGATION_COMPACT_SCROLL) setNavigationCompact(true);
      else if (window.scrollY <= 0) setNavigationCompact(false);
    };
    window.addEventListener("hashchange", updateView);
    window.addEventListener("scroll", updateNavigation, { passive: true });
    updateNavigation();
    return () => {
      window.removeEventListener("hashchange", updateView);
      window.removeEventListener("scroll", updateNavigation);
    };
  }, []);

  const [apiState, setApiState] = useState<ApiState>("loading");
  const [mode, setMode] = useState<AuthMode>(() => {
    const path = window.location.pathname;
    if (path === "/invite") return "register";
    if (path.endsWith("/reset-password")) return "reset-confirm";
    if (path.endsWith("/verify-email") || new URLSearchParams(window.location.search).has("token")) return "verify";
    return "login";
  });
  const [account, setAccount] = useState<Account | null>(null);
  const { activity, refresh: refreshActivity } = useWorkspaceActivity(account?.username ? account.id : undefined);
  const { rememberNotices, finishVisit } = useNotificationVisit(account?.id, view.id === "notificaciones", refreshActivity);
  const [sessionCheck, setSessionCheck] = useState<SessionCheck>(() => mode === "login" ? "checking" : "ready");
  const accountRef = useRef<Account | null>(null);
  accountRef.current = account;
  const [email, setEmail] = useState("");
  const [loginIdentifier, setLoginIdentifier] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [verificationToken, setVerificationToken] = useState(
    new URLSearchParams(window.location.search).get("token") ?? "",
  );
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!accountRef.current) return;
      accountRef.current = null;
      setCompactChat(undefined);
      setAccount(null);
      setCsrfToken(null);
      setPassword("");
      setError("");
      setNotice("Tu sesión venció. Iniciá sesión nuevamente para continuar.");
      setMode("login");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("token")) {
      window.history.replaceState({}, "", window.location.pathname + window.location.hash);
    }
    let active = true;
    void getApiHealth().then(() => {
      if (active) setApiState("connected");
    }).catch(() => {
      if (active) setApiState("error");
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (sessionCheck !== "checking") return;
    const request = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => request.abort(), 60_000);
    void (async () => {
      try {
        const response = await authenticatedFetch(`${AUTH_URL}/me`, { signal: request.signal });
        if (!response.ok && response.status !== 401) throw new Error("No se pudo comprobar la sesión.");
        if (response.ok) {
          const currentAccount = (await response.json()) as Account;
          if (active) setAccount(currentAccount);
        }
        if (active) setSessionCheck("ready");
      } catch {
        if (active) setSessionCheck("unavailable");
      } finally {
        window.clearTimeout(timeout);
      }
    })();
    return () => {
      active = false;
      request.abort();
      window.clearTimeout(timeout);
    };
  }, [sessionCheck]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setNotice("");

    try {
      if (mode === "login") {
        const response = await fetch(`${AUTH_URL}/login`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ identifier: loginIdentifier.trim(), password }),
        });
        if (!response.ok) {
          throw new Error(response.status === 429
            ? "Demasiados intentos. Esperá unos minutos y volvé a probar."
            : response.status === 401
              ? "El correo, el usuario o la contraseña no son correctos, o la cuenta todavía no está activa."
              : "No se pudo iniciar sesión. Intentá nuevamente.");
        }
        const result = (await response.json()) as Account & { csrf_token: string };
        setCsrfToken(result.csrf_token);
        window.scrollTo({ top: 0 });
        setAccount({ id: result.id, email: result.email, username: result.username });
        setPassword("");
        setNotice("");
      } else if (mode === "register") {
        const invitation = window.location.pathname === "/invite" ? window.location.hash.slice(1) : "";
        if (window.location.pathname === "/invite" && !invitation) {
          throw new Error("El enlace de invitación está incompleto. Pedí un enlace nuevo.");
        }
        const response = await fetch(`${AUTH_URL}/register`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ email, username, display_name: displayName.trim() || undefined, password, birth_date: birthDate, invitation_token: invitation || undefined }),
        });
        if (!response.ok) {
          const body = await response.json().catch(() => null) as { detail?: unknown } | null;
          if ([400, 409, 422, 503].includes(response.status) && typeof body?.detail === "string") throw new Error(body.detail);
          throw new Error(response.status === 429
            ? "Se alcanzó el límite de registros desde esta conexión. Probá más tarde."
            : response.status === 503
              ? "El envío de correos todavía no está configurado."
              : "No se pudo completar el registro. Revisá los datos e intentá nuevamente.");
        }
        const result = (await response.json()) as { message: string };
        setNotice(result.message);
        window.history.replaceState({}, "", "/verify-email");
        setMode("verify");
        setBirthDate("");
        setUsername("");
        setDisplayName("");
        setPassword("");
      } else if (mode === "verify") {
        const response = await fetch(`${AUTH_URL}/email-verification/verify`, {
          method: "POST", credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ token: verificationToken }),
        });
        if (!response.ok) throw new Error("El enlace no es válido, venció o ya fue utilizado.");
        const result = (await response.json()) as { message: string };
        setNotice(result.message);
        setMode("login");
        setVerificationToken("");
        window.history.replaceState({}, "", "/");
      } else if (mode === "reset-request") {
        const response = await fetch(`${AUTH_URL}/password-reset/request`, {
          method: "POST", credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ email }),
        });
        if (!response.ok) throw new Error(response.status === 429 ? "Demasiadas solicitudes. Probá más tarde." : "No se pudo procesar la solicitud.");
        const result = (await response.json()) as { message: string };
        setNotice(result.message);
      } else {
        const response = await fetch(`${AUTH_URL}/password-reset/confirm`, {
          method: "POST", credentials: "include",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ token: verificationToken, new_password: password }),
        });
        if (!response.ok) throw new Error(response.status === 429 ? "Demasiados intentos. Probá más tarde." : "El enlace no es válido, venció o ya fue utilizado.");
        const result = (await response.json()) as { message: string };
        setNotice(result.message);
        setMode("login");
        setPassword("");
        setVerificationToken("");
        window.history.replaceState({}, "", "/");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ocurrió un error inesperado.");
    } finally {
      setLoading(false);
    }
  }

  async function resendVerification() {
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${AUTH_URL}/email-verification/resend`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email }),
      });
      if (!response.ok) {
        throw new Error(response.status === 429
          ? "Se alcanzó el límite de reenvíos. Probá más tarde."
          : "No se pudo solicitar el reenvío.");
      }
      const result = (await response.json()) as { message: string };
      setNotice(result.message);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ocurrió un error inesperado.");
    } finally {
      setLoading(false);
    }
  }

  async function logout() {
    setLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch(`${AUTH_URL}/logout`, { method: "POST" });
      if (!response.ok) throw new Error("No se pudo cerrar la sesión.");
      setCsrfToken(null);
      setCompactChat(undefined);
      setAccount(null);
      setMode("login");
      setNotice("Cerraste la sesión correctamente.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo cerrar la sesión.");
    } finally {
      setLoading(false);
    }
  }

  function passwordChanged() {
    setCsrfToken(null);
    setCompactChat(undefined);
    setAccount(null);
    setMode("login");
    setError("");
    setNotice("La contraseña cambió. Iniciá sesión nuevamente.");
  }

  function accountDeleted() {
    setCsrfToken(null);
    setCompactChat(undefined);
    setAccount(null);
    setMode("login");
    setPassword("");
    setEmail("");
    setLoginIdentifier("");
    setError("");
    setNotice("Tu cuenta fue eliminada.");
  }

  function switchMode(next: AuthMode) {
    setMode(next);
    setError("");
    setNotice("");
    setPassword("");
    setVerificationToken("");
    window.history.replaceState({}, "", next === "reset-confirm" ? "/reset-password" : next === "verify" ? "/verify-email" : "/");
  }

  useVisibleRefresh(reportPresence, 30_000, Boolean(account?.username));

  const fullChatId = "conversationId" in view ? view.conversationId : undefined;
  const compactChatId = account && compactChat?.accountId === account.id ? compactChat.id : undefined;
  const chatId = fullChatId ?? compactChatId;

  function openHome(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (!compactChatId) {
      event.preventDefault();
      const href = event.currentTarget.href;
      const from = window.location.href;
      void finishVisit().then(() => {
        if (window.location.href === from) reloadHome(href);
      });
      return;
    }
    setHomeRevision((revision) => revision + 1);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  const registering = mode === "register";
  const showTempleBackground = !account && sessionCheck === "ready" && (mode === "login" || registering);
  const publicRoute = "publicCollections" in view ? view.publicCollections : undefined;
  const collectionId = "collectionId" in view ? view.collectionId : undefined;
  const readingPath = "readingPath" in view ? view.readingPath : undefined;
  const studyPath = "studyPath" in view ? view.studyPath : undefined;
  const journalView = studyPath?.split("/")[0] === "diario";
  const statusText = {
    loading: "Comprobando conexión con el servidor…",
    connected: "Servicio disponible",
    error: "No se pudo conectar con la API",
  }[apiState];

  if (account?.username && view.id === "interno") return (
    <Suspense fallback={<p role="status">Cargando panel…</p>}>
      <AdminWorkspace key={account.id} path={view.path} email={account.email}
        onLogout={() => void logout()} signingOut={loading} sessionError={error} />
    </Suspense>
  );

  return (
    <main className={`page-shell${showTempleBackground ? " temple-auth-page" : ""}${showTempleBackground && registering ? " registration-page" : ""}${account ? " signed-in-shell" : ""}${account?.username ? " workspace-theme" : ""}${account?.username && view.id === "inicio" ? " home-view" : ""}`}>
      <header className="topbar">
        <div className="topbar-content">
          <a className="brand" href={account ? "/#inicio" : "/"} onClick={account ? openHome : undefined} aria-label="nexud, inicio">
            <img src="/nexud-n.svg" alt="" width={38} height={38} />
            <span>nexud</span>
          </a>
          <span className={`service-status ${apiState}`} role="status" aria-live="polite"
            aria-label={account?.username ? statusText : undefined}>
            <i aria-hidden="true" /><span>{statusText}</span>
          </span>
          {account?.username && <nav className="topbar-actions" aria-label="Accesos rápidos">
            <a className="feed-action topbar-action activity-friends" href="#amistades"
              data-pending={activity?.pending_friend_requests || undefined}
              aria-label={activity?.pending_friend_requests ? "Amistades, solicitudes pendientes" : "Amistades"}
              aria-current={view.id === "amistades" ? "page" : undefined}>
              <NavIcon name="amistades" /><span>Amistades</span>
            </a>
            <a className="feed-action topbar-action activity-notifications" href="#notificaciones"
              data-pending={activity?.unread_notifications || undefined}
              aria-label={activity?.unread_notifications ? "Notificaciones, avisos sin leer" : "Notificaciones"}
              aria-current={view.id === "notificaciones" ? "page" : undefined}>
              <NavIcon name="notificaciones" /><span>Notificaciones</span>
            </a>
            <QuickNote key={account.id} onSaved={() => setNotesRevision((value) => value + 1)} />
            <a className="feed-action topbar-action topbar-journal" href="#mi-estudio/diario" aria-label="Mi diario"
              aria-current={journalView ? "page" : undefined}>
              <NavIcon name="mi-estudio" /><span>Mi diario</span>
            </a>
            <AccountIdentity key={account.id} email={account.email} onLogout={() => void logout()} signingOut={loading} />
          </nav>}
        </div>
      </header>

      {account && !account.username && view.id !== "seguridad" ? (
        <UsernameSetup key={account.id}
          onSaved={(saved) => setAccount((current) => current?.id === account.id ? { ...current, username: saved } : current)}
          onLogout={logout} signingOut={loading} sessionError={error} />
      ) : account ? (
        <section className={`workspace-shell${navigationCompact ? " navigation-compact" : ""}`} aria-label="Espacio de nexud">
          <aside className="workspace-sidebar">
            <nav className="workspace-navigation" aria-label="Navegación principal">
              {workspaceViews.map((item) => (
                <a className="workspace-nav-item" key={item.id} href={item.id === "inicio" ? "/#inicio" : `#${item.id}`}
                  onClick={item.id === "inicio" ? openHome : undefined}
                  aria-label={item.id === "mensajes" && activity?.unread_messages ? "Mensajes, mensajes sin leer" : item.name}
                  aria-current={item.id === view.id ? "page" : undefined}>
                  {item.id === "mensajes" ? <span className="activity-message-icon" aria-hidden="true">
                    <NavIcon name="mensajes" />
                    {activity?.unread_messages && <span className="activity-message-dot" />}
                  </span> : <NavIcon name={item.id} />}
                  <span className="workspace-nav-caption" aria-hidden="true">{item.name}</span>
                  <span className="workspace-nav-tooltip" aria-hidden="true">{item.name}</span>
                </a>
              ))}
            </nav>
          </aside>

          <div className={`workspace-main${journalView ? " workspace-main-journal" : ""}`}>
            {view.id !== "amistades" && view.id !== "notificaciones" && <header className="workspace-header">
              <div>
                <h1 className="workspace-title">{view.name}</h1>
              </div>
              {!account.username && <div className="workspace-header-actions">
                <button className="text-button" type="button" onClick={logout} disabled={loading}>Cerrar sesión</button>
              </div>}
            </header>}

            {error && <div className="feedback error" role="alert">{error}</div>}
            <StudyReminderBanner key={`study-reminders-${account.id}`} revision={studyReminderRevision} />
            <EventReminders key={account.id} revision={reminderRevision} />
            {view.id === "amistades" && <Friendships onActivityChanged={refreshActivity} onClose={() => { window.location.hash = "#inicio"; }} />}
            {view.id === "notificaciones" && <NotificationInbox onActivityChanged={refreshActivity} onNoticesLoaded={rememberNotices}
              onClose={() => { window.location.hash = "#inicio"; }} />}
            {view.id === "personas" && <PeopleSearch onActivityChanged={refreshActivity} />}
            {view.id === "mi-perfil" && <ProfileView key="me" />}
            {view.id === "perfil" && <ProfileView key={`${view.target.kind}/${view.target.id}`} target={view.target} />}
            {view.id === "inicio" && ("postId" in view
              ? <CommunityFeed key={view.postId} initialPostId={view.postId} />
              : <div className="home-layout" key={homeRevision}>
                  <HomeSidebar />
                  <div className="home-feed-content"><CommunityFeed /></div>
                </div>)}
            {view.id === "espiritualidad" && <SpiritualWorkspace key={publicRoute?.id ?? (publicRoute ? "public-collections" : collectionId ?? "spiritual")}
              initialCollectionId={collectionId} publicRoute={publicRoute} />}
            {view.id === "mi-estudio" && (readingPath !== undefined
              ? <ReadingWorkspace key={readingPath} path={readingPath}
                  onRemindersChange={() => setStudyReminderRevision((previous) => previous + 1)} />
              : <StudyWorkspace key={studyPath ?? "study"} path={studyPath ?? ""} notesRevision={notesRevision}
                  onRemindersChange={() => setStudyReminderRevision((previous) => previous + 1)} />)}
            {view.id === "comunidad" && <CommunityWorkspace
              key={"activityUnit" in view ? `${view.showEvents}/${view.activityUnit}/${view.activitySector ?? ""}`
                : "membershipUnit" in view ? `community-memberships/${view.membershipUnit ?? ""}`
                : "showAdministration" in view ? "community-administration" : "community"}
              initialUnit={"activityUnit" in view ? view.activityUnit : undefined}
              initialSector={"activitySector" in view ? view.activitySector : undefined}
              showEvents={"showEvents" in view && view.showEvents === true}
              showMemberships={"membershipUnit" in view}
              initialMembershipUnit={"membershipUnit" in view ? view.membershipUnit : undefined}
              showAdministration={"showAdministration" in view && view.showAdministration === true}
              onActivityChanged={refreshActivity}
              onEventPreferencesChange={() => setReminderRevision((revision) => revision + 1)} />}
            {view.id === "mensajes" && !fullChatId &&
              <MessageRequests key={"incomingRequests" in view ? "requests" : "messages"}
                initialSection={"incomingRequests" in view ? "requests" : "conversations"}
                onActivityChanged={refreshActivity}
                onConversationRemoved={(id) => {
                  if (compactChatId === id) setCompactChat(undefined);
                }} />}
            {chatId && <ConversationRoute key={`${account.id}/${chatId}`} id={chatId} compact={!fullChatId} onActivityChanged={refreshActivity}
              onClose={() => {
                setCompactChat(undefined);
                if (fullChatId) window.location.hash = "#mensajes";
              }}
              onToggleLayout={() => {
                if (fullChatId) {
                  setCompactChat({ id: fullChatId, accountId: account.id });
                  window.location.hash = "#mensajes";
                } else {
                  window.location.hash = conversationPath(chatId);
                }
              }} />}
            {view.id === "configuracion" && <ProfileEditor />}
            {view.id === "seguridad" && <SecurityWorkspace email={account.email} onPasswordChanged={passwordChanged} onDeleted={accountDeleted} />}
          </div>
        </section>
      ) : sessionCheck !== "ready" ? (
        <section className="auth-card session-check" aria-label="Estado de la sesión">
          {sessionCheck === "checking"
            ? <p role="status">Comprobando sesión…</p>
            : <>
                <p role="alert">No pudimos comprobar tu sesión. Revisá la conexión y volvé a intentar.</p>
                <button className="feed-action" type="button" onClick={() => setSessionCheck("checking")}>Reintentar</button>
              </>}
        </section>
      ) : (
        <section className="auth-layout">
          <div className="intro-panel">
            <div className="eyebrow">COMUNIDAD · CONEXIÓN · ENCUENTRO</div>
            <h1>Un espacio para <span>conectar</span> y compartir.</h1>
            <p className="intro">Una comunidad digital para acercar personas, compartir experiencias y fortalecer vínculos.</p>
            <div className="intro-note">
              <span className="note-icon">✦</span>
              <p>nexud es un proyecto independiente. No representa ni está integrado oficialmente con ninguna institución religiosa.</p>
            </div>
          </div>

          <section className="auth-card" aria-labelledby="auth-title">
            <>
                <div className="card-heading">
                  {!registering && <div className="eyebrow">{mode === "verify" ? "CONFIRMÁ TU CORREO" : mode.startsWith("reset") ? "RECUPERÁ TU ACCESO" : "BIENVENIDO DE NUEVO"}</div>}
                  <h2 id="auth-title">{mode === "register" ? "Crear cuenta" : mode === "verify" ? "Verificá tu correo" : mode === "reset-request" ? "Recuperar contraseña" : mode === "reset-confirm" ? "Elegí una nueva contraseña" : "Iniciar sesión"}</h2>
                  {!registering && <p>{mode === "verify" ? "Ingresá el código del enlace que recibiste por correo." : mode === "reset-request" ? "Te enviaremos un enlace si existe una cuenta asociada a ese correo." : mode === "reset-confirm" ? "El enlace vence en 30 minutos y solo puede utilizarse una vez." : "Ingresá con tu correo o @usuario y tu contraseña."}</p>}
                </div>

                {mode === "login" && (
                  <div className="mode-switch" role="tablist" aria-label="Tipo de acceso">
                    <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "active" : ""} onClick={() => switchMode("login")}>Ingresar</button>
                    <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "active" : ""} onClick={() => switchMode("register")}>Crear cuenta</button>
                  </div>
                )}

                <form onSubmit={submit}>
                  {mode === "login" && <>
                    <label htmlFor="login-identifier">Correo o nombre de usuario</label>
                    <input id="login-identifier" type="text" autoComplete="username" autoCapitalize="none"
                      autoCorrect="off" spellCheck={false} value={loginIdentifier} maxLength={320}
                      onChange={(event) => setLoginIdentifier(event.target.value)}
                      placeholder="Correo o @usuario" required />
                  </>}
                  {["register", "reset-request"].includes(mode) && (
                    <>
                      <label htmlFor="email">Correo electrónico</label>
                      <input id="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="nombre@correo.com" required />
                    </>
                  )}
                  {registering && <>
                    <UsernameField value={username} onChange={setUsername} disabled={loading} />
                    <div className="registration-details">
                      <div>
                        <DisplayNameField value={displayName} onChange={setDisplayName} disabled={loading} showHint={false} />
                      </div>
                      <div>
                        <label htmlFor="registration-birth-date">Fecha de nacimiento</label>
                        <input id="registration-birth-date" type="date" autoComplete="bday" max={birthDateLimit()}
                          value={birthDate} onChange={(event) => setBirthDate(event.target.value)} required />
                      </div>
                    </div>
                  </>}

                  {["login", "register", "reset-confirm"].includes(mode) && (
                    <>
                      <div className="auth-password-heading">
                        <label htmlFor="password">{mode === "reset-confirm" ? "Nueva contraseña" : "Contraseña"}</label>
                        {mode === "login" && <button type="button" className="text-button" disabled={loading} onClick={() => {
                          if (loginIdentifier.trim().includes("@") && !loginIdentifier.trim().startsWith("@")) {
                            setEmail(loginIdentifier.trim());
                          }
                          switchMode("reset-request");
                        }}>Olvidé mi contraseña</button>}
                        {registering && <p className="password-hint" id="registration-password-hint">Mínimo 12 caracteres.</p>}
                      </div>
                      <input id="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === "login" ? "Tu contraseña" : "Mínimo 12 caracteres"} aria-describedby={registering ? "registration-password-hint" : undefined} minLength={mode === "login" ? 1 : 12} required />
                    </>
                  )}
                  {["verify", "reset-confirm"].includes(mode) && (
                    <div className="field-group">
                      <label htmlFor="verification-token">Código de seguridad</label>
                      <input id="verification-token" type="text" autoComplete="one-time-code" value={verificationToken} onChange={(event) => setVerificationToken(event.target.value)} placeholder="Pegá el código del correo" minLength={32} required />
                      {mode === "verify" && <>
                        <label htmlFor="resend-email">Correo electrónico para reenviar</label>
                        <input id="resend-email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="nombre@correo.com" />
                      </>}
                    </div>
                  )}

                  {error && <div className="feedback error" role="alert">{error}</div>}
                  {notice && <div className="feedback success" role="status">{notice}</div>}
                  <button className="primary-button" type="submit" disabled={loading}>
                    {loading ? "Procesando…" : mode === "register" ? "Crear cuenta" : mode === "verify" ? "Verificar correo" : mode === "reset-request" ? "Enviar enlace" : mode === "reset-confirm" ? "Restablecer contraseña" : "Ingresar"}
                  </button>
                </form>

                {mode !== "login" && <div className="secondary-actions">
                  {mode === "verify" && <button type="button" className="text-button" onClick={resendVerification} disabled={loading || !email}>Reenviar correo de verificación</button>}
                  <button type="button" className="text-button muted" disabled={loading} onClick={() => switchMode("login")}>Volver al inicio de sesión</button>
                </div>}
            </>
          </section>
        </section>
      )}
      <footer>nexud es un proyecto independiente y no representa ni está integrado oficialmente con ninguna institución religiosa.</footer>
    </main>
  );
}
