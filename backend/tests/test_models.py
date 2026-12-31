# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Which model is used when, without contacting any provider."""
import base64
import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import hardware
from app.config import settings
from app.main import app
from app.routers import backgrounds
from app.services import llm_service, usage_tracker, youtube_service


@pytest.fixture
def ollama(monkeypatch):
    """Pretend to be a computer with this much memory and these models."""
    def setup(memory: float, installed: list[str]):
        monkeypatch.setattr(hardware, "memory_gb", lambda: memory)
        for name in ("OLLAMA_TEXT_MODEL", "OLLAMA_VISION_MODEL", "LLM_TEXT_MODEL", "LLM_VISION_MODEL"):
            monkeypatch.setattr(settings, name, "")
        body = json.dumps({"models": [{"name": n} for n in installed]}).encode()
        monkeypatch.setattr(llm_service, "_installed_cache", None)
        monkeypatch.setattr(llm_service.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(body))
    return setup


@pytest.mark.parametrize("memory, model, whisper", [
    (0, "qwen3.5:2b", "medium"),  # size unknown
    (7.8, "qwen3.5:2b", "small"),
    (15.4, "qwen3.5:4b", "medium"),
    (23.4, "qwen3.5:9b", "medium"),
    (29.3, "qwen3.8:27b", "medium"),  # sold as 32 GB, some kept by the graphics chip
    (31.2, "qwen3.8:27b", "medium"),
    (47, "qwen3.8:27b", "medium"),
    (63.4, "qwen4:35b-a3b", "medium"),
])
def test_defaults_follow_memory(monkeypatch, memory, model, whisper):
    monkeypatch.setattr(hardware, "memory_gb", lambda: memory)
    assert hardware.recommended_ollama_model() == model
    assert hardware.whisper_model("auto") == whisper
    assert hardware.whisper_model("large-v3") == "large-v3"


@pytest.mark.parametrize("pages", [-1, 0])
def test_unknown_memory_size_does_not_stop_the_app(monkeypatch, pages):
    monkeypatch.setattr(hardware.sys, "platform", "linux")
    monkeypatch.setattr(hardware.os, "sysconf", lambda name: 4096 if "SIZE" in name else pages, raising=False)
    monkeypatch.setattr(hardware, "memory_gb", hardware.memory_gb.__wrapped__)
    assert hardware.memory_gb() == 0
    assert hardware.recommended_ollama_model() == "qwen3.5:2b"


def test_memory_is_readable_here():
    assert hardware.memory_gb() > 0.5


NOTHING = ""  # no automatic choice: a message instead


