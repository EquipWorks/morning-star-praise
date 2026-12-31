# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""Library / history — persistent record of every successful PPT or video render.

Every successful /api/ppt/generate and /api/videos/create or /rerender call
writes a row here, or updates the one named by ``library_id``, so the user can
revisit past outputs from the Songs Library page. Records are never expired automatically; the user deletes them explicitly.

Requires PostgreSQL (``DATABASE_URL`` set). Without a database the feature is
silently disabled — ``record_item`` becomes a no-op, and ``list_items`` returns
an empty list so the frontend can render a sensible empty state.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Literal

logger = logging.getLogger(__name__)

ItemType = Literal["ppt", "video"]
SourcePage = Literal["lyrics", "youtube", "ocr", "worship-video"]


def _db_available() -> bool:
    try:
        from app.database import DATABASE_URL  # noqa: F401

        return bool(DATABASE_URL)
    except Exception:
        return False


def record_item(
    *,
    item_type: ItemType,
    source_page: SourcePage,
    title: str,
    language: str | None,
    filename: str | None,
    analysis_id: str | None,
    input_snapshot: dict[str, Any],
    item_id: int | None = None,
    expected_updated_at: str | None = None,
) -> int | None:
    """Update the row ``item_id``, or insert a new one if none is named or it
    was deleted meanwhile. Returns the row id, or None if the DB is unavailable
    (so the caller can ignore failure without 500'ing the user's generation
    request).

    ``expected_updated_at`` is the version (``created_at``) of the entry the
    caller saw when it opened the song. The check happens in the same database
    step as the update: when the row was changed meanwhile — by another window,
    say — the update does not apply and a new row is added instead, so no
    version is silently lost."""
    if not _db_available():
        return None
    try:
        from app.database import get_db

        values = (
            title or "(untitled)",
            language,
            filename,
            analysis_id,
            json.dumps(input_snapshot, ensure_ascii=False),
            item_type,
            source_page,
        )
        with get_db() as conn:
            if item_id is not None:
                where = "item_type = %s AND source_page = %s AND id = %s"
                params: tuple[Any, ...] = (*values, item_id)
                if expected_updated_at is not None:
                    where += " AND created_at = %s::timestamp"
                    params += (expected_updated_at,)
                row = conn.execute(
                    f"""
                    UPDATE ppt_library
                    SET title = %s, language = %s, filename = %s, analysis_id = %s,
                        input_snapshot = %s::jsonb, created_at = CURRENT_TIMESTAMP
                    WHERE {where}
                    RETURNING id
                    """,
                    params,
                ).fetchone()
                if row:
                    return int(row["id"])
            row = conn.execute(
                """
                INSERT INTO ppt_library
                  (title, language, filename, analysis_id, input_snapshot, item_type, source_page)
                VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s)
                RETURNING id
                """,
                values,
            ).fetchone()
            return int(row["id"]) if row else None
    except Exception as e:
        logger.warning("library record_item failed: %s", e)
        return None


def analysis_is_saved(analysis_id: str) -> bool:
    """Whether a Songs Library entry still points at this analysis. Raises when
    a database is configured but cannot be read — 'unknown' must not look like
    'nothing references it' to a caller about to duplicate the analysis."""
    if not _db_available():
        return False
    from app.database import get_db

    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM ppt_library WHERE analysis_id = %s LIMIT 1", (analysis_id,)
        ).fetchone()
        return row is not None


def list_items(
    *,
    search: str = "",
    item_type: ItemType | None = None,
    limit: int = 200,
) -> list[dict]:
    """Newest first. Raises when the database cannot be read: that must not
    look like an empty library."""
    if not _db_available():
        return []
    from app.database import get_db

    with get_db() as conn:
        q = "SELECT * FROM ppt_library WHERE 1=1"
        params: list[Any] = []
        if search:
            q += " AND title ILIKE %s"
            params.append(f"%{search}%")
        if item_type:
            q += " AND item_type = %s"
            params.append(item_type)
        q += " ORDER BY created_at DESC LIMIT %s"
        params.append(limit)
        rows = conn.execute(q, params).fetchall()
        return [_row_to_dict(r) for r in rows]


