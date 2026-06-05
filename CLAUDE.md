# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`sys_monitor` is a cross-platform active-window activity tracker. It polls the OS for the focused window every N seconds, records sessions to a local SQLite database (`activity.db`), and renders reports via a Rich CLI.

## Running

```bash
pip install -r requirements.txt

# Start tracking
python monitor.py start

# Start with retention and custom poll interval
python monitor.py start --interval 2 --keep-days 30

# View today's summary
python monitor.py report

# Raw timeline for a date
python monitor.py report --date 2026-05-15 --timeline

# Per-app filter
python monitor.py report --app chrome

# Last N days overview
python monitor.py report --days 7

# Chrome website breakdown
python monitor.py report --chrome
```

There is no test suite or linter configuration in this project.

## Architecture

The four modules and how they wire together:

| Module | Role |
|--------|------|
| `monitor.py` | CLI entry point (`argparse`). Calls `Tracker.start()` or the `db.query_*` functions and renders Rich tables. |
| `tracker.py` | `Tracker` class — background thread that calls `_get_active_window()` on each tick, detects focus changes, and flushes completed sessions to `db.insert_session()`. |
| `chrome.py` | Platform-specific URL extraction for Chrome-family browsers, called from `tracker.py` when `chrome_mod.is_chrome(app)` is true. |
| `db.py` | All SQLite I/O. `DB_PATH` is hardcoded to `activity.db` next to the source files. |

### Platform-specific window detection (`tracker.py`)

- **Windows** — `ctypes` / `user32.GetForegroundWindow`, process name via `psutil`
- **macOS** — `osascript` / AppleScript against `System Events`
- **Linux** — shell calls to `xdotool getactivewindow`, `getwindowname`, `getwindowpid`

### Platform-specific Chrome URL extraction (`chrome.py`)

- **Windows** — Windows UI Automation via optional `uiautomation` package; reads the Omnibox control
- **macOS** — `osascript` AppleScript per browser name
- **Linux** — Chrome DevTools Protocol at `http://localhost:9222/json`; requires Chrome launched with `--remote-debugging-port=9222`

### Session recording

A "session" is a continuous stretch of focus on the same `(app_name, window_title)` pair. Focus blips under `_MIN_SESSION_S` (1 second) are discarded. When Chrome is active the window title is replaced by the live URL before the comparison, so the Chrome report groups by URL rather than page title.

### Database

Single table `sessions(id, app_name, window_title, start_time, end_time, duration_s)`. Timestamps are ISO 8601 strings. `purge_old_sessions` runs a `DELETE` then `VACUUM` (outside any transaction) to reclaim space.

## Key conventions

- All DB access goes through `db.py`; no SQL lives in other files.
- `_get_active_window()` is a module-level function selected at import time by `sys.platform`; adding a new platform means adding another `elif sys.platform == ...` block at the top of `tracker.py` and `chrome.py`.
- The `~idle~` sentinel app name (`_IDLE_APP`) is what gets recorded when no window is focused. Reports show it as any other app.
- Leading non-ASCII characters (spinner glyphs from tools like Claude Code) are stripped from window titles in `_normalize_title()` to prevent false session splits.
