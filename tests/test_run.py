# Tests the pipeline runner: per-meeting output/results folders and failure behavior (mocked).
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.run import run
from src.schema import MeetingNotes

NOTES = MeetingNotes(title="Weekly Sync", summary="Short summary.")


class TestRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.meetings = Path(tmp.name)
        patcher = patch("src.run.MEETINGS", self.meetings)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_writes_output_and_results_per_meeting(self):
        with patch("src.run.transcribe_raw", return_value={"text": "the transcript"}) as mock_t, \
                patch("src.run.extract_notes", return_value=NOTES) as mock_e:
            final = run("anywhere/Weekly-Sync.mp3")

        mock_t.assert_called_once_with("anywhere/Weekly-Sync.mp3")
        mock_e.assert_called_once_with("the transcript")
        output = self.meetings / "output" / "Weekly-Sync"
        self.assertEqual(json.loads((output / "transcription.json").read_text()), {"text": "the transcript"})
        self.assertEqual((output / "transcript.txt").read_text(), "the transcript")
        self.assertEqual(MeetingNotes.model_validate_json((output / "notes.json").read_text()), NOTES)
        self.assertEqual(final, self.meetings / "results" / "Weekly-Sync" / "notes.md")
        self.assertIn("# Weekly Sync", final.read_text())

    def test_reports_each_step(self):
        steps = []
        with patch("src.run.transcribe_raw", return_value={"text": "t"}), \
                patch("src.run.extract_notes", return_value=NOTES):
            run("Weekly-Sync.mp3", on_step=steps.append)
        self.assertEqual(steps, ["Transcribing audio", "Extracting and verifying notes"])

    def test_transcription_failure_writes_no_files(self):
        with patch("src.run.transcribe_raw", side_effect=RuntimeError("boom")), \
                patch("src.run.extract_notes") as mock_e, self.assertRaises(RuntimeError):
            run("Weekly-Sync.mp3")

        mock_e.assert_not_called()
        self.assertEqual(list(self.meetings.rglob("*.*")), [])

    def test_extraction_failure_keeps_transcript_but_no_results(self):
        with patch("src.run.transcribe_raw", return_value={"text": "the transcript"}), \
                patch("src.run.extract_notes", side_effect=ValueError("bad")), self.assertRaises(ValueError):
            run("Weekly-Sync.mp3")

        self.assertTrue((self.meetings / "output" / "Weekly-Sync" / "transcript.txt").exists())
        self.assertFalse((self.meetings / "results" / "Weekly-Sync" / "notes.md").exists())


if __name__ == "__main__":
    unittest.main()