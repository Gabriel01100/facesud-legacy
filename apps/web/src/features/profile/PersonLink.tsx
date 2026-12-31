import PrivateImage from "../../components/PrivateImage";
import type { PersonResult } from "./api";

export default function PersonLink({ person }: { person: PersonResult }) {
  return <a className="people-result" href={`#perfil/person/${person.id}`}>
    {person.avatar_url && <span className="feed-author-mark">
      <PrivateImage url={person.avatar_url} alt="" width={38} height={38} />
    </span>}
    <span>
      <strong>{person.display_name || `@${person.username}`}</strong>
      {person.display_name && person.username && <small>@{person.username}</small>}
    </span>
  </a>;
}
