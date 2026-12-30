# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import pytest
from fastapi.testclient import TestClient

from app import main, optional
from app.config import settings
from app.services import ppt_service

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
