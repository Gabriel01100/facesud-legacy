export default function CommunityProfileLink({
  kind, contentId, label, canOpen,
}: { kind: "post" | "comment"; contentId: string; label: string; canOpen: boolean }) {
  if (!canOpen) return <strong>{label}</strong>;
  return (
    <a className="community-profile-trigger" href={`#perfil/${kind}/${contentId}`} aria-label={`Ver perfil de ${label}`}>
      {label}
    </a>
  );
}
