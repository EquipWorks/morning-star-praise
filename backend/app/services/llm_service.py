# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Provider-agnostic LLM interface — one text call, one vision call.

Supported providers (configured via ``LLM_TEXT_PROVIDER`` / ``LLM_VISION_PROVIDER``):

    openai      OpenAI GPT                  (OpenAI SDK, api.openai.com)
    anthropic   Claude Sonnet / Haiku       (Anthropic SDK)
    gemini      Google Gemini               (google-genai SDK)
    minimax     MiniMax                     (OpenAI-compatible, MINIMAX_BASE_URL)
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
from http.client import HTTPException
from typing import Literal
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit, urlunsplit

from app import hardware
from app.config import settings
from app.hardware import OLLAMA_MODELS, fitting_ollama_models, recommended_ollama_model
from app.optional import ADD_KEY, CHECK_SERVER, CHOOSE_AI, CHOOSE_MODEL, CHOOSE_PROVIDER, require

logger = logging.getLogger(__name__)

TextProvider = Literal["openai", "anthropic", "gemini", "minimax", "qwen", "glm", "ollama", ""]
VisionProvider = TextProvider
ModelKind = Literal["text", "vision"]


class LLMError(RuntimeError):
    """Base class for LLM routing errors — use the more specific subclasses."""


class LLMDisabledError(LLMError):
    """Raised when LLM_*_PROVIDER is empty — the caller's feature is unavailable
    in pure-local mode. Callers surface this to the user as a configuration hint."""


class NoModelListError(LLMError):
    """The server at OLLAMA_BASE_URL answers, but does not list its models."""


class ServerProblemError(LLMError):
    """The server at OLLAMA_BASE_URL answers, but refuses the login or fails."""


class ModelListRefusedError(ServerProblemError):
    """The server does not give its list of models. It may still answer with a named one."""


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


def _model_in_env(kind: ModelKind, provider: str) -> str:
    """LLM_*_MODEL belongs to the provider named next to it. When a request
    chooses another one, that provider would not know the model."""
    chosen, model = (
        (settings.LLM_TEXT_PROVIDER, settings.LLM_TEXT_MODEL) if kind == "text"
        else (settings.LLM_VISION_PROVIDER, settings.LLM_VISION_MODEL))
    return model if chosen == provider else ""


def active_text_model(provider: str) -> str:
    return _text_model_cv.get() or _model_in_env("text", provider) or (
        _default_ollama_model("text") if provider == "ollama" else DEFAULT_TEXT_MODELS.get(provider, "")
    )


def active_vision_model(provider: str) -> str:
    return _vision_model_cv.get() or _model_in_env("vision", provider) or (
        _default_ollama_model("vision") if provider == "ollama" else DEFAULT_VISION_MODELS.get(provider, "")
    )


# --------------------------------------------------------------------------
# Per-provider defaults — picked to balance quality, cost, and availability.
# LLM_TEXT_MODEL / LLM_VISION_MODEL replace those of the providers named in .env.
# --------------------------------------------------------------------------

DEFAULT_TEXT_MODELS = {
    "openai": "gpt-6-luna",
    "anthropic": "claude-haiku-5-5",
    "gemini": "gemini-3.5-flash-lite",
    "minimax": "MiniMax-M3",
    "qwen": "qwen3.7-plus",
    "glm": "glm-4.7-flash",
}

DEFAULT_VISION_MODELS = {
    "openai": "gpt-6-luna",
    "anthropic": "claude-sonnet-5-6",
    "gemini": "gemini-3.8-flash",
    "minimax": "MiniMax-M3",
    "qwen": "qwen3.7-plus",
    "glm": "glm-4.6v-flash",
}

GEMINI_IMAGE_EDIT_MODEL = "gemini-3.1-flash-lite-image"

_OPENAI_COMPAT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "minimax": settings.MINIMAX_BASE_URL,
    "qwen": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "glm": "https://open.bigmodel.cn/api/paas/v4",
    "ollama": "",  # see _ollama_address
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

