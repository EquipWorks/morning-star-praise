# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import json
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
    r"副歌|主歌|間奏|间奏|前奏|尾奏|第[一二三四五六七八九十\d]+[段節节])"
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
- Put every lyric line in "lines" and add no other fields.
- If the page has no lyrics, such as a cover or music without words, output {"language": "en", "verses": []}.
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


# Names under which a model describes the page or a verse. Text under any other
# name may be lyrics, so it is never dropped without telling the user.
_DESCRIPTIONS = frozenset("""
    language versenumber hymnnumber title titleen titlezh songtitle subtitle
    composer author lyricist arranger translator lyricsby musicby tune hymnal publisher credit credits copyright license ccli
    key keysignature time timesignature meter tempo tempomarking style genre chord chords
    source reference scripture scripturereference page pagenumber pagetype id
    instrument instruments dynamics year
""".split())
# Of these, only a single text describes the page. Several may be lyrics.
_CAPTIONS = frozenset("subtitle source".split())
# A title or a person can come in parts: {"title": {"zh": "...", "en": "..."}}.
_NAMES = frozenset("title titleen titlezh songtitle composer author lyricist arranger translator lyricsby musicby".split())
_NAME_PARTS = frozenset("""
    zh en zhhans zhhant zhcn zhtw chinese english main original name first last born died birth death dates years role
    text pinyin traditional simplified
""".split())
# These say what a verse is, but a model may also put its lines there.
_VERSE_NAMES = frozenset("number label name type kind section versetype verselabel stanza voice voices".split())
# Remarks make no slides, but beside lyrics a person should look at them.
_REMARKS = frozenset("note notes comment comments description message reason confidence lang".split())
# Except "confidence": "high" and "lang": "zh-hant".
_QUIET_REMARK_RE = re.compile(r"high|medium|low|[\d.]+ ?%?|(?:zh|en)(?:[-_]\w{2,4})?|chinese|english", re.IGNORECASE)


# The words a label is made of, such as "Pre-Chorus 2 (Solo)" or "主歌一".
_LABEL_WORD_RE = re.compile(
    r"(?:(?:pre)?chorus|pre|verse|bridge|refrain|intro|outro|interlude|coda|tag|ending|vamp|stanza|"
    r"cover|title|song|hymn|lyrics?|line|text|music|instrumental|solo|soprano|alto|tenor|bass|piano|organ|guitar|"
    r"封面|歌曲|[詩诗]歌|歌[詞词]|副歌|主歌|[間间前尾]奏|[橋桥]段|[結结]尾|[節节段])?"
    r"第?(?:\d+|[二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])?[段節节]?[a-d]?")


def _names_a_verse(value) -> bool:
    """True for "Chorus", "Verse 2 (Solo)" or a number. Anything else may be sung, even
    one word: a wrong guess only costs a look at the score."""
    return all(_LABEL_WORD_RE.fullmatch(word) for word in re.split(r"[\W_]+", str(value).lower()))


def _plain(name) -> str:
    return re.sub(r"[\W_]", "", str(name)).lower()


def _texts(value) -> list[str]:
    """Every text in ``value``, whatever its fields are called."""
    if isinstance(value, (dict, list)):
        return [text for inner in (value.values() if isinstance(value, dict) else value) for text in _texts(inner)]
    return [value.strip()] if isinstance(value, str) and value.strip() else []


def _is_part_of_name(name, value) -> bool:
    return isinstance(value, str) and "\n" not in value.strip() and _plain(name) in _NAME_PARTS


