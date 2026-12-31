# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The real app for the browser tests, without anything that needs an account,
a download or this computer's own setup.

Stand-ins: the AI (a small server that answers like Ollama and OpenAI), the
database of the Songs Library (SQLite in memory), poppler (a drawn score) and
the whisper transcription of a video (the lyrics themselves are the words).
backend/.env is not read, and files go to a temporary folder.
"""
import base64
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import wave
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dotenv
from fastapi import Form

dotenv.load_dotenv = lambda *args, **kwargs: False
for name in list(os.environ):
    if name.startswith(("OLLAMA_", "LLM_")) or name.endswith("_API_KEY") or name == "K_SERVICE":
        del os.environ[name]

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

MODEL = "stand-in:latest"
# Verses on each page of the score. The pages differ in width, so that a cut-out
# picture shows which page it came from.
SCORE = {
    1000: [["Words of the first page", "with two rows of music"]],
    1300: [["Words of the second page", "with two rows as well"]],
}


class Models(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self, answer: dict) -> None:
        body = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._reply({"models": [{"name": MODEL}]})

    def do_POST(self) -> None:
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            self._reply({"capabilities": ["completion", "vision"]})
            return
        content = asked["messages"][0]["content"]
        # The tests read here which model was asked.
        text = f"Answer of {asked['model']}" if isinstance(content, str) else _read_score(content)
        self._reply({
            "id": "1", "object": "chat.completion", "created": 0, "model": asked["model"],
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": text}}],
        })

    def log_message(self, *args) -> None:
        pass


def _read_score(content: list[dict]) -> str:
    from PIL import Image

    data = content[0]["image_url"]["url"].split(",", 1)[1]
    width = Image.open(io.BytesIO(base64.b64decode(data))).width
    verses = [{"number": i, "lines": lines} for i, lines in enumerate(SCORE[width], start=1)]
    return json.dumps({"language": "en", "verses": verses})


def _draw_score(*args, **kwargs) -> list:
    """Stands in for poppler: the staff lines of each page, drawn the way a
    real scan looks — uneven spacing, lines that wander a little, margins
    that differ from system to system — and still crisp for the line
    detector. The seed keeps every test run the same score."""
    import random

    from PIL import Image, ImageDraw

    rng = random.Random(20261231)
    pages = []
    for width in SCORE:
        page = Image.new("RGB", (width, 1400), "white")
        draw = ImageDraw.Draw(page)
        for top in (200, 700):
            top += rng.randint(-20, 20)
            margin = rng.randint(60, 83)
            spacing = rng.randint(11, 14)
            for line in range(5):
                y = top + line * spacing + rng.randint(-1, 1)
                draw.line([(margin, y), (width - margin, y)], fill="black", width=2)
        pages.append(page)
    return pages


# What is sung to lyrics that differ from it, fed by /e2e/plant-video.
_HEARD: dict[str, str] = {}


def _fake_transcribe(audio_path, language=None, on_progress=None, initial_prompt=None):
    """Stands in for faster-whisper, which the browser tests do not install:
    the lyrics the user gave are the transcript — one word per second."""
    from app.services.video_service import WhisperWord

    words = []
    at = 0.0
    lyrics = initial_prompt or ""
    for token in _HEARD.get(lyrics, lyrics).split():
        words.append(WhisperWord(text=token, start=at, end=at + 1.0))
        at += 1.0
    return words, max(at, 1.0)


def _silent_wav(seconds: float = 2.0, rate: int = 8000) -> bytes:
    """A real, tiny WAV file so the browser's audio player has something to decode."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


# Titles whose render must fail, fed by /e2e/fail-render: the browser tests
# check what a failed render leaves behind.
_FAIL_TITLES: set[str] = set()
# Titles whose render waits, fed by /e2e/hold-render: a real render takes
# minutes, and the tests change things on the page meanwhile.
_HELD: dict[str, threading.Event] = {}
# The backgrounds of the last render of a title: the title page, then each slide.
_BACKGROUNDS: dict[str, list[str | None]] = {}


def _standin_render(**kwargs):
    """Stands in for the video renderer, which needs FFmpeg and Remotion: a
    tiny MP4 and the real subtitles, named the way the renderer names them, so
    the browser tests exercise the timing pipeline — job, stored plan, second
    version — without rendering anything."""
    from app.services import video_service

    title = kwargs.get("title") or ""
    if title in _HELD:
        _HELD[title].wait(timeout=60)
    if title in _FAIL_TITLES:
        raise RuntimeError(f"the render of {title} was asked to fail")
    _BACKGROUNDS[title] = [path and path.name for path in kwargs["background_paths"]]
    output_dir = kwargs["output_dir"]
    video_path, srt_path = video_service._unique_output_paths(
        output_dir, video_service._sanitize_stem(kwargs.get("output_stem") or ""))
    video_path.write_bytes(b"\x00\x00\x00\x18ftypisomiso2mp41")
    plan = kwargs.get("plan")
    if plan is not None:
        video_service.write_srt(plan.timed, srt_path)
    else:
        srt_path.write_text("", encoding="utf-8")
    on_progress = kwargs.get("on_progress")
    if on_progress:
        on_progress("Done", 100)
    return video_path, srt_path


