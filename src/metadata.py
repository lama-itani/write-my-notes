# Reads date/duration from a media file or its name and builds the MeetingInfo.
import os
import re
import subprocess
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import imageio_ffmpeg

from src.schema import MeetingInfo

_DURATION = re.compile(r"Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
_CREATION = re.compile(r"creation_time\s*:\s*(\S+)")
# 2026-12-07 14-30 / 2026-12-07_14:30:12 / 20261207_1430 / 20261207_143012 / date only.
_FILENAME_DATE = re.compile(
    r"(?<!\d)(\d{4})[-_.]?(\d{2})[-_.]?(\d{2})(?:[ _T-]+(\d{2})[-:.]?(\d{2})(?:[-:.]?(\d{2}))?)?(?!\d)"
)


def get_timezone() -> ZoneInfo:
    return ZoneInfo(os.getenv("NOTES_TIMEZONE", "Europe/Paris").strip() or "Europe/Paris")


def format_local(dt: datetime) -> str:
    return dt.astimezone(get_timezone()).strftime("%Y-%m-%d %H:%M")


def format_duration(seconds: float) -> str:
    h, rest = divmod(round(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min {s:02d} s"


def localize(dt: datetime) -> datetime:
    # Naive datetimes are taken as NOTES_TIMEZONE local time.
    return dt.replace(tzinfo=get_timezone()) if dt.tzinfo is None else dt


def parse_duration(stderr: str) -> float | None:
    m = _DURATION.search(stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def parse_creation_time(stderr: str) -> datetime | None:
    m = _CREATION.search(stderr)
    if not m:
        return None
    try:
        dt = datetime.fromisoformat(m[1].replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def probe_media(path: str) -> dict:
    """Return duration_seconds and creation_time (None when unknown). Never raises."""
    try:
        # `ffmpeg -i` with no output prints the info to stderr and exits non-zero by design.
        proc = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True)
    except (OSError, RuntimeError):
        return {"duration_seconds": None, "creation_time": None}
    return {"duration_seconds": parse_duration(proc.stderr), "creation_time": parse_creation_time(proc.stderr)}


def date_from_filename(name: str) -> datetime | None:
    m = _FILENAME_DATE.search(name)
    if not m:
        return None
    year, month, day, hour, minute, second = (int(g) if g else 0 for g in m.groups())
    try:
        return localize(datetime(year, month, day, hour, minute, second))
    except ValueError:
        return None


def build_info(
    source_file: str,
    probe: dict,
    raw_transcription: dict,
    stt_model: str,
    chat_model: str,
    meeting_title: str | None = None,
    meeting_start: datetime | None = None,
) -> MeetingInfo:
    # Date priority: user > file metadata > filename.
    candidates = [
        (meeting_start and localize(meeting_start), "user"),
        (probe.get("creation_time"), "file_metadata"),
        (date_from_filename(os.path.basename(source_file)), "filename"),
    ]
    start, source = next(((dt, src) for dt, src in candidates if dt), (None, None))

    duration = probe.get("duration_seconds")
    if duration is None:
        ends = [s["end"] for s in raw_transcription.get("segments") or [] if s.get("end") is not None]
        duration = max(ends) if ends else None

    return MeetingInfo(
        meeting_title=(meeting_title or "").strip() or None,
        meeting_start=start,
        meeting_start_source=source,
        duration_seconds=duration,
        generated_at=datetime.now(get_timezone()),
        source_file=os.path.basename(source_file),
        stt_model=stt_model,
        chat_model=chat_model,
    )
