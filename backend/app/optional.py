# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Optional parts of the install, and what each one still needs on this machine.

The base install only makes slides. ``require("video")`` at the start of a
feature turns a missing package into an instruction the user can follow, and
``report()`` backs ``msp doctor``, ``/api/capabilities`` and the page notices,
so all three always agree.
"""
from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from contextlib import suppress
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

from app.config import settings

# extra name in pyproject.toml -> modules it must provide
EXTRAS: dict[str, tuple[str, ...]] = {
    "video": ("faster_whisper",),
    "sheet": ("cv2", "numpy", "pdf2image"),
    "sheet-omr": ("oemer", "onnxruntime", "cv2", "numpy", "pdf2image"),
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


def _is_older_mac() -> bool:
    return sys.platform == "darwin" and (
        platform.machine() == "x86_64" or int(platform.mac_ver()[0].split(".")[0] or 0) < 14)


def install_command(extra: str) -> str:
    sync = "uv sync --project backend --inexact"
    if extra == "sheet-omr" and sys.version_info >= (3, 14) and _is_older_mac():
        # onnxruntime has no build for this combination. Another Python means a new
        # environment, so name the parts that are there now as well.
        keep = [e for e in EXTRAS if e != extra and is_installed(e)]
        return "uv python pin --project backend 3.13 && " + sync + "".join(
            f" --extra {e}" for e in [*keep, extra])
    return f"{sync} --extra {extra}"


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


def forget_npm_packages(folder: Path) -> None:
    """Have them installed again: npm can leave its list behind without all of them,
    for example when two of it ran at the same time."""
    with suppress(OSError):
        (folder / "node_modules" / ".package-lock.json").unlink()


def video_installed(remotion: Path) -> bool:
    """Every part of making videos is installed, whose steps ``report()`` lists."""
    return is_installed("video") and node_version() >= MIN_NODE and npm_packages_current(remotion)


# Steps that are not commands. The web page translates them (featureNotice.steps
# in useLanguage.ts), so keep both in step.
INSTALL_NODE = "Install Node.js 22.12 or newer, then open a new terminal in the project folder"
INSTALL_FFMPEG = "Install ffmpeg"
INSTALL_POPPLER = "Install poppler to open PDF scores"
CHOOSE_AI = "Install Ollama and download a model, or add an API key to backend/.env"
CHOOSE_PROVIDER = "Choose the provider of your API key in Settings, or install Ollama and download a model"
CHECK_SERVER = "Check the server and the login in OLLAMA_BASE_URL in backend/.env"
ADD_KEY = "Add the API key of the provider you chose to backend/.env, or choose another one in Settings"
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


def _model_steps(kind: str, check_services: bool, settings_known: bool) -> list[str]:
    from app.services import llm_service

    if not check_services:
        return []
    step = llm_service.model_problem(kind)[0]
    if not step or _may_be_done_in_settings(step, settings_known):
        return []
    return [step]


def _may_be_done_in_settings(step: str, settings_known: bool) -> bool:
    from app.services import llm_service

    return step != ADD_KEY and not settings_known and llm_service.is_any_key_set()


def _model_hints(kind: str, check_services: bool, settings_known: bool) -> list[str]:
    """For the command line, where a key counts as ready: what is left to do for
    someone who has not chosen its provider in Settings."""
    from app.services import llm_service

    if not check_services:
        return []
    step = llm_service.model_problem(kind)[0]
    return [step] if step and _may_be_done_in_settings(step, settings_known) else []


def frame_reading_steps(check_services: bool = True, settings_known: bool = True) -> list[str]:
    """What is still missing to read lyrics from the pictures of a YouTube video."""
    steps = [] if is_installed("youtube") else [install_command("youtube")]
    if node_version() < MIN_NODE:
        steps.append(INSTALL_NODE)
    if not shutil.which("ffmpeg"):
        steps.append(INSTALL_FFMPEG)
    if not _module_available("paddleocr"):  # reads text without a model, if someone has it
        if not is_installed("llm"):
            steps.append(install_command("llm"))
        steps += _model_steps("vision", check_services, settings_known)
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


def report(check_services: bool = True, settings_known: bool = True) -> list[dict]:
    """Every feature with ``ready`` and the exact steps that are left.

    Without ``check_services`` it looks only at what is installed here, not at
    API keys, Ollama or the database. ``settings_known`` is false outside the
    browser, which keeps the choice made in Settings: any key may be in use there."""
    known = (check_services, settings_known)
    video = [INSTALL_NODE] if node_version() < MIN_NODE else []
    if not npm_packages_current(settings.REMOTION_PROJECT_DIR):
        video.append(npm_ci_command("remotion"))

    return [
        _feature("slides", None),
        _feature("video", "video", video),
        _feature("sheet", "sheet", hints=[] if shutil.which("pdftoppm") else [INSTALL_POPPLER]),
        _feature("sheet-omr", "sheet-omr"),
        _feature("youtube", "youtube"),
        _feature("youtube-frames", None, frame_reading_steps(*known),
                 [] if _module_available("paddleocr") else _model_hints("vision", *known)),
        _feature("llm", "llm", _model_steps("text", *known), _model_hints("text", *known)),
        _feature("llm-images", "llm", _model_steps("vision", *known), _model_hints("vision", *known)),
        _feature("library", "library", _library_steps(check_services)),
        _feature("mcp", "mcp"),
    ]
