# UI-independent wrapper: save an uploaded recording, run the pipeline, return the notes.
from collections.abc import Callable
from pathlib import Path

from src import run as pipeline
from datetime import datetime

from src.schema import MeetingRecord
from src.transcribe import SUPPORTED_EXTENSIONS, VIDEO_EXTENSIONS


def generate_notes(
    filename: str,
    data: bytes,
    on_step: Callable[[str], None] | None = None,
    meeting_title: str | None = None,
    meeting_start: datetime | None = None,
) -> tuple[str, str, MeetingRecord]:
    """Return (name, notes_markdown, meeting_record) for an uploaded recording."""
    upload = Path(Path(filename).name)
    suffix = upload.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS | VIDEO_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {suffix or '(none)'}")
    name = upload.stem
    input_dir = pipeline.MEETINGS / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    audio = input_dir / f"{name}{suffix}"
    audio.write_bytes(data)
    markdown = pipeline.run(
        str(audio), on_step=on_step, meeting_title=meeting_title, meeting_start=meeting_start
    ).read_text()
    meeting_json = pipeline.MEETINGS / "output" / name / "meeting.json"
    return name, markdown, MeetingRecord.model_validate_json(meeting_json.read_text())