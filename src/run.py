# Runs audio -> transcript -> notes -> Markdown, saving to output/ and results/.
# e.g.: python -m src.run user/meetings/input/Quarterly-Service-Review.mp3
import json
import sys
from collections.abc import Callable
from pathlib import Path

from src.extract import extract_notes
from src.generate import notes_to_markdown
from src.transcribe import format_segments, transcribe_raw

MEETINGS = Path("user/meetings")


def run(audio_path: str, on_step: Callable[[str], None] | None = None) -> Path:
    """Run the pipeline. on_step(label) is called as each stage starts (used for UI progress)."""
    step = on_step or (lambda _label: None)
    name = Path(audio_path).stem
    output_dir = MEETINGS / "output" / name  # intermediate files
    results_dir = MEETINGS / "results" / name  # final notes
    output_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    step("Transcribing audio")
    raw = transcribe_raw(audio_path)
    (output_dir / "transcription.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False))
    transcript = format_segments(raw)
    (output_dir / "transcript.txt").write_text(transcript)

    step("Extracting and verifying notes")
    notes = extract_notes(transcript)
    (output_dir / "notes.json").write_text(notes.model_dump_json(indent=2))

    final = results_dir / "notes.md"
    final.write_text(notes_to_markdown(notes))
    return final


if __name__ == "__main__":
    print(run(sys.argv[1]))