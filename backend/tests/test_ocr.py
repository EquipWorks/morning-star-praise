# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Turning a vision model's answer into lyrics, without calling a model."""
import json

import pytest

from app.services import llm_service, ocr_service

ZH = ["奇異恩典，何等甘甜，", "我罪已得赦免；"]
EN = ["Amazing grace! how sweet the sound", "That saved a wretch like me!"]
PAIRS = [f"{zh}\n{en}" for zh, en in zip(ZH, EN)]


@pytest.mark.parametrize("lines, expected", [
    ([ZH[0], EN[0], ZH[1], EN[1]], PAIRS),  # alternating
    (ZH + EN, PAIRS),  # one block per language
    (ZH, ZH),
    (EN, EN),
    ([*ZH, EN[0]], [*ZH, EN[0]]),  # no exact match: a person decides
    ([EN[0], ZH[0]], [EN[0], ZH[0]]),
    ([f"{ZH[0]} {EN[0]}"], [f"{ZH[0]} {EN[0]}"]),
])
def test_a_chinese_line_stays_with_its_translation(monkeypatch, tmp_path, lines, expected):
    reply = json.dumps({"language": "zh-hant", "verses": [{"number": 1, "lines": lines}]})
    monkeypatch.setattr(llm_service, "generate_from_image", lambda *a, **k: reply)
    page = tmp_path / "page.png"
    page.write_bytes(b"x")
    result = ocr_service.extract_lyrics_from_image(page)
    assert result["structured"]["verses"] == [{"number": 1, "lines": expected}]
    # Nothing is lost or added in the plain text either.
    assert sorted(result["lyrics"].splitlines()[1:]) == sorted("\n".join(expected).splitlines())


def test_the_model_is_asked_for_both_languages():
    # Without this, models often return only one language of a bilingual page.
    assert "extract BOTH completely" in ocr_service.OCR_PROMPT
