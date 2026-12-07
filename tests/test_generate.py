# Tests Markdown rendering of meeting notes.
import unittest

from datetime import datetime, timezone

from src.generate import notes_to_markdown, record_to_markdown
from src.schema import ActionItem, Decision, MeetingInfo, MeetingNotes, MeetingRecord, OpenQuestion


class TestGenerate(unittest.TestCase):
    def test_full_notes(self):
        notes = MeetingNotes(
            title="Review",
            summary="Short summary.",
            action_items=[ActionItem(task="Check app", owner="Sam", due_date="Thursday", evidence_quote="Sam checks.")],
            decisions=[Decision(decision="Ship", evidence_quote="We ship.")],
            open_questions=[OpenQuestion(question="Who pays?", evidence_quote="Who pays for it?")],
        )
        md = notes_to_markdown(notes)

        self.assertIn("# Review", md)
        self.assertIn("Short summary.", md)
        self.assertIn("| Check app | Sam | Thursday |", md)
        self.assertIn('"Sam checks."', md)
        self.assertIn("- Ship", md)
        self.assertIn('Evidence: "We ship."', md)
        self.assertIn("- Who pays?", md)
        self.assertIn('Evidence: "Who pays for it?"', md)
        self.assertNotIn("None stated", md)

    def test_empty_sections(self):
        md = notes_to_markdown(MeetingNotes(title="T", summary="S"))

        self.assertEqual(md.count("_None stated._"), 3)

    def test_null_owner_and_due_render_as_dash(self):
        notes = MeetingNotes(
            title="T", summary="S",
            action_items=[ActionItem(task="Do it", evidence_quote="q")],
        )

        self.assertIn("| Do it | - | - |", notes_to_markdown(notes))

    def test_pipe_and_newline_are_escaped_in_table(self):
        notes = MeetingNotes(
            title="T", summary="S",
            action_items=[ActionItem(task="a|b\nc", evidence_quote="q")],
        )
        md = notes_to_markdown(notes)

        self.assertIn("| a\\|b c | - | - |", md)


def make_record(**info_kw):
    info = MeetingInfo(
        generated_at=datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc), source_file="call.mp3",
        stt_model="stt-x", chat_model="chat-y", duration_seconds=1800, **info_kw,
    )
    return MeetingRecord(info=info, notes=MeetingNotes(title="Weekly", summary="S"))


class TestRecordMarkdown(unittest.TestCase):
    def test_details_block_with_date_source(self):
        md = record_to_markdown(make_record(
            meeting_start=datetime(2026, 12, 7, 13, 30, tzinfo=timezone.utc), meeting_start_source="file_metadata"))
        self.assertTrue(md.startswith("# Weekly\n"))
        self.assertIn("| Meeting date | 2026-12-07 14:30 (file metadata) |", md)
        self.assertIn("| Duration | 30 min 00 s |", md)
        self.assertIn("| Generated | 2026-12-07 16:00 |", md)
        self.assertIn("| Source file | call.mp3 |", md)
        self.assertIn("| Transcription model | stt-x |", md)
        self.assertIn("| Notes model | chat-y |", md)
        self.assertLess(md.index("| Detail"), md.index("## Summary"))

    def test_not_specified_and_title_override(self):
        md = record_to_markdown(make_record(meeting_title="My title"))
        self.assertIn("| Meeting date | Not specified |", md)
        self.assertIn("# My title", md)
        self.assertIn("| Title | My title |", md)


if __name__ == "__main__":
    unittest.main()
