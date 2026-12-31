# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Turning a vision model's answer into lyrics, without calling a model."""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.main import app
from app.services import llm_service, local_ocr, ocr_service, youtube_service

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


def _read_pages(monkeypatch, tmp_path, *answers):
    replies = iter(answers)
    monkeypatch.setattr(llm_service, "generate_from_image", lambda *a, **k: next(replies))
    pages = [tmp_path / f"{i}.png" for i in range(len(answers))]
    for page in pages:
        page.write_bytes(b"x")
    return ocr_service._extract_lyrics_from_pages(pages, "")


def _read_picture(monkeypatch, tmp_path, answer):
    monkeypatch.setattr(llm_service, "generate_from_image", lambda *a, **k: answer)
    page = tmp_path / "page.png"
    page.write_bytes(b"x")
    return ocr_service.extract_lyrics_from_file(page)


def _verses(*verses):
    return json.dumps({"language": "en", "verses": [{"number": n, "lines": lines} for n, lines in verses]})


def test_only_the_page_without_verses_falls_back_to_text(monkeypatch, tmp_path):
    text = f"Verse 1:\n{EN[1]}\nVerse 2:\n{ZH[0]}"
    result = _read_pages(monkeypatch, tmp_path, _verses((1, EN)), text, _verses((1, ZH)))
    assert result["structured"]["verses"] == [
        {"number": 1, "lines": EN, "page": 1}, {"number": 2, "lines": [EN[1]], "page": 2},
        {"number": 3, "lines": [ZH[0]], "page": 2}, {"number": 4, "lines": ZH, "page": 3}]
    # The video page splits this text: a label would become part of a slide.
    assert result["lyrics"] == "\n\n".join(["\n".join(EN), EN[1], ZH[0], "\n".join(ZH)])
    assert result["plain_pages"] == [2]


@pytest.mark.parametrize("lines, expected", [
    (["奇異恩典何等甘甜", "我罪已得赦免", "前我失喪今被尋回"],) * 2,
    (["奇異恩典", "Amazing grace", "我罪已得赦免", "That saved a wretch"],
     ["奇異恩典\nAmazing grace", "我罪已得赦免\nThat saved a wretch"]),
])
def test_a_text_page_among_verses_keeps_its_line_breaks(monkeypatch, tmp_path, lines, expected):
    result = _read_pages(monkeypatch, tmp_path, _verses((1, EN)), "\n".join(lines))
    assert result["structured"]["verses"][1]["lines"] == expected
    assert set(_read_picture(monkeypatch, tmp_path, "\n".join(lines))) == {
        "lyrics", "language", "pages", "plain_pages"}


def test_pages_that_are_all_text_are_split_as_text(monkeypatch, tmp_path):
    result = _read_pages(monkeypatch, tmp_path, EN[0], EN[1])
    assert "structured" not in result  # the page then splits the whole text
    assert result["lyrics"] == f"{EN[0]}\n\n{EN[1]}"
    assert result["page_lyrics"] == EN[:2]
    assert result["plain_pages"] == [1, 2]


@pytest.mark.parametrize("empty", [
    _verses(), _verses((1, [])), _verses(("Chorus", ["", " "])),
    '{"language": "en", "title": "Song", "verses": []}',
    '{"verses": [{"number": 1, "label": "Verse 1", "lines": []}]}',
    '{"title": "Cover"}', '{"title": "Cover", "composer": "Someone", "verses": []}', '{"language": "en", "verses": null}', '{"language": "en"}',
    '{"subtitle": "Hymn", "key": "G", "tempo": "Slow", "type": "cover", "note": "No lyrics", "verses": []}',
    '{"title_en": "Cover", "hymn_number": "123", "composer": ["A", "B"], "verses": [{"chords": ["Am", "G"], "lines": []}]}',
    '{"timeSignature": "3/4", "Key Signature": "G", "verses": [{"number": 1, "name": "Intro", "type": "verse", "lines": []}]}',
])
def test_a_page_of_music_without_words_changes_nothing(monkeypatch, tmp_path, empty):
    result = _read_pages(monkeypatch, tmp_path, _verses((1, [EN[0]])), empty, _verses((1, [EN[1]])))
    assert [v["lines"] for v in result["structured"]["verses"]] == [[EN[0]], [EN[1]]]
    assert result["empty_pages"] == [2]
    assert "plain_pages" not in result and "{" not in result["lyrics"]
    alone = _read_picture(monkeypatch, tmp_path, empty)
    assert alone["lyrics"] == "" and "plain_pages" not in alone