@pytest.mark.parametrize("memory, installed, text, vision", [
    # the recommended model, or the best other one that fits
    (64, ["qwen4:35b-a3b", "gemma4:e4b"], "qwen4:35b-a3b", "qwen4:35b-a3b"),
    (64, ["qwen4:latest"], "qwen4:latest", "qwen4:latest"),  # pulled without a size
    (64, ["qwen3.8:27b", "gemma4:e4b", "qwen3-vl:8b"], "qwen3.8:27b", "qwen3.8:27b"),
    (32, ["qwen3.8:latest"], "qwen3.8:latest", "qwen3.8:latest"),
    (32, ["qwen3.5:9b"], "qwen3.5:9b", "qwen3.5:9b"),
    (64, ["qwen3.5:4b"], "qwen3.5:4b", "qwen3.5:4b"),
    (16, ["qwen3.5:9b", "qwen3.5:2b"], "qwen3.5:2b", "qwen3.5:2b"),
    # the earlier defaults stay in use, except where 9B is recommended
    (64, ["gemma4:e4b", "qwen3-vl:8b"], "gemma4:e4b", "qwen3-vl:8b"),
    (32, ["qwen3.5:9b", "gemma4:e4b"], "gemma4:e4b", "qwen3.5:9b"),
    (32, ["qwen3.5:9b", "qwen3-vl:8b"], "qwen3.5:9b", "qwen3-vl:8b"),
    (32, ["qwen3.5:9b", "gemma4:e4b", "qwen3-vl:8b"], "gemma4:e4b", "qwen3-vl:8b"),
    (32, ["qwen3.5:2b", "gemma4:e4b"], "gemma4:e4b", "qwen3.5:2b"),
    (24, ["qwen3.5:9b", "gemma4:e4b", "qwen3-vl:8b"], "qwen3.5:9b", "qwen3.5:9b"),
    (8, ["gemma4:e4b", "qwen3-vl:8b"], "gemma4:e4b", "qwen3-vl:8b"),
    # too large for this computer, or never the default: only when chosen
    (8, ["qwen3.5:9b"], NOTHING, NOTHING),
    (16, ["qwen4:35b-a3b"], NOTHING, NOTHING),
    (8, ["qwen3.5:4b", "qwen3-vl:4b"], NOTHING, NOTHING),
    (16, ["qwen3.5:4b", "qwen3-vl:4b"], "qwen3.5:4b", "qwen3.5:4b"),
    (64, ["some-model:latest"], NOTHING, NOTHING),
    # memory size unknown
    (0, ["qwen3.5:2b"], "qwen3.5:2b", "qwen3.5:2b"),
    (0, ["gemma4:e4b", "qwen3-vl:8b"], "gemma4:e4b", "qwen3-vl:8b"),
    (0, ["qwen3.5:4b"], NOTHING, NOTHING),
    (0, ["qwen3.5:9b"], NOTHING, NOTHING),
])
def test_automatic_choice(ollama, memory, installed, text, vision):
    ollama(memory, installed)
    assert llm_service.provider_defaults("ollama") == (text, vision)
    for expected, choose in (
        (text, llm_service.active_text_model), (vision, llm_service.active_vision_model),
    ):
        if expected:
            assert choose("ollama") == expected
        else:
            with pytest.raises(llm_service.LLMError) as error:
                choose("ollama")
            assert all(name in str(error.value) for name in installed)
            assert f"ollama pull {hardware.recommended_ollama_model()}" in str(error.value)


@pytest.mark.parametrize("memory, installed, message", [
    (7.8, ["qwen3.5:9b"],
     "No local model was chosen automatically. This computer has 8 GB of memory. "
     "Installed: qwen3.5:9b (recommended from 20 GB). Choose it in Settings if you want to try it, "
     "or run: ollama pull qwen3.5:2b"),
    (8, ["qwen3.5:4b", "qwen3-vl:4b", "far-away:cloud"],
     "No local model was chosen automatically. This computer has 8 GB of memory. "
     "Installed: qwen3-vl:4b (not tested with this app), qwen3.5:4b (recommended from 12 GB). "
     "Choose one in Settings if you want to try it, or run: ollama pull qwen3.5:2b"),
    (0, [], "No local model was chosen automatically. The memory size of this computer could not be "
     "read. Run: ollama pull qwen3.5:2b"),
])
def test_message_when_nothing_suits(ollama, memory, installed, message):
    ollama(memory, installed)
    with pytest.raises(llm_service.LLMError) as error:
        llm_service.active_text_model("ollama")
    assert str(error.value) == message


def test_settings_can_explain_and_offer_the_installed_models(ollama, monkeypatch):
    ollama(8, [])
    can = {"qwen3.5:9b": ["completion", "vision"], "gemma3:1b": ["completion"], "embed:latest": ["embedding"]}
    monkeypatch.setattr(llm_service, "ask_ollama", lambda path, payload=None, timeout=5: (
        {"capabilities": can[payload["name"]]} if payload else {"models": [{"name": n} for n in can]}))
    answer = TestClient(app).get("/api/llm/ollama-models").json()
    assert answer["memory_gb"] == 8
    assert answer["recommended"] == "qwen3.5:2b"
    assert answer["automatic"] == {"text": "", "vision": ""}
    assert answer["text"] == ["gemma3:1b", "qwen3.5:9b"]
    assert answer["vision"] == ["qwen3.5:9b"]
    assert {"name": "qwen3.5:9b", "min_gb": 20} in answer["installed"]
    assert {"name": "gemma3:1b", "min_gb": None} in answer["installed"]


