# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Tests must not depend on this computer's settings, nor use its keys or database."""
import os
import re
from pathlib import Path

import dotenv
import pytest

_example = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
for _name in re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", _example, re.MULTILINE):
    os.environ.pop(_name, None)
dotenv.load_dotenv = lambda *args, **kwargs: False  # before app.secrets reads backend/.env


@pytest.fixture(autouse=True)
def _ask_ollama_anew(monkeypatch):
    from app.services import llm_service

    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(llm_service, "_no_answer", None, raising=False)
