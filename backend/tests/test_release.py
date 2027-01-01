# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The release package: built pages, version numbers and the Mac service."""
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import zipfile
from pathlib import Path

import pytest

from app import cli, optional
from app.config import settings
from app.main import app

ROOT = settings.FRONTEND_DIR.parent
NPM_PACKAGES_CURRENT = optional.npm_packages_current  # the "project" fixture replaces it


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A small project whose "build" only writes index.html."""
    frontend = tmp_path / "frontend"
    for file in ("src/App.tsx", "public/logo.svg", "index.html", "vite.config.ts", "package-lock.json"):
        (frontend / file).parent.mkdir(parents=True, exist_ok=True)
        (frontend / file).write_text(file)
    (tmp_path / "remotion" / "src").mkdir(parents=True)
    (tmp_path / "remotion" / "src" / "WorshipVideo.tsx").write_text("video")
    builds, limits = [], []

    def bundle(command, cwd, env=None, limit=None):
        limits.append(limit)
        pages = cwd / command[command.index("--outDir") + 1]
        assert pages != cwd / "dist"  # Vite empties its folder first
        shutil.rmtree(pages, ignore_errors=True)
        (pages / "assets").mkdir(parents=True)
        builds.append("without video" if env["MSP_NO_VIDEO"] else "whole")
        (pages / "assets" / f"{len(builds)}.js").write_text(builds[-1])
        (pages / "index.html").write_text(f"build {len(builds)}")

    monkeypatch.setattr(cli.shutil, "which", lambda name: name)
    monkeypatch.setattr(optional, "node_version", lambda: (22, 12))
    monkeypatch.setattr(optional, "npm_packages_current", lambda folder: True)
    monkeypatch.setattr(optional, "is_installed", lambda extra: True)
    monkeypatch.setattr(cli, "_run", bundle)
    cli._build_pages(frontend)
    assert len(builds) == 1
    assert limits == [None]  # a first build may take as long as it needs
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


@pytest.fixture
def unzipped(project):
    """The pages as the release ZIP has them, without the video part."""
    frontend, builds = project
    (frontend / "dist" / "index.html").unlink()
    cli._build_pages(frontend, video=False)
    assert builds.pop() == "without video"
    builds.clear()
    return frontend, builds


def _served(frontend):
    """What the app serves: every file but the list of sources."""
    dist = frontend / "dist"
    return {f.relative_to(dist).as_posix(): f.read_text() for f in dist.rglob("*")
            if f.is_file() and f.name != cli.BUILT_FROM}


@pytest.mark.parametrize("missing", ["Node.js", "the Python part", "Remotion"])
def test_someone_who_only_makes_slides_gets_no_video_part(unzipped, monkeypatch, capsys, missing):
    """Node.js may be here for something else. A build would need the internet
    and install Remotion packages that nobody asked for."""
    frontend, builds = unzipped
    before = _served(frontend)
    if missing == "Node.js":
        monkeypatch.setattr(optional, "node_version", lambda: (0, 0))
    elif missing == "the Python part":
        monkeypatch.setattr(optional, "is_installed", lambda extra: extra != "video")
    else:
        monkeypatch.setattr(optional, "npm_packages_current", lambda folder: folder.name != "remotion")
    monkeypatch.setattr(cli, "_run", lambda *a, **k: pytest.fail("nothing may be installed or built"))
    capsys.readouterr()
    cli._build_pages(frontend)
    assert (_served(frontend), builds) == (before, [])
    assert capsys.readouterr() == ("", "")  # not even tried


def test_the_video_part_is_added_once_it_is_installed(unzipped):
    frontend, builds = unzipped
    for _ in range(2):
        cli._build_pages(frontend)
        assert builds == ["whole"]
    assert _served(frontend) == {"index.html": "build 1", "assets/1.js": "whole"}  # and nothing old
    assert "_video" not in json.loads((frontend / "dist" / cli.BUILT_FROM).read_text(encoding="utf-8"))


@pytest.mark.parametrize("fails", ["no npm", "npm ci", "no answer", "halfway through the build", "no index.html", "copying"])
def test_the_app_starts_with_the_pages_it_has_if_the_video_part_cannot_be_added(
        unzipped, monkeypatch, capsys, fails):
    frontend, builds = unzipped
    before = _served(frontend)
    bundle = cli._run

    def broken(command, cwd, env=None, limit=None):
        assert 0 < limit <= cli.ADD_VIDEO_LIMIT
        if fails == "no answer":
            raise subprocess.TimeoutExpired(command, limit)
        if fails == "npm ci":
            assert command[1] == "ci"
            raise subprocess.CalledProcessError(1, command)
        bundle(command, cwd, env)
        if fails == "copying":
            return
        (cwd / cli.NEW_PAGES / "index.html").unlink()
        if fails == "halfway through the build":
            raise subprocess.CalledProcessError(1, command)

    def full_disk(source, target):
        target.write_text("half")
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(cli, "_run", broken)
        if fails == "no npm":
            patch.setattr(cli.shutil, "which", lambda name: None)
        if fails == "npm ci":
            patch.setattr(optional, "npm_packages_current", lambda folder: folder.name == "remotion")
        if fails == "copying":
            patch.setattr(cli.shutil, "copyfile", full_disk)
        cli._build_pages(frontend)
    warning = capsys.readouterr().err
    assert "Warning: the video preview could not be added" in warning
    # A computer that is too slow for the limit needs the command that has none.
    assert (optional.npm_ci_command("frontend") in warning) is (fails == "no answer")
    # Everything the old index.html names is there, unchanged.
    assert before.items() <= _served(frontend).items()

    builds.clear()
    cli._build_pages(frontend)  # the next start
    assert builds == ["whole"]
    assert _served(frontend) == {"index.html": "build 1", "assets/1.js": "whole"}


@pytest.fixture
def half_installed(monkeypatch):
    """Makes frontend/node_modules as npm can leave it: its list is there, vite
    is not. Returns the list and the npm commands that are run."""
    def make(frontend):
        for folder in (frontend, frontend.parent / "remotion"):
            (folder / "node_modules").mkdir(exist_ok=True)
            (folder / "package-lock.json").touch()
            (folder / "node_modules" / ".package-lock.json").write_text("list")
        vite, commands, build = frontend / "node_modules" / "vite", [], cli._run

        def npm(command, cwd, env=None, limit=None):
            commands.append(command[1])
            if command[1] == "ci":
                vite.write_text("vite")
                (cwd / "node_modules" / ".package-lock.json").write_text("list")
            elif vite.exists():
                build(command, cwd, env)
            else:
                raise subprocess.CalledProcessError(1, command)

        monkeypatch.setattr(optional, "npm_packages_current", NPM_PACKAGES_CURRENT)
        monkeypatch.setattr(cli, "_run", npm)
        return frontend / "node_modules" / ".package-lock.json", commands
    return make


def test_packages_that_cannot_build_the_video_part_are_installed_again(unzipped, half_installed):
    frontend, builds = unzipped
    _, commands = half_installed(frontend)
    cli._build_pages(frontend)
    assert (commands, builds) == (["run"], [])
    cli._build_pages(frontend)  # the next start
    assert (commands, builds) == (["run", "ci", "run"], ["whole"])


def test_packages_stay_when_only_the_time_ran_out(unzipped, half_installed, monkeypatch):
    """They may come from the command without a limit, which the warning names."""
    frontend, _ = unzipped
    packages, _ = half_installed(frontend)

    def slow(command, cwd, env=None, limit=None):
        raise subprocess.TimeoutExpired(command, limit)

    monkeypatch.setattr(cli, "_run", slow)
    cli._build_pages(frontend)
    assert packages.is_file()


def test_the_app_starts_when_the_list_of_packages_cannot_be_deleted(unzipped, half_installed, monkeypatch):
    frontend, builds = unzipped
    half_installed(frontend)
    asked = []

    def in_use(self, missing_ok=False):
        asked.append(self.name)
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "unlink", in_use)
    cli._build_pages(frontend)
    assert (asked, builds) == ([".package-lock.json"], [])


def test_packages_of_a_git_checkout_are_left_alone(project, half_installed):
    frontend, _ = project
    packages, _ = half_installed(frontend)
    (frontend / "src" / "App.tsx").write_text("changed")
    with pytest.raises(subprocess.CalledProcessError):
        cli._build_pages(frontend)
    assert packages.is_file()


def test_a_program_that_takes_too_long_is_stopped_with_all_it_started(tmp_path):
    """npm waits minutes for a server that never answers, in a program of its own."""
    alive = tmp_path / "alive"
    inner = f"import time\nfor _ in range(400):\n open({str(alive)!r}, 'a').write('x'); time.sleep(.05)"
    outer = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {inner!r}])"
    with pytest.raises(subprocess.TimeoutExpired):
        cli._run([sys.executable, "-c", outer], tmp_path, limit=8)
    size = alive.stat().st_size
    time.sleep(.5)
    assert alive.stat().st_size == size > 0
    with pytest.raises(subprocess.CalledProcessError):
        cli._run([sys.executable, "-c", "raise SystemExit(3)"], tmp_path, limit=60)


def test_changed_source_that_cannot_be_built_still_stops(project, monkeypatch):
    """Someone who changes the pages must not keep seeing the old ones."""
    frontend, _ = project
    (frontend / "src" / "App.tsx").write_text("changed")
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="needs Node.js"):
        cli._build_pages(frontend)


@pytest.fixture
def scripts(monkeypatch):
    """Loads a file of scripts/, which are not a package of the app."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module