def test_settings_names_the_recommended_model_as_it_is_installed(ollama, monkeypatch):
    ollama(24, [])
    assert hardware.recommended_ollama_model() == "qwen3.5:9b"
    monkeypatch.setattr(llm_service, "ask_ollama", lambda path, payload=None, timeout=5: (
        {"capabilities": ["vision"]} if payload else {"models": [{"name": "qwen3.5:latest"}]}))
    answer = TestClient(app).get("/api/llm/ollama-models").json()
    assert answer["recommended"] == "qwen3.5:latest"


@pytest.mark.parametrize("url, kwargs", [
    ("/api/lyrics/translate", {"json": {"text": "Amazing grace", "target": "zh-hans"}}),
    ("/api/ocr/extract", {"files": {"file": ("a.png", b"x", "image/png")}}),
])
def test_the_page_gets_the_whole_message(ollama, monkeypatch, url, kwargs):
    ollama(8, [f"model-{i}:latest" for i in range(20)])
    monkeypatch.setattr(llm_service, "require", lambda extra: None)
    local = {"X-LLM-Text-Provider": "ollama", "X-LLM-Vision-Provider": "ollama"}
    response = TestClient(app).post(url, headers=local, **kwargs)
    assert response.status_code == 503
    assert response.json()["detail"].startswith("No local model was chosen")
    assert response.json()["detail"].endswith("ollama pull qwen3.5:2b")


def test_chosen_model_that_is_not_installed_is_named(ollama, monkeypatch):
    openai = pytest.importorskip("openai")
    import httpx

    def missing(request):
        response = httpx.Response(404, request=httpx.Request("POST", "http://x"))
        raise openai.NotFoundError("model not found", response=response, body=None)

    ollama(64, ["qwen4:35b-a3b"])
    monkeypatch.setattr(settings, "LLM_TEXT_MODEL", "my-model:7b")
    calls = _fake_openai(monkeypatch, missing)
    monkeypatch.setattr(settings, "LLM_TEXT_PROVIDER", "ollama")
    with pytest.raises(llm_service.LLMError, match="my-model:7b is not installed"):
        llm_service.generate_text("p")
    assert {c["model"] for c in calls} == {"my-model:7b"}  # nothing else was tried


@pytest.mark.parametrize("address", [
    "http://church:s3cret%40word@127.0.0.1:9/v1", "http://church:s3cret/word@127.0.0.1:9/v1",
    "http://church:s3cret@[bad/v1", "http://church:s3cret#word@127.0.0.1:9/v1",
    "http://church:s3cret?word@127.0.0.1:9/v1", "http://church@s3cret:word/v1",
])
def test_login_in_the_ollama_address_is_never_shown(monkeypatch, caplog, address):
    def refuse(*args, **kwargs):
        raise ConnectionRefusedError(address)

    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", address)
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(llm_service, "require", lambda extra: None)
    api = TestClient(app)
    local = {"X-LLM-Text-Provider": "ollama"}
    shown = [api.get("/api/llm/ollama-models").text, api.get("/api/llm/status").text,
             api.post("/api/lyrics/translate", json={"text": "a"}, headers=local).text, caplog.text]
    monkeypatch.setattr(settings, "LLM_TEXT_MODEL", "my-model")  # asks the model at once
    shown += [api.post("/api/lyrics/translate", json={"text": "a"}, headers=local).text, caplog.text]
    assert "Ollama is not answering" in shown[0] or "OLLAMA_BASE_URL cannot be read" in shown[0]
    assert not [text for text in shown if "s3cret" in text or "word" in text.replace("password", "")]


