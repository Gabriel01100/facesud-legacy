import type { Scripture } from "../spiritual/references";

export type Author = { display_name: string | null; username: string | null; avatar_url: string | null };
export type PostImage = {
  id: string;
  url: string;
  width: number;
  height: number;
  byte_size: number;
};
export type Post = {
  id: string;
  body: string;
  scripture: Scripture | null;
  created_at: string;
  updated_at: string;
  author: Author;
  is_mine: boolean;
  comment_count: number;
  reaction_count: number;
  is_reacted: boolean;
  images: PostImage[];
  video?: PostImage | null;
};
