# Transcribes an audio file to text via the Mistral speech-to-text API.
import os
import re
import time
import requests
import logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_URL = os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1").strip().rstrip("/")
MISTRAL_API_URL = f"{BASE_URL}/audio/transcriptions"
STT_MODEL = os.getenv("MISTRAL_STT_MODEL", "voxtral-mini-transcribe-2602").strip()
SUPPORTED_EXTENSIONS = {'.mp3', '.wav', '.ogg', '.m4a', '.flac'}
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.mkv', '.webm'}  # audio is extracted before transcription
MIME_TYPES = {
    '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4', '.flac': 'audio/flac',
}

def transcribe_raw(file_path: str) -> dict:
    start_time = time.time()

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    path = Path(file_path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {path.suffix}")

    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise ValueError("MISTRAL_API_KEY not set in environment")

    headers = {"Authorization": f"Bearer {api_key}"}

    max_retries = 3
    for attempt in range(max_retries):
        try:
            with open(file_path, "rb") as f:
                files = {"file": (os.path.basename(file_path), f, MIME_TYPES[path.suffix.lower()])}
                data = {"model": STT_MODEL, "diarize": "true", "timestamp_granularities": "segment"}
                response = requests.post(MISTRAL_API_URL, headers=headers, files=files, data=data, timeout=120)
                if not response.ok:
                    logger.error(f"API error {response.status_code}: {response.text}")
                response.raise_for_status()
                result = response.json()
                logger.info(f"API response status: {response.status_code}")
                processing_time = time.time() - start_time
                logger.info(f"Processing time: {processing_time:.2f}s")
                return result
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            # Client errors (401, 422, ...) won't succeed on retry; 408/429 are transient.
            if status is not None and 400 <= status < 500 and status not in (408, 429):
                raise
            logger.warning(f"Attempt {attempt + 1} failed: {str(e)}")
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)
        except requests.exceptions.RequestException as e:
            logger.warning(f"Attempt {attempt + 1} failed: {str(e)}")
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)

    raise RuntimeError("Max retries exceeded")


_TIME_TAG = re.compile(r"</?\d{2}:\d{2}\.\d>")


def clean_text(text: str) -> str:
    # Strip the word-level timestamp dump the API sometimes leaks into the text.
    text = text.replace("[PRINT_WORDLEVEL_TIME]", " ")
    return re.sub(r"\s+", " ", _TIME_TAG.sub(" ", text)).strip()


def format_segments(raw: dict) -> str:
    # One line per speaker turn: "[speaker_1 00:12] text". Falls back to plain text.
    segments = raw.get("segments") or []
    if not segments:
        return clean_text(raw.get("text", ""))
    turns: list[list] = []
    for s in segments:
        speaker = s.get("speaker_id") or "speaker"
        if turns and turns[-1][0] == speaker:
            turns[-1][2].append(s["text"].strip())
        else:
            turns.append([speaker, int(s["start"]), [s["text"].strip()]])
    return "\n".join(f"[{sp} {t // 60:02d}:{t % 60:02d}] {' '.join(parts)}" for sp, t, parts in turns)


def transcribe_audio(file_path: str) -> str:
    return clean_text(transcribe_raw(file_path).get("text", ""))