def test_login_in_the_ollama_address_is_used(monkeypatch):
    requests = []
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://church:s3cret%40word@localhost:1234/v1/")
    monkeypatch.setattr(llm_service.urllib.request, "urlopen",
                        lambda request, timeout: requests.append(request) or io.BytesIO(b"{}"))
    llm_service.ask_ollama("/api/tags")
    assert requests[0].full_url == "http://localhost:1234/api/tags"
    login = requests[0].get_header("Authorization").removeprefix("Basic ")
    assert base64.b64decode(login) == b"church:s3cret@word"


def test_login_in_the_ollama_address_stays_with_that_address(monkeypatch):
    pytest.importorskip("openai")
    seen = {"first": [], "other": []}

    def serve(name, target=None):
        class Server(BaseHTTPRequestHandler):
            def answer(self):
                seen[name].append(self.headers.get("Authorization", ""))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(307 if target else 200)
                if target:
                    self.send_header("Location", target() + self.path)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST = answer

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    other = serve("other")
    first = serve("first", lambda: f"http://127.0.0.1:{other.server_port}")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", f"http://church:s3cret@127.0.0.1:{first.server_port}/v1")
    try:
        with pytest.raises(llm_service.LLMError):
            llm_service.ask_ollama("/api/tags")
        with contextlib.suppress(Exception):
            llm_service._openai_compat_chat("ollama", "m", "p")
    finally:
        first.shutdown()
        other.shutdown()
    assert len(seen["first"]) == 2 and all(login.startswith("Basic ") for login in seen["first"])
    assert len(seen["other"]) == 2 and not any("Basic" in login for login in seen["other"])


@pytest.mark.parametrize("kind, url, kwargs", [
    ("text", "/api/lyrics/translate", {"json": {"text": "Amazing grace", "target": "zh-hans"}}),
    ("vision", "/api/ocr/extract", {"files": {"file": ("a.png", b"x", "image/png")}}),
])
@pytest.mark.parametrize("env, used", [(None, "ollama"), ("gemini", "gemini")])
def test_a_key_alone_never_sends_content_to_a_cloud_provider(monkeypatch, kind, url, kwargs, env, used):
    """The request names no provider; one written in backend/.env counts as chosen."""
    name = f"LLM_{kind.upper()}_PROVIDER"
    monkeypatch.delenv(name, raising=False)
    if env:
        monkeypatch.setenv(name, env)
    fresh = runpy.run_path(str(Path(llm_service.__file__).parents[1] / "config.py"))["settings"]
    monkeypatch.setattr(settings, name, getattr(fresh, name))
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "test-key")
    monkeypatch.setattr(settings, f"OLLAMA_{kind.upper()}_MODEL", "any")
    monkeypatch.setattr(llm_service, "require", lambda extra: None)
    asked = []

    def answer(provider):
        asked.append(provider)
        return "恩典"

    for function in ("_openai_compat_text", "_openai_compat_vision"):
        monkeypatch.setattr(llm_service, function, lambda provider, *a, **k: answer(provider))
    for function in ("_gemini_text", "_gemini_vision"):
        monkeypatch.setattr(llm_service, function, lambda *a, **k: answer("gemini"))
    assert TestClient(app).post(url, **kwargs).status_code == 200
    assert set(asked) == {used}


def test_login_in_the_ollama_address_is_a_header_for_models_too(monkeypatch, caplog):
    pytest.importorskip("openai")
    seen = []

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((self.path, self.headers.get_all("Authorization")))
            self.rfile.read(int(self.headers["Content-Length"]))  # else Windows may reset the connection
            self.send_error(404)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL",
                        f"http://church:s3cret%40word@127.0.0.1:{server.server_port}/v1/")
    caplog.set_level("INFO")
    try:
        with pytest.raises(llm_service.LLMError):
            llm_service._openai_compat_chat("ollama", "m", "p")
    finally:
        server.shutdown()
        server.server_close()
    assert seen == [("/v1/chat/completions",
                     ["Basic " + base64.b64encode(b"church:s3cret@word").decode()])]
    assert "chat/completions" in caplog.text and "s3cret" not in caplog.text


