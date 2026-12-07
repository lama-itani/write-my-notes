# Renders a MeetingRecord as Markdown or Word using the files in templates/.
import tomllib
from io import BytesIO
from pathlib import Path

from docxtpl import DocxTemplate
from jinja2 import Environment, FileSystemLoader

from src.metadata import format_duration, format_local, get_timezone
from src.schema import MeetingInfo, MeetingNotes, MeetingRecord

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
NONE = "_None stated._"
SOURCE_LABELS = {"file_metadata": "file metadata", "filename": "filename", "user": "entered by user", "teams": "Teams"}
DEFAULT_LABELS = {
    "summary": "Summary", "action_items": "Action items", "decisions": "Decisions", "open_questions": "Open questions",
}


def date_text(info: MeetingInfo) -> str:
    if not info.meeting_start:
        return "Not specified"
    return f"{format_local(info.meeting_start)} ({SOURCE_LABELS[info.meeting_start_source]})"


def duration_text(info: MeetingInfo) -> str:
    return format_duration(info.duration_seconds) if info.duration_seconds is not None else "Unknown"


def _cell(s: str | None) -> str:
    return (s or "-").replace("|", "\\|").replace("\n", " ")


def details_rows(record: MeetingRecord) -> list[tuple[str, str]]:
    info = record.info
    return [
        ("Title", info.meeting_title or record.notes.title),
        ("Meeting date", date_text(info)),
        ("Duration", duration_text(info)),
        ("Generated", format_local(info.generated_at)),
        ("Source file", info.source_file),
        ("Transcription model", info.stt_model),
        ("Notes model", info.chat_model),
    ]


def load_config(template_dir: Path = TEMPLATE_DIR) -> dict:
    config = tomllib.loads((Path(template_dir) / "config.toml").read_text(encoding="utf-8"))
    config["labels"] = {**DEFAULT_LABELS, **config.get("labels", {})}
    config.setdefault("sections", list(DEFAULT_LABELS))
    config.setdefault("show_evidence", True)
    return config


def _notes_context(notes: MeetingNotes, config: dict) -> dict:
    return {
        "title": notes.title,
        "summary": notes.summary,
        "action_items": [
            {"n": i, "task": a.task, "owner": a.owner, "due": a.due_date, "quote": a.evidence_quote}
            for i, a in enumerate(notes.action_items, 1)
        ],
        "decisions": [{"text": d.decision, "quote": d.evidence_quote} for d in notes.decisions],
        "open_questions": [{"text": q.question, "quote": q.evidence_quote} for q in notes.open_questions],
        "sections": config["sections"],
        "labels": config["labels"],
        "show_evidence": config["show_evidence"],
        "footer": (config.get("confidentiality_footer") or "").strip(),
        "none_text": NONE,
    }


def _render_md(context: dict, template_dir: Path) -> str:
    env = Environment(
        loader=FileSystemLoader(str(template_dir)), trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True
    )
    env.filters["cell"] = _cell
    return env.get_template("notes.md.j2").render(**context).rstrip("\n") + "\n"


def notes_to_markdown(notes: MeetingNotes, template_dir: Path = TEMPLATE_DIR) -> str:
    """Notes only: no details block, no footer."""
    context = _notes_context(notes, load_config(template_dir))
    return _render_md({**context, "details": None, "footer": ""}, Path(template_dir))


def render_markdown(record: MeetingRecord, template_dir: Path = TEMPLATE_DIR) -> str:
    context = _notes_context(record.notes, load_config(template_dir))
    context["title"] = record.info.meeting_title or record.notes.title
    return _render_md({**context, "details": details_rows(record)}, Path(template_dir))


def _docx_context(record: MeetingRecord, config: dict) -> dict:
    info = record.info
    context = _notes_context(record.notes, config)
    start = info.meeting_start.astimezone(get_timezone()) if info.meeting_start else None
    source = f" ({SOURCE_LABELS[info.meeting_start_source]})" if start else ""
    for key in ("action_items", "decisions", "open_questions"):
        for item in context[key]:
            item["owner"] = item.get("owner") or "-"
            item["due"] = item.get("due") or "-"
            item["quote_text"] = f"  “{item['quote']}”" if config["show_evidence"] else ""
    context.update({
        "title": info.meeting_title or record.notes.title,
        "date": f"{start.strftime('%d %B %Y')}{source}" if start else "Not specified",
        "time": start.strftime("%H:%M %Z") if start else "Not specified",
        "duration": duration_text(info),
        "generated": format_local(info.generated_at),
        "source_file": info.source_file,
        "models": f"{info.stt_model} (transcription), {info.chat_model} (notes)",
        "attendees": ", ".join(a.name for a in record.attendees),
        "show": config["sections"],
        "none_text": "None stated.",
    })
    return context


def render_docx(record: MeetingRecord, template_dir: Path = TEMPLATE_DIR) -> bytes:
    template = DocxTemplate(str(Path(template_dir) / "notes.docx"))
    template.render(_docx_context(record, load_config(template_dir)), autoescape=True)
    buffer = BytesIO()
    template.save(buffer)
    return buffer.getvalue()