def _words(value, *, remarks: bool = False) -> list[str]:
    """Every text in an answer that may be lyrics, in order. A verse can also be
    inside a description, as in {"section": {"lines": [...]}}. ``remarks`` adds
    what makes no slides, but what a person should look at."""
    if isinstance(value, dict):
        words = []
        for name, inner in value.items():
            plain_name = _plain(name)
            parts = inner if isinstance(inner, list) else [inner]
            if plain_name == "lines":
                words += _texts(inner)
                continue
            if remarks and plain_name in _CAPTIONS and isinstance(inner, (dict, list)):
                pass
            elif plain_name in _DESCRIPTIONS or (plain_name in _REMARKS and not remarks):
                inner = [part for part in parts if isinstance(part, dict)]
                if plain_name in _NAMES:
                    inner = [{k: v for k, v in part.items() if not _is_part_of_name(k, v)} for part in inner]
            elif plain_name in ("confidence", "lang"):
                inner = [v for v in parts if not (isinstance(v, str) and _QUIET_REMARK_RE.fullmatch(v.strip()))]
            elif plain_name in _VERSE_NAMES:
                inner = [v for v in parts if isinstance(v, (dict, list)) or not _names_a_verse(v)]
            words += _words(inner, remarks=remarks)
        return words
    if isinstance(value, list):
        return [word for inner in value for word in _words(inner, remarks=remarks)]
    return _texts(value)


# "G", "F# minor", "Bb major", "1=G"
_KEY_RE = re.compile(r"(?:1 ?= ?)?[A-G][#b♯♭]?(?: ?(?:m|[Mm]aj(?:or)?|[Mm]in(?:or)?|[大小][調调]))?")
# "Am", "CM7", "G7(omit3)", "D/F#", "IV", "N.C.", "x2"
_CHORD_RE = re.compile(
    r"[A-Ha-h][#b♯♭]?(?:maj|min?|m|M|dim|aug|Δ|°|ø)?(?:\d|sus|add|alt|omit|no|M|[#b♯♭+-]\d)*|"
    r"(?:omit|no|add|x)\d+|[IV]{2,}|N\.?C\.?|[\W\d_]*")