def test_minimax_region_can_be_set():
    code = "from app.services import llm_service as s; print(s._OPENAI_COMPAT_BASE_URLS['minimax'])"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       cwd=settings.UPLOADS_DIR.parent,
                       env={**os.environ, "MINIMAX_BASE_URL": "https://example.test/v1"})
    assert r.stdout.strip() == "https://example.test/v1"


def test_configured_model_wins(ollama, monkeypatch):
    ollama(8, [])
    monkeypatch.setattr(settings, "OLLAMA_TEXT_MODEL", "my-model:latest")
    assert llm_service.active_text_model("ollama") == "my-model:latest"


def test_ollama_not_running_is_explained(ollama, monkeypatch):
    ollama(8, [])

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(llm_service.urllib.request, "urlopen", refuse)
    with pytest.raises(llm_service.LLMError, match="Ollama is not answering"):
        llm_service.active_vision_model("ollama")


def test_setup_report_waits_once_for_a_missing_ollama(monkeypatch):
    asked = []

    def refuse(*args, **kwargs):
        asked.append(1)
        raise ConnectionRefusedError

    monkeypatch.setattr(llm_service.urllib.request, "urlopen", refuse)
    for timeout in (1, 1, 1):
        with pytest.raises(llm_service.LLMError, match="not answering"):
            llm_service._installed_ollama_models(timeout=timeout)
    assert len(asked) == 1
    with pytest.raises(llm_service.LLMError):
        llm_service._installed_ollama_models()  # real work always asks again
    assert len(asked) == 2


def _fake_openai(monkeypatch, reply):
    calls = []

    def create(**request):
        calls.append(request)
        content = reply(request)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm_service, "_openai_compat_client", lambda provider: client)
    return calls


def test_local_models_skip_thinking_and_cloud_requests_are_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_REASONING_EFFORT", "none")
    pytest.importorskip("openai")
    calls = _fake_openai(monkeypatch, lambda request: "<think>hm</think>\n恩典")
    assert llm_service._openai_compat_text("ollama", "p", "m") == "恩典"
    assert llm_service._openai_compat_text("openai", "p", "m") == "恩典"
    assert calls[0]["reasoning_effort"] == "none"
    assert "reasoning_effort" not in calls[1]


def test_slow_local_models_get_time_and_are_not_asked_twice(monkeypatch):
    pytest.importorskip("openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    local = llm_service._openai_compat_client("ollama")
    cloud = llm_service._openai_compat_client("openai")
    assert (local.timeout, local.max_retries) == (3600, 0)
    assert cloud.max_retries > 0


def test_model_without_thinking_levels_still_answers(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_REASONING_EFFORT", "none")
    openai = pytest.importorskip("openai")
    import httpx

    def reply(request):
        if "reasoning_effort" in request:
            response = httpx.Response(400, request=httpx.Request("POST", "http://x"))
            raise openai.BadRequestError("no such level", response=response, body=None)
        return "ok"

    _fake_openai(monkeypatch, reply)
    assert llm_service._openai_compat_text("ollama", "p", "m") == "ok"


def test_default_cloud_models():
    """Exact on purpose. Before changing a name, look it up in the vendor's list."""
    assert llm_service.DEFAULT_TEXT_MODELS == {
        "openai": "gpt-6-luna", "anthropic": "claude-haiku-5-5", "gemini": "gemini-3.5-flash-lite",
        "minimax": "MiniMax-M3", "qwen": "qwen3.7-plus", "glm": "glm-4.7-flash",
    }
    assert llm_service.DEFAULT_VISION_MODELS == {
        "openai": "gpt-6-luna", "anthropic": "claude-sonnet-5-6", "gemini": "gemini-3.8-flash",
        "minimax": "MiniMax-M3", "qwen": "qwen3.7-plus", "glm": "glm-4.6v-flash",
    }
    assert llm_service.GEMINI_IMAGE_EDIT_MODEL == "gemini-3.1-flash-lite-image"


def test_thinking_is_part_of_the_cost():
    usage = SimpleNamespace(prompt_token_count=0, candidates_token_count=400_000, thoughts_token_count=600_000)
    usage_tracker.track_call("thinking", "ocr", SimpleNamespace(
        usage_metadata=usage, model_version="gemini-3.5-flash-lite"))
    assert usage_tracker.get_session("thinking").total_cost == pytest.approx(2.50)


def test_cost_uses_the_price_of_the_model_that_answered():
    call = usage_tracker.LLMCall("ocr", "gemini-3.5-flash-lite", 1_000_000, 1_000_000)
    assert call.cost == pytest.approx(2.80)


@pytest.fixture
def gemini_calls(monkeypatch):
    """A Gemini key is set; record the requests that would leave this computer.
    It answers with a red picture, as bytes like the real library."""
    calls = []
    red = io.BytesIO()
    Image.new("RGB", (160, 90), "red").save(red, "JPEG")
    parts = [SimpleNamespace(inline_data=None),
             SimpleNamespace(inline_data=SimpleNamespace(data=red.getvalue()))]

    def generate_content(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))])

    genai = ModuleType("google.genai")
    genai.Client = lambda **_: SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content))
    genai.types = SimpleNamespace(GenerateContentConfig=lambda **_: None)
    google = ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "test-key")
    monkeypatch.setattr(llm_service, "require", lambda extra: None)
    return calls


