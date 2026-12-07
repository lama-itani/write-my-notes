# Renders structured meeting notes as Markdown.
from src.schema import MeetingNotes

NONE = "_None stated._"


def _cell(s: str | None) -> str:
    return (s or "-").replace("|", "\\|").replace("\n", " ")


def notes_to_markdown(notes: MeetingNotes) -> str:
    lines = [f"# {notes.title}", "", "## Summary", notes.summary, "", "## Action items"]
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
    return "\n".join(lines) + "\n"