REMOTION = "a.AbsoluteFill()"


@pytest.fixture
def release(tmp_path, monkeypatch, scripts):
    """build_release.main() with a small project. The build is replaced by one
    that leaves Remotion code unless it is asked for pages without video."""
    script = scripts("build_release")
    pages = {"assets/index.js": "slides()", "index.html": "app", "third-party-licenses.md": "## react - 19 (MIT)\n"}

    def build(frontend, video=True):
        for name, text in pages.items():
            (frontend / "dist" / name).parent.mkdir(parents=True, exist_ok=True)
            (frontend / "dist" / name).write_text(text)
        if video:
            (frontend / "dist/assets/video.js").write_text(REMOTION)

    def unpack(folder):
        for name in ("tailwindcss/LICENSE", "vite/LICENSE.md"):
            file = folder / "frontend/node_modules" / name
            file.parent.mkdir(parents=True)
            file.write_text("MIT")
        return set()

    monkeypatch.setattr(script, "_build_pages", build)
    monkeypatch.setattr(script, "unpack_commit", unpack)
    monkeypatch.setattr(script, "git", lambda command, *args: {"status": "", "log": "1800000000", "rev-parse": "abc"}[command])
    monkeypatch.setattr(sys, "argv", ["build_release.py", "-o", str(tmp_path / "release")])
    return script, pages, tmp_path / "release"


