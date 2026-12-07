# Plan v2: richer notes (meeting info, video, Teams attendees, company template)

Builds on `plan.md` (v1: audio -> transcript -> notes -> Streamlit, deployed as a Cloudera AI Application, Python 3.13 runtime).
Goal: make the output a proper company meeting record **before** tuning prompts on real audio, so tuning targets the final format.

## Working rules (same as v1)
- One phase at a time. Before each phase: say which files change and how, wait for approval.
- Keep the existing style: small modules, one-line comments, `unittest` tests with mocked APIs. All current tests must still pass.
- Don't invent formats. Where a real sample file is needed (Teams transcript, attendance CSV), ask for one before writing the parser.
- No new paid services or system packages. Everything must `pip install` on the Cloudera runtime (no `apt`).

## Design decisions
1. **LLM output schema stays separate from metadata.** `MeetingNotes` (in `src/schema.py`) remains what the LLM fills. The LLM must never invent dates, durations or attendees.
   Add a wrapper built by the pipeline, not the LLM:
   ```python
   class Attendee(BaseModel):
       name: str
       email: str | None = None
       speaker_label: str | None = None   # e.g. "speaker_1" once mapped
       joined: bool | None = None         # from attendance report, if any

   class MeetingInfo(BaseModel):
       meeting_title: str | None = None   # user override, else notes.title
       meeting_start: datetime | None = None
       meeting_start_source: Literal["file_metadata", "filename", "user", "teams"] | None = None
       duration_seconds: float | None = None
       generated_at: datetime
       source_file: str
       stt_model: str
       chat_model: str
       transcript_source: Literal["mistral_stt", "teams_vtt"]

   class MeetingRecord(BaseModel):
       info: MeetingInfo
       attendees: list[Attendee] = []
       notes: MeetingNotes
   ```
2. **Files on disk:** keep `output/<name>/notes.json` as is; add `output/<name>/meeting.json` (the full `MeetingRecord`). `results/<name>/` gets `notes.md` and `notes.docx`.
3. **Timezone:** store datetimes timezone-aware; display in `NOTES_TIMEZONE` env var (default `Europe/Paris`) via `zoneinfo`.
4. **Rendering goes through templates** (phase 5). Until then, extend `src/generate.py` directly.

---

## Phase 1: Meeting info header
**What:** every note starts with a details block: meeting title, date/time, duration, generated-on, source file, models.

- New `src/metadata.py`:
  - `probe_media(path) -> dict` returning `duration_seconds` and `creation_time` (if present).
    Use the ffmpeg binary from the `imageio-ffmpeg` pip package (`imageio_ffmpeg.get_ffmpeg_exe()`), run `ffmpeg -i <file>` and parse `Duration:` and `creation_time` from stderr. No ffprobe (not bundled).
  - `date_from_filename(name) -> datetime | None`: parse common patterns (`2026-12-07`, `20261207_1430`, Teams-style `Meeting in _General_-20261207_143012-Meeting Recording`). Unit-test each pattern.
  - `build_info(...) -> MeetingInfo`: priority user > teams > file_metadata > filename; record the source.
  - Fallback for duration: last segment `end` in `transcription.json` (Mistral STT response).
- `src/run.py`: `run()` accepts optional `meeting_title`, `meeting_start`; builds `MeetingRecord`, writes `meeting.json`, renders from the record. Keep `python -m src.run <file>` working with no extra args.
- `src/generate.py`: `record_to_markdown(record)` adds a details table at the top; keep `notes_to_markdown` as an internal piece.
- `webapp/service.py`: return the `MeetingRecord` (adjust tuple; update `test_service.py`).
- `webapp/ui.py`: optional "Meeting details" expander before Generate: title text input, date + time inputs (blank = auto-detect). Show the details block above the summary, with the source of the date as a small caption (e.g. "date from file metadata").
- `requirements.txt`: add `imageio-ffmpeg` (pinned).
- Tests: `tests/test_metadata.py` (stderr parsing with fixture strings, filename patterns, priority rules); update `test_generate.py`, `test_run.py`, `test_service.py`.

**Done when:** uploading an `.m4a` with a creation date shows that date; uploading without one shows the user-entered date or "Not specified"; generated-on and duration always shown.

## Phase 2: Accept video files
**What:** upload `.mp4`, `.mov`, `.mkv`, `.webm` (Teams recordings are `.mp4`).

- New `src/media.py`: `to_audio(path) -> Path` — if video (or audio > ~100 MB), extract mono 16 kHz audio with the `imageio-ffmpeg` binary to `input/<name>.ogg` (or `.mp3`). Keeps uploads under the Voxtral limits noted in v1 (60 min, 500 MB).
- `src/transcribe.py`: keep `SUPPORTED_EXTENSIONS` for audio; add `VIDEO_EXTENSIONS`; send the correct MIME type per extension instead of always `audio/mpeg`.
- `src/run.py`: call `to_audio` first; probe metadata on the **original** file (video files carry `creation_time`).
- `webapp/ui.py`: accept both lists; icon 🎬 for video.
- `.streamlit/config.toml`: add `[server] maxUploadSize = 2000` (MB) — default 200 MB is too small for video.
- Recordings over 60 min: show a clear error for now ("over 60 min not supported yet"); chunking is out of scope.
- Tests: mock `subprocess.run`; check command args, output path, error on ffmpeg failure.

**Done when:** a Teams `.mp4` produces notes; a 60+ min file fails with a readable message.

