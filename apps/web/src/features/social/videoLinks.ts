type LinkPart = { text: string; url?: string };
export type LinkedVideo = {
  kind: "iframe" | "direct" | "gospel";
  provider: string;
  original: string;
  source: string;
};

const urlPattern = /https?:\/\/[^\s<>"'`]+/giu;
const youtubeHosts = ["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "www.youtube-nocookie.com"];
const gospelHosts = ["churchofjesuschrist.org", "www.churchofjesuschrist.org"];

function trailingPunctuation(text: string) {
  let url = text.replace(/[.,!?;:…]+$/u, "");
  if (url.endsWith(")") && (url.match(/\)/g)?.length ?? 0) > (url.match(/\(/g)?.length ?? 0)) {
    url = url.replace(/\)+$/, (tail) => {
      const extra = (url.match(/\)/g)?.length ?? 0) - (url.match(/\(/g)?.length ?? 0);
      return tail.slice(0, Math.max(0, tail.length - extra));
    });
  }
  return url;
}

export function splitPostLinks(body: string): LinkPart[] {
  const parts: LinkPart[] = [];
  let offset = 0;
  for (const match of body.matchAll(urlPattern)) {
    const index = match.index;
    const text = trailingPunctuation(match[0]);
    try {
      const url = new URL(text);
      if (url.username || url.password) continue;
      if (index > offset) parts.push({ text: body.slice(offset, index) });
      parts.push({ text, url: url.href });
      offset = index + text.length;
    } catch {
      continue;
    }
  }
  if (offset < body.length) parts.push({ text: body.slice(offset) });
  return parts;
}

function youtubeStart(url: URL) {
  const value = url.searchParams.get("start") ?? url.searchParams.get("t") ?? new URLSearchParams(url.hash.slice(1)).get("t");
  if (!value) return 0;
  if (/^\d{1,7}$/.test(value)) return Number(value);
  const match = /^(?:(\d{1,3})h)?(?:(\d{1,3})m)?(?:(\d{1,3})s)?$/.exec(value);
  return match ? Number(match[1] ?? 0) * 3600 + Number(match[2] ?? 0) * 60 + Number(match[3] ?? 0) : 0;
}

function linkedVideo(original: string): LinkedVideo | null {
  const url = new URL(original);
  const host = url.hostname;
  if (url.port) return null;
  const embed = (provider: string, source: string): LinkedVideo => ({ kind: "iframe", provider, original, source });

  if (host === "youtu.be" || youtubeHosts.includes(host)) {
    const id = host === "youtu.be" ? url.pathname.slice(1).replace(/\/$/, "")
      : url.pathname === "/watch" ? url.searchParams.get("v")
      : /^\/(?:embed|shorts|live)\/([\w-]{11})\/?$/.exec(url.pathname)?.[1];
    if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id)) return null;
    const start = youtubeStart(url);
    return embed("YouTube", `https://www.youtube-nocookie.com/embed/${id}?autoplay=0&playsinline=1${start ? `&start=${start}` : ""}`);
  }

  if (["vimeo.com", "www.vimeo.com", "player.vimeo.com"].includes(host)) {
    const path = /^\/(?:video\/)?(\d+)(?:\/([a-zA-Z0-9]+))?\/?$/.exec(url.pathname);
    if (!path) return null;
    const hash = path[2] ?? url.searchParams.get("h");
    const privateId = hash && /^[a-zA-Z0-9]+$/.test(hash) ? `&h=${hash}` : "";
    return embed("Vimeo", `https://player.vimeo.com/video/${path[1]}?autoplay=0&dnt=1${privateId}`);
  }

  if (["dailymotion.com", "www.dailymotion.com", "dai.ly"].includes(host)) {
    const pattern = host === "dai.ly" ? /^\/([a-zA-Z0-9]+)\/?$/ : /^\/(?:embed\/)?video\/([a-zA-Z0-9]+)\/?$/;
    const id = pattern.exec(url.pathname)?.[1];
    return id ? embed("Dailymotion", `https://www.dailymotion.com/embed/video/${id}?autoplay=0`) : null;
  }

  if (["tiktok.com", "www.tiktok.com", "m.tiktok.com"].includes(host)) {
    const id = /^\/@[\w.-]+\/video\/(\d{15,24})\/?$/.exec(url.pathname)?.[1];
    return id ? embed("TikTok", `https://www.tiktok.com/player/v1/${id}?autoplay=0`) : null;
  }

  if (url.protocol !== "https:") return null;
  if (gospelHosts.includes(host) && /^\/(?:media\/video\/[a-z0-9-]+|study(?:\/[a-z0-9-]+){2,12})$/.test(url.pathname)) {
    return { kind: "gospel", provider: "Biblioteca del Evangelio", original, source: original };
  }

  const publicHostname = /\.[a-z]{2,63}$/i.test(host) && !/\.(?:local|localhost|internal|test|invalid|onion)$/i.test(host);
  if (publicHostname && /\.(?:mp4|webm|ogv)$/i.test(url.pathname)) {
    return { kind: "direct", provider: host, original, source: original };
  }
  return null;
}

export function firstLinkedVideo(parts: LinkPart[]) {
  for (const part of parts) {
    if (!part.url) continue;
    const candidate = linkedVideo(part.url);
    if (candidate) return candidate;
  }
  return null;
}
