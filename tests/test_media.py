# Tests audio extraction from video and the 60-minute limit (ffmpeg mocked).
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.media import MAX_DURATION_SECONDS, check_duration, is_video, to_audio


class TestToAudio(unittest.TestCase):
    def test_audio_is_returned_unchanged(self):
        with patch("src.media.subprocess.run") as run:
            self.assertEqual(to_audio("in/call.mp3"), Path("in/call.mp3"))
        run.assert_not_called()

    def test_video_is_extracted_to_mono_16k_flac(self):
        with patch("src.media.subprocess.run", return_value=MagicMock(returncode=0, stderr="")) as run, \
                patch("src.media.imageio_ffmpeg.get_ffmpeg_exe", return_value="/bin/ffmpeg"):
            out = to_audio("in/Team call.MP4")
        self.assertEqual(out, Path("in/Team call-audio.flac"))
        self.assertEqual(run.call_args.args[0], [
            "/bin/ffmpeg", "-y", "-i", "in/Team call.MP4",
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", "in/Team call-audio.flac",
        ])

    def test_ffmpeg_failure_raises_readable_error(self):
        stderr = "ffmpeg version 9\nError opening input file in/bad.mp4.\nInvalid data found when processing input\n"
        with patch("src.media.subprocess.run", return_value=MagicMock(returncode=1, stderr=stderr)), \
                patch("src.media.imageio_ffmpeg.get_ffmpeg_exe", return_value="/bin/ffmpeg"), \
                self.assertRaisesRegex(RuntimeError, "Could not extract audio from bad.mp4: Invalid data"):
            to_audio("in/bad.mp4")

    def test_video_without_audio_track(self):
        stderr = "Output file does not contain any stream\nError opening output files: Invalid argument\n"
        with patch("src.media.subprocess.run", return_value=MagicMock(returncode=1, stderr=stderr)), \
                patch("src.media.imageio_ffmpeg.get_ffmpeg_exe", return_value="/bin/ffmpeg"), \
                self.assertRaisesRegex(RuntimeError, "no audio track"):
            to_audio("in/silent.mp4")

    def test_is_video(self):
        self.assertTrue(all(is_video(f"a{e}") for e in (".mp4", ".MOV", ".mkv", ".webm")))
        self.assertFalse(any(is_video(f"a{e}") for e in (".mp3", ".m4a", ".wav")))


class TestCheckDuration(unittest.TestCase):
    def test_limit(self):
        check_duration(MAX_DURATION_SECONDS)
        check_duration(None)
        with self.assertRaisesRegex(ValueError, "over 60 minutes.*1 h 12 min"):
            check_duration(4320)


if __name__ == "__main__":
    unittest.main()
