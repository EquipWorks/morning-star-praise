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
