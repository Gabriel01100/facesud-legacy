"""Resolve public Gospel Library metadata. Video bytes stay on the provider's CDN."""

import re
from functools import lru_cache
from html import unescape
from threading import BoundedSemaphore
from time import monotonic
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_CHURCH_HOST = "www.churchofjesuschrist.org"
_CDN_HOST = "binary-lookup.churchofjesuschrist.org"
_SLUG = r"[a-z0-9][a-z0-9-]{0,199}"
_PATH = re.compile(rf"(?:/media/video/{_SLUG}|/study(?:/{_SLUG}){{2,12}})")
_CDN_VIDEO = re.compile(
    rf"https://{re.escape(_CDN_HOST)}/v1/assets/[a-z0-9]{{16,96}}/(360|720|1080)/default\.mp4(?=[?\s\"\\<])",
)
_VIDEO_TAG = re.compile(r"<video(?:\s[^>]*)?>(.*?)</video\s*>", re.IGNORECASE | re.DOTALL)
_MAX_PAGE_BYTES = 2_000_000
_slots = BoundedSemaphore(4)


class GospelSourceUnavailable(Exception):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def official_page_url(url: str) -> str:
    try:
        page = urlsplit(url)
    except ValueError as exc:
        raise ValueError("Enlace de Biblioteca del Evangelio no válido.") from exc
    if (page.scheme != "https" or page.netloc not in {_CHURCH_HOST, "churchofjesuschrist.org"}
            or not _PATH.fullmatch(page.path)):
        raise ValueError("Enlace de Biblioteca del Evangelio no válido.")
    language = parse_qs(page.query).get("lang", ["spa"])[0]
    if not re.fullmatch(r"[a-z]{3}", language):
        raise ValueError("El idioma del enlace no es válido.")
    return f"https://{_CHURCH_HOST}{page.path}?{urlencode({'lang': language})}"


def published_mp4(document: str, *, study_page: bool) -> str | None:
    document = unescape(document.replace(r"\u003c", "<").replace(r"\u003e", ">"))
    sections = (match.group(1) for match in _VIDEO_TAG.finditer(document)) if study_page else (document,)
    for section in sections:
        first = _CDN_VIDEO.search(section)
        if first:
            # Select the first video in the page, rather than an unrelated
            # related video that happens to have a smaller rendition.
            return first.group(0)
    return None


@lru_cache(maxsize=256)
def _cached_source(page_url: str, cache_period: int) -> str | None:
    if not _slots.acquire(blocking=False):
        raise GospelSourceUnavailable
    try:
        request = Request(page_url, headers={"Accept": "text/html", "User-Agent": "nexud/1.0"})
        with build_opener(_NoRedirect()).open(request, timeout=4) as response:
            if response.headers.get_content_type() != "text/html":
                return None
            document = response.read(_MAX_PAGE_BYTES).decode("utf-8", errors="replace")
    except (URLError, OSError) as exc:
        raise GospelSourceUnavailable from exc
    finally:
        _slots.release()
    return published_mp4(document, study_page=urlsplit(page_url).path.startswith("/study/"))


def gospel_video_source(url: str) -> str | None:
    return _cached_source(official_page_url(url), int(monotonic() // 300))