@pytest.mark.parametrize("answer", [
    '{"verses": [{"number": 2, "text": "Third line"}]}',
    '{"verses": [{"number": 2, "content": ["Third line"], "lines": []}]}',
    '{"title": "Song", "lyrics": "Third line"}',
    '{"verses": [{"number": 1, "lines": ["Second line"]}, {"number": 2, "text": "Third line"}]}',
    '{"verses": [{"number": 1, "lines": ["Second line"]}, {"number": 2, "lines": "Third line"}]}',
])
def test_words_under_another_name_are_kept_and_named_to_check(monkeypatch, tmp_path, answer):
    result = _read_pages(monkeypatch, tmp_path, _verses((1, [EN[0]])), answer)
    slides = [line for verse in result["structured"]["verses"] for line in verse["lines"]]
    assert slides[0] == EN[0] and slides[-1] == "Third line"  # not the JSON itself
    assert EN[0] in result["lyrics"] and "Third line" in result["lyrics"]
    assert (result["plain_pages"], result["empty_pages"]) == ([2], [])
    for alone in (_read_pages(monkeypatch, tmp_path, answer),
                  _read_picture(monkeypatch, tmp_path, answer)):
        assert "Third line" in alone["lyrics"] and alone["plain_pages"] == [1]


@pytest.mark.parametrize("answer", [
    {"verses": [{"number": 1, "lines": EN}], "chorus": ["Third line"]},
    {"verses": [{"number": 1, "lines": EN}], "refrain": {"lines": ["Third line"]}},
    {"verses": [{"number": 1, "lines": EN, "translation": ["Third line"]}]},
    {"verses": [{"number": 1, "lines": EN}], "section": {"name": "Chorus", "lines": ["Third line"]}},
    {"verses": [{"number": 1, "lines": EN}], "section": [{"type": "chorus", "lines": ["Third line"]}]},
    {"verses": [{"number": 1, "lines": EN}], "notes": ["Third line"]},
    {"verses": [{"number": 1, "lines": EN}, {"number": 2, "lines": [], "note": "Third line"}]},
])
def test_words_beside_good_verses_are_named_to_check(monkeypatch, tmp_path, answer):
    result = _read_pages(monkeypatch, tmp_path, _verses((1, ZH)), json.dumps(answer))
    assert [v["lines"] for v in result["structured"]["verses"]] == [ZH, EN]
    assert result["plain_pages"] == [2]
    assert _read_picture(monkeypatch, tmp_path, json.dumps(answer))["plain_pages"] == [1]


@pytest.mark.parametrize("fence", ["{}", "```json\n{}\n```"])
def test_words_before_the_answer_are_named_to_check(monkeypatch, tmp_path, fence):
    good = fence.format(_verses((1, EN)))
    assert _read_picture(monkeypatch, tmp_path, "Chorus:\nThird line\n\n" + good)["plain_pages"] == [1]
    assert _read_picture(monkeypatch, tmp_path, "Holy, holy:\n" + good)["plain_pages"] == [1]
    for lead_in in ("Here is the JSON:\n", "JSON\n"):
        assert "plain_pages" not in _read_picture(monkeypatch, tmp_path, lead_in + good)