# What this app used, without asking, before it matched the model to the computer.
# Someone who still has these keeps them, whatever the memory: they already worked.
_EARLIER_OLLAMA_DEFAULT = {"text": "gemma4:e4b", "vision": "qwen3-vl:8b"}


# "ollama pull qwen4" without a size installs the same model under this name.
_OLLAMA_LATEST = {
    "qwen4:35b-a3b": "qwen4:latest",
    "qwen3.8:27b": "qwen3.8:latest",
    "qwen3.5:9b": "qwen3.5:latest",
}

_INSTALLED_TTL_SEC = 30
_NO_ANSWER_TTL_SEC = 5
_installed_cache: tuple[float, set[str]] | None = None
_no_answer: tuple[float, LLMError] | None = None


def _ollama_address() -> tuple[str, dict[str, str]]:
    """OLLAMA_BASE_URL without its login, safe to show, and the headers for that
    login. Every request must use these, so that the login itself cannot reach
    an error, a page or a log."""
    try:
        url = urlsplit(settings.OLLAMA_BASE_URL.strip().rstrip("/"))
        _ = url.port
        clear = "@" not in url.path + url.query + url.fragment
    except ValueError:
        clear = False
    if not clear:
        raise ServerProblemError(
            "The address in OLLAMA_BASE_URL cannot be read. In a login, write special "
            "characters the way web addresses do, for example %23 for # and %2F for /."
        )
    if url.scheme not in ("http", "https"):
        raise ServerProblemError("The address in OLLAMA_BASE_URL is not complete. "
                       "It should look like http://127.0.0.1:11434/v1")
    login, _, host = url.netloc.rpartition("@")
    headers = {}
    if login:
        headers["Authorization"] = "Basic " + base64.b64encode(unquote(login).encode()).decode()
    return urlunsplit((url.scheme, host, url.path, "", "")), headers


_NO_MODEL_LIST = ("The server at {} answers, but does not list its models. "
                  "In backend/.env, check OLLAMA_BASE_URL, or name the model "
                  "after OLLAMA_TEXT_MODEL and OLLAMA_VISION_MODEL.")


def _login_refused(base: str) -> str:
    return f"The server at {base} refused the login. Check the login in OLLAMA_BASE_URL in backend/.env."


def ask_ollama(path: str, payload: dict | None = None, timeout: float = 5) -> dict:
    """One request to Ollama's own API (``/api/...``)."""
    base, headers = _ollama_address()
    base = base.removesuffix("/v1")
    try:
        request = urllib.request.Request(
            base + path, headers={"Content-Type": "application/json"},
            data=json.dumps(payload).encode() if payload is not None else None,
        )
        for name, value in headers.items():  # the login is for this address only
            request.add_unredirected_header(name, value)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        status = exc.code
    except ValueError:  # an answer, but not in Ollama's form
        status = 404
    except HTTPException:
        status = 0
    except OSError:
        status = None
    # Raised here, not above, so that the first error with its address is not kept.
    if status in (404, 405, 501):
        raise NoModelListError(_NO_MODEL_LIST.format(base))
    if status in (401, 403):
        raise (ServerProblemError if status == 401 else ModelListRefusedError)(_login_refused(base))
    if status is not None:
        raise (ModelListRefusedError if status == 400 else ServerProblemError)(
            f"The server at {base} does not work properly"
            f"{f' (error {status})' if status else ''}. Check or restart it, then try again.")
    raise LLMError(
        f"Ollama is not answering at {base}. Install it from https://ollama.com and "
        "start it, or choose a cloud provider on the Settings page."
    )


