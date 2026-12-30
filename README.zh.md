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
| Word 歌词 | 按固定规则导入双语 `.docx`，显示把握程度和已归类的原文比例；没有归类的文字必须由人处理，并可导出整理好的 `_v2.docx`。 |
| 幻灯片 | 生成可编辑的 16:9 PowerPoint，歌名信息单独存放，支持双语歌词、页码、可重复使用的背景和乐谱图片。 |
| 乐谱 | 重新绘制干净的乐谱、截取原图，或让视觉模型找出乐谱区域。 |
| 敬拜视频 | 分析录音，找出实际演唱的顺序，逐页调整时间和背景，再生成 1080p MP4 与 SRT。 |
| 本地草稿 | 切换页面时保留表单、文件、分析、时间和成品，直到你点击清除。 |
| 诗歌库 | 有 PostgreSQL 时，保存完成的幻灯片和视频，以及可以继续编辑的快照。 |

歌词也可以直接粘贴，或从 YouTube、PowerPoint、图片和 PDF 中提取。

**以你确认的歌词为准。** 音频转写只用来找出歌词在什么时间演唱。幻灯片、视频画面和字幕里的文字，都来自你校对过的歌词，所以转写的错误不会变成发布的文字。

### 页面

- **歌词：** 导入、校对、整理双语 Word 歌词，再送往其他页面。
- **幻灯片：** 排版单语或双语歌词，生成 PPTX。
- **YouTube：** 从字幕或视频画面提取歌词。
- **乐谱：** 识别乐谱中的歌词，并切分乐谱供幻灯片使用。
- **视频：** 分析音频、调整时间、预览、生成和重新生成。
- **诗歌库：** 重新打开保存过的幻灯片和视频。
- **设置：** 在本浏览器保存版式默认值，选择本地或云端模型。

## 快速开始

支持 Windows、macOS 和 Linux。先安装两样东西：

