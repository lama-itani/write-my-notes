# Tests the pipeline runner: per-meeting output/results folders and failure behavior (mocked).
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.run import run
from datetime import datetime

from src.schema import MeetingNotes, MeetingRecord

NOTES = MeetingNotes(title="Weekly Sync", summary="Short summary.")
PROBE = {"duration_seconds": 120.0, "creation_time": None}


class TestRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.meetings = Path(tmp.name)
        patcher = patch("src.run.MEETINGS", self.meetings)
        patcher.start()
        self.addCleanup(patcher.stop)
        probe = patch("src.run.probe_media", return_value=PROBE)
        probe.start()
        self.addCleanup(probe.stop)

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

    def test_writes_meeting_json_and_details_block(self):
        with patch("src.run.transcribe_raw", return_value={"text": "t"}), \
                patch("src.run.extract_notes", return_value=NOTES):
            final = run("a/Weekly-Sync.mp3", meeting_title="Board", meeting_start=datetime(2026, 12, 7, 9, 0))

        record = MeetingRecord.model_validate_json((self.meetings / "output" / "Weekly-Sync" / "meeting.json").read_text())
        self.assertEqual(record.notes, NOTES)
        self.assertEqual(record.attendees, [])
        self.assertEqual(record.info.meeting_title, "Board")
        self.assertEqual(record.info.meeting_start_source, "user")
        self.assertEqual(record.info.duration_seconds, 120.0)
        self.assertEqual(record.info.source_file, "Weekly-Sync.mp3")
        self.assertIn("| Meeting date | 2026-12-07 09:00 (entered by user) |", final.read_text())
        self.assertTrue((self.meetings / "results" / "Weekly-Sync" / "notes.docx").read_bytes().startswith(b"PK"))

    def test_video_is_extracted_then_transcribed_but_probed_and_named_from_original(self):
        steps = []
        extracted = Path("in/Call-audio.flac")
        with patch("src.run.to_audio", return_value=extracted) as mock_a, \
                patch("src.run.transcribe_raw", return_value={"text": "t"}) as mock_t, \
                patch("src.run.extract_notes", return_value=NOTES):
            run("in/Call.mp4", on_step=steps.append)

        mock_a.assert_called_once_with("in/Call.mp4")
        mock_t.assert_called_once_with(str(extracted))
        self.assertEqual(steps, ["Extracting audio", "Transcribing audio", "Extracting and verifying notes"])
        record = MeetingRecord.model_validate_json((self.meetings / "output" / "Call" / "meeting.json").read_text())
        self.assertEqual(record.info.source_file, "Call.mp4")

    def test_over_60_minutes_fails_before_any_work(self):
        with patch("src.run.probe_media", return_value={"duration_seconds": 4000.0, "creation_time": None}), \
                patch("src.run.to_audio") as mock_a, patch("src.run.transcribe_raw") as mock_t, \
                self.assertRaisesRegex(ValueError, "over 60 minutes"):
            run("in/Long.mp4")

        mock_a.assert_not_called()
        mock_t.assert_not_called()
        self.assertEqual(list(self.meetings.rglob("*.*")), [])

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