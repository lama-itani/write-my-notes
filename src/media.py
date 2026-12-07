# Extracts audio from video uploads and enforces the transcription length limit.
import subprocess
from pathlib import Path

import imageio_ffmpeg

from src.metadata import format_duration
from src.transcribe import VIDEO_EXTENSIONS

MAX_DURATION_SECONDS = 3600  # Voxtral limit; chunking longer recordings is not supported yet
# Mono 16 kHz FLAC: encoder is built into every ffmpeg (Opus/MP3 need optional libs).
AUDIO_ARGS = ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac"]


def is_video(path: str) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def check_duration(seconds: float | None) -> None:
    if seconds is not None and seconds > MAX_DURATION_SECONDS:
        raise ValueError(
            f"Recordings over 60 minutes are not supported yet (this one is {format_duration(seconds)})."
        )


def to_audio(path: str) -> Path:
    """Return the file to transcribe: video is extracted next to it as <name>-audio.flac, audio is returned as is."""
    src = Path(path)
    if not is_video(path):
        return src
    out = src.with_name(f"{src.stem}-audio.flac")
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(src), *AUDIO_ARGS, str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        if "does not contain any stream" in proc.stderr:
            raise RuntimeError(f"Could not extract audio from {src.name}: the video has no audio track.")
        lines = [ln for ln in proc.stderr.strip().splitlines() if ln.strip()]
        raise RuntimeError(f"Could not extract audio from {src.name}: {lines[-1] if lines else 'ffmpeg failed'}")
    return out
