# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Making a saved song again updates it, and its choices keep their meaning."""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import database
from app.config import settings
from app.main import app
from app.routers import library, ppt, videos
from app.services import background_service, library_service, video_job_service

client = TestClient(app)


class Table:
    """Enough of ppt_library for record_item: an update finds its row by the
    last three values, an insert adds one."""

    def __init__(self):
        self.rows = {}
        self.next_id = 1

    def execute(self, query, values):
        *data, kind, page = values[:7]
        if "UPDATE" in query:
            found = values[7] if self.rows.get(values[7], (None,))[-2:] == (kind, page) else None
        else:
            found, self.next_id = self.next_id, self.next_id + 1
        if found:
            self.rows[found] = (*data, kind, page)
        return SimpleNamespace(fetchone=lambda: {"id": found} if found else None)


@pytest.fixture
def table(monkeypatch):
    rows = Table()

    @contextmanager
    def get_db():
        yield rows

    monkeypatch.setattr(library_service, "_db_available", lambda: True)
    monkeypatch.setattr(database, "get_db", get_db)
    monkeypatch.setattr(ppt, "generate_pptx", lambda **k: "x.pptx")
    return rows


def _make(**extra) -> int | None:
    song = {"title": "t", "slides": [{"text": "a"}], "source_page": "lyrics", "input_snapshot": {}}
    return client.post("/api/ppt/generate", json={**song, **extra}).json()["library_id"]


def test_the_same_song_is_updated_and_another_one_is_added(table):
    first = _make()
    assert _make(library_id=first, title="new title") == first
    assert [row[0] for row in table.rows.values()] == ["new title"]
    assert _make() != first  # saved as a new one
    assert _make(library_id=first, source_page="ocr") != first  # another page's entry
    assert _make(library_id=99) == 4  # deleted meanwhile
    assert len(table.rows) == 4


def test_slides_are_made_without_a_library(monkeypatch):
    monkeypatch.setattr(ppt, "generate_pptx", lambda **k: "x.pptx")
    monkeypatch.setattr(library_service, "_db_available", lambda: False)
    assert _make(library_id=1) is None


def test_a_finished_video_already_knows_its_entry(table, monkeypatch, tmp_path):
    monkeypatch.setattr(videos.video_service, "build_video_from_plan",
                        lambda **k: (Path("a.mp4"), Path("a.srt")))
    cached = SimpleNamespace(
        plan=SimpleNamespace(lyric_chunks=["a"], chunk_background_group=[0]),
        audio_path=tmp_path / "a.mp3", work_dir=tmp_path)
    fields = dict.fromkeys(videos.JobSpec.__dataclass_fields__)
    seen = []
    update = video_job_service.update_job
    monkeypatch.setattr(video_job_service, "update_job",
                        lambda job, **k: (seen.append((k.get("status"), k.get("library_id"))), update(job, **k)))
    for known in (None, 1):
        video_job_service.create_job("job", "t", "en")
        videos._run_job_sync("job", cached, videos.JobSpec(
            **{**fields, "title": "t", "library_snapshot": {}, "library_id": known}))
    assert seen == [("done", 1)] * 2 and len(table.rows) == 1
    assert client.get("/api/videos/job/job").json()["library_id"] == 1


@pytest.fixture
def backgrounds(tmp_path, monkeypatch):
    for name in ("color_navy.jpg", "custom_b.jpg", "metadata.json", "wm_01.jpg"):
        (tmp_path / name).write_text("{}")
    monkeypatch.setattr(settings, "BACKGROUNDS_DIR", tmp_path)
    background_service.invalidate_cache()
    yield tmp_path
    background_service.invalidate_cache()


def test_a_new_background_does_not_change_the_chosen_ones(backgrounds):
    before = {bg.filename: bg.id for bg in background_service.list_default_backgrounds()}
    first = background_service.assign_backgrounds(2)
    (backgrounds / "custom_a.jpg").write_bytes(b"x")
    background_service.invalidate_cache()
    after = {bg.filename: bg.id for bg in background_service.list_default_backgrounds()}
    assert before.items() <= after.items()
    chosen = background_service.assign_backgrounds(2, [before["wm_01.jpg"], before["custom_b.jpg"]])
    assert [path.name for path in chosen] == ["wm_01.jpg", "custom_b.jpg"]
    assert background_service.assign_backgrounds(2) == first == [
        backgrounds / "color_navy.jpg", backgrounds / "wm_01.jpg"]


def test_songs_saved_by_earlier_versions_keep_their_backgrounds(backgrounds, monkeypatch):
    ids = {bg.filename: bg.id for bg in background_service.list_default_backgrounds()}
    monkeypatch.setattr(library, "require", lambda extra: None)
    monkeypatch.setattr(library_service, "get_item", lambda item_id: {
        "item_type": "ppt", "filename": "x.pptx", "input_snapshot": {"selectedBgIds": [4, ids["color_navy.jpg"], "x", 77]}})
    assert client.get("/api/library/1").json()["input_snapshot"]["selectedBgIds"] == [
        ids["wm_01.jpg"], ids["color_navy.jpg"], "x", 77]
    assert [p.name for p in background_service.assign_backgrounds(1, [4])] == ["wm_01.jpg"]
