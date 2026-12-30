# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import io
import json
import os
import runpy
import shutil
import sys
import time
import tomllib
from contextlib import contextmanager
from http.client import RemoteDisconnected
from pathlib import Path
from types import ModuleType, SimpleNamespace
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import cli, database, main, optional
from app.config import settings
from app.main import app
from app.routers import library, sheet, videos, youtube
from app.services import library_service, llm_service, local_ocr, ocr_service, ppt_service, sheet_music_service, video_service, youtube_service

client = TestClient(main.app)


@pytest.fixture
def no_extras(monkeypatch):
    monkeypatch.setattr(optional, "is_installed", lambda extra: False)


def test_slides_are_ready_without_any_extra(no_extras):
    features = {f["feature"]: f for f in client.get("/api/capabilities").json()["features"]}
    assert features["slides"] == {"feature": "slides", "ready": True, "to_fix": []}
    assert features["video"]["ready"] is False
    assert optional.install_command("video") in features["video"]["to_fix"]


def test_harder_scans_install_the_sheet_part_too():
    project = tomllib.loads(Path(optional.__file__).parents[1].joinpath("pyproject.toml").read_text(encoding="utf-8"))
    assert "morning-star-praise[sheet]" in project["project"]["optional-dependencies"]["sheet-omr"]
    assert set(optional.EXTRAS["sheet"]) < set(optional.EXTRAS["sheet-omr"])


def test_score_that_cannot_be_drawn_is_cropped_instead(monkeypatch, tmp_path):
    """homr reads the score, but CairoSVG or the Cairo library is missing."""
    monkeypatch.setitem(sys.modules, "cairosvg", None)
    monkeypatch.setattr(sheet_music_service, "run_homr", lambda page, work: tmp_path / "score.musicxml")
    assert sheet_music_service.render_clean_pages([tmp_path / "page.png"], tmp_path / "work") == []


def _oemer(monkeypatch, folder, download):
    oemer = ModuleType("oemer.ete")
    oemer.MODULE_PATH = str(folder)
    oemer.CHECKPOINTS_URL = {name: f"https://example.test/{name}"
                             for name in ("1st_model.onnx", "1st_weights.h5", "2nd_model.onnx", "2nd_weights.h5")}
    oemer.download_file = download
    monkeypatch.setitem(sys.modules, "oemer", ModuleType("oemer"))
    monkeypatch.setitem(sys.modules, "oemer.ete", oemer)
    monkeypatch.setattr(sheet_music_service, "_OEMER_WEIGHT_SIZES", {"1st_model.onnx": 4, "2nd_model.onnx": 6})


@pytest.mark.parametrize("error", [None, ConnectionError, KeyboardInterrupt])
def test_interrupted_download_of_the_staff_model_is_done_again(monkeypatch, tmp_path, error):
    sizes = {"1st_model.onnx": 4, "2nd_model.onnx": 6}

    def interrupted(title, url, path):
        Path(path).write_bytes(b"x" * 3)
        if error:
            raise error

    def complete(title, url, path):
        Path(path).write_bytes(b"x" * sizes[title])

    _oemer(monkeypatch, tmp_path, interrupted)
    with pytest.raises(error or RuntimeError):
        sheet_music_service._ensure_oemer_weights()
    assert not [f for f in tmp_path.rglob("*") if f.is_file()]

    first, second = (tmp_path / "checkpoints" / name / "model.onnx" for name in ("unet_big", "seg_net"))
    first.write_bytes(b"xx")  # left by an earlier version of the app
    _oemer(monkeypatch, tmp_path, complete)
    sheet_music_service._ensure_oemer_weights()
    assert (first.stat().st_size, second.stat().st_size) == (4, 6)
    assert len([f for f in tmp_path.rglob("*") if f.is_file()]) == 2  # no .h5 file, which is never read
    _oemer(monkeypatch, tmp_path, lambda *a: pytest.fail("already complete"))
    sheet_music_service._ensure_oemer_weights()


