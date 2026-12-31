"""Validate and remux short browser-compatible videos without transcoding."""

import json
import math
import subprocess
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from typing import BinaryIO

MAX_VIDEO_BYTES = 20 * 1024 * 1024
MAX_VIDEO_SECONDS = 120


class InvalidVideoError(Exception):
    pass


class VideoTooLargeError(Exception):
    pass


class VideoProcessorUnavailable(Exception):
    pass


def _run(command: list[str], *, stdout: BinaryIO | int = subprocess.DEVNULL) -> None:
    try:
        subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=stdout,
                       stderr=subprocess.DEVNULL, timeout=15)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise InvalidVideoError("No se pudo leer el video. Usá MP4 o MOV con video H.264 y audio AAC.") from None
    except OSError:
        raise VideoProcessorUnavailable from None


def normalize_video(source: BinaryIO, size: int | None) -> tuple[bytes, int, int]:
    # UploadFile is spooled to disk by Starlette. Use seekable local files for MOV/MP4 metadata.
    if size is None:
        source.seek(0, 2)
        size = source.tell()
        source.seek(0)
    if size > MAX_VIDEO_BYTES:
        raise VideoTooLargeError
    if not size or source.read(12)[4:8] != b"ftyp":
        raise InvalidVideoError("Elegí un archivo MP4 o MOV válido.")
    source.seek(0)
    with TemporaryDirectory(prefix="nexud-video-") as directory:
        input_path = Path(directory) / "input"
        output_path = Path(directory) / "video.mp4"
        probe_path = Path(directory) / "probe.json"
        with input_path.open("wb") as target:
            copyfileobj(source, target, length=64 * 1024)
        input_args = ["-protocol_whitelist", "file", "-f", "mov", "-i", str(input_path)]
        # Bound the output even for files containing a large quantity of tracks.
        with probe_path.open("wb") as probe:
            _run([
                "ffprobe", "-v", "error", *input_args, "-of", "json",
                "-show_entries", "format=duration:stream=codec_name,codec_type,width,height,pix_fmt:"
                "stream_disposition=attached_pic",
            ], stdout=probe)
        with probe_path.open("rb") as probe:
            try:
                metadata = json.loads(probe.read(1024 * 1024))
                streams = metadata["streams"]
                video = next(stream for stream in streams if stream.get("codec_type") == "video"
                             and not stream.get("disposition", {}).get("attached_pic"))
                audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
                width, height = int(video["width"]), int(video["height"])
                duration = float(metadata["format"]["duration"])
            except (KeyError, ValueError, TypeError, StopIteration):
                raise InvalidVideoError("No se pudo leer la duración o la imagen del video.") from None

        if video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p" or (
            audio is not None and audio.get("codec_name") != "aac"
        ):
            raise InvalidVideoError("Usá video H.264 de 8 bits con audio AAC o sin audio.")
        if not math.isfinite(duration) or not 0 < duration <= MAX_VIDEO_SECONDS:
            raise InvalidVideoError("El video puede durar hasta 2 minutos.")
        if not (0 < width <= 1920 and 0 < height <= 1920 and width * height <= 1920 * 1080):
            raise InvalidVideoError("El video puede tener una resolución de hasta 1080p.")

        _run([
            "ffmpeg", "-v", "error", "-xerror", "-nostdin", *input_args, "-map", "0:V:0", "-map", "0:a:0?",
            "-c", "copy", "-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1",
            "-movflags", "+faststart", "-fs", str(MAX_VIDEO_BYTES + 1), str(output_path),
        ])
        if not 0 < output_path.stat().st_size <= MAX_VIDEO_BYTES:
            raise VideoTooLargeError
        return output_path.read_bytes(), width, height
