# Runs audio/video -> transcript -> notes -> Markdown + Word, saving to output/ and results/.
# e.g.: python -m src.run user/meetings/input/Quarterly-Service-Review.mp3
import json
import sys
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from src.extract import extract_notes
from src.generate import render_docx, render_markdown
from src.media import check_duration, is_video, to_audio
from src.metadata import build_info, probe_media
from src.schema import MeetingRecord
from src.transcribe import STT_MODEL, format_segments, transcribe_raw

MEETINGS = Path("user/meetings")


def run(
    audio_path: str,
    on_step: Callable[[str], None] | None = None,
    meeting_title: str | None = None,
    meeting_start: datetime | None = None,
) -> Path:
    """Run the pipeline. on_step(label) is called as each stage starts (used for UI progress)."""
    step = on_step or (lambda _label: None)
    name = Path(audio_path).stem
    probe = probe_media(audio_path)  # duration + creation date, read from the original file
    check_duration(probe["duration_seconds"])
    output_dir = MEETINGS / "output" / name  # intermediate files
    results_dir = MEETINGS / "results" / name  # final notes
    output_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    if is_video(audio_path):
        step("Extracting audio")
    to_transcribe = to_audio(audio_path)

    step("Transcribing audio")
    raw = transcribe_raw(str(to_transcribe))
    (output_dir / "transcription.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False))
    transcript = format_segments(raw)
    (output_dir / "transcript.txt").write_text(transcript)

    step("Extracting and verifying notes")
    notes = extract_notes(transcript)
    (output_dir / "notes.json").write_text(notes.model_dump_json(indent=2))

    info = build_info(
        audio_path, probe, raw, STT_MODEL, os.getenv("MISTRAL_CHAT_MODEL", ""), meeting_title, meeting_start
    )
    record = MeetingRecord(info=info, notes=notes)
    (output_dir / "meeting.json").write_text(record.model_dump_json(indent=2))

    final = results_dir / "notes.md"
    final.write_text(render_markdown(record))
    (results_dir / "notes.docx").write_bytes(render_docx(record))
    return final


if __name__ == "__main__":
    print(run(sys.argv[1]))