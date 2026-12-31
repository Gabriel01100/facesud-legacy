import type { ReactNode } from "react";
import PrivateVideo from "../../components/PrivateVideo";
import ScriptureCitation from "../spiritual/ScriptureCitation";
import type { Post } from "./types";

export default function PostContent({ post, children }: {
  post: Pick<Post, "body" | "scripture" | "video">;
  children?: ReactNode;
}) {
  return (
    <div className="feed-post-content">
      {post.scripture && <ScriptureCitation scripture={post.scripture} />}
      {post.body && <div className="feed-post-copy">
        {post.scripture && <h3 className="reflection-label">Reflexión personal</h3>}
        <p className="feed-post-body">{post.body}</p>
      </div>}
      {post.video && <PrivateVideo key={post.video.id} url={post.video.url} />}
      {children}
    </div>
  );
}
