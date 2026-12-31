import assert from "node:assert/strict";
import test from "node:test";
import { identityLabel, visibleIdentity } from "./identity.ts";

const identity = { display_name: "Ana Pérez", username: "ana" };

test("shows the identity selected in profile settings", () => {
  assert.equal(identityLabel({ ...identity, identity_display: "name" }), "Ana Pérez");
  assert.equal(identityLabel({ ...identity, identity_display: "username" }), "@ana");
  assert.equal(identityLabel({ ...identity, identity_display: "both" }), "Ana Pérez · @ana");
});

test("falls back to the remaining identifier when the preferred field is missing", () => {
  assert.deepEqual(visibleIdentity({ display_name: null, username: "ana", identity_display: "name" }),
    { name: null, handle: "@ana" });
  assert.deepEqual(visibleIdentity({ display_name: "Ana Pérez", username: null, identity_display: "username" }),
    { name: "Ana Pérez", handle: null });
});