@pytest.mark.parametrize("fence", ["{}", "```json\n{}\n```"])
def test_words_after_the_answer_are_named_to_check(monkeypatch, tmp_path, fence):
    result = _read_picture(monkeypatch, tmp_path, fence.format(_verses((1, EN))) + "\n\nChorus:\nThird line")
    assert result["structured"]["verses"] == [{"number": 1, "lines": EN}]
    assert result["plain_pages"] == [1]
    empty = _read_picture(monkeypatch, tmp_path, fence.format(_verses()) + "\nThis page has no lyrics.")
    assert empty["lyrics"] == ""
    assert "plain_pages" not in _read_picture(monkeypatch, tmp_path, fence.format(_verses((1, EN))))


@pytest.mark.parametrize("name", ["stanza", "section", "type", "label", "voice"])
@pytest.mark.parametrize("words", ["Third line", ["Third line"], [["Third line"]], "奇異恩典何等甘甜",
                                   ["哈利路亞", "讚美上主"], ["Hallelujah", "Hosanna"], "Hallelujah"])
def test_a_verse_under_the_name_for_its_kind_is_kept(monkeypatch, tmp_path, name, words):
    answer = json.dumps({"verses": [{"number": 1, "lines": EN}, {"number": 2, name: words}]})
    result = _read_picture(monkeypatch, tmp_path, answer)
    assert len(result["structured"]["verses"]) == 2 and result["plain_pages"] == [1]
    beside = json.dumps({"verses": [{"number": 1, "lines": EN}], name: words})
    assert _read_picture(monkeypatch, tmp_path, beside)["plain_pages"] == [1]
    alone = _read_picture(monkeypatch, tmp_path, json.dumps({"verses": [{"number": 1, name: words}]}))
    assert alone["lyrics"] and alone["plain_pages"] == [1]
    for kind in ("Chorus", "Verse 2", "2", 2, "副歌", "第一節"):
        good = json.dumps({"verses": [{"number": 1, "lines": EN, name: kind}]})
        assert "plain_pages" not in _read_picture(monkeypatch, tmp_path, good)


def test_a_bare_list_of_verses_is_read(monkeypatch, tmp_path):
    answer = json.dumps([{"number": 1, "lines": EN}, {"number": 2, "lines": ZH}])
    result = _read_picture(monkeypatch, tmp_path, answer)
    assert [v["lines"] for v in result["structured"]["verses"]] == [EN, ZH]


@pytest.mark.parametrize("lines, expected", [
    ([{"source": "甲"}, {"source": "乙"}], ["甲", "乙"]),
    ([{"note": "甲"}, {"title": "乙"}], ["甲", "乙"]),
    ([{"label": "Chorus"}, {"key": {"id": ["乙"]}}], ["Chorus", "乙"]),
    ({"source": ["甲", "乙"]}, ["甲", "乙"]),
    ([{"source": zh, "translation": en} for zh, en in zip(ZH, EN)], PAIRS),
])
def test_everything_in_lines_is_sung(monkeypatch, tmp_path, lines, expected):
    for verse in ({"lines": lines}, {"section": {"lines": lines}}):
        answer = json.dumps({"verses": [{"lines": ["第一节"]}, verse]})
        result = _read_picture(monkeypatch, tmp_path, answer)
        assert [v["lines"] for v in result["structured"]["verses"]] == [["第一节"], expected]
        assert result["plain_pages"] == [1]


def test_nothing_in_lines_is_not_a_word(monkeypatch, tmp_path):
    result = _read_picture(monkeypatch, tmp_path, _verses((1, [None, EN[0], None]), (2, [None])))
    assert result["structured"]["verses"] == [{"number": 1, "lines": [EN[0]]}]


@pytest.mark.parametrize("name, check", [
    ({"label": "间奏"}, False), ({"label": "Interlude (piano)"}, False), ({"label": "Chorus A"}, False),
    ({"number": "2."}, False), ({"number": "二"}, False),
    ({"label": "Hallelujah"}, True), ({"name": "Chorus of angels"}, True), ({"label": "Verse 1 (Hosanna)"}, True),
])
def test_the_name_of_music_without_words_makes_no_slide(monkeypatch, tmp_path, name, check):
    music = {**name, "lines": []}
    result = _read_picture(monkeypatch, tmp_path, json.dumps({"verses": [{"number": 1, "lines": EN}, music]}))
    assert [v["lines"] for v in result["structured"]["verses"]] == [EN]
    assert result.get("plain_pages") == ([1] if check else None)
    alone = _read_pages(monkeypatch, tmp_path, _verses((1, EN)), json.dumps({"verses": [music]}))
    assert alone["empty_pages"] == [2]  # which is named to check as well


