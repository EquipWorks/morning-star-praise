# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Which model is used when, without contacting any provider."""
import io
import json
import sys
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
        monkeypatch.setattr(settings, "OLLAMA_TEXT_MODEL", "")
        monkeypatch.setattr(settings, "OLLAMA_VISION_MODEL", "")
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


def test_memory_is_readable_here():
    assert hardware.memory_gb() > 0.5


@pytest.mark.parametrize("installed, text, vision", [
    (["qwen4:35b-a3b", "gemma4:e4b"], "qwen4:35b-a3b", "qwen4:35b-a3b"),
    (["qwen3.5:4b"], "qwen3.5:4b", "qwen3.5:4b"),
    (["gemma4:e4b", "qwen3-vl:8b"], "gemma4:e4b", "qwen3-vl:8b"),  # the earlier defaults
])
def test_uses_an_installed_model(ollama, installed, text, vision):
    ollama(64, installed)
    assert llm_service.active_text_model("ollama") == text
    assert llm_service.active_vision_model("ollama") == vision
    assert llm_service.provider_defaults("ollama") == (text, vision)


def test_small_model_does_not_displace_the_earlier_default(ollama):
    ollama(32, ["qwen3.5:2b", "gemma4:e4b"])
    assert llm_service.active_text_model("ollama") == "gemma4:e4b"


def test_downloaded_models_keep_working_on_a_32_gb_computer(ollama):
    ollama(32, ["qwen3.5:9b"])
    assert llm_service.active_vision_model("ollama") == "qwen3.5:9b"


def test_strong_model_beats_the_earlier_default(ollama):
    ollama(64, ["qwen3.8:27b", "gemma4:e4b"])
    assert llm_service.active_text_model("ollama") == "qwen3.8:27b"


def test_recognizes_a_model_pulled_without_a_size(ollama):
    ollama(64, ["qwen4:latest"])
    assert llm_service.active_vision_model("ollama") == "qwen4:latest"
    ollama(32, ["qwen3.8:latest"])
    assert llm_service.active_vision_model("ollama") == "qwen3.8:latest"


def test_never_picks_a_model_too_big_for_the_computer(ollama):
    ollama(16, ["qwen4:35b-a3b"])
    with pytest.raises(llm_service.LLMError, match="ollama pull qwen3.5:4b"):
        llm_service.active_text_model("ollama")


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
    openai = pytest.importorskip("openai")
    import httpx

    def reply(request):
        if "reasoning_effort" in request:
            response = httpx.Response(400, request=httpx.Request("POST", "http://x"))
            raise openai.BadRequestError("no such level", response=response, body=None)
        return "ok"

    _fake_openai(monkeypatch, reply)
    assert llm_service._openai_compat_text("ollama", "p", "m") == "ok"


def test_no_default_is_a_model_its_vendor_has_withdrawn():
    withdrawn = {
        "gpt-4o", "gpt-4o-mini", "gemini-2.5-flash", "gemini-3.1-flash-image-preview",
        "qwen-plus", "qwen-vl-plus", "glm-4-flash", "glm-4v-flash", "abab6.5s-chat",
    }
    used = {*llm_service.DEFAULT_TEXT_MODELS.values(), *llm_service.DEFAULT_VISION_MODELS.values()}
    assert not used & withdrawn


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