@pytest.mark.parametrize("fails", ["download", "reading"])
def test_a_video_without_a_result_does_not_stay_on_disk(monkeypatch, app_folders, fails):
    if fails == "reading":
        pytest.importorskip("numpy")

    def run(command, **_kwargs):
        output = Path(command[-2] if "-o" in command else command[-1])
        if "-o" in command:
            output.with_suffix(".mp4.part" if fails == "download" else ".mp4").write_bytes(b"video")
        else:
            Image.new("RGB", (32, 18)).save(output.with_name("frame_0001.jpg"))
        return SimpleNamespace(stderr="", stdout="", returncode=0)

    def unread(*_args):
        raise ValueError("no words")

    monkeypatch.setattr(youtube_service, "require", lambda extra: None)
    monkeypatch.setattr(youtube_service, "get_video_title", lambda video_id: "Song")
    monkeypatch.setattr(youtube_service.subprocess, "run", run)
    monkeypatch.setattr(youtube_service, "_ocr_frames_with_size", unread)
    with pytest.raises(ValueError, match="no words" if fails == "reading" else "Failed to download"):
        youtube_service.extract_frames_from_video("Jbe7OruLk8I")
    assert list((app_folders / "uploads").iterdir()) == []


def test_pictures_are_closed_so_that_windows_can_delete_them(monkeypatch, tmp_path):
    pytest.importorskip("numpy")
    frames = [tmp_path / f"{i}.jpg" for i in range(2)]
    for frame in frames:
        Image.new("RGB", (32, 18)).save(frame)
    opened, real_open = [], Image.open
    monkeypatch.setattr(Image, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1])
    box = [[0, 0], [9, 0], [9, 5], [0, 5]]
    monkeypatch.setattr(local_ocr, "_get_ocr", lambda: SimpleNamespace(
        predict=lambda _: [{"rec_texts": ["恩典"], "rec_scores": [0.99], "rec_polys": [box]}]))
    youtube_service._ocr_frames_with_size(frames)
    assert len(opened) == 2 and all(picture.fp is None or picture.fp.closed for picture in opened)


