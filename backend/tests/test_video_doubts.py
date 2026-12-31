# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""After an analysis the person hears which lyrics are on no slide and which
slides fit the recording only weakly, and a normal song raises no alarm."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import videos
from app.services import video_service
from app.services.video_service import WhisperWord

client = TestClient(app)
CHOIR = json.loads(
    (Path(__file__).parent / "fixtures" / "choir_with_echo.json").read_text(encoding="utf-8"))

VERSE_1 = "Amazing grace how sweet the sound\nthat saved a wretch like me"
VERSE_2 = "Through many dangers toils and snares\nI have already come"
CHORUS = "My chains are gone I've been set free\nmy God my Savior has ransomed me"
ZH_VERSE = "慈悲耶穌由天而來，為要使我蒙祂慈愛，\n從罪深坑羞辱苦海，主施恩拯救我。"
ZH_CHORUS = "從流沙中祂拯救我，用慈愛手祂拯救我，\n從黑暗境進入光明，讚美主名，祂拯救我。"
OTHER = "Once upon a time there were three little pigs who built houses from straw and sticks"


def _heard(*texts: str, pause: float = 0.0) -> list[WhisperWord]:
    """One word, or one Chinese character, each half second."""
    words, at = [], 1.0
    for text in texts:
        for token in text.split():
            for part in ([token] if token.isascii() else token):
                words.append(WhisperWord(part, at, at + 0.5))
                at += 0.5
        at += pause
    return words


def _analyze(monkeypatch, lyrics: str, words: list[WhisperWord], duration=None, **options):
    end = duration or (words[-1].end + 1 if words else 60.0)
    monkeypatch.setattr(video_service, "transcribe_audio", lambda *a, **k: (words, end))
    plan = video_service.analyze_audio(Path("song.mp3"), lyrics, **options)
    video_service.finalize_plan_timings(plan)
    return plan


def _song(*stanzas: str) -> str:
    return "\n\n".join(stanzas)


def _choir(monkeypatch):
    return _analyze(monkeypatch, CHOIR["lyrics"], [WhisperWord(*w) for w in CHOIR["words"]],
                    CHOIR["duration"])


def test_a_near_tie_in_an_unclear_recording_goes_to_the_next_verse(monkeypatch):
    # The last verse was verse 1 (0.38) and not verse 5 (0.37), which is sung there.
    assert _choir(monkeypatch).chunk_stanza_idx == [0, 2, 3, 4]


def test_a_clear_repeat_wins_over_the_written_order(monkeypatch):
    # The second half differs by one word from the chorus that is sung again.
    variant = CHORUS.replace("ransomed me", "ransomed us")
    plan = _analyze(monkeypatch, _song(VERSE_1, CHORUS, variant), _heard(VERSE_1, CHORUS, CHORUS))
    assert plan.chunk_stanza_idx == [0, 1, 1]


def test_the_choir_recording_is_reported_as_doubtful(monkeypatch):
    plan = _choir(monkeypatch)
    assert video_service.missing_lyrics(plan) == [(1, "One family, we dwell in him,")]
    # "One army" is shown 15 seconds too early, over the verse that is missing.
    assert 1 in plan.weak_slides
    assert 2 not in plan.weak_slides  # "E'en now by faith" was heard well


@pytest.mark.parametrize("lyrics, words", [
    (_song(VERSE_1, CHORUS, VERSE_2), _heard(VERSE_1, CHORUS, VERSE_2, CHORUS, CHORUS)),
    (_song(VERSE_1, CHORUS, VERSE_2, CHORUS), _heard(VERSE_1, CHORUS, VERSE_2, CHORUS)),
    (_song(VERSE_1, CHORUS, VERSE_2), _heard(VERSE_1, CHORUS, VERSE_2, pause=40)),
    (_song(ZH_VERSE, ZH_CHORUS), _heard(ZH_VERSE, ZH_CHORUS, ZH_CHORUS)),
    # The recogniser writes simplified characters, the lyrics are traditional.
    (ZH_VERSE, _heard("慈悲耶稣由天而来为要使我蒙祂慈爱从罪深坑羞辱苦海主施恩拯救我")),
    # Bilingual lyrics, sung in one of the two languages.
    (_song(ZH_VERSE + "\n" + VERSE_1, ZH_CHORUS + "\n" + CHORUS), _heard(ZH_VERSE, ZH_CHORUS)),
], ids=["chorus again", "chorus written twice", "instrumental parts", "chinese",
        "simplified", "bilingual"])
