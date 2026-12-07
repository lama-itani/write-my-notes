# Tests Markdown rendering of meeting notes.
import unittest

from src.generate import notes_to_markdown
from src.schema import ActionItem, Decision, MeetingNotes, OpenQuestion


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


if __name__ == "__main__":
    unittest.main()