def _installed_ollama_models(timeout: float = 5) -> set[str]:
    """Cached for a moment: reading a video asks a model about every frame."""
    global _installed_cache, _no_answer
    if _installed_cache and time.monotonic() - _installed_cache[0] < _INSTALLED_TTL_SEC:
        return _installed_cache[1]
    # A quick look for the setup report happens several times in a row.
    if timeout <= 1 and _no_answer and time.monotonic() - _no_answer[0] < _NO_ANSWER_TTL_SEC:
        raise type(_no_answer[1])(str(_no_answer[1]))
    try:
        return list_ollama_models(timeout)
    except LLMError as exc:
        _no_answer = (time.monotonic(), exc)
        raise


def list_ollama_models(timeout: float = 5) -> set[str]:
    """Ask Ollama now, and remember the answer if it is a list of models."""
    global _installed_cache
    answer = ask_ollama("/api/tags", timeout=timeout)
    known = isinstance(answer, dict) and isinstance(answer.get("models", 0), list | None)
    models = (answer["models"] or []) if known else []
    names = {m["name"] for m in models if isinstance(m, dict) and m.get("name")}
    if not known or (models and not names):  # not Ollama itself
        raise NoModelListError(_NO_MODEL_LIST.format(_ollama_address()[0].removesuffix("/v1")))
    _installed_cache = (time.monotonic(), names)
    return names


def is_any_key_set() -> bool:
    return any(_provider_api_key(p) for p in DEFAULT_TEXT_MODELS)


def model_problem(kind: ModelKind) -> tuple[str, str]:
    """Why the model for text or images cannot be used: the step for the setup
    report, and the same in full. ("", "") when nothing is known to be missing."""
    provider = active_text_provider() if kind == "text" else active_vision_provider()
    no_ai = CHOOSE_PROVIDER if is_any_key_set() else CHOOSE_AI
    if not provider:
        return no_ai, no_ai
    if provider != "ollama":
        return ("", "") if _provider_api_key(provider) else (ADD_KEY, ADD_KEY)
    installed: set[str] = set()
    try:
        installed = _installed_ollama_models(timeout=1)
        model = active_text_model(provider) if kind == "text" else active_vision_model(provider)
    except (NoModelListError, ModelListRefusedError) as exc:
        # Another local server, which only the request itself can check.
        named = (_text_model_cv if kind == "text" else _vision_model_cv).get() or _configured_ollama_model(kind)
        return ("", "") if named else (CHECK_SERVER, str(exc))
    except ServerProblemError as exc:
        return CHECK_SERVER, str(exc)
    except LLMError as exc:
        return CHOOSE_MODEL if installed else no_ai, str(exc)
    if (model if ":" in model else f"{model}:latest") in installed:
        return "", ""
    return CHOOSE_MODEL if installed else no_ai, _not_installed(model)


def _not_installed(model: str) -> str:
    return (f"The local model {model} is not installed. Run: ollama pull {model}  "
            "(or choose another one in Settings)")


def _configured_ollama_model(kind: ModelKind) -> str:
    if kind == "text":
        return _model_in_env(kind, "ollama") or settings.OLLAMA_TEXT_MODEL
    return _model_in_env(kind, "ollama") or settings.OLLAMA_VISION_MODEL


def _automatic_order(kind: ModelKind) -> list[str]:
    """Models that may be used without being named, best first: the one
    recommended for this computer, then the others that fit. The earlier default
    comes before the small Qwen3.5 models, so nobody is moved off it by those."""
    recommended, *others = fitting_ollama_models()
    small = next((i for i, m in enumerate(others) if m.startswith("qwen3.5:")), len(others))
    return [recommended, *others[:small], _EARLIER_OLLAMA_DEFAULT[kind], *others[small:]]


def installed_tag(name: str, installed: set[str]) -> str:
    """The name a model is installed under: its own or ":latest". "" if it is not."""
    return next((tag for tag in (name, _OLLAMA_LATEST.get(name)) if tag in installed), "")


def automatic_ollama_model(kind: ModelKind, installed: set[str]) -> str:
    """The model from ``.env``, else the best installed one that fits, else ""."""
    if configured := _configured_ollama_model(kind):
        return configured
    tags = (installed_tag(name, installed) for name in _automatic_order(kind))
    return next((tag for tag in tags if tag), "")


