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
export type OwnPresentation = Presentation & { presentation_visibility: "private" | "friends" };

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
  presentation: OwnPresentation | null;
  account_created_at: string;
  community_unit: { name: string; kind: "branch" | "ward" | "stake" } | null;
};

export type ProfileUpdate = Partial<Pick<
  Profile, "display_name" | "username" | "bio" | "calling" | "member_label" | "mission" | "presentation"
>>;

export type ProfileTarget = { kind: "post" | "comment" | "friend"; id: string };