@pytest.mark.parametrize("verse", [
    {"number": 2, "lyrics": [{"source": "第一行"}, {"source": "第二行", "translation": ""}]},
    {"number": 2, "source": "第一行\n第二行"},
    {"lines": [], "subtitle": [{"source": "第一行"}, {"source": "第二行"}]},
    {"lines": [], "key": ["第一行", "第二行"]},
    {"lines": [], "key": "第一行\n第二行"},
    {"lines": [], "stanza": "A song, a song!"},
    {"lines": [], "key": ["I am", "I am"]}, {"lines": [], "voices": "Song, song"}, {"lines": [], "chords": ["第一行"]},
    {"number": 2, "stanza": [{"source": "第一行"}, {"source": "第二行"}]},
    {"number": 2, "stanza": [{"source": "First line"}, {"source": "Second line"}]},
    {"number": 2, "source": "第一行"}, {"number": 2, "source": "FACE"}, {"number": 2, "credits": ["第一行", "第二行"]},
    {"number": 2, "stanza": ["Hymn", "Hymn"]}, {"number": 2, "chords": ["I am"]}, {"number": 2, "tempo": "Andante"},
    {"number": 2, "Title": "第一行\n第二行"}, {"number": 2, "Language": ["第一行", "第二行"]},
    {"number": 2, "title": "第一行\n第二行", "key": "G"}, {"number": 2, "language": ["第一行", "第二行"], "time": "3/4"},
    {"number": 2, "label": [{"source": "Third line"}]}, {"number": 2, "unexpected": [{"title": "Third line"}]}, {"number": 2, "key": {"title": "Third line"}},
])
def test_a_verse_without_a_slide_does_not_hide_words(monkeypatch, tmp_path, verse):
    result = _read_picture(monkeypatch, tmp_path, json.dumps({"verses": [{"number": 1, "lines": EN}, verse]}))
    assert result["structured"]["verses"][0]["lines"] == EN and result["plain_pages"] == [1]


@pytest.mark.parametrize("verse", [
    {"label": "间奏"}, {"label": "Interlude (piano)"}, {"number": "2."}, {"key": "G"}, {"key": ["G", "F# minor", "C Major"]},
    {"chords": ["Am", "G/B", "Dsus4", "C"]}, {"chords": "| G | C |\n| Am7 | D |"},
    {"chords": ["CM7", "[G]", "(D)", "E7alt", "G7(omit3)", "CΔ7", "G–D", "am", "Hm", "IV", "N.C.", "x2"]},
    {"voices": ["soprano", "alto"]}, {"voices": "Soprano 1, Soprano 2"}, {"voices": "soprano; alto"}, {"composer": ["A. Smith", "B. Jones"]},
    {"title": {"zh": "奇異恩典", "en": "Amazing Grace"}}, {"title": "第一行\n第二行"}, {"title": "第一行", "key": " "},
    {"title": "第一行\n第二行", "label": "Interlude"}, {"section": {"name": "Interlude", "time": "3/4"}},
])
def test_an_empty_section_needs_no_check(monkeypatch, tmp_path, verse):
    for empty in ({"number": 2, **verse}, {**verse, "lines": []}):
        result = _read_picture(monkeypatch, tmp_path, json.dumps({"verses": [{"number": 1, "lines": EN}, empty]}))
        assert [v["lines"] for v in result["structured"]["verses"]] == [EN] and "plain_pages" not in result


def test_a_deeply_nested_verse_is_read(monkeypatch, tmp_path):
    answer = _verses((1, EN))[:-2] + ', {"key": ' + "[" * 900 + '"第一行"' + "]" * 900 + "}]}"
    assert _read_picture(monkeypatch, tmp_path, answer)["plain_pages"] == [1]


