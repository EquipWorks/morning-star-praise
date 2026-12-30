# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Pick local model sizes that fit this computer's memory.

These are only defaults: a model set in ``.env`` or on the Settings page always
wins. Imported by ``app.config``, so it must not import app settings.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache

# (minimum memory in GB, Ollama model), largest first. Every one of these reads
# images as well as text, so one download covers translation and OCR. Qwen4 only
# comes in one size on Ollama (about 37 GB), so smaller computers get Qwen3.5.
# Computers report slightly less than their nominal size: 64 GB shows as ~63.
OLLAMA_MODELS: tuple[tuple[float, str], ...] = (
    (56, "qwen4:35b-a3b"),
    (24, "qwen3.5:9b"),
    (12, "qwen3.5:4b"),
    (0, "qwen3.5:2b"),
)
WHISPER_MEDIUM_MIN_GB = 12


@lru_cache(maxsize=1)
def memory_gb() -> float:
    """Installed memory in GB, or 0 when it cannot be read."""
    try:
        if sys.platform == "win32":
            import ctypes

            kilobytes = ctypes.c_ulonglong()
            if not ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes)):
                return 0.0
            return kilobytes.value / 1024**2
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (AttributeError, OSError, ValueError):
        return 0.0


def fitting_ollama_models() -> list[str]:
    """Models that fit this computer, best first."""
    return [name for minimum, name in OLLAMA_MODELS if memory_gb() >= minimum]


def recommended_ollama_model() -> str:
    return fitting_ollama_models()[0]


def whisper_model(configured: str) -> str:
    """``configured`` unless it is blank or ``auto``."""
    if configured.strip().lower() not in ("", "auto"):
        return configured
    # An unreadable size keeps the long-standing default.
    return "small" if 0 < memory_gb() < WHISPER_MEDIUM_MIN_GB else "medium"
