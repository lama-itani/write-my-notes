# Tests template-driven rendering: section config, evidence toggle, footer, Word export.
import io
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import docx

from src.generate import TEMPLATE_DIR, notes_to_markdown, render_docx, render_markdown
from src.schema import ActionItem, Attendee, Decision, MeetingInfo, MeetingNotes, MeetingRecord, OpenQuestion

NOTES = MeetingNotes(
    title="Review", summary="Short summary & more.",
    action_items=[ActionItem(task="Check <app>", owner="Sam", due_date="Thursday", evidence_quote="Sam checks.")],
    decisions=[Decision(decision="Ship", evidence_quote="We ship.")],
    open_questions=[OpenQuestion(question="Who pays?", evidence_quote="Who pays for it?")],
)
INFO = MeetingInfo(
    generated_at=datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc), source_file="call.mp4",
    stt_model="stt-x", chat_model="chat-y", duration_seconds=1800,
    meeting_start=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc), meeting_start_source="file_metadata",
)


def word_text(data: bytes) -> str:
    d = docx.Document(io.BytesIO(data))
    cells = [c.text for t in d.tables for r in t.rows for c in r.cells]
    return "\n".join([p.text for p in d.paragraphs] + cells)


class TestTemplates(unittest.TestCase):
    def template_dir(self, config: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in ("notes.md.j2", "notes.docx"):
            shutil.copy(TEMPLATE_DIR / name, tmp.name)
        (Path(tmp.name) / "config.toml").write_text(config)
        return Path(tmp.name)

    def test_markdown_sections_order_and_visibility_follow_config(self):
        d = self.template_dir('sections = ["decisions", "summary"]\n[labels]\ndecisions = "Agreed"\n')
        md = render_markdown(MeetingRecord(info=INFO, notes=NOTES), d)
        self.assertLess(md.index("## Agreed"), md.index("## Summary"))
        self.assertNotIn("## Action items", md)
        self.assertNotIn("## Open questions", md)

    def test_evidence_can_be_hidden(self):
        d = self.template_dir("show_evidence = false\n")
        md = render_markdown(MeetingRecord(info=INFO, notes=NOTES), d)
        self.assertNotIn("Evidence", md)
        self.assertNotIn("We ship.", md)
        self.assertIn("| Check <app> | Sam | Thursday |", md)

    def test_footer_only_in_record_markdown(self):
        d = self.template_dir('confidentiality_footer = "Internal only"\n')
        self.assertIn("_Internal only_", render_markdown(MeetingRecord(info=INFO, notes=NOTES), d))
        self.assertNotIn("Internal only", notes_to_markdown(NOTES, d))

    def test_default_config_matches_all_sections(self):
        md = render_markdown(MeetingRecord(info=INFO, notes=NOTES))
        for heading in ("## Summary", "## Action items", "## Decisions", "## Open questions"):
            self.assertIn(heading, md)


class TestWord(unittest.TestCase):
    def test_docx_contains_details_and_notes(self):
        text = word_text(render_docx(MeetingRecord(info=INFO, notes=NOTES)))
        for expected in ("Review", "Short summary & more.", "Check <app>", "Sam", "Thursday", "Ship",
                         "Who pays?", "01 December 2026 (file metadata)", "30 min 00 s", "call.mp4", "stt-x", "chat-y"):
            self.assertIn(expected, text)
        self.assertIn("We ship.", text)
        self.assertNotIn("{{", text)
        self.assertNotIn("{%", text)

    def test_attendees_row_only_when_present(self):
        record = MeetingRecord(info=INFO, notes=NOTES)
        self.assertNotIn("Attendees", word_text(render_docx(record)))
        record.attendees = [Attendee(name="Sam"), Attendee(name="Ana")]
        self.assertIn("Attendees: Sam, Ana", word_text(render_docx(record)))

    def test_empty_notes_and_unknown_date(self):
        info = MeetingInfo(generated_at=INFO.generated_at, source_file="a.mp3", stt_model="s", chat_model="c")
        text = word_text(render_docx(MeetingRecord(info=info, notes=MeetingNotes(title="T", summary="S"))))
        self.assertIn("Date: Not specified", text)
        self.assertEqual(text.count("None stated."), 3)

    def test_word_respects_section_visibility_and_evidence_toggle(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in ("notes.md.j2", "notes.docx"):
            shutil.copy(TEMPLATE_DIR / name, tmp.name)
        (Path(tmp.name) / "config.toml").write_text('sections = ["summary", "action_items"]\nshow_evidence = false\n')
        text = word_text(render_docx(MeetingRecord(info=INFO, notes=NOTES), Path(tmp.name)))
        self.assertIn("Check <app>", text)
        self.assertNotIn("Ship", text)
        self.assertNotIn("Who pays?", text)
        self.assertNotIn("Sam checks.", text)


if __name__ == "__main__":
    unittest.main()
