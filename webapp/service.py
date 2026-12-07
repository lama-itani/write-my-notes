# UI-independent wrapper: save an uploaded mp3, run the pipeline, return the notes.
from pathlib import Path

from src import run as pipeline


def generate_notes(filename: str, data: bytes) -> tuple[str, str]:
    """Return (name, notes_markdown) for an uploaded mp3."""
    name = Path(Path(filename).name).stem
    input_dir = pipeline.MEETINGS / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    audio = input_dir / f"{name}.mp3"
    audio.write_bytes(data)
    return name, pipeline.run(str(audio)).read_text()
