# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import re
import tempfile
from pathlib import Path

from app.optional import MissingExtraError, require
from app.services.chinese_service import contains_chinese, is_cjk_char
from app.services.llm_service import LLMError


def _get_mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".pdf": "application/pdf",
    }.get(suffix, "image/jpeg")


def _pdf_to_images(pdf_path: Path, folder: Path) -> list[Path]:
    """Save each PDF page as an image in ``folder``, using pdf2image (poppler)."""
    require("sheet")
    from pdf2image import convert_from_path

    try:
        images = convert_from_path(str(pdf_path), dpi=150)
    except Exception as exc:
        # pdf2image can raise PDFInfoNotInstalledError, PDFPageCountError, or
        # PDFSyntaxError. Re-raise with a human-readable message so the user
        # knows whether to install poppler or replace a corrupt PDF.
        raise RuntimeError(
            f"PDF could not be rasterized: {exc}. "
            "Check that the PDF opens, and that poppler is installed "
            "(see 'ffmpeg and poppler' in the README)."
        ) from exc

    if not images:
        raise RuntimeError("PDF rasterized to zero pages — is the file empty?")

    output_paths = []
    for i, img in enumerate(images):
        out_path = folder / f"page_{i+1}.jpg"
        img.save(str(out_path), "JPEG", quality=85)
        output_paths.append(out_path)
    return output_paths


# A line ending in any of these is a phrase boundary; anything else is
# treated as a mid-phrase wrap from sheet music layout and joined to the
# next line. Commas count — short clauses are valid boundaries.
_PHRASE_TERMINATORS = set(".,!?;:…。，、！？；：")

_LABEL_RE = re.compile(
    r"^\s*(?:verse|chorus|bridge|refrain|pre[\s-]?chorus|intro|outro|interlude|"
    r"副歌|主歌|間奏|前奏|尾奏|第[一二三四五六七八九十\d]+段)"
    r"(?:\s*\d+)?\s*[:：]?\s*$",
    re.IGNORECASE,
)


def _merge_wrapped_lines(text: str) -> str:
    """Join consecutive sheet-music lines that share a single phrase.

    Sheet music often breaks one lyric line across multiple staves for
    musical phrasing, and Gemini preserves those breaks verbatim. We stitch
    them back together so each output line is a complete short phrase —
    bounded by sentence punctuation, a section label, or a blank line.
    """
    merged: list[str] = []
    buf = ""

    def flush():
        nonlocal buf
        if buf:
            merged.append(buf)
            buf = ""

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            if merged and merged[-1] != "":
                merged.append("")
            continue
        if _LABEL_RE.match(line):
            flush()
            merged.append(line)
            continue
        if not buf:
            buf = line
        else:
            sep = "" if (is_cjk_char(buf[-1]) or is_cjk_char(line[0])) else " "
            buf += sep + line
        if buf[-1] in _PHRASE_TERMINATORS:
            flush()

    flush()
    while merged and merged[-1] == "":
        merged.pop()
    return "\n".join(merged)


OCR_PROMPT = """Extract the song lyrics from this sheet music image as strict JSON.

Hymnals and choral scores typically print multiple VERSES under the same set
of staves — e.g. rows labelled 1/2/3/4 stack under each staff system, one
row per verse. Your job is to untangle that back into verses where each
verse holds the lines it would sing across the staff systems in order.

Output format — output ONLY this JSON object, no markdown fences, no prose:

{
  "language": "zh-hans" | "zh-hant" | "en",
  "verses": [
    {"number": 1, "lines": ["line for verse 1 under system 1", "line for verse 1 under system 2", ...]},
    {"number": 2, "lines": ["line for verse 2 under system 1", "line for verse 2 under system 2", ...]}
  ]
}

Rules:
- One "line" = one staff system's worth of lyrics for that verse.
- If the lyrics are printed in both Chinese and English, on alternating rows or in separate blocks, extract BOTH completely: in each verse, put every Chinese line first and its matching English line right after it, as the next entry. Copy only what is printed; NEVER translate.
- IGNORE musical notation, chord symbols (Am/G/C/D7 etc.), clefs, time/key signatures, measure numbers, dynamics.
- If no verse numbering is visible, put all lyrics into a single verse (number 1).
- Preserve original CJK characters exactly; do NOT add pinyin or romanization.
- Exclude the song title, composer credits, copyright lines, and psalm citations.
- "language" is "zh-hans" for simplified Chinese, "zh-hant" for traditional, "en" if there is no Chinese. It does not limit which lyrics you extract."""


def _pair_translations(lines: list[str]) -> list[str]:
    """Join each Chinese line with the English line printed for it.

    One entry becomes one slide and one staff system, so a pair must stay
    together. Anything that does not pair up exactly is left for a person.
    """
    chinese = [contains_chinese(line) for line in lines]
    half = len(lines) // 2
    if chinese == [True, False] * half:
        pairs = zip(lines[::2], lines[1::2])
    elif half and chinese == [True] * half + [False] * half:
        pairs = zip(lines[:half], lines[half:])
    else:
        return lines
    return [f"{zh}\n{en}" for zh, en in pairs]


