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
| Sheet Music | Crops the score from the original scan, or lets a vision model find it. Can redraw clean notation with [extra tools](#slides-and-sheet-music) that are not part of the install. |
| Worship Video | Analyzes a recording, works out the order actually sung, lets you adjust the timing and background of each slide, then renders a 1080p MP4 and an SRT. |
| Local Drafts | Keeps forms, files, analysis, and timing while you move between pages, until you choose Clear. Download finished files right away; [old ones are deleted](#copyright-and-privacy). |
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

Works on Windows, macOS, and Linux ([what we tested](#what-we-tested)). Install two things first:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which brings the right Python with it
- [Node.js](https://nodejs.org) 22.12 or newer

Then [download the ZIP](https://github.com/EquipWorks/morning-star-praise/archive/refs/heads/main.zip) and unzip it, or run `git clone https://github.com/EquipWorks/morning-star-praise.git`. Open a terminal in the new folder and run:

```bash
uv run --project backend msp serve
```

If Windows blocks `msp.exe`, use `uv run --project backend python -m app.cli serve` instead.

Your browser opens [localhost:8000](http://localhost:8000). The app opens in Chinese: choose **EN** at the bottom of the page. The first start needs the internet to install what it needs and build the pages; later starts take a few seconds. Press `Ctrl+C` to stop. This is enough for lyrics, Word files, and PowerPoint slides. It needs no account, API key, or database.

### Add what you need

Each part is optional. Stop the app, run the command in the same folder, and start it again.

| To use | Run | Also needed |
|---|---|---|
| Lyric videos | `uv sync --project backend --inexact --extra video`<br>`npm ci --prefix remotion` | |
| Sheet music cropping | `uv sync --project backend --inexact --extra sheet` | [poppler](#ffmpeg-and-poppler), for PDF scores |
| Harder scans | `uv sync --project backend --inexact --extra sheet-omr` | |
| YouTube lyrics | `uv sync --project backend --inexact --extra youtube` | Nothing for subtitles. To read Chinese lyrics from the video picture: Node.js, [ffmpeg](#ffmpeg-and-poppler), and the AI part below |
| Translation and reading images | `uv sync --project backend --inexact --extra llm` | [Ollama or an API key](#set-up-an-ai-model). To read PDFs, also the sheet music part and poppler |
| Songs Library | `uv sync --project backend --inexact --extra library` | [A PostgreSQL database](#database) |

If PowerShell says that running scripts is disabled, use `npm.cmd` in place of `npm`. `--extra all` installs every Python part at once. To see which parts are ready on your computer and what the others still need, run:

```bash
uv run --project backend msp doctor
```

**Try it before you need it.** The first start, the first analysis, and the first video each download more, so do them once ahead of time with a good connection.

#### ffmpeg and poppler

| System | Command |
|---|---|
| Windows | `winget install Gyan.FFmpeg`<br>`winget install oschwartz10612.Poppler` |
| macOS, with [Homebrew](https://brew.sh) | `brew install ffmpeg poppler` |
| Ubuntu or Debian | `sudo apt install ffmpeg poppler-utils` |

Open a new terminal afterwards. Slides with a moving background also use ffmpeg: without it, PowerPoint shows a plain dark picture until the background plays.

#### Set up an AI model

Install the AI part from the table first. Then choose one:

- **On your own computer:** install [Ollama](https://ollama.com) and start it. Run `msp doctor` as shown above, then the `ollama pull` command it gives you. The app uses this mode unless you change it.
- **In the cloud:** copy `backend/.env.example` to `backend/.env`, add your API key, and restart the app. In **Settings**, choose API mode, pick a provider for text and one for vision, and save. Adding a key alone is not enough. The provider may charge you.

In the web pages, your choice in Settings comes before the providers in `backend/.env`.

#### Database

Only the Songs Library needs one.

1. Install [PostgreSQL](https://www.postgresql.org/download/) 14 or newer and start it.
2. Create an empty database called `ppt_maker`, in pgAdmin or with `createdb -U postgres ppt_maker`.
3. Copy `backend/.env.example` to `backend/.env` if you have not yet, and add this line with your own user name and password:

   ```text
   DATABASE_URL=postgresql://postgres:your-password@127.0.0.1:5432/ppt_maker
   ```

4. Restart the app. It creates the tables itself.

If the app cannot read the database, it keeps all old results instead of cleaning them up, because saved songs may need them. `msp doctor` tells you. If you do not use the Songs Library, remove the `DATABASE_URL` line and restart; the usual cleanup then starts again.

### Memory and download size

On disk, the Python packages take about 60 MB for slides only and about 940 MB for everything. Not included in that (sizes measured on Windows):

- the bundled backgrounds (about 190 MB) and the packages for the web pages (about 230 MB)
- for videos: the renderer's packages (about 680 MB), a browser that Remotion downloads for the first video (about 300 MB; on a Mac the app uses Chrome if you have it), and the speech model
- for harder scans: about 220 MB of model files on first use
- AI models.

Speech and AI models are chosen to fit your memory:

| Memory | Local AI model (Ollama) | Download | Speech model for videos | Download |
|---|---|---|---|---|
| Less than 12 GB | `qwen3.5:2b` | 2.7 GB | Whisper `small` | 0.5 GB |
| 12 GB or more | `qwen3.5:4b` | 3.3 GB | Whisper `medium` | 1.5 GB |
| 20 GB or more | `qwen3.5:9b` | 6.6 GB | Whisper `medium` | 1.5 GB |
| 28 GB or more | `qwen3.8:27b` | 18 GB | Whisper `medium` | 1.5 GB |
| 56 GB or more | `qwen4:35b-a3b` | 37 GB | Whisper `medium` | 1.5 GB |

So a computer sold with 24 GB gets the 9B model, and one with 32 GB gets Qwen3.8. The limits are a little lower because computers often report less memory than they were sold with.

**Why not the newest model for everyone?** In December 2026 Ollama offers Qwen4 and Qwen3.8 in one size each, 37 GB and 18 GB. Only Qwen3.5 has small models that also read images. `msp doctor` and Settings show the right `ollama pull` command. A model you choose in Settings or `backend/.env` always wins. If you have downloaded another model, choose it in Settings: when the app finds nothing that suits your memory, it lists what you have with a **Use this model** button.

What we measured on one desktop computer, first with only 4 processor threads and no graphics card, then with an RTX 5090. An older laptop will be slower:

| Model | Translate two short verses | Read a two-language test page | Peak memory |
|---|---|---|---|
| **Processor only** | | | |
| Qwen3.5 2B | 9 s, left out a verse | 37 s | 3.1 GB |
| Qwen3.5 4B | 15 s | 54 s | 4.2 GB |
| Qwen3.5 9B | 26 s | 82 s | 7.2 GB |
| Qwen3.8 27B | 82 s | 218 s | 19.1 GB |
| **Graphics card** | | | |
| Qwen3.5 9B | 0.5 s | 1.2 s | 6.9 GB on the card |
| Qwen3.8 27B | 1.0 s | 1.6 s | 17.8 GB on the card |

| Find the timing of a 2.5-minute hymn, processor only | Time | Peak memory |
|---|---|---|
| Whisper `small` | 19 s | 0.7 GB |
| Whisper `medium` | 74 s | 2.5 GB |

- Times leave out loading the model, which takes seconds to half a minute the first time.
- **Reading pages in two languages:** we drew four such pages and had each model read them up to ten times. Both languages were complete and correct in 39 of 40 tries with Qwen3.8, 33 of 40 with the 9B model, 18 of 20 with Qwen4, 20 of 40 with 4B, and only 11 of 40 with 2B, which left out a whole language 14 times. With several verses in two languages stacked under the notes, 9B and Qwen4 can also put lines in the wrong verse.
- So use 9B or larger for pages in two languages, and always check the lyrics and translations. Real scans are harder than our pages.
- **On a 32 GB computer without a strong graphics card, Qwen3.8 is accurate but slow:** more than a minute for two verses and three to four minutes for a page. Close other large programs first. If that is too slow, download `qwen3.5:9b` and choose it in Settings.
- With 8 GB, the 2B model translates poorly. Try the 4B model with other programs closed (choose it in Settings), translate by hand, or use a cloud model.
- The 9B and 27B processor times were taken while the computer was busy with other work, so they may be somewhat high. For the 4B model we used a build of the same size from Hugging Face. Qwen4 was tried on this computer, but its memory use was not measured; its limit comes from the download size.

### Updating

1. Get the new code: run `git pull`, or download and unzip the new ZIP.
2. A new ZIP gives you a new folder. Copy these from the old one if they exist: `backend/.env`, `backend/output`, `backend/agent_output`, `backend/uploads`, and your own backgrounds, the files starting with `custom_` in `backend/data/backgrounds/defaults`. They keep working, but the names and tags you gave them are not copied.
3. Run your `uv sync` commands from the table again. If you make videos, also run `npm ci --prefix remotion` again. `msp serve` updates everything else itself.
4. If you used the app at `localhost:5173` before, it now opens at `localhost:8000`, and the browser keeps your settings separately for each address. **Choose your models and defaults again in Settings.** To see the old ones, or use the old address from now on, start the app with `uv run --project backend msp serve --port 5173`. An unfinished draft is only in the browser tab where you made it, so finish it before you update.
5. If `DATABASE_URL` is in your `backend/.env`, install the Songs Library part, or remove the line if you do not use it. Otherwise old results are never cleaned up.

### Other ways to run it

- **From the command line,** without the web pages or Node.js: `uv run --project backend msp slides song.txt -o song.pptx`. `song.txt` is UTF-8 text with a blank line between verses. Add `--help` for all options.
- **On your network:** the app has no login, so it listens only on your own computer. To let other devices use it, set `BACKEND_HOST=0.0.0.0` in `backend/.env`, and do this only on a network you trust.
- **With separate development servers** on macOS or Linux: see [`CONTRIBUTING.md`](CONTRIBUTING.md), then run `./praise.sh`.
- **As a service on a Mac:** `./scripts/morning-star-service.sh install`, after the same setup. It starts again after login. The script also takes `status`, `restart`, `logs`, `stop`, `start`, and `uninstall`.
- **Updating an older pip install:** activate your environment in `backend/` and run `pip install -r requirements.txt` again. It still installs everything.

## Use it with your own AI agent

Claude Code, Codex, and other agents can make slides for you or adapt the project to your church. Open this folder in your agent and ask, for example: "Make slides from song.docx with a light panel." [`AGENTS.md`](AGENTS.md) gives it the commands, the rules, and the places to change.

Agents without a terminal can use the optional MCP server, which offers the slide tools only. It opens no network port, accepts no file paths, and never gives your API keys to the agent. Setup is in [`AGENTS.md`](AGENTS.md#as-an-mcp-server).

## In detail

### Word lyrics

The **Lyrics** page takes one `.docx` file of up to 10 MB and reads it on your computer. It understands common bilingual hymn layouts:

- Chinese and English in separate blocks, or alternating by stanza or by line
- two-column and stanza tables
- Word's automatic numbering, line and page breaks, hyperlinks, tracked insertions, and text boxes
- verses with or without labels, verse numbers of several digits, repeated or referenced refrains, and a final `Amen`.

Each import shows the chosen layout, the alternatives, a confidence level, how many pieces were placed, and any text that was not. A person must review a low-confidence or incomplete result before it can be copied, exported, or sent on. Refrains are written out after each verse, and `Amen` appears once at the end.

### Slides and sheet music

Presentations are 16:9 with editable text boxes. Chinese and English titles, collection names, and composers stay separate, so you can move them in PowerPoint. The two languages can have their own font size.

| Sheet mode | How it works | Best for |
|---|---|---|
| Rebuild (扒谱) | `homr` reads the score, then Verovio draws it again. **Not part of the install** | Printed music that would look better as clean notation |
| Crop (截图) | Finds the staff lines on your computer and cuts out the original pixels | Keeping the exact scan, with its printed lyrics |
| AI Crop (截图 (AI)) | A vision model finds the score regions | Complex pages where Crop is not enough |

The buttons for these modes are in Chinese only. Rebuild is chosen at first, but it needs `homr`, Verovio, and CairoSVG, which no command above installs. Without them it crops the original scan instead, so nothing breaks. `oemer`, in the optional `sheet-omr` part, helps to find staff lines that Crop misses.

### Video timing

1. **Analyze.** `faster-whisper` transcribes the timing on your computer, matches your stanzas to the performance, writes out repeats, and saves the plan.
2. **Adjust.** Preview the video, change when each slide starts, set a cue from the playhead, or choose another background for the title or any lyric slide.
3. **Render.** Create the MP4 and SRT from the saved plan. Rendering again does not transcribe the audio again.

Each lyric slide is fully visible half a second before it is sung. You can change this on the Video page, from 0 to 30 seconds. Subtitles and karaoke highlighting follow the actual singing. Your changes stay within the length of the audio and in order.

You can also search and filter image and video backgrounds, keep one background for each verse and chorus group, show page numbers or the score, give each language its own font size and line spacing, add motion to still backgrounds, and add a three-second end slide.

### Local or cloud models

Slides, and videos from supplied lyrics, need no API key. YouTube features connect to YouTube, and making a video loads a font from Google Fonts. Reading lyrics from images, translation, and some image analysis use a model you choose:

| Mode | Models | Where the data goes |
|---|---|---|
| Local | Ollama models chosen in Settings | It goes only to your Ollama, normally on this computer. Ollama also offers [cloud models](https://docs.ollama.com/cloud), which need an account and run on its servers |
| API | OpenAI, Anthropic, Gemini, MiniMax, Qwen, or GLM | The text or image for that request goes to the provider you chose, which may charge for it |

When Gemini is your vision provider, it also widens uploaded backgrounds that are not 16:9. Otherwise this happens on your computer. To choose a model, the browser sends only the names of the provider and model, never a key. API keys stay on the server, and Settings offers only providers that have a key.

### Configuration

The app runs without any configuration. To change something, copy `backend/.env.example` to `backend/.env` and fill in only what you use.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection for the Songs Library; see [Database](#database) |
| `BACKEND_HOST` / `BACKEND_PORT` | Where the app listens; defaults to `127.0.0.1` and `8000` |
| `FRONTEND_URL` | Allowed frontend origin; defaults to `http://localhost:5173` |
| `LLM_TEXT_PROVIDER` | `openai`, `anthropic`, `gemini`, `minimax`, `qwen`, `glm`, `ollama`, or empty to switch it off. Settings in the web pages come first |
| `LLM_VISION_PROVIDER` | Provider used for OCR and image analysis, or empty |
| `LLM_TEXT_MODEL` / `LLM_VISION_MODEL` | Optional model names. They apply to every provider, so clear them before you switch |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `GOOGLE_API_KEY` | Gemini API key |
| `MINIMAX_API_KEY` | MiniMax API key |
| `MINIMAX_BASE_URL` | Address of the region your MiniMax key belongs to; see `backend/.env.example` |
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
| Backend | FastAPI, Python 3.11 to 3.13, `faster-whisper`, `python-pptx`, `python-docx`, `yt-dlp` |
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4 |
| Video | Remotion 4. One composition serves command-line rendering, the browser player, and Remotion Studio |
| Storage | Files for drafts and results, `sessionStorage` and `localStorage` in the browser, and an optional PostgreSQL library |

```text
.
├── backend/
│   ├── app/routers/       HTTP endpoints
│   ├── app/services/      DOCX, OCR, PPT, alignment, video, and library logic
│   ├── data/              bundled background assets
│   ├── scripts/           background maintenance scripts
│   └── tests/             backend and parser regression tests
├── frontend/
│   └── src/
│       ├── pages/         workflow pages
│       ├── components/    PPT, video, layout, and shared UI
│       ├── hooks/         language, drafts, files, settings, and resume state
│       └── utils/         cross-page handoff helpers
├── remotion/              shared worship-video composition
├── scripts/               Mac service script
├── praise.sh              development launcher
├── AGENTS.md              guide for AI agents
├── CONTRIBUTING.md        contribution workflow and standards
├── REVIEW.md              mandatory review and smoke-test rules
└── CLAUDE.md              architecture notes
```

## Copyright and privacy

- You are responsible for permission to project or share copyrighted lyrics, sheet music, recordings, and the media you make from them.
- Uploaded files, results, and drafts stay on your computer. Text and images leave it only when a cloud model you chose works on them.
- **Download finished files right away.** Each time the app starts, it deletes results and uploads older than one hour, except those in the Songs Library or in a video draft. Pictures and score crops you uploaded stay while there is any video draft. Files made with `msp slides` or by an agent are kept.
- Drafts stay when you change pages. **Clear current content** removes the draft, and the analysis files and results that the Songs Library does not use. If the library cannot be read, those files stay.
- Large speech, score, and vision models can need more memory than a small computer has. Choose smaller ones when needed.

- [Remotion](https://www.remotion.dev/docs/license), which makes the videos, has its own license. It is free for individuals, non-profits, and companies of up to three people; larger companies need a paid license.

## What we tested

Automatic checks run the slides-only install on Windows, macOS, and Linux, and every part together on Linux only. By hand, we made slides and a short video on Windows, and installed the slides-only app from scratch on Linux. We saved slides to the Songs Library in a real PostgreSQL database and opened them again. We have not tried any cloud model, saved videos in the library, the Mac service script, or videos on macOS and Linux. On Linux, Chinese text in videos may need a Chinese font such as Noto Sans CJK.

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
