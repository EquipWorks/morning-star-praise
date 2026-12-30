# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Lyrics text or a Word file in, one editable PPTX out.

The same steps the Lyrics and Slides pages take, as plain function calls, so
the command line and the MCP server share one path.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.models import DocxLyricsImportResponse, PaddingStyle, SlideData
from app.services import docx_lyrics_service
from app.services.background_service import assign_backgrounds, list_default_backgrounds
from app.services.chinese_service import contains_chinese, detect_chinese_variant
from app.services.lyrics_service import parse_lyrics, parse_lyrics_bilingual
from app.services.ppt_service import generate_pptx

MAX_LYRICS_CHARS = 50_000


class DeckError(ValueError):
    """The request cannot become a deck; the message says what to change."""


class ReviewRequiredError(DeckError):
    """A person must check how the Word file was split before slides are made."""

    def __init__(self, imported: DocxLyricsImportResponse):
        self.imported = imported
        reasons = "; ".join(w.message for w in imported.warnings if w.severity == "error")
        super().__init__(f"A person must review this Word file first: {reasons}")


@dataclass(slots=True)
class Deck:
    """Everything needed to preview or save one presentation."""

    title: str
    lyrics: str
    translation: str = ""
    title_en: str = ""
    collection_zh: str = ""
    collection_en: str = ""
    composer: str = ""
    language: str = ""  # empty = detect from the lyrics
    max_lines: int = 0  # 0 = 6 lines, or 8 when there is a translation
    backgrounds: tuple[str, ...] = ()
    padding_style: PaddingStyle = "dark"
    show_page_numbers: bool = False


def deck_from_docx(path: Path, *, reviewed: bool = False) -> Deck:
    """Read a bilingual Word file. Raises unless the split is certain or reviewed."""
    imported = docx_lyrics_service.parse_docx(path.read_bytes(), path.name)
    if imported.has_blocking_errors and not reviewed:
        raise ReviewRequiredError(imported)
    return Deck(
        title=imported.title_zh or imported.title_en or path.stem,
        title_en=imported.title_en if imported.title_zh else "",
        collection_zh=imported.collection_zh,
        collection_en=imported.collection_en,
        lyrics=imported.primary_lyrics,
        translation=imported.secondary_lyrics,
    )


def file_stem(title: str) -> str:
    """``title`` as a file name that every operating system accepts."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", title)[:80].strip(" .") or "slides"


def split_slides(deck: Deck) -> list[SlideData]:
    if len(deck.lyrics) + len(deck.translation) > MAX_LYRICS_CHARS:
        raise DeckError(f"Lyrics are longer than {MAX_LYRICS_CHARS} characters")
    if deck.translation.strip():
        slides = parse_lyrics_bilingual(
            deck.lyrics, deck.translation, max_lines=deck.max_lines or 8,
        )
    else:
        slides = parse_lyrics(deck.lyrics, max_lines=deck.max_lines or 6)
    if not slides:
        raise DeckError("No lyrics found")
    return slides


def warnings(deck: Deck) -> list[str]:
    """Things a person should check before using the slides."""
    verses, translated = (
        len([v for v in re.split(r"\n\s*\n", text) if v.strip()])
        for text in (deck.lyrics, deck.translation)
    )
    if translated and verses != translated:
        return [f"The lyrics have {verses} verses and the translation has {translated}, "
                "so lines may be paired wrongly. Check the slides."]
    return []


def background_ids(names: tuple[str, ...]) -> list[int]:
    """Look up backgrounds by file name; without names, use the still landscapes.

    Video backgrounds make the file many times larger, so they are opt-in.
    """
    available = list_default_backgrounds()
    if not names:
        stills = [bg for bg in available if bg.media_type == "image"]
        return [bg.id for bg in stills if "landscape" in bg.tags] or [bg.id for bg in stills]
    by_name = {bg.filename: bg.id for bg in available}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        raise DeckError(f"Unknown background: {', '.join(unknown)}")
    return [by_name[name] for name in names]


def save_deck(deck: Deck) -> tuple[str, list[SlideData]]:
    """Write the PPTX to the output folder. Returns its file name and slides."""
    slides = split_slides(deck)
    language = deck.language or (
        detect_chinese_variant(deck.lyrics) or "zh-hans"
        if contains_chinese(deck.lyrics) else "en"
    )
    filename = generate_pptx(
        title=deck.title,
        title_en=deck.title_en,
        collection_zh=deck.collection_zh,
        collection_en=deck.collection_en,
        composer=deck.composer,
        slides=slides,
        language=language,
        background_paths=assign_backgrounds(len(slides) + 1, background_ids(deck.backgrounds)),
        padding_style=deck.padding_style,
        show_page_numbers=deck.show_page_numbers,
    )
    return filename, slides
