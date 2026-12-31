# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import pytest
from pptx import Presentation
from pptx.oxml.ns import qn

from app.services import ppt_service


def test_ppt_title_metadata_uses_separate_editable_text_boxes():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    ppt_service._add_title_slide(
        slide,
        "主啊！我今来",
        "Author",
        "zh-hant",
        prs.slide_width,
        prs.slide_height,
        title_en="I Am Coming, Lord",
        collection_zh="教會聖詩 #450",
        collection_en="Hymn's for God's People",
    )

    text_boxes = [shape.text for shape in slide.shapes if shape.has_text_frame]
    assert "主啊！我今来" in text_boxes
    assert "I Am Coming, Lord" in text_boxes
    assert "教會聖詩 #450" in text_boxes
    assert "Hymn's for God's People" in text_boxes
    assert "Author" not in text_boxes


def test_ppt_title_falls_back_to_composer_without_collection_metadata():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    ppt_service._add_title_slide(
        slide,
        "Old Song",
        "Traditional",
        "en",
        prs.slide_width,
        prs.slide_height,
    )

    text_boxes = [shape.text for shape in slide.shapes if shape.has_text_frame]
    assert "Traditional" in text_boxes


@pytest.mark.parametrize("language, name, charset", [
    ("zh-hans", "PingFang SC", "-122"), ("zh-hant", "PingFang TC", "-120")])
def test_chinese_text_names_the_mac_font_and_its_character_set(tmp_path, language, name, charset):
    """Windows has no PingFang: PowerPoint there picks a font by the character set."""
    prs = Presentation()
    size = (prs.slide_width, prs.slide_height)
    title, lyrics, score = (prs.slides.add_slide(prs.slide_layouts[6]) for _ in range(3))
    ppt_service._add_title_slide(title, "奇異恩典", "", language, *size, collection_zh="聖詩")
    ppt_service._add_text_with_overlay(lyrics, "奇異恩典\nAmazing grace", language, None, *size)
    ppt_service._add_text_with_overlay(lyrics, "Amazing grace\n奇異恩典", language, None, *size)
    ppt_service._add_sheet_with_lyrics_slide(
        score, "奇異恩典\n奇異恩典", language, tmp_path / "none.png", *size,
        primary_font_size=None, secondary_font_size=None, line_spacing_multiplier=None)
    for slide in (title, lyrics, score):
        fonts = [font for run in slide._element.iter(qn("a:r")) if "恩典" in run.text or "聖" in run.text
                 for font in run.iter(qn("a:latin"), qn("a:ea"))]
        assert len(fonts) == 4
        assert {(f.get("typeface"), f.get("pitchFamily"), f.get("charset")) for f in fonts} == {(name, "34", charset)}
