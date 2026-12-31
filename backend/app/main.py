# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
import logging
import mimetypes
import os
import shutil
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import optional
from app.config import settings
from app.services import llm_service
from app.routers import ppt, lyrics, backgrounds, youtube, ocr, songs, templates, videos, library, llm, sheet

logger = logging.getLogger(__name__)


def _cleanup_old_files(
    directory: Path,
    max_age_hours: int = 1,
    protected_names: set[str] | None = None,
):
    """Delete files / directories older than ``max_age_hours`` under ``directory``.

    Descends one level into container subdirs (e.g. ``analyses/``) because a
    container's mtime refreshes every time a new child is added, so a pure
    top-level sweep would never evict stale grandchildren. Uses ``os.scandir``
    (1 stat per entry) to avoid three separate ``stat()`` calls per path.

    ``protected_names`` skips entries whose basename matches — used to keep
    outputs referenced by the Songs Library from being evicted.
    """
    cutoff = time.time() - (max_age_hours * 3600)
    protected = protected_names or set()
    try:
        entries = list(os.scandir(directory))
    except FileNotFoundError:
        return

    for entry in entries:
        try:
            stat = entry.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if entry.is_file(follow_symlinks=False):
            if stat.st_mtime < cutoff and entry.name not in protected:
                Path(entry.path).unlink(missing_ok=True)
            continue
        if not entry.is_dir(follow_symlinks=False):
            continue
        if entry.name in protected:
            continue

        all_children_evicted = True
        try:
            children = list(os.scandir(entry.path))
        except FileNotFoundError:
            continue
        for child in children:
            try:
                child_stat = child.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if child_stat.st_mtime >= cutoff or child.name in protected:
                all_children_evicted = False
                continue
            if child.is_file(follow_symlinks=False):
                Path(child.path).unlink(missing_ok=True)
            elif child.is_dir(follow_symlinks=False):
                shutil.rmtree(child.path, ignore_errors=True)

        if stat.st_mtime < cutoff and all_children_evicted:
            shutil.rmtree(entry.path, ignore_errors=True)


def _remove_old_results() -> None:
    """Clean up at startup, but keep what a saved song or a video draft still
    needs to be downloaded or continued."""
    from app.services import library_service

    try:
        kept_files, kept_analyses = library_service.referenced_artifacts()
        kept_uploads = library_service.referenced_uploads()
    except Exception as exc:
        # Saved songs must not lose their files because the database is down or
        # its driver is not installed.
        logger.warning("Old results are kept, because the Songs Library is not readable: %s", exc)
        return
    draft_files, draft_analyses = videos.referenced_draft_artifacts()
    hours = settings.OUTPUT_CLEANUP_HOURS
    _cleanup_old_files(settings.OUTPUT_DIR, hours, kept_files | draft_files)
    # Inside uploads, but swept on its own because its entries are analyses.
    _cleanup_old_files(settings.VIDEO_WORK_DIR, hours, kept_analyses | draft_analyses)
    kept_uploads.add(settings.VIDEO_WORK_DIR.name)
    if draft_analyses:
        # Only the browser knows which pictures and score crops a draft uses.
        kept_uploads |= {settings.EXTRACTED_BG_DIR.name, sheet.SHEET_ROOT.name}
    _remove_working_files(kept_uploads)
    _cleanup_old_files(settings.UPLOADS_DIR, settings.UPLOAD_CLEANUP_HOURS, kept_uploads)


def _remove_working_files(kept: set[str]) -> None:
    """What a closed program left behind in uploads. No page can use these files,
    and a video is large, so they go as early as results do."""
    uploads = settings.UPLOADS_DIR
    working = [*uploads.glob("ocr_*"), *uploads.glob("extract_*")]
    for folder in uploads.glob("yt_*"):
        # A deck and a saved song use the pictures with these names.
        working += [path for path in folder.glob("*") if folder.name not in kept
                    and not path.name.startswith(("slide_", "bg_"))]
    cutoff = time.time() - settings.OUTPUT_CLEANUP_HOURS * 3600
    for path in working:
        try:
            if path.stat().st_mtime >= cutoff:
                continue
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not delete %s: %s", path.name, exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure directories exist
    settings.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    settings.BACKGROUNDS_DIR.mkdir(parents=True, exist_ok=True)
    settings.VIDEO_WORK_DIR.mkdir(parents=True, exist_ok=True)
    settings.EXTRACTED_BG_DIR.mkdir(parents=True, exist_ok=True)

    # Without DATABASE_URL there is nothing to try; connecting anyway would hold
    # up startup until the attempt timed out.
    if settings.DATABASE_URL:
        try:
            from app.database import init_tables
            init_tables()
            logger.info("Database tables initialized")
        except Exception as e:
            logger.warning("Database not available, running without persistence: %s", e)

    try:
        _remove_old_results()
    except Exception:
        logger.exception("Old results could not be cleaned up")
    yield