def _is_red(image: Image.Image) -> bool:
    red, green, blue = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
    return red > 200 and green < 60 and blue < 60


@pytest.mark.parametrize("env", ["gemini", "openai", "anthropic"])
@pytest.mark.parametrize("url, kwargs", [
    ("/api/lyrics/translate", {"json": {"text": "Amazing grace", "target": "zh-hans"}}),
    ("/api/ocr/extract", {"files": {"file": ("a.png", b"x", "image/png")}}),
])
def test_local_choice_beats_cloud_settings_and_keys(monkeypatch, env, url, kwargs):
    pytest.importorskip("openai")
    used = []

    def client(provider):
        used.append(provider)
        reply = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="恩典"))], usage=None)
        create = lambda **_: reply  # noqa: E731
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm_service, "_openai_compat_client", client)
    monkeypatch.setattr(llm_service, "_gemini_client", lambda: used.append("gemini"))
    monkeypatch.setattr(llm_service, "_anthropic_client", lambda: used.append("anthropic"))
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.setattr(settings, name, "test-key")
    monkeypatch.setattr(settings, "LLM_TEXT_PROVIDER", env)
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", env)
    monkeypatch.setattr(settings, "OLLAMA_TEXT_MODEL", "any")
    monkeypatch.setattr(settings, "OLLAMA_VISION_MODEL", "any")
    monkeypatch.setattr(settings, "OLLAMA_REASONING_EFFORT", "")
    headers = {"X-LLM-Text-Provider": "ollama", "X-LLM-Vision-Provider": "ollama"}
    response = TestClient(app).post(url, headers=headers, **kwargs)
    assert response.status_code == 200, response.text
    assert set(used) == {"ollama"}


@pytest.mark.parametrize("env, chosen, sent", [
    ("gemini", "ollama", 0),  # Settings beat backend/.env
    ("ollama", None, 0),
    ("ollama", "openai", 0),
    ("ollama", "gemini", 1),
    ("gemini", None, 1),
])
def test_background_goes_to_gemini_only_when_chosen(
    gemini_calls, monkeypatch, tmp_path, env, chosen, sent,
):
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", env)
    monkeypatch.setattr(settings, "BACKGROUNDS_DIR", tmp_path)
    monkeypatch.setattr(backgrounds, "upsert_metadata", lambda *a, **k: None)
    monkeypatch.setattr(backgrounds, "list_default_backgrounds", lambda: [])
    square = io.BytesIO()
    Image.new("RGB", (40, 40), "navy").save(square, "PNG")
    response = TestClient(app).post(
        "/api/backgrounds/upload",
        files={"file": ("square.png", square.getvalue(), "image/png")},
        headers={"X-LLM-Vision-Provider": chosen} if chosen else {},
    )
    assert response.status_code == 200
    with Image.open(next(tmp_path.glob("*.jpg"))) as saved:
        assert saved.size == (1920, 1080)  # filled here when Gemini is not used
        assert _is_red(saved) == bool(sent)
    assert len(gemini_calls) == sent


