import type { ReactNode } from "react";
import PrivateVideo from "../../components/PrivateVideo";
import ScriptureCitation from "../spiritual/ScriptureCitation";
import LinkedVideoPlayer from "./LinkedVideoPlayer";
import { firstLinkedVideo, splitPostLinks } from "./videoLinks";
import type { Post } from "./types";

export default function PostContent({ post, children }: {
  post: Pick<Post, "body" | "scripture" | "video">;
  children?: ReactNode;
}) {
  const parts = splitPostLinks(post.body);
  const linked = firstLinkedVideo(parts);

  return (
    <div className="feed-post-content">
      {post.scripture && <ScriptureCitation scripture={post.scripture} />}
      {post.body && <div className="feed-post-copy">
        {post.scripture && <h3 className="reflection-label">Reflexión personal</h3>}
        <p className="feed-post-body">{parts.map((part, index) =>
          part.url ? <a key={index} href={part.url} target="_blank" rel="noopener noreferrer">{part.text}</a> : part.text,
        )}</p>
      </div>}
      {linked && <LinkedVideoPlayer key={linked.original} video={linked} />}
      {post.video && <PrivateVideo key={post.video.id} url={post.video.url} />}
      {children}
    </div>
  );
}