app = FastAPI(title=settings.APP_NAME, version=settings.VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_LLM_PROVIDER_ALLOWED = {"openai", "anthropic", "gemini", "minimax", "qwen", "glm", "ollama", ""}


@app.middleware("http")
async def llm_header_middleware(request, call_next):
    """Let the frontend pick an LLM provider per-request via X-LLM-* headers.

    Only the provider name and model name travel over the wire — never API
    keys. The backend still reads keys from .env / Secret Manager. Unknown or
    missing headers fall through to the env defaults unchanged.
    """
    def _valid(v: str) -> bool:
        return v.lower() in _LLM_PROVIDER_ALLOWED

    text_provider = request.headers.get("X-LLM-Text-Provider")
    vision_provider = request.headers.get("X-LLM-Vision-Provider")
    llm_service.set_request_overrides(
        text_provider=(text_provider.lower() if text_provider and _valid(text_provider) else None),
        text_model=request.headers.get("X-LLM-Text-Model") or None,
        vision_provider=(vision_provider.lower() if vision_provider and _valid(vision_provider) else None),
        vision_model=request.headers.get("X-LLM-Vision-Model") or None,
    )
    return await call_next(request)

# Serve background images and generated files as static
app.mount(
    "/static/backgrounds",
    StaticFiles(directory=str(settings.BACKGROUNDS_DIR)),
    name="backgrounds",
)
settings.EXTRACTED_BG_DIR.mkdir(parents=True, exist_ok=True)
app.mount(
    "/static/extracted-bgs",
    StaticFiles(directory=str(settings.EXTRACTED_BG_DIR), check_dir=False),
    name="extracted-bgs",
)

# Include routers
app.include_router(lyrics.router, prefix="/api/lyrics", tags=["lyrics"])
app.include_router(ppt.router, prefix="/api/ppt", tags=["ppt"])
app.include_router(backgrounds.router, prefix="/api/backgrounds", tags=["backgrounds"])
app.include_router(youtube.router, prefix="/api/youtube", tags=["youtube"])
app.include_router(ocr.router, prefix="/api/ocr", tags=["ocr"])
app.include_router(songs.router, prefix="/api/songs", tags=["songs"])
app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
app.include_router(videos.router, prefix="/api/videos", tags=["videos"])
app.include_router(library.router, prefix="/api/library", tags=["library"])
app.include_router(llm.router, prefix="/api/llm", tags=["llm"])
app.include_router(sheet.router, prefix="/api/sheet", tags=["sheet"])


@app.exception_handler(optional.MissingExtraError)
async def missing_extra_handler(_request, exc: optional.MissingExtraError):
    return JSONResponse(status_code=501, content={"detail": str(exc)})


@app.exception_handler(llm_service.LLMError)
async def llm_error_handler(_request, exc: llm_service.LLMError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/api/capabilities")
def capabilities():
    """Which features work on this install, and the steps left for the rest."""
    return {"features": optional.report()}


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/usage/session")
async def create_usage_session():
    from app.services.usage_tracker import create_session
    sid = create_session()
    return {"session_id": sid}


@app.get("/api/usage/{session_id}")
async def get_usage(session_id: str):
    from app.services.usage_tracker import get_session
    session = get_session(session_id)
    return session.summary()


# ``msp serve`` builds the pages once and serves them from here, so using the
# app takes one process. In development Vite serves them instead.
_DIST_DIR = (settings.FRONTEND_DIR / "dist").resolve()
# Some Windows programs register .js as plain text, which browsers refuse to run.
mimetypes.add_type("text/javascript", ".js")


@lru_cache(maxsize=1)
def _built_pages(dist: Path, _built_at: int) -> dict[str, Path]:
    """The files of one build, by their address. Requests are looked up here
    instead of building a path from them: on Windows just resolving a path like
    //host/share contacts that computer."""
    return {f.relative_to(dist).as_posix(): f for f in dist.rglob("*") if f.is_file()}


def _page(path: str) -> Path | None:
    """The file for an address; a route of the web app such as /slides is index.html."""
    index = _DIST_DIR / "index.html"
    try:
        built_at = index.stat().st_mtime_ns  # written by every build
    except OSError:
        return None
    file = _built_pages(_DIST_DIR, built_at).get(path)
    return file if file and file.is_file() else index


@app.exception_handler(StarletteHTTPException)
async def page_or_error(request: Request, exc: StarletteHTTPException):
    """Every address the API does not know is a page of the web app."""
    path = request.url.path.removeprefix("/")
    if exc.status_code != 404 or request.method not in ("GET", "HEAD") or f"{path}/".startswith(("api/", "static/")):
        return await http_exception_handler(request, exc)
    file = _page(path)
    if file is None:
        return JSONResponse(
            status_code=404, content={"detail": "The web page is not built. Run: msp serve"})
    if file.name != "index.html":
        return FileResponse(file)
    if path.startswith("assets/"):  # a page from before an update asks for code that is gone
        return await http_exception_handler(request, exc)
    # It names the files of its build, so a remembered copy breaks after an update.
    return FileResponse(file, headers={"Cache-Control": "no-cache"})
