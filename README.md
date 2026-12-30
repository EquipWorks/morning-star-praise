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

You need:

- macOS or Linux (Windows through WSL is untested)
- Python 3.11 and Node.js 20 or newer
- `ffmpeg`, and Chrome or Chromium for video rendering
- `poppler`, for PDF sheet music
- PostgreSQL 14 or newer, only for the Songs Library
- Ollama, only for local text and vision models

**1. Install the system packages.** On macOS:

```bash
brew install ffmpeg poppler postgresql@18
brew services start postgresql@18
createdb ppt_maker
```

On Linux, install `ffmpeg`, `poppler-utils`, and PostgreSQL with your package manager.

**2. Get the code and start the backend.** It runs at [127.0.0.1:8000](http://127.0.0.1:8000).

```bash
git clone https://github.com/EquipWorks/morning-star-praise.git
cd morning-star-praise/backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

The first audio analysis downloads the Whisper model. The default, `medium` with `int8`, is meant for a 16 GB laptop. Choose a smaller model in `.env` if memory is limited.

**3. In a second terminal, install the video renderer and start the site.** Open [localhost:5173](http://localhost:5173).

```bash
cd morning-star-praise/remotion
npm install
cd ../frontend
npm install
npm run dev
```

**After that, one command starts everything** from the repository root:

```bash
./praise.sh
```

It uses `backend/.venv`, tries to start a local PostgreSQL, opens ports 8000 and 5173, and writes logs to `.dev-logs/`. Press `Ctrl+C` to stop.

**To keep it running on a Mac,** install it as a user service. It needs no `sudo` and starts again after login.

```bash
./scripts/morning-star-service.sh install
```

The same script takes `status`, `restart`, `logs`, `stop`, `start`, and `uninstall`.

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

Rebuild falls back to Crop when `homr` or Verovio is unavailable. The optional `homr` needs Python 3.11. `oemer`, installed with `backend/requirements.txt`, is the local fallback for finding staff lines.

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

Copy `backend/.env.example` to `backend/.env` and fill in only the services you use.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection for Songs Library records |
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
| `OLLAMA_BASE_URL` | Ollama OpenAI-compatible endpoint, normally `http://localhost:11434/v1` |
| `OLLAMA_TEXT_MODEL` / `OLLAMA_VISION_MODEL` | Default local text and vision models |
| `WHISPER_MODEL` | Local speech model; defaults to `medium` |
| `WHISPER_COMPUTE_TYPE` | Whisper compute type; defaults to `int8` |
| `WHISPER_CPU_THREADS` / `WHISPER_NUM_WORKERS` | Local transcription concurrency controls |
| `REMOTION_BROWSER_EXECUTABLE` | Optional absolute path to Chrome/Chromium; macOS Chrome is auto-detected |

An example with Ollama:

```bash
ollama pull qwen3.5:4b
ollama pull qwen3-vl:4b
```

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
./.venv/bin/python -m pytest -q

cd ../frontend
npm run lint
npm run build

cd ../remotion
npm run lint
```

One backend test reads live YouTube captions. It needs the internet and can fail when YouTube is unavailable, so report it separately. Passing checks do not replace the smoke test. Try the page or endpoint you changed with realistic input, and write in the pull request what you put in, what came out, and one nearby feature you checked.

## Security

Please report a security problem privately, through [GitHub's private report form](https://github.com/EquipWorks/morning-star-praise/security/advisories/new), not in a public issue.

## License

GNU General Public License v3.0 or later (`GPL-3.0-or-later`). See [`LICENSE`](LICENSE).

Copyright (C) 2026 Leo Song.

## About EquipWorks

Morning Star Praise is a project of [EquipWorks](https://equipworks.org), an AI-native Christian technology ministry that equips churches, Christian ministries, and individuals with free and open-source technology to serve God’s Kingdom. EquipWorks is in its organizational formation stage.

[All projects](https://equipworks.org/portfolio) · [How we work](https://equipworks.org/how-we-work) · [Get involved](https://equipworks.org/get-involved)
