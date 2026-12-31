# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""GET /api/llm/status — tell the frontend which providers are configured.

Returns per-provider ``configured`` flags so the Settings UI can gray out
providers whose API key is missing from ``.env`` and show actionable
instructions. API keys themselves never leave the server.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

from app import hardware
from app.config import settings
from app.hardware import recommended_ollama_model
from app.services import llm_service

router = APIRouter()


_PROVIDERS_META = [
    {
        "key": "openai",
        "label": "OpenAI",
        "env_var": "OPENAI_API_KEY",
        "get_key_url": "https://platform.openai.com/api-keys",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "anthropic",
        "label": "Anthropic (Claude)",
        "env_var": "ANTHROPIC_API_KEY",
        "get_key_url": "https://console.anthropic.com/",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "gemini",
        "label": "Google Gemini",
        "env_var": "GOOGLE_API_KEY",
        "get_key_url": "https://aistudio.google.com/app/apikey",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "minimax",
        "label": "MiniMax",
        "env_var": "MINIMAX_API_KEY",
        "get_key_url": "https://platform.minimax.io/",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "qwen",
        "label": "Qwen (Alibaba DashScope)",
        "env_var": "DASHSCOPE_API_KEY",
        "get_key_url": "https://dashscope.console.aliyun.com/",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "glm",
        "label": "GLM (Zhipu)",
        "env_var": "ZHIPU_API_KEY",
        "get_key_url": "https://open.bigmodel.cn/",
        "supports_text": True,
        "supports_vision": True,
    },
    {
        "key": "ollama",
        "label": "Ollama (local)",
        "env_var": None,  # no API key, local daemon
        "get_key_url": "https://ollama.com/",
        "supports_text": True,
        "supports_vision": True,
    },
]


def _key_configured(provider_key: str) -> bool:
    mapping = {
        "openai": settings.OPENAI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
        "gemini": settings.GOOGLE_API_KEY,
        "minimax": settings.MINIMAX_API_KEY,
        "qwen": settings.DASHSCOPE_API_KEY,
        "glm": settings.ZHIPU_API_KEY,
        "ollama": "local",  # always "configured" — reachability is a runtime concern
    }
    return bool(mapping.get(provider_key))


def _capabilities(name: str) -> list[str]:
    """Empty when Ollama does not say what the model can do."""
    try:
        return llm_service.ask_ollama("/api/show", {"name": name}).get("capabilities") or []
    except llm_service.LLMError:
        return []


@router.get("/ollama-models")
async def ollama_models():
    """What Settings needs to explain and change the choice of a local model.

    ``automatic`` is what a blank setting uses, "" when nothing suitable is
    installed; ``installed`` says from how much memory each model is recommended.
    """
    answer = {
        "available": False, "text": [], "vision": [], "installed": [],
        "recommended": recommended_ollama_model(),
        "memory_gb": round(hardware.memory_gb()),
        "automatic": {"text": "", "vision": ""},
    }
    try:
        names = sorted(await asyncio.to_thread(llm_service.list_ollama_models))
    except llm_service.LLMError as exc:
        # The page has its own words for the usual case, that Ollama is not running.
        answered = isinstance(exc, (llm_service.NoModelListError, llm_service.ServerProblemError))
        return {**answer, "error": str(exc), "server_problem": answered}

    found = dict(zip(names, await asyncio.gather(
        *(asyncio.to_thread(_capabilities, name) for name in names))))
    return {
        **answer,
        "available": True,
        # Unknown means "may write text": safer than hiding the model.
        "text": [n for n, can in found.items() if not can or {"completion", "vision"} & set(can)],
        "vision": [n for n, can in found.items() if "vision" in can],
        "recommended": llm_service.installed_tag(answer["recommended"], set(names)) or answer["recommended"],
        "installed": llm_service.ollama_model_notes(set(names)),
        "automatic": {
            kind: llm_service.automatic_ollama_model(kind, set(names)) for kind in ("text", "vision")
        },
    }


@router.get("/status")
async def llm_status():
    # Reflect any per-request overrides the middleware applied from X-LLM-*
    # headers, so the frontend sees the active provider for *this* session
    # — not just what .env says.
    active_text = llm_service.active_text_provider()
    active_vision = llm_service.active_vision_provider()

    providers = []
    for meta in _PROVIDERS_META:
        # Asks the local Ollama server what is installed, so not on the event loop.
        text_model, vision_model = await asyncio.to_thread(
            llm_service.provider_defaults, meta["key"])
        providers.append({
            **meta,
            "configured": _key_configured(meta["key"]),
            "default_text_model": text_model,
            "default_vision_model": vision_model,
        })

    return {
        "active": {
            "text_provider": active_text,
            "vision_provider": active_vision,
        },
        "env_defaults": {
            "text_provider": settings.LLM_TEXT_PROVIDER,
            "vision_provider": settings.LLM_VISION_PROVIDER,
        },
        "providers": providers,
    }
