export type Account = { id: string; email: string; username: string | null };
export type Profile = { display_name: string | null; username: string | null; bio: string | null };
export type Scripture = { book: string; chapter: number; verse_start: number; verse_end: number | null };
export type Post = {
  id: string;
  body: string;
  scripture: Scripture | null;
  created_at: string;
  author: { display_name: string | null; username: string | null };
  images: { id: string }[];
  comment_count: number;
  reaction_count: number;
};
export type FeedCursor = { as_of: string; before_score: number; before: string; before_id: string };
type FeedPage = { items: Post[]; next_cursor: FeedCursor | null };
type SessionStore = { read: () => Promise<string | null>; write: (value: string) => Promise<void>; clear: () => Promise<void> };

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function apiOrigin(input: string, allowHttp: boolean) {
  const url = new URL(input);
  if (
    !(url.protocol === "https:" || (allowHttp && url.protocol === "http:")) ||
    url.pathname !== "/" || url.username || url.password || url.search || url.hash
  ) {
    throw new Error("Configurá la URL base de nexud.");
  }
  return url.origin;
}

function sessionCookie(header: string | null) {
  return header?.match(/(?:^|,\s*)((?:__Host-)?facesud_session=[A-Za-z0-9_-]+)(?=\s*(?:[;,]|$))/)?.[1];
}

export function createMobileApi(origin: string, send: typeof fetch, store: SessionStore) {
  let cookie: string | undefined;
  let csrf: string | undefined;

  async function clear() {
    cookie = undefined;
    csrf = undefined;
    await store.clear();
  }

  async function request(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (cookie) headers.set("Cookie", cookie);
    if (init.method === "POST") headers.set("Origin", origin);

    try {
      return await send(`${origin}/api/v1/${path}`, {
        ...init, headers, credentials: "omit", redirect: "error",
      });
    } catch (error) {
      if (init.signal?.aborted) throw error;
      throw new ApiError(0, "No pudimos conectar con nexud. Revisá tu conexión.");
    }
  }

  async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
    const response = await request(path, { signal });
    if (response.status === 401 && !signal?.aborted) {
      await clear();
      throw new ApiError(401, "Tu sesión venció. Volvé a ingresar.");
    }
    if (!response.ok) throw new ApiError(response.status, "No pudimos cargar esta pantalla.");
    return response.json() as Promise<T>;
  }

  return {
    async restore(signal?: AbortSignal) {
      const saved = await store.read();
      if (!saved || signal?.aborted) return null;
      const [savedOrigin, savedCookie] = saved.split("\n");
      if (savedOrigin !== origin || !savedCookie || sessionCookie(savedCookie) !== savedCookie) {
        await clear();
        return null;
      }
      cookie = savedCookie;
      try {
        return await read<Account>("auth/me", signal);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },

    async signIn(identifier: string, password: string) {
      const response = await request("auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identifier: identifier.trim(), password }),
      });
      if (response.status === 401) throw new ApiError(401, "Revisá tus datos y verificá que tu cuenta esté activa.");
      if (response.status === 429) throw new ApiError(429, "Demasiados intentos. Esperá unos minutos y volvé a probar.");
      if (!response.ok) throw new ApiError(response.status, "No pudimos iniciar sesión. Intentá nuevamente.");

      const issuedCookie = sessionCookie(response.headers.get("set-cookie"));
      if (!issuedCookie) throw new ApiError(0, "El servidor no pudo iniciar una sesión en este dispositivo.");
      const { csrf_token, ...account } = await response.json() as Account & { csrf_token: string };
      await store.write(`${origin}\n${issuedCookie}`);
      cookie = issuedCookie;
      csrf = csrf_token;
      return account;
    },

    async signOut() {
      async function refreshCsrf() {
        const response = await request("auth/csrf", { method: "POST" });
        if (response.status === 401) return false;
        if (!response.ok) throw new ApiError(response.status, "No pudimos cerrar sesión. Volvé a intentar.");
        csrf = (await response.json() as { csrf_token: string }).csrf_token;
        return true;
      }

      function logout() {
        return request("auth/logout", { method: "POST", headers: { "X-CSRF-Token": csrf ?? "" } });
      }

      if (cookie && (csrf || await refreshCsrf())) {
        let response = await logout();
        if (response.status === 403) {
          const failure = await response.json().catch(() => null) as { detail?: string } | null;
          if (failure?.detail === "CSRF validation failed") {
            if (!await refreshCsrf()) {
              await clear();
              return;
            }
            response = await logout();
          }
        }
        if (!response.ok && response.status !== 401) {
          throw new ApiError(response.status, "No pudimos cerrar sesión. Volvé a intentar.");
        }
      }
      await clear();
    },

    feed(cursor?: FeedCursor | null, signal?: AbortSignal) {
      const query = new URLSearchParams({ limit: "15" });
      if (cursor) {
        query.set("as_of", cursor.as_of);
        query.set("before_score", String(cursor.before_score));
        query.set("before", cursor.before);
        query.set("before_id", cursor.before_id);
      }
      return read<FeedPage>(`social/home-feed?${query}`, signal);
    },

    profile(signal?: AbortSignal) {
      return read<Profile>("profile/me", signal);
    },
  };
}

export type MobileApi = ReturnType<typeof createMobileApi>;