def test_capabilities_never_include_configured_values(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql://user:hunter2@localhost/db")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-secret")
    monkeypatch.setattr(library_service, "is_readable", lambda: False)
    body = client.get("/api/capabilities").text
    assert "hunter2" not in body and "sk-secret" not in body


def _features() -> dict[str, dict]:
    return {f["feature"]: f for f in client.get("/api/capabilities").json()["features"]}


@pytest.mark.parametrize("node, ffmpeg, vision, missing", [
    ((24, 0), True, True, []),
    ((0, 0), True, True, [optional.INSTALL_NODE]),
    ((24, 0), False, True, [optional.INSTALL_FFMPEG]),
    ((24, 0), True, False, [optional.CHOOSE_AI]),
])
def test_video_pictures_need_more_than_subtitles(monkeypatch, node, ffmpeg, vision, missing):
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(optional, "node_version", lambda: node)
    monkeypatch.setattr(optional.shutil, "which", lambda name: name if ffmpeg else None)
    monkeypatch.setattr(optional, "_module_available", lambda name: name != "paddleocr")
    monkeypatch.setattr(llm_service, "model_problem",
                        lambda kind: ("", "") if vision else (optional.CHOOSE_AI, "Ollama is not answering"))
    features = _features()
    assert features["youtube"]["ready"] is True
    assert features["youtube-frames"]["to_fix"] == missing

    downloads = []
    monkeypatch.setattr(youtube, "extract_frames_from_video",
                        lambda *a, **k: downloads.append(a) or {"title": "", "frames": [], "work_dir": ""})
    r = client.post("/api/youtube/extract-frames", json={"url": "https://youtu.be/Jbe7OruLk8I"})
    assert r.status_code == (200 if not missing else 503 if not vision else 501)
    assert len(downloads) == (0 if missing else 1)
    assert all(step in r.text for step in missing if vision)


@pytest.mark.parametrize("provider, key, installed, ready", [
    ("gemini", "", [], False), ("gemini", "test-key", [], True), ("", "", ["qwen3.5:2b"], False),
    ("ollama", "", [], False), ("ollama", "", ["my-model:latest"], True),
])
def test_image_model_is_ready(monkeypatch, provider, key, installed, ready):
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", provider)
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", key)
    monkeypatch.setattr(settings, "LLM_VISION_MODEL", "my-model")
    monkeypatch.setattr(llm_service, "_installed_ollama_models", lambda timeout: set(installed))
    assert (llm_service.model_problem("vision") == ("", "")) is ready


def test_an_installed_model_can_be_chosen_for_video_pictures(monkeypatch):
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(optional, "node_version", lambda: (24, 0))
    monkeypatch.setattr(optional.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional, "_module_available", lambda name: False)
    monkeypatch.setattr(settings, "LLM_TEXT_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", "ollama")
    monkeypatch.setattr(llm_service.hardware, "memory_gb", lambda: 8)
    monkeypatch.setattr(llm_service, "_installed_ollama_models", lambda timeout=5: {"qwen3.5:9b"})
    features = _features()
    assert features["youtube-frames"]["to_fix"] == [optional.CHOOSE_MODEL]
    for name in ("llm", "llm-images"):  # the score page shows the second one
        assert features[name] == {"feature": name, "ready": False, "to_fix": [optional.CHOOSE_MODEL]}
    # A provider was chosen: its key is what is missing, whatever Ollama has.
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    chosen = {"X-LLM-Text-Provider": "openai", "X-LLM-Vision-Provider": "openai"}
    after = client.get("/api/capabilities", headers=chosen).json()["features"]
    steps = {f["feature"]: f["to_fix"] for f in after}
    assert steps["llm"] == steps["llm-images"] == steps["youtube-frames"] == [optional.ADD_KEY]
    # The command line does not see Settings, where the key may be in use.
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "test-key")
    assert {f["feature"]: f["ready"] for f in optional.report(settings_known=False)}["llm"] is True
    assert _features()["llm"]["ready"] is False
    r = client.post("/api/youtube/extract-frames", json={"url": "https://youtu.be/Jbe7OruLk8I"})
    assert r.status_code == 503 and "qwen3.5:9b (recommended from" in r.json()["detail"]
    chosen = {"X-LLM-Vision-Provider": "ollama", "X-LLM-Vision-Model": "qwen3.5:9b"}
    after = client.get("/api/capabilities", headers=chosen).json()["features"]
    assert next(f for f in after if f["feature"] == "youtube-frames")["ready"] is True


def test_a_model_for_text_only_is_not_ready_for_pictures(monkeypatch):
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(settings, "LLM_TEXT_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", "ollama")
    monkeypatch.setattr(llm_service.hardware, "memory_gb", lambda: 32)
    monkeypatch.setattr(llm_service, "_installed_ollama_models", lambda timeout=5: {"gemma4:e4b"})
    features = _features()
    assert features["llm"]["ready"] is True
    assert features["llm-images"]["to_fix"] == [optional.CHOOSE_MODEL]