- [uv](https://docs.astral.sh/uv/getting-started/installation/)，它会自动准备合适的 Python
- [Node.js](https://nodejs.org) 22 或更新版本

然后下载代码（[ZIP](https://github.com/EquipWorks/morning-star-praise/archive/refs/heads/main.zip) 或 `git clone`），在它的文件夹里打开终端，运行：

```bash
uv run --project backend msp serve
```

如果 Windows 阻止 `msp.exe` 运行，请改用 `uv run --project backend python -m app.cli serve`。

浏览器会打开 [localhost:8000](http://localhost:8000)。第一次启动会安装所需组件并生成网页，以后几秒就能启动。按 `Ctrl+C` 停止。处理歌词、Word 文件和 PowerPoint 幻灯片，到这里就够了，不需要账号、API key 或数据库。

### 按需添加功能

每一项都是可选的。先停止程序，在同一个文件夹里运行命令，再重新启动。

| 想使用 | 运行 | 另外安装 |
|---|---|---|
| 歌词视频 | `uv sync --project backend --inexact --extra video`<br>`npm ci --prefix remotion` | |
| 乐谱截图 | `uv sync --project backend --inexact --extra sheet` | `poppler`，用于 PDF 乐谱 |
| 较难识别的扫描谱 | `uv sync --project backend --inexact --extra sheet-omr` | |
| YouTube 歌词 | `uv sync --project backend --inexact --extra youtube` | `ffmpeg` |
| 翻译和识别图片 | `uv sync --project backend --inexact --extra llm` | [Ollama](https://ollama.com)，或 API key |
| 诗歌库 | `uv sync --project backend --inexact --extra library` | PostgreSQL 14 或更新版本 |

`--extra all` 会一次装好所有 Python 组件。想知道这台电脑上哪些部分已经就绪、其他部分还缺什么，运行：

```bash
uv run --project backend msp doctor
```

### 内存较小的电脑

基础安装约 60 MB，全部安装约 940 MB（都不含内置背景）。语音和 AI 模型会按你的内存选择：

| 内存 | 本地 AI 模型（Ollama） | 下载大小 | 制作视频的语音模型 |
|---|---|---|---|
| 不到 12 GB | `qwen3.5:2b` | 2.7 GB | Whisper `small` |
| 12 GB 以上 | `qwen3.5:4b` | 3.3 GB | Whisper `medium` |
| 24 GB 以上 | `qwen3.5:9b` | 6.6 GB | Whisper `medium` |
| 56 GB 以上 | `qwen4:35b-a3b` | 37 GB | Whisper `medium` |

**为什么不是都用 Qwen4？** 到 2026 年 12 月，Ollama 上的 Qwen4 只有 37 GB 这一种大小。较小的电脑改用 Qwen3.5，它是同时提供小模型、又能看图的最新一代。`msp doctor` 和设置页会显示适合你的 `ollama pull` 命令。如果你已经在用别的模型，它会继续工作；你自己指定的模型始终优先。

以下是在一台台式机上的实测，只用 4 个处理器线程，不用显卡。较旧的笔记本会更慢：

| 任务 | 模型 | 用时 | 内存峰值 |
|---|---|---|---|
| 识别一页简单的双语测试谱 | Qwen3.5 2B / 4B | 46 秒 / 66 秒 | 3.1 GB / 4.2 GB |
| 翻译两小节歌词 | Qwen3.5 2B / 4B | 9 秒 / 15 秒 | 3.1 GB / 4.2 GB |
| 为 2 分半钟的诗歌找出时间 | Whisper `small` / `medium` | 19 秒 / 74 秒 | 0.7 GB / 2.5 GB |

两种大小的 Qwen 都正确识别了测试页。测试页是我们自己画的，真实的扫描谱会更难。2B 的翻译较差，漏掉了一节。内存是 8 GB 时，可以关掉其他程序后试用 4B（在设置里选择），或人工翻译、使用云端模型，并且一定要核对结果。测试 4B 时用的是 Hugging Face 上同样大小的版本。9B 和 Qwen4 的内存要求是按下载大小估计的，没有实测。

### 更新

下载新代码后，把上表里你用到的 `uv sync` 命令再运行一次。如果你制作视频，也再运行一次 `npm ci --prefix remotion`。其余部分由 `msp serve` 自动更新。

### 其他运行方式

- **命令行：** 不需要网页和 Node.js，运行 `uv run --project backend msp slides song.txt -o song.pptx`。加 `--help` 查看全部选项。
- **在局域网使用：** 程序没有登录功能，所以默认只有本机能访问。要让其他设备使用，请在 `backend/.env` 里设置 `BACKEND_HOST=0.0.0.0`，并且只在你信任的网络里这样做。
- **分开运行开发服务器（macOS 或 Linux）：** 按 [`CONTRIBUTING.md`](CONTRIBUTING.md) 准备好后，运行 `./praise.sh`。
- **在 Mac 上作为服务运行：** 做好同样的准备后，运行 `./scripts/morning-star-service.sh install`，登录后会自动启动。这个脚本还支持 `status`、`restart`、`logs`、`stop`、`start` 和 `uninstall`。
- **更新以前用 pip 安装的版本：** 在 `backend/` 里启用原来的环境，再运行一次 `pip install -r requirements.txt`，仍然会安装全部功能。

## 让你自己的 AI agent 来操作

Claude Code、Codex 等 agent 可以替你制作幻灯片，也可以按你们教会的需要修改这个项目。用 agent 打开这个文件夹，直接说，例如：“用 song.docx 做一份浅色底的幻灯片。”[`AGENTS.md`](AGENTS.md) 会告诉它有哪些命令、要守哪些规则、该改哪里。

不能使用终端的 agent，可以用可选的 MCP 服务，它只提供制作幻灯片的工具。它不打开网络端口，不读取文件，也看不到你的 API key。设置方法见 [`AGENTS.md`](AGENTS.md#as-an-mcp-server)。

## 详细说明

### Word 歌词

**歌词**页面接收一个不超过 10 MB 的 `.docx`，在本机解析。它能识别常见的双语诗歌版式：

- 中英文分块，或逐节、逐行交替
- 双栏表格和按节排列的表格
- Word 自动编号、换行与分页、超链接、修订插入和文本框
- 有标签或没有标签的各节、多位数节号、重复或引用的副歌，以及结尾的 `Amen`。

每次导入都会显示所用版式、其他可能的版式、把握程度、已归类的片段数，以及没有归类的文字。把握较低或不完整的结果，必须由人确认后才能复制、导出或送往其他页面。副歌会写在每节之后，`Amen` 只在最后出现一次。

### 幻灯片与乐谱

演示文稿采用 16:9 比例和可编辑的文本框。中英文歌名、诗集名称和作者分开存放，方便在 PowerPoint 里移动。两种语言可以分别设置字号和行距。

| 乐谱模式 | 做法 | 适合 |
|---|---|---|
| 扒谱 | `homr` 识谱，再经 MusicXML 和 Verovio 重新绘制 | 希望得到干净乐谱的印刷谱 |
| 截图 | 在本机找出五线谱，直接截取原图 | 需要保留原稿和印在上面的歌词 |
| 截图（AI） | 由视觉模型找出乐谱区域 | 本机截图不够准确的复杂版面 |

没有 `homr` 或 Verovio 时，扒谱会自动改用截图。可选的 `homr` 需要 Python 3.11。`oemer` 属于可选的 `sheet-omr` 组件，是本机查找五线谱的备用方法。

### 视频时间

1. **分析。** `faster-whisper` 在本机转写时间，把你的歌词与实际演唱对应起来，展开重复段落，并保存计划。
2. **调整。** 预览视频，修改每一页的开始时间，用当前播放位置设定时间点，或更换标题页和任意歌词页的背景。
3. **生成。** 按保存的计划生成 MP4 和 SRT。重新生成时不会再次转写音频。

歌词页会在开唱前 0.5 秒完整出现。间奏超过 8 秒时，下一页提前 5 秒出现。字幕和卡拉 OK 高亮按实际演唱时间。你调整的时间会限制在音频长度内，并保持先后顺序。

此外还可以搜索和筛选图片与视频背景，让每组主歌和副歌使用同一背景，显示页码或乐谱，为静态背景加上动态效果，以及加入 3 秒的结束页。

### 本地或云端模型

制作幻灯片，以及用已有歌词制作视频，都不需要 API key。从图片识别歌词、翻译和部分图片分析，使用你选择的模型：

| 模式 | 模型 | 数据去向 |
|---|---|---|
| 本地 | 在设置中选择的 Ollama 模型 | 留在你的电脑上 |
| API | OpenAI、Anthropic、Gemini、MiniMax、通义千问或 GLM | 该次请求的文字或图片会发给你选择的服务商 |

浏览器只发送服务商和模型的名称。API key 始终留在后端，设置页只显示已配置 key 的服务商。

### 配置

不做任何配置也能运行。需要修改时，把 `backend/.env.example` 复制为 `backend/.env`，只填写你要用的部分。

| 变量 | 用途 |
|---|---|
| `DATABASE_URL` | 诗歌库使用的 PostgreSQL 连接 |
| `BACKEND_HOST` / `BACKEND_PORT` | 程序监听的地址和端口，默认 `127.0.0.1` 和 `8000` |
| `FRONTEND_URL` | 允许访问的前端地址，默认为 `http://localhost:5173` |
| `LLM_TEXT_PROVIDER` | `openai`、`anthropic`、`gemini`、`minimax`、`qwen`、`glm`、`ollama`，或留空 |
| `LLM_VISION_PROVIDER` | 用于 OCR 和图片分析的服务商 |
| `LLM_TEXT_MODEL` / `LLM_VISION_MODEL` | 可选，指定该服务商的模型 |
| `OPENAI_API_KEY` | OpenAI API key |
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `GOOGLE_API_KEY` | Gemini API key |
| `MINIMAX_API_KEY` | MiniMax API key |
| `DASHSCOPE_API_KEY` | 通义千问（阿里云 DashScope）API key |
| `ZHIPU_API_KEY` | 智谱 GLM API key |
| `OLLAMA_BASE_URL` | Ollama 的 OpenAI 兼容地址，一般是 `http://127.0.0.1:11434/v1` |
| `OLLAMA_TEXT_MODEL` / `OLLAMA_VISION_MODEL` | 本地文字与视觉模型；留空则自动选择适合这台电脑的 |
| `OLLAMA_REASONING_EFFORT` | 本地模型回答前思考多少，默认 `none`，速度更快 |
| `WHISPER_MODEL` | 本地语音模型；`auto` 按内存选择 `small` 或 `medium` |
| `WHISPER_COMPUTE_TYPE` | Whisper 计算类型，默认 `int8` |
| `WHISPER_CPU_THREADS` / `WHISPER_NUM_WORKERS` | 本地转写的并行设置 |
| `REMOTION_BROWSER_EXECUTABLE` | 可选，Chrome 或 Chromium 的完整路径；macOS 上会自动找到 Chrome |

不要把 `.env` 提交到版本控制。API key 不应出现在提交记录、浏览器存储、截图或 issue 里。

### 技术组成

| 部分 | 技术 |
|---|---|
| 后端 | FastAPI、Python 3.11、`faster-whisper`、`python-pptx`、`python-docx`、`yt-dlp` |
| 前端 | React 19、Vite、TypeScript、Tailwind CSS v4 |
| 视频 | Remotion 4，命令行生成、浏览器播放器和 Remotion Studio 共用同一个组件 |
| 存储 | 草稿与成品存为文件，浏览器使用 `sessionStorage` 和 `localStorage`，诗歌库可选用 PostgreSQL |

```text
.
├── backend/
│   ├── app/routers/       HTTP 接口
│   ├── app/services/      DOCX、OCR、PPT、对齐、视频和诗歌库
│   ├── data/              内置背景素材
│   └── tests/             后端与解析测试
├── frontend/
│   └── src/
│       ├── pages/         各工作流页面
│       ├── components/    PPT、视频、布局和共用界面
│       ├── hooks/         语言、草稿、文件、设置和恢复状态
│       └── utils/         页面之间传递内容
├── remotion/              共用的敬拜视频组件
├── scripts/               本机服务与背景维护脚本
├── praise.sh              一键启动
├── AGENTS.md              给 AI agent 的说明
├── CONTRIBUTING.md        贡献流程与规范
├── REVIEW.md              审查与实际试用规则
└── CLAUDE.md              架构说明
```

## 版权与隐私

- 投影或分享受版权保护的歌词、乐谱、录音，以及由它们制作的成品，须由你自行取得许可。
- 上传的文件、成品和草稿都留在你的电脑上，除非你为某次请求选择了云端模型。
- 切换页面后草稿仍会保留。点击“清除当前内容”会删除草稿，以及没有其他地方使用的分析文件。
- 大型语音、识谱和视觉模型可能超出小型电脑的内存，请按需要选择较小的模型。

## 参与贡献

开始较大的改动前，请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，并按 [`REVIEW.md`](REVIEW.md) 审查和实际试用。[`CLAUDE.md`](CLAUDE.md) 说明了设计：共用的 Remotion 组件、音频计划、模型选择和文件清理。

提交 pull request 前，请运行：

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

后端有一项测试会读取真实的 YouTube 字幕，需要联网，YouTube 不可用时可能失败，请单独说明，或像 GitHub 上的自动检查那样用 `-m "not network"` 跳过。通过检查不能代替实际试用。请用真实的内容试一遍你改动的页面或接口，并在 pull request 里写明输入、结果，以及你顺带检查的一项相邻功能。

## 安全

发现安全问题时，请用 [GitHub 的私密报告表单](https://github.com/EquipWorks/morning-star-praise/security/advisories/new)私下告诉我们，不要发在公开的 issue 里。

## 许可证

GNU 通用公共许可证第三版或更高版本（`GPL-3.0-or-later`），全文见 [`LICENSE`](LICENSE)。

Copyright (C) 2026 Leo Song.

## 关于 EquipWorks

Morning Star Praise 是 [EquipWorks](https://equipworks.org/cn) 的项目。EquipWorks 是一个以 AI 为原生开发方式的基督教技术事工，以免费和开源技术装备教会、基督教事工及个人，共同服事神的国度，目前仍处于组织筹建阶段。

[作品集](https://equipworks.org/cn/portfolio) · [如何工作](https://equipworks.org/cn/how-we-work) · [参与其中](https://equipworks.org/cn/get-involved)
