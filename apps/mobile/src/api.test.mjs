import assert from "node:assert/strict";
import test from "node:test";
import { apiOrigin, createMobileApi } from "./api.ts";

const origin = "https://nexud.example.org";
const cookie = "__Host-facesud_session=session123";
const account = { id: "account", email: "mobile@example.org", username: "mobile" };

function fixture(responses, saved = null) {
  const calls = [];
  const api = createMobileApi(origin, async (url, init) => {
    calls.push({ url: new URL(url), ...init });
    const response = responses.shift();
    if (!response) throw new Error("Unexpected request");
    return response;
  }, {
    read: async () => saved,
    write: async (value) => { saved = value; },
    clear: async () => { saved = null; },
  });
  return { api, calls, stored: () => saved };
}

test("release requires an HTTPS origin and development can use a local API", () => {
  assert.equal(apiOrigin(origin + "/", false), origin);
  assert.equal(apiOrigin("http://127.0.0.1:8000", true), "http://127.0.0.1:8000");
  for (const input of ["http://example.org", origin + "/api/v1", origin + "#x", "https://user:pass@example.org"]) {
    assert.throws(() => apiOrigin(input, false));
  }
});

test("login uses the configured origin and stores only the session cookie", async () => {
  const { api, calls, stored } = fixture([Response.json({ ...account, csrf_token: "csrf" }, {
    headers: { "Set-Cookie": cookie + "; Path=/; Secure; HttpOnly" },
  })]);

  assert.deepEqual(await api.signIn(" @mobile ", "test-password"), account);
  assert.equal(stored(), origin + "\n" + cookie);
  assert.equal(calls[0].url.href, origin + "/api/v1/auth/login");
  assert.equal(calls[0].headers.get("Origin"), origin);
  assert.equal(calls[0].headers.get("Cookie"), null);
  assert.equal(calls[0].credentials, "omit");
  assert.equal(calls[0].redirect, "error");
  assert.deepEqual(JSON.parse(calls[0].body), { identifier: "@mobile", password: "test-password" });
});

test("restoration uses the cookie on the original API and forwards pagination", async () => {
  const { api, calls } = fixture([
    Response.json(account),
    Response.json({ items: [], next_cursor: null }),
  ], origin + "\n" + cookie);
  assert.deepEqual(await api.restore(), account);
  const cursor = { as_of: "2026-12-22T15:15:00+00:00", before_score: 14, before: "2026-12-22T12:00:00+00:00", before_id: "post" };
  await api.feed(cursor);
  assert.equal(calls[0].url.pathname, "/api/v1/auth/me");
  assert.equal(calls[1].url.pathname, "/api/v1/social/home-feed");
  assert.deepEqual(Object.fromEntries(calls[1].url.searchParams), {
    ...cursor, before_score: String(cursor.before_score), limit: "15",
  });
  assert.equal(calls[1].headers.get("Cookie"), cookie);
});

test("expired sessions and cookies from another API origin are cleared", async () => {
  const expired = fixture([new Response(null, { status: 401 })], origin + "\n" + cookie);
  assert.equal(await expired.api.restore(), null);
  assert.equal(expired.stored(), null);

  const foreign = fixture([], "https://other.example.org\n" + cookie);
  assert.equal(await foreign.api.restore(), null);
  assert.equal(foreign.stored(), null);
  assert.equal(foreign.calls.length, 0);
});

test("logout refreshes rotated CSRF once before clearing the session", async () => {
  const { api, calls, stored } = fixture([
    Response.json(account),
    Response.json({ csrf_token: "old" }),
    Response.json({ detail: "CSRF validation failed" }, { status: 403 }),
    Response.json({ csrf_token: "new" }),
    new Response(null, { status: 204 }),
  ], origin + "\n" + cookie);

  await api.restore();
  await api.signOut();
  assert.deepEqual(calls.map(({ url }) => url.pathname), [
    "/api/v1/auth/me", "/api/v1/auth/csrf", "/api/v1/auth/logout",
    "/api/v1/auth/csrf", "/api/v1/auth/logout",
  ]);
  assert.equal(calls[2].headers.get("X-CSRF-Token"), "old");
  assert.equal(calls[4].headers.get("X-CSRF-Token"), "new");
  assert.equal(stored(), null);
});
