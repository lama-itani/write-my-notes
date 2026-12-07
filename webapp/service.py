# UI-independent wrapper: save an uploaded recording, run the pipeline, return the notes.
from collections.abc import Callable
from pathlib import Path

from src import run as pipeline
from src.schema import MeetingNotes
from src.transcribe import SUPPORTED_EXTENSIONS


def generate_notes(
    filename: str, data: bytes, on_step: Callable[[str], None] | None = None
) -> tuple[str, str, MeetingNotes]:
    """Return (name, notes_markdown, structured_notes) for an uploaded recording."""
    upload = Path(Path(filename).name)
    suffix = upload.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {suffix or '(none)'}")
    name = upload.stem
    input_dir = pipeline.MEETINGS / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    audio = input_dir / f"{name}{suffix}"
    audio.write_bytes(data)
    markdown = pipeline.run(str(audio), on_step=on_step).read_text()
    notes_json = pipeline.MEETINGS / "output" / name / "notes.json"
    return name, markdown, MeetingNotes.model_validate_json(notes_json.read_text())