def _is_plain_label(text: str) -> bool:
    """Stricter than _names_a_verse: "A song, a song!" is made of label words too."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    return (_names_a_verse(text) and not re.search(r"[\n!?;！？；]|[,，](?!\s*\d)", text.strip())
            and len(set(words)) == len(words) and not (len(words) > 1 and words[0] in "abcd"))


_TITLES = ("title", "composer", "author", "copyright", "language")


def _is_harmless(name: str, text: str) -> bool:
    if not re.search(r"[^\W\d_]", text):  # no letters, as in "2." or "3/4"
        return True
    if name == "key":
        return bool(_KEY_RE.fullmatch(text.strip()))
    if name in ("chord", "chords"):
        return all(map(_CHORD_RE.fullmatch, re.split(r"[\s|,/()\[\]–—]+", text)))
    if name in ("voice", "voices"):
        return set(re.findall(r"[^\W\d_]+", text.lower())) <= {"soprano", "alto", "tenor", "bass"}
    return name in _VERSE_NAMES and _is_plain_label(text)


def _hides_words(verse) -> bool:
    """A second look at a verse that made no slide: is there anything in it that
    is not known to be harmless? What is unknown may be lyrics. A title or a
    name is harmless only when nothing but a label and a number is beside it."""
    title = beside = False
    todo = [("", verse, False)]
    while todo:  # not recursive, because an answer can be nested very deeply
        name, value, about = todo.pop()
        if isinstance(value, dict):
            # Under a label there may be a verse. Any other name counts for all that is in it.
            todo += [(_plain(k) if not name or name in _VERSE_NAMES else name, v, about or k in (*_TITLES, "label", "number"))
                     for k, v in value.items()]
        elif isinstance(value, list):
            if name in _VERSE_NAMES - {"voice", "voices"} and sum(map(bool, value)) > 1:
                return True  # a verse has one label
            todo += [(name, v, about) for v in value]
        elif isinstance(value, str) and value.strip():
            beside = beside or not about
            if not _is_harmless(name, value):
                if name not in _TITLES:
                    return True
                title = True
    return title and beside


def _verse_lines(verse) -> tuple[list[str], bool]:
    """The lines of one verse, and whether a person must check them because the
    model did not put all of its text into "lines"."""
    lines = verse.get("lines") if isinstance(verse, dict) else None
    kept = verse
    if isinstance(lines, list) and not any(isinstance(ln, (dict, list)) for ln in lines):
        clean = [str(ln).strip() for ln in lines if ln is not None and str(ln).strip()]
        if clean:
            return clean, bool(_words({k: v for k, v in verse.items() if k != "lines"}, remarks=True))
        # Music without words: its name makes no slide.
        kept = {k: v for k, v in verse.items() if isinstance(v, (dict, list)) or _plain(k) not in _VERSE_NAMES}
    clean = [ln.strip() for word in _words(kept) for ln in word.splitlines() if ln.strip()]
    return clean, bool(_words(verse, remarks=True)) or (not clean and _hides_words(verse))


# What a model says before its answer. A lyric line can begin with "Here is" too.
_LEAD_IN_RE = re.compile(
    r"(?:(?:sure|certainly|of course|okay|ok)\s*[,.!:]\s*)?here(?:'s|’s| is| are) (?:the|your) "
    r"(?:(?:extracted|requested|strict|song|sheet|music|structured|complete) )*"
    r"(?:json|lyrics|output|result)(?: (?:json|object|output|in json(?: format)?))?"
    r"(?: you (?:requested|asked for)| from the (?:sheet music|image|picture|page|score))?\s*[:.]?"
    r"|(?:json|output|result)\s*:?|\[?page \d+\]?:?"
    r"|(?:以下是|[這这]是)(?:[從从][圖图]片中)?(?:提取的|[識识][別别]的|[擷撷]取的)?(?:json|歌[詞词](?:的 ?json)?|[結结]果)\s*[:：]?"
    r"|(?:提取的|[識识][別别]的)?(?:json|歌[詞词]|[結结]果)如下[:：]?")


def _parse_structured_lyrics(raw: str) -> dict | None:
    """Read the model's JSON answer as {verses, language, text, check}, or None
    if it is not JSON, so callers can fall back to flat-text mode.

    ``text`` holds the lyrics of an answer without verses. ``check`` is true when
    lyrics were found outside the place the prompt asks for.

    LLMs sometimes wrap the JSON in ```json fences or add leading prose; we
    strip both before parsing.
    """
    stripped = raw.strip()
    # Peel common wrappers: ```json ... ```, ``` ... ```, leading "JSON:" etc.
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1).strip()
    around = False
    try:
        data = json.loads(stripped)
    except Exception:
        # First well-formed { ... } span, in case the model added prose prefix.
        brace = re.search(r"\{.*\}", stripped, re.DOTALL)
        if not brace:
            return None
        # Text around the JSON could be more lyrics, but not "Here is the JSON:".
        before = re.sub(r"```json\s*$", "", stripped[:brace.start()]).strip("` \r\n")
        around = bool(stripped[brace.end():].strip("` \r\n")) or (
            bool(before) and not _LEAD_IN_RE.fullmatch(before.lower()))
        try:
            data = json.loads(brace.group(0))
        except Exception:
            return None
    if isinstance(data, list):
        if len(data) == 1 and isinstance(data[0], dict) and "verses" in data[0]:
            data = data[0]
        else:  # the verses without the object around them
            data = {"verses": data}
    if not isinstance(data, dict):
        return None
    rest = {k: v for k, v in data.items() if k != "verses"}
    beside = _words(rest)
    check = bool(around or _words(rest, remarks=True))
    verses = data.get("verses")
    clean: list[dict] = []
    for i, v in enumerate(verses if isinstance(verses, list) else [verses]):
        lines, unsure = _verse_lines(v)
        check = check or unsure
        if not lines:
            continue
        try:
            number = int((v.get("number") if isinstance(v, dict) else None) or i + 1)
        except (TypeError, ValueError, OverflowError):  # "Chorus"
            number = i + 1
        clean.append({"number": number, "lines": _pair_translations(lines)})
    lang = data.get("language") if isinstance(data.get("language"), str) else None
    return {"verses": clean, "language": lang, "check": check,
            "text": "" if clean else "\n".join(beside)}


