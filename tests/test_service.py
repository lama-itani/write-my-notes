# Tests the web service wrapper: saves upload, runs pipeline, returns notes (mocked).
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.schema import MeetingNotes
from webapp.service import generate_notes

NOTES = MeetingNotes(title="Weekly Sync", summary="Short summary.")


class TestGenerateNotes(unittest.TestCase):
    def test_saves_upload_and_returns_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            meetings = Path(tmp)
            notes_md = meetings / "results" / "Weekly-Sync" / "notes.md"
            notes_md.parent.mkdir(parents=True)
            notes_md.write_text("# Weekly Sync")
            notes_json = meetings / "output" / "Weekly-Sync" / "notes.json"
            notes_json.parent.mkdir(parents=True)
            notes_json.write_text(NOTES.model_dump_json())
            with patch("src.run.MEETINGS", meetings), \
                    patch("src.run.run", return_value=notes_md) as mock_run:
                name, markdown, notes = generate_notes("../evil/Weekly-Sync.mp3", b"audio")

            saved = meetings / "input" / "Weekly-Sync.mp3"
            self.assertEqual(saved.read_bytes(), b"audio")
            mock_run.assert_called_once_with(str(saved), on_step=None)
            self.assertEqual((name, markdown, notes), ("Weekly-Sync", "# Weekly Sync", NOTES))

    def test_keeps_supported_extension(self):
        with tempfile.TemporaryDirectory() as tmp, patch("src.run.MEETINGS", Path(tmp)), \
                patch("src.run.run", side_effect=RuntimeError("stop")) as mock_run, self.assertRaises(RuntimeError):
            generate_notes("call.M4A", b"audio")
        mock_run.assert_called_once_with(str(Path(tmp) / "input" / "call.m4a"), on_step=None)

    def test_rejects_unsupported_extension(self):
        with patch("src.run.run") as mock_run, self.assertRaises(ValueError):
            generate_notes("meeting.mp4", b"video")
        mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()