@pytest.mark.parametrize("answer, downloads", [
    (HTTPError("http://x", 404, "no such page", None, None), 1),  # another local server
    (HTTPError("http://x", 405, "", None, None), 1), (HTTPError("http://x", 501, "", None, None), 1),
    (HTTPError("http://x", 400, "", None, None), 1), (HTTPError("http://x", 403, "", None, None), 1),
    (HTTPError("http://x", 401, "", None, None), 0),
    (HTTPError("http://x", 500, "", None, None), 0), (HTTPError("http://x", 503, "", None, None), 0),
    (RemoteDisconnected(), 0),
    (b'{"models": [{"model": "my-model:7b"}]}', 1),  # not a list in Ollama's form
    (b'{"error": "unexpected endpoint"}', 1), (b"<html>", 1),
    (b'{"models": [{"name": "qwen3.5:9b"}]}', 0),  # known not to be installed
    (b'{"models": []}', 0),
    (ConnectionRefusedError(), 0),
])
def test_a_named_image_model_is_tried_unless_it_is_known_to_be_missing(monkeypatch, answer, downloads):
    def urlopen(*_args, **_kwargs):
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(optional, "node_version", lambda: (24, 0))
    monkeypatch.setattr(optional.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional, "_module_available", lambda name: False)
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", urlopen)
    done = []
    monkeypatch.setattr(youtube, "extract_frames_from_video",
                        lambda *a, **k: done.append(a) or {"title": "", "frames": [], "work_dir": ""})
    chosen = {"X-LLM-Vision-Provider": "ollama", "X-LLM-Vision-Model": "my-model:7b"}
    client.get("/api/llm/ollama-models", headers=chosen)  # opening Settings first changes nothing
    r = client.post("/api/youtube/extract-frames", json={"url": "https://youtu.be/Jbe7OruLk8I"}, headers=chosen)
    assert len(done) == downloads
    assert r.status_code == (200 if downloads else 503)
    if isinstance(answer, bytes) and not downloads:
        assert "my-model:7b is not installed" in r.json()["detail"]


@pytest.mark.parametrize("answer, step, message", [
    (HTTPError("http://x", 401, "", None, None), optional.CHECK_SERVER, "refused the login"),
    (HTTPError("http://x", 403, "", None, None), optional.CHECK_SERVER, "refused the login"),
    (HTTPError("http://x", 500, "", None, None), optional.CHECK_SERVER, "error 500"),
    (HTTPError("http://x", 404, "", None, None), optional.CHECK_SERVER, "does not list its models"),
    (ConnectionRefusedError(), optional.CHOOSE_AI, "is not answering"),
])
def test_what_is_wrong_with_the_model_server_is_said(monkeypatch, answer, step, message):
    def urlopen(*_args, **_kwargs):
        raise answer

    for name in ("OLLAMA_TEXT_MODEL", "OLLAMA_VISION_MODEL", "LLM_TEXT_MODEL", "LLM_VISION_MODEL"):
        monkeypatch.setattr(settings, name, "")
    monkeypatch.setattr(settings, "LLM_VISION_PROVIDER", "ollama")
    monkeypatch.setattr(llm_service, "is_any_key_set", lambda: False)
    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(llm_service, "_no_answer", None)
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", urlopen)
    assert llm_service.model_problem("vision")[0] == step
    assert message in llm_service.model_problem("vision")[1]
    shown = client.get("/api/llm/ollama-models").json()
    assert shown["available"] is False and message in shown["error"]
    assert shown["server_problem"] is not isinstance(answer, ConnectionRefusedError)