@pytest.mark.parametrize("lines", [2, 6])
def test_a_normal_song_raises_no_alarm(monkeypatch, lyrics, words, lines):
    plan = _analyze(monkeypatch, lyrics, words, max_lines_per_slide=lines)
    assert video_service.missing_lyrics(plan) == []
    assert plan.weak_slides == []


VERSE_3 = "The Lord has promised good to me\nhis word my hope secures\nhe will my shield and portion be\nas long as life endures"
VERSE_4 = "When we have been there ten thousand years\nbright shining as the sun\nwe have no less days to sing his praise\nthan when we first begun"
LONG_1 = VERSE_1 + "\nI once was lost but now am found\nwas blind but now I see"


STORY = "This is my story this is my song\nPraising my Savior all the day long"
ZH_STORY = "這是我信息或講或唱\n讚美我救主晝夜歡暢"


@pytest.mark.parametrize("verses, half, misheard", [
    ((LONG_1, VERSE_2), STORY, STORY.replace("long", "wrong")),
    ((ZH_VERSE, "奇異恩典何等甘甜，我罪已得赦免，\n前我失喪今被尋回，瞎眼今得看見。"),
     ZH_STORY, ZH_STORY.replace("暢", "場")),
], ids=["english", "chinese"])
def test_a_chorus_with_the_same_lines_twice_may_have_a_misheard_word(
        monkeypatch, verses, half, misheard):
    chorus = f"{half}\n{half}"
    plan = _analyze(monkeypatch, _song(verses[0], chorus, verses[1]),
                    _heard(verses[0], misheard, half, verses[1]))
    assert plan.chunk_stanza_idx == [0, 1, 2]
    assert plan.weak_slides == []
    # The second half is still reported when something else is sung there.
    at = plan.timed[1].sung_start + len(_heard(half)) / 2
    plan.whisper_words = [
        WhisperWord("noise", w.start, w.end) if at <= w.start < plan.timed[2].sung_start else w
        for w in plan.whisper_words]
    assert video_service.find_weak_slides(plan) == [1]


@pytest.mark.parametrize("lines, weak", [(4, [1]), (6, [0, 1])])
def test_a_song_in_one_block_still_names_the_verse_that_is_not_sung(monkeypatch, lines, weak):
    # The notice itself advises to remove the blank lines.
    block = "\n".join([LONG_1, VERSE_3, VERSE_4])
    plan = _analyze(monkeypatch, block, _heard(LONG_1, VERSE_4), max_lines_per_slide=lines)
    assert plan.weak_slides == weak
    sung = _analyze(monkeypatch, block, _heard(LONG_1, VERSE_3, VERSE_4), max_lines_per_slide=lines)
    assert sung.weak_slides == []


@pytest.mark.parametrize("again", [
    CHORUS + " (x2)", "[Chorus 2]\n" + CHORUS, CHORUS.replace("\n", " "), "Chorus", "副歌", "Chorus x2"])
def test_a_chorus_or_label_written_again_is_not_missing(monkeypatch, again):
    plan = _analyze(monkeypatch, _song("Verse 1", VERSE_1, CHORUS, VERSE_2, again),
                    _heard(VERSE_1, CHORUS, VERSE_2, CHORUS))
    assert video_service.missing_lyrics(plan) == []


def test_a_chorus_written_again_in_the_other_characters_is_not_missing(monkeypatch):
    plan = _analyze(monkeypatch, _song("讚美主，讚美主，萬民快樂歡欣", ZH_VERSE, "赞美主，赞美主，万民快乐欢欣"),
                    _heard("讚美主，讚美主，萬民快樂歡欣", ZH_VERSE))
    assert video_service.missing_lyrics(plan) == []


def test_a_missing_verse_is_quoted_by_the_words_that_are_new(monkeypatch):
    other = CHORUS.replace("ransomed me", "ransomed us")
    plan = _analyze(monkeypatch, _song(VERSE_1, CHORUS, "[Verse 2]\n" + VERSE_3, other),
                    _heard(VERSE_1, CHORUS))
    assert video_service.missing_lyrics(plan) == [
        (2, "The Lord has promised good to me"), (3, "my God my Savior has ransomed us")]


def test_another_spelling_is_no_weak_match():
    def fits(lyrics, heard):
        return video_service._compare_with_heard([lyrics], heard)[0]

    assert fits("Hallelujah, hallelujah!", "Alleluia alleluia")
    assert not fits("Hallelujah, hallelujah!", "My chains are gone")
    # One word that fits does not vouch for the Chinese verse around it.
    assert not fits(ZH_VERSE + " Amen", "Amen")


