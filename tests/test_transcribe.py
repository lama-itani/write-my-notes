# Tests transcribe_audio: validation, retries and API calls (mocked).
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import requests

from src.transcribe import (
    MISTRAL_API_URL,
    STT_MODEL,
    clean_text,
    format_segments,
    transcribe_audio,
    transcribe_raw,
)


def make_response(status_code=200, body=None):
    response = requests.Response()
    response.status_code = status_code
    response.encoding = "utf-8"
    response._content = json.dumps(body if body is not None else {}).encode("utf-8")
    return response


class TestTranscribe(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"MISTRAL_API_KEY": "test_key"})
        env.start()
        self.addCleanup(env.stop)

        sleep = patch("src.transcribe.time.sleep")
        self.mock_sleep = sleep.start()
        self.addCleanup(sleep.stop)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.audio_path = os.path.join(tmp.name, "test.mp3")
        with open(self.audio_path, "wb") as f:
            f.write(b"fake audio")
        self.text_path = os.path.join(tmp.name, "test.txt")
        with open(self.text_path, "w") as f:
            f.write("not audio")

    def test_valid_audio(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.return_value = make_response(200, {"text": "test transcription"})
            result = transcribe_audio(self.audio_path)

        self.assertEqual(result, "test transcription")
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], MISTRAL_API_URL)
        self.assertEqual(
            kwargs["data"],
            {"model": STT_MODEL, "diarize": "true", "timestamp_granularities": "segment"},
        )
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer test_key"})

    def test_sends_mime_type_for_extension(self):
        for ext, mime in {".mp3": "audio/mpeg", ".flac": "audio/flac", ".ogg": "audio/ogg", ".m4a": "audio/mp4"}.items():
            path = os.path.join(os.path.dirname(self.audio_path), f"clip{ext}")
            with open(path, "wb") as f:
                f.write(b"x")
            with patch("src.transcribe.requests.post") as mock_post:
                mock_post.return_value = make_response(200, {"text": "t"})
                transcribe_raw(path)
            self.assertEqual(mock_post.call_args.kwargs["files"]["file"][2], mime, ext)

    def test_video_is_not_sent_directly(self):
        path = os.path.join(os.path.dirname(self.audio_path), "clip.mp4")
        with open(path, "wb") as f:
            f.write(b"x")
        with self.assertRaises(ValueError):
            transcribe_raw(path)

    def test_clean_text_strips_timestamp_dump(self):
        dump = "Avant. [PRINT_WORDLEVEL_TIME]<00:00.0> Épargne,</00:00.5>\n<00:00.6> une</00:00.8>\n<00:00.8> question.</00:01.2> Après."

        self.assertEqual(clean_text(dump), "Avant. Épargne, une question. Après.")

    def test_format_segments_merges_speaker_turns(self):
        raw = {"segments": [
            {"text": "Bonjour.", "start": 0.2, "speaker_id": "speaker_1"},
            {"text": " Ça va.", "start": 1.6, "speaker_id": "speaker_1"},
            {"text": " Oui.", "start": 65.0, "speaker_id": "speaker_2"},
        ]}

        self.assertEqual(format_segments(raw), "[speaker_1 00:00] Bonjour. Ça va.\n[speaker_2 01:05] Oui.")

    def test_format_segments_falls_back_to_plain_text(self):
        self.assertEqual(format_segments({"text": "Salut <00:00.0>."}), "Salut .")

    def test_transcribe_raw_returns_full_response(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.return_value = make_response(200, {"text": "hi", "segments": [{"start": 0}]})
            result = transcribe_raw(self.audio_path)

        self.assertEqual(result["segments"], [{"start": 0}])

    def test_invalid_file(self):
        with self.assertRaises(FileNotFoundError):
            transcribe_audio("user/meetings/input/nonexistent.mp3")

    def test_unsupported_format(self):
        with self.assertRaises(ValueError):
            transcribe_audio(self.text_path)

    def test_missing_api_key(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            transcribe_audio(self.audio_path)

    def test_client_error_is_not_retried(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.return_value = make_response(401, {"message": "Unauthorized"})
            with self.assertRaises(requests.exceptions.HTTPError):
                transcribe_audio(self.audio_path)

        self.assertEqual(mock_post.call_count, 1)
        self.mock_sleep.assert_not_called()

    def test_server_error_is_retried(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.return_value = make_response(500, {"message": "Server error"})
            with self.assertRaises(requests.exceptions.HTTPError):
                transcribe_audio(self.audio_path)

        self.assertEqual(mock_post.call_count, 3)
        self.assertEqual(self.mock_sleep.call_count, 2)

    def test_retry_then_success(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.side_effect = [
                make_response(429, {"message": "Too many requests"}),
                make_response(200, {"text": "recovered"}),
            ]
            result = transcribe_audio(self.audio_path)

        self.assertEqual(result, "recovered")
        self.assertEqual(mock_post.call_count, 2)

    def test_connection_error_is_retried(self):
        with patch("src.transcribe.requests.post") as mock_post:
            mock_post.side_effect = requests.exceptions.ConnectionError("down")
            with self.assertRaises(requests.exceptions.ConnectionError):
                transcribe_audio(self.audio_path)

        self.assertEqual(mock_post.call_count, 3)


if __name__ == "__main__":
    unittest.main()
