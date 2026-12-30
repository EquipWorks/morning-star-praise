# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Provider-agnostic LLM interface — one text call, one vision call.

Supported providers (configured via ``LLM_TEXT_PROVIDER`` / ``LLM_VISION_PROVIDER``):

    openai      OpenAI GPT                  (OpenAI SDK, api.openai.com)
    anthropic   Claude Sonnet / Haiku       (Anthropic SDK)
    gemini      Google Gemini               (google-genai SDK, existing default)
    minimax     MiniMax                     (OpenAI-compatible, api.minimax.chat)
    qwen        Alibaba Qwen / Qwen-VL      (OpenAI-compatible, DashScope)
    glm         Zhipu GLM                   (OpenAI-compatible, open.bigmodel.cn)
    ollama      Local models via Ollama     (OpenAI-compatible, localhost:11434)
    ""          LLM features disabled — callers raise ``LLMDisabledError``.

Every provider except Anthropic and Gemini speaks an OpenAI-compatible dialect,
so they all share the same ``_openai_compat_*`` implementation with just a
different ``base_url`` + API key + default model.

Vision support varies by provider. ``generate_from_image`` raises
``LLMUnsupportedError`` on providers whose current model family doesn't handle
images (e.g. Ollama text-only models).

``session_id`` + ``action`` route into ``usage_tracker`` for token accounting;
provider response shapes differ, so the tracker is only called for Gemini
(where it was already wired). Other providers return token counts in a
different shape — adding them is straightforward follow-up work.
"""
from __future__ import annotations

import base64
import contextlib
import contextvars
import json
import logging
import re
import time
import urllib.request
from typing import Literal

from app.config import settings
from app.hardware import fitting_ollama_models, recommended_ollama_model
from app.optional import require

logger = logging.getLogger(__name__)

TextProvider = Literal["openai", "anthropic", "gemini", "minimax", "qwen", "glm", "ollama", ""]
VisionProvider = TextProvider


class LLMError(RuntimeError):
    """Base class for LLM routing errors — use the more specific subclasses."""


class LLMDisabledError(LLMError):
    """Raised when LLM_*_PROVIDER is empty — the caller's feature is unavailable
    in pure-local mode. Callers surface this to the user as a configuration hint."""


class LLMUnsupportedError(LLMError):
    """Raised when the configured provider doesn't support the requested modality
    (e.g. vision call on a text-only Ollama model)."""


# --------------------------------------------------------------------------
# Per-request overrides — set by the X-LLM-* header middleware so the frontend
# Settings page can route a single request to a different provider/model
# without touching env vars or restarting the backend. API keys are never
# sent through headers; only provider names + model names. Keys always live
# in .env / Secret Manager.
# --------------------------------------------------------------------------

_text_provider_cv: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_text_provider", default=None)
_text_model_cv: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_text_model", default=None)
_vision_provider_cv: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_vision_provider", default=None)
_vision_model_cv: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_vision_model", default=None)


def set_request_overrides(
    *,
    text_provider: str | None = None,
    text_model: str | None = None,
    vision_provider: str | None = None,
    vision_model: str | None = None,
) -> None:
    """Middleware hook — set the contextvars for the current request only."""
    if text_provider is not None:
        _text_provider_cv.set(text_provider)
    if text_model is not None:
        _text_model_cv.set(text_model)
    if vision_provider is not None:
        _vision_provider_cv.set(vision_provider)
    if vision_model is not None:
        _vision_model_cv.set(vision_model)


def active_text_provider() -> str:
    return _text_provider_cv.get() or settings.LLM_TEXT_PROVIDER


def active_vision_provider() -> str:
    return _vision_provider_cv.get() or settings.LLM_VISION_PROVIDER


def may_edit_images_with_gemini() -> bool:
    """Gemini may extend a background or remove text from a frame only when the
    user chose it for images. A key alone is not consent to send pictures out."""
    return active_vision_provider() == "gemini" and bool(settings.GOOGLE_API_KEY)


def active_text_model(provider: str) -> str:
    return _text_model_cv.get() or settings.LLM_TEXT_MODEL or (
        _default_ollama_model("text") if provider == "ollama" else DEFAULT_TEXT_MODELS.get(provider, "")
    )


def active_vision_model(provider: str) -> str:
    return _vision_model_cv.get() or settings.LLM_VISION_MODEL or (
        _default_ollama_model("vision") if provider == "ollama" else DEFAULT_VISION_MODELS.get(provider, "")
    )


# --------------------------------------------------------------------------
# Per-provider defaults — picked to balance quality, cost, and availability.
# Override any of these with LLM_TEXT_MODEL / LLM_VISION_MODEL env vars.
# --------------------------------------------------------------------------

DEFAULT_TEXT_MODELS = {
    "openai": "gpt-6-luna",
    "anthropic": "claude-haiku-5-5",
    "gemini": "gemini-3.5-flash-lite",
    "minimax": "MiniMax-M3",
    "qwen": "qwen3.7-plus",
    "glm": "glm-4.7-flash",
    "ollama": settings.OLLAMA_TEXT_MODEL or recommended_ollama_model(),
}

DEFAULT_VISION_MODELS = {
    "openai": "gpt-6-luna",
    "anthropic": "claude-sonnet-5-6",
    "gemini": "gemini-3.8-flash",
    "minimax": "MiniMax-M3",
    "qwen": "qwen3.7-plus",
    "glm": "glm-4.6v-flash",
    "ollama": settings.OLLAMA_VISION_MODEL or recommended_ollama_model(),
}

GEMINI_IMAGE_EDIT_MODEL = "gemini-3.1-flash-lite-image"

_OPENAI_COMPAT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "minimax": "https://api.minimax.chat/v1",
    "qwen": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "glm": "https://open.bigmodel.cn/api/paas/v4",
    "ollama": settings.OLLAMA_BASE_URL,
}


def _provider_api_key(provider: str) -> str:
    return {
        "openai": settings.OPENAI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
        "gemini": settings.GOOGLE_API_KEY,
        "minimax": settings.MINIMAX_API_KEY,
        "qwen": settings.DASHSCOPE_API_KEY,
        "glm": settings.ZHIPU_API_KEY,
        "ollama": "ollama",  # Ollama ignores the key; send a placeholder.
    }.get(provider, "")


# --------------------------------------------------------------------------
# Ollama model choice
# --------------------------------------------------------------------------

# What this app used by default before it matched the model to the computer.
# Someone who downloaded these must not have to download anything new.
_EARLIER_OLLAMA_DEFAULTS = {
    "text": ("gemma4:e4b", "qwen3.5:9b"),
    "vision": ("qwen3-vl:8b",),
}


# "ollama pull qwen4" without a size installs the same model under this name.
_OLLAMA_LATEST = {
    "qwen4:35b-a3b": "qwen4:latest",
    "qwen3.8:27b": "qwen3.8:latest",
    "qwen3.5:9b": "qwen3.5:latest",
}

_INSTALLED_TTL_SEC = 30
_installed_cache: tuple[float, set[str]] | None = None


def _installed_ollama_models(timeout: float = 5) -> set[str]:
    """Cached for a moment: reading a video asks a model about every frame."""
    global _installed_cache
    if _installed_cache and time.monotonic() - _installed_cache[0] < _INSTALLED_TTL_SEC:
        return _installed_cache[1]
    base = settings.OLLAMA_BASE_URL.rstrip("/").removesuffix("/v1")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=timeout) as response:
            names = {m["name"] for m in json.load(response).get("models", [])}
    except (OSError, ValueError) as exc:
        raise LLMError(
            f"Ollama is not answering at {base}. Install it from https://ollama.com and "
            "start it, or choose a cloud provider on the Settings page."
        ) from exc
    _installed_cache = (time.monotonic(), names)
    return names


def is_any_provider_usable() -> bool:
    """An API key is set, or Ollama is running with at least one model."""
    if any(_provider_api_key(p) for p in DEFAULT_TEXT_MODELS if p != "ollama"):
        return True
    try:
        return bool(_installed_ollama_models(timeout=1))
    except LLMError:
        return False


def is_vision_ready() -> bool:
    """The provider chosen for images has its key, or its local model."""
    provider = active_vision_provider()
    if provider != "ollama":
        return bool(_provider_api_key(provider))
    try:
        installed = _installed_ollama_models(timeout=1)
        model = active_vision_model(provider)
    except LLMError:
        return False
    return (model if ":" in model else f"{model}:latest") in installed


def _default_ollama_model(
    kind: Literal["text", "vision"], installed: set[str] | None = None,
) -> str:
    """The model from ``.env``, else the best known one that is installed."""
    configured = settings.OLLAMA_TEXT_MODEL if kind == "text" else settings.OLLAMA_VISION_MODEL
    if configured:
        return configured
    if installed is None:
        installed = _installed_ollama_models()
    # The small Qwen3.5 models come after the earlier defaults: they would be a
    # step down for someone who already has one of those.
    fitting = fitting_ollama_models()
    strong = [m for m in fitting if m == fitting[0] or not m.startswith("qwen3.5:")]
    for name in (*strong, *_EARLIER_OLLAMA_DEFAULTS[kind], *fitting):
        for tag in (name, _OLLAMA_LATEST.get(name)):
            if tag in installed:
                return tag
    raise LLMError(
        f"No local model is ready. Run: ollama pull {recommended_ollama_model()}  "
        "(or pick one you already have on the Settings page)"
    )


def provider_defaults(provider: str) -> tuple[str, str]:
    """(text, vision) models a request without an explicit model would use."""
    text, vision = DEFAULT_TEXT_MODELS.get(provider, ""), DEFAULT_VISION_MODELS.get(provider, "")
    if provider == "ollama":
        # Without a usable model, keep naming the one to download.
        installed: set[str] = set()
        with contextlib.suppress(LLMError):
            installed = _installed_ollama_models(timeout=1)
        with contextlib.suppress(LLMError):
            text = _default_ollama_model("text", installed)
        with contextlib.suppress(LLMError):
            vision = _default_ollama_model("vision", installed)
    return text, vision


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------


def _b64_data_url(image_bytes: bytes, mime_type: str) -> str:
    return f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode()}"


def is_text_enabled() -> bool:
    return bool(active_text_provider())


def is_vision_enabled() -> bool:
    return bool(active_vision_provider())


def generate_text(
    prompt: str,
    *,
    session_id: str = "",
    action: str = "text",
) -> str:
    """Run a text-only prompt through the active text provider."""
    provider = active_text_provider()
    if not provider:
        raise LLMDisabledError(
            "LLM text features disabled. Set LLM_TEXT_PROVIDER to one of: "
            + ", ".join(sorted(DEFAULT_TEXT_MODELS.keys()))
        )

    require("llm")
    model = active_text_model(provider)
    if provider == "gemini":
        return _gemini_text(prompt, model, session_id=session_id, action=action)
    if provider == "anthropic":
        return _anthropic_text(prompt, model)
    if provider in _OPENAI_COMPAT_BASE_URLS:
        return _openai_compat_text(provider, prompt, model)
    raise LLMError(f"Unknown LLM_TEXT_PROVIDER: {provider!r}")


def generate_from_image(
    image_bytes: bytes,
    mime_type: str,
    prompt: str,
    *,
    session_id: str = "",
    action: str = "vision",
    model_override: str | None = None,
) -> str:
    """Run a vision+text prompt through the active vision provider.

    ``model_override`` lets a caller (e.g. the two-stage sheet detector)
    pin a specific model per call without stomping the session-wide
    contextvar. Useful when a single flow intentionally uses different
    models for different stages.
    """
    provider = active_vision_provider()
    if not provider:
        raise LLMDisabledError(
            "LLM vision features disabled. Set LLM_VISION_PROVIDER to one of: "
            + ", ".join(sorted(DEFAULT_VISION_MODELS.keys()))
        )

    require("llm")
    model = model_override or active_vision_model(provider)
    if provider == "gemini":
        return _gemini_vision(
            image_bytes, mime_type, prompt, model,
            session_id=session_id, action=action,
        )
    if provider == "anthropic":
        return _anthropic_vision(image_bytes, mime_type, prompt, model)
    if provider in _OPENAI_COMPAT_BASE_URLS:
        return _openai_compat_vision(provider, image_bytes, mime_type, prompt, model)
    raise LLMError(f"Unknown LLM_VISION_PROVIDER: {provider!r}")


# --------------------------------------------------------------------------
# Gemini — kept first-class so the existing usage_tracker integration
# continues to work without changes.
# --------------------------------------------------------------------------


def _gemini_client():
    require("llm")
    from google import genai

    if not settings.GOOGLE_API_KEY:
        raise LLMError("GOOGLE_API_KEY is not set but LLM provider is gemini")
    return genai.Client(api_key=settings.GOOGLE_API_KEY)


def _gemini_text(prompt: str, model: str, *, session_id: str, action: str) -> str:
    client = _gemini_client()
    response = client.models.generate_content(model=model, contents=prompt)
    if session_id:
        from app.services.usage_tracker import track_call
        track_call(session_id, action, response)
    return response.text.strip()


def _gemini_vision(
    image_bytes: bytes, mime_type: str, prompt: str, model: str,
    *, session_id: str, action: str,
) -> str:
    client = _gemini_client()
    response = client.models.generate_content(
        model=model,
        contents=[
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image_bytes).decode()}},
                    {"text": prompt},
                ],
            }
        ],
    )
    if session_id:
        from app.services.usage_tracker import track_call
        track_call(session_id, action, response)
    return response.text.strip()


def edit_image_with_gemini(
    image_bytes: bytes, prompt: str, *, session_id: str = "", action: str = "image_edit",
) -> bytes | None:
    """A changed copy of a JPEG, or None if Gemini is not chosen for images or
    sends no picture back. The only place that asks a provider for a picture."""
    if not may_edit_images_with_gemini():
        return None
    client = _gemini_client()
    from google.genai import types

    response = client.models.generate_content(
        model=GEMINI_IMAGE_EDIT_MODEL,
        contents=[{
            "role": "user",
            "parts": [
                {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(image_bytes).decode()}},
                {"text": prompt},
            ],
        }],
        config=types.GenerateContentConfig(response_modalities=["image", "text"]),
    )
    if session_id:
        from app.services.usage_tracker import track_call
        track_call(session_id, action, response)
    for part in response.candidates[0].content.parts:
        if part.inline_data:
            return part.inline_data.data  # the library has already decoded it
    return None


# --------------------------------------------------------------------------
# Anthropic (Claude) — messages API
# --------------------------------------------------------------------------


def _anthropic_client():
    require("llm")
    import anthropic

    if not settings.ANTHROPIC_API_KEY:
        raise LLMError("ANTHROPIC_API_KEY is not set but LLM provider is anthropic")
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)


def _anthropic_reply(msg) -> str:
    if msg.stop_reason == "refusal":
        raise LLMError("Claude declined this request. Try another model on the Settings page.")
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()


def _anthropic_text(prompt: str, model: str) -> str:
    client = _anthropic_client()
    msg = client.messages.create(
        model=model,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
    )
    return _anthropic_reply(msg)


def _anthropic_vision(
    image_bytes: bytes, mime_type: str, prompt: str, model: str,
) -> str:
    client = _anthropic_client()
    msg = client.messages.create(
        model=model,
        max_tokens=16000,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime_type,
                            "data": base64.b64encode(image_bytes).decode(),
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    )
    return _anthropic_reply(msg)


# --------------------------------------------------------------------------
# OpenAI-compatible providers — OpenAI / MiniMax / Qwen / GLM / Ollama
# --------------------------------------------------------------------------


def _openai_compat_client(provider: str):
    require("llm")
    from openai import OpenAI

    api_key = _provider_api_key(provider)
    if provider != "ollama" and not api_key:
        raise LLMError(f"{provider.upper()}_API_KEY is not set but LLM provider is {provider}")
    base_url = _OPENAI_COMPAT_BASE_URLS[provider]
    if provider == "ollama":
        # A large model without a graphics card can need more than the usual ten
        # minutes for a page, and a retry would start the same work again.
        return OpenAI(api_key=api_key, base_url=base_url, max_retries=0, timeout=3600)
    return OpenAI(api_key=api_key, base_url=base_url)


def _openai_compat_chat(provider: str, model: str, content) -> str:
    client = _openai_compat_client(provider)
    request = {"model": model, "messages": [{"role": "user", "content": content}]}
    effort = settings.OLLAMA_REASONING_EFFORT if provider == "ollama" else ""
    if effort not in ("", "default"):
        from openai import BadRequestError

        try:
            resp = client.chat.completions.create(**request, reasoning_effort=effort)
        except BadRequestError:  # this model or Ollama version has no such level
            resp = client.chat.completions.create(**request)
    else:
        resp = client.chat.completions.create(**request)
    text = resp.choices[0].message.content or ""
    # Some reasoning models put their thoughts in the answer itself.
    return re.sub(r"\A\s*<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _openai_compat_text(provider: str, prompt: str, model: str) -> str:
    return _openai_compat_chat(provider, model, prompt)


def _openai_compat_vision(
    provider: str, image_bytes: bytes, mime_type: str, prompt: str, model: str,
) -> str:
    require("llm")
    from openai import APIConnectionError, NotFoundError

    content = [
        {"type": "image_url", "image_url": {"url": _b64_data_url(image_bytes, mime_type)}},
        {"type": "text", "text": prompt},
    ]
    try:
        return _openai_compat_chat(provider, model, content)
    except (LLMError, APIConnectionError, NotFoundError):
        raise  # not running or not installed: nothing to do with images
    except Exception as e:
        # Surface a cleaner error for the common case of a text-only model
        # being configured for vision (especially on Ollama).
        raise LLMUnsupportedError(
            f"{provider} model {model!r} doesn't appear to support vision: {e}"
        ) from e
