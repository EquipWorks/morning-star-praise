# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""``msp`` command line: make slides, check the setup, start the app.

With ``--json`` every command prints exactly one JSON object to stdout, so a
script or an AI agent never has to parse prose. Exit codes: 0 done, 2 bad
input, 3 a person must review the Word file first.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import NoReturn

EXIT_BAD_INPUT = 2
EXIT_NEEDS_REVIEW = 3
BUILT_FROM = "built-from.json"  # in frontend/dist
ADD_VIDEO_LIMIT = 120  # seconds
NEW_PAGES = "node_modules/.tmp/pages"  # in frontend: where Vite builds, never served


def _emit(args: argparse.Namespace, data: dict, text: str) -> None:
    print(json.dumps(data, ensure_ascii=False) if args.json else text)


# Question marks where English has none: two that do not follow a word, three
# before one, four anywhere, one at the start of a word, one right after a verse
# number, or a line with nothing else.
_LOST_CHINESE = re.compile(
    r"""(?<![A-Za-z?!.'")])\?[ \t]?\?|\?{3}(?=\w)|\?{4}|(?<!\S)\?(?=\w)|^\s*\d+[.)]\s*\?|^[ \t]*\?[ \t]*$""",
    re.MULTILINE)


def _read_text(source: str) -> str:
    if source == "-":
        text = sys.stdin.read()
        if text.isascii() and _LOST_CHINESE.search(text):
            raise ValueError(
                "The text arrived as question marks. Windows PowerShell does this to Chinese in a "
                "pipe. Save the lyrics as a UTF-8 file and give its name instead of -. "
                "Do the same if the question marks belong to the lyrics."
            )
        return text
    try:
        return Path(source).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source} is not UTF-8 text. Save it again with UTF-8 encoding.") from exc


_ALREADY_THERE = "{} already exists; add --force to replace it"


def _save(made: Path, output: Path, *, replace: bool) -> None:
    """Move the finished file. Checks again for an existing one, because another
    program may have written it in the meantime."""
    if replace:
        shutil.move(made, output)
        return
    try:
        with open(made, "rb") as source, open(output, "xb") as target:
            try:
                shutil.copyfileobj(source, target)
            except BaseException:  # half a file must not stay, a full disk for example
                target.close()
                output.unlink()
                raise
    except FileExistsError as exc:
        raise FileExistsError(_ALREADY_THERE.format(output)) from exc
    finally:
        made.unlink(missing_ok=True)


def cmd_slides(args: argparse.Namespace) -> int:
    from app.config import settings
    from app.services import deck_service

    source = Path(args.input)
    if source.suffix.lower() == ".docx":
        deck = deck_service.deck_from_docx(source, reviewed=args.reviewed)
    else:
        deck = deck_service.Deck(
            title="Untitled" if args.input == "-" else source.stem,
            lyrics=_read_text(args.input),
        )
    if args.translation:
        deck.translation = _read_text(args.translation)
    for field in ("title", "title_en", "composer", "language", "max_lines"):
        value = getattr(args, field)
        if value is not None:
            setattr(deck, field, value)
    deck.backgrounds = tuple(args.background)
    deck.padding_style = "light" if args.light else "dark"
    deck.show_page_numbers = args.page_numbers

    if args.dry_run:
        slides, output = deck_service.split_slides(deck), None
    else:
        default_name = f"{deck_service.file_stem(deck.title)}.pptx"
        output = Path(args.output or default_name).resolve()
        if output.is_dir():
            output /= default_name
        if output.exists() and not args.force:
            raise FileExistsError(_ALREADY_THERE.format(output))
        filename, slides = deck_service.save_deck(deck)
        output.parent.mkdir(parents=True, exist_ok=True)
        _save(settings.OUTPUT_DIR / filename, output, replace=args.force)

    texts = [slide.text for slide in slides]
    warnings = deck_service.warnings(deck)
    if not args.json:
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)
    _emit(
        args,
        {"ok": True, "output": str(output) if output else None, "title": deck.title,
         "slides": texts, "warnings": warnings},
        "\n\n---\n\n".join(texts) if output is None
        else f"Saved {output} ({len(texts)} lyric slides and a title slide)",
    )
    return 0


