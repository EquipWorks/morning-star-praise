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
import sys
from collections.abc import Iterable
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from app.config import settings

# extra name in pyproject.toml -> modules it must provide
EXTRAS: dict[str, tuple[str, ...]] = {
    "video": ("faster_whisper",),
    "sheet": ("cv2", "numpy", "pdf2image"),
    "sheet-omr": ("oemer", "cv2", "numpy", "pdf2image"),
    "youtube": ("yt_dlp", "youtube_transcript_api", "numpy", "cv2"),
    "llm": ("openai", "anthropic", "google.genai"),
    "library": ("psycopg",),
    "mcp": ("mcp",),
}
MIN_NODE = (22, 12)  # what Vite needs to build the pages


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


def npm_ci_command(folder: str) -> str:
    # PowerShell's default policy blocks the npm.ps1 script behind plain "npm".
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    return f"{npm} ci --prefix {folder}"


def is_installed(extra: str) -> bool:
    return all(_module_available(m) for m in EXTRAS[extra])


def require(extra: str) -> None:
    if not is_installed(extra):
        raise MissingExtraError(extra)


@lru_cache(maxsize=1)
def node_version() -> tuple[int, int]:
    """Major and minor version of the ``node`` on PATH, or (0, 0) without one."""
    node = shutil.which("node")
    if not node:
        return (0, 0)
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return (0, 0)
    match = re.match(r"v(\d+)\.(\d+)", out.strip())
    return (int(match[1]), int(match[2])) if match else (0, 0)


def npm_packages_current(folder: Path) -> bool:
    """``npm ci`` ran in this folder since its lock file last changed."""
    installed = folder / "node_modules" / ".package-lock.json"
    lock = folder / "package-lock.json"
    return installed.is_file() and installed.stat().st_mtime >= lock.stat().st_mtime


# Steps that are not commands. The web page translates them (featureNotice.steps
# in useLanguage.ts), so keep both in step.
INSTALL_NODE = "Install Node.js 22.12 or newer"
INSTALL_FFMPEG = "Install ffmpeg"
INSTALL_POPPLER = "Install poppler to open PDF scores"
CHOOSE_AI = "Install Ollama and download a model, or add an API key to backend/.env"
CHOOSE_MODEL = "Choose one of your local models in Settings, or download the one recommended there"
SET_DATABASE = "Set DATABASE_URL in backend/.env"
START_DATABASE = "Start the database that DATABASE_URL in backend/.env points to"
RESUME_CLEANUP = (
    "Old results are kept until the Songs Library can be read. "
    "If you do not use it, first copy the files you want to keep from backend/output "
    "to another folder, then remove DATABASE_URL from backend/.env"
)


def _feature(
    name: str, extra: str | None, problems: Iterable[str] = (), hints: Iterable[str] = (),
) -> dict:
    """``hints`` widen a feature that already works; ``problems`` block it."""
    missing = [install_command(extra)] if extra and not is_installed(extra) else []
    missing += problems
    return {"feature": name, "ready": not missing, "to_fix": [*missing, *hints]}


def frame_reading_steps(check_services: bool = True) -> list[str]:
    """What is still missing to read lyrics from the pictures of a YouTube video."""
    from app.services.llm_service import has_other_local_models, is_vision_ready

    steps = [] if is_installed("youtube") else [install_command("youtube")]
    if node_version() < MIN_NODE:
        steps.append(INSTALL_NODE)
    if not shutil.which("ffmpeg"):
        steps.append(INSTALL_FFMPEG)
    if not _module_available("paddleocr"):  # reads text without a model, if someone has it
        if not is_installed("llm"):
            steps.append(install_command("llm"))
        if check_services and not is_vision_ready():
            steps.append(CHOOSE_MODEL if has_other_local_models("vision") else CHOOSE_AI)
    return steps


def _library_steps(check_services: bool) -> list[str]:
    if not check_services:
        return []
    if not settings.DATABASE_URL:
        return [SET_DATABASE]
    if not is_installed("library"):
        return [RESUME_CLEANUP]  # after the install command
    from app.services.library_service import is_readable

    return [] if is_readable() else [START_DATABASE, RESUME_CLEANUP]


def report(check_services: bool = True) -> list[dict]:
    """Every feature with ``ready`` and the exact steps that are left.

    Without ``check_services`` it looks only at what is installed here, not at
    API keys, Ollama or the database."""
    from app.services.llm_service import has_other_local_models, is_any_provider_usable

    video = [INSTALL_NODE] if node_version() < MIN_NODE else []
    if not npm_packages_current(settings.REMOTION_PROJECT_DIR):
        video.append(npm_ci_command("remotion"))

    return [
        _feature("slides", None),
        _feature("video", "video", video),
        _feature("sheet", "sheet", hints=[] if shutil.which("pdftoppm") else [INSTALL_POPPLER]),
        _feature("sheet-omr", "sheet-omr"),
        _feature("youtube", "youtube"),
        _feature("youtube-frames", None, frame_reading_steps(check_services)),
        _feature("llm", "llm",
                 [] if not check_services or is_any_provider_usable() else [CHOOSE_AI],
                 [CHOOSE_MODEL] if check_services and has_other_local_models("text") else []),
        _feature("library", "library", _library_steps(check_services)),
        _feature("mcp", "mcp"),
    ]