def get_item(item_id: int) -> dict | None:
    if not _db_available():
        return None
    try:
        from app.database import get_db

        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM ppt_library WHERE id = %s", (item_id,)
            ).fetchone()
            return _row_to_dict(row) if row else None
    except Exception as e:
        logger.warning("library get_item failed: %s", e)
        return None


def delete_item(item_id: int) -> bool:
    if not _db_available():
        return False
    try:
        from app.database import get_db

        with get_db() as conn:
            conn.execute("DELETE FROM ppt_library WHERE id = %s", (item_id,))
            return True
    except Exception as e:
        logger.warning("library delete_item failed: %s", e)
        return False


def referenced_artifacts() -> tuple[set[str], set[str]]:
    """Return (filenames, analysis_ids) referenced by library rows — both must
    survive the cleanup sweep so 'Download' and 'Resume session' stay alive.

    Raises when a database is configured but cannot be read: "unknown" must
    not look like "nothing is referenced" to a caller about to delete files."""
    if not _db_available():
        return set(), set()
    from app.database import get_db

    with get_db() as conn:
        rows = conn.execute("SELECT filename, analysis_id FROM ppt_library").fetchall()
    filenames = {r["filename"] for r in rows if r.get("filename")}
    # The subtitles are saved next to their video, under the same name.
    filenames |= {f"{name[:-4]}.srt" for name in filenames if name.endswith(".mp4")}
    analysis_ids = {r["analysis_id"] for r in rows if r.get("analysis_id")}
    return filenames, analysis_ids


def referenced_uploads() -> set[str]:
    """Upload folders a saved session needs again when it is resumed: score
    crops, video frames and pictures taken from a PPTX. Raises like above."""
    if not _db_available():
        return set()
    from app.database import get_db

    with get_db() as conn:
        rows = conn.execute("SELECT input_snapshot FROM ppt_library").fetchall()
    folders: set[str] = set()
    for row in rows:
        snapshot = _row_snapshot(row)
        # Anything can call the API, so an entry may have another form than the pages write.
        pictures = snapshot.get("extractedBgs")
        pictures = pictures if isinstance(pictures, list) else []
        folders |= {str(snapshot[key]) for key in ("sheetSession", "workDir") if snapshot.get(key)}
        folders |= {
            str(bg.get("filename", "")).split("/")[0] for bg in pictures if isinstance(bg, dict)
        }
    return folders - {""}


_READABLE_TTL_SEC = 60
_readable: tuple[float, bool] | None = None


def is_readable() -> bool:
    """Whether the configured database answers. Remembered for a minute, because
    every page asks."""
    global _readable
    if not _readable or time.monotonic() - _readable[0] > _READABLE_TTL_SEC:
        try:
            referenced_artifacts()
            _readable = (time.monotonic(), True)
        except Exception:
            _readable = (time.monotonic(), False)
    return _readable[1]


def _row_snapshot(row: dict) -> dict:
    snapshot = row.get("input_snapshot")
    if isinstance(snapshot, str):
        try:
            snapshot = json.loads(snapshot)
        except ValueError:
            snapshot = {}
    return snapshot if isinstance(snapshot, dict) else {}


def _row_to_dict(row: dict) -> dict:
    return {
        "id": row["id"],
        "item_type": row["item_type"],
        "source_page": row["source_page"],
        "title": row["title"],
        "language": row.get("language"),
        "filename": row.get("filename"),
        "analysis_id": row.get("analysis_id"),
        "input_snapshot": _row_snapshot(row),
        "created_at": str(row["created_at"]) if row.get("created_at") else None,
    }
