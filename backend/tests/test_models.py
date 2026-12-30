# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Which model is used when, without contacting any provider."""
import io
import json
from types import SimpleNamespace

import pytest

from app import hardware
from app.config import settings
from app.services import llm_service, usage_tracker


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
