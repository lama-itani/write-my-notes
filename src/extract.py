# Extracts structured meeting notes from a transcript via Mistral chat completions.
import json
import logging
import os
import re

import requests
from dotenv import load_dotenv

from src.schema import MeetingNotes, VerifyResult

load_dotenv()
logger = logging.getLogger(__name__)

BASE_URL = os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1").strip().rstrip("/")
CHAT_URL = f"{BASE_URL}/chat/completions"

SYSTEM_PROMPT = (
    "Extract meeting notes from the transcript. Use only what the transcript states. "
    "Lines may start with a speaker label like [speaker_1 00:12]; labels are not names. "
    "Every action item, decision and open question needs a verbatim evidence_quote copied "
    "from the transcript, one or two sentences, without speaker labels, timestamps or [...] "
    "elisions. Omit items you cannot quote.\n"
    "Action items: only commitments someone actually made or accepted (\"je m'en occupe\", "
    "\"je t'envoie\", \"oui\" to a request). Not ideas, suggestions, opinions, hypotheticals "
    "(\"on pourrait\", \"il faudrait\"), proposals nobody accepted, or things already done. "
    "The evidence_quote must contain the commitment itself, not only the request. "
    "Merge restatements of the same commitment into one item; do not list trivial in-meeting "
    "acts (sharing a screen, opening a slide).\n"
    "Owner: the speaker label (e.g. speaker_1) of the person who will do the task. That is the "
    "person who commits in the first person or accepts a request addressed to them. A speaker "
    "who asks or tells others to do something is NOT the owner. Use a name only if stated; "
    "otherwise null.\n"
    "Due date: copy the time expression stated for the task (e.g. 'lundi soir', 'cet "
    "après-midi', 'semaine prochaine'); otherwise null. Do not drop a stated date.\n"
    "Decisions: only a choice the group explicitly agreed and settled. Ask: did they commit, "
    "or merely propose? If anyone said it still needs approval, more people, a date, or a "
    "precondition (\"il faudrait d'abord\", \"il faut que X soit là\", \"on pourrait\"), it is "
    "NOT a decision. An agreement to hold a future meeting or workshop is not itself a "
    "decision. When unsure, record it as an open question, not a decision.\n"
    "Open questions: a substantive question about the project or next steps that was raised "
    "and is still open at the end of the meeting. Before including one, scan the rest of the "
    "transcript: if anyone gives an answer, even a partial or negative one (\"oui\", \"non\", "
    "\"c'est du ChromaDB\", \"je ne sais pas\"), the question is resolved -- exclude it. "
    "Exclude questions answered later in the "
    "meeting, rhetorical or procedural questions, and clarifications about the presentation. "
    "Prefer few; if in doubt, leave it out.\n"
    "Summary: do not present proposals as decided or scheduled."
)

VERIFY_PROMPT = (
    "You audit extracted meeting notes against the full transcript. You are given the transcript "
    "and a JSON object of candidate items grouped by category, each with a 0-based index. "
    "For every item return a verdict keep=true or keep=false, by category and index.\n"
    "decisions: keep only if the group explicitly agreed and settled it. Drop a proposal that "
    "still needs approval, more people, a date, or any precondition. Agreeing to meet later is "
    "not a decision.\n"
    "open_questions: keep only if the question is still unanswered at the end of the transcript. "
    "Drop it if anyone answers it anywhere later (even partially, or with 'je ne sais pas'), or "
    "if it is rhetorical, procedural, or a clarification about the presentation.\n"
    "Judge each item on the transcript alone; when the transcript clearly resolves it, drop it."
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", s.lower())).strip()


SPEAKER_LABEL = re.compile(r"\[speaker_?\w* \d+:\d{2}\]")


def _drop_unsupported(notes: MeetingNotes, transcript: str) -> MeetingNotes:
    # Quote must appear in transcript, ignoring speaker labels, case and punctuation.
    haystack = _norm(SPEAKER_LABEL.sub(" ", transcript))
    def supported(quote: str) -> bool:
        return _norm(SPEAKER_LABEL.sub(" ", quote)) in haystack

    kept_actions = [a for a in notes.action_items if supported(a.evidence_quote)]
    kept_decisions = [d for d in notes.decisions if supported(d.evidence_quote)]
    kept_questions = [q for q in notes.open_questions if supported(q.evidence_quote)]
    dropped = (
        (len(notes.action_items) - len(kept_actions))
        + (len(notes.decisions) - len(kept_decisions))
        + (len(notes.open_questions) - len(kept_questions))
    )
    if dropped:
        logger.warning(f"Dropped {dropped} item(s) with quotes not found in transcript")
    return notes.model_copy(
        update={"action_items": kept_actions, "decisions": kept_decisions, "open_questions": kept_questions}
    )


def _chat(system: str, user: str, schema_name: str, schema: dict) -> str:
    # One structured chat completion; returns the raw JSON content string.
    api_key = os.getenv("MISTRAL_API_KEY")
    model = os.getenv("MISTRAL_CHAT_MODEL")
    if not api_key:
        raise ValueError("MISTRAL_API_KEY not set in environment")
    if not model:
        raise ValueError("MISTRAL_CHAT_MODEL not set in environment")

    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": schema},
        },
    }
    response = requests.post(
        CHAT_URL, headers={"Authorization": f"Bearer {api_key}"}, json=payload, timeout=120
    )
    if not response.ok:
        logger.error(f"API error {response.status_code}: {response.text}")
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def verify_notes(notes: MeetingNotes, transcript: str) -> MeetingNotes:
    # Second pass: drop items the transcript resolves (answered questions, mere proposals).
    # Verify only categories prone to over-extraction; action items are left to the
    # extraction prompt, since verification tends to drop real first-person commitments.
    items = {
        "decisions": [{"index": i, "decision": d.decision, "quote": d.evidence_quote}
                      for i, d in enumerate(notes.decisions)],
        "open_questions": [{"index": i, "question": q.question, "quote": q.evidence_quote}
                           for i, q in enumerate(notes.open_questions)],
    }
    if not any(items.values()):
        return notes

    user = f"TRANSCRIPT:\n{transcript}\n\nITEMS:\n{json.dumps(items, ensure_ascii=False)}"
    try:
        content = _chat(VERIFY_PROMPT, user, "VerifyResult", VerifyResult.model_json_schema())
        result = VerifyResult.model_validate_json(content)
    except (requests.RequestException, ValueError) as e:
        logger.warning(f"Verify pass skipped: {e}")
        return notes

    def apply(current: list, verdicts: list) -> list:
        drop = {v.index for v in verdicts if not v.keep}
        for v in verdicts:
            if not v.keep:
                logger.info(f"Verify dropped item {v.index}: {v.reason}")
        return [x for i, x in enumerate(current) if i not in drop]

    return notes.model_copy(update={
        "decisions": apply(notes.decisions, result.decisions),
        "open_questions": apply(notes.open_questions, result.open_questions),
    })


def extract_notes(transcript: str, verify: bool = True) -> MeetingNotes:
    content = _chat(SYSTEM_PROMPT, transcript, "MeetingNotes", MeetingNotes.model_json_schema())
    notes = _drop_unsupported(MeetingNotes.model_validate_json(content), transcript)
    if verify:
        notes = verify_notes(notes, transcript)
    return notes
