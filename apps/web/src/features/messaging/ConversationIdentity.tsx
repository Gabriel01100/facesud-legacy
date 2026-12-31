import PrivateImage from "../../components/PrivateImage";
import type { MessageRequest } from "./api";

export function conversationName({ display_name, username }: MessageRequest) {
  return display_name || (username ? `@${username}` : "Miembro de la comunidad");
}

export default function ConversationIdentity({ request, headingId }: { request: MessageRequest; headingId?: string }) {
  const name = conversationName(request);
  return (
    <div className="conversation-identity">
      <div className="conversation-avatar" aria-hidden="true">
        {(request.display_name || request.username || "M").charAt(0).toUpperCase()}
        {request.avatar_url && <PrivateImage url={request.avatar_url} alt="" width={42} height={42} />}
      </div>
      <div className="conversation-name">
        {headingId ? <h2 id={headingId}>{name}</h2> : <strong>{name}</strong>}
        {request.display_name && request.username && <span>@{request.username}</span>}
      </div>
    </div>
  );
}
