# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import os
import tomllib
from functools import cached_property
from pathlib import Path

from app.hardware import whisper_model
from app.secrets import get_secret

BASE_DIR = Path(__file__).resolve().parent.parent


def _number(key: str, default: int) -> int:
    value = get_secret(key, str(default))
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"{key} in backend/.env must be a whole number, not {value!r}") from None


def _port(key: str, default: int) -> int:
    value = _number(key, default)
    if not 0 < value < 65536:
        raise ValueError(f"{key} in backend/.env must be between 1 and 65535, not {value}")
    return value


def _api_key(name: str) -> cached_property:
    """Read when a feature first asks for it: most commands, and the MCP server
    for AI agents, never need one."""
    return cached_property(lambda self: get_secret(name))


def _provider(key: str, default: str) -> str:
    """An empty value switches the feature off; a missing one means the default."""
    return "" if os.environ.get(key) == "" else get_secret(key, default).strip().lower()


class Settings:
    APP_NAME = "晨星赞美 · Morning Star Praise"
    VERSION = tomllib.loads((BASE_DIR / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    # No login protects the API, so it only listens on this computer unless
    # the owner opts in to sharing it on the network.
    BACKEND_HOST = get_secret("BACKEND_HOST", "127.0.0.1")
    BACKEND_PORT = _port("BACKEND_PORT", 8000)
    FRONTEND_URL = get_secret("FRONTEND_URL", "http://localhost:5173")

    # Directories
    BACKGROUNDS_DIR = BASE_DIR / "data" / "backgrounds" / "defaults"
    UPLOADS_DIR = BASE_DIR / "uploads"
    OUTPUT_DIR = BASE_DIR / "output"
    AGENT_OUTPUT_DIR = BASE_DIR / "agent_output"  # kept until the user deletes it
    VIDEO_WORK_DIR = BASE_DIR / "uploads" / "video_jobs"
    EXTRACTED_BG_DIR = BASE_DIR / "uploads" / "extracted_bgs"

    # PPT defaults
    MAX_LINES_PER_SLIDE = 8
    PREFERRED_LINES_PER_SLIDE = 6
    DEFAULT_FONT_SIZE_EN = 36
    DEFAULT_FONT_SIZE_ZH = 40
    TITLE_FONT_SIZE = 48
    SLIDE_WIDTH_INCHES = 13.333
    SLIDE_HEIGHT_INCHES = 7.5

    # Upload limits
    MAX_UPLOAD_SIZE_MB = 10
    MAX_AUDIO_UPLOAD_SIZE_MB = 50  # MP3s can be larger than images

    # Video generation — rendered via Remotion. "auto" picks a Whisper size
    # that leaves room for the render: see app/hardware.py.
    WHISPER_MODEL = whisper_model(get_secret("WHISPER_MODEL", "auto"))
    WHISPER_COMPUTE_TYPE = get_secret("WHISPER_COMPUTE_TYPE", "int8")
    WHISPER_CPU_THREADS = _number("WHISPER_CPU_THREADS", 4)
    WHISPER_NUM_WORKERS = _number("WHISPER_NUM_WORKERS", 1)
    FRONTEND_DIR = BASE_DIR.parent / "frontend"
    REMOTION_PROJECT_DIR = BASE_DIR.parent / "remotion"
    REMOTION_RENDER_TIMEOUT_SEC = 1800
    REMOTION_BROWSER_EXECUTABLE = get_secret("REMOTION_BROWSER_EXECUTABLE", "")

    # File cleanup
    OUTPUT_CLEANUP_HOURS = 1
    # Pictures and scores an open page may still use. Only the browser knows
    # that, and a slide deck is often made over several days.
    UPLOAD_CLEANUP_HOURS = 7 * 24

    # Songs Library (optional PostgreSQL)
    DATABASE_URL = get_secret("DATABASE_URL")

    # LLM provider selection — see llm_service.py for supported values.
    # Empty string = "LLM features disabled". Text and vision can use
    # different providers so you can run e.g. Ollama text + Gemini vision.
    # Both default to ollama, which runs on this computer: lyrics and pictures go
    # to a cloud provider only when someone chose it, here or in Settings.
    LLM_TEXT_PROVIDER = _provider("LLM_TEXT_PROVIDER", "ollama")
    LLM_VISION_PROVIDER = _provider("LLM_VISION_PROVIDER", "ollama")

    # Per-provider API keys. Each is optional — only the ones you route to
    # via LLM_*_PROVIDER need to be set.
    GOOGLE_API_KEY = _api_key("GOOGLE_API_KEY")
    OPENAI_API_KEY = _api_key("OPENAI_API_KEY")
    ANTHROPIC_API_KEY = _api_key("ANTHROPIC_API_KEY")
    MINIMAX_API_KEY = _api_key("MINIMAX_API_KEY")
    DASHSCOPE_API_KEY = _api_key("DASHSCOPE_API_KEY")  # Alibaba Qwen
    ZHIPU_API_KEY = _api_key("ZHIPU_API_KEY")  # Zhipu GLM

    # MiniMax keys belong to one region, each with its own address. Blank keeps
    # the address this app has always used.
    MINIMAX_BASE_URL = get_secret("MINIMAX_BASE_URL", "https://api.minimax.chat/v1")

    # Model overrides — defaults are set per-provider in llm_service.
    LLM_TEXT_MODEL = get_secret("LLM_TEXT_MODEL", "")
    LLM_VISION_MODEL = get_secret("LLM_VISION_MODEL", "")

    # Ollama (local) — the standard port. By number, because Windows spends two
    # seconds on every new connection to "localhost" trying IPv6 first. Blank models
    # are chosen at call time from what is installed and fits this computer;
    # see llm_service._automatic_order.
    OLLAMA_BASE_URL = get_secret("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    OLLAMA_TEXT_MODEL = get_secret("OLLAMA_TEXT_MODEL", "")
    OLLAMA_VISION_MODEL = get_secret("OLLAMA_VISION_MODEL", "")
    # How much a local model thinks before it answers. "none" is several times
    # faster and enough for translation and OCR; "default" leaves it to the model.
    OLLAMA_REASONING_EFFORT = get_secret("OLLAMA_REASONING_EFFORT", "none")


settings = Settings()
