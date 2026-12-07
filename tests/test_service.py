# Tests the web service wrapper: saves upload, runs pipeline, returns notes (mocked).
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from webapp.service import generate_notes


class TestGenerateNotes(unittest.TestCase):
    def test_saves_upload_and_returns_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            meetings = Path(tmp)
            notes_md = meetings / "results" / "Weekly-Sync" / "notes.md"
            notes_md.parent.mkdir(parents=True)
            notes_md.write_text("# Weekly Sync")
            with patch("src.run.MEETINGS", meetings), \
                    patch("src.run.run", return_value=notes_md) as mock_run:
                name, notes = generate_notes("../evil/Weekly-Sync.mp3", b"audio")

            saved = meetings / "input" / "Weekly-Sync.mp3"
            self.assertEqual(saved.read_bytes(), b"audio")
            mock_run.assert_called_once_with(str(saved))
            self.assertEqual((name, notes), ("Weekly-Sync", "# Weekly Sync"))


if __name__ == "__main__":
    unittest.main()
