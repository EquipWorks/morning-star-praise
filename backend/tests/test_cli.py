# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import io
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from docx import Document
from pptx import Presentation

from app import cli
from app.config import settings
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


def test_file_written_in_the_meantime_is_kept(tmp_path, capsys, monkeypatch):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    out = tmp_path / "deck.pptx"
    make = deck_service.save_deck

    def slowly(deck):
        out.write_bytes(b"from another program")
        return make(deck)

    monkeypatch.setattr(deck_service, "save_deck", slowly)
    code, result = run(capsys, "slides", str(tmp_path / "zh.txt"), "-o", str(out))
    assert code == cli.EXIT_BAD_INPUT
    assert "--force" in result["error"]
    assert out.read_bytes() == b"from another program"


def test_half_a_file_does_not_stay(tmp_path, capsys, monkeypatch):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    out = tmp_path / "deck.pptx"

    def disk_full(source, target):
        target.write(source.read(100))
        raise OSError("No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(cli.shutil, "copyfileobj", disk_full)
        code, _ = run(capsys, "slides", str(tmp_path / "zh.txt"), "-o", str(out))
    assert code == cli.EXIT_BAD_INPUT and not out.exists()
    assert run(capsys, "slides", str(tmp_path / "zh.txt"), "-o", str(out))[0] == 0


@pytest.mark.parametrize("english, warned", [(EN, False), (EN.split("\n\n")[0], True)])
def test_different_verse_counts_are_pointed_out(tmp_path, capsys, english, warned):
    (tmp_path / "zh.txt").write_text(ZH, encoding="utf-8")
    (tmp_path / "en.txt").write_text(english, encoding="utf-8")
    code, result = run(capsys, "slides", str(tmp_path / "zh.txt"), "--translation",
                       str(tmp_path / "en.txt"), "--dry-run")
    assert code == 0
    assert bool(result["warnings"]) is warned


@pytest.mark.parametrize("text, lost", [
    ("????,????\n??????\n", True), ("Amazing grace\n????\n", True),
    ("1. ????\n", True), ("1.??\n", True), ("1. ?\n", True), ("Amazing Grace ????\n", True), ("Jesus ?? me\n", True), ("?Lord?\n", True),
    ("Amazing????\n", True), ("(????)\n", True), ("1.????\n", True), ("Jesus???Lord\n", True),
    ("Amen\n?\n?\n", True), ("?\t?\n", True), ("What???\nWho??? Me?\n", False),
    ("Who is He? Why? \"Who?\" he said?!\nWhat child is this?\n", False),
    ("Were you there?\nWho is this?? The King\n", False), ("你在那里吗？\n??\n", False),
])
def test_chinese_lost_in_a_pipe_is_not_made_into_slides(monkeypatch, capsys, text, lost):
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(text))
    code, result = run(capsys, "slides", "-", "--dry-run")
    assert code == (cli.EXIT_BAD_INPUT if lost else 0)
    assert ("question marks" in result.get("error", "")) is lost


def test_a_mark_before_piped_text_does_not_hide_lost_chinese(monkeypatch, capsys):
    for text, code in ((b"????\n", cli.EXIT_BAD_INPUT), ("奇異恩典\n".encode(), 0)):
        monkeypatch.setattr(cli.sys, "stdin", io.TextIOWrapper(io.BytesIO(b"\xef\xbb\xbf" + text), encoding="cp1252"))
        assert run(capsys, "slides", "-", "--dry-run")[0] == code


@pytest.mark.parametrize("model, provider, warned", [
    ("secret-name", None, True), ("secret-name", "", True), ("secret-name", "gemini", False), ("", None, False)])
def test_doctor_points_out_a_model_without_its_provider(monkeypatch, capsys, model, provider, warned):
    from app import optional

    monkeypatch.setattr(optional, "report", lambda **_: [])
    monkeypatch.setattr(settings, "LLM_TEXT_MODEL", "")
    monkeypatch.setattr(settings, "LLM_VISION_MODEL", model)
    monkeypatch.delenv("LLM_VISION_PROVIDER", raising=False)
    if provider is not None:
        monkeypatch.setenv("LLM_VISION_PROVIDER", provider)
    _, result = run(capsys, "doctor")
    assert ["LLM_VISION_PROVIDER" in line for line in result["warnings"]] == [True] * warned
    assert cli.main(["doctor"]) == 0
    text = capsys.readouterr().out
    assert ("without LLM_VISION_PROVIDER" in text) is warned and "secret-name" not in text


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_serve_listens_where_the_settings_say(monkeypatch, host):
    import uvicorn

    started = []
    monkeypatch.setattr(cli, "_build_pages", lambda folder: None)
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.append(options["host"]))
    if host != "127.0.0.1":  # the default is not set here, so that it is checked
        monkeypatch.setattr(settings, "BACKEND_HOST", host)
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as probe:
        try:
            probe.bind((host, 0))
        except OSError:
            pytest.skip("this computer has no IPv6")
        port = probe.getsockname()[1]
    assert cli.main(["serve", "--no-open", "--port", str(port)]) == 0
    assert started == [host]


@pytest.mark.parametrize("port", ["eight", "70000", "0"])
def test_wrong_number_in_the_settings_is_json_too(port):
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "doctor", "--json"], capture_output=True, text=True,
        cwd=Path(cli.__file__).parents[1], env={**os.environ, "BACKEND_PORT": port},
    )
    assert result.returncode == cli.EXIT_BAD_INPUT
    assert "BACKEND_PORT" in json.loads(result.stdout)["error"]


@pytest.mark.parametrize("port", ["70000", "0", "-1", "http"])
def test_a_port_that_cannot_exist_is_explained(monkeypatch, capsys, port):
    monkeypatch.setattr(cli, "_build_pages", lambda folder: pytest.fail("must stop before this"))
    assert cli.main(["serve", f"--port={port}", "--no-open"]) == cli.EXIT_BAD_INPUT
    assert "between 1 and 65535" in capsys.readouterr().err
