import re
from datetime import datetime
from zoneinfo import ZoneInfo

from app.models.scripture import ScriptureReference

PILOT_ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
OFFICIAL_SOURCE = "gospel_library"
# The default rotation uses passages with a reproducible public-domain verse.
# Explicit dates can still be scheduled for any reference.
DAILY_ROTATION = (1, 2, 6, 7, 11)


def local_day(instant: datetime):
    return instant.astimezone(PILOT_ZONE).date()


def official_url(reference: ScriptureReference) -> str:
    if reference.source != OFFICIAL_SOURCE or not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+/[1-9][0-9]*", reference.path):
        raise ValueError("Unsupported official scripture source or path")
    if reference.language != "spa":
        raise ValueError("Unsupported scripture language")
    first = f"p{reference.verse_start}"
    verses = f"{first}-p{reference.verse_end}" if reference.verse_end else first
    return f"https://www.churchofjesuschrist.org/study/scriptures/{reference.path}?lang=spa&id={verses}#{first}"
