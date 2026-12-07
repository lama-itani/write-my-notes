# Tests media probing, filename dates, timezone display and MeetingInfo priority rules (ffmpeg mocked).
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from src.metadata import (
    build_info, date_from_filename, format_duration, format_local, get_timezone, parse_creation_time,
    parse_duration, probe_media,
)

MP3_STDERR = """Input #0, mp3, from 'a.mp3':
  Metadata:
    title           : a
  Duration: 00:30:00.00, start: 0.046042, bitrate: 64 kb/s
At least one output file must be specified
"""
MP4_STDERR = """Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'a.mp4':
  Metadata:
    creation_time   : 2026-12-07T13:30:12.000000Z
  Duration: 01:02:03.50, start: 0.000000, bitrate: 900 kb/s
"""


class TestProbe(unittest.TestCase):
    def test_parses_duration_and_creation_time(self):
        self.assertEqual(parse_duration(MP4_STDERR), 3723.5)
        self.assertEqual(parse_creation_time(MP4_STDERR), datetime(2026, 12, 7, 13, 30, 12, tzinfo=timezone.utc))

    def test_missing_fields_are_none(self):
        self.assertEqual(parse_duration(MP3_STDERR), 1800.0)
        self.assertIsNone(parse_creation_time(MP3_STDERR))
        self.assertIsNone(parse_duration("garbage"))

    def test_bad_creation_time_is_none(self):
        self.assertIsNone(parse_creation_time("creation_time   : not-a-date"))

    def test_probe_runs_ffmpeg_and_ignores_exit_code(self):
        proc = MagicMock(returncode=1, stderr=MP4_STDERR)
        with patch("src.metadata.subprocess.run", return_value=proc) as run, \
                patch("src.metadata.imageio_ffmpeg.get_ffmpeg_exe", return_value="/bin/ffmpeg"):
            result = probe_media("a.mp4")
        self.assertEqual(run.call_args.args[0], ["/bin/ffmpeg", "-i", "a.mp4"])
        self.assertEqual(result["duration_seconds"], 3723.5)
        self.assertIsNotNone(result["creation_time"])

    def test_probe_never_raises(self):
        with patch("src.metadata.subprocess.run", side_effect=OSError("no binary")), \
                patch("src.metadata.imageio_ffmpeg.get_ffmpeg_exe", return_value="/bin/ffmpeg"):
            self.assertEqual(probe_media("a.mp3"), {"duration_seconds": None, "creation_time": None})


class TestFilenameDate(unittest.TestCase):
    def check(self, name, expected):
        self.assertEqual(date_from_filename(name).replace(tzinfo=None), expected)

    def test_patterns(self):
        self.check("2026-12-07", datetime(2026, 12, 7))
        self.check("Sync 2026-12-07 14-30", datetime(2026, 12, 7, 14, 30))
        self.check("sync_2026-12-07_14:30:12", datetime(2026, 12, 7, 14, 30, 12))
        self.check("20261207_1430", datetime(2026, 12, 7, 14, 30))
        self.check("call_20261207_143012", datetime(2026, 12, 7, 14, 30, 12))
        self.check("Meeting in _General_-20261207_143012-Meeting Recording", datetime(2026, 12, 7, 14, 30, 12))

    def test_no_date(self):
        self.assertIsNone(date_from_filename("Service-client-30-min"))
        self.assertIsNone(date_from_filename("2026-13-45"))

    def test_naive_is_localised_to_notes_timezone(self):
        self.assertEqual(date_from_filename("2026-07-01_10-00").utcoffset(), timedelta(hours=2))


class TestTimezone(unittest.TestCase):
    def test_default_and_override(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NOTES_TIMEZONE", None)
            self.assertEqual(str(get_timezone()), "Europe/Paris")
        with patch.dict(os.environ, {"NOTES_TIMEZONE": "UTC"}):
            self.assertEqual(format_local(datetime(2026, 12, 7, 13, 30, tzinfo=timezone.utc)), "2026-12-07 13:30")

    def test_display_converts_to_paris(self):
        with patch.dict(os.environ, {"NOTES_TIMEZONE": "Europe/Paris"}):
            self.assertEqual(format_local(datetime(2026, 12, 7, 13, 30, tzinfo=timezone.utc)), "2026-12-07 14:30")

    def test_format_duration(self):
        self.assertEqual(format_duration(1800), "30 min 00 s")
        self.assertEqual(format_duration(3723.5), "1 h 02 min")


class TestBuildInfo(unittest.TestCase):
    def build(self, probe, raw=None, name="call_2026-12-01.mp3", **kw):
        return build_info(name, probe, raw or {}, "stt", "chat", **kw)

    def test_user_beats_metadata_and_filename(self):
        probe = {"duration_seconds": 60.0, "creation_time": datetime(2026, 12, 7, tzinfo=timezone.utc)}
        info = self.build(probe, meeting_start=datetime(2026, 11, 1, 9, 0))
        self.assertEqual(info.meeting_start_source, "user")
        self.assertIsNotNone(info.meeting_start.tzinfo)

    def test_metadata_beats_filename(self):
        probe = {"duration_seconds": 60.0, "creation_time": datetime(2026, 12, 7, tzinfo=timezone.utc)}
        self.assertEqual(self.build(probe).meeting_start_source, "file_metadata")

    def test_filename_fallback_and_not_specified(self):
        empty = {"duration_seconds": None, "creation_time": None}
        self.assertEqual(self.build(empty).meeting_start_source, "filename")
        info = self.build(empty, name="plain.mp3")
        self.assertIsNone(info.meeting_start)
        self.assertIsNone(info.meeting_start_source)

    def test_duration_falls_back_to_last_segment_end(self):
        raw = {"segments": [{"end": 10.0}, {"end": 95.5}]}
        info = self.build({"duration_seconds": None, "creation_time": None}, raw)
        self.assertEqual(info.duration_seconds, 95.5)

    def test_fields(self):
        info = self.build({"duration_seconds": 5.0, "creation_time": None}, name="x/y/plain.mp3", meeting_title="  ")
        self.assertEqual((info.source_file, info.stt_model, info.chat_model, info.meeting_title),
                         ("plain.mp3", "stt", "chat", None))
        self.assertIsNotNone(info.generated_at.tzinfo)


if __name__ == "__main__":
    unittest.main()
