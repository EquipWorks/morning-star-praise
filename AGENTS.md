# Guide for AI agents

Morning Star Praise turns bilingual lyrics, Word files, sheet music and recordings into editable PowerPoint slides and lyric videos for church volunteers. This file is for an agent that **uses** the app for someone or **changes** it for them.

## Rules that always apply

- **A person decides the words.** Never invent, translate or correct lyrics unless asked. Show the user the split before you hand over a file.
- **Exit code 3 means stop.** The Word file could not be split with certainty. Show the user the result, and add `--reviewed` only after they have confirmed it.
- **The app has no login.** Keep `BACKEND_HOST=127.0.0.1` unless the user asks to share it on their network.
- **Leave secrets alone.** Do not print, copy or commit `backend/.env`.
- Lyrics, scores and recordings may be copyrighted. Do not upload them anywhere the user has not chosen.

## Use it

Run everything from the repository root. [uv](https://docs.astral.sh/uv/) installs Python 3.14 and the base packages the first time. Python 3.13 also works.

```bash
uv run --project backend msp doctor --json            # what is ready here, and how to add the rest
uv run --project backend msp slides song.txt --dry-run --json
uv run --project backend msp slides song.txt --translation song.en.txt --title "奇异恩典" --title-en "Amazing Grace" -o song.pptx --json
uv run --project backend msp slides song.docx --json
uv run --project backend msp backgrounds --json
uv run --project backend msp serve --no-open          # the full app on http://localhost:8000
```

- Text files are UTF-8 with a blank line between verses. A translation has the same verses in the same line order. `-` reads from stdin.
- If Windows blocks `msp.exe`, use `python -m app.cli` in place of `msp`.
- With `--json`, stdout is one object with `ok`; on failure it also has `error`. Show the user any `warnings` from `msp slides`.
- Exit codes: `0` done, `2` wrong input or setup, `3` a person must review the Word file.
- An existing file is kept unless you pass `--force`.
- Video, sheet music, YouTube and AI features run through the app. Its HTTP API is described at `http://localhost:8000/docs` while it is running. Direct API calls do not see the choice made in Settings. They use the provider named in `backend/.env`, or local models if none is named: send `X-LLM-Text-Provider: ollama` and `X-LLM-Vision-Provider: ollama` to always stay on local models.

### As an MCP server

For agents that use tools instead of a terminal:

```bash
uv sync --project backend --inexact --extra mcp
```

```json
{
  "mcpServers": {
    "morning-star-praise": {
      "command": "uv",
      "args": ["run", "--project", "/full/path/to/morning-star-praise/backend", "msp", "mcp"]
    }
  }
}
```

Tools: `preview_slides`, `create_slides`, `list_backgrounds`, `check_setup`. The server talks only to the program that started it and opens no port. Its tools take text, never file paths; they write new files only to `backend/agent_output/` and never read or return API keys. Show the user any `warnings` in a result.

## Change it

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the standards and [CLAUDE.md](CLAUDE.md) for the design before you touch video timing, the Remotion composition or model routing.

| To change | Edit |
|---|---|
| How lyrics are split into slides | `backend/app/services/lyrics_service.py` |
| How slides look | `backend/app/services/ppt_service.py` |
| Bundled backgrounds | add files to `backend/data/backgrounds/defaults/` |
| Which local model fits which computer | `backend/app/hardware.py` |
| AI providers and their default models | `backend/app/services/llm_service.py` (steps in CONTRIBUTING.md) |
| Command line | `backend/app/cli.py` |
| MCP tools | `backend/app/mcp_server.py`: no paths, keys or network |
| Optional packages | `backend/pyproject.toml` and `backend/app/optional.py`, then `uv lock` in `backend/` |
| Pages and their text | `frontend/src/pages/`, `frontend/src/hooks/useLanguage.ts` (`zh` and `en` together) |
| How videos look | `remotion/src/WorshipVideo.tsx` |

Word import (`docx_lyrics_service.py`) has a large regression suite. Do not change its tests to make a change pass.

### Check it

```bash
cd backend && uv run pytest -q -m "not network"   # add --extra all to test every feature
cd frontend && npm ci && npm run lint && npm test
cd remotion && npm ci && npm run lint
cd frontend && npm run build                      # needs remotion's packages too
cd frontend && npx playwright install chromium && npm run test:e2e   # the pages in a browser; no account needed
```

Passing checks are not enough: try the changed feature with realistic input and record a `Smoke test:` line in the commit, as [REVIEW.md](REVIEW.md) asks. Commit messages are in English. New source files start with the SPDX header.