def _parse_structured_lyrics(raw: str) -> dict | None:
    """Try to coerce the LLM's JSON response into our verses schema. Returns
    None on any parse failure so callers can fall back to flat-text mode.

    LLMs sometimes wrap the JSON in ```json fences or add leading prose; we
    strip both before parsing.
    """
    import json
    import re

    stripped = raw.strip()
    # Peel common wrappers: ```json ... ```, ``` ... ```, leading "JSON:" etc.
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1).strip()
    # First well-formed { ... } span, in case the model added prose prefix.
    brace = re.search(r"\{.*\}", stripped, re.DOTALL)
    if brace:
        stripped = brace.group(0)
    try:
        data = json.loads(stripped)
    except Exception:
        return None
    verses = data.get("verses") if isinstance(data, dict) else None
    if isinstance(data, dict) and not _has_words(data):  # a page of music without words
        return {"verses": [], "language": None}
    if not isinstance(verses, list):
        return None
    clean: list[dict] = []
    for i, v in enumerate(verses):
        lines = v.get("lines") if isinstance(v, dict) else None
        lines_clean = [str(ln).strip() for ln in lines if str(ln).strip()] \
            if isinstance(lines, list) else []
        if not lines_clean:
            if _has_words(v):
                return None  # the text of the whole page, rather than lose this verse
            continue
        try:
            number = int(v.get("number") or i + 1)
        except (TypeError, ValueError, OverflowError):  # "Chorus"
            number = i + 1
        clean.append({
            "number": number,
            "lines": _pair_translations(lines_clean),
        })
    if not clean:
        return None
    lang = data.get("language") if isinstance(data.get("language"), str) else None
    return {"verses": clean, "language": lang}


def _has_words(value) -> bool:
    """The answer holds any text besides labels and credits: words under an
    unexpected name must not be lost."""
    if isinstance(value, dict):
        return any(_has_words(v) for k, v in value.items()
                   if k not in ("language", "number", "title", "label",
                                "composer", "author", "copyright"))
    if isinstance(value, list):
        return any(_has_words(v) for v in value)
    return isinstance(value, str) and bool(value.strip())


def _flatten_verses_to_lyrics(verses: list[dict]) -> str:
    """Backward-compat: render the verses list as plain labelled text the
    existing parse_lyrics path can digest (for clients that ignore the
    ``structured`` field)."""
    sections: list[str] = []
    for v in verses:
        header = f"Verse {v['number']}:"
        body = "\n".join(v["lines"])
        sections.append(f"{header}\n{body}")
    return "\n\n".join(sections)


def extract_lyrics_from_image(image_path: Path, session_id: str = "") -> dict:
    """Extract lyrics from a sheet music image via the configured vision LLM.

    Returns {lyrics, language, structured?} — ``structured`` is a
    ``{verses: [{number, lines}]}`` dict when the LLM returned parseable JSON.
    """
    from app.services import llm_service

    mime_type = _get_mime_type(image_path)
    image_bytes = image_path.read_bytes()
    text = llm_service.generate_from_image(
        image_bytes, mime_type, OCR_PROMPT,
        session_id=session_id, action="ocr",
    )

    structured = _parse_structured_lyrics(text)
    if structured and not structured["verses"]:
        return {"lyrics": "", "language": "en"}
    if structured:
        lyrics = _flatten_verses_to_lyrics(structured["verses"])
        language = structured["language"] or (
            "zh-hans" if contains_chinese(lyrics) else "en"
        )
        return {
            "lyrics": lyrics,
            "language": language,
            "structured": {"verses": structured["verses"]},
        }

    # LLM didn't produce parseable JSON — likely a less-capable model.
    # Fall back to the original behaviour so the feature still works.
    lyrics = _merge_wrapped_lines(text)
    language = "zh-hans" if contains_chinese(lyrics) else "en"
    return {"lyrics": lyrics, "language": language}


def extract_lyrics_from_file(file_path: Path, session_id: str = "") -> dict:
    if file_path.suffix.lower() == ".pdf":
        # A folder of its own, so two PDFs read at once cannot swap pages.
        with tempfile.TemporaryDirectory() as folder:
            return _extract_lyrics_from_pages(_pdf_to_images(file_path, Path(folder)), session_id)
    result = extract_lyrics_from_image(file_path, session_id=session_id)
    result["pages"] = 1
    if result["lyrics"].strip() and "structured" not in result:
        result["plain_pages"] = [1]
    return result


def _extract_lyrics_from_pages(page_images: list[Path], session_id: str) -> dict:
    all_lyrics = []
    without_labels = []
    language = "en"
    merged_verses: list[dict] = []
    plain_pages: list[int] = []
    empty_pages: list[int] = []

    for idx, page_path in enumerate(page_images, start=1):
        try:
            result = extract_lyrics_from_image(page_path, session_id=session_id)
        except (MissingExtraError, LLMError):
            raise  # says what to do
        except Exception as exc:
            raise RuntimeError(f"Page {idx} of {len(page_images)} failed: {exc}") from exc
        if not result["lyrics"].strip():
            empty_pages.append(idx)
            continue
        all_lyrics.append(result["lyrics"])
        if result["language"].startswith("zh"):
            language = result["language"]
        # Concat verse lists across pages. Renumber so verse-1 on page 2
        # becomes the next available number instead of colliding with
        # page-1's verse 1.
        page_struct = (result.get("structured") or {}).get("verses") or []
        if not page_struct:
            plain_pages.append(idx)
        without_labels.append(
            "\n\n".join("\n".join(v["lines"]) for v in page_struct) or result["lyrics"])
        offset = merged_verses[-1]["number"] if merged_verses else 0
        for i, v in enumerate(page_struct, start=1):
            merged_verses.append({"number": offset + i, "lines": list(v["lines"])})

    payload = {
        "lyrics": "\n\n".join(all_lyrics),
        "language": language,
        "pages": len(page_images),
        "empty_pages": empty_pages,
    }
    if merged_verses and plain_pages:
        # Slides made from the verses alone would leave these pages out. They are
        # made from the text instead, where a label would become part of a slide.
        payload["lyrics"] = "\n\n".join(without_labels)
    elif merged_verses:
        payload["structured"] = {"verses": merged_verses}
    if plain_pages:
        payload["plain_pages"] = plain_pages
    return payload