def test_a_verse_that_is_not_sung_is_named(monkeypatch):
    plan = _analyze(monkeypatch, _song(VERSE_1, VERSE_2, CHORUS), _heard(VERSE_1, CHORUS))
    assert video_service.missing_lyrics(plan) == [(1, "Through many dangers toils and snares")]
    assert plan.weak_slides == []


@pytest.mark.parametrize("words", [_heard(OTHER, OTHER), []], ids=["other words", "no words"])
def test_every_slide_is_doubtful_when_nothing_fits(monkeypatch, words):
    plan = _analyze(monkeypatch, _song(VERSE_1, CHORUS), words)
    assert plan.weak_slides == list(range(len(plan.lyric_chunks)))


def test_lyrics_in_another_language_than_the_singing_are_doubtful(monkeypatch):
    plan = _analyze(monkeypatch, _song(VERSE_1, CHORUS), _heard(ZH_VERSE, ZH_CHORUS))
    assert plan.weak_slides == [0, 1]


def test_a_verse_sung_twice_in_a_row_is_judged_each_time(monkeypatch):
    plan = _analyze(monkeypatch, _song(VERSE_1, CHORUS), _heard(VERSE_1, CHORUS, CHORUS))
    assert plan.chunk_stanza_idx == [0, 1, 1]
    at = plan.timed[2].sung_start
    plan.whisper_words = [w for w in plan.whisper_words if w.start < at] + [
        WhisperWord("noise", w.start, w.end) for w in plan.whisper_words if w.start >= at]
    assert video_service.find_weak_slides(plan) == [2]


def _stored(tmp_path, monkeypatch, plan: dict) -> dict:
    monkeypatch.setattr(videos, "ANALYSIS_ROOT", tmp_path)
    folder = tmp_path / "abc123"
    folder.mkdir()
    (folder / "input.mp3").write_bytes(b"audio")
    (folder / "plan.json").write_text(json.dumps({"plan": plan}), encoding="utf-8")
    response = client.get("/api/videos/analyses/abc123/plan")
    assert response.status_code == 200
    return response.json()["plan"]


def test_reopening_gives_the_same_doubts(monkeypatch, tmp_path):
    plan = _choir(monkeypatch)
    # A correction moves the slide, the doubt about what was heard stays.
    video_service.apply_sung_start_overrides(plan, {1: 50.0})
    answer = _stored(tmp_path, monkeypatch, video_service.plan_to_dict(plan))
    assert answer["weak_slides"] == plan.weak_slides
    assert answer["missing_lyrics"] == [
        {"stanza_idx": 1, "first_line": "One family, we dwell in him,"}]


def test_a_video_of_an_earlier_version_gets_the_doubts_from_its_words(monkeypatch, tmp_path):
    plan = _choir(monkeypatch)
    stored = video_service.plan_to_dict(plan)
    del stored["weak_slides"]
    assert _stored(tmp_path, monkeypatch, stored)["weak_slides"] == plan.weak_slides


def test_a_stored_plan_without_the_data_opens_without_doubts(monkeypatch, tmp_path):
    answer = _stored(tmp_path, monkeypatch, {
        "whisper_words": [], "audio_duration": 12.0, "intro_end": 2.5,
        "lyric_chunks": ["a", "b"], "timed": [
            {"text": "a", "start": 2.5, "end": 6.5}, {"text": "b", "start": 6.5, "end": 12.0}]})
    assert answer["weak_slides"] == []
    assert answer["missing_lyrics"] == []


def test_the_analysis_answers_with_the_doubts(monkeypatch, tmp_path):
    monkeypatch.setattr(videos, "ANALYSIS_ROOT", tmp_path)
    monkeypatch.setattr(videos, "require", lambda extra: None)
    words = [WhisperWord(*w) for w in CHOIR["words"]]
    monkeypatch.setattr(
        video_service, "transcribe_audio", lambda *a, **k: (words, CHOIR["duration"]))
    answer = client.post("/api/videos/analyze", data={"lyrics_text": CHOIR["lyrics"]},
                         files={"audio": ("song.mp3", b"audio")}).json()
    stored = client.get(f"/api/videos/analyses/{answer['analysis_id']}/plan").json()["plan"]
    assert answer["missing_lyrics"] == stored["missing_lyrics"] != []
    assert answer["weak_slides"] == stored["weak_slides"] != []
