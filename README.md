# ⚡ Universal Downloader

> **Resilient, intelligent, parallel video downloader.**  
> Downloads publicly accessible videos at the best available resolution — from thousands of sites — using a primary `yt-dlp` engine with an automatic `Playwright` screen-recording fallback.

| | |
|---|---|
| **Author** | Prashant Savadi |
| **Email** | [prsh.jkd@gmail.com](mailto:prsh.jkd@gmail.com) |
| **LinkedIn** | [linkedin.com/in/prashant-savadi](https://www.linkedin.com/in/prashant-savadi) |
| **License** | Individual Use Only (IUO-1.0) — Personal & hobby use only. Commercial and organisational use prohibited. |
| **Year** | 2026 |

---

## Table of Contents

1. [Features](#features)
2. [Architecture Overview](#architecture-overview)
3. [Prerequisites](#prerequisites)
4. [Setting Up a Python Virtual Environment](#setting-up-a-python-virtual-environment)
   - [Windows](#windows)
   - [macOS](#macos)
   - [Linux](#linux)
5. [Installation](#installation)
6. [Usage](#usage)
   - [Web UI Mode (Default)](#web-ui-mode-default)
   - [Web UI Layout](#web-ui-layout)
   - [Headless CLI Mode](#headless-cli-mode)
   - [All CLI Flags](#all-cli-flags)
7. [Progress Event Fields](#progress-event-fields)
8. [Parallel Download Design](#parallel-download-design)
9. [Project Structure](#project-structure)
10. [Logging](#logging)
11. [Troubleshooting](#troubleshooting)

---

## Features

| Feature | Detail |
|---|---|
| 🚀 **True parallel downloads** | All URLs start simultaneously via `ThreadPoolExecutor` + `asyncio.gather` |
| 🧠 **Intelligent engine** | `yt-dlp` primary → Playwright screen-recording fallback, automatic |
| 🌐 **Web UI – dual-panel layout** | In-Progress panel (left) + Completed panel (right); newest activity always at top |
| 📊 **Completion counter** | Large `X / Y Files Completed` badge in the hero header, live-updating |
| 📦 **File size display** | Live `downloaded / total` size on active cards; final size shown on completed cards |
| 🖥️ **Headless CLI** | Rich live terminal table with per-URL progress bars, colour-coded statuses |
| 📡 **Real-time progress** | WebSocket streaming in Web UI; thread-safe Rich `Live` table in CLI |
| 📁 **Flexible output** | `--output` flag; defaults to `./app/downloads/` |
| 🔧 **Worker control** | `--workers N` scales parallelism; defaults to `cpu_count × 2` (max 32) |
| 📝 **Structured logging** | Timestamped `.log` files in `logs/`; zero `print()` statements |

---

## Architecture Overview

```
main.py  ──► Web UI mode  ──► api/server.py  ──► download_batch_async()
         └──► CLI mode    ──► cli/headless.py ──► download_batch_sync()
                                                         │
                                              ┌──────────▼──────────┐
                                              │  core/engine.py      │
                                              │  ThreadPoolExecutor  │
                                              │  + asyncio.gather    │
                                              └─┬──────────┬────────┘
                                                │          │
                                   yt_dlp_handler  fallback_recorder
                                   (primary)        (Playwright)
```

### Parallelism Strategy

| Mode | Mechanism | Details |
|---|---|---|
| **Web UI** | `asyncio.gather` + shared `ThreadPoolExecutor` | Single executor created at server startup; `yt-dlp` (sync) runs in threads, Playwright (async) runs as coroutines. All URLs start at the same time. |
| **CLI** | `ThreadPoolExecutor` + `as_completed` | Each URL gets its own thread. Results are processed as they finish (not in submission order). Playwright fallback creates its own per-thread event loop to avoid conflicts. |

---

## Prerequisites

| Requirement | Minimum Version | Notes |
|---|---|---|
| Python | 3.9+ | Must be on `PATH` |
| FFmpeg | Any recent | Required by `yt-dlp` for merging video+audio streams |
| Chromium | Installed via Playwright | Required only for the fallback recording method |

### Installing FFmpeg

| Platform | Command |
|---|---|
| **Windows** | `winget install ffmpeg` or download from [ffmpeg.org](https://ffmpeg.org/download.html) |
| **macOS** | `brew install ffmpeg` |
| **Linux (Debian/Ubuntu)** | `sudo apt-get install ffmpeg` |

---

## Installation

```bash
# 1. Clone / navigate to the project root
cd universal-downloader

# 2. (Recommended) Create a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Install Playwright's Chromium browser (for the fallback method)
playwright install chromium
```

---

## Usage

All commands are run from inside the `universal-downloader/` directory (where `requirements.txt` lives).

### Web UI Mode (Default)

```bash
python -m app.main
```

Then open **[http://localhost:8000](http://localhost:8000)** in your browser.

**Custom port and worker count:**
```bash
python -m app.main --port 9000 --workers 16
```

---

### Web UI Layout

```
┌──────────────────────────────────────────────────────┐
│  ⚡ Universal Downloader          [ 3 / 7 Completed ] │  ← hero header with live fraction counter
│  stat chips: ● 4 active  ● 3 done  ● 0 failed        │
├──────────────────────────────────────────────────────┤
│  URL input textarea  │  Workers: [8]  [ ▶ Start ]     │  ← input card
├─────────────────────┬────────────────────────────────┤
│  ⬇ IN PROGRESS  [4] │  ✅ COMPLETED  [3]             │  ← two-column work area
│  ─────────────────  │  ──────────────────────────    │
│  ● newest active ↑  │  ✅ video-title.mp4   128 MB   │
│  ● ...              │  ✅ another-video.mp4  54 MB   │
│  ● ...              │  ❌ failed-url.mp4   failed    │
│  ● oldest active ↓  │                                │
└─────────────────────┴────────────────────────────────┘
```

**In-Progress panel (left)**
- Each active download is shown as a card with:
  - The source URL
  - A colour-coded status badge (`Pending`, `Downloading`, `Fallback`, `Processing`)
  - An animated progress bar with live **percentage**
  - Live **size** — `downloaded / total` (e.g. `57.3 MB / 128.4 MB`)
  - **Speed** (e.g. `4.2 MiB/s`) and **ETA**
- The card with the **most recent activity always sorts to the top** automatically

**Completed panel (right)**
- Shows a compact row for every finished (or failed) download:
  - ✅ / ❌ icon
  - **Filename** of the saved file (not just the URL)
  - **Final file size** (e.g. `128.4 MB`)
- Newest completions appear at the top

**Hero counter** (`X / Y Files Completed`)
- Large gradient number always visible at the top-right regardless of scroll position

**Stat chips** (below the header)
- 4 live badges: active · completed · failed · total

**WebSocket auto-reconnect**: if the connection drops, the UI retries every 3 seconds automatically.

---

### Headless CLI Mode

Prepare a JSON file listing the URLs to download:

```json
{
  "urls": [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://vimeo.com/123456789",
    "https://twitter.com/user/status/123456"
  ]
}
```

Run the CLI:

```bash
python -m app.main --no-gui urls.json
```

**All three URLs will download in parallel.** A Rich live table renders in your terminal:

```
╭─ Universal Downloader – 3 task(s) | 2 done · 0 failed · 6 workers ──────────╮
│  #  URL                                Status      Progress   Speed       ETA │
│  1  https://youtube.com/watch?v=dQw…  ✔ completed  100.0%   N/A       00:00  │
│  2  https://vimeo.com/123456789        Downloading   57.3%  4.2 MiB/s   0:12  │
│  3  https://twitter.com/user/status…  ✔ completed  100.0%   N/A       00:00  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

**With a custom output directory and worker count:**
```bash
python -m app.main --no-gui urls.json --output D:\Videos --workers 12
```

---

### All CLI Flags

| Flag | Default | Description |
|---|---|---|
| `--no-gui <path>` | *(not set)* | Run in headless CLI mode. Provide path to a JSON file with a `urls` list. |
| `--output <path>` | `./app/downloads/` | Directory where downloaded files are saved. Created automatically if it does not exist. |
| `--workers <N>` | `cpu_count × 2` (max 32) | Maximum number of parallel download threads. Scales automatically to your CPU; override here. |
| `--port <PORT>` | `8000` | TCP port for the Web UI server (ignored in `--no-gui` mode). |

**Examples:**

```bash
# Web UI on port 8080, capped at 20 parallel workers
python -m app.main --port 8080 --workers 20

# CLI, 4 URLs in parallel, save to a custom folder
python -m app.main --no-gui my_urls.json --output ~/Downloads/videos --workers 4

# Minimal — uses all defaults
python -m app.main
```

---

## Parallel Download Design

### Worker Count Formula

```
default_workers = min(32, cpu_count × 2)
```

Network I/O is the bottleneck for downloads, not CPU. Running `2 × cpu_count` threads saturates bandwidth efficiently without over-subscribing the CPU. The hard cap of 32 prevents runaway resource usage on high-core-count machines.

### How Each Mode Achieves Parallelism

**CLI (`--no-gui`)**
```
ThreadPoolExecutor(max_workers=N)
  ├── Thread 1 → download_video_sync(url_1, ...)
  ├── Thread 2 → download_video_sync(url_2, ...)
  └── Thread N → download_video_sync(url_N, ...)
          └── Each thread: yt-dlp (sync) → Playwright fallback (own event loop)
```
`as_completed()` processes results the moment any thread finishes, keeping the Rich table always current.

**Web UI (FastAPI)**
```
POST /api/download
  └── BackgroundTask: download_batch_async(urls)
        └── asyncio.gather(
              download_video_async(url_1, executor),
              download_video_async(url_2, executor),
              ...
            )
              ├── yt-dlp runs in shared ThreadPoolExecutor (non-blocking)
              └── Playwright fallback runs as async coroutine
```
Progress is bridged from worker threads to the main asyncio event loop via `run_coroutine_threadsafe`, keeping WebSocket broadcasts thread-safe.

---

## Progress Event Fields

Every progress update emitted by `yt_dlp_handler.py` (and forwarded via WebSocket to the UI) contains these fields:

| Field | Type | Example | Description |
|---|---|---|---|
| `url` | `str` | `"https://…"` | The source URL being downloaded |
| `status` | `str` | `"downloading"` | One of: `pending`, `starting`, `downloading`, `processing`, `fallback_started`, `recording`, `completed`, `failed` |
| `percentage` | `float` | `57.3` | 0–100, current download progress |
| `speed` | `str` | `"4.2 MiB/s"` | Current download speed, or `N/A` |
| `eta` | `str` | `"0:12"` | Estimated time remaining, or `N/A` |
| `downloaded_str` | `str` | `"57.3 MB"` | Human-readable bytes downloaded so far |
| `total_str` | `str` | `"128.4 MB"` | Human-readable total file size (or `?` if unknown) |
| `filename` | `str` | `"Cool Video.mp4"` | Basename of the output file (populated on completion) |

> **Tip for CLI mode**: the `downloaded_str` / `total_str` / `filename` fields are also available in `headless.py` state dicts and can be added to the Rich table columns if desired.

---

## Project Structure

```
universal-downloader/
├── app/
│   ├── main.py                  # Entry point & argument parsing (--no-gui, --workers, --port, --output)
│   ├── core/
│   │   ├── engine.py            # Orchestrator: yt-dlp → fallback; batch_sync & batch_async
│   │   ├── yt_dlp_handler.py    # Primary download method (yt-dlp)
│   │   └── fallback_recorder.py # Playwright headless screen-recording fallback
│   ├── api/
│   │   ├── server.py            # FastAPI app, /api/download, /ws, startup executor
│   │   └── websockets.py        # WebSocket ConnectionManager (broadcast to all clients)
│   ├── cli/
│   │   └── headless.py          # Parallel CLI: ThreadPoolExecutor + Rich Live table
│   ├── utils/
│   │   └── logger.py            # Timestamped log-file setup (no print() anywhere)
│   └── web/
│       └── index.html           # Single-page Web UI — dual-panel (In Progress | Completed)
├── downloads/                   # Default output directory (auto-created)
├── logs/                        # Timestamped log files (auto-created)
├── requirements.txt
└── README.md
```

### Key UI file — `app/web/index.html`

| JS function | Role |
|---|---|
| `connectWS()` | Opens WebSocket, auto-reconnects on close |
| `startDownload()` | Posts URLs + worker count to `/api/download`, creates pending cards |
| `applyUpdate(data)` | Routes incoming WS event to active or completed section |
| `ensureActiveCard(url)` | Creates an in-progress card if it doesn't exist |
| `updateActiveCard(url)` | Patches bar width, size, speed, ETA, badge on every tick |
| `bubbleToTop(url)` | Moves the most recently updated card to the top of the list |
| `upsertDoneCard(url)` | Inserts or updates the compact completed/failed row |
| `refreshCounters()` | Updates stat chips, fraction counter, section badges |

---

## Logging

Every run produces a new log file:

```
logs/
└── downloader_20260221_172645.log
```

Log entries follow the format:
```
2026-02-21 17:26:45,123 - universal_downloader - INFO  - Engine: Attempting primary method (yt-dlp) for https://...
2026-02-21 17:26:47,890 - universal_downloader - INFO  - Engine: Successfully downloaded https://...
2026-02-21 17:26:47,891 - universal_downloader - INFO  - Batch-sync: Finished. 3/3 succeeded.
```

Levels used:

| Level | When |
|---|---|
| `INFO` | Normal operation (start, success, finish) |
| `WARNING` | Non-fatal events (yt-dlp failed, falling back to Playwright) |
| `ERROR` | Failures (download failed, file not found, parse error) |

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| `FileNotFoundError: ffmpeg` | FFmpeg not on PATH | Install FFmpeg and restart your terminal |
| `playwright._impl._api_types.Error` | Playwright browsers not installed | Run `playwright install chromium` |
| `ModuleNotFoundError` | Missing packages | Run `pip install -r requirements.txt` |
| WebSocket shows "Disconnected" | Server not running or wrong port | Ensure `python -m app.main` is active; check `--port` |
| All downloads show "failed" | Site uses DRM or bot protection | DRM-protected content cannot be downloaded; bot-protected sites may need cookies (see `yt-dlp` docs) |
| Very slow downloads despite high `--workers` | Network bandwidth saturated | Workers don't increase bandwidth; reduce `--workers` if CPU spikes |
| `JSONDecodeError` in CLI mode | Malformed JSON file | Validate your file at [jsonlint.com](https://jsonlint.com) |

### Passing Cookies to yt-dlp (for age-gated or login-required videos)

Export cookies from your browser using the [Get cookies.txt](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) extension, then modify `yt_dlp_handler.py`:

```python
ydl_opts = {
    ...
    'cookiefile': '/path/to/cookies.txt',
}
```

---

## Setting Up a Python Virtual Environment

A virtual environment isolates the project's dependencies from your global Python installation, preventing version conflicts between projects. It is **strongly recommended** to always work inside one.

> **Minimum Python version required:** 3.9+
> Check yours: `python --version` (Windows) or `python3 --version` (macOS / Linux)

---

### Windows

> Works with **PowerShell** and **Command Prompt** on Windows 10 / 11.

#### Step 1 — Verify Python is installed

```powershell
python --version
```

If the command is not found, download the installer from [python.org/downloads](https://www.python.org/downloads/).  
During installation make sure to **tick "Add Python to PATH"** before clicking *Install Now*.

#### Step 2 — Navigate to the project directory

```powershell
cd C:\path\to\universal-downloader
```

#### Step 3 — Create the virtual environment

```powershell
python -m venv .venv
```

This creates a `.venv\` folder inside the project directory containing a private Python interpreter and `pip`.

#### Step 4 — Activate the virtual environment

```powershell
# PowerShell
.venv\Scripts\Activate.ps1
```

```cmd
:: Command Prompt (cmd.exe)
.venv\Scripts\activate.bat
```

You will see `(.venv)` prepended to your prompt — that confirms the environment is active.

> **PowerShell execution-policy error?** Run this once, then retry activation:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

#### Step 5 — Deactivate when done

```powershell
deactivate
```

---

### macOS

> Default shell on macOS 12+ is **zsh**.

#### Step 1 — Verify Python is installed

```zsh
python3 --version
```

If not found, install via [Homebrew](https://brew.sh/):

```zsh
brew install python
```

#### Step 2 — Navigate to the project directory

```zsh
cd /path/to/universal-downloader
```

#### Step 3 — Create the virtual environment

```zsh
python3 -m venv .venv
```

#### Step 4 — Activate the virtual environment

```zsh
source .venv/bin/activate
```

You will see `(.venv)` prepended to your prompt.

#### Step 5 — Deactivate when done

```zsh
deactivate
```

---

### Linux

> Tested on **Ubuntu 22.04 / Debian 12 / Fedora 39** with **bash**.

#### Step 1 — Install Python and venv

On Debian/Ubuntu, `venv` is sometimes a separate package:

```bash
# Debian / Ubuntu
sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip

# Fedora / RHEL
sudo dnf install -y python3 python3-pip

# Arch Linux
sudo pacman -S python python-pip
```

Verify:

```bash
python3 --version
```

#### Step 2 — Navigate to the project directory

```bash
cd /path/to/universal-downloader
```

#### Step 3 — Create the virtual environment

```bash
python3 -m venv .venv
```

#### Step 4 — Activate the virtual environment

```bash
source .venv/bin/activate
```

You will see `(.venv)` prepended to your prompt.

#### Step 5 — Deactivate when done

```bash
deactivate
```

---

### After Activation — Install Dependencies (all platforms)

Once the environment is active (you see `(.venv)` in your prompt), install the project's dependencies into the isolated environment — **not** your system Python:

```bash
# 1. Install Python packages
pip install -r requirements.txt

# 2. Install Playwright's Chromium browser (required for the fallback downloader)
playwright install chromium
```

> **Remember:** You must re-activate the virtual environment each time you open a new terminal before running `python -m app.main`.

---

## Author

| Field | Detail |
|---|---|
| **Name** | Prashant Savadi |
| **Email** | [prsh.jkd@gmail.com](mailto:prsh.jkd@gmail.com) |
| **LinkedIn** | [linkedin.com/in/prashant-savadi](https://www.linkedin.com/in/prashant-savadi) |

For bug reports, feature requests, or permission inquiries, please reach out via email or LinkedIn.

---

## License

```
Individual Use Only License (IUO-1.0)
Copyright (c) 2026 Prashant Savadi <prsh.jkd@gmail.com>
```

This project is licensed under the **Individual Use Only License (IUO-1.0)**.

### What you CAN do

- ✅ Use the software for your own personal, educational, or hobby projects
- ✅ Modify the source code for your own individual use
- ✅ Keep a private fork for yourself

### What you CANNOT do

- ❌ Use it within any organisation, company, or business (including non-profits)
- ❌ Use it for any commercial purpose (selling, SaaS, paid services, etc.)
- ❌ Distribute or publicly share the software or any modified version
- ❌ Use it as part of any product or service available to other people
- ❌ Allow multiple individuals to use it simultaneously

> **In short:** This software is for **individual developers only** — one person, for their own personal use.

For any use case beyond these terms, please contact **Prashant Savadi** at [prsh.jkd@gmail.com](mailto:prsh.jkd@gmail.com) or via [LinkedIn](https://www.linkedin.com/in/prashant-savadi) to request a custom permission or arrangement.

See the full license text in the [`LICENSE`](./LICENSE) file at the root of this repository.

---

*© 2026 Prashant Savadi. All rights reserved.*
