# Plan: meeting audio to notes (Mistral, Cloudera Workbench)

Scope now: upload audio locally, save results locally. Batch, data lake, scheduling come later. Original: `original-plan.md`.

## Working rules
- Small steps: say what will be applied, wait for approval.
- Concise; one-line comments. Don't invent; say when unknown.

## Decisions
- Structured extraction, not a chat agent (one transcript in, one validated document out).
- One generic notes structure; action items first.
- Every action item, decision and open question carries a verbatim quote; items whose quote is not in the transcript are dropped (speaker labels ignored in the check).
- Owner/due date null unless the transcript states them.

## Layout
```
user/meetings/
  input/<name>.mp3
  output/<name>/   transcription.json, transcript.txt, notes.json   (intermediate)
  results/<name>/  notes.md                                         (final)
  gold/<name>.json gold key for scoring
```
Run (venv `demo-notes`): `python -m src.run user/meetings/input/<name>.mp3`
Tests: `python -m unittest tests.test_transcribe tests.test_extract tests.test_generate tests.test_run tests.test_service tests.test_metadata tests.test_media tests.test_templates` (75 passing)
`.env`: `MISTRAL_API_KEY`, `MISTRAL_CHAT_MODEL` (optional `MISTRAL_BASE_URL`, `MISTRAL_STT_MODEL`).

## Status
| Step | File | State |
|---|---|---|
| Transcribe | src/transcribe.py | Done: diarized `[speaker_N mm:ss]` turns |
| Schema | src/schema.py | Done: notes + verify verdicts |
| Extract | src/extract.py | Done: v4 prompt (commitments only, owner from label, keep stated dates) + verify pass (decisions + open questions) |
| Markdown | src/generate.py | Done; open questions show their quote |
| Runner | src/run.py | Done; run end to end on 30-min and 57-min samples. v2: probes original file, writes meeting.json, rejects > 60 min |
| Meeting info (v2 P1) | src/metadata.py, src/schema.py, src/generate.py | Done: details block (title, date + source, duration, generated, file, models); validated on Cloudera |
| Templates + Word (v2 P5) | templates/, src/generate.py, scripts/build_notes_template.py | Done locally: Markdown via notes.md.j2 + config.toml; Word via docxtpl from the Cloudera template (templates/notes.docx); not yet opened in Word / validated on Cloudera |
| Video input (v2 P2) | src/media.py, src/transcribe.py | Done locally: .mp4/.mov/.mkv/.webm -> mono 16 kHz FLAC via imageio-ffmpeg; not yet validated on Cloudera |

## Known
- Word template: `templates/Cloudera_template.docx` is the original layout; `python -m scripts.build_notes_template` regenerates `templates/notes.docx` (tags) from it. Fields with no data (location, facilitator, note taker, absent, agenda, key discussion points, status, next meeting) are dropped, not invented. Section order in Word is set in the .docx; config.toml only hides/shows sections there.
- Video: audio extracted to FLAC (~130 MB/hour; Opus would be ~10x smaller but needs libopus in the Linux ffmpeg build, unconfirmed). Recordings > 60 min are rejected; no chunking. Uploads up to 2000 MB (`.streamlit/config.toml`).
- Structured output via `response_format` JSON schema over REST.
- Voxtral limits: 60 min, 500 MB, 65k-token context. 57-min file is near the cap; chunking needed beyond 60 min.
- Verify pass is scoped to decisions + open questions; applied to action items it drops real first-person commitments.
- Extraction varies run to run even at temperature=0 (open-question count swung 4/3/0). Single-run gold scoring is noisy.

## Open
- Workbench egress to Mistral and data-privacy approval: unknown.
- Workbench Python vs local 3.14; `requirements.txt` unpinned, duplicate `dotenv`.
- Domain terms mangled in transcription (Cloudera, Solr, NameNode); no vocabulary hint confirmed.

## Next (pending approval)
Get the pipeline running in Cloudera Workbench with a UI.
1. Streamlit app: upload mp3 -> run `src.run` -> show notes.md + download. Build and test locally first.
2. Deploy as a Cloudera AI Application. Blockers to confirm first: egress to Mistral + data-privacy approval; Workbench Python version; `requirements.txt` pinned.

Later (deferred): averaging harness to score prompt changes against `gold/real-audio.json` past the run-to-run variance.
