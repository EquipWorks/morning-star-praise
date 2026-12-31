# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Making a saved song again updates it, and its choices keep their meaning."""
import io
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app import database
from app.config import settings
from app.main import app
from app.routers import library, ppt, videos
from app.services import background_service, library_service, video_job_service

client = TestClient(app)


class Table:
    """Enough of ppt_library for record_item: an update finds its row by the
    last two values plus the version it expected, an insert adds one, a select
    reads one back, a delete removes one. Every write moves the version, like
    ``created_at = CURRENT_TIMESTAMP`` does."""

    def __init__(self):
        self.rows = {}
        self.tokens = {}
        self.next_id = 1
        self.version = 0

    def _new_version(self):
        self.version += 1
        return f"v{self.version}"

    def execute(self, query, values):
        query = query.upper()
        if "UPDATE" in query:
            *data, kind, page = values[:7]
            item_id = values[7]
            expected = values[8] if len(values) > 8 else None
            row = self.rows.get(item_id)
            if (
                row is not None
                and row[-3:-1] == (kind, page)
                and (expected is None or self.tokens[item_id] == expected)
            ):
                token = self._new_version()
                self.rows[item_id] = (*data, kind, page, token)
                self.tokens[item_id] = token
                found = item_id
            else:
                found = None  # deleted or a stale version: the update does not apply
            return SimpleNamespace(fetchone=lambda: {"id": found} if found else None)
        if "SELECT" in query:
            rows = [self._as_dict(row_id, row) for row_id, row in self.rows.items()]
            if "ANALYSIS_ID" in query:
                rows = [row for row in rows if row["analysis_id"] == values[0]]
            elif "WHERE ID" in query:
                rows = [row for row in rows if row["id"] == values[0]]
            return SimpleNamespace(
                fetchone=lambda: rows[0] if rows else None, fetchall=lambda: rows
            )
        if "DELETE" in query:
            self.rows.pop(values[0], None)
            self.tokens.pop(values[0], None)
            return SimpleNamespace(fetchone=lambda: None, fetchall=lambda: [])
        *data, kind, page = values[:7]
        token = self._new_version()
        found = self.next_id
        self.next_id += 1
        self.rows[found] = (*data, kind, page, token)
        self.tokens[found] = token
        return SimpleNamespace(fetchone=lambda: {"id": found} if found else None)

    @staticmethod
    def _as_dict(row_id, row):
        title, language, filename, analysis_id, snapshot, kind, page, token = row
        return {
            "id": row_id,
            "item_type": kind,
            "source_page": page,
            "title": title,
            "language": language,
            "filename": filename,
            "analysis_id": analysis_id,
            "input_snapshot": snapshot,
            "created_at": token,
        }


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


def test_a_stale_version_is_kept_as_a_second_entry(table):
    first = _make()
    token = table.tokens[first]
    # Another window updates the entry: its version moves on.
    _make(library_id=first, title="other window")
    # This window still holds the old version, so its save must not
    # silently overwrite the other window's entry.
    second = _make(library_id=first, title="mine", expected_updated_at=token)
    assert second != first
    assert len(table.rows) == 2
    # The current version, however, still updates in place.
    assert _make(library_id=second, title="mine again",
                 expected_updated_at=table.tokens[second]) == second
    assert len(table.rows) == 2


def test_an_expected_version_of_a_deleted_entry_starts_a_new_one(table, monkeypatch):
    monkeypatch.setattr(library, "require", lambda extra: None)
    first = _make()
    token = table.tokens[first]
    client.delete(f"/api/library/{first}")
    assert _make(library_id=first, expected_updated_at=token) != first
    assert len(table.rows) == 1


def test_an_update_keeps_the_page_the_entry_came_from(table):
    first = _make()
    assert table.rows[first][-2] == "lyrics"
    # An update that matches the version is applied in place: the page the
    # entry came from is kept, and no second row appears.
    assert _make(library_id=first, expected_updated_at=table.tokens[first]) == first
    assert table.rows[first][-2] == "lyrics"
    assert len(table.rows) == 1
    # A request from another page does not take the entry over.
    assert _make(library_id=first, source_page="ocr") != first
    assert len(table.rows) == 2


def test_the_page_number_choice_reaches_the_file(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "OUTPUT_DIR", tmp_path)
    r = client.post("/api/ppt/generate", json={
        "title": "Counted song",
        "slides": [{"text": "First verse"}, {"text": "Second verse"}],
        "show_page_numbers": True,
        "language": "en",
    })
    assert r.status_code == 200
    prs = Presentation(io.BytesIO((tmp_path / r.json()["filename"]).read_bytes()))
    texts = ["\n".join(
        shape.text_frame.text for shape in slide.shapes if shape.has_text_frame
    ) for slide in prs.slides]
    assert len(texts) == 3  # title slide + two content slides
    assert "1/2" in texts[1]
    assert "2/2" in texts[2]
    assert "1/2" not in texts[0] and "2/2" not in texts[0]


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
