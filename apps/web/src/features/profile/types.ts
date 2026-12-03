export const memberLabels = {
  member: "Miembro",
  young_man: "Hombre joven",
  jas: "JAS",
  mas: "MAS",
} as const;

export type MemberLabel = keyof typeof memberLabels;
export type Mission = { place: string; start: string; end: string };

export type CommunityProfile = {
  display_name: string | null;
  username: string | null;
  bio: string | null;
  avatar_url: string | null;
  calling: string | null;
  member_label: MemberLabel;
  mission: Mission | null;
};

export type Profile = CommunityProfile & {
  account_created_at: string;
  community_unit: { name: string; kind: "branch" | "ward" | "stake" } | null;
};

export type ProfileUpdate = Partial<Pick<
  CommunityProfile, "display_name" | "username" | "bio" | "calling" | "member_label" | "mission"
>>;

export type ProfileTarget = { kind: "post" | "comment" | "friend"; id: string };