class Library:
    """Runs the app's PostgreSQL statements in SQLite."""

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = lambda cursor, row: dict(
            zip([column[0] for column in cursor.description], row, strict=True))
        self.lock = threading.Lock()

    def execute(self, query: str, values=()):
        query = query.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY").replace("%s", "?")
        return self.db.execute(re.sub("ILIKE", "LIKE", query.replace("::jsonb", "").replace("::timestamp", "")), values)

    @contextmanager
    def get_db(self):
        with self.lock, self.db:
            yield self


def _remove_stale_run_dirs() -> None:
    """A run that crashed cannot clean up after itself. Remove the temporary
    folders of earlier runs — the ones this file made, told apart by their
    prefix — that are older than a day. Nothing else is touched."""
    import shutil
    import time

    cutoff = time.time() - 86_400
    try:
        stale = Path(tempfile.gettempdir()).glob("msp-e2e-*")
    except OSError:
        return
    for old in stale:
        try:
            if old.is_dir() and old.stat().st_mtime < cutoff:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def main() -> None:
    _remove_stale_run_dirs()
    models = ThreadingHTTPServer(("127.0.0.1", 0), Models)
    threading.Thread(target=models.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{models.server_port}/v1"
    os.environ.update(
        OLLAMA_BASE_URL=address, OLLAMA_TEXT_MODEL=MODEL, OLLAMA_VISION_MODEL=MODEL,
        OPENAI_API_KEY="stand-in", GOOGLE_API_KEY="stand-in", DATABASE_URL="stand-in",
    )

    from app.config import settings

    with tempfile.TemporaryDirectory(prefix="msp-e2e-", ignore_cleanup_errors=True) as folder:
        settings.OUTPUT_DIR = Path(folder, "output")
        settings.UPLOADS_DIR = Path(folder, "uploads")
        settings.VIDEO_WORK_DIR = settings.UPLOADS_DIR / "video_jobs"
        settings.EXTRACTED_BG_DIR = settings.UPLOADS_DIR / "extracted_bgs"

        import pdf2image
        import uvicorn

        from app import database
        from app.services import llm_service, video_service

        pdf2image.convert_from_path = _draw_score
        database.get_db = Library().get_db
        llm_service._OPENAI_COMPAT_BASE_URLS["openai"] = address
        video_service.transcribe_audio = _fake_transcribe
        video_service.build_video_from_plan = _standin_render

        from app.main import app

        @app.post("/e2e/fail-render")
        async def fail_render(title: str = Form(...), on: bool = Form(True)):
            """Test-only: renders of this title fail, so the browser tests can
            check that a failed render keeps the timing the person corrected."""
            (_FAIL_TITLES.add if on else _FAIL_TITLES.discard)(title)
            return {"ok": True}

        @app.post("/e2e/hold-render")
        async def hold_render(title: str = Form(...), on: bool = Form(True)):
            """Test-only: renders of this title wait until this is called with on=false."""
            if on:
                _HELD[title] = threading.Event()
            else:
                _HELD.pop(title).set()
            return {"ok": True}

        @app.get("/e2e/backgrounds")
        async def backgrounds(title: str):
            return _BACKGROUNDS.get(title)

        @app.post("/e2e/plant-video")
        async def plant_video(
            title: str = Form(...), lyrics: str = Form(...), snapshot: str = Form("{}"),
            heard: str = Form(""),
        ):
            """Test-only: a finished video analysis with its Songs Library row,
            planted through the real analyze and record code, so the browser
            tests can reopen a saved video without recording any audio."""
            import asyncio
            import uuid

            from app.routers import videos as videos_router
            from app.services import library_service

            if heard:
                _HEARD[lyrics] = heard
            analysis_id = uuid.uuid4().hex
            analysis_dir = videos_router.ANALYSIS_ROOT / analysis_id
            analysis_dir.mkdir(parents=True, exist_ok=True)
            audio_path = analysis_dir / "input.wav"
            audio_path.write_bytes(_silent_wav())
            await asyncio.to_thread(
                videos_router._analyze_sync,
                audio_path, lyrics, "en", 6, 12,
                analysis_dir, ".wav", "planted.wav",
            )
            item_id = library_service.record_item(
                item_type="video", source_page="worship-video", title=title,
                language="en", filename="planted-e2e.mp4", analysis_id=analysis_id,
                input_snapshot={
                    "title": title, "lyrics": lyrics, "language": "en", **json.loads(snapshot)},
            )
            return {"analysis_id": analysis_id, "library_id": item_id}

        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")


if __name__ == "__main__":
    main()
