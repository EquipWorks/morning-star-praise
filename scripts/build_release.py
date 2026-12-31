# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Build the ZIP for people who only make slides: the app with its web pages
already built, so that it starts without Node.js.

    uv run --project backend python scripts/build_release.py

It takes the last commit, never the files lying around in this folder, and
needs git, Node.js and npm. It publishes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from app.cli import _build_pages
from app.config import settings

ROOT = Path(__file__).resolve().parent.parent
# Not needed to run the app. custom_* are pictures someone uploaded in the app.
LEFT_OUT = (".github", "backend/tests", "frontend/tests", "backend/data/backgrounds/defaults/custom_*")
# No such name may be in the ZIP, wherever it comes from.
LOCAL_NAMES = {
    ".env", ".git", ".venv", "node_modules", "__pycache__", "uploads", "output", "agent_output",
    "tests", ".dev-logs", ".service-logs",
}
NOTICES = """\
# Licenses of the code inside the built web pages

Morning Star Praise is under GPL-3.0-or-later, see LICENSE. The built pages in
`frontend/dist` also contain code of the packages below, each under its own license.

- The pages in this ZIP carry no Remotion code, so its license does not apply to
  them. The Video page explains what to install to add the video part; once
  Node.js is installed the pages are rebuilt with the real player by themselves.
- For the bundled background pictures see `backend/data/backgrounds/defaults/CREDITS.md`.

"""

# Strings that only occur when code of the Remotion packages is bundled. The
# release ZIP must not carry any of them in its built pages; a test in
# backend/tests/test_release.py fails if one gets back in.
REMOTION_SIGNATURES = (
    b"@remotion/",
    b"@remotion/player",
    b"@remotion/media",
    b"@remotion/google-fonts",
    b"@remotion/bundler",
    b"@remotion/zod-types",
    b"@remotion/renderer",
    b"remotion.dev",
    b"registerRoot",
    b"calculateMetadata",
    b"AbsoluteFill",
    b"delayRender",
    b"continueRender",
    b"compositionManager",
    b"mediabunny",
)


def refuse_remotion_code(dist: Path) -> None:
    """Stop if any built file carries code of the Remotion packages.

    The ZIP is for people who only make slides and may not have a Remotion
    license. Its pages are built with MSP_NO_VIDEO=1, which replaces the
    player and the composition with the stubs in frontend/src/video-stubs/.
    """
    for file in sorted(dist.rglob("*")):
        if not file.is_file():
            continue
        data = file.read_bytes()
        for signature in REMOTION_SIGNATURES:
            if signature in data:
                raise SystemExit(
                    f"{file.relative_to(dist)} contains Remotion code ({signature.decode()}). "
                    "The release ZIP must carry none of it: build the pages with "
                    "MSP_NO_VIDEO=1 (scripts/build_release.py does).")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def unpack_commit(folder: Path) -> set[str]:
    """Write the committed files and return the names of the programs among them."""
    archive = folder.with_suffix(".tar")
    # Without autocrlf, or a ZIP made on Windows would break the shell scripts on a Mac.
    git("-c", "core.autocrlf=false", "archive", "--format=tar", "-o", str(archive), "HEAD", "--", ".",
        *(f":(exclude){path}" for path in LEFT_OUT))
    with tarfile.open(archive) as tar:
        tar.extractall(folder, filter="data")
        return {m.name for m in tar if m.isfile() and m.mode & 0o100}


def collect_notices(frontend: Path) -> str:
    """Vite lists the packages in the JavaScript. The rest is what it cannot see."""
    packages = frontend / "node_modules"
    listed = frontend / "dist" / "third-party-licenses.md"
    parts = [NOTICES, listed.read_text(encoding="utf-8")]
    listed.unlink()
    for title, file in (
        ("tailwindcss (MIT)", packages / "tailwindcss" / "LICENSE"),
        ("vite (MIT)", packages / "vite" / "LICENSE.md"),
    ):
        # The second half of Vite's file is about packages that are not in the pages.
        text = file.read_text(encoding="utf-8").split("# Licenses of bundled dependencies")[0]
        parts.append(f"\n## {title}\n\n{text.strip()}\n")
    return "\n".join(parts)


def check(folder: Path, files: list[Path]) -> None:
    """Stop if something of this computer got in."""
    for file in files:
        name = file.relative_to(folder)
        if LOCAL_NAMES & set(name.parts):
            raise SystemExit(f"{name} must not be in the ZIP")
    here = {str(path) for path in (Path.home(), ROOT, folder.parent, folder.parent.resolve())}
    here |= {path.replace("\\", "/") for path in here} | {path.replace("\\", "\\\\") for path in here}
    for file in (folder / "frontend" / "dist").rglob("*"):
        if file.is_file() and any(path.encode() in file.read_bytes() for path in here):
            raise SystemExit(f"{file.relative_to(folder)} contains a path of this computer")


def write_zip(target: Path, folder: Path, files: list[Path], programs: set[str]) -> None:
    # A ZIP has local times without a time zone. A day earlier, they are in the past
    # everywhere, so packages installed today never look older than their lock file.
    when = time.gmtime(int(git("log", "-1", "--format=%ct")) - 24 * 3600)[:6]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for file in files:
            name = file.relative_to(folder).as_posix()
            entry = zipfile.ZipInfo(f"{target.stem}/{name}", when)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3  # Unix, for the permissions
            entry.external_attr = (0o100755 if name in programs else 0o100644) << 16
            package.writestr(entry, file.read_bytes())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "release", help="folder for the ZIP")
    output = parser.parse_args().output.resolve()
    if git("status", "--porcelain"):
        sys.exit("There are changes that are not committed. The ZIP is made from the last commit, so commit them first.")

    with tempfile.TemporaryDirectory(prefix="msp-release-") as temp:
        folder = Path(temp) / "source"
        programs = unpack_commit(folder)
        frontend = folder / "frontend"
        _build_pages(frontend, video=False)
        refuse_remotion_code(frontend / "dist")
        (folder / "THIRD-PARTY-LICENSES.md").write_text(collect_notices(frontend), encoding="utf-8", newline="\n")
        shutil.rmtree(frontend / "node_modules")
        files = sorted(f for f in folder.rglob("*") if f.is_file())
        check(folder, files)
        output.mkdir(parents=True, exist_ok=True)
        target = output / f"morning-star-praise-{settings.VERSION}.zip"
        write_zip(target, folder, files, programs)

    print(f"{target}\n{len(files)} files, {target.stat().st_size / 1e6:.0f} MB, "
          f"commit {git('rev-parse', '--short', 'HEAD')}\nSHA-256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