@pytest.mark.parametrize("provider, sent", [("ollama", 0), ("gemini", 1)])
def test_video_frame_goes_to_gemini_only_when_chosen(
    gemini_calls, monkeypatch, tmp_path, provider, sent,
):
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", provider)
    frame = tmp_path / "frame.jpg"
    Image.new("RGB", (16, 9)).save(frame)
    clean = tmp_path / "clean.jpg"
    assert youtube_service._inpaint_text_gemini(frame, clean) == bool(sent)
    assert len(gemini_calls) == sent
    assert clean.exists() == bool(sent)
    if sent:
        with Image.open(clean) as saved:
            assert _is_red(saved)


@pytest.mark.parametrize("kind", ["text", "vision"])
def test_a_model_named_for_one_provider_is_not_sent_to_another(ollama, monkeypatch, kind):
    ollama(64, ["qwen4:35b-a3b"])
    active = getattr(llm_service, f"active_{kind}_model")
    monkeypatch.setattr(settings, f"LLM_{kind.upper()}_PROVIDER", "gemini")
    monkeypatch.setattr(settings, f"LLM_{kind.upper()}_MODEL", "gemini-special")
    assert active("gemini") == "gemini-special"
    assert active("ollama") == "qwen4:35b-a3b"
    monkeypatch.setattr(settings, f"LLM_{kind.upper()}_PROVIDER", "ollama")
    monkeypatch.setattr(settings, f"LLM_{kind.upper()}_MODEL", "my-model:7b")
    assert active("ollama") == "my-model:7b"
    assert active("gemini").startswith("gemini")
    monkeypatch.setattr(settings, f"LLM_{kind.upper()}_PROVIDER", "")
    assert active("ollama") == "qwen4:35b-a3b"


@pytest.mark.parametrize("provider, message", [
    ("ollama", "refused the login"), ("openai", "openai refused the API key"),
])
@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_login_is_not_called_a_missing_ability(monkeypatch, provider, message, status):
    openai = pytest.importorskip("openai")
    import httpx

    def refuse(request):
        response = httpx.Response(status, request=httpx.Request("POST", "http://x"))
        error = openai.AuthenticationError if status == 401 else openai.PermissionDeniedError
        raise error("no", response=response, body=None)

    _fake_openai(monkeypatch, refuse)
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://church:s3cret@127.0.0.1:9/v1")
    for ask in (lambda: llm_service._openai_compat_vision(provider, b"x", "image/png", "p", "m"),
                lambda: llm_service._openai_compat_text(provider, "p", "m")):
        with pytest.raises(llm_service.LLMError, match=message):
            ask()
    if provider == "ollama":  # nothing is wrong with an address without a login
        monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:9/v1")
        with pytest.raises(llm_service.LLMError, match="does not allow the model m: no"):
            llm_service._openai_compat_text(provider, "p", "m")


def test_an_address_without_http_is_explained(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "127.0.0.1:11434/v1")
    with pytest.raises(llm_service.LLMError, match="should look like"):
        llm_service.ask_ollama("/api/tags")


def test_a_failing_server_is_not_called_a_missing_ability(monkeypatch):
    openai = pytest.importorskip("openai")
    import httpx

    def fail(request):
        response = httpx.Response(500, request=httpx.Request("POST", "http://x"))
        raise openai.InternalServerError("out of memory", response=response, body=None)

    _fake_openai(monkeypatch, fail)
    with pytest.raises(llm_service.ServerProblemError, match="out of memory"):
        llm_service._openai_compat_vision("ollama", b"x", "image/png", "p", "m")