def test_release_is_built_without_the_video_part(release):
    script, _, folder = release
    script.main()
    package, = folder.glob("*.zip")
    with zipfile.ZipFile(package) as z:
        assert sorted(name.partition("/")[2] for name in z.namelist()) == [
            "THIRD-PARTY-LICENSES.md", "frontend/dist/assets/index.js", "frontend/dist/index.html"]


@pytest.mark.parametrize("file, text, message", [
    ("assets/index.js", REMOTION, "contains Remotion code"),
    # A small import may leave none of the strings, but Vite still lists its package.
    ("third-party-licenses.md", "## remotion - 4.0.552 (SEE LICENSE IN LICENSE.md)\n", "license list"),
])
def test_release_with_remotion_code_is_not_made(release, file, text, message):
    script, pages, folder = release
    pages[file] = text
    with pytest.raises(SystemExit, match=message):
        script.main()
    assert not folder.exists()


def test_remotion_code_is_recognized(scripts):
    check = scripts("remotion_check")
    react = "## react - 19.2.5 (MIT)\n"
    check.refuse_remotion_code([("index.js", b"slides()")], react)
    for signature in (b"@remotion/player", b"remotion.dev", b"registerRoot", b"calculateMetadata", b"AbsoluteFill",
                      b"delayRender", b"continueRender", b"compositionManager", b"mediabunny"):
        with pytest.raises(SystemExit, match="contains Remotion code"):
            check.refuse_remotion_code([("index.js", b"slides()"), ("chunk.js", b"x" + signature)], react)
    for package in ("remotion", "@remotion/player", "mediabunny"):
        with pytest.raises(SystemExit, match="license list"):
            check.refuse_remotion_code([("index.js", b"slides()")], f"{react}## {package} - 4.0.552 (MIT)\n")