def cmd_backgrounds(args: argparse.Namespace) -> int:
    from app.services.background_service import list_default_backgrounds

    items = [
        {"name": bg.filename, "type": bg.media_type, "tags": bg.tags}
        for bg in list_default_backgrounds()
    ]
    _emit(args, {"ok": True, "backgrounds": items}, "\n".join(
        f"{item['name']}  [{item['type']}]  {', '.join(item['tags'])}" for item in items))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from app import hardware, optional
    from app.config import settings
    from app.secrets import get_secret

    features = optional.report(settings_known=False)
    memory = round(hardware.memory_gb())
    models = {"ollama": hardware.recommended_ollama_model(), "whisper": settings.WHISPER_MODEL}
    lines = [
        f"Memory: {memory or 'unknown'} GB",
        f"Local model that fits: {models['ollama']}  (ollama pull {models['ollama']})",
        f"Speech model for videos: {models['whisper']}", "",
    ]
    for item in features:
        lines.append(f"{'ready  ' if item['ready'] else 'not yet'}  {item['feature']}")
        lines += [f"           - {step}" for step in item["to_fix"]]
    # The name belongs to one provider, which may be another than the one in use.
    warnings = [
        f"{kind}_MODEL is set in backend/.env without {kind}_PROVIDER. The model is not used when "
        f"Settings names a cloud provider: add {kind}_PROVIDER, or choose the model in Settings."
        for kind in ("LLM_TEXT", "LLM_VISION")
        if getattr(settings, f"{kind}_MODEL") and not get_secret(f"{kind}_PROVIDER")
    ]
    if warnings:
        lines += ["", *warnings]
    _emit(args, {"ok": True, "memory_gb": memory, "models": models, "features": features,
                 "warnings": warnings}, "\n".join(lines))
    return 0


def _page_sources(frontend: Path) -> list[Path]:
    paths = (
        frontend / "src", frontend / "public", frontend / "index.html", frontend / "vite.config.ts",
        frontend / "package-lock.json", frontend.parent / "remotion" / "src",
    )
    files = (f for p in paths for f in (p.rglob("*") if p.is_dir() else [p]))
    return [f for f in files if f.is_file() and not f.name.startswith(".")]  # not .DS_Store


def _digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else ""


