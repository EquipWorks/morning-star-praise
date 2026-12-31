# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Use the release ZIP as a volunteer without Node.js would: unzip it, start the
app, open the page and make a PowerPoint file. Give it the ZIP or its folder.

    uv run --no-project python scripts/try_release.py release
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from remotion_check import refuse_remotion_code

INSTALL_NODE = "Install Node.js 22.12 or newer"


def check_pages(package: Path) -> None:
    """The finished ZIP carries no Remotion code in its built pages."""
    with zipfile.ZipFile(package) as z:
        names = {name.partition("/")[2]: name for name in z.namelist() if not name.endswith("/")}
        refuse_remotion_code(
            ((name, z.read(entry)) for name, entry in names.items() if name.startswith("frontend/dist/")),
            z.read(names["THIRD-PARTY-LICENSES.md"]).decode())


def without_node() -> dict[str, str]:
    """This environment, with every folder that has Node.js taken off the PATH."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["PATH"] = os.pathsep.join(
        folder for folder in env["PATH"].split(os.pathsep)
        if folder and not any(shutil.which(name, path=folder) for name in ("node", "npm")))
    assert not shutil.which("node", path=env["PATH"]) and not shutil.which("npm", path=env["PATH"])
    return env


def fetch(url: str, data: dict | None = None) -> bytes:
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return answer.read()


def wait_for(url: str, app: subprocess.Popen, log: Path) -> None:
    for _ in range(300):
        if app.poll() is not None:
            break
        try:
            fetch(url)
            return
        except OSError:
            time.sleep(1)
    raise SystemExit(f"The app did not start:\n{log.read_text(encoding='utf-8', errors='replace')}")


def stop(app: subprocess.Popen) -> None:
    """uv starts the app as another process, which must stop as well."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], capture_output=True, check=False)
    else:
        os.killpg(app.pid, signal.SIGTERM)
    app.wait(30)


def use_the_app(url: str) -> None:
    page = fetch(url).decode()
    for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"', page):
        assert fetch(url + asset), asset
    assert "/assets/" in page

    features = {f["feature"]: f for f in json.loads(fetch(f"{url}/api/capabilities"))["features"]}
    assert features["slides"]["ready"], features["slides"]
    assert any(step.startswith(INSTALL_NODE) for step in features["video"]["to_fix"]), features["video"]

    slides = [{"text": "奇异恩典 何等甘甜\nAmazing grace, how sweet the sound"}]
    made = json.loads(fetch(f"{url}/api/ppt/generate", {"title": "奇异恩典", "slides": slides}))
    deck = zipfile.ZipFile(io.BytesIO(fetch(f"{url}/api/ppt/download/{urllib.request.quote(made['filename'])}")))
    text = "".join(deck.read(n).decode() for n in deck.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
    assert "何等甘甜" in text and "how sweet the sound" in text
    print(f"Made {made['filename']}")


def main() -> None:
    package = Path(sys.argv[1]).resolve()
    if package.is_dir():
        package, = package.glob("*.zip")
    check_pages(package)
    env = without_node()
    uv = shutil.which("uv", path=env["PATH"]) or shutil.which("uv")
    assert uv, "uv is not installed"

    with tempfile.TemporaryDirectory(prefix="msp-try-", ignore_cleanup_errors=True) as temp:
        home = Path(temp) / "晨星 赞美"
        with zipfile.ZipFile(package) as z:
            z.extractall(home)  # gives every file the time of now, in any order
        folder, = home.iterdir()
        command = [uv, "run", "--project", "backend", "msp"]

        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        log = Path(temp) / "log.txt"
        with open(log, "wb") as out:
            app = subprocess.Popen([*command, "serve", "--no-open", "--port", str(port)],
                                   cwd=folder, env=env, stdout=out, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            wait_for(f"http://127.0.0.1:{port}/api/health", app, log)
            use_the_app(f"http://127.0.0.1:{port}")
        finally:
            stop(app)
        assert "Building the web pages" not in log.read_text(encoding="utf-8", errors="replace")

        doctor = subprocess.run([*command, "doctor"], cwd=folder, env=env, check=True,
                                capture_output=True, encoding="utf-8").stdout
        assert INSTALL_NODE in doctor, doctor

        # Someone who changes the pages must not keep seeing the old ones.
        with open(folder / "frontend" / "src" / "App.tsx", "a", encoding="utf-8") as source:
            source.write("// changed\n")
        changed = subprocess.run([*command, "serve", "--no-open", "--port", str(port)], cwd=folder, env=env,
                                 capture_output=True, encoding="utf-8", timeout=60)
        assert changed.returncode == 2 and "needs Node.js" in changed.stderr, changed
    print("The package works without Node.js.")


if __name__ == "__main__":
    main()
