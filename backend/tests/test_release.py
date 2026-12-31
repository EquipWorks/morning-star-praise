# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The release package: built pages, version numbers and the Mac service."""
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from app import cli, optional
from app.config import settings
from app.main import app

ROOT = settings.FRONTEND_DIR.parent


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A small project whose "build" only writes index.html."""
    frontend = tmp_path / "frontend"
    for file in ("src/App.tsx", "public/logo.svg", "index.html", "vite.config.ts", "package-lock.json"):
        (frontend / file).parent.mkdir(parents=True, exist_ok=True)
        (frontend / file).write_text(file)
    (tmp_path / "remotion" / "src").mkdir(parents=True)
    (tmp_path / "remotion" / "src" / "WorshipVideo.tsx").write_text("video")
    builds = []

    def bundle(command, cwd, check):
        shutil.rmtree(cwd / "dist", ignore_errors=True)  # as Vite does
        (cwd / "dist").mkdir()
        (cwd / "dist" / "index.html").write_text("built")
        builds.append(command)

    monkeypatch.setattr(cli.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional, "node_version", lambda: (22, 12))
    monkeypatch.setattr(optional, "npm_packages_current", lambda folder: True)
    monkeypatch.setattr(cli.subprocess, "run", bundle)
    cli._build_pages(frontend)
    assert len(builds) == 1
    return frontend, builds


def test_unzipped_pages_are_not_built_again(project, monkeypatch):
    """Unzipping can give the source files a later time than the pages."""
    frontend, builds = project
    os.utime(frontend / "dist" / "index.html", (1, 1))
    monkeypatch.setattr(optional, "node_version", lambda: (0, 0))
    cli._build_pages(frontend)
    # Left over from the version that was in this folder before, and a Mac's own file.
    (frontend / "src" / "OldPage.tsx").write_text("old")
    (frontend / "src" / ".DS_Store").write_text("x")
    cli._build_pages(frontend)
    assert len(builds) == 1


@pytest.mark.parametrize("changed", [
    "frontend/src/App.tsx", "frontend/public/logo.svg", "frontend/vite.config.ts", "remotion/src/WorshipVideo.tsx"])
def test_changed_source_is_built_whatever_its_time(project, changed):
    frontend, builds = project
    file = frontend.parent / changed
    file.write_text("changed")
    os.utime(file, (1, 1))
    cli._build_pages(frontend)
    assert len(builds) == 2
    cli._build_pages(frontend)
    assert len(builds) == 2


def test_removed_source_is_built(project):
    frontend, builds = project
    (frontend / "public" / "logo.svg").unlink()
    cli._build_pages(frontend)
    assert len(builds) == 2


def test_pages_built_with_npm_are_judged_by_time(project):
    frontend, builds = project
    (frontend / "dist" / cli.BUILT_FROM).unlink()
    cli._build_pages(frontend)
    assert len(builds) == 1
    os.utime(frontend / "dist" / "index.html", (1, 1))
    cli._build_pages(frontend)
    assert len(builds) == 2


def test_every_version_number_is_the_same():
    backend = tomllib.loads((ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    lock = tomllib.loads((ROOT / "backend/uv.lock").read_text(encoding="utf-8"))["package"]
    found = {"uv.lock": next(p["version"] for p in lock if p["name"] == "morning-star-praise"),
             "api": app.version}
    for folder in ("frontend", "remotion"):
        found[folder] = json.loads((ROOT / folder / "package.json").read_text(encoding="utf-8"))["version"]
        npm_lock = json.loads((ROOT / folder / "package-lock.json").read_text(encoding="utf-8"))
        found[f"{folder} lock"] = npm_lock["version"]
        found[f"{folder} lock, inside"] = npm_lock["packages"][""]["version"]
    assert found == dict.fromkeys(found, backend)


@pytest.mark.skipif(sys.platform == "win32", reason="the service is for the Mac")
@pytest.mark.parametrize("works", [True, False])
def test_service_status_says_why_the_backend_does_not_start(tmp_path, works):
    script = tmp_path / "scripts" / "service.sh"
    script.parent.mkdir()
    shutil.copy(ROOT / "scripts/morning-star-service.sh", script)
    programs = {
        "backend/.venv/bin/python": "exit 0" if works else "echo 'needs Python 3.13' >&2; exit 1",
        "bin/launchctl": "exit 1", "bin/curl": "exit 1",
    }
    for name, body in programs.items():
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"#!/bin/sh\n{body}\n")
        file.chmod(0o755)
    answer = subprocess.run(["bash", str(script), "status"], capture_output=True, text=True, check=True,
                            env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}).stdout
    assert "Backend HTTP: unavailable" in answer
    assert ("needs Python 3.13" in answer and "uv sync --project backend" in answer) is not works


@pytest.mark.parametrize("script", ["generate_default_backgrounds.py", "fetch_landscape_backgrounds.py"])
def test_picture_scripts_explain_an_old_python_before_a_missing_package(script):
    """The check is the first thing the app package does, so nothing may be needed before it."""
    code = ("import runpy, sys; sys.version_info = (3, 12, 1); sys.modules.update(numpy=None, PIL=None); "
            f"runpy.run_path({str(ROOT / 'backend/scripts' / script)!r})")
    answer = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert "needs Python 3.13 or 3.14" in answer.stderr
