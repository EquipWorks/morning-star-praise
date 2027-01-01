<p align="center">
  <a href="https://equipworks.org">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/EquipWorks/.github/main/banners/morning-star-praise-dark.webp">
      <img src="https://raw.githubusercontent.com/EquipWorks/.github/main/banners/morning-star-praise-light.webp" width="100%" alt="Morning Star Praise, an EquipWorks project">
    </picture>
  </a>
</p>

# Morning Star Praise 晨星赞美：敬拜幻灯片与歌词视频

<p align="center"><a href="README.md">English</a> · <b>简体中文</b></p>

<p align="center">
  <a href="#快速开始"><b>快速开始</b></a> ·
  <a href="#主要功能">主要功能</a> ·
  <a href="CONTRIBUTING.md">参与贡献</a> ·
  <a href="https://equipworks.org/cn">EquipWorks</a>
</p>

[![License: GPL v3 or later](https://img.shields.io/badge/license-GPL--3.0--or--later-317c67?labelColor=143c35)](LICENSE)
[![English and Chinese](https://img.shields.io/badge/interface-English%20%2B%20%E4%B8%AD%E6%96%87-317c67?labelColor=143c35)](README.md)
[![Runs on your own computer](https://img.shields.io/badge/runs%20on-your%20own%20computer-317c67?labelColor=143c35)](#快速开始)
[![Backend: FastAPI](https://img.shields.io/badge/backend-FastAPI-416889?labelColor=143c35)](https://fastapi.tiangolo.com/)
[![Video: Remotion](https://img.shields.io/badge/video-Remotion-416889?labelColor=143c35)](https://www.remotion.dev/)

**把校对好的歌词、Word 文档、乐谱和录音，整理成可编辑的敬拜幻灯片和同步歌词视频，在敬拜团队自己的电脑上运行。**

## 适用对象

适合需要长期制作多语种歌词、幻灯片或视频的敬拜团队和教会媒体同工。软件负责提取、分段、排版和对准时间，最终的歌词、结构、背景和时间点由人确认。

## 主要功能

| 工作流 | 做什么 |
|---|---|
| Word 歌词 | 按固定规则导入双语 `.docx`，显示识别的把握程度和已归类的原文比例；没有归类的文字必须由人处理，并可导出整理好的 `_v2.docx`。 |
| 幻灯片 | 生成可编辑的 16:9 PowerPoint，歌名信息单独存放，支持双语歌词、页码、可重复使用的背景和乐谱图片。 |
| 乐谱 | 从原图截取乐谱，或让视觉模型找出乐谱区域。也可以重新绘制干净的乐谱，但需要安装步骤之外的[额外工具](#幻灯片与乐谱)。 |
| 敬拜视频 | 分析录音，找出实际演唱的顺序，逐页调整时间和背景，再生成 1080p MP4 与 SRT。 |
| 本地草稿 | 切换页面时保留表单、文件、分析和时间。**关掉浏览器标签页，填好的歌词、表单和时间调整就会丢失**，请先做完并下载。[旧成品会被删除](#版权与隐私)。 |
| 诗歌库 | 有 PostgreSQL 时，保存完成的幻灯片和视频，以及可以继续编辑的快照。 |

歌词也可以直接粘贴，或从 YouTube、PowerPoint、图片和 PDF 中提取。**设置**页在本浏览器保存版式默认值，也在这里选择本地或云端模型。

**以你确认的歌词为准。** 音频转写只用来找出歌词在什么时间演唱。幻灯片、视频画面和字幕里的文字，都来自你校对过的歌词，所以转写的错误不会变成发布的文字。

## 快速开始

支持 Windows、macOS 和 Linux（[测试范围](#测试范围)）。

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.9 或更新的版本。它会自动准备合适的 Python（3.14）：电脑上没有时，uv 会下载自己的一份，不会改动你原有的 Python。
2. 下载 [`morning-star-praise-0.4.0.zip`](https://github.com/EquipWorks/morning-star-praise/releases/download/v0.4.0/morning-star-praise-0.4.0.zip)（[发布页](https://github.com/EquipWorks/morning-star-praise/releases/tag/v0.4.0)）。
3. 解压，打开能看到 `backend` 的文件夹 `morning-star-praise-0.4.0`（可能要再往里进一层），在里面打开一个新的终端，运行：

```bash
uv run --project backend msp serve
```

有些 Windows 电脑会拦住 `msp.exe`。这时请改用 `uv run --project backend python -m app.cli serve`。本文其他命令里的 `msp`，也同样换成 `python -m app.cli`。

浏览器会打开 [localhost:8000](http://localhost:8000)。界面默认是中文，页面底部可以切换语言。第一次启动需要联网，会下载 Python 和约 60 MB 的组件，以后几秒就能启动，不需要联网。按 `Ctrl+C` 停止。以后启动，运行同一条命令。

**处理歌词、Word 文件和 PowerPoint 幻灯片，到这里就够了。** 不需要账号、API key 或数据库。下面的内容都是可选的。成品做好后请马上下载：[程序启动时会删除旧成品](#版权与隐私)。

有些用法还需要 [Node.js](https://nodejs.org) 22.12 或更新版本：

| 你要做什么 | Node.js |
|---|---|
| 用发布页的 ZIP 做幻灯片 | 不需要 |
| 制作歌词视频 | 需要 |
| 从 YouTube 视频画面读中文歌词 | 需要 |
| 用源代码运行（`git clone`，或 GitHub 上的 **Code → Download ZIP**），或修改网页 | 需要，用来生成网页 |
| 使用 Mac 服务或 `praise.sh` | 需要 |

## 按需添加功能

只有想用表里的功能时才需要。先停止程序，在同一个文件夹里运行命令，再重新启动。

| 想使用 | 运行 | 还需要 |
|---|---|---|
| 歌词视频 | [五个步骤](#添加歌词视频) | Node.js |
| 乐谱截图 | `uv sync --project backend --inexact --extra sheet` | [poppler](#ffmpeg-和-poppler)，用于 PDF 乐谱 |
| 较难识别的扫描谱 | `uv sync --project backend --inexact --extra sheet-omr` | [poppler](#ffmpeg-和-poppler)，用于 PDF 乐谱 |
| YouTube 歌词 | `uv sync --project backend --inexact --extra youtube` | 读字幕不需要别的。从视频画面读中文歌词，还需要 Node.js、[ffmpeg](#ffmpeg-和-poppler) 和下面的 AI 一项 |
| 翻译和识别图片 | `uv sync --project backend --inexact --extra llm` | [Ollama 或 API key](#设置-ai-模型)。识别 PDF 还需要“乐谱截图”和 poppler |
| 诗歌库 | `uv sync --project backend --inexact --extra library` | [PostgreSQL 数据库](#数据库) |
| 让 AI agent 制作幻灯片（MCP） | `uv sync --project backend --inexact --extra mcp` | [在 agent 里设置](AGENTS.md#as-an-mcp-server) |

`--extra all` 会一次装好所有 Python 组件。

- **Mac：** 可选组件需要 macOS 14 或更新的版本。
- **Intel 处理器的 Mac，“较难识别的扫描谱”：** 需要 Python 3.13。请先运行 `uv python pin --project backend 3.13`，再运行你用到的所有 `uv sync` 命令。
- **Intel 处理器的 Mac，AI 和 MCP 两项：** 它们都要用 `cryptography`，而它没有现成的 Intel Mac 版本，只能在你的电脑上编译。请先装好 Rust、OpenSSL 和苹果的命令行工具，[方法见这里](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos)。
- **Windows，乐谱：** 程序所在的路径不要有中文、日文、韩文或其他非英文字母（例如 é、ü），带空格可以。否则截图功能打不开图片，会提示“未检测到五线谱”。做幻灯片不受影响。

想知道这台电脑上哪些部分已经就绪、其他部分还缺什么，运行：

```bash
uv run --project backend msp doctor
```

**请提前试做一次。** 第一次启动、第一次分析录音和第一次生成视频，都会再下载一些内容，请在网络好的时候先各做一次。

### 添加歌词视频

不用重新下载程序。在项目文件夹的终端里：

1. 停止程序：在运行它的窗口里按 `Ctrl+C`。
2. 运行 `uv sync --project backend --inexact --extra video`。
3. 安装 [Node.js](https://nodejs.org) 22.12 或更新版本，然后在项目文件夹里打开一个新的终端。
4. Windows 上运行 `npm.cmd ci --prefix remotion`，Mac 和 Linux 上运行 `npm ci --prefix remotion`。
5. 保持联网，重新启动程序：`uv run --project backend msp serve`。添加视频预览可能要等一会儿。如果 Windows 拦住 `msp.exe`，请照[快速开始](#快速开始)的办法换用 `python -m app.cli`。

没有视频预览也能做幻灯片。请联网重启程序，再试一次。如果终端反复显示 **it took too long**，请先停止程序。在项目文件夹里运行视频页给出的命令。等命令执行完，再启动程序。

### ffmpeg 和 poppler

| 系统 | 命令 |
|---|---|
| Windows | `winget install Gyan.FFmpeg`<br>`winget install oschwartz10612.Poppler` |
| macOS，需要 [Homebrew](https://brew.sh) | `brew install ffmpeg poppler` |
| Ubuntu 或 Debian | `sudo apt install ffmpeg poppler-utils` |

装完后请重新打开终端。使用动态背景的幻灯片也会用到 ffmpeg：没有它，背景开始播放之前，PowerPoint 只显示一张深色图片。

### 设置 AI 模型

先安装上表中的“翻译和识别图片”一项，再选择一种方式：

- **在自己的电脑上：** 安装并启动 [Ollama](https://ollama.com)。运行上面的 `msp doctor`，再运行它给出的 `ollama pull` 命令。程序默认使用这种方式。
- **使用云端：** 把 `backend/.env.example` 复制为 `backend/.env`，填入 API key，然后重启程序。在**设置**里选择 API 模式，分别选好文本和视觉的服务商，再保存。只填 key 是不够的。服务商可能会收费。

在网页里，设置中的选择优先于 `backend/.env` 里的服务商。

### 数据库

只有诗歌库需要数据库。

1. 安装并启动 [PostgreSQL](https://www.postgresql.org/download/) 14 或更新版本。
2. 新建一个名为 `ppt_maker` 的空数据库，可以用 pgAdmin，也可以运行 `createdb -U postgres ppt_maker`。
3. 如果还没有 `backend/.env`，先从 `backend/.env.example` 复制一份，再加上这一行，换成你自己的用户名和密码：

   ```text
   DATABASE_URL=postgresql://postgres:你的密码@127.0.0.1:5432/ppt_maker
   ```

4. 重启程序，它会自动建好数据表。

如果程序读不到数据库，就会保留全部旧成品，不做清理，因为存过的诗歌可能还需要它们。`msp doctor` 会告诉你。不用诗歌库的话，可以这样恢复清理：

1. **先把 `backend/output` 里想留的文件复制到别的文件夹。**
2. 从 `backend/.env` 删掉 `DATABASE_URL` 那一行，再重启程序。

这次启动时，`backend/output` 里一小时以前的成品都会被删除，包括存进诗歌库的，只有视频草稿用到的会留下。删掉后无法找回。

### 哪个模型适合你的电脑

运行 `msp doctor`，它会告诉你下载哪个模型。语音和 AI 模型会按你的内存选择：

| 内存 | 本地 AI 模型（Ollama） | 下载大小 | 制作视频的语音模型 | 下载大小 |
|---|---|---|---|---|
| 不到 12 GB | `qwen3.5:2b` | 2.7 GB | Whisper `small` | 0.5 GB |
| 12 GB 及以上 | `qwen3.5:4b` | 3.3 GB | Whisper `medium` | 1.5 GB |
| 20 GB 及以上 | `qwen3.5:9b` | 6.6 GB | Whisper `medium` | 1.5 GB |
| 28 GB 及以上 | `qwen3.8:27b` | 18 GB | Whisper `medium` | 1.5 GB |
| 56 GB 及以上 | `qwen4:35b-a3b` | 37 GB | Whisper `medium` | 1.5 GB |

也就是说，标称 24 GB 的电脑使用 9B，标称 32 GB 的使用 Qwen3.8。电脑报告的内存常比标称的少一些，所以界限定得略低。

- 识别双语乐谱，请用 9B 或更大的模型。
- **32 GB 的电脑如果没有较强的显卡，Qwen3.8 准确但很慢：** 翻译两节要一分多钟，识别一页要三到四分钟。请先关闭其他大型程序。如果还是太慢，可以下载 `qwen3.5:9b`，并在设置里选择它。
- 内存是 8 GB 时，2B 的翻译较差。可以关掉其他程序后试用 4B（在设置里选择），或人工翻译、使用云端模型。
- 语音、识谱和看图的模型可能超出小型电脑的内存，请按需要选择较小的模型。

[实测结果](#模型的速度与准确度)和[下载大小](#下载大小)在后面。

## 更新

用 `git` 的人，请看下表里 `git` 那一行。

1. 打开[最新版本的发布页](https://github.com/EquipWorks/morning-star-praise/releases/latest)，下载 `morning-star-praise-….zip` 这个文件。不要下载那里的 “Source code (zip)”，也不要用仓库页的 **Code → Download ZIP**，这两种里面的网页还没有做好。
2. 解压到新文件夹，不要覆盖旧的，否则程序可能发现不了视频组件需要更新。**旧文件夹先留着，等文件复制完、新程序也能打开，再删。**
3. 先做完浏览器里还没做完的内容，改过的视频也先生成：**没保存的修改会在更新时丢失。** 生成视频会保存改过的时间。每页的背景只随诗歌库保存。没配好诗歌库的话，关掉标签页后就不能接着改了。然后停止程序，把旧文件夹里的这些内容（如果有）复制到新文件夹的相同位置：
   - `backend/.env` 和 `backend/agent_output`
   - `backend/output` 和 `backend/uploads`。启动时会清理诗歌库或视频草稿未使用的一小时前的成品、临时工作文件和视频分析，以及一周前的其他未使用上传文件，请**先把需要的文件另存到别处**。
   - 你自己上传的背景，也就是 `backend/data/backgrounds/defaults` 里以 `custom_` 开头的文件。你取的名称和标签不会一起复制。
4. 在新文件夹里打开终端。**先看下表，凡是符合你情况的行，都在这个终端里做完再启动，** 例如既用 `praise.sh` 又做视频，两行都要做。然后用[同一条命令](#快速开始)启动。新文件夹第一次启动需要联网。

0.4.0 是第一个正式发布的版本。在它之前就用过本程序的话，还要看表格下面的几条。

| 你的情况 | 要做什么 |
|---|---|
| 留在 Python 3.13：要用 PaddleOCR（它在 3.14 上装不了）、在 Intel Mac 上用“较难识别的扫描谱”，或下载不到 3.14 | 程序现在使用 3.14，但 3.13 仍然可用。在其他所有 `uv` 命令之前，先运行 `uv python pin --project backend 3.13`，每次更新后都要再运行。<br>用 `git` 时，先运行 `git checkout backend/.python-version`，再 `git pull`，然后马上固定 3.13，否则拉取可能会停下。 |
| 用到[上面表格](#按需添加功能)里的功能 | 把对应的 `uv sync` 命令再运行一次，新文件夹里还没有这些组件。“较难识别的扫描谱”还会重新下载模型文件。 |
| 制作视频 | 再做一遍[添加歌词视频](#添加歌词视频)的第 2 到 4 步，用 `git pull` 更新的也要做。启动程序时保持联网。 |
| AI agent 使用 MCP | 它的 `uv sync` 命令也要运行，否则 `msp mcp` 会立即退出。如果换了新文件夹，还要在 agent 的 MCP 设置里改路径。 |
| 用 `git` 更新 | 如果留在 Python 3.13，请先看本表第一行。不做第 1 到 3 步，改为：像第 3 步那样先做完没做完的内容，停止程序，再运行 `git pull`。不用复制文件。再运行一次你用到的 `uv sync` 命令：Python 版本变了，uv 会重新建立 `backend/.venv`，里面没有可选组件。最后用[同一条命令](#快速开始)启动。 |
| 自己装过 `homr`、Verovio、CairoSVG 或 PaddleOCR | 请重新安装。换了新文件夹，它们都会丢失；换了 Python，除了 `homr` 也都会丢失。缺少 Verovio 或 CairoSVG 时，“扒谱”会改为截取原图，页面上不会提示。 |
| 使用 `praise.sh` | 运行 `uv sync --project backend --inexact --extra all` 和 `npm ci --prefix frontend`。然后启动 `./praise.sh`，不用做第 4 步。 |
| 使用 Mac 服务 | 先停止它。运行你用到的 `uv sync` 命令（只做幻灯片时运行 `uv sync --project backend --inexact`）、`npm ci --prefix remotion` 和 `npm ci --prefix frontend`。换了新文件夹，要运行它的 `install`，用 `restart` 启动的仍是旧文件夹。用 `git pull` 更新的，运行 `restart`。不用做第 4 步。 |
| Windows 提示 “Access is denied” 或文件正被另一个进程使用 | 程序或使用它的 AI agent 还开着。关掉它，再运行一次命令。 |
| uv 提示版本不符 | 运行 `uv self update`，或用当初安装它的程序来更新。 |

**从 0.4.0 以前的版本更新时，** 还要看这几条：

- 如果你以前在 `localhost:5173` 使用，现在改用 `msp serve`，地址就是 `localhost:8000`，而浏览器按地址分别保存设置。**请在设置里重新选择模型和默认值。** 想看看旧设置，或以后继续用旧地址，请用 `uv run --project backend msp serve --port 5173` 启动。继续使用 Mac 服务或 `praise.sh` 的话，地址不变。
- 如果 `backend/.env` 里有 `DATABASE_URL`，程序要能读到诗歌库才会清理旧成品。请安装“诗歌库”组件；不用诗歌库的话，请[先保存文件](#数据库)，再删掉这一行。
- **`backend/.env` 里没有填任何 API key 的话，可以跳过这一条**（旧示例文件里的 `your-gemini-key` 不算）。只填了 key，程序不会再因此把内容发给云端服务商：
  - **翻译：** 在 API 模式下没有选文本 provider 时，程序会用 `backend/.env` 里 `LLM_TEXT_PROVIDER` 后面写的服务商，旧的示例文件写的是 `gemini`。没有这一行时，现在使用本地模型，不再使用 Gemini；有这一行但后面是空的，翻译现在会关闭。
  - **图片：** 只有视觉 provider 是 Gemini 时，才会由它扩展背景、帮忙去掉 YouTube 画面上的文字。以前只要填了 Google key，图片就会发给它。
  - **想用 Gemini，** 请在设置里选 API 模式，把文本 provider、视觉 provider 或两者都选为 Gemini，然后保存。**只想用本地模型，** 请选本地模式并保存。
  - **模型名称：** 模型名称现在只和它的服务商一起生效。如果你在设置里填了模型名称，而 provider 还是“—”，请把 provider 也选上。`backend/.env` 里有 `LLM_TEXT_MODEL` 或 `LLM_VISION_MODEL` 的话，请也写上对应的服务商，或改在设置里选择模型。
- **`backend/.env` 里 `OLLAMA_TEXT_MODEL` 和 `OLLAMA_VISION_MODEL` 后面都没有写模型的话，可以跳过这一条。** 旧的示例文件写的是 `gemma4:e4b` 和 `qwen3-vl:8b`，除非你在设置里选了模型，程序会一直使用它们。想让程序自动选择，请把设置里的模型选为“**自动选择**”，删掉 `=` 后面的名称，下载[适合你电脑的模型](#哪个模型适合你的电脑)，再重启程序。
- **只有用自己的程序或 AI agent 调用本应用 API 时需要看：** 请求里没有指定服务商时，程序会用 `backend/.env` 里写的：翻译看 `LLM_TEXT_PROVIDER`，图片看 `LLM_VISION_PROVIDER`。没有这一行时使用本地模型（翻译以前会用 Gemini）；有这一行但后面是空的，对应的功能现在会关闭。

## 其他运行方式

- **命令行：** 不用打开网页，也不需要 Node.js，运行 `uv run --project backend msp slides song.txt -o song.pptx`。`song.txt` 是 UTF-8 文本，各节之间空一行。加 `--help` 查看全部选项。
- **在局域网使用：** 程序没有登录功能，所以默认只有本机能访问。要让其他设备使用，请在 `backend/.env` 里设置 `BACKEND_HOST=0.0.0.0`，并且只在你信任的网络里这样做。
- **分开运行开发服务器（macOS 或 Linux）：** 按 [`CONTRIBUTING.md`](CONTRIBUTING.md) 准备好后，运行 `./praise.sh`。
- **在 Mac 上作为服务运行：** 需要 Node.js 22.12 或更新版本。先运行 `uv sync --project backend --inexact`、`npm ci --prefix remotion` 和 `npm ci --prefix frontend`，再运行 `./scripts/morning-star-service.sh install`，登录后会自动启动。这个脚本还支持 `status`、`restart`、`logs`、`stop`、`start` 和 `uninstall`。
- **更新以前用 pip 安装的版本：** 在 `backend/` 里启用原来的环境，再运行一次 `pip install -r requirements.txt`，仍然会安装全部功能。如果 `python --version` 显示的版本低于 3.13，请先安装 Python 3.14（Intel 处理器的 Mac 请装 3.13），并用它新建一个环境。

## 让你自己的 AI agent 来操作

Claude Code、Codex 等 agent 可以替你制作幻灯片，也可以按你们教会的需要修改这个项目。用 agent 打开这个文件夹，直接说，例如：“用 song.docx 做一份浅色底的幻灯片。”[`AGENTS.md`](AGENTS.md) 会告诉它有哪些命令、要守哪些规则、该改哪里。

不能使用终端的 agent，可以用可选的 MCP 服务，它只提供制作幻灯片的工具。它不打开网络端口，不接受文件路径，也不会把你的 API key 交给 agent。设置方法见 [`AGENTS.md`](AGENTS.md#as-an-mcp-server)。

## 详细说明

### Word 歌词

**歌词**页面接收一个不超过 10 MB 的 `.docx`，在本机解析。它能识别常见的双语诗歌版式：

- 中英文分块，或逐节、逐行交替
- 双栏表格和按节排列的表格
- Word 自动编号、换行与分页、超链接、修订插入和文本框
- 有标签或没有标签的各节、多位数节号、重复或引用的副歌，以及结尾的 `Amen`。

每次导入都会显示所用版式、其他可能的版式、把握程度、已归类的片段数，以及没有归类的文字。把握较低或不完整的结果，必须由人确认后才能复制、导出或送往其他页面。副歌会写在每节之后，`Amen` 只在最后出现一次。

### 幻灯片与乐谱

演示文稿采用 16:9 比例和可编辑的文本框。中英文歌名、诗集名称和作者分开存放，方便在 PowerPoint 里移动。两种语言可以分别设置字号。

| 乐谱模式 | 做法 | 适合 |
|---|---|---|
| 扒谱 | `homr` 识谱，再由 Verovio 重新绘制。**安装步骤不包含它** | 希望得到干净乐谱的印刷谱 |
| 截图 | 在本机找出五线谱，直接截取原图 | 需要保留原稿和印在上面的歌词 |
| 截图（AI） | 由视觉模型找出乐谱区域 | 本机截图不够准确的复杂版面 |

页面一开始选中的是扒谱，但它需要 `homr`、Verovio 和 CairoSVG，上面的命令都不会安装它们。没有它们时，程序会自动改为截取原图，页面上不会提示。`oemer` 属于可选的 `sheet-omr` 组件，用来帮助找出“截图”漏掉的五线谱。

### 视频时间

1. **分析。** `faster-whisper` 在本机转写时间，把你的歌词与实际演唱对应起来，展开重复段落，并保存计划。分析有疑问时，视频页会指出哪些页与录音不太吻合。如果有歌词没出现在任何一页，页面会按段列出第一行漏掉的歌词。提示里会说明怎么处理。从诗歌库重新打开保存的视频时，提示还在。
2. **调整。** 预览视频，修改每一页的开始时间，用当前播放位置设定时间点，或更换标题页和任意歌词页的背景。程序可能漏掉错误。**生成前，请逐页核对歌词和开始时间。**
3. **生成。** 按保存的计划生成 MP4 和 SRT。重新生成时不会再次转写音频。

每一页歌词默认在开唱前 0.5 秒完整出现，可以在视频页调整，范围是 0 到 30 秒。字幕和卡拉 OK 高亮按实际演唱时间显示。你调整的时间会限制在音频长度内，并保持先后顺序。

此外还可以搜索和筛选图片与视频背景，让每组主歌和副歌使用同一背景，显示页码或乐谱，分别设置两种语言的字号和行距，为静态背景加上动态效果，以及加入 3 秒的结束页。

### 本地或云端模型

制作幻灯片，以及用已有歌词制作视频，都不需要 API key。YouTube 功能会连接 YouTube，制作视频时会从 Google Fonts 载入一种字体。从图片识别歌词、翻译和部分图片分析，使用你选择的模型：

| 模式 | 模型 | 数据去向 |
|---|---|---|
| 本地 | 在设置中选择的 Ollama 模型 | 只发给你的 Ollama，通常就在这台电脑上。Ollama 也提供[云端模型](https://docs.ollama.com/cloud)，需要账号，并在它的服务器上运行 |
| API | OpenAI、Anthropic、Gemini、MiniMax、通义千问或 GLM | 该次请求的文字或图片会发给你选择的服务商，对方可能收费 |

视觉服务商选择 Gemini 时，上传的背景如果不是 16:9，也会由 Gemini 扩展画面；YouTube 画面上的文字如果没能在你的电脑上去掉，也会发给 Gemini 处理。其他情况下都在你的电脑上处理。用 AI agent 操作时，它读到的歌词通常会发给它自己的服务商，与设置里的选择无关。选择模型时，浏览器只发送服务商和模型的名称，不发送 key。API key 始终留在后端，设置页只显示已配置 key 的服务商。

### 模型的速度与准确度

**为什么不是都用最新的模型？** 到 2026 年 12 月，Ollama 上的 Qwen4 和 Qwen3.8 各只有一种大小，分别是 37 GB 和 18 GB。只有 Qwen3.5 提供又小又能看图的模型。`msp doctor` 和设置页会显示适合你的 `ollama pull` 命令。在设置或 `backend/.env` 里选定的模型始终优先。如果你下载了其他模型，请到设置里选择：没有适合这台电脑内存的模型时，设置页会列出已安装的模型，旁边有“使用这个模型”按钮。

**识别双语乐谱。** 我们画了四种双语页面，让每个模型把每页各识别十次（Qwen4 五次）：

| 模型 | 文字读全 | 句子也配对正确 |
|---|---|---|
| Qwen3.8 27B | 40 次中 39 次 | 40 次中 39 次 |
| Qwen4 | 20 次中 18 次 | 20 次中 15 次 |
| Qwen3.5 9B | 40 次中 33 次 | 40 次中 28 次 |
| Qwen3.5 4B | 40 次中 20 次 | 40 次中 11 次 |
| Qwen3.5 2B | 40 次中 11 次 | 40 次中 7 次 |

- “配对正确”是指每一句都和它的译文放在一起，并且放在对的那一节。音符下面叠着两节双语歌词的那一页，只有 Qwen3.8 能做到。用其他模型时，请逐节核对。
- 2B 在 40 次里有 14 次漏掉整整一种语言，4B 有 5 次。
- **只有中文的页面也不一定读得全：** 文字读全的次数，Qwen3.8 10 次中 10 次，Qwen4 5 次中 5 次，9B 10 次中 6 次，4B 10 次中 8 次，2B 25 次中 8 次。
- 歌词和翻译一定要核对。真实的扫描谱比我们画的页面更难。

**速度与内存**，在一台台式机上测得：先只用 4 个处理器线程、不用显卡，再使用 RTX 5090 显卡。较旧的笔记本会更慢：

| 模型 | 翻译两节较短的歌词 | 识别一页双语测试谱 | 内存峰值 |
|---|---|---|---|
| **只用处理器** | | | |
| Qwen3.5 2B | 9 秒，漏掉一节 | 37 秒 | 3.1 GB |
| Qwen3.5 4B | 15 秒 | 54 秒 | 4.2 GB |
| Qwen3.5 9B * | 26 秒 | 82 秒 | 7.2 GB |
| Qwen3.8 27B * | 82 秒 | 218 秒 | 19.1 GB |
| **使用显卡** | | | |
| Qwen3.5 9B | 0.5 秒 | 1.2 秒 † | 显存 6.9 GB |
| Qwen3.8 27B | 1.0 秒 | 1.6 秒 † | 显存 17.8 GB |

| 为 2 分半钟的英文诗歌找出时间，只用处理器 | 用时 | 内存峰值 |
|---|---|---|
| Whisper `small` | 19 秒 | 0.7 GB |
| Whisper `medium` | 74 秒 | 2.5 GB |

- \* 9B 和 27B 只用处理器的两项测试，都是在电脑同时忙于其他工作时做的，用时可能偏高。2B 和 4B 测试时电脑是否忙碌，没有记录。
- † 这是程序改为要求读出两种语言之前测的，之后没有在显卡上重测。
- 每个用时都只测了一次，不含载入模型的时间。9B 的载入用了 8 到 35 秒。
- 4B 的翻译用时和内存，是用 Hugging Face 上同样大小的版本测的。Qwen4 没有测速度和内存，它的界限按下载大小估计。

### 下载大小

只做幻灯片时，Python 组件约占 60 MB 磁盘空间；全部安装约 940 MB。这不包括以下内容（大小在 Windows 上测得）：

- 内置背景，以及制作视频或用源代码运行时才需要的网页组件（约 250 MB）
- 制作视频时：生成视频的组件（约 400 MB）、Remotion 在第一次生成视频时下载的浏览器（约 300 MB；Mac 上如果装有 Chrome 就直接使用）和语音模型
- 识别较难的扫描谱时：第一次使用会下载约 110 MB 的模型文件
- AI 模型。

### 配置

不做任何配置也能运行。需要修改时，把 `backend/.env.example` 复制为 `backend/.env`，只填写你要用的部分。

| 变量 | 用途 |
|---|---|
| `DATABASE_URL` | 诗歌库使用的 PostgreSQL 连接，见[数据库](#数据库) |
| `BACKEND_HOST` / `BACKEND_PORT` | 程序监听的地址和端口，默认 `127.0.0.1` 和 `8000` |
| `FRONTEND_URL` | 允许访问的前端地址，默认为 `http://localhost:5173` |
| `LLM_TEXT_PROVIDER` | `openai`、`anthropic`、`gemini`、`minimax`、`qwen`、`glm`、`ollama`，留空则关闭。网页设置优先 |
| `LLM_VISION_PROVIDER` | 用于 OCR 和图片分析的服务商，也可以留空 |
| `LLM_TEXT_MODEL` / `LLM_VISION_MODEL` | 可选，为上面两个服务商指定模型名称，更换服务商时请一起改。在设置里选了别的服务商时不会使用 |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `GOOGLE_API_KEY` | Gemini API key |
| `MINIMAX_API_KEY` | MiniMax API key |
| `MINIMAX_BASE_URL` | MiniMax key 所属地区的地址，见 `backend/.env.example` |
| `DASHSCOPE_API_KEY` | 通义千问（阿里云 DashScope）API key |
| `ZHIPU_API_KEY` | 智谱 GLM API key |
| `OLLAMA_BASE_URL` | Ollama 的 OpenAI 兼容地址，一般是 `http://127.0.0.1:11434/v1` |
| `OLLAMA_TEXT_MODEL` / `OLLAMA_VISION_MODEL` | 本地文字与视觉模型；留空则自动选择适合这台电脑的模型 |
| `OLLAMA_REASONING_EFFORT` | 本地模型回答前思考多少，默认 `none`，速度更快 |
| `WHISPER_MODEL` | 本地语音模型；`auto` 按内存选择 `small` 或 `medium` |
| `WHISPER_COMPUTE_TYPE` | Whisper 计算类型，默认 `int8` |
| `WHISPER_CPU_THREADS` / `WHISPER_NUM_WORKERS` | 本地转写的并行设置 |
| `REMOTION_BROWSER_EXECUTABLE` | 可选，Chrome 或 Chromium 的完整路径；macOS 上会自动找到 Chrome |

不要把 `.env` 提交到版本控制。API key 不应出现在提交记录、浏览器存储、截图或 issue 里。

### 技术组成

| 部分 | 技术 |
|---|---|
| 后端 | FastAPI、Python 3.14（也支持 3.13）、`faster-whisper`、`python-pptx`、`python-docx`、`yt-dlp` |
| 前端 | React 19、Vite、TypeScript、Tailwind CSS v4 |
| 视频 | Remotion 4，命令行生成、浏览器播放器和 Remotion Studio 共用同一个组件 |
| 存储 | 草稿与成品存为文件，浏览器使用 `sessionStorage` 和 `localStorage`，诗歌库可选用 PostgreSQL |

```text
.
├── backend/
│   ├── app/routers/       HTTP 接口
│   ├── app/services/      DOCX、OCR、PPT、对齐、视频和诗歌库
│   ├── data/              内置背景素材
│   ├── scripts/           背景维护脚本
│   └── tests/             后端与解析测试
├── frontend/
│   ├── e2e/               网页的浏览器测试
│   └── src/
│       ├── pages/         各工作流页面
│       ├── components/    PPT、视频、布局和共用界面
│       ├── hooks/         语言、草稿、文件、设置和恢复状态
│       └── utils/         页面之间传递内容
├── remotion/              共用的敬拜视频组件
├── scripts/               Mac 服务，以及制作和试用发布 ZIP 的脚本
├── praise.sh              开发用启动脚本
├── AGENTS.md              给 AI agent 的说明
├── CONTRIBUTING.md        贡献流程与规范
├── REVIEW.md              审查与实际试用规则
└── CLAUDE.md              架构说明
```

## 版权与隐私

- 投影或分享受版权保护的歌词、乐谱、录音，以及由它们制作的成品，须由你自行取得许可。
- 上传的文件、成品和草稿都留在你的电脑上。只有你选择的云端模型处理文字或图片时，程序才会把这些内容发出去。[你使用的 AI agent](#本地或云端模型) 可能会把读到的内容发给它自己的服务商。
- **成品做好后请马上下载。** 程序每次启动时，会删除一小时以前的成品，以及一周以前上传的乐谱和图片，只保留诗歌库和视频草稿用到的。任务中断时留下的视频等临时文件，也是一小时后删除。只要还有分析过音频的视频草稿，从 PPT 提取的背景图和乐谱截图都会保留。你加进背景库的背景一直保留。用 `msp slides` 或由 agent 制作的文件不会被删除。
- **清除当前内容**会清空当前页面。在视频页，它还会删除诗歌库没有用到的分析文件和视频；如果读不到诗歌库，这些文件会保留。加入的乐谱也会删除，除非存过的诗歌还在使用。在其他页面，已生成的 PowerPoint 文件要等下次启动时才清理。
- 生成视频用的 [Remotion](https://www.remotion.dev/docs/license) 有自己的许可证。个人、非营利机构和不超过三名雇员的营利组织可以免费使用，更大的需要付费。
- 部分内置背景有各自的作者和许可，列在 [`CREDITS.md`](backend/data/backgrounds/defaults/CREDITS.md) 里。公开分享的作品用了标明 CC BY 或 CC BY-SA 的照片，或用它做成的动态背景时，请注明作者。程序不会自动加上。

## 测试范围

自动检查在 Windows、macOS（苹果芯片）和 Linux 上使用 Python 3.14，只做幻灯片的安装和全部 Python 组件各测一遍。在 Linux 上，全部 Python 组件还用 Python 3.13 测试。发布 ZIP 也在三个系统上试过：不装 Node.js 就能启动，并做出 PowerPoint 文件。我们在 Windows 上动手做过幻灯片和一段短视频，也在 Linux 上从头安装过只做幻灯片的版本。我们也把幻灯片存进了真实的 PostgreSQL 诗歌库，并重新打开过。

还没有试过的：

- 在 Mac 上动手使用（包括服务脚本），以及在 Linux 上制作视频
- 任何云端模型
- 为中文演唱找出时间，包括内存不到 12 GB 时默认的 Whisper `small`
- 真实的扫描谱，以及用 `homr` 扒谱
- 从 YouTube 视频画面读歌词的完整流程
- 把真实的视频存进诗歌库
- ffmpeg 和 poppler 的安装命令，以及上面的数据库步骤。

在 Linux 上，视频里的中文可能需要先安装中文字体，例如 Noto Sans CJK。

## 参与贡献

开始较大的改动前，请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，并按 [`REVIEW.md`](REVIEW.md) 审查和实际试用。[`CLAUDE.md`](CLAUDE.md) 说明了设计：共用的 Remotion 组件、音频计划、模型选择和文件清理。

请用 `git clone https://github.com/EquipWorks/morning-star-praise.git` 取得代码，发布 ZIP 里的测试不完整。提交 pull request 前，请运行（`npm test` 需要 Node.js 22.18 或更新版本；PowerShell 拦住 `npm` 时，改用 `npm.cmd`）：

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

后端有一项测试会读取真实的 YouTube 字幕，需要联网，YouTube 不可用时可能失败，请单独说明，或像 GitHub 上的自动检查那样用 `-m "not network"` 跳过。通过检查不能代替实际试用。请用真实的内容试一遍你改动的页面或接口，并在 pull request 里写明输入、结果，以及你顺带检查的一项相邻功能。

## 安全

发现安全问题时，请用 [GitHub 的私密报告表单](https://github.com/EquipWorks/morning-star-praise/security/advisories/new)私下告诉我们，不要发在公开的 issue 里。

## 许可证

GNU 通用公共许可证第三版或更高版本（`GPL-3.0-or-later`），全文见 [`LICENSE`](LICENSE)。

Copyright (C) 2026 Leo Song.

## 关于 EquipWorks

Morning Star Praise 是 [EquipWorks](https://equipworks.org/cn) 的项目。EquipWorks 是一个以 AI 为原生开发方式的基督教技术事工，以免费和开源技术装备教会、基督教事工及个人，共同服事神的国度，目前仍处于组织筹建阶段。

[作品集](https://equipworks.org/cn/portfolio) · [如何工作](https://equipworks.org/cn/how-we-work) · [参与其中](https://equipworks.org/cn/get-involved)