def test_words_in_the_list_under_a_name_are_kept(monkeypatch, tmp_path):
    answer = json.dumps({"verses": [{"number": 1, "lines": EN}, {"label": ["Third line"], "lines": []}]})
    result = _read_picture(monkeypatch, tmp_path, answer)
    assert result["structured"]["verses"][1]["lines"] == ["Third line"] and result["plain_pages"] == [1]


@pytest.mark.parametrize("form, check", [("[{}]", False), ("[Page 2]\n{}", False), ("[Third line]\n{}", True)])
def test_brackets_around_or_before_the_answer(monkeypatch, tmp_path, form, check):
    result = _read_picture(monkeypatch, tmp_path, form.format(_verses((1, EN), (2, ZH))))
    assert [v["lines"] for v in result["structured"]["verses"]] == [EN, ZH]
    assert ("plain_pages" in result) is check


@pytest.mark.parametrize("about", [
    {"title": {"zh": "奇異恩典", "en": "Amazing Grace"}}, {"composer": {"name": "Someone", "born": "1800"}},
    {"author": [{"name": "Someone"}, {"name": "Another"}]}, {"confidence": "high", "lang": "zh-hant"},
    {"title": {"text": "Amazing Grace", "pinyin": "Qiyi"}}, {"lyricsBy": {"name": "Someone"}, "music_by": {"zh": "某人"}},
])
def test_a_description_in_parts_is_not_sung(monkeypatch, tmp_path, about):
    cover = _read_pages(monkeypatch, tmp_path, _verses((1, EN)), json.dumps({**about, "verses": []}))
    assert [v["lines"] for v in cover["structured"]["verses"]] == [EN] and cover["empty_pages"] == [2]
    good = json.dumps({**about, "verses": [{"number": 1, "lines": EN, **about}]})
    assert "plain_pages" not in _read_picture(monkeypatch, tmp_path, good)
    # A verse can be in there too.
    verse = json.dumps({"title": {"zh": "奇異恩典", "text": ["Third line"]}, "verses": [{"number": 1, "lines": EN}]})
    assert _read_picture(monkeypatch, tmp_path, verse)["plain_pages"] == [1]


@pytest.mark.parametrize("name, words", [
    ("language", {"zh": "奇異恩典", "en": "Amazing grace"}), ("page", {"zh": "奇異恩典"}), ("key", {"main": "Third line"}),
    ("reference", {"original": "Third line"}), ("title", {"zh": "奇異恩典\n何等甘甜"}),
    ("confidence", "low - second verse unreadable"), ("lang", ["Third line"]), ("label", "三一"),
    ("title", {"lyrics": "Third line"}), ("composer", {"zh": ["奇異恩典", "何等甘甜"]}),
])
def test_words_in_other_descriptions_are_named_to_check(monkeypatch, tmp_path, name, words):
    good = {"number": 1, "lines": EN}
    for answer in ({"verses": [good], name: words}, {"verses": [good, {name: words}]},
                   {"verses": [good, {"lines": [], name: words}]}):
        assert _read_picture(monkeypatch, tmp_path, json.dumps(answer))["plain_pages"] == [1]


@pytest.mark.parametrize("name", ["subtitle", "source"])
def test_a_list_of_captions_is_named_to_check(monkeypatch, tmp_path, name):
    answer = json.dumps({"verses": [{"number": 1, "lines": EN}, {"lines": [], name: ["甲", "乙"]}]})
    assert _read_picture(monkeypatch, tmp_path, answer)["plain_pages"] == [1]


@pytest.mark.parametrize("label", ["Verse 1 (Solo)", "主歌一", "pre_chorus", "Pre-Chorus 2", "1a", "第二節", "副歌："])
def test_a_usual_label_needs_no_check(monkeypatch, tmp_path, label):
    answer = json.dumps({"verses": [{"number": 1, "label": label, "lines": EN}]})
    assert "plain_pages" not in _read_picture(monkeypatch, tmp_path, answer)


