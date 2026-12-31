import assert from "node:assert/strict";
import test from "node:test";
import { firstLinkedVideo, splitPostLinks } from "./videoLinks.ts";

const find = (body) => firstLinkedVideo(splitPostLinks(body));

test("preserves post text and punctuation around linked videos", () => {
  const body = "Mirá esto (https://youtu.be/abc_DEF1234?t=1m26s), cuando puedas.";
  const parts = splitPostLinks(body);
  assert.equal(parts.map(({ text }) => text).join(""), body);
  assert.equal(firstLinkedVideo(parts).source, "https://www.youtube-nocookie.com/embed/abc_DEF1234?autoplay=1&playsinline=1&start=86");
});

test("normalizes links to the supported video players", () => {
  for (const address of [
    "https://www.youtube.com/watch?v=abc_DEF1234",
    "https://m.youtube.com/shorts/abc_DEF1234",
    "https://www.youtube.com/live/abc_DEF1234",
  ]) {
    assert.equal(find(address).provider, "YouTube");
  }
  assert.equal(find("https://vimeo.com/12345/privatehash").source, "https://player.vimeo.com/video/12345?autoplay=1&dnt=1&h=privatehash");
  assert.equal(find("https://dai.ly/x1234").provider, "Dailymotion");
  assert.equal(find("https://www.tiktok.com/@prueba/video/7000000000000000000").provider, "TikTok");
});

test("recognizes Gospel Library pages and direct HTTPS media", () => {
  assert.equal(find("https://www.churchofjesuschrist.org/media/video/un-video?lang=spa").kind, "gospel");
  assert.equal(find("https://www.churchofjesuschrist.org/study/general-conference/2025/10/un-discurso?lang=spa").kind, "gospel");
  assert.equal(find("https://video.example.org/archive/clip.webm?key=signed").kind, "direct");
});

test("unsupported sites remain links without creating a player", () => {
  for (const address of [
    "https://www.youtube.com.ejemplo.org/watch?v=abc_DEF1234",
    "https://www.youtube.com/@un-canal",
    "https://youtube.com@ejemplo.org/watch?v=abc_DEF1234",
    "https://www.youtube.com/redirect?url=https://ejemplo.org/",
    "https://localhost/clip.mp4",
    "https://127.0.0.1/clip.mp4",
    "http://example.org/clip.mp4",
    "https://ejemplo.org/articulo",
  ]) {
    assert.equal(find(address), null, address);
  }
  assert.equal(splitPostLinks("https://ejemplo.org/articulo")[0].url, "https://ejemplo.org/articulo");
});
