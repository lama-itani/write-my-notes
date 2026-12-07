# Streamlit UI: upload a recording -> generate notes -> show + download.
import time
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from src.generate import details_rows, render_docx
from src.schema import MeetingNotes, MeetingRecord
from src.transcribe import SUPPORTED_EXTENSIONS, VIDEO_EXTENSIONS
from webapp.service import generate_notes

UPLOAD_TYPES = sorted(ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS | VIDEO_EXTENSIONS)

CSS = """<style>
.block-container{padding-top:3rem;max-width:760px}
h1{font-size:2rem!important;letter-spacing:-.02em}
.chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.78rem;white-space:nowrap;background:#EEF2FF;color:#3730A3}
.chip.warn{background:#FEF3C7;color:#92400E}
.quote{border-left:3px solid #E7E5E4;padding-left:10px;color:#78716C;font-style:italic;font-size:.85rem;margin:4px 0 10px}
table.items{width:100%;border-collapse:collapse;font-size:.92rem}
table.items th{text-align:left;font-weight:600;color:#78716C;font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;padding:8px 10px;border-bottom:1px solid #E7E5E4}
table.items th,table.items td{border-left:none!important;border-right:none!important}
table.items{border:none!important}
table.items td{padding:10px;border-bottom:1px solid #F1F0EE;vertical-align:top}
table.items td .quote{margin:4px 0 0}
</style>"""


def _size(n: int) -> str:
    return f"{n / 1_000_000:.1f} MB" if n >= 1_000_000 else f"{n / 1000:.0f} KB"


def _duration(seconds: float) -> str:
    m, s = divmod(round(seconds), 60)
    return f"{m} min {s} s" if m else f"{s} s"


def _combine(day, clock) -> datetime | None:
    # Naive datetime; the pipeline reads it as NOTES_TIMEZONE local time.
    return datetime.combine(day, clock or datetime.min.time()) if day else None


def _action_items_table(notes: MeetingNotes) -> str:
    rows = []
    for a in notes.action_items:
        owner = f'<span class="chip">👤 {escape(a.owner)}</span>' if a.owner else '<span class="chip warn">⚠ Unassigned</span>'
        due = f'<span class="chip">📅 {escape(a.due_date)}</span>' if a.due_date else '<span style="color:#A8A29E">—</span>'
        task = f'{escape(a.task)}<div class="quote">“{escape(a.evidence_quote)}”</div>'
        rows.append(f"<tr><td>{task}</td><td>{owner}</td><td>{due}</td></tr>")
    return '<table class="items"><tr><th style="width:62%">Task</th><th>Owner</th><th>Due</th></tr>' + "".join(rows) + "</table>"


def _quoted_list(items: list[tuple[str, str]]) -> None:
    for text, quote in items:
        st.markdown(f'**{escape(text)}**<div class="quote">“{escape(quote)}”</div>', unsafe_allow_html=True)


def _details_table(record: MeetingRecord) -> str:
    rows = "".join(f"<tr><td style=\"width:30%;color:#78716C\">{escape(k)}</td><td>{escape(v)}</td></tr>" for k, v in details_rows(record))
    return f'<table class="items">{rows}</table>'


def _render_notes(name: str, markdown: str, record: MeetingRecord) -> None:
    notes = record.notes
    head, dl_md, dl_docx = st.columns([2, 1, 1], vertical_alignment="bottom")
    head.subheader(record.info.meeting_title or notes.title)
    dl_md.download_button("⬇ Markdown", markdown, file_name=f"{name}-notes.md", mime="text/markdown", use_container_width=True)
    dl_docx.download_button(
        "⬇ Word", render_docx(record), file_name=f"{name}-notes.docx", use_container_width=True,
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Action items", len(notes.action_items))
    m2.metric("Decisions", len(notes.decisions))
    m3.metric("Open questions", len(notes.open_questions))

    notes_tab, md_tab = st.tabs(["Notes", "Markdown"])
    with notes_tab:
        st.markdown(_details_table(record), unsafe_allow_html=True)
        st.write("")
        st.markdown("##### Summary")
        st.write(notes.summary)

        st.markdown("##### Action items")
        if notes.action_items:
            st.markdown(_action_items_table(notes), unsafe_allow_html=True)
        else:
            st.caption("No action items were committed to in this meeting.")

        st.markdown("##### Decisions")
        if notes.decisions:
            _quoted_list([(d.decision, d.evidence_quote) for d in notes.decisions])
        else:
            st.caption("No decisions were explicitly agreed in this meeting.")

        st.markdown("##### Open questions")
        if notes.open_questions:
            _quoted_list([(q.question, q.evidence_quote) for q in notes.open_questions])
        else:
            st.caption("No open questions left at the end of the meeting.")
    with md_tab:
        st.code(markdown, language="markdown")


def main() -> None:
    st.set_page_config(page_title="Write my notes", page_icon="📝")
    st.markdown(CSS, unsafe_allow_html=True)
    st.title("📝 Write my notes")
    st.caption("Drop in a meeting recording and get a summary, action items and open questions — each backed by a quote from the transcript.")

    with st.container(border=True):
        upload = st.file_uploader("Meeting recording", type=UPLOAD_TYPES, label_visibility="collapsed")
        info, action = st.columns([3, 1], vertical_alignment="center")
        if upload:
            icon = "🎬" if Path(upload.name).suffix.lower() in VIDEO_EXTENSIONS else "🎧"
            info.markdown(f"{icon} **{escape(upload.name)}** · {_size(upload.size)}")
        else:
            info.caption("Long recordings take a few minutes to process.")
        clicked = action.button("Generate notes", type="primary", disabled=not upload, use_container_width=True)
        with st.expander("Meeting details (optional)"):
            title = st.text_input("Title", placeholder="Leave blank to use the generated title")
            d_col, t_col = st.columns(2)
            day = d_col.date_input("Date", value=None, help="Blank = detect from file metadata or filename")
            clock = t_col.time_input("Time", value=None)

    if upload and clicked:
        st.session_state.pop("result", None)
        st.write("")
        start = time.perf_counter()
        with st.status("Working on your notes…", expanded=True) as status:
            try:
                st.session_state["result"] = generate_notes(
                    upload.name, upload.getvalue(), on_step=st.write,
                    meeting_title=title, meeting_start=_combine(day, clock),
                )
            except Exception as exc:
                status.update(label=f"Failed: {exc}", state="error", expanded=True)
            else:
                status.update(label=f"Notes ready in {_duration(time.perf_counter() - start)}", state="complete", expanded=False)

    if "result" in st.session_state:
        _render_notes(*st.session_state["result"])