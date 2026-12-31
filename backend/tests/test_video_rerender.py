# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The editor's timing is kept only once a render succeeds, and a second
version of a saved video gets its own analysis to time against."""
import json
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.routers import videos
from app.services import library_service, video_service
from tests.test_library_update import Table

client = TestClient(app)


def _seed_analysis(monkeypatch, tmp_path, analysis_id="abc123") -> Path:
    """Put a cached analysis where /rerender looks for it."""
    monkeypatch.setattr(videos, "ANALYSIS_ROOT", tmp_path)
    d = tmp_path / analysis_id
    d.mkdir()
    timed = [
        video_service.TimedChunk(text="第一頁", start=2.5, end=6.5,
                                 sung_start=3.0, sung_end=5.0),
        video_service.TimedChunk(text="第二頁", start=6.5, end=12.0,
                                 sung_start=7.0, sung_end=9.0),
    ]
    plan = video_service.AudioPlan(
        whisper_words=[], audio_duration=12.0, intro_end=2.5, language="zh",
        stanzas=["a", "b"], occurrences=[], lyric_chunks=["第一頁", "第二頁"],
        chunk_stanza_idx=[0, 1], chunk_background_group=[0, 1], timed=timed,
    )
    payload = {
        "plan": video_service.plan_to_dict(plan),
        "audio_filename_server": "input.mp3",
    }
    (d / "plan.json").write_text(json.dumps(payload), encoding="utf-8")
    (d / "input.mp3").write_bytes(b"fake audio")
    return d


def _wait_for_job(job_id, timeout=30.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get(f"/api/videos/job/{job_id}").json()
        if status.get("status") in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} never finished")


def test_a_failed_render_keeps_the_old_timing(monkeypatch, tmp_path):
    d = _seed_analysis(monkeypatch, tmp_path)

    def fail(**_kwargs):
        raise RuntimeError("render exploded")

    monkeypatch.setattr(video_service, "build_video_from_plan", fail)
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "timing_overrides": [{"idx": 0, "sung_start_sec": 11.0}],
    })
    assert resp.status_code == 200
    assert _wait_for_job(resp.json()["job_id"])["status"] == "failed"
    # The render failed, so the analysis keeps the timing it had before.
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    assert plan["plan"]["timed"][0]["sung_start"] == 3.0


def _table_db(monkeypatch):
    """Point the library at the in-memory Table and return it."""
    rows = Table()

    @contextmanager
    def get_db():
        yield rows

    monkeypatch.setattr(library_service, "_db_available", lambda: True)
    monkeypatch.setattr(database, "get_db", get_db)
    return rows


def _saved_video_entry(rows, analysis_id="abc123") -> int:
    """A Songs Library entry that already points at this analysis."""
    item_id = library_service.record_item(
        item_type="video", source_page="worship-video", title="t",
        language="zh", filename="a.mp4", analysis_id=analysis_id,
        input_snapshot={})
    assert item_id is not None
    return item_id


def _plan_sung_starts(plan_json: str) -> list[float]:
    payload = json.loads(plan_json)
    return [chunk["sung_start"] for chunk in payload["plan"]["timed"]]


def test_corrected_timing_is_stored_after_a_successful_render(monkeypatch, tmp_path):
    """The editor's timing is kept once a render succeeds: the job names the
    analysis that now holds it, and reopening that analysis shows the corrected
    timing — the analysis the request named keeps the timing it had."""
    d = _seed_analysis(monkeypatch, tmp_path)

    monkeypatch.setattr(video_service, "build_video_from_plan",
                        lambda **k: (Path("a.mp4"), Path("a.srt")))
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "timing_overrides": [{"idx": 0, "sung_start_sec": 9.5}],
    })
    assert resp.status_code == 200
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == "done"

    # The job says which analysis it rendered from, so the page can go on with
    # it instead of the one the request named.
    copy_id = status["analysis_id"]
    assert copy_id and copy_id != "abc123"

    # The corrected timing is stored, and reopening the analysis shows it.
    shown = client.get(f"/api/videos/analyses/{copy_id}/plan")
    assert shown.status_code == 200
    assert shown.json()["plan"]["timed"][0]["sung_start"] == 9.5
    stored = json.loads((tmp_path / copy_id / "plan.json").read_text(encoding="utf-8"))
    assert _plan_sung_starts(json.dumps(stored)) == [9.5, 7.0]
    # The analysis the request named keeps the timing it had.
    original = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    assert _plan_sung_starts(json.dumps(original)) == [3.0, 7.0]


def test_save_as_a_second_version_then_change_twice(monkeypatch, tmp_path):
    """After "save as a second version", a second change made without leaving
    the page must not touch the first version again: the page goes on with the
    analysis its own entry now has, so each version keeps its own timing."""
    d = _seed_analysis(monkeypatch, tmp_path)
    rows = _table_db(monkeypatch)
    _saved_video_entry(rows)
    monkeypatch.setattr(video_service, "build_video_from_plan",
                        lambda **k: (Path("a.mp4"), Path("a.srt")))

    # First change, saved as a second version: a new entry appears, pointing
    # at an analysis of its own.
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "input_snapshot": {"title": "t"},
        "timing_overrides": [{"idx": 0, "sung_start_sec": 9.5}],
    })
    assert resp.status_code == 200
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == "done"
    first_analysis = status["analysis_id"]
    assert first_analysis and first_analysis != "abc123"
    assert status["library_id"] is not None
    assert library_service.get_item(status["library_id"])["analysis_id"] == first_analysis

    # Second change on the same page: the page went on with the analysis its
    # entry now has, so this render times against a copy of that one.
    second_token = library_service.get_item(status["library_id"])["created_at"]
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": first_analysis,
        "title": "t",
        "input_snapshot": {"title": "t"},
        "timing_overrides": [{"idx": 1, "sung_start_sec": 11.0}],
        "library_id": status["library_id"],
        "expected_updated_at": second_token,
    })
    assert resp.status_code == 200
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == "done"
    second_analysis = status["analysis_id"]
    assert second_analysis and second_analysis != first_analysis
    assert library_service.get_item(status["library_id"])["analysis_id"] == second_analysis

    # The first version keeps the timing it had; the second has both changes.
    assert _plan_sung_starts((tmp_path / "abc123" / "plan.json").read_text(encoding="utf-8")) \
        == [3.0, 7.0]
    assert _plan_sung_starts((tmp_path / second_analysis / "plan.json").read_text(encoding="utf-8")) \
        == [9.5, 11.0]
    # The analysis the second render superseded is no longer needed: its draft
    # marker is gone, so a later start can clean the unused copy up. The
    # current one keeps its marker.
    assert not (tmp_path / first_analysis / videos.DRAFT_MARKER).exists()
    assert (tmp_path / second_analysis / videos.DRAFT_MARKER).exists()


def test_two_tabs_on_one_video_keep_their_own_timing(monkeypatch, tmp_path):
    """Two windows render the same saved video with different timing: each
    version keeps its own, and the window holding the stale version becomes a
    second entry instead of overwriting the first."""
    d = _seed_analysis(monkeypatch, tmp_path)
    rows = _table_db(monkeypatch)
    entry = _saved_video_entry(rows)
    token = library_service.get_item(entry)["created_at"]

    monkeypatch.setattr(video_service, "build_video_from_plan",
                        lambda **k: (Path("a.mp4"), Path("a.srt")))

    # Tab A renders with its own timing: the entry moves to A's analysis.
    resp_a = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "input_snapshot": {"title": "t"},
        "timing_overrides": [{"idx": 0, "sung_start_sec": 9.5}],
        "library_id": entry,
        "expected_updated_at": token,
    })
    assert resp_a.status_code == 200
    status_a = _wait_for_job(resp_a.json()["job_id"])
    assert status_a["status"] == "done"
    a_analysis = status_a["analysis_id"]
    assert a_analysis and a_analysis != "abc123"
    assert library_service.get_item(entry)["analysis_id"] == a_analysis

    # Tab B still holds the version token from before tab A's render, so its
    # save cannot apply to the entry and becomes a second entry instead.
    resp_b = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "input_snapshot": {"title": "t"},
        "timing_overrides": [{"idx": 0, "sung_start_sec": 11.0}],
        "library_id": entry,
        "expected_updated_at": token,
    })
    assert resp_b.status_code == 200
    status_b = _wait_for_job(resp_b.json()["job_id"])
    assert status_b["status"] == "done"
    b_analysis = status_b["analysis_id"]
    assert b_analysis and b_analysis != a_analysis
    assert library_service.get_item(status_b["library_id"])["analysis_id"] == b_analysis

    # Each version keeps its own timing; the shared analysis is untouched.
    assert _plan_sung_starts((tmp_path / a_analysis / "plan.json").read_text(encoding="utf-8")) \
        == [9.5, 7.0]
    assert _plan_sung_starts((tmp_path / b_analysis / "plan.json").read_text(encoding="utf-8")) \
        == [11.0, 7.0]
    assert _plan_sung_starts((d / "plan.json").read_text(encoding="utf-8")) == [3.0, 7.0]


def test_a_failed_timing_render_does_not_orphan_its_copy(monkeypatch, tmp_path):
    """A render with corrected timing makes a copy of its own. When the render
    fails nothing references that copy, so the copy loses its draft marker and
    a later start can clean it up; the analysis a library entry still points
    at keeps its marker."""
    d = _seed_analysis(monkeypatch, tmp_path)
    # Like the real app, a cached analysis starts out draft-marked, and the
    # copy inherits the marker when the render makes one.
    (d / videos.DRAFT_MARKER).write_text("{}", encoding="utf-8")
    rows = _table_db(monkeypatch)
    _saved_video_entry(rows)

    def fail(**_kwargs):
        raise RuntimeError("render exploded")

    monkeypatch.setattr(video_service, "build_video_from_plan", fail)
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "timing_overrides": [{"idx": 0, "sung_start_sec": 11.0}],
    })
    assert resp.status_code == 200
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == "failed"

    # The copy the failed render made is used by nothing: its marker is gone,
    # so a later start can clean the orphan up. The analysis the library entry
    # still points at keeps its marker, and no stored timing changed.
    copy_id = status["analysis_id"]
    assert copy_id and copy_id != "abc123"
    assert not (tmp_path / copy_id / videos.DRAFT_MARKER).exists()
    assert (tmp_path / "abc123" / videos.DRAFT_MARKER).exists()
    assert _plan_sung_starts((d / "plan.json").read_text(encoding="utf-8")) == [3.0, 7.0]


def test_a_second_version_gets_its_own_analysis(monkeypatch, tmp_path):
    d = _seed_analysis(monkeypatch, tmp_path)
    before = (d / "plan.json").read_bytes()

    rows = Table()

    @contextmanager
    def get_db():
        yield rows

    monkeypatch.setattr(library_service, "_db_available", lambda: True)
    monkeypatch.setattr(database, "get_db", get_db)
    # A library entry already points at this analysis: the video is saved.
    assert library_service.record_item(
        item_type="video", source_page="worship-video", title="t",
        language="zh", filename="a.mp4", analysis_id="abc123",
        input_snapshot={}) is not None

    monkeypatch.setattr(video_service, "build_video_from_plan",
                        lambda **k: (Path("a.mp4"), Path("a.srt")))
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "input_snapshot": {"title": "t"},
    })
    assert resp.status_code == 200
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == "done"
    assert status["library_id"] is not None

    # The second version timed against a copy of its own, so the first
    # version's analysis is untouched and both still exist.
    dirs = {p.name for p in tmp_path.iterdir() if p.is_dir()}
    assert len(dirs) == 2
    (copy_id,) = dirs - {"abc123"}
    assert (tmp_path / copy_id / "plan.json").exists()
    assert (d / "plan.json").read_bytes() == before
    # The new entry owns the copy, so its timing stays separate.
    assert library_service.get_item(status["library_id"])["analysis_id"] == copy_id


def _render_a_saved_video(monkeypatch, tmp_path, *, fails=False, library_breaks=False):
    """Corrected timing, saved as a second version of a video whose analysis is
    still marked as a draft. Returns the analysis and the copy."""
    d = _seed_analysis(monkeypatch, tmp_path)
    (d / videos.DRAFT_MARKER).write_text("{}", encoding="utf-8")
    _saved_video_entry(_table_db(monkeypatch))

    def render(**_kwargs):
        if fails:
            raise RuntimeError("render exploded")
        return Path("a.mp4"), Path("a.srt")

    def broken(_analysis_id):
        raise RuntimeError("no database")

    monkeypatch.setattr(video_service, "build_video_from_plan", render)
    if library_breaks:
        monkeypatch.setattr(library_service, "analysis_is_saved", broken)
    resp = client.post("/api/videos/rerender", json={
        "analysis_id": "abc123",
        "title": "t",
        "input_snapshot": {"title": "t"},
        "timing_overrides": [{"idx": 0, "sung_start_sec": 9.5}],
    })
    status = _wait_for_job(resp.json()["job_id"])
    assert status["status"] == ("failed" if fails else "done")
    return d, tmp_path / status["analysis_id"]


def test_an_analysis_that_an_entry_still_has_is_not_given_up(monkeypatch, tmp_path):
    original, copy = _render_a_saved_video(monkeypatch, tmp_path)
    assert (original / videos.DRAFT_MARKER).exists()
    assert (copy / videos.DRAFT_MARKER).exists()


def test_nothing_is_given_up_when_the_library_cannot_be_read(monkeypatch, tmp_path):
    original, _ = _render_a_saved_video(monkeypatch, tmp_path, library_breaks=True)
    assert (original / videos.DRAFT_MARKER).exists()


def test_a_failed_copy_is_kept_when_the_library_cannot_be_read(monkeypatch, tmp_path):
    _, copy = _render_a_saved_video(monkeypatch, tmp_path, fails=True, library_breaks=True)
    assert (copy / videos.DRAFT_MARKER).exists()
