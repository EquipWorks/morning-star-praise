# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Only this app's own files can be named in a request."""
import os

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import paths
from app.config import settings
from app.main import app
from app.routers import ppt, videos

client = TestClient(app)
NOT_PLAIN_NAMES = [
    "", ".", "..", ".env", "../other.jpg", "a/../../other.jpg", "..\\other.jpg",
    "C:other.jpg", "C:\\other.jpg", "/other.jpg", "\\\\computer\\share\\x.jpg", "x.jpg:y", "x\0.jpg",
]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Every folder requests can name, with a neighbour they must not reach."""
    for name, sub in (("BACKGROUNDS_DIR", "bg"), ("OUTPUT_DIR", "out"), ("UPLOADS_DIR", "uploads"),
                      ("EXTRACTED_BG_DIR", "uploads/extracted_bgs")):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(settings, name, tmp_path / sub)
    (tmp_path / "other.jpg").write_bytes(b"private")
    return tmp_path


@pytest.fixture
def touched(monkeypatch):
    """Paths that were looked up on disk."""
    seen = []
    for module, name in ((os.path, "realpath"), (os, "stat")):
        real = getattr(module, name)
        monkeypatch.setattr(
            module, name, lambda p, *a, _real=real, **k: seen.append(str(p)) or _real(p, *a, **k))
    return seen


@pytest.mark.parametrize("name", NOT_PLAIN_NAMES)
def test_a_name_is_checked_before_the_disk_is_touched(folder, touched, name):
    assert paths.file_inside(folder / "bg", name) is None
    assert paths.file_inside(folder / "bg", "sub", name) is None
    assert touched == []


def test_existing_files_are_found(folder):
    file = folder / "bg" / "晨光 1.jpg"
    file.write_bytes(b"x")
    assert paths.file_inside(folder / "bg", file.name) == file.resolve()
    assert paths.file_inside(folder / "bg", "missing.jpg") is None
    assert paths.file_inside(folder, "bg") is None  # a folder is not a file


@pytest.mark.parametrize("name", [n for n in NOT_PLAIN_NAMES if n])
def test_slides_only_use_backgrounds_and_frames_of_this_app(folder, touched, name):
    assert ppt._resolve_bg_url(f"/static/backgrounds/{name}") is None
    assert ppt._resolve_bg_url(f"/api/youtube/frame/yt_1/{name}") is None
    assert ppt._resolve_bg_url(f"/api/youtube/frame/{name}/x.jpg") is None
    assert not [p for p in touched if "other" in p or "computer" in p]


def test_slides_do_not_use_other_kinds_of_files(folder):
    (folder / "bg" / "metadata.json").write_text("{}")
    (folder / "uploads" / "sheet").mkdir()
    (folder / "uploads" / "sheet" / "x.jpg").write_bytes(b"x")
    assert ppt._resolve_bg_url("/static/backgrounds/metadata.json") is None
    assert ppt._resolve_bg_url("/api/youtube/frame/sheet/x.jpg") is None


def test_own_background_and_frame_are_used(folder):
    (folder / "uploads" / "yt_1").mkdir()
    for file in (folder / "bg" / "sky.jpg", folder / "uploads" / "yt_1" / "bg_001.jpg"):
        Image.new("RGB", (16, 9)).save(file)
    assert ppt._resolve_bg_url("/static/backgrounds/sky.jpg").name == "sky.jpg"
    assert ppt._resolve_bg_url("/api/youtube/frame/yt_1/bg_001.jpg").name == "bg_001.jpg"
    assert client.get("/api/youtube/frame/yt_1/bg_001.jpg").status_code == 200


@pytest.mark.parametrize("name", [n for n in NOT_PLAIN_NAMES if n])
def test_videos_only_use_uploaded_pictures(folder, touched, name):
    assert videos._resolve_extracted_bg_paths([f"abc/{name}", name]) == []
    assert videos._resolve_sheet_crop_paths("abc", [name]) == []
    assert videos._resolve_sheet_crop_paths(name, ["crop_00.png"]) == []
    assert not [p for p in touched if "other" in p or "computer" in p]


@pytest.mark.parametrize("url", [
    "/api/ppt/download/{}", "/api/videos/download/{}", "/api/youtube/frame/yt_1/{}",
    "/api/youtube/frame/{}/x.jpg", "/api/sheet/preview/abc/{}",
])
@pytest.mark.parametrize("name", ["%5C%5Ccomputer%5Cshare%5Cx", "C%3Aother.jpg", "..%5Cother.jpg"])
def test_downloads_only_serve_files_of_this_app(folder, touched, url, name):
    assert client.get(url.format(name)).status_code == 404
    assert not [p for p in touched if "other" in p or "computer" in p]


@pytest.mark.parametrize("folder_url", ["/static/backgrounds", "/static/extracted-bgs"])
@pytest.mark.parametrize("name", ["%5C%5Ccomputer%5Cshare%5Cx", "%2F%2Fcomputer/share/x"])
def test_static_folders_never_reach_for_another_computer(touched, folder_url, name):
    assert client.get(f"{folder_url}/{name}").status_code == 404
    assert not [p for p in touched if p.startswith(("\\\\computer", "//computer"))]


def test_only_some_slides_may_have_their_own_background(monkeypatch):
    made = []
    monkeypatch.setattr(ppt, "generate_pptx", lambda **k: made.append(k["background_paths"]) or "x.pptx")
    name = next(p.name for p in settings.BACKGROUNDS_DIR.iterdir() if p.suffix == ".jpg")
    slides = [{"text": "a", "background_url": f"/static/backgrounds/{name}"}, {"text": "b"}]
    r = TestClient(app).post("/api/ppt/generate", json={"title": "t", "slides": slides})
    assert r.status_code == 200
    assert [p and p.name for p in made[0]] == [name, name, None]


def test_a_second_analysis_keeps_the_pictures_of_the_first(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from app.routers import sheet

    monkeypatch.setattr(sheet, "SHEET_ROOT", tmp_path)
    (tmp_path / "s1").mkdir()
    (tmp_path / "s1" / "upload.png").write_bytes(b"x")
    region = SimpleNamespace(page=0, y_top=0, y_bottom=1, x_left=0, x_right=1)
    monkeypatch.setattr(sheet.sheet_music_service, "analyze", lambda src, n, **k: sheet.sheet_music_service.SheetCrops(["p"], [0], [region], 1))
    monkeypatch.setattr(sheet.sheet_music_service, "crop_region", lambda page, r, out: out.write_bytes(b"x"))
    api = TestClient(app)
    crops = [api.post("/api/sheet/analyze", data={"session_id": "s1", "num_chunks": 1, "mode": mode})
             .json()["crops"][0] for mode in ("crop", "rebuild")]
    assert crops[0]["filename"] != crops[1]["filename"]
    assert all(api.get(c["url"]).status_code == 200 for c in crops)


def test_library_knows_the_page_and_the_subtitles(folder, monkeypatch):
    from app.routers import library

    kept = []
    monkeypatch.setattr(ppt, "generate_pptx", lambda **k: "x.pptx")
    monkeypatch.setattr(ppt.library_service, "record_item", lambda **k: kept.append(k))
    client.post("/api/ppt/generate", json={
        "title": "t", "slides": [{"text": "a"}], "source_page": "ocr", "input_snapshot": {"title": "t"}})
    assert (kept[0]["source_page"], kept[0]["input_snapshot"]) == ("ocr", {"title": "t"})

    (folder / "out" / "song.mp4").write_bytes(b"x")
    monkeypatch.setattr(library, "require", lambda extra: None)
    monkeypatch.setattr(library.library_service, "get_item",
                        lambda item_id: {"item_type": "video", "filename": "song.mp4"})
    assert client.get("/api/library/1").json()["srt_filename"] is None
    (folder / "out" / "song.srt").write_bytes(b"x")
    assert client.get("/api/library/1").json()["srt_filename"] == "song.srt"