def test_a_key_without_a_chosen_provider_points_to_settings(monkeypatch):
    def urlopen(*_args, **_kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(optional, "_module_available", lambda name: name != "paddleocr")
    for name in ("LLM_TEXT_PROVIDER", "LLM_VISION_PROVIDER"):
        monkeypatch.setattr(settings, name, "ollama")
    monkeypatch.setattr(llm_service, "is_any_key_set", lambda: True)
    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", urlopen)
    features = _features()
    assert features["llm"]["to_fix"] == features["llm-images"]["to_fix"] == [optional.CHOOSE_PROVIDER]
    # The command line cannot see Settings: it may be done there already.
    doctor = {f["feature"]: f for f in optional.report(settings_known=False)}
    for name in ("llm", "llm-images", "youtube-frames"):
        assert optional.CHOOSE_PROVIDER in doctor[name]["to_fix"]
    assert doctor["llm"]["ready"] is True
    # A server that fails is not hidden by the key.
    monkeypatch.setattr(llm_service, "model_problem", lambda kind: (optional.CHECK_SERVER, ""))
    doctor = {f["feature"]: f for f in optional.report(settings_known=False)}
    assert doctor["llm"]["to_fix"] == [optional.CHECK_SERVER]


def test_unreadable_library_is_explained_and_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql://localhost/db")
    monkeypatch.setattr(optional, "is_installed", lambda extra: extra != "library")
    assert _features()["library"]["to_fix"] == [
        optional.install_command("library"), optional.RESUME_CLEANUP]
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(library_service, "is_readable", lambda: False)
    assert _features()["library"]["to_fix"] == [optional.START_DATABASE, optional.RESUME_CLEANUP]
    monkeypatch.setattr(library_service, "is_readable", lambda: True)
    assert _features()["library"]["ready"] is True


@pytest.mark.parametrize("method, url", [
    ("get", "/api/library"), ("get", "/api/library/1"), ("delete", "/api/library/1"), ("get", "/api/songs"),
])
def test_library_without_its_part_names_the_command(no_extras, method, url):
    r = client.request(method, url)
    assert r.status_code == 501
    assert "--extra library" in r.json()["detail"]


def test_library_that_cannot_be_read_is_not_an_empty_library(monkeypatch):
    def unreadable():
        raise ConnectionError("database is down")

    monkeypatch.setattr(library, "require", lambda extra: None)
    monkeypatch.setattr(database, "DATABASE_URL", "postgresql://localhost/db")
    monkeypatch.setattr(database, "get_connection", unreadable)
    assert client.get("/api/library").status_code == 503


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


def test_server_only_listens_on_this_computer_by_default(monkeypatch):
    monkeypatch.delenv("BACKEND_HOST", raising=False)
    assert _fresh_settings().BACKEND_HOST == "127.0.0.1"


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


@pytest.mark.parametrize("url", [
    "/%5C%5Cother-computer%5Cshare%5Cx", "//other-computer/share/x", "/%2F%2Fother-computer/share/x",
])
def test_page_requests_never_reach_for_another_computer(tmp_path, monkeypatch, url):
    (tmp_path / "index.html").write_text("<p>app</p>")
    monkeypatch.setattr(main, "_DIST_DIR", tmp_path.resolve())
    touched = []
    for module, name in ((os.path, "realpath"), (os, "stat")):
        real = getattr(module, name)
        monkeypatch.setattr(
            module, name, lambda p, *a, _real=real, **k: touched.append(str(p)) or _real(p, *a, **k))
    assert client.get(f"http://testserver{url}").text == "<p>app</p>"
    assert touched and not [p for p in touched if "other-computer" in p]


def test_page_addresses_do_not_hide_the_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<p>app</p>")
    monkeypatch.setattr(main, "_DIST_DIR", tmp_path.resolve())
    assert client.post("/api/unknown").status_code == 404
    assert client.get("/api/backgrounds/").json() == client.get("/api/backgrounds").json()
    assert client.get("/api/ppt/download/missing.pptx").json() == {"detail": "File not found"}


def test_an_updated_page_is_used_at_once(tmp_path, monkeypatch):
    dist = tmp_path.resolve()
    (dist / "assets").mkdir()
    (dist / "assets" / "old.js").write_text("old")
    (dist / "index.html").write_text("old page")
    monkeypatch.setattr(main, "_DIST_DIR", dist)
    scans = []
    real = Path.rglob
    monkeypatch.setattr(Path, "rglob", lambda self, *a, **k: scans.append(self) or real(self, *a, **k))
    for _ in range(3):
        page = client.get("/slides")
        assert (page.text, page.headers["cache-control"]) == ("old page", "no-cache")
    assert client.get("/assets/old.js").text == "old"
    assert scans.count(dist) == 1  # not for every request

    (dist / "assets" / "old.js").unlink()
    (dist / "assets" / "new.js").write_text("new")
    (dist / "index.html").write_text("new page")
    os.utime(dist / "index.html", (1, 1))
    assert client.get("/").text == "new page"
    assert client.get("/assets/new.js").text == "new"
    assert client.get("/assets/old.js").status_code == 404


def _fresh_settings():
    return runpy.run_path(str(Path(optional.__file__).with_name("config.py")))["settings"]


@pytest.mark.parametrize("value, text, vision", [(None, "ollama", "ollama"), ("", "", ""), ("OpenAI", "openai", "openai")])
def test_empty_provider_switches_ai_off(monkeypatch, value, text, vision):
    for name in ("LLM_TEXT_PROVIDER", "LLM_VISION_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
        if value is not None:
            monkeypatch.setenv(name, value)
    fresh = _fresh_settings()
    assert (fresh.LLM_TEXT_PROVIDER, fresh.LLM_VISION_PROVIDER) == (text, vision)


@pytest.mark.parametrize("url, kwargs", [
    ("/api/lyrics/translate", {"json": {"text": "Amazing grace", "target": "zh-hans"}}),
    ("/api/ocr/extract", {"files": {"file": ("a.png", b"x", "image/png")}}),
    ("/api/ocr/extract", {"files": {"file": ("a.pdf", b"x", "application/pdf")}}),
])
@pytest.mark.parametrize("provider", ["ollama", "gemini"])
def test_ai_features_without_their_part_name_the_command(monkeypatch, url, kwargs, provider):
    """With the settings of a new install: Ollama and its models are missing too."""
    monkeypatch.setattr(optional, "is_installed", lambda extra: extra != "llm")
    monkeypatch.setattr(ocr_service, "_pdf_to_images", lambda pdf, folder: [Path(__file__)])
    for name in ("OLLAMA_TEXT_MODEL", "OLLAMA_VISION_MODEL", "LLM_TEXT_MODEL", "LLM_VISION_MODEL"):
        monkeypatch.setattr(settings, name, "")

    def not_running(*_args, **_kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(llm_service, "_installed_cache", None)
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", not_running)
    r = client.post(url, headers={"X-LLM-Text-Provider": provider, "X-LLM-Vision-Provider": provider}, **kwargs)
    assert r.status_code == 501, r.text
    assert "--extra llm" in r.json()["detail"]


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


def _old_files(root: Path, *names: str) -> dict[str, Path]:
    files = {name: root / name for name in names}
    for file in files.values():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("{}")
    for path in root.rglob("*"):
        os.utime(path, (0, 0))
    return files


@pytest.fixture
def app_folders(tmp_path, monkeypatch):
    for name, folder in (
        ("OUTPUT_DIR", "output"), ("UPLOADS_DIR", "uploads"), ("VIDEO_WORK_DIR", "uploads/video_jobs"),
        ("EXTRACTED_BG_DIR", "uploads/extracted_bgs"),
    ):
        monkeypatch.setattr(settings, name, tmp_path / folder)
    monkeypatch.setattr(videos, "ANALYSIS_ROOT", tmp_path / "uploads/video_jobs/analyses")
    return tmp_path


def test_restart_keeps_the_pictures_of_a_video_draft(app_folders):
    pictures = ("uploads/extracted_bgs/s1/slide_001.jpg", "uploads/sheet/s2/crop_00.png")
    files = _old_files(app_folders, "uploads/video_jobs/analyses/a1/.draft.json",
                       "uploads/yt_1/slide_001.jpg", *pictures)
    with TestClient(app):
        assert all(files[name].is_file() for name in pictures)
        assert not files["uploads/yt_1/slide_001.jpg"].exists()  # very old

    # Without a draft nothing needs them any more.
    shutil.rmtree(app_folders / "uploads/video_jobs/analyses/a1")
    _old_files(app_folders, *pictures)
    with TestClient(app):
        assert not any(files[name].exists() for name in pictures)


def test_restart_keeps_the_pictures_an_open_page_may_use(app_folders):
    """Only the browser knows about a deck that is not finished yet."""
    pictures = ("uploads/extracted_bgs/s1/slide_001.jpg", "uploads/sheet/s2/crop_00.png",
                "uploads/yt_1/slide_001.jpg")
    files = _old_files(app_folders, "output/deck.pptx", *pictures)
    for days, kept in ((6, True), (8, False)):
        for path in app_folders.rglob("*"):
            os.utime(path, (time.time() - days * 86400,) * 2)
        with TestClient(app):
            assert [files[name].exists() for name in pictures] == [kept] * 3
            assert not files["output/deck.pptx"].exists()


def test_restart_removes_what_an_interrupted_task_left(app_folders):
    working = ("uploads/yt_1/video.mp4", "uploads/yt_1/video.f137.mp4.part", "uploads/yt_1/frames/frame_0001.jpg",
               "uploads/ocr_1.pdf", "uploads/extract_1.pptx", "uploads/extract_ocr_1.png",
               "uploads/extract_convert_1/a.pptx")
    pictures = ("uploads/yt_1/slide_001.jpg", "uploads/yt_1/bg_001.jpg", "uploads/sheet/s2/crop_00.png",
                "uploads/sheet/s2/upload.pdf", "uploads/extracted_bgs/s1/slide_001.jpg")
    files = _old_files(app_folders, *working, *pictures)
    for hours, kept in ((0.5, True), (2, False)):
        for path in app_folders.rglob("*"):
            os.utime(path, (time.time() - hours * 3600,) * 2)
        with TestClient(app):
            assert [files[name].exists() for name in working] == [kept] * len(working)
            assert all(files[name].exists() for name in pictures)


def test_restart_keeps_what_a_saved_song_needs(app_folders, monkeypatch):
    rows = [
        {"filename": "song.mp4", "analysis_id": "a1", "input_snapshot": {
            "extractedBgs": [{"filename": "s1/slide_001.jpg"}], "sheetSession": "s2"}},
        {"filename": "deck.pptx", "analysis_id": None, "input_snapshot": json.dumps({"workDir": "yt_1"})},
        {"filename": "older.pptx", "analysis_id": None, "input_snapshot": None},
        # Not written by the pages, but one such entry must not stop the cleanup.
        {"filename": None, "analysis_id": None, "input_snapshot": {"extractedBgs": 3}},
        {"filename": None, "analysis_id": None, "input_snapshot": {"extractedBgs": ["a.jpg", None]}},
    ]

    @contextmanager
    def fake_db():
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchall=lambda: rows))

    monkeypatch.setattr(library_service, "_db_available", lambda: True)
    monkeypatch.setattr(database, "get_db", fake_db)
    needed = ("output/song.mp4", "output/song.srt", "output/deck.pptx",
              "uploads/extracted_bgs/s1/slide_001.jpg", "uploads/sheet/s2/crop_00.png",
              "uploads/yt_1/slide_001.jpg", "uploads/video_jobs/analyses/a1/plan.json")
    unused = ("output/other.mp4", "output/other.srt", "uploads/extracted_bgs/s9/slide_001.jpg",
              "uploads/sheet/s9/crop_00.png", "uploads/yt_9/slide_001.jpg")
    files = _old_files(app_folders, *needed, *unused)
    with TestClient(app):
        assert [name for name in needed if not files[name].exists()] == []
        assert [name for name in unused if files[name].exists()] == []
    # Clearing the page must not take them away either.
    monkeypatch.setattr(sheet, "SHEET_ROOT", app_folders / "uploads" / "sheet")
    client.delete("/api/sheet/s2")
    assert files["uploads/sheet/s2/crop_00.png"].is_file()


def test_video_and_subtitles_always_share_a_name(tmp_path):
    (tmp_path / "song.srt").write_text("subtitles of another video")
    video, srt = video_service._unique_output_paths(tmp_path, "song")
    assert (video.name, srt.name) == ("song_2.mp4", "song_2.srt")


def test_every_step_that_is_not_a_command_is_translated():
    text = (settings.FRONTEND_DIR / "src/hooks/useLanguage.ts").read_text(encoding="utf-8")
    for step in (optional.INSTALL_NODE, optional.INSTALL_FFMPEG, optional.INSTALL_POPPLER,
                 optional.CHOOSE_AI, optional.CHOOSE_PROVIDER, optional.CHECK_SERVER, optional.ADD_KEY, optional.CHOOSE_MODEL, optional.SET_DATABASE, optional.START_DATABASE,
                 optional.RESUME_CLEANUP):
        assert text.count(f"'{step}':") == 2


@pytest.mark.parametrize("platform, command", [
    ("win32", "npm.cmd ci --prefix remotion"),  # PowerShell blocks plain "npm"
    ("darwin", "npm ci --prefix remotion"),
])
def test_npm_command_works_in_the_users_terminal(monkeypatch, platform, command):
    monkeypatch.setattr(optional.sys, "platform", platform)
    assert optional.npm_ci_command("remotion") == command


@pytest.mark.parametrize("printed, version, enough", [
    ("v22.11.0", (22, 11), False), ("v22.12.0", (22, 12), True), ("v24.1.0", (24, 1), True),
])
def test_node_must_be_new_enough_to_build_the_pages(monkeypatch, printed, version, enough):
    monkeypatch.setattr(optional.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=printed))
    optional.node_version.cache_clear()
    try:
        assert optional.node_version() == version
        assert (version >= optional.MIN_NODE) is enough
    finally:
        optional.node_version.cache_clear()


