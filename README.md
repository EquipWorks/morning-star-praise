<p align="center">
  <a href="https://equipworks.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/EquipWorks/.github/main/banners/morning-star-praise-dark.webp">
      <img src="https://raw.githubusercontent.com/EquipWorks/.github/main/banners/morning-star-praise-light.webp" width="100%" alt="Morning Star Praise, an EquipWorks project">
    </picture>
  </a>
</p>

# Morning Star Praise: worship slides and lyric videos

<p align="center"><b>English</b> · <a href="README.zh.md">简体中文</a></p>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#what-it-does">What it does</a> ·
  <a href="CONTRIBUTING.md">Contributing</a> ·
  <a href="https://equipworks.org">EquipWorks</a>
</p>

[![License: GPL v3 or later](https://img.shields.io/badge/license-GPL--3.0--or--later-317c67?labelColor=143c35)](LICENSE)
[![English and Chinese](https://img.shields.io/badge/interface-English%20%2B%20%E4%B8%AD%E6%96%87-317c67?labelColor=143c35)](README.zh.md)
[![Runs on your own computer](https://img.shields.io/badge/runs%20on-your%20own%20computer-317c67?labelColor=143c35)](#quick-start)
[![Backend: FastAPI](https://img.shields.io/badge/backend-FastAPI-416889?labelColor=143c35)](https://fastapi.tiangolo.com/)
[![Video: Remotion](https://img.shields.io/badge/video-Remotion-416889?labelColor=143c35)](https://www.remotion.dev/)

**Turns reviewed lyrics, Word files, sheet music, and recordings into editable worship slides and synchronized lyric videos, on your worship team's own computer.**

## Who it's for

Worship teams and church media volunteers who regularly prepare multilingual lyrics, slides, or videos, and want a repeatable workflow without giving up editorial control. The software extracts, splits, lays out, and times. A person confirms the final lyrics, structure, backgrounds, and timing.

## What it does

| Workflow | What it does |
|---|---|
| Word Lyrics | Imports bilingual `.docx` files by fixed rules, shows how sure it is and how much of the source it placed, asks a person to review anything unresolved, and exports a tidy `_v2.docx`. |
| Slides | Creates editable 16:9 PowerPoint files with separate title details, bilingual lyrics, page numbers, reusable backgrounds, and optional score images. |
| Sheet Music | Redraws clean notation, crops the original scan, or lets a vision model find the score. |
| Worship Video | Analyzes a recording, works out the order actually sung, lets you adjust the timing and background of each slide, then renders a 1080p MP4 and an SRT. |
| Local Drafts | Keeps forms, files, analysis, timing, and results while you move between pages, until you choose Clear. |
| Songs Library | Stores finished slides and videos, with snapshots you can resume, when PostgreSQL is available. |

You can also paste lyrics, or extract them from YouTube, PowerPoint, images, and PDFs.

**Your confirmed lyrics stay in charge.** Audio transcription is used only to find when the supplied lyrics are sung. The words in slides, video frames, and subtitles come from the lyrics you reviewed, so a transcription error never becomes the published text.

### Pages

- **Lyrics:** import, review, tidy, and hand off bilingual Word lyrics.
- **Slides:** format lyrics in one or two languages and generate a PPTX.
- **YouTube:** take lyrics from captions or video frames.
- **Sheet Music:** read lyrics from a score and cut it into sections for slides.
- **Video:** analyze audio, adjust timing, preview, render, and render again.
- **Songs:** reopen saved slides and videos.
- **Settings:** save layout defaults in this browser and choose local or cloud models.

## Quick start

Works on Windows, macOS, and Linux. Install two things first:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which brings the right Python with it
- [Node.js](https://nodejs.org) 22 or newer

Then download the code ([ZIP](https://github.com/EquipWorks/morning-star-praise/archive/refs/heads/main.zip) or `git clone`), open a terminal in its folder, and run:

```bash
uv run --project backend msp serve
```

If Windows blocks `msp.exe`, use `uv run --project backend python -m app.cli serve` instead.

Your browser opens [localhost:8000](http://localhost:8000). The first start installs what it needs and builds the pages; later starts take a few seconds. Press `Ctrl+C` to stop. This is enough for lyrics, Word files, and PowerPoint slides. It needs no account, API key, or database.

### Add what you need

Each part is optional. Stop the app, run the command in the same folder, and start it again.

| To use | Run | Also install |
|---|---|---|
| Lyric videos | `uv sync --project backend --inexact --extra video`<br>`npm ci --prefix remotion` | |
| Sheet music cropping | `uv sync --project backend --inexact --extra sheet` | `poppler`, for PDF scores |
| Harder scans | `uv sync --project backend --inexact --extra sheet-omr` | |
| YouTube lyrics | `uv sync --project backend --inexact --extra youtube` | `ffmpeg` |
| Translation and reading images | `uv sync --project backend --inexact --extra llm` | [Ollama](https://ollama.com), or an API key |
| Songs Library | `uv sync --project backend --inexact --extra library` | PostgreSQL 14 or newer |

`--extra all` installs every Python part at once. To see which parts are ready on your computer and what the others still need, run:

```bash
uv run --project backend msp doctor
```

### On a computer with little memory

The base install takes about 60 MB instead of about 940 MB for everything, not counting the bundled backgrounds. Speech and AI models are chosen to fit your memory:

| Memory | Local AI model (Ollama) | Download | Speech model for videos |
|---|---|---|---|
| Less than 12 GB | `qwen3.5:2b` | 2.7 GB | Whisper `small` |
| 12 GB or more | `qwen3.5:4b` | 3.3 GB | Whisper `medium` |
| 24 GB or more | `qwen3.5:9b` | 6.6 GB | Whisper `medium` |
| 56 GB or more | `qwen4:35b-a3b` | 37 GB | Whisper `medium` |

**Why not Qwen4 for everyone?** In December 2026 Ollama offers Qwen4 in one size only, 37 GB. Smaller computers get Qwen3.5, the newest generation with small models that also read images. `msp doctor` and Settings show the right `ollama pull` command. If you already use another model, it keeps working, and a model you choose yourself always wins.

What we measured on one desktop computer, using only 4 processor threads and no graphics card. An older laptop will be slower:

| Task | Model | Time | Peak memory |
|---|---|---|---|
| Read the lyrics from a simple two-language test page | Qwen3.5 2B / 4B | 46 s / 66 s | 3.1 GB / 4.2 GB |
| Translate two short verses | Qwen3.5 2B / 4B | 9 s / 15 s | 3.1 GB / 4.2 GB |
| Find the timing of a 2.5-minute hymn | Whisper `small` / `medium` | 19 s / 74 s | 0.7 GB / 2.5 GB |

Both Qwen sizes read the test page, which we drew ourselves, correctly. Real scans are harder. The 2B model translates poorly: it left out a verse. With 8 GB, try the 4B model with other programs closed (choose it in Settings), translate by hand, or use a cloud model, and always check the result. For the 4B model we used a build of the same size from Hugging Face. The memory limits for the 9B and Qwen4 models come from their download size, not from a measurement.

### Updating

Get the new code, then run your `uv sync` commands from the table again. If you make videos, also run `npm ci --prefix remotion` again. `msp serve` updates everything else itself.

### Other ways to run it

- **From the command line,** without the web pages or Node.js: `uv run --project backend msp slides song.txt -o song.pptx`. Add `--help` for all options.
- **On your network:** the app has no login, so it listens only on your own computer. To let other devices use it, set `BACKEND_HOST=0.0.0.0` in `backend/.env`, and do this only on a network you trust.
- **With separate development servers** on macOS or Linux: see [`CONTRIBUTING.md`](CONTRIBUTING.md), then run `./praise.sh`.
- **As a service on a Mac:** `./scripts/morning-star-service.sh install`, after the same setup. It starts again after login. The script also takes `status`, `restart`, `logs`, `stop`, `start`, and `uninstall`.
- **Updating an older pip install:** activate your environment in `backend/` and run `pip install -r requirements.txt` again. It still installs everything.

## Use it with your own AI agent

Claude Code, Codex, and other agents can make slides for you or adapt the project to your church. Open this folder in your agent and ask, for example: "Make slides from song.docx with a light panel." [`AGENTS.md`](AGENTS.md) gives it the commands, the rules, and the places to change.

Agents without a terminal can use the optional MCP server, which offers the slide tools only. It opens no network port, does not read files, and never sees your API keys. Setup is in [`AGENTS.md`](AGENTS.md#as-an-mcp-server).

## In detail

### Word lyrics

The **Lyrics** page takes one `.docx` file of up to 10 MB and reads it on your computer. It understands common bilingual hymn layouts:

- Chinese and English in separate blocks, or alternating by stanza or by line
- two-column and stanza tables
- Word's automatic numbering, line and page breaks, hyperlinks, tracked insertions, and text boxes
- verses with or without labels, verse numbers of several digits, repeated or referenced refrains, and a final `Amen`.

Each import shows the chosen layout, the alternatives, a confidence level, how many pieces were placed, and any text that was not. A person must review a low-confidence or incomplete result before it can be copied, exported, or sent on. Refrains are written out after each verse, and `Amen` appears once at the end.

### Slides and sheet music

Presentations are 16:9 with editable text boxes. Chinese and English titles, collection names, and composers stay separate, so you can move them in PowerPoint. The two languages can have their own font size and line spacing.

| Sheet mode | How it works | Best for |
|---|---|---|
| Rebuild | `homr` reads the score, then MusicXML and Verovio draw it again | Printed music that would look better as clean notation |
| Crop | Finds the staff lines on your computer and cuts out the original pixels | Keeping the exact scan, with its printed lyrics |
| AI Crop | A vision model finds the score regions | Complex pages where Crop is not enough |

Rebuild falls back to Crop when `homr` or Verovio is unavailable. The optional `homr` needs Python 3.11. `oemer`, in the optional `sheet-omr` part, is the local fallback for finding staff lines.

### Video timing

1. **Analyze.** `faster-whisper` transcribes the timing on your computer, matches your stanzas to the performance, writes out repeats, and saves the plan.
2. **Adjust.** Preview the video, change when each slide starts, set a cue from the playhead, or choose another background for the title or any lyric slide.
3. **Render.** Create the MP4 and SRT from the saved plan. Rendering again does not transcribe the audio again.

A lyric slide is fully visible half a second before the singing starts. After a gap of more than eight seconds, the next slide appears five seconds early. Subtitles and karaoke highlighting follow the actual singing. Your changes stay within the length of the audio and in order.

You can also search and filter image and video backgrounds, keep one background for each verse and chorus group, show page numbers or the score, add motion to still backgrounds, and add a three-second end slide.

### Local or cloud models

Slides, and videos from supplied lyrics, need no API key. Reading lyrics from images, translation, and some image analysis use a model you choose:

| Mode | Models | Where the data goes |
|---|---|---|
| Local | Ollama models chosen in Settings | It stays on your computer |
| API | OpenAI, Anthropic, Gemini, MiniMax, Qwen, or GLM | The text or image for that request goes to the provider you chose |

The browser sends only the names of the provider and model. API keys stay on the server, and Settings offers only providers that have a key.

### Configuration

The app runs without any configuration. To change something, copy `backend/.env.example` to `backend/.env` and fill in only what you use.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection for Songs Library records |
| `BACKEND_HOST` / `BACKEND_PORT` | Where the app listens; defaults to `127.0.0.1` and `8000` |
| `FRONTEND_URL` | Allowed frontend origin; defaults to `http://localhost:5173` |
| `LLM_TEXT_PROVIDER` | `openai`, `anthropic`, `gemini`, `minimax`, `qwen`, `glm`, `ollama`, or empty |
| `LLM_VISION_PROVIDER` | Provider used for OCR and image analysis |
| `LLM_TEXT_MODEL` / `LLM_VISION_MODEL` | Optional provider-specific model overrides |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `GOOGLE_API_KEY` | Gemini API key |
| `MINIMAX_API_KEY` | MiniMax API key |
| `DASHSCOPE_API_KEY` | Qwen / Alibaba DashScope API key |
| `ZHIPU_API_KEY` | GLM / Zhipu API key |
| `OLLAMA_BASE_URL` | Ollama OpenAI-compatible endpoint, normally `http://127.0.0.1:11434/v1` |
| `OLLAMA_TEXT_MODEL` / `OLLAMA_VISION_MODEL` | Local text and vision models; blank picks one that fits your computer |
| `OLLAMA_REASONING_EFFORT` | How much local models think first; defaults to `none`, which is faster |
| `WHISPER_MODEL` | Local speech model; `auto` picks `small` or `medium` by memory |
| `WHISPER_COMPUTE_TYPE` | Whisper compute type; defaults to `int8` |
| `WHISPER_CPU_THREADS` / `WHISPER_NUM_WORKERS` | Local transcription concurrency controls |
| `REMOTION_BROWSER_EXECUTABLE` | Optional absolute path to Chrome/Chromium; macOS Chrome is auto-detected |

Keep `.env` out of version control. API keys never belong in commits, browser storage, screenshots, or issue reports.

### Built with

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python 3.11, `faster-whisper`, `python-pptx`, `python-docx`, `yt-dlp` |
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4 |
| Video | Remotion 4. One composition serves command-line rendering, the browser player, and Remotion Studio |
| Storage | Files for drafts and results, `sessionStorage` and `localStorage` in the browser, and an optional PostgreSQL library |

```text
.
├── backend/
│   ├── app/routers/       HTTP endpoints
│   ├── app/services/      DOCX, OCR, PPT, alignment, video, and library logic
│   ├── data/              bundled background assets
│   └── tests/             backend and parser regression tests
├── frontend/
│   └── src/
│       ├── pages/         workflow pages
│       ├── components/    PPT, video, layout, and shared UI
│       ├── hooks/         language, drafts, files, settings, and resume state
│       └── utils/         cross-page handoff helpers
├── remotion/              shared worship-video composition
├── scripts/               local service and background maintenance scripts
├── praise.sh              development launcher
├── AGENTS.md              guide for AI agents
├── CONTRIBUTING.md        contribution workflow and standards
├── REVIEW.md              mandatory review and smoke-test rules
└── CLAUDE.md              architecture notes
```

## Copyright and privacy

- You are responsible for permission to project or share copyrighted lyrics, sheet music, recordings, and the media you make from them.
- Uploaded files, results, and drafts stay on your computer, unless you choose a cloud model for that request.
- Drafts stay when you change pages. **Clear current content** removes the draft and any analysis files that nothing else uses.
- Large speech, score, and vision models can need more memory than a small computer has. Choose smaller ones when needed.

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before you start a larger change, and follow the review and smoke test in [`REVIEW.md`](REVIEW.md). [`CLAUDE.md`](CLAUDE.md) explains the design: the shared Remotion composition, audio plans, model routing, and file cleanup.

Run these checks before you open a pull request:

```bash
cd backend
uv run --extra all pytest -q

cd ../remotion
npm ci
npm run lint

cd ../frontend
npm ci
npm run lint
npm run build
```

One backend test reads live YouTube captions. It needs the internet and can fail when YouTube is unavailable, so report it separately, or leave it out with `-m "not network"`, as the automatic checks on GitHub do. Passing checks do not replace the smoke test. Try the page or endpoint you changed with realistic input, and write in the pull request what you put in, what came out, and one nearby feature you checked.

## Security

Please report a security problem privately, through [GitHub's private report form](https://github.com/EquipWorks/morning-star-praise/security/advisories/new), not in a public issue.

## License

GNU General Public License v3.0 or later (`GPL-3.0-or-later`). See [`LICENSE`](LICENSE).

Copyright (C) 2026 Leo Song.

## About EquipWorks

Morning Star Praise is a project of [EquipWorks](https://equipworks.org), an AI-native Christian technology ministry that equips churches, Christian ministries, and individuals with free and open-source technology to serve God’s Kingdom. EquipWorks is in its organizational formation stage.

[All projects](https://equipworks.org/portfolio) · [How we work](https://equipworks.org/how-we-work) · [Get involved](https://equipworks.org/get-involved)
