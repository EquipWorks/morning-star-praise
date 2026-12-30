# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import json
import socket

import pytest
from docx import Document
from pptx import Presentation

from app import cli
from app.services import deck_service

ZH = "奇异恩典，何等甘甜\n我罪已得赦免\n\n前我失丧，今被寻回\n瞎眼今得看见\n"
EN = "Amazing grace, how sweet the sound\nThat saved a wretch like me\n\nI once was lost, but now am found\nWas blind, but now I see\n"


def run(capsys, *argv: str) -> tuple[int, dict]:
    code = cli.main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def slide_texts(path) -> list[str]:
    return [
        "\n".join(s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text)
        for slide in Presentation(str(path)).slides
    ]


def test_bilingual_text_files_become_an_editable_pptx(tmp_path, capsys):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    (tmp_path / "en.txt").write_text(EN, encoding="utf-8")
    out = tmp_path / "deck.pptx"

    code, result = run(
        capsys, "slides", str(tmp_path / "zh.txt"), "--translation", str(tmp_path / "en.txt"),
        "--title", "奇异恩典", "--title-en", "Amazing Grace", "-o", str(out),
    )

    assert code == 0
    assert result["output"] == str(out)
    texts = slide_texts(out)
    assert len(texts) == 3  # title + 2 verses
    assert "奇异恩典" in texts[0] and "Amazing Grace" in texts[0]
    assert "我罪已得赦免\nThat saved a wretch like me" in texts[1]


def test_existing_file_is_kept_unless_forced(tmp_path, capsys):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    out = tmp_path / "deck.pptx"
    out.write_bytes(b"mine")
    args = ("slides", str(tmp_path / "zh.txt"), "-o", str(out))

    code, result = run(capsys, *args)
    assert (code, result["ok"], out.read_bytes()) == (cli.EXIT_BAD_INPUT, False, b"mine")

    code, _ = run(capsys, *args, "--force")
    assert code == 0
    assert out.read_bytes() != b"mine"


def test_uncertain_word_file_needs_a_person(tmp_path, capsys):
    doc = Document()
    for line in ("只有中文的一行", "没有英文也没有编号"):
        doc.add_paragraph(line)
    source = tmp_path / "lyrics.docx"
    doc.save(str(source))

    code, result = run(capsys, "slides", str(source), "--dry-run")
    assert code == cli.EXIT_NEEDS_REVIEW
    assert result["needs_review"] is True


@pytest.mark.parametrize("argv", [
    ("slides", "missing.txt"),
    ("slides", "missing.docx"),
])
def test_bad_input_is_reported_as_json(argv, capsys):
    code, result = run(capsys, *argv)
    assert code == cli.EXIT_BAD_INPUT
    assert result["ok"] is False and result["error"]


def test_unknown_background_is_rejected():
    with pytest.raises(deck_service.DeckError, match="Unknown background"):
        deck_service.background_ids(("../../secret.jpg",))


def test_default_backgrounds_are_still_images():
    from app.services.background_service import list_default_backgrounds

    kinds = {bg.id: bg.media_type for bg in list_default_backgrounds()}
    assert {kinds[i] for i in deck_service.background_ids(())} == {"image"}


def test_wrong_arguments_are_json_too(capsys):
    code, result = run(capsys, "slides", "x.txt", "--max-lines", "99")
    assert code == cli.EXIT_BAD_INPUT
    assert "--max-lines" in result["error"]


def test_output_may_be_a_folder(tmp_path, capsys):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    code, result = run(capsys, "slides", str(tmp_path / "zh.txt"), "-o", str(tmp_path))
    assert code == 0
    assert result["output"] == str(tmp_path / "zh.pptx")
    assert len(slide_texts(result["output"])) == 3


def test_text_in_another_encoding_is_explained(tmp_path, capsys):
    (tmp_path / "gbk.txt").write_bytes(ZH.encode("gbk"))
    code, result = run(capsys, "slides", str(tmp_path / "gbk.txt"))
    assert code == cli.EXIT_BAD_INPUT
    assert "UTF-8" in result["error"]


def test_busy_port_is_not_mistaken_for_a_review(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_build_pages", lambda folder: None)
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        code = cli.main(["serve", "--no-open", "--port", str(other.getsockname()[1])])
    assert code == cli.EXIT_BAD_INPUT
    assert "already be running" in capsys.readouterr().err
