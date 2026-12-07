# Defines the structured meeting-notes model used for extraction and rendering.
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ActionItem(BaseModel):
    task: str
    owner: str | None = Field(
        None, description="Speaker label if they commit in the first person, name if stated, else null."
    )
    due_date: str | None = Field(None, description="Null unless explicitly stated.")
    evidence_quote: str = Field(description="Verbatim transcript excerpt supporting this item.")


class Decision(BaseModel):
    decision: str
    evidence_quote: str = Field(description="Verbatim transcript excerpt supporting this decision.")


class OpenQuestion(BaseModel):
    question: str
    evidence_quote: str = Field(description="Verbatim transcript excerpt where the question is raised.")


class MeetingNotes(BaseModel):
    title: str
    summary: str = Field(description="3-5 sentences.")
    action_items: list[ActionItem] = []
    decisions: list[Decision] = []
    open_questions: list[OpenQuestion] = []


class ItemVerdict(BaseModel):
    index: int = Field(description="0-based index of the item within its category.")
    keep: bool
    reason: str = Field(description="Short justification for the verdict.")


class VerifyResult(BaseModel):
    action_items: list[ItemVerdict] = []
    decisions: list[ItemVerdict] = []
    open_questions: list[ItemVerdict] = []


class Attendee(BaseModel):
    name: str
    email: str | None = None
    speaker_label: str | None = None
    joined: bool | None = None


class MeetingInfo(BaseModel):
    # Built by the pipeline, never by the LLM.
    meeting_title: str | None = None
    meeting_start: datetime | None = None
    meeting_start_source: Literal["file_metadata", "filename", "user", "teams"] | None = None
    duration_seconds: float | None = None
    generated_at: datetime
    source_file: str
    stt_model: str
    chat_model: str
    transcript_source: Literal["mistral_stt", "teams_vtt"] = "mistral_stt"


class MeetingRecord(BaseModel):
    info: MeetingInfo
    attendees: list[Attendee] = []
    notes: MeetingNotes
