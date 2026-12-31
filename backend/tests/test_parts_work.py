# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Use each optional part for real, offline. A package can install without an
error and still not work with another one, or on one system only."""
import json
import re
import subprocess
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app import optional
from app.config import settings
from app.services import llm_service, sheet_music_service, youtube_service

BACKEND = Path(optional.__file__).parents[1]


def needs(extra: str):
    # Not importorskip: a package that is there but cannot be imported must fail.
    return pytest.mark.skipif(not optional.is_installed(extra), reason=f"{extra} is not installed")


@needs("video")
def test_speech_engine_runs_on_the_processor():
    """Opening a recording is in test_video_timing.py; the models are too large for a test."""
    import ctranslate2
    import faster_whisper  # noqa: F401

    assert settings.WHISPER_COMPUTE_TYPE in ctranslate2.get_supported_compute_types("cpu")


@needs("sheet")
def test_staff_lines_are_found(tmp_path):
    page = Image.new("L", (1200, 1600), 255)
    draw = ImageDraw.Draw(page)
    for staff in (300, 900):
        for line in range(5):
            draw.line((100, staff + line * 14, 1100, staff + line * 14), fill=0, width=2)
    page.save(tmp_path / "page.png")
    boxes = sheet_music_service.CvStaffBackend().detect_staffs([tmp_path / "page.png"])
    assert len(boxes) == 2
    assert boxes[0].y_top <= 300 and boxes[0].y_bottom >= 356


def _field(number: int, value: int | bytes) -> bytes:
    """One field of a protobuf message, the format of ONNX models."""
    if isinstance(value, int):
        return bytes([number << 3, value])
    return bytes([number << 3 | 2, len(value)]) + value


@needs("sheet-omr")
def test_onnxruntime_runs_a_model():
    import numpy as np
    import onnxruntime

    three_floats = _field(1, _field(1, 1) + _field(2, _field(1, _field(1, 3))))
    node = _field(1, b"x") + _field(2, b"y") + _field(4, b"Relu")
    graph = (_field(1, node) + _field(2, b"g") + _field(11, _field(1, b"x") + _field(2, three_floats))
             + _field(12, _field(1, b"y") + _field(2, three_floats)))
    model = _field(1, 7) + _field(7, graph) + _field(8, _field(2, 12))
    session = onnxruntime.InferenceSession(model, providers=["CPUExecutionProvider"])
    assert session.run(None, {"x": np.array([-1, 0, 2], "float32")})[0].tolist() == [0, 0, 2]


def test_harder_scans_are_not_ready_without_onnxruntime(monkeypatch):
    """Python 3.14 on an Intel Mac installs everything else."""
    monkeypatch.setattr(optional, "_module_available", lambda name: name != "onnxruntime")
    assert optional.is_installed("video")
    assert not optional.is_installed("sheet-omr")


def test_onnxruntime_stays_below_1_28():
    """Newer versions install, but cannot load the models of oemer."""
    project = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    # pip reads the first, uv the second.
    assert "onnxruntime<1.28" in project["project"]["optional-dependencies"]["sheet-omr"]
    override, = project["tool"]["uv"]["override-dependencies"]
    assert re.match(r"onnxruntime>=[\d.]+,<1\.28;", override)
    locked = [p["version"] for p in tomllib.loads((BACKEND / "uv.lock").read_text(encoding="utf-8"))["package"]
              if p["name"] == "onnxruntime"]
    if optional.is_installed("sheet-omr"):
        locked.append(version("onnxruntime"))
    assert locked and all(tuple(map(int, v.split(".")[:2])) < (1, 28) for v in locked)


@needs("youtube")
def test_youtube_downloader_starts_and_saves_a_file(tmp_path):
    import yt_dlp_ejs  # noqa: F401  # the script YouTube asks for

    source = settings.REMOTION_PROJECT_DIR / "public" / "audio.mp3"
    subprocess.run([*youtube_service._YT_DLP, "--enable-file-urls", "-o", str(tmp_path / "song.mp3"),
                    source.as_uri()], check=True, capture_output=True, timeout=60)
    assert (tmp_path / "song.mp3").read_bytes() == source.read_bytes()


@pytest.fixture
def ai_server():
    """Answers like OpenAI, Anthropic and Gemini, whichever is asked."""
    class Answer(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            if self.path.endswith("/chat/completions"):
                body = {"id": "1", "object": "chat.completion", "created": 0, "model": "m", "choices": [
                    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "恩典"}}]}
            elif self.path.endswith("/messages"):
                body = {"id": "1", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn",
                        "content": [{"type": "text", "text": "恩典"}], "usage": {"input_tokens": 1, "output_tokens": 1}}
            else:
                body = {"candidates": [{"content": {"role": "model", "parts": [{"text": "恩典"}]}}]}
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@needs("llm")
def test_ai_packages_send_and_read_messages(monkeypatch, ai_server):
    import anthropic
    from google import genai

    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", f"{ai_server}/v1")
    assert llm_service._openai_compat_text("ollama", "Translate: grace", "m") == "恩典"

    monkeypatch.setattr(llm_service, "_anthropic_client",
                        lambda: anthropic.Anthropic(api_key="none", base_url=ai_server))
    assert llm_service._anthropic_text("Translate: grace", "m") == "恩典"

    monkeypatch.setattr(llm_service, "_gemini_client", lambda: genai.Client(
        api_key="none", vertexai=False, http_options={"base_url": ai_server}))
    assert llm_service._gemini_text("Translate: grace", "m", session_id="", action="") == "恩典"


@needs("library")
def test_database_driver_reaches_for_the_database():
    import psycopg

    assert psycopg.pq.__impl__ == "binary"  # brings its own libpq
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect("postgresql://nobody@127.0.0.1:1/none", connect_timeout=5)