@pytest.mark.parametrize("before, check", [
    ("Here is love, vast as the ocean", True), ("Were you there", True), ("Here are the words of life:", True),
    ("Here is the extracted JSON:", False), ("Sure! Here are the lyrics in JSON format:", False),
    ("Here are the extracted lyrics from the sheet music:", False), ("Here is the JSON you requested:", False),
    ("here is the json", False), ("Here is the JSON:\n```json", False), ("以下是从图片中提取的歌词：", False),
    ("以下是提取的歌词：", False), ("结果如下：", False),
])
def test_only_a_usual_opening_is_not_lyrics(monkeypatch, tmp_path, before, check):
    result = _read_picture(monkeypatch, tmp_path, f"{before}\n{_verses((1, EN))}")
    assert ("plain_pages" in result) is check


def test_descriptions_beside_good_verses_need_no_check(monkeypatch, tmp_path):
    answer = json.dumps({"title": "Song", "subtitle": "Hymn", "key": "G", "verses": [
        {"number": 1, "type": "verse", "name": "Verse 1", "lines": EN},
        {"number": 2, "type": "chorus", "lines": []}]})
    for result in (_read_pages(monkeypatch, tmp_path, answer), _read_picture(monkeypatch, tmp_path, answer)):
        assert [v["lines"] for v in result["structured"]["verses"]] == [EN]
        assert "plain_pages" not in result


def test_the_model_is_told_how_to_answer_for_a_page_without_lyrics():
    assert '{"language": "en", "verses": []}' in ocr_service.OCR_PROMPT


def test_the_video_page_learns_which_pages_to_check(monkeypatch, tmp_path):
    replies = iter([_verses((1, EN)), "Third line", _verses()])
    monkeypatch.setattr(llm_service, "generate_from_image", lambda *a, **k: next(replies))
    pages = [tmp_path / f"{i}.png" for i in range(3)]
    for page in pages:
        page.write_bytes(b"x")
    monkeypatch.setattr(ocr_service, "_pdf_to_images", lambda pdf, folder: pages)
    answer = TestClient(app).post(
        "/api/videos/extract-lyrics", files={"file": ("a.pdf", b"x", "application/pdf")}).json()
    assert (answer["plain_pages"], answer["empty_pages"]) == ([2], [3])


@pytest.mark.parametrize("number", ["Chorus", [1], None, "2"])
def test_a_verse_can_have_a_name_instead_of_a_number(monkeypatch, tmp_path, number):
    result = _read_pages(monkeypatch, tmp_path, _verses((1, [EN[0]]), (number, [EN[1]])))
    assert result["structured"]["verses"][1] == {"number": 2, "lines": [EN[1]], "page": 1}


@pytest.mark.parametrize("answers, message", [
    (["恩典", None], None),  # one unreadable picture does not lose the others
    ([None, "NONE"], "no such model"),
    ([None, None, None, None], "no such model"),
    (["NONE", "NONE"], "Only Chinese is read"),
])
def test_video_without_readable_pictures_says_why(monkeypatch, tmp_path, answers, message):
    pytest.importorskip("numpy")
    replies = iter(answers)

    def read(*_args, **_kwargs):
        reply = next(replies)
        if reply is None:
            raise llm_service.LLMError("no such model")
        return reply

    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", "ollama")
    monkeypatch.setattr(local_ocr, "_get_ocr", lambda: None)
    monkeypatch.setattr(llm_service, "generate_from_image", read)
    frames = [tmp_path / f"{i}.jpg" for i in range(len(answers))]
    for frame in frames:
        frame.write_bytes(b"x")
    if message:
        with pytest.raises(ValueError, match=message):
            youtube_service._ocr_frames_with_size(frames)
        assert next(replies, "all") == (None if len(answers) > 2 else "all")  # gave up early
    else:
        texts, _, unread = youtube_service._ocr_frames_with_size(frames)
        assert texts == {str(frames[0]): "恩典"}
        assert unread == 1  # and the page says so