## Phase 3: Teams transcript upload (real speaker names)
**What:** optional second upload: the Teams transcript `.vtt`. If present, use it instead of Mistral STT — it already has speaker names.

- **First ask the user for a real `.vtt` sample** (can be anonymised). Expected shape is WebVTT cues with `<v Speaker Name>text</v>`; confirm against the sample.
- New `src/teams.py`: `parse_vtt(text) -> list[segment]` producing the same segment shape as Mistral STT (`speaker_id`, `start`, `end`, `text`), so `format_segments()` works unchanged. Merge consecutive cues from the same speaker (already done by `format_segments`).
- `src/run.py`: if a VTT is given, skip `transcribe_raw`, save the parsed result as `transcription.json`, set `info.transcript_source = "teams_vtt"`, add each distinct speaker as an `Attendee` with `speaker_label = name`.
- **Prompt + quote check must handle names.** Today:
  - `SYSTEM_PROMPT` says labels look like `[speaker_1 00:12]` and "labels are not names".
  - `SPEAKER_LABEL` regex in `src/extract.py` is `\[speaker_?\w* \d+:\d{2}\]` — it will **not** strip `[Sarah Dupont 00:12]`, so `_drop_unsupported` could wrongly drop items.
  Change the regex to match any `[<label> mm:ss]` at line start (e.g. `^\[[^\]\n]+ \d+:\d{2}\]` with `re.M`), and make the prompt line about labels conditional: when the transcript is from Teams, labels **are** names and owners should use them. Add tests for both label styles.
- UI: "Teams transcript (optional, .vtt)" uploader next to the recording uploader. With a VTT, the recording itself becomes optional (still used for duration/date if given).

**Done when:** a Teams recording + VTT gives notes whose action-item owners are real names, and the existing speaker_N tests still pass.

## Phase 4: Attendees and speaker naming (any platform)
**What:** an attendee list in the notes, and real names instead of `speaker_N` when there is no Teams transcript.

- Inputs (all optional), in the "Meeting details" expander:
  - Text area: paste attendees (one per line, `Name <email>` or `Name`) — e.g. copied from the calendar invite.
  - Upload: Teams attendance report (`.csv`). **Ask for a real sample first** — Teams exports are often UTF-16, tab-separated, with several sections (summary, participants, activities). Parser must find the participants header row, not assume row 1.
- New `src/attendees.py`: `parse_pasted(text)`, `parse_attendance_csv(bytes)` -> `list[Attendee]`; dedupe by email, else by normalised name.
- Speaker mapping (only when transcript labels are `speaker_N` and an attendee list exists):
  - New LLM call in `src/extract.py` (`suggest_speaker_names(transcript, attendees)`), structured output `{speaker_label: name | null}` with an `evidence_quote` (e.g. a self-introduction). Null when unsure — never guess.
  - UI: after notes are generated, a small `st.data_editor` table "Who is who?" (speaker label, suggested name dropdown from attendees, a sample line they said). On confirm, rewrite owners in the record (`speaker_1` -> name) and re-render. **No re-extraction needed.**
- Rendering: "Attendees" section after the details block; mark who spoke (has a `speaker_label`) and, with an attendance report, who was invited but did not join.
- Tests: parsers with fixture files in `tests/fixtures/`; owner rewrite; mapping call mocked.

**Done when:** pasting 4 names and confirming the mapping shows names as owners and an attendee list in the Markdown download.

## Phase 5: Company template + Word export
**What:** branded notes the team can forward as a Word file.

- New `templates/` folder:
  - `templates/config.toml` (read with stdlib `tomllib`): company name, logo path, colours, which sections to show and their order/labels, confidentiality footer text.
  - `templates/notes.md.j2`: Jinja2 template for Markdown (replaces hard-coded strings in `generate.py`).
  - `templates/notes.docx`: Word template with company styles, logo, header/footer, filled with `docxtpl` (Jinja tags inside Word).
- `src/generate.py`: `render_markdown(record, template_dir)`, `render_docx(record, template_dir) -> bytes`. Keep evidence quotes (they are the product's trust feature) but allow `show_evidence = false` in config.
- UI: two download buttons (Markdown, Word). PDF is out of scope for now (needs LibreOffice/system libs on Cloudera); users can save the Word file as PDF.
- `requirements.txt`: add `jinja2`, `docxtpl` (pinned).
- Tests: render with a minimal test template; check sections present/absent per config; docx opens with `python-docx` and contains the title and an action item.
- Provide a simple default template; the user will swap in the real company logo/styles.

**Done when:** downloaded `.docx` opens in Word with logo, details block, attendees, summary, action items table, decisions, open questions.

## Phase 6 (optional, if time): edit before export
- Show action items in `st.data_editor` (task, owner dropdown from attendees, due date) and let users delete wrong decisions/questions. Downloads use the edited record; save edits as `meeting.edited.json` so the original LLM output stays for tuning/evaluation.

## Out of scope for v2 (noted for later)
- Microsoft Graph API (auto-fetch recordings, transcripts, attendance) — needs Azure app registration + admin consent.
- Glossary of company terms for transcription/extraction (v1 "Known": Cloudera, Solr, NameNode mangled).
- Meeting history page, pushing action items to Jira/Planner, chunking for > 60 min, PDF export.

## After v2
Update `plan.md` status, then start the averaging/gold-scoring harness on real recordings (v1 "Later"), now including owner-name accuracy.
