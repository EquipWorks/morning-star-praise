# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from app import main, optional
from app.config import settings
from app.main import app
from app.services import library_service, ppt_service

client = TestClient(main.app)


@pytest.fixture
def no_extras(monkeypatch):
    monkeypatch.setattr(optional, "is_installed", lambda extra: False)


def test_slides_are_ready_without_any_extra(no_extras):
    features = {f["feature"]: f for f in client.get("/api/capabilities").json()["features"]}
    assert features["slides"] == {"feature": "slides", "ready": True, "to_fix": []}
    assert features["video"]["ready"] is False
    assert optional.install_command("video") in features["video"]["to_fix"]


def test_capabilities_never_include_configured_values(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql://user:hunter2@localhost/db")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-secret")
    body = client.get("/api/capabilities").text
    assert "hunter2" not in body and "sk-secret" not in body


@pytest.mark.parametrize("request_args", [
    ("/api/youtube/extract-lyrics", {"json": {"url": "https://youtu.be/Jbe7OruLk8I"}}),
    ("/api/videos/analyze", {
        "files": {"audio": ("song.mp3", b"x")}, "data": {"lyrics_text": "Hello"},
    }),
])
def test_missing_part_answers_with_the_install_command(no_extras, request_args):
    url, kwargs = request_args
    r = client.post(url, **kwargs)
    assert r.status_code == 501
    assert "uv sync --project backend" in r.json()["detail"]


def test_video_background_works_without_ffmpeg(monkeypatch):
    def no_ffmpeg(*_args, **_kwargs):
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(ppt_service.subprocess, "run", no_ffmpeg)
    bg = next(b for b in client.get("/api/backgrounds").json() if b["media_type"] == "video")
    r = client.post("/api/ppt/generate", json={
        "title": "No ffmpeg", "slides": [{"text": "Hello"}], "background_ids": [bg["id"]],
    })
    assert r.status_code == 200


def test_server_only_listens_on_this_computer_by_default():
    assert settings.BACKEND_HOST == "127.0.0.1"


def test_built_pages_are_served_without_exposing_other_files(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<p>app</p>")
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-secret")
    monkeypatch.setattr(main, "_DIST_DIR", dist.resolve())

    assert client.get("/slides").text == "<p>app</p>"
    assert client.get("/api/nope").status_code == 404
    assert "sk-secret" not in client.get("/%2e%2e/.env").text
    assert "sk-secret" not in client.get("/..%5c.env").text
    assert client.get("/%00").status_code == 200
    # A page left open during an update must not get HTML where it expects code.
    assert client.get("/assets/gone.js").status_code == 404


@pytest.mark.parametrize("url", ["/%5C%5Cother-computer%5Cshare%5Cx", "//other-computer/share/x"])
def test_page_requests_never_reach_for_another_computer(tmp_path, monkeypatch, url):
    (tmp_path / "index.html").write_text("<p>app</p>")
    monkeypatch.setattr(main, "_DIST_DIR", tmp_path.resolve())
    touched = []
    for name in ("realpath", "stat"):
        real = getattr(os.path if name == "realpath" else os, name)
        monkeypatch.setattr(
            os.path if name == "realpath" else os, name,
            lambda p, *a, _real=real, **k: touched.append(str(p)) or _real(p, *a, **k),
        )
    asyncio.run(main.frontend(url.replace("%5C", "\\").removeprefix("/")))
    assert touched and not [p for p in touched if "other-computer" in p]


def test_saved_songs_keep_their_files_when_the_library_cannot_be_read(tmp_path, monkeypatch):
    work = tmp_path / "uploads" / "video_jobs"
    saved = [tmp_path / "output" / "song.pptx", work / "analyses" / "a1" / "plan.json"]
    for file in saved:
        file.parent.mkdir(parents=True)
        file.write_text("x")
    for path in tmp_path.rglob("*"):
        os.utime(path, (0, 0))
    for name, folder in (
        ("OUTPUT_DIR", "output"), ("UPLOADS_DIR", "uploads"), ("VIDEO_WORK_DIR", "uploads/video_jobs"),
        ("EXTRACTED_BG_DIR", "uploads/extracted_bgs"),
    ):
        monkeypatch.setattr(settings, name, tmp_path / folder)

    def unreadable():
        raise ConnectionError("database is down")

    monkeypatch.setattr(library_service, "referenced_artifacts", unreadable)
    with TestClient(app):
        assert all(file.is_file() for file in saved)

    # Readable again: what the library uses stays, the rest is cleaned up.
    monkeypatch.setattr(library_service, "referenced_artifacts", lambda: (set(), {"a1"}))
    for path in tmp_path.rglob("*"):
        os.utime(path, (0, 0))
    with TestClient(app):
        assert [file.is_file() for file in saved] == [False, True]