@pytest.mark.parametrize("pages", [[], [("index.html", b"app")]])
def test_pages_without_javascript_are_not_taken_for_clean(scripts, pages):
    with pytest.raises(SystemExit, match="no JavaScript"):
        scripts("remotion_check").refuse_remotion_code(pages, "")


@pytest.mark.parametrize("script, licenses, message", [
    (REMOTION, "", "contains Remotion code"), ("slides()", "## remotion - 4.0.552 (MIT)\n", "license list")])
def test_the_finished_zip_is_searched_before_it_is_tried(tmp_path, monkeypatch, scripts, script, licenses, message):
    try_release = scripts("try_release")
    with zipfile.ZipFile(tmp_path / "msp.zip", "w") as z:
        z.writestr("msp/frontend/dist/assets/index.js", script)
        z.writestr("msp/THIRD-PARTY-LICENSES.md", licenses)
    monkeypatch.setattr(sys, "argv", ["try_release.py", str(tmp_path)])
    monkeypatch.setattr(try_release, "without_node", lambda: pytest.fail("the ZIP was not searched"))
    with pytest.raises(SystemExit, match=message):
        try_release.main()


def test_every_bundled_background_says_where_it_came_from():
    """Every picture and video of the release has a source: metadata.json or CREDITS.md."""
    from app.services.background_service import load_metadata

    meta = load_metadata()
    credits = (settings.BACKGROUNDS_DIR / "CREDITS.md").read_text(encoding="utf-8")
    for file in sorted(settings.BACKGROUNDS_DIR.iterdir()):
        if not file.is_file() or file.name.startswith("custom_"):
            continue  # a picture someone uploaded in the app, not part of the release
        if file.name in ("metadata.json", "CREDITS.md"):
            continue
        entry = meta.get(file.name) or {}
        assert entry.get("source") or file.name in credits, (
            f"{file.name} has no source: metadata.json does not say where it came from "
            "and CREDITS.md does not name it")


ALLOWED_LICENSE = re.compile(r"CC0|Public domain|CC BY(-SA)? \d\.\d")


def _check_credit(name: str, entry: dict, credits: str) -> None:
    """The picture names its author, an open license and its page, and
    CREDITS.md says the same in one row."""
    author, license, page = (entry.get(f"source_{key}", "") for key in ("author", "license", "page"))
    assert author and "unknown" not in author.lower(), f"{name} has no author"
    assert ALLOWED_LICENSE.fullmatch(license), f"{name} has no allowed license: {license!r}"
    assert re.match(r"https://[^/]+/.", page), f"{name} has no source page"
    row = next((line for line in credits.splitlines() if line.startswith(f"| `{name}` |")), "")
    assert all(part in row for part in (f"]({page}) |", f"| {author} |", f"| [{license}](")), (
        f"{name} has no matching row in CREDITS.md")


def _worship_credits() -> tuple[dict, str]:
    from app.services.background_service import load_metadata

    meta = load_metadata()
    names = sorted(file.name for file in settings.BACKGROUNDS_DIR.glob("worship_*"))
    assert len(names) >= 8
    return ({name: meta.get(name) or {} for name in names},
            (settings.BACKGROUNDS_DIR / "CREDITS.md").read_text(encoding="utf-8"))


def test_every_worship_picture_has_an_author_and_an_open_license():
    entries, credits = _worship_credits()
    for name, entry in entries.items():
        _check_credit(name, entry, credits)


@pytest.mark.parametrize("change, message", [
    ({"source_author": ""}, "no author"),
    ({"source_author": "Unknown author"}, "no author"),
    ({"source_author": "Someone else"}, "no matching row"),
    ({"source_license": ""}, "no allowed license"),
    ({"source_license": "CC BY-NC 4.0"}, "no allowed license"),
    ({"source_license": "CC BY-SA 4.0"}, "no matching row"),
    ({"source_page": ""}, "no source page"),
    ({"source_page": "https://example.org/other"}, "no matching row"),
    (None, "no matching row"),  # CREDITS.md does not name the picture
])
def test_a_missing_or_different_credit_is_noticed(change, message):
    entries, credits = _worship_credits()
    for name, entry in entries.items():
        with pytest.raises(AssertionError, match=message):
            _check_credit(name, {**entry, **(change or {})}, credits if change else credits.replace(name, ""))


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
