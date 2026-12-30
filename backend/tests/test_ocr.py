# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Turning a vision model's answer into lyrics, without calling a model."""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from PIL import Image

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


def test_two_pdfs_read_at_once_keep_their_own_pages(monkeypatch, tmp_path):
    both_opened = threading.Barrier(2, timeout=10)

    def convert_from_path(path, dpi):
        return [Image.new("RGB", (8, 8), "red" if "one" in path else "blue")]

    def read_page(path, session_id=""):
        both_opened.wait()
        with Image.open(path) as page:
            red, _, blue = page.getpixel((4, 4))
        both_opened.wait()
        return {"lyrics": "one" if red > blue else "two", "language": "en"}

    monkeypatch.setitem(sys.modules, "pdf2image", SimpleNamespace(convert_from_path=convert_from_path))
    monkeypatch.setattr(ocr_service, "require", lambda extra: None)
    monkeypatch.setattr(ocr_service, "extract_lyrics_from_image", read_page)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(ocr_service.extract_lyrics_from_file,
                                [tmp_path / "one.pdf", tmp_path / "two.pdf"]))
    assert [r["lyrics"] for r in results] == ["one", "two"]
    assert list(tmp_path.iterdir()) == []  # no page is left behind
