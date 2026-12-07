# Renders structured meeting notes as Markdown.
from src.metadata import format_duration, format_local
from src.schema import MeetingNotes, MeetingRecord

NONE = "_None stated._"
SOURCE_LABELS = {"file_metadata": "file metadata", "filename": "filename", "user": "entered by user", "teams": "Teams"}


def date_text(info) -> str:
    if not info.meeting_start:
        return "Not specified"
    return f"{format_local(info.meeting_start)} ({SOURCE_LABELS[info.meeting_start_source]})"


def duration_text(info) -> str:
    return format_duration(info.duration_seconds) if info.duration_seconds is not None else "Unknown"


def _cell(s: str | None) -> str:
    return (s or "-").replace("|", "\\|").replace("\n", " ")


def notes_to_markdown(notes: MeetingNotes) -> str:
    return "\n".join([f"# {notes.title}", ""] + _sections(notes)) + "\n"


def details_rows(record: MeetingRecord) -> list[tuple[str, str]]:
    info = record.info
    title = info.meeting_title or record.notes.title
    return [
        ("Title", title),
        ("Meeting date", date_text(info)),
        ("Duration", duration_text(info)),
        ("Generated", format_local(info.generated_at)),
        ("Source file", info.source_file),
        ("Transcription model", info.stt_model),
        ("Notes model", info.chat_model),
    ]


def record_to_markdown(record: MeetingRecord) -> str:
    title = record.info.meeting_title or record.notes.title
    rows = details_rows(record)
    details = ["| Detail | Value |", "|---|---|"] + [f"| {k} | {_cell(v)} |" for k, v in rows]
    return "\n".join([f"# {title}", ""] + details + [""] + _sections(record.notes)) + "\n"


def _sections(notes: MeetingNotes) -> list[str]:
    lines = ["## Summary", notes.summary, "", "## Action items"]
    if notes.action_items:
        lines += ["| Task | Owner | Due |", "|---|---|---|"]
        lines += [f"| {_cell(a.task)} | {_cell(a.owner)} | {_cell(a.due_date)} |" for a in notes.action_items]
        lines += ["", "Evidence:"] + [f"- {a.task}: \"{a.evidence_quote}\"" for a in notes.action_items]
    else:
        lines.append(NONE)

    lines += ["", "## Decisions"]
    if notes.decisions:
        for d in notes.decisions:
            lines += [f"- {d.decision}", f"  - Evidence: \"{d.evidence_quote}\""]
    else:
        lines.append(NONE)

    lines += ["", "## Open questions"]
    if notes.open_questions:
        for q in notes.open_questions:
            lines += [f"- {q.question}", f"  - Evidence: \"{q.evidence_quote}\""]
    else:
        lines.append(NONE)
    return lines
