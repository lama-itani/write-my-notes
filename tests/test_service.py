# Tests the web service wrapper: saves upload, runs pipeline, returns notes (mocked).
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from datetime import datetime, timezone

from src.schema import MeetingInfo, MeetingNotes, MeetingRecord
from webapp.service import generate_notes

NOTES = MeetingNotes(title="Weekly Sync", summary="Short summary.")
RECORD = MeetingRecord(
    info=MeetingInfo(generated_at=datetime(2026, 12, 7, tzinfo=timezone.utc), source_file="Weekly-Sync.mp3",
                     stt_model="stt", chat_model="chat"),
    notes=NOTES,
)


class TestGenerateNotes(unittest.TestCase):
    def test_saves_upload_and_returns_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            meetings = Path(tmp)
            notes_md = meetings / "results" / "Weekly-Sync" / "notes.md"
            notes_md.parent.mkdir(parents=True)
            notes_md.write_text("# Weekly Sync")
            meeting_json = meetings / "output" / "Weekly-Sync" / "meeting.json"
            meeting_json.parent.mkdir(parents=True)
            meeting_json.write_text(RECORD.model_dump_json())
            with patch("src.run.MEETINGS", meetings), \
                    patch("src.run.run", return_value=notes_md) as mock_run:
                name, markdown, record = generate_notes(
                    "../evil/Weekly-Sync.mp3", b"audio", meeting_title="T", meeting_start=datetime(2026, 12, 7))

            saved = meetings / "input" / "Weekly-Sync.mp3"
            self.assertEqual(saved.read_bytes(), b"audio")
            mock_run.assert_called_once_with(
                str(saved), on_step=None, meeting_title="T", meeting_start=datetime(2026, 12, 7))
            self.assertEqual((name, markdown, record), ("Weekly-Sync", "# Weekly Sync", RECORD))

    def test_keeps_supported_extension(self):
        with tempfile.TemporaryDirectory() as tmp, patch("src.run.MEETINGS", Path(tmp)), \
                patch("src.run.run", side_effect=RuntimeError("stop")) as mock_run, self.assertRaises(RuntimeError):
            generate_notes("call.M4A", b"audio")
        mock_run.assert_called_once_with(
            str(Path(tmp) / "input" / "call.m4a"), on_step=None, meeting_title=None, meeting_start=None)

    def test_accepts_video_extensions(self):
        for ext in (".mp4", ".mov", ".mkv", ".webm"):
            with tempfile.TemporaryDirectory() as tmp, patch("src.run.MEETINGS", Path(tmp)), \
                    patch("src.run.run", side_effect=RuntimeError("stop")) as mock_run, self.assertRaises(RuntimeError):
                generate_notes(f"Team call{ext}", b"video")
            self.assertEqual(Path(mock_run.call_args.args[0]).name, f"Team call{ext}")

    def test_rejects_unsupported_extension(self):
        with patch("src.run.run") as mock_run, self.assertRaises(ValueError):
            generate_notes("meeting.txt", b"text")
        mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()