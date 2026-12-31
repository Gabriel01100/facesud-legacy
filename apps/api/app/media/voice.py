"""Normalize browser voice recordings to a short, audio-only AAC file."""

import math
from pathlib import Path
from subprocess import PIPE
from tempfile import TemporaryDirectory
from typing import BinaryIO

from app.media.process import MediaProcessError, run_media_process

MAX_VOICE_BYTES = 4 * 1024 * 1024
MAX_VOICE_SECONDS = 120
AUDIO_TYPE = "audio/mp4"


class InvalidVoiceError(Exception):
    pass


class VoiceTooLargeError(Exception):
    pass


def _demuxer(content: bytes) -> str:
    if content.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska"
    if content.startswith(b"OggS"):
        return "ogg"
    if content[4:8] == b"ftyp":
        return "mov"
    raise InvalidVoiceError("La grabación no tiene un formato de audio compatible.")


def normalize_voice(source: BinaryIO) -> tuple[bytes, int]:
    content = source.read(MAX_VOICE_BYTES + 1)
    if len(content) > MAX_VOICE_BYTES:
        raise VoiceTooLargeError
    demuxer = _demuxer(content)
    with TemporaryDirectory(prefix="nexud-voice-") as directory:
        input_path = Path(directory) / "recording"
        output_path = Path(directory) / "voice.m4a"
        input_path.write_bytes(content)
        try:
            run_media_process([
                "ffmpeg", "-v", "error", "-xerror", "-nostdin",
                "-protocol_whitelist", "file", "-f", demuxer, "-i", str(input_path),
                "-map", "0:a:0", "-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1",
                "-t", str(MAX_VOICE_SECONDS + 1), "-threads", "1", "-ac", "1", "-ar", "24000",
                "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", str(output_path),
            ])
            output = run_media_process([
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(output_path),
            ], stdout=PIPE)
            duration = float(output or b"")
        except (MediaProcessError, ValueError):
            raise InvalidVoiceError("No se pudo leer la grabación. Probá grabar de nuevo.") from None

        if not math.isfinite(duration) or duration <= 0:
            raise InvalidVoiceError("La grabación está vacía.")
        # AAC frames can extend the container duration by a fraction of a second.
        if duration > MAX_VOICE_SECONDS + 0.1:
            raise InvalidVoiceError("El audio puede durar hasta 2 minutos.")
        return output_path.read_bytes(), max(1, min(round(duration * 1000), MAX_VOICE_SECONDS * 1000))
