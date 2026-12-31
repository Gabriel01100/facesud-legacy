import { useEffect, useRef, useState } from "react";

import NavIcon from "../../components/NavIcon";
import BlockControl from "../blocks/BlockControl";
import ReportControl from "../moderation/ReportControl";
import type { Post } from "./types";

export default function PostOptions({ post, onBlocked }: { post: Post; onBlocked: () => void }) {
  const details = useRef<HTMLDetailsElement>(null);
  const trigger = useRef<HTMLElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      const menu = details.current;
      if (menu && event.target instanceof Node && !menu.contains(event.target)) menu.open = false;
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  return (
    <details className="post-options" ref={details} onToggle={(event) => setOpen(event.currentTarget.open)}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
      }}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !event.currentTarget.open) return;
        event.stopPropagation();
        event.currentTarget.open = false;
        trigger.current?.focus();
      }}>
      <summary className="feed-action post-options-trigger" ref={trigger} aria-label="Opciones de publicación">
        <NavIcon name="mas-opciones" />
      </summary>
      <div className="post-options-panel">
        <ReportControl kind="post" id={post.id} />
        {!post.is_mine && <>
          <BlockControl kind="post" id={post.id} onBlocked={onBlocked} />
          {post.images.map((image, index) => <ReportControl key={image.id} kind="image" id={image.id}
            targetLabel={post.images.length > 1 ? `foto ${index + 1}` : "imagen"} />)}
        </>}
      </div>
    </details>
  );
}
