# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Songs Library / history endpoints.

GET    /api/library            — list past PPT + video generations
GET    /api/library/{id}       — full record + file_exists / analysis_exists flags
DELETE /api/library/{id}       — remove a record (does not delete the output file)
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.optional import require
from app.paths import file_inside
from app.services import background_service, library_service

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("")
def list_library(
    search: str = Query(default="", description="Title substring"),
    item_type: str = Query(default="", description="'ppt' or 'video'"),
):
    t: library_service.ItemType | None = None
    if item_type in ("ppt", "video"):
        t = item_type  # type: ignore[assignment]
    require("library")
    try:
        return library_service.list_items(search=search, item_type=t)
    except Exception as exc:
        logger.warning("Songs Library is not readable", exc_info=True)
        raise HTTPException(status_code=503, detail="Database not available") from exc


@router.get("/{item_id}")
def get_library_item(item_id: int):
    require("library")
    item = library_service.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Not found")

    snapshot = item.get("input_snapshot") or {}
    if isinstance(snapshot.get("selectedBgIds"), list):
        snapshot["selectedBgIds"] = background_service.current_ids(snapshot["selectedBgIds"])

    # Flag freshness so the frontend can gray out the Download button when the
    # output file has been manually removed, or disable the editor when the
    # analysis cache is gone.
    file_exists = file_inside(settings.OUTPUT_DIR, item.get("filename") or "") is not None
    srt = f"{Path(item.get('filename') or '').stem}.srt"
    srt_exists = item["item_type"] == "video" and file_inside(settings.OUTPUT_DIR, srt)
    analysis_exists = False
    if item.get("analysis_id"):
        analysis_exists = (
            settings.VIDEO_WORK_DIR / "analyses" / item["analysis_id"]
        ).exists()

    return {
        **item,
        "file_exists": file_exists,
        "srt_filename": srt if srt_exists else None,
        "analysis_exists": analysis_exists,
    }


@router.delete("/{item_id}")
def delete_library_item(item_id: int):
    require("library")
    ok = library_service.delete_item(item_id)
    if not ok:
        raise HTTPException(status_code=503, detail="Database not available")
    return {"ok": True}
