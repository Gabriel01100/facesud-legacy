import type { IdentityDisplay } from "./types";

type Identity = {
  display_name: string | null;
  username: string | null;
  identity_display?: IdentityDisplay;
};

export function visibleIdentity({ display_name, username, identity_display }: Identity) {
  return {
    name: identity_display === "username" && username ? null : display_name,
    handle: username && !(identity_display === "name" && display_name) ? `@${username}` : null,
  };
}

export function identityLabel(identity: Identity) {
  const { name, handle } = visibleIdentity(identity);
  return [name, handle].filter(Boolean).join(" · ");
}