def test_old_node_is_explained_before_the_build(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional, "node_version", lambda: (22, 5))
    with pytest.raises(RuntimeError, match="22.12"):
        cli._build_pages(tmp_path / "frontend")


@pytest.mark.parametrize("url, extra", [
    ("postgresql://localhost/db", {"connect_timeout": 5}),
    ("postgresql://localhost/db?connect_timeout=30", {}),  # the user's own limit stays
])
def test_a_database_that_is_switched_off_does_not_hold_up_the_pages(monkeypatch, url, extra):
    from app import database

    asked = []
    rows = SimpleNamespace(dict_row=None)
    monkeypatch.setitem(sys.modules, "psycopg", SimpleNamespace(
        connect=lambda url, row_factory, **options: asked.append(options), rows=rows))
    monkeypatch.setitem(sys.modules, "psycopg.rows", rows)
    monkeypatch.setattr(database, "require", lambda extra: None)
    monkeypatch.setattr(database, "DATABASE_URL", url)
    database.get_connection()
    assert asked == [extra]


@pytest.mark.parametrize("machine, macos, version, goes_back", [
    ("x86_64", "15.5", (3, 14), True),
    ("arm64", "13.7", (3, 14), True),
    ("x86_64", "15.5", (3, 13), False),
    ("arm64", "14.0", (3, 14), False),
])
def test_harder_scans_on_an_older_mac_go_back_to_python_3_13(monkeypatch, machine, macos, version, goes_back):
    monkeypatch.setattr(optional, "sys", SimpleNamespace(platform="darwin", version_info=version))
    monkeypatch.setattr(optional.platform, "machine", lambda: machine)
    monkeypatch.setattr(optional, "is_installed", lambda extra: extra == "video")
    monkeypatch.setattr(optional.platform, "mac_ver", lambda: (macos, ("", "", ""), machine))
    assert optional.install_command("sheet-omr") == (
        "uv python pin --project backend 3.13 && "
        "uv sync --project backend --inexact --extra video --extra sheet-omr" if goes_back
        else "uv sync --project backend --inexact --extra sheet-omr")
    assert optional.install_command("sheet") == "uv sync --project backend --inexact --extra sheet"


def test_installed_opencv_lets_oemer_find_staves():
    """With opencv 5 it finds none and the app only sees "no staves"."""
    bbox = pytest.importorskip("oemer.bbox")
    np = pytest.importorskip("numpy")
    page = np.zeros((100, 400))
    page[50, 20:380] = 1
    assert bbox.find_lines(page)


def test_too_old_python_says_what_to_do(monkeypatch):
    monkeypatch.setattr(sys, "version_info", (3, 12, 1))
    with pytest.raises(SystemExit, match="needs Python 3.13 or 3.14, but this is Python 3.12"):
        runpy.run_path(str(Path(optional.__file__).with_name("__init__.py")))
