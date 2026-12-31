# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Each verse of a score gets the picture of the page it came from."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app
from app.routers import sheet
from app.services import sheet_music_service

pytest.importorskip("cv2")
client = TestClient(app)


def _page(path, staves: int):
    """A page with ``staves`` rows of five lines."""
    image = Image.new("RGB", (1000, 1400), "white")
    draw = ImageDraw.Draw(image)
    for row in range(staves):
        for line in range(5):
            y = 150 + row * 300 + line * 12
            draw.line([(60, y), (940, y)], fill="black", width=2)
    image.save(path)
    return path


def _staff_systems(url: str) -> int:
    """The staff systems (rows of five lines) visible in a crop."""
    answer = client.get(url)
    assert answer.status_code == 200, answer.text
    with Image.open(io.BytesIO(answer.content)) as image:
        gray = image.convert("L")
        width, height = gray.size
        pixels = gray.load()
        dark = [y for y in range(height)
                if sum(1 for x in range(width) if pixels[x, y] < 128) > width // 2]
    systems = 0
    previous = -100
    for y in dark:
        if y - previous > 50:  # the whitespace between two systems is page-sized
            systems += 1
        previous = y
    return systems


@pytest.fixture
def score(tmp_path, monkeypatch):
    """A PDF with three staves, a page without music, and two staves."""
    folder = tmp_path / "s1"
    folder.mkdir()
    (folder / "upload.pdf").write_bytes(b"%PDF")
    pages = [_page(folder / f"page{i}.png", staves) for i, staves in enumerate((3, 0, 2))]
    monkeypatch.setattr(sheet, "SHEET_ROOT", tmp_path)
    monkeypatch.setattr(sheet_music_service, "prepare_pages", lambda upload: pages)
    monkeypatch.setattr(sheet_music_service, "_OMR_CACHE", {})
    return pages


def _analyze(**data):
    answer = client.post("/api/sheet/analyze", data={"session_id": "s1", "mode": "crop", **data})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_every_staff_system_names_its_page(score):
    answer = _analyze()
    assert [crop["page"] for crop in answer["crops"]] == [1, 1, 1, 3, 3]
    assert (answer["pages"], answer["system_count"]) == (3, 5)


def test_slides_get_pictures_from_their_own_page(score):
    crops = _analyze(slide_pages="1,1,2,3,3,3")["crops"]
    assert [crop and crop["page"] for crop in crops] == [1, 1, None, 3, 3, 3]
    assert client.post("/api/sheet/analyze", data={"session_id": "s1", "slide_pages": "1,x"}).status_code == 400


def test_a_page_that_cannot_be_drawn_keeps_its_own_picture(score, monkeypatch, tmp_path):
    drawn = [(0, _page(tmp_path / "clean1.png", 2)), (0, _page(tmp_path / "clean2.png", 1))]
    monkeypatch.setattr(sheet_music_service, "render_clean_pages", lambda pages, work: drawn)
    assert [crop["page"] for crop in _analyze(mode="rebuild")["crops"]] == [1, 1, 1, 3, 3]

    found = sheet_music_service.analyze(tmp_path / "s1" / "upload.pdf", mode="rebuild")
    assert [found.pages[r.page] for r in found.regions] == [drawn[0][1]] * 2 + [drawn[1][1]] + [score[2]] * 2
    clean, original = found.regions[1], found.regions[4]
    # Printed lyrics stay under the staff of the original only.
    assert original.y_bottom - original.y_top > clean.y_bottom - clean.y_top


def test_a_page_drawn_as_two_pictures_gives_all_its_staves(score, monkeypatch, tmp_path):
    """One uploaded page that Verovio draws as two PNGs: the slide for that
    page shows every staff system, not only the first picture's."""
    drawn = [(0, _page(tmp_path / "clean1.png", 2)), (0, _page(tmp_path / "clean2.png", 1))]
    monkeypatch.setattr(sheet_music_service, "render_clean_pages", lambda pages, work: drawn)
    crops = _analyze(mode="rebuild", slide_pages="1")["crops"]
    assert len(crops) == 1
    assert crops[0]["page"] == 1
    assert _staff_systems(crops[0]["url"]) == 3


def test_a_chunk_straddling_two_pictures_keeps_both(score, monkeypatch, tmp_path):
    """The count fallback: a chunk whose staves span two rendered pictures of
    one page shows all of them, and still gives exactly one crop per chunk."""
    drawn = [(0, _page(tmp_path / "clean1.png", 2)), (0, _page(tmp_path / "clean2.png", 1))]
    monkeypatch.setattr(sheet_music_service, "render_clean_pages", lambda pages, work: drawn)
    crops = _analyze(mode="rebuild", num_chunks=2)["crops"]
    assert len(crops) == 2
    assert _staff_systems(crops[0]["url"]) == 3
    assert _staff_systems(crops[1]["url"]) == 2
