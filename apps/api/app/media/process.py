import subprocess
from typing import BinaryIO


class MediaProcessError(Exception):
    pass


class MediaProcessorUnavailable(Exception):
    pass


def run_media_process(command: list[str], *, stdout: BinaryIO | int = subprocess.DEVNULL) -> bytes | None:
    try:
        return subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=stdout,
                              stderr=subprocess.DEVNULL, timeout=15).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise MediaProcessError from None
    except OSError:
        raise MediaProcessorUnavailable from None
