export const identityDisplayLabels = {
  name: "Solo nombre",
  username: "Solo @usuario",
  both: "Nombre y @usuario",
} as const;

export type IdentityDisplay = keyof typeof identityDisplayLabels;

export const memberLabels = {
  member: "Miembro",
  young_man: "Hombre joven",
  jas: "JAS",
  mas: "MAS",
} as const;

export type MemberLabel = keyof typeof memberLabels;
export type Mission = { place: string; start: string; end: string };

export const maritalLabels = { married: "Casado/a", single: "Soltero/a", widowed: "Viudo/a", divorced: "Divorciado/a" } as const;
export const activityLabels = { active: "Activo/a", inactive: "Inactivo/a" } as const;

export type Presentation = {
  member_activity: keyof typeof activityLabels | null;
  presentation_age: number | null;
  temple_recommend: boolean | null;
  marital_status: keyof typeof maritalLabels | null;
};

export type CommunityProfile = {
  display_name: string | null;
  username: string | null;
  bio: string | null;
  avatar_url: string | null;
  calling: string | null;
  member_label: MemberLabel;
  mission: Mission | null;
  presentation: Presentation | null;
};

export type Profile = CommunityProfile & {
  identity_display: IdentityDisplay;
  account_created_at: string;
  community_unit: { name: string; kind: "branch" | "ward" | "stake" } | null;
};

export type ProfileUpdate = Partial<Pick<
  Profile, "display_name" | "identity_display" | "bio" | "calling" | "member_label" | "mission" | "presentation"
>> & { username?: string };

export type ProfileTarget = { kind: "post" | "comment" | "friend" | "person"; id: string };
