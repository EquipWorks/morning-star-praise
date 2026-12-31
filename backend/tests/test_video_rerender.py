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