def ollama_model_notes(installed: set[str]) -> list[dict]:
    """Installed local models with the memory each is recommended from, or None
    for one this app was not tested with. Leaves out models Ollama runs online."""
    names = {alias: name for name, alias in _OLLAMA_LATEST.items()}
    minimum = {name: gb for gb, name in OLLAMA_MODELS}
    return [
        {"name": tag, "min_gb": minimum.get(names.get(tag, tag))}
        for tag in sorted(installed) if not tag.endswith("cloud")
    ]


def _no_automatic_model(kind: ModelKind, installed: set[str]) -> str:
    memory = round(hardware.memory_gb())
    parts = ["No local model was chosen automatically.",
             f"This computer has {memory} GB of memory." if memory
             else "The memory size of this computer could not be read."]
    choose = ""
    if notes := ollama_model_notes(installed):
        parts.append("Installed: " + ", ".join(
            f"{n['name']} (recommended from {n['min_gb']} GB)" if n["min_gb"]
            else f"{n['name']} (not tested with this app)" if n["min_gb"] is None
            else n["name"] for n in notes) + ".")
        one = "it" if len(notes) == 1 else "one"
        reads = ", if it can read images," if kind == "vision" else ""
        choose = f"Choose {one}{reads} in Settings if you want to try it, or run"
    parts.append(f"{choose or 'Run'}: ollama pull {recommended_ollama_model()}")
    return " ".join(parts)


def _default_ollama_model(kind: ModelKind) -> str:
    if configured := _configured_ollama_model(kind):  # used as is, and without asking Ollama first
        return configured
    installed = _installed_ollama_models()
    model = automatic_ollama_model(kind, installed)
    if not model:
        raise LLMError(_no_automatic_model(kind, installed))
    return model


def provider_defaults(provider: str) -> tuple[str, str]:
    """(text, vision) models a request without an explicit model would use, or
    "" when no installed local model would be."""
    if provider != "ollama":
        return DEFAULT_TEXT_MODELS.get(provider, ""), DEFAULT_VISION_MODELS.get(provider, "")
    installed: set[str] = set()
    with contextlib.suppress(LLMError):
        installed = _installed_ollama_models(timeout=1)
    return automatic_ollama_model("text", installed), automatic_ollama_model("vision", installed)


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
            + ", ".join(sorted([*DEFAULT_TEXT_MODELS, "ollama"]))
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
            + ", ".join(sorted([*DEFAULT_VISION_MODELS, "ollama"]))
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
        base_url, headers = _ollama_address()
        return OpenAI(api_key=api_key, base_url=base_url, default_headers=headers,
                      max_retries=0, timeout=3600)
    return OpenAI(api_key=api_key, base_url=base_url)


def _openai_compat_chat(provider: str, model: str, content) -> str:
    from openai import AuthenticationError, InternalServerError, NotFoundError, PermissionDeniedError

    try:
        return _openai_compat_reply(provider, model, content)
    except (AuthenticationError, PermissionDeniedError) as exc:
        if provider != "ollama":
            raise LLMError(f"{provider} refused the API key or does not allow this model. "
                           "Check the key in backend/.env and the model in Settings.") from exc
        base, login = _ollama_address()
        if not login:  # for example an online model without an Ollama account
            raise ServerProblemError(f"Ollama does not allow the model {model}: {exc.message}") from exc
        raise ServerProblemError(_login_refused(base)) from exc
    except InternalServerError as exc:
        if provider != "ollama":
            raise
        raise ServerProblemError(f"Ollama could not answer with the model {model}: {exc.message}") from exc
    except NotFoundError as exc:
        if provider != "ollama":
            raise
        raise LLMError(_not_installed(model)) from exc


def _openai_compat_reply(provider: str, model: str, content) -> str:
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