def _pages_current(frontend: Path) -> bool:
    """The built pages belong to the source files that are here now."""
    built = frontend / "dist" / "index.html"
    if not built.is_file():
        return False
    try:
        # What the pages were built from. Unlike file times it survives unzipping.
        # Only these files count, because a new version unzipped over an old one
        # leaves files behind that it no longer has. So a file that is only added, for
        # example a picture in public/, is not noticed until another one changes.
        made_from = json.loads((frontend / "dist" / BUILT_FROM).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # built with npm directly, which leaves no such list
        return built.stat().st_mtime >= max(
            (f.stat().st_mtime for f in _page_sources(frontend)), default=0.0)
    # Names that begin with "_" describe the build itself, not a source file.
    return all(_digest(frontend.parent / name) == digest
               for name, digest in made_from.items() if not name.startswith("_"))


def _can_add_video(frontend: Path) -> bool:
    """The pages are the ones of the release ZIP, without the video part, and
    everything that part needs has been installed here in the meantime."""
    from app.optional import video_installed

    try:
        made_from = json.loads((frontend / "dist" / BUILT_FROM).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return made_from.get("_video") is False and video_installed(frontend.parent / "remotion")


def _build_pages(frontend: Path, video: bool = True) -> None:
    """Build the web pages when they are missing or their source has changed.

    ``video=False`` builds without the video part, for the release ZIP: the
    pages then carry no Remotion code, and the Video page says what to install.
    They are built again with the video part once that is installed. They work
    without it too, so if this build fails the app starts with the pages it has.
    """
    if not _pages_current(frontend):
        print("Building the web pages (first start and after updates only)...", flush=True)
        _bundle(frontend, video)
    elif video and _can_add_video(frontend):
        from app.optional import forget_npm_packages, npm_ci_command

        print(f"Adding the video preview to the web pages (once, at most {ADD_VIDEO_LIMIT // 60} minutes)...",
              flush=True)
        try:
            # Someone may be waiting to make slides without the internet, or with one that
            # never answers. npm keeps what it has downloaded for the next try.
            _bundle(frontend, video, ADD_VIDEO_LIMIT)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            reason, advice = exc, "It may need the internet."
            if isinstance(exc, subprocess.CalledProcessError):
                reason = "npm failed, see above"
                forget_npm_packages(frontend)  # they may be incomplete
            elif isinstance(exc, subprocess.TimeoutExpired):
                reason = "it took too long"
                advice = ("If this happens again, the internet connection or this computer is slow. Then stop the "
                          f"program with Ctrl+C, run this in the project folder: {npm_ci_command('frontend')}\n"
                          "It has no time limit. Start the program again when it is done.")
            print(f"Warning: the video preview could not be added ({reason}). Everything else works. "
                  f"The next start tries again. {advice}", file=sys.stderr, flush=True)


def _run(command: list[str], cwd: Path, env: dict[str, str] | None = None, limit: float | None = None) -> None:
    """Run a program that must succeed, for at most ``limit`` seconds. npm starts
    other programs, which subprocess.run would leave running after that time."""
    if limit is None:
        subprocess.run(command, cwd=cwd, env=env, check=True)
        return
    process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                               start_new_session=sys.platform != "win32")
    try:
        code = process.wait(max(limit, 0))
    except BaseException:  # Ctrl+C as well
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise
    if code:
        raise subprocess.CalledProcessError(code, command)


def _bundle(frontend: Path, video: bool, limit: float | None = None) -> None:
    """Build the pages and serve them from now on, or stop after ``limit`` seconds."""
    from app.optional import MIN_NODE, node_version, npm_packages_current

    npm = shutil.which("npm")
    if not npm or node_version() < MIN_NODE:
        raise RuntimeError("Building the web pages needs Node.js 22.12 or newer: https://nodejs.org")
    started = time.monotonic()
    if not npm_packages_current(frontend):
        quick = [] if limit is None else ["--fetch-retries=1", "--fetch-retry-mintimeout=1000"]
        _run([npm, "ci", "--no-audit", "--no-fund", *quick], frontend, limit=limit)
    # Before the build, so that a change made during it is built next time.
    made_from = {f.relative_to(frontend.parent).as_posix(): _digest(f) for f in _page_sources(frontend)}
    if not video:
        made_from["_video"] = False
    _run([npm, "run", "bundle", "--", "--outDir", NEW_PAGES, "--emptyOutDir"], frontend,
         {**os.environ, "MSP_NO_VIDEO": "" if video else "1"},
         None if limit is None else limit - (time.monotonic() - started))
    _publish(frontend / NEW_PAGES, frontend / "dist")
    (frontend / "dist" / BUILT_FROM).write_text(json.dumps(made_from, indent=1), encoding="utf-8")


def _publish(new: Path, dist: Path) -> None:
    """Move finished pages to where the app serves them. index.html names the
    other files and is replaced in one step after them, so whenever this stops,
    the app has either the old pages or the new ones, never a part of them."""
    files = {f.relative_to(new) for f in new.rglob("*") if f.is_file()}
    index = Path("index.html")
    if index not in files:
        raise RuntimeError("the build made no index.html")
    for name in files - {index}:
        # The name of a file in assets/ has a hash of its content: the old pages keep theirs.
        if _digest(dist / name) != _digest(new / name):
            (dist / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(new / name, dist / name)
    os.replace(new / index, dist / index)
    for file in [f for f in dist.rglob("*") if f.is_file()]:
        if file.relative_to(dist) not in files:
            try:
                file.unlink()
            except OSError:  # in use; it does no harm and goes next time
                pass
    shutil.rmtree(new, ignore_errors=True)


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from app.config import settings

    port = args.port or settings.BACKEND_PORT
    family = socket.AF_INET6 if ":" in settings.BACKEND_HOST else socket.AF_INET
    with socket.socket(family) as probe:
        if sys.platform != "win32":  # there it would hide a port that is in use
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((settings.BACKEND_HOST, port))
        except OSError as exc:
            raise RuntimeError(
                f"Port {port} is not free. The app may already be running; "
                "close it, or add --port with another number."
            ) from exc
    _build_pages(settings.FRONTEND_DIR)
    url = f"http://localhost:{port}"
    if settings.BACKEND_HOST not in ("127.0.0.1", "localhost", "::1"):
        print(f"Warning: BACKEND_HOST={settings.BACKEND_HOST} lets other devices use this app without a login.")
    print(f"Morning Star Praise: {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_open:
        threading.Timer(2.0, webbrowser.open, [url]).start()
    uvicorn.run("app.main:app", host=settings.BACKEND_HOST, port=port, log_level="warning")
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from app import optional

    optional.require("mcp")
    from app.mcp_server import mcp

    mcp.run("stdio")
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        """Let main() report it, so ``--json`` holds for wrong arguments too."""
        raise ValueError(f"{message}. See: {self.prog} --help")


def _port(value: str) -> int:
    if not value.isdecimal() or not 0 < int(value) < 65536:
        raise argparse.ArgumentTypeError(f"must be a number between 1 and 65535, not {value}")
    return int(value)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="msp", description="Morning Star Praise")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(func=func, json=False)
        return sub

    serve = add("serve", cmd_serve, "Start the app in the browser")
    serve.add_argument("--port", type=_port)
    serve.add_argument("--no-open", action="store_true", help="do not open a browser")

    slides = add("slides", cmd_slides, "Turn lyrics (.txt, .docx or - for stdin) into a PPTX")
    slides.add_argument("input")
    slides.add_argument("-o", "--output", help="default: <title>.pptx in the current folder")
    slides.add_argument("--translation", metavar="FILE", help="second language, same verses and lines")
    slides.add_argument("--title")
    slides.add_argument("--title-en")
    slides.add_argument("--composer")
    slides.add_argument("--language", choices=["zh-hans", "zh-hant", "en"])
    slides.add_argument("--max-lines", type=int, choices=range(1, 17), metavar="1-16")
    slides.add_argument("--background", action="append", default=[], metavar="NAME",
                        help="from 'msp backgrounds'; repeat to cycle through several")
    slides.add_argument("--light", action="store_true", help="dark text on a light panel")
    slides.add_argument("--page-numbers", action="store_true")
    slides.add_argument("--reviewed", action="store_true",
                        help="a person has checked how the Word file was split")
    slides.add_argument("--dry-run", action="store_true", help="show the slides without saving")
    slides.add_argument("--force", action="store_true", help="replace an existing file")
    slides.add_argument("--json", action="store_true")

    add("backgrounds", cmd_backgrounds, "List the bundled backgrounds").add_argument(
        "--json", action="store_true")
    add("doctor", cmd_doctor, "Show which features work here and how to add the rest").add_argument(
        "--json", action="store_true")
    add("mcp", cmd_mcp, "Let an AI agent on this computer make slides (MCP over stdio)")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a legacy code page that cannot print Chinese.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            # Windows PowerShell can put a byte order mark before piped text.
            stream.reconfigure(encoding="utf-8-sig" if stream is sys.stdin else "utf-8")
    as_json = "--json" in (sys.argv[1:] if argv is None else argv)

    try:
        from app.services.deck_service import ReviewRequiredError
    except ValueError as exc:  # a setting in backend/.env that cannot be read
        print(json.dumps({"ok": False, "error": str(exc)}) if as_json else f"Error: {exc}",
              file=sys.stdout if as_json else sys.stderr)
        return EXIT_BAD_INPUT

    try:
        args = build_parser().parse_args(argv)
        return args.func(args)
    except ReviewRequiredError as exc:
        data = {
            "ok": False, "error": str(exc), "needs_review": True,
            "lyrics": exc.imported.primary_lyrics,
            "translation": exc.imported.secondary_lyrics,
            "unplaced": [f.text for f in exc.imported.unresolved_fragments],
        }
        text = (f"{exc}\n\nHow it was split:\n\n{exc.imported.combined_lyrics}\n\n"
                "If a person has checked this, run again with --reviewed.")
        code = EXIT_NEEDS_REVIEW
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        data, text, code = {"ok": False, "error": str(exc)}, f"Error: {exc}", EXIT_BAD_INPUT
    if as_json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(text, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
