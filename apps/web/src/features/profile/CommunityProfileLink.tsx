export default function CommunityProfileLink({
  kind, contentId, label, isMine,
}: { kind: "post" | "comment"; contentId: string; label: string; isMine: boolean }) {
  return (
    <a className="community-profile-trigger" href={isMine ? "#mi-perfil" : `#perfil/${kind}/${contentId}`} aria-label={`Ver perfil de ${label}`}>
      {label}
    </a>
  );
}
