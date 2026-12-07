# Tests extract_notes: request, schema validation and unsupported-quote filtering (mocked).
import json
import os
import unittest
from unittest.mock import patch

import requests

from src.extract import CHAT_URL, extract_notes, verify_notes
from src.schema import MeetingNotes, OpenQuestion

TRANSCRIPT = "We agreed to ship on Friday. I'll check with the app team, on Thursday."


def make_response(status_code=200, body=None):
    response = requests.Response()
    response.status_code = status_code
    response.encoding = "utf-8"
    response._content = json.dumps(body if body is not None else {}).encode("utf-8")
    return response


def chat_response(notes: dict):
    return make_response(200, {"choices": [{"message": {"content": json.dumps(notes)}}]})


def notes_body(**overrides):
    body = {
        "title": "T",
        "summary": "S",
        "action_items": [],
        "decisions": [],
        "open_questions": [],
    }
    body.update(overrides)
    return body


class TestExtract(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"MISTRAL_API_KEY": "test_key", "MISTRAL_CHAT_MODEL": "test-model"})
        env.start()
        self.addCleanup(env.stop)

    def test_valid_notes(self):
        body = notes_body(
            action_items=[{"task": "Check", "owner": None, "due_date": "Thursday",
                           "evidence_quote": "I'll check with the app team, on Thursday."}],
            decisions=[{"decision": "Ship Friday", "evidence_quote": "We agreed to ship on Friday."}],
        )
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(TRANSCRIPT, verify=False)

        self.assertEqual(notes.action_items[0].due_date, "Thursday")
        self.assertEqual(len(notes.decisions), 1)
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], CHAT_URL)
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer test_key"})
        self.assertEqual(kwargs["json"]["model"], "test-model")
        self.assertEqual(kwargs["json"]["response_format"]["type"], "json_schema")

    def test_quote_match_ignores_case_and_punctuation(self):
        body = notes_body(decisions=[{"decision": "Ship", "evidence_quote": "we agreed to ship on friday"}])
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(TRANSCRIPT, verify=False)

        self.assertEqual(len(notes.decisions), 1)

    def test_quote_spanning_speaker_labels_is_kept(self):
        transcript = "[speaker_1 00:01] We agreed to ship\n[speaker_2 00:05] on Friday. Yes."
        body = notes_body(decisions=[{"decision": "Ship", "evidence_quote": "We agreed to ship on Friday."}])
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(transcript, verify=False)

        self.assertEqual(len(notes.decisions), 1)

    def test_labels_inside_quote_are_ignored(self):
        transcript = "[speaker_1 00:01] We agreed to ship\n[speaker_2 00:05] on Friday. Yes."
        quote = "[speaker_1 00:01] We agreed to ship [speaker_2 00:05] on Friday."
        body = notes_body(decisions=[{"decision": "Ship", "evidence_quote": quote}])
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(transcript, verify=False)

        self.assertEqual(len(notes.decisions), 1)

    def test_unsupported_quotes_are_dropped(self):
        body = notes_body(
            action_items=[{"task": "Invented", "evidence_quote": "Alice will fund the project."}],
            decisions=[
                {"decision": "Real", "evidence_quote": "We agreed to ship on Friday."},
                {"decision": "Invented", "evidence_quote": "We agreed to cancel."},
            ],
        )
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(TRANSCRIPT, verify=False)

        self.assertEqual(notes.action_items, [])
        self.assertEqual([d.decision for d in notes.decisions], ["Real"])

    def test_open_questions_without_supported_quote_are_dropped(self):
        transcript = "Who pays for the hosting? We agreed to ship on Friday."
        body = notes_body(open_questions=[
            {"question": "Who pays?", "evidence_quote": "Who pays for the hosting?"},
            {"question": "Invented", "evidence_quote": "When is the audit?"},
        ])
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(body)
            notes = extract_notes(transcript, verify=False)

        self.assertEqual([q.question for q in notes.open_questions], ["Who pays?"])

    def test_verify_drops_resolved_items(self):
        notes = MeetingNotes(
            title="T", summary="S",
            open_questions=[
                OpenQuestion(question="Answered later?", evidence_quote="q1"),
                OpenQuestion(question="Still open?", evidence_quote="q2"),
            ],
        )
        verdict = {"open_questions": [
            {"index": 0, "keep": False, "reason": "answered at 14:59"},
            {"index": 1, "keep": True, "reason": "never answered"},
        ]}
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response(verdict)
            out = verify_notes(notes, "the transcript")

        self.assertEqual([q.question for q in out.open_questions], ["Still open?"])

    def test_verify_noop_when_no_items(self):
        notes = MeetingNotes(title="T", summary="S")
        with patch("src.extract.requests.post") as mock_post:
            out = verify_notes(notes, "the transcript")

        mock_post.assert_not_called()
        self.assertEqual(out, notes)

    def test_verify_failure_leaves_notes_unchanged(self):
        notes = MeetingNotes(
            title="T", summary="S",
            open_questions=[OpenQuestion(question="Q", evidence_quote="q")],
        )
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = make_response(500, {"message": "boom"})
            out = verify_notes(notes, "the transcript")

        self.assertEqual(len(out.open_questions), 1)

    def test_extract_runs_verify_by_default(self):
        extract_body = notes_body(open_questions=[
            {"question": "Answered?", "evidence_quote": "We agreed to ship on Friday."},
        ])
        verdict = {"open_questions": [{"index": 0, "keep": False, "reason": "resolved"}]}
        with patch("src.extract.requests.post") as mock_post:
            mock_post.side_effect = [chat_response(extract_body), chat_response(verdict)]
            notes = extract_notes(TRANSCRIPT)

        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(notes.open_questions, [])

    def test_missing_api_key(self):
        with patch.dict(os.environ, {"MISTRAL_CHAT_MODEL": "m"}, clear=True), self.assertRaises(ValueError):
            extract_notes(TRANSCRIPT)

    def test_missing_model(self):
        with patch.dict(os.environ, {"MISTRAL_API_KEY": "k"}, clear=True), \
                patch("src.extract.load_dotenv"), self.assertRaises(ValueError):
            extract_notes(TRANSCRIPT)

    def test_api_error_raises(self):
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = make_response(401, {"message": "Unauthorized"})
            with self.assertRaises(requests.exceptions.HTTPError):
                extract_notes(TRANSCRIPT)

    def test_invalid_schema_raises(self):
        with patch("src.extract.requests.post") as mock_post:
            mock_post.return_value = chat_response({"title": "only a title"})
            with self.assertRaises(ValueError):
                extract_notes(TRANSCRIPT)


if __name__ == "__main__":
    unittest.main()
