# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""MCP server that lets an AI agent on this computer make slides.

It talks over stdin/stdout to the program that started it and opens no port.
Tools take text, never file paths, and can only create new files in
``AGENT_OUTPUT_DIR``: an agent misled by something it read cannot use them to
read or replace the user's files. No tool calls an AI provider or sees a key.
"""
from __future__ import annotations

import shutil
import uuid
from typing import Annotated, Literal, TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app import optional
from app.config import settings
from app.services import deck_service
from app.services.background_service import list_default_backgrounds

mcp = MCPServer(
    "morning-star-praise",
    instructions=(
        "Makes editable PowerPoint slides from worship lyrics. Separate verses with a blank "
        "line. For two languages, give the translation with the same verses and line order. "
        "Call preview_slides and show the user the result before create_slides. Do not write "
        "or change lyrics unless the user asks."
    ),
)

Lyrics = Annotated[str, Field(description="Lyrics; a blank line between verses")]
Translation = Annotated[str, Field(description="Second language: same verses, same line order")]
MaxLines = Annotated[int, Field(ge=0, le=16, description="Lines per slide; 0 = automatic")]


class Preview(TypedDict):
    slides: list[str]
    warnings: list[str]  # to show the user


class SavedDeck(Preview):
    file: str


def _split(deck: deck_service.Deck) -> list[str]:
    try:
        return [slide.text for slide in deck_service.split_slides(deck)]
    except deck_service.DeckError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
def preview_slides(lyrics: Lyrics, translation: Translation = "", max_lines: MaxLines = 0) -> Preview:
    """Show the text of each lyric slide without creating a file."""
    deck = deck_service.Deck("", lyrics, translation, max_lines=max_lines)
    return {"slides": _split(deck), "warnings": deck_service.warnings(deck)}


@mcp.tool()
def create_slides(
    title: Annotated[str, Field(min_length=1, max_length=200)],
    lyrics: Lyrics,
    translation: Translation = "",
    title_en: Annotated[str, Field(max_length=200, description="Second title line")] = "",
    composer: Annotated[str, Field(max_length=200)] = "",
    max_lines: MaxLines = 0,
    backgrounds: Annotated[
        list[str], Field(max_length=50, description="Names from list_backgrounds; empty = landscapes")
    ] = [],  # noqa: B006 - read only
    panel: Annotated[Literal["dark", "light"], Field(description="Panel behind the text")] = "dark",
) -> SavedDeck:
    """Create an editable PPTX and return where it was saved."""
    deck = deck_service.Deck(
        title=title, lyrics=lyrics, translation=translation, title_en=title_en,
        composer=composer, max_lines=max_lines, backgrounds=tuple(backgrounds), padding_style=panel,
    )
    try:
        filename, slides = deck_service.save_deck(deck)
    except deck_service.DeckError as exc:
        raise ToolError(str(exc)) from exc
    # Not the app's output folder: that one is emptied when the app starts.
    settings.AGENT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    saved = settings.AGENT_OUTPUT_DIR / f"{deck_service.file_stem(title)}-{uuid.uuid4().hex[:6]}.pptx"
    shutil.move(settings.OUTPUT_DIR / filename, saved)
    return {
        "file": str(saved), "slides": [slide.text for slide in slides],
        "warnings": deck_service.warnings(deck),
    }


@mcp.tool()
def list_backgrounds() -> list[dict]:
    """List the bundled backgrounds. Videos make the file much larger."""
    return [
        {"name": bg.filename, "type": bg.media_type, "tags": bg.tags}
        for bg in list_default_backgrounds()
    ]


@mcp.tool()
def check_setup() -> list[dict]:
    """Show which parts of the app are installed and what the others need.

    Looks only at this computer. For AI models, keys and the database, ask the
    user to run: msp doctor"""
    return optional.report(check_services=False)
