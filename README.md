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
| Local Drafts | Keeps forms, files, analysis, and timing while you move between pages. **Closing the browser tab loses the lyrics, forms, and timing you entered,** so finish and download first. [Old finished files are deleted](#copyright-and-privacy). |
| Songs Library | Stores finished slides and videos, with snapshots you can resume, when PostgreSQL is available. |

You can also paste lyrics, or extract them from YouTube, PowerPoint, images, and PDFs. **Settings** keeps your layout defaults in this browser and lets you choose local or cloud models.

**Your confirmed lyrics stay in charge.** Audio transcription is used only to find when the supplied lyrics are sung. The words in slides, video frames, and subtitles come from the lyrics you reviewed, so a transcription error never becomes the published text.

## Quick start

Works on Windows, macOS, and Linux ([what we tested](#what-we-tested)).

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9 or newer. It brings the right Python (3.14) with it: if you do not have it, uv downloads its own copy and leaves the Python you have alone.
2. Download [`morning-star-praise-0.4.0.zip`](https://github.com/EquipWorks/morning-star-praise/releases/download/v0.4.0/morning-star-praise-0.4.0.zip) ([release page](https://github.com/EquipWorks/morning-star-praise/releases/tag/v0.4.0)).
3. Unzip it. Open the folder `morning-star-praise-0.4.0`, the one that contains `backend` (it may be one level further in), and open a new terminal there. Run:

```bash
uv run --project backend msp serve
```

Some Windows computers block `msp.exe`. Then use `uv run --project backend python -m app.cli serve` instead. For the other commands here, also write `python -m app.cli` in place of `msp`.

Your browser opens [localhost:8000](http://localhost:8000). The app opens in Chinese: choose **EN** at the bottom of the page. The first start needs the internet to get Python and about 60 MB of packages; later starts take a few seconds and work without the internet. Press `Ctrl+C` to stop. To start the app again, run the same command.

**That is all you need for lyrics, Word files, and PowerPoint slides.** No account, API key, or database is needed. Everything below is optional. Download finished files right away: [the app deletes old ones when it starts](#copyright-and-privacy).

Some uses also need [Node.js](https://nodejs.org) 22.12 or newer:

| What you do | Node.js |
|---|---|
| Make slides with the release ZIP | Not needed |
| Make lyric videos | Needed |
| Read Chinese lyrics from the picture of a YouTube video | Needed |
| Run the app from the source code (`git clone`, or **Code → Download ZIP** on GitHub), or change the web pages | Needed, to build the pages |
| Use the Mac service or `praise.sh` | Needed |

## Add what you need

Only for the features in this table. Stop the app, run the command in the same folder, and start it again.

| To use | Run | Also needed |
|---|---|---|
| Lyric videos | [Five steps](#add-lyric-videos) | Node.js |
| Sheet music cropping | `uv sync --project backend --inexact --extra sheet` | [poppler](#ffmpeg-and-poppler), for PDF scores |
| Harder scans | `uv sync --project backend --inexact --extra sheet-omr` | [poppler](#ffmpeg-and-poppler), for PDF scores |
| YouTube lyrics | `uv sync --project backend --inexact --extra youtube` | Nothing for subtitles. To read Chinese lyrics from the video picture: Node.js, [ffmpeg](#ffmpeg-and-poppler), and the AI part below |
| Translation and reading images | `uv sync --project backend --inexact --extra llm` | [Ollama or an API key](#set-up-an-ai-model). To read PDFs, also the sheet music part and poppler |
| Songs Library | `uv sync --project backend --inexact --extra library` | [A PostgreSQL database](#database) |
| Slides made by your AI agent (MCP) | `uv sync --project backend --inexact --extra mcp` | [Setup in your agent](AGENTS.md#as-an-mcp-server) |

`--extra all` installs every Python part at once.

- **Mac:** use macOS 14 or newer for the optional parts.
- **Mac with an Intel processor, "Harder scans":** this needs Python 3.13. First run `uv python pin --project backend 3.13`, then the `uv sync` commands for all the parts you use.
- **Mac with an Intel processor, AI and MCP:** both parts need `cryptography`, which has no ready-made version for these Macs. Your Mac has to build it, so first install Rust, OpenSSL, and Apple's command line tools, [as described here](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos).
- **Windows, sheet music:** the path of the app folder must have no Chinese, Japanese, or Korean characters or accented letters (such as é or ü). Spaces are fine. Otherwise cropping cannot open the pictures and says "No staff systems detected". Slides work in any folder.

To see which parts are ready on your computer and what the others still need, run:

```bash
uv run --project backend msp doctor
```

**Try it before you need it.** The first start, the first analysis, and the first video each download more, so do them once ahead of time with a good connection.

### Add lyric videos

You do not need to download the app again. In a terminal in the project folder:

1. Stop the app: press `Ctrl+C` in the window where it runs.
2. Run `uv sync --project backend --inexact --extra video`.
3. Install [Node.js](https://nodejs.org) 22.12 or newer, then open a new terminal in the project folder.
4. On Windows, run `npm.cmd ci --prefix remotion`. On Mac and Linux, run `npm ci --prefix remotion`.
5. Stay connected to the internet and start the app again: `uv run --project backend msp serve`. Adding the video preview can take a while. If Windows blocks `msp.exe`, use `python -m app.cli` [as in Quick start](#quick-start).

If the preview is missing, you can still make slides. Restart the app while online to try again. If the terminal keeps saying **it took too long**, stop the app. Run the command on the Video page in the project folder. When it finishes, start the app again.

### ffmpeg and poppler

| System | Command |
|---|---|
| Windows | `winget install Gyan.FFmpeg`<br>`winget install oschwartz10612.Poppler` |
| macOS, with [Homebrew](https://brew.sh) | `brew install ffmpeg poppler` |
| Ubuntu or Debian | `sudo apt install ffmpeg poppler-utils` |

Open a new terminal afterwards. Slides with a moving background also use ffmpeg: without it, PowerPoint shows a plain dark picture until the background plays.

### Set up an AI model

Install the AI part from the table first. Then choose one:

- **On your own computer:** install [Ollama](https://ollama.com) and start it. Run `msp doctor` as shown above, then the `ollama pull` command it gives you. The app uses this mode unless you change it.
- **In the cloud:** copy `backend/.env.example` to `backend/.env`, add your API key, and restart the app. In **Settings**, choose API mode, pick a provider for text and one for vision, and save. Adding a key alone is not enough. The provider may charge you.

In the web pages, your choice in Settings comes before the providers in `backend/.env`.

### Database

Only the Songs Library needs one.

1. Install [PostgreSQL](https://www.postgresql.org/download/) 14 or newer and start it.
2. Create an empty database called `ppt_maker`, in pgAdmin or with `createdb -U postgres ppt_maker`.
3. Copy `backend/.env.example` to `backend/.env` if you have not yet, and add this line with your own user name and password:

   ```text
   DATABASE_URL=postgresql://postgres:your-password@127.0.0.1:5432/ppt_maker
   ```

4. Restart the app. It creates the tables itself.

If the app cannot read the database, it keeps all old results instead of cleaning them up, because saved songs may need them. `msp doctor` tells you. If you do not use the Songs Library, you can turn the cleanup on again:

1. **Copy the files you want to keep from `backend/output` to another folder.**
2. Remove the `DATABASE_URL` line from `backend/.env` and restart the app.

That start deletes finished files older than one hour in `backend/output`, including those saved in the Songs Library, unless a video draft uses them. They cannot be recovered.

### Which models fit your computer

`msp doctor` tells you which model to download. Speech and AI models are chosen to fit your memory:

| Memory | Local AI model (Ollama) | Download | Speech model for videos | Download |
|---|---|---|---|---|
| Less than 12 GB | `qwen3.5:2b` | 2.7 GB | Whisper `small` | 0.5 GB |
| 12 GB or more | `qwen3.5:4b` | 3.3 GB | Whisper `medium` | 1.5 GB |
| 20 GB or more | `qwen3.5:9b` | 6.6 GB | Whisper `medium` | 1.5 GB |
| 28 GB or more | `qwen3.8:27b` | 18 GB | Whisper `medium` | 1.5 GB |
| 56 GB or more | `qwen4:35b-a3b` | 37 GB | Whisper `medium` | 1.5 GB |

So a computer sold with 24 GB gets the 9B model, and one with 32 GB gets Qwen3.8. The limits are a little lower because computers often report less memory than they were sold with.

- For sheet music in two languages, use the 9B model or a larger one.
- **On a 32 GB computer without a strong graphics card, Qwen3.8 is accurate but slow:** more than a minute for two verses, and three to four minutes for a page. Close other large programs first. If it is still too slow, download `qwen3.5:9b` and choose it in Settings.
- With 8 GB, the 2B model translates poorly. Close other programs and try the 4B model (choose it in Settings), translate by hand, or use a cloud model.
- Speech, score, and image models can need more memory than a small computer has. Choose smaller ones when needed.

[What we measured](#model-speed-and-accuracy) and [download sizes](#download-size) are further down.

## Updating

If you use `git`, see the `git` line in the table below.

1. Open the [latest release](https://github.com/EquipWorks/morning-star-praise/releases/latest) and download the file `morning-star-praise-….zip`. Do not take "Source code (zip)" there, or **Code → Download ZIP** on the repository page: the web pages in those are not built yet.
2. Unzip it into a new folder, not over the old one. Otherwise the app may not notice that the video part must be updated. **Keep the old folder until you have copied your files and the new app opens.**
3. Finish what is still open in the browser, and create the videos you have changed: **changes that are not saved are lost in the update.** Rendering a video saves your timing changes. The background of each slide is saved only with the Songs Library. Without the library, you cannot continue editing after you close the tab. Then stop the app. Copy these from the old folder to the same place in the new one, if they exist:
   - `backend/.env` and `backend/agent_output`
   - `backend/output` and `backend/uploads`. At startup, results unused by the Songs Library or a video draft and temporary work files and video analyses expire after one hour, other unreferenced uploads after one week, so **save anything you need outside these folders first**.
   - your own backgrounds: the files starting with `custom_` in `backend/data/backgrounds/defaults`. The names and tags you gave them are not copied.
4. Open a terminal in the new folder. **First look at the table below, and do every line that fits you in this terminal,** for example both `praise.sh` and videos. Then start the app with the [same command](#quick-start) as before. The first start in a new folder needs the internet.

0.4.0 is the first release. If you used the app before it, also read the list below the table.

| Your case | What to do |
|---|---|
| You stay on Python 3.13: for PaddleOCR (it does not install on 3.14), for "Harder scans" on an Intel Mac, or because 3.14 cannot be downloaded | The app now uses 3.14, but 3.13 still works. Before any other `uv` command, run `uv python pin --project backend 3.13`. Do this after every update.<br>With `git`, first run `git checkout backend/.python-version`, then `git pull`, then pin at once. Otherwise the pull can stop. |
| You use parts from the [table above](#add-what-you-need) | Run their `uv sync` commands again. The new folder does not have them yet. "Harder scans" also downloads its model files again. |
| You make videos | Do steps 2 to 4 of [Add lyric videos](#add-lyric-videos) again, also after `git pull`. Stay connected to the internet when you start the app. |
| Your AI agent uses MCP | Run its `uv sync` command too, or `msp mcp` stops at once. In the MCP settings of your agent, change the path if the folder is new. |
| You update with `git` | If you stay on Python 3.13, read the first line of this table first. Instead of steps 1 to 3, finish your open work as in step 3, stop the app, and run `git pull`. You do not need to copy anything. Then run your `uv sync` commands again: when Python changes, uv makes `backend/.venv` anew, without the optional parts. Then start the app with the [same command](#quick-start). |
| You installed `homr`, Verovio, CairoSVG, or PaddleOCR yourself | Install them again: all are lost in a new folder, and all but `homr` when Python changes. Without Verovio or CairoSVG, Rebuild crops the original scan and does not tell you. |
| You use `praise.sh` | Run `uv sync --project backend --inexact --extra all` and `npm ci --prefix frontend`. Then start `./praise.sh` instead of step 4. |
| You use the Mac service | Stop it first. Run your `uv sync` commands (for slides only, `uv sync --project backend --inexact`), `npm ci --prefix remotion`, and `npm ci --prefix frontend`. In a new folder, run its `install`: `restart` would start the old folder. After `git pull`, run `restart`. Skip step 4. |
| Windows reports "Access is denied" or that a file is being used by another process | The app, or an AI agent that uses it, is still running. Close it and run the command again. |
| uv says that its version does not match | Run `uv self update`, or update it with the program you installed it with. |

**From a version before 0.4.0,** also check these:

- If you used the app at `localhost:5173` before and now start it with `msp serve`, it opens at `localhost:8000`, and the browser keeps your settings separately for each address. **Choose your models and defaults again in Settings.** To see the old ones, or use the old address from now on, start the app with `uv run --project backend msp serve --port 5173`. With the Mac service or `praise.sh`, the address stays the same.
- If `DATABASE_URL` is in your `backend/.env`, old results are cleaned up only when the app can read the Songs Library. Install the Songs Library part. If you do not use it, [save your files first](#database), then remove the line.
- **Skip this if there is no API key in your `backend/.env`** (`your-gemini-key` from the old example file is not one). A key alone no longer sends anything to a cloud provider:
  - **Translation:** in API mode without a chosen text provider, the app uses the one after `LLM_TEXT_PROVIDER` in `backend/.env`. The old example file named `gemini` there. If that line is missing, the app now uses a local model instead of Gemini; if it is empty, translation is now off.
  - **Pictures:** Gemini widens backgrounds and helps to remove text from YouTube pictures only when it is your vision provider. Before, a Google key was enough to send them.
  - **To use Gemini,** choose API mode in Settings, select Gemini as the text provider, the vision provider, or both, and save. **To use only local models,** choose Local mode and save.
  - **Model names:** a model name now works only together with its provider. If you typed one in Settings and left the provider at —, choose the provider too. If `LLM_TEXT_MODEL` or `LLM_VISION_MODEL` is in `backend/.env`, name its provider there as well, or choose the model in Settings.
- **Skip this if no model is named after `OLLAMA_TEXT_MODEL` or `OLLAMA_VISION_MODEL` in your `backend/.env`.** The old example file named `gemma4:e4b` and `qwen3-vl:8b`, and the app keeps using them unless you choose a model in Settings. To let the app choose, set the models in Settings to **Automatic**, delete the names after `=`, download the [model that fits your computer](#which-models-fit-your-computer), and restart the app.
- **Only if your own programs or an AI agent call the app's API:** a request that names no provider uses the one in `backend/.env`: `LLM_TEXT_PROVIDER` for translation, `LLM_VISION_PROVIDER` for pictures. If the line is missing, that is a local model (for translation, it used to be Gemini); if it is empty, the feature is now off.

## Other ways to run it

- **From the command line,** without the web pages or Node.js: `uv run --project backend msp slides song.txt -o song.pptx`. `song.txt` is UTF-8 text with a blank line between verses. Add `--help` for all options.
- **On your network:** the app has no login, so it listens only on your own computer. To let other devices use it, set `BACKEND_HOST=0.0.0.0` in `backend/.env`, and do this only on a network you trust.
- **With separate development servers** on macOS or Linux: see [`CONTRIBUTING.md`](CONTRIBUTING.md), then run `./praise.sh`.
- **As a service on a Mac:** this needs Node.js 22.12 or newer. Run `uv sync --project backend --inexact`, `npm ci --prefix remotion`, and `npm ci --prefix frontend`, then `./scripts/morning-star-service.sh install`. It starts again after login. The script also takes `status`, `restart`, `logs`, `stop`, `start`, and `uninstall`.
- **Updating an older pip install:** activate your environment in `backend/` and run `pip install -r requirements.txt` again. It still installs everything. If `python --version` shows less than 3.13, install Python 3.14 (3.13 on a Mac with an Intel processor) and make a new environment with it first.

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

The buttons for these modes are in Chinese only. Rebuild is chosen at first, but it needs `homr`, Verovio, and CairoSVG, which no command above installs. Without them it crops the original scan instead, and the page does not tell you. `oemer`, in the optional `sheet-omr` part, helps to find staff lines that Crop misses.

### Video timing

1. **Analyze.** `faster-whisper` transcribes the timing on your computer, matches your stanzas to the performance, writes out repeats, and saves the plan. When the analysis is uncertain, the Video page flags slides that match the recording poorly. If lyrics are missing from all slides, it quotes the first missing line of each affected stanza. It suggests what to do. The notes remain when you reopen a saved video from the Songs Library.
2. **Adjust.** Preview the video, change when each slide starts, set a cue from the playhead, or choose another background for the title or any lyric slide. The app can miss errors. **Check the lyrics and start time of every slide before you render.**
3. **Render.** Create the MP4 and SRT from the saved plan. Rendering again does not transcribe the audio again.

Each lyric slide is fully visible half a second before it is sung. You can change this on the Video page, from 0 to 30 seconds. Subtitles and karaoke highlighting follow the actual singing. Your changes stay within the length of the audio and in order.

You can also search and filter image and video backgrounds, keep one background for each verse and chorus group, show page numbers or the score, give each language its own font size and line spacing, add motion to still backgrounds, and add a three-second end slide.

### Local or cloud models

Slides, and videos from supplied lyrics, need no API key. YouTube features connect to YouTube, and making a video loads a font from Google Fonts. Reading lyrics from images, translation, and some image analysis use a model you choose:

| Mode | Models | Where the data goes |
|---|---|---|
| Local | Ollama models chosen in Settings | It goes only to your Ollama, normally on this computer. Ollama also offers [cloud models](https://docs.ollama.com/cloud), which need an account and run on its servers |
| API | OpenAI, Anthropic, Gemini, MiniMax, Qwen, or GLM | The text or image for that request goes to the provider you chose, which may charge for it |

When Gemini is your vision provider, it also widens uploaded backgrounds that are not 16:9, and gets the pictures of a YouTube video whose text your computer could not remove. Otherwise this happens on your computer. An AI agent that works with this app usually sends the lyrics it reads to its own provider, whatever you choose in Settings. To choose a model, the browser sends only the names of the provider and model, never a key. API keys stay on the server, and Settings offers only providers that have a key.

### Model speed and accuracy

**Why not the newest model for everyone?** In December 2026 Ollama offers Qwen4 and Qwen3.8 in one size each, 37 GB and 18 GB. Only Qwen3.5 has small models that also read images. `msp doctor` and Settings show the right `ollama pull` command. A model you choose in Settings or `backend/.env` always wins. If you have downloaded another model, choose it in Settings: when the app finds nothing that suits your memory, it lists what you have with a **Use this model** button.

**Reading sheet music in two languages.** We drew four such pages and had each model read each page ten times (Qwen4: five times):

| Model | All the text is there | All lines are also paired correctly |
|---|---|---|
| Qwen3.8 27B | 39 of 40 | 39 of 40 |
| Qwen4 | 18 of 20 | 15 of 20 |
| Qwen3.5 9B | 33 of 40 | 28 of 40 |
| Qwen3.5 4B | 20 of 40 | 11 of 40 |
| Qwen3.5 2B | 11 of 40 | 7 of 40 |

- "Paired correctly" means that each line is next to its translation, in the right verse. On the page with two verses in both languages under the notes, only Qwen3.8 managed this. With any other model, check verse by verse.
- 2B left out a whole language in 14 of its 40 tries, and 4B in 5.
- **Pages in Chinese only are not always complete either:** all the text was there in 10 of 10 tries with Qwen3.8, 5 of 5 with Qwen4, 6 of 10 with 9B, 8 of 10 with 4B, and 8 of 25 with 2B.
- Always check the lyrics and translations. Real scans are harder than our pages.

**Speed and memory** on one desktop computer, first with only 4 processor threads and no graphics card, then with an RTX 5090. An older laptop will be slower:

| Model | Translate two short verses | Read a two-language test page | Peak memory |
|---|---|---|---|
| **Processor only** | | | |
| Qwen3.5 2B | 9 s, left out a verse | 37 s | 3.1 GB |
| Qwen3.5 4B | 15 s | 54 s | 4.2 GB |
| Qwen3.5 9B * | 26 s | 82 s | 7.2 GB |
| Qwen3.8 27B * | 82 s | 218 s | 19.1 GB |
| **Graphics card** | | | |
| Qwen3.5 9B | 0.5 s | 1.2 s † | 6.9 GB on the card |
| Qwen3.8 27B | 1.0 s | 1.6 s † | 17.8 GB on the card |

| Find the timing of a 2.5-minute English hymn, processor only | Time | Peak memory |
|---|---|---|
| Whisper `small` | 19 s | 0.7 GB |
| Whisper `medium` | 74 s | 2.5 GB |

- \* The computer was busy with other work during both processor tests of 9B and 27B, so these times may be somewhat high. For 2B and 4B we did not record whether it was busy.
- † Measured before we changed the app to ask for both languages. We have not timed it again on the graphics card.
- Each time is from one run and leaves out loading the model, which took 8 to 35 seconds with 9B.
- The 4B translation time and memory come from a build of the same size from Hugging Face. We did not measure Qwen4's speed or memory; its limit comes from the download size.

### Download size

On disk, the Python packages take about 60 MB for slides only and about 940 MB for everything. Not included in that (sizes measured on Windows):

- the bundled backgrounds and, only for videos or if you run the source code, the packages for the web pages (about 250 MB)
- for videos: the renderer's packages (about 400 MB), a browser that Remotion downloads for the first video (about 300 MB; on a Mac the app uses Chrome if you have it), and the speech model
- for harder scans: about 110 MB of model files on first use
- AI models.

### Configuration

The app runs without any configuration. To change something, copy `backend/.env.example` to `backend/.env` and fill in only what you use.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection for the Songs Library; see [Database](#database) |
| `BACKEND_HOST` / `BACKEND_PORT` | Where the app listens; defaults to `127.0.0.1` and `8000` |
| `FRONTEND_URL` | Allowed frontend origin; defaults to `http://localhost:5173` |
| `LLM_TEXT_PROVIDER` | `openai`, `anthropic`, `gemini`, `minimax`, `qwen`, `glm`, `ollama`, or empty to switch it off. Settings in the web pages come first |
| `LLM_VISION_PROVIDER` | Provider used for OCR and image analysis, or empty |
| `LLM_TEXT_MODEL` / `LLM_VISION_MODEL` | Optional model names for the two providers above, so change them together. They are not used when Settings names another provider |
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
| Backend | FastAPI, Python 3.14 (3.13 also works), `faster-whisper`, `python-pptx`, `python-docx`, `yt-dlp` |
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
│   ├── e2e/               browser tests of the pages
│   └── src/
│       ├── pages/         workflow pages
│       ├── components/    PPT, video, layout, and shared UI
│       ├── hooks/         language, drafts, files, settings, and resume state
│       └── utils/         cross-page handoff helpers
├── remotion/              shared worship-video composition
├── scripts/               Mac service, building and trying the release ZIP
├── praise.sh              development launcher
├── AGENTS.md              guide for AI agents
├── CONTRIBUTING.md        contribution workflow and standards
├── REVIEW.md              mandatory review and smoke-test rules
└── CLAUDE.md              architecture notes
```

## Copyright and privacy

- You are responsible for permission to project or share copyrighted lyrics, sheet music, recordings, and the media you make from them.
- Uploaded files, results, and drafts stay on your computer. The app sends text and images out only when a cloud model you chose works on them. [An AI agent you use](#local-or-cloud-models) may send what it reads to its own provider.
- **Download finished files right away.** Each time the app starts, it deletes results older than one hour, and uploaded scores and pictures older than one week, except those in the Songs Library or in a video draft. Videos and other working files left by an interrupted task are deleted after one hour too. Backgrounds taken from a PowerPoint file and score crops stay while there is any video draft whose audio you have analyzed. Backgrounds you uploaded to the background collection always stay. Files made with `msp slides` or by an agent are kept.
- **Clear current content** empties the page. On the Video page it also deletes the analysis files and videos that the Songs Library does not use; if the library cannot be read, they stay. A score you added is deleted too, unless a saved song uses it. On the other pages, finished PowerPoint files stay until the cleanup at startup.
- [Remotion](https://www.remotion.dev/docs/license), which makes the videos, has its own license. It is free for individuals, non-profits, and for-profit organizations with up to three employees; larger ones need a paid license.
- Some bundled backgrounds have their own authors and licenses, listed in [`CREDITS.md`](backend/data/backgrounds/defaults/CREDITS.md). If you share work publicly with a photo marked CC BY or CC BY-SA, or with the moving background made from it, name the author. The app does not add this for you.

## What we tested

Automatic checks run on Windows, macOS (Apple silicon), and Linux with Python 3.14, once with slides only and once with every Python part. On Linux, every Python part is also checked with Python 3.13. The release ZIP is started on all three systems without Node.js and makes a PowerPoint file there. By hand, we made slides and a short video on Windows, and installed the slides-only app from scratch on Linux. We saved slides to the Songs Library in a real PostgreSQL database and opened them again.

We have not tried:

- the app by hand on a Mac, including the service script, or videos on Linux
- any cloud model
- finding the timing of Chinese singing, including with Whisper `small`, the default below 12 GB of memory
- real scanned scores, and Rebuild with `homr`
- reading lyrics from the pictures of a YouTube video from start to finish
- saving a real video in the Songs Library
- the install commands for ffmpeg and poppler, and the database steps above.

On Linux, Chinese text in videos may need a Chinese font such as Noto Sans CJK.

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before you start a larger change, and follow the review and smoke test in [`REVIEW.md`](REVIEW.md). [`CLAUDE.md`](CLAUDE.md) explains the design: the shared Remotion composition, audio plans, model routing, and file cleanup.

Get the code with `git clone https://github.com/EquipWorks/morning-star-praise.git`: the release ZIP does not have all the tests. Run these checks before you open a pull request (`npm test` needs Node.js 22.18 or newer; if PowerShell blocks `npm`, use `npm.cmd`):

```bash
cd backend
uv run --extra all pytest -q

cd ../remotion
npm ci
npm run lint

cd ../frontend
npm ci
npm run lint
npm test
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
