# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Optional parts of the install, and what each one still needs on this machine.

The base install only makes slides. ``require("video")`` at the start of a
feature turns a missing package into an instruction the user can follow, and
``report()`` backs ``msp doctor``, ``/api/capabilities`` and the page notices,
so all three always agree.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Iterable
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from app.config import settings

# extra name in pyproject.toml -> modules it must provide
EXTRAS: dict[str, tuple[str, ...]] = {
    "video": ("faster_whisper",),
    "sheet": ("cv2", "numpy", "pdf2image"),
    "sheet-omr": ("oemer",),
    "youtube": ("yt_dlp", "youtube_transcript_api", "numpy", "cv2"),
    "llm": ("openai", "anthropic", "google.genai"),
    "library": ("psycopg",),
    "mcp": ("mcp",),
}
MIN_NODE = 22


class MissingExtraError(RuntimeError):
    """A feature was used whose optional packages are not installed."""

    def __init__(self, extra: str):
        self.extra = extra
        super().__init__(
            f"This feature needs the optional '{extra}' part, which is not installed. "
            f"Stop the app, then run in the project folder: {install_command(extra)}"
        )


def install_command(extra: str) -> str:
    return f"uv sync --project backend --inexact --extra {extra}"


def _module_available(name: str) -> bool:
    try:
        return find_spec(name) is not None
    except ModuleNotFoundError:  # parent package missing, e.g. google.genai
        return False


def is_installed(extra: str) -> bool:
    return all(_module_available(m) for m in EXTRAS[extra])


def require(extra: str) -> None:
    if not is_installed(extra):
        raise MissingExtraError(extra)


@lru_cache(maxsize=1)
def node_major() -> int:
    """Major version of the ``node`` on PATH, or 0 when there is none."""
    node = shutil.which("node")
    if not node:
        return 0
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    match = re.match(r"v(\d+)", out.strip())
    return int(match.group(1)) if match else 0


def npm_packages_current(folder: Path) -> bool:
    """``npm ci`` ran in this folder since its lock file last changed."""
    installed = folder / "node_modules" / ".package-lock.json"
    lock = folder / "package-lock.json"
    return installed.is_file() and installed.stat().st_mtime >= lock.stat().st_mtime


# Steps that are not commands. The web page translates them (featureNotice.steps
# in useLanguage.ts), so keep both in step.
INSTALL_NODE = "Install Node.js 22 or newer"
INSTALL_FFMPEG = "Install ffmpeg"
INSTALL_POPPLER = "Install poppler to open PDF scores"
CHOOSE_AI = "Install Ollama and download a model, or add an API key to backend/.env"
SET_DATABASE = "Set DATABASE_URL in backend/.env"


def _feature(
    name: str, extra: str | None, problems: Iterable[str] = (), hints: Iterable[str] = (),
) -> dict:
    """``hints`` widen a feature that already works; ``problems`` block it."""
    missing = [install_command(extra)] if extra and not is_installed(extra) else []
    missing += problems
    return {"feature": name, "ready": not missing, "to_fix": [*missing, *hints]}


def report() -> list[dict]:
    """Every feature with ``ready`` and the exact steps that are left."""
    from app.services.llm_service import is_any_provider_usable

    old_node = node_major() < MIN_NODE
    video = [INSTALL_NODE] if old_node else []
    if not npm_packages_current(settings.REMOTION_PROJECT_DIR):
        video.append("npm ci --prefix remotion")
    youtube = [INSTALL_NODE] if old_node else []
    if not shutil.which("ffmpeg"):
        youtube.append(INSTALL_FFMPEG)

    return [
        _feature("slides", None),
        _feature("video", "video", video),
        _feature("sheet", "sheet", hints=[] if shutil.which("pdftoppm") else [INSTALL_POPPLER]),
        _feature("sheet-omr", "sheet-omr"),
        _feature("youtube", "youtube", youtube),
        _feature("llm", "llm", [] if is_any_provider_usable() else [CHOOSE_AI]),
        _feature("library", "library", [] if settings.DATABASE_URL else [SET_DATABASE]),
        _feature("mcp", "mcp"),
    ]
