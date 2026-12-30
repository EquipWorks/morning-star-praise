# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Leo Song
"""The MCP server as an agent sees it: started as a program, over stdio."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest
from pptx import Presentation

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters, stdio_client  # noqa: E402

from app import mcp_server  # noqa: E402
from app.config import settings  # noqa: E402
from app.services import library_service, llm_service  # noqa: E402

LYRICS = "奇异恩典，何等甘甜\n我罪已得赦免\n\n前我失丧，今被寻回\n瞎眼今得看见"


def ask(server, tool: str, **arguments):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)
    return asyncio.run(go())


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "AGENT_OUTPUT_DIR", tmp_path / "decks")
    return tmp_path / "decks"


def test_starts_as_a_program_and_answers_over_stdio():
    server = stdio_client(StdioServerParameters(
        command=sys.executable, args=["-m", "app.cli", "mcp"],
        cwd=str(Path(__file__).resolve().parents[1]),
    ))
    result = ask(server, "preview_slides", lyrics=LYRICS)
    assert not result.is_error
    assert result.structured_content["warnings"] == []
    assert result.structured_content["slides"][0] == "奇异恩典，何等甘甜\n我罪已得赦免"


def test_creates_a_deck_inside_its_own_folder_only(folder):
    result = ask(mcp_server.mcp, "create_slides", title="../../恩典: 1", lyrics=LYRICS)
    assert not result.is_error
    saved = Path(result.structured_content["file"])
    assert saved.parent == folder
    assert len(Presentation(str(saved)).slides) == 3


def test_different_verse_counts_are_pointed_out(folder):
    for tool, title in (("preview_slides", {}), ("create_slides", {"title": "恩典"})):
        result = ask(mcp_server.mcp, tool, lyrics=LYRICS, translation="Amazing grace", **title)
        assert "2 verses and the translation has 1" in result.structured_content["warnings"][0]


def test_never_replaces_an_earlier_deck(folder):
    for _ in range(2):
        ask(mcp_server.mcp, "create_slides", title="恩典", lyrics=LYRICS)
    assert len(list(folder.iterdir())) == 2


@pytest.mark.parametrize("arguments", [
    {"lyrics": "  "},
    {"lyrics": LYRICS, "backgrounds": ["../../.env"]},
])
def test_bad_input_is_an_error_the_agent_can_read(folder, arguments):
    result = ask(mcp_server.mcp, "create_slides", title="x", **arguments)
    assert result.is_error
    assert result.content[0].text
    assert not folder.exists()


def test_no_tool_accepts_a_path_or_a_key():
    async def go():
        async with Client(mcp_server.mcp) as client:
            return (await client.list_tools()).tools
    names = {n for tool in asyncio.run(go()) for n in tool.input_schema.get("properties", {})}
    assert names == {
        "title", "title_en", "composer", "lyrics", "translation", "max_lines", "backgrounds", "panel",
    }


def test_starting_does_not_read_the_providers_keys():
    code = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **k: False\n"
        "import app.secrets as s; asked = []; read = s.get_secret\n"
        "s.get_secret = lambda key, *rest: asked.append(key) or read(key, *rest)\n"
        "import app.mcp_server; print(*asked)"
    )
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         cwd=Path(mcp_server.__file__).parents[1])
    asked = run.stdout.split()
    assert "BACKEND_PORT" in asked and not [name for name in asked if "API_KEY" in name]


def test_setup_check_uses_no_key_network_or_database(monkeypatch):
    used = []
    monkeypatch.setattr(llm_service, "_provider_api_key", lambda provider: used.append(provider) or "")
    monkeypatch.setattr(llm_service.urllib.request, "urlopen", lambda *a, **k: used.append(a))
    monkeypatch.setattr(library_service, "referenced_artifacts", lambda: used.append("database"))
    monkeypatch.setattr(library_service, "_readable", None)
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql://localhost/db")
    result = ask(mcp_server.mcp, "check_setup")
    assert not result.is_error
    assert {f["feature"] for f in result.structured_content["result"]} >= {"slides", "llm", "library"}
    assert used == []