def _text_to_verses(text: str) -> list[dict]:
    """Verses for a page that was read as plain text: split at blank
    lines and at labels, which would become part of a slide."""
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        if not line.strip() or _LABEL_RE.match(line):
            blocks.append([])
        else:
            blocks[-1].append(line.strip())
    return [{"lines": _pair_translations(lines)} for lines in blocks if lines]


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

    Returns {lyrics, language, structured?, check?, lines?} — ``structured`` is a
    ``{verses: [{number, lines}]}`` dict when the LLM returned parseable JSON.
    ``check`` is there when a person must compare the result with the score.
    ``lines`` is the text of an answer without verses, as the model broke it.
    """
    from app.services import llm_service

    mime_type = _get_mime_type(image_path)
    image_bytes = image_path.read_bytes()
    text = llm_service.generate_from_image(
        image_bytes, mime_type, OCR_PROMPT,
        session_id=session_id, action="ocr",
    )

    structured = _parse_structured_lyrics(text)
    if structured and structured["verses"]:
        lyrics = _flatten_verses_to_lyrics(structured["verses"])
        language = structured["language"] or (
            "zh-hans" if contains_chinese(lyrics) else "en"
        )
        result = {
            "lyrics": lyrics,
            "language": language,
            "structured": {"verses": structured["verses"]},
        }
        return {**result, "check": True} if structured["check"] else result

    # No verses — likely a less-capable model, or a page without lyrics.
    # Fall back to the original behaviour so the feature still works.
    lyrics = structured["text"] if structured else _merge_wrapped_lines(text)
    language = "zh-hans" if contains_chinese(lyrics) else "en"
    result = {"lyrics": lyrics, "language": language}
    source = structured["text"] if structured else text
    return {**result, "check": True, "lines": source} if lyrics.strip() else result


def extract_lyrics_from_file(file_path: Path, session_id: str = "") -> dict:
    if file_path.suffix.lower() == ".pdf":
        # A folder of its own, so two PDFs read at once cannot swap pages.
        with tempfile.TemporaryDirectory() as folder:
            return _extract_lyrics_from_pages(_pdf_to_images(file_path, Path(folder)), session_id)
    result = extract_lyrics_from_image(file_path, session_id=session_id)
    result["pages"] = 1
    result.pop("lines", None)
    if result.pop("check", False):
        result["plain_pages"] = [1]
    return result


def _extract_lyrics_from_pages(page_images: list[Path], session_id: str) -> dict:
    all_lyrics = []
    language = "en"
    merged_verses: list[dict] = []
    plain_pages: list[int] = []
    empty_pages: list[int] = []
    page_lyrics: list[str] = []
    any_structured = any_text = False

    for idx, page_path in enumerate(page_images, start=1):
        try:
            result = extract_lyrics_from_image(page_path, session_id=session_id)
        except (MissingExtraError, LLMError):
            raise  # says what to do
        except Exception as exc:
            raise RuntimeError(f"Page {idx} of {len(page_images)} failed: {exc}") from exc
        page_lyrics.append(result["lyrics"])
        if not result["lyrics"].strip():
            empty_pages.append(idx)
            continue
        all_lyrics.append(result["lyrics"])
        if result["language"].startswith("zh"):
            language = result["language"]
        if result.get("check"):
            plain_pages.append(idx)
        # Concat verse lists across pages. Renumber so verse-1 on page 2
        # becomes the next available number instead of colliding with
        # page-1's verse 1. A page read as text takes its place among them,
        # so the slides of the other pages stay as they are.
        page_struct = (result.get("structured") or {}).get("verses") or []
        any_structured = any_structured or bool(page_struct)
        any_text = any_text or not page_struct
        page_struct = page_struct or _text_to_verses(result.get("lines") or result["lyrics"])
        offset = merged_verses[-1]["number"] if merged_verses else 0
        for i, v in enumerate(page_struct, start=1):
            merged_verses.append({"number": offset + i, "lines": list(v["lines"]), "page": idx})

    payload = {
        "lyrics": "\n\n".join(all_lyrics),
        "language": language,
        "pages": len(page_images),
        "empty_pages": empty_pages,
    }
    if not any_structured:
        payload["page_lyrics"] = page_lyrics
    if any_structured:
        payload["structured"] = {"verses": merged_verses}
        if any_text:  # labels on some pages only would become part of a slide
            payload["lyrics"] = "\n\n".join("\n".join(v["lines"]) for v in merged_verses)
    if plain_pages:
        payload["plain_pages"] = plain_pages
    return payload
