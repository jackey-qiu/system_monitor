# sys_monitor — Tutorial

A lightweight activity tracker that logs which app has focus and for how long,
storing everything in a local SQLite database. Optionally tracks which Chrome
website is active at the URL level.

---

## Installation

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Platform-specific setup

**Windows**

Chrome URL tracking requires one extra package (optional — falls back to window
title without it):
```bash
pip install uiautomation
```

**macOS**

No extra packages, but Accessibility permission is required for reading window
titles and Chrome URLs. Grant it the first time:
1. Run `python monitor.py start`
2. macOS will prompt: *"Terminal" wants access to control "System Events"*
3. Click **OK**, then go to **System Settings → Privacy & Security →
   Accessibility** and enable your terminal app.

**Linux**

Install `xdotool` for active window detection:
```bash
sudo apt install xdotool        # Debian / Ubuntu
sudo dnf install xdotool        # Fedora
```

Chrome URL tracking uses the Chrome DevTools Protocol. Launch Chrome with:
```bash
google-chrome --remote-debugging-port=9222
```

---

## Quick Start

Open **two terminal windows** — one to run the monitor, one to view reports.

**Terminal 1 — start monitoring:**
```bash
python monitor.py start
```
```
Monitoring started (poll every 1.0s) — press Ctrl+C to stop
```
Use your computer normally. Every time you switch to a different app or window,
a session is recorded. Press `Ctrl+C` to stop.

**Terminal 2 — check today's summary:**
```bash
python monitor.py report
```
```
                    Activity summary - 2026-05-16
+------------------------------------------------------------------+
| App                 | Sessions | Duration | Share % | Bar        |
|---------------------+----------+----------+---------+------------|
| Code.exe            |        5 |  2h 10m  |   52.1% | ########## |
| chrome.exe          |        8 |  1h 03m  |   25.2% | #####----- |
| WindowsTerminal.exe |       12 |  45m 00s |   17.9% | ###------- |
| POWERPNT.EXE        |        1 |  10m 00s |    3.9% | #--------- |
+------------------------------------------------------------------+
  Total tracked: 4h 08m 00s   Apps: 4
```

---

## Running as a Background Daemon (tmux)

Use tmux to keep the monitor running in the background without occupying a
terminal window. The session survives terminal closes and SSH disconnects.

### Start the daemon

```bash
tmux new-session -d -s sysmon "python ~/apps/sys_monitor/monitor.py start --keep-days 30"
```

The monitor is now running silently in a detached tmux session named `sysmon`.
Omit `--keep-days` to keep all data forever.

### Check it is alive

```bash
tmux ls
```
```
sysmon: 1 windows (created Fri May 16 09:00:01 2026)
```

### Peek at the live output

```bash
tmux attach -t sysmon
```

Detach again without stopping it: press `Ctrl+B`, then `D`.

### Stop the daemon

```bash
tmux kill-session -t sysmon
```

### Auto-start at login

Add to your shell profile (`~/.bashrc`, `~/.zshrc`, or `~/.profile`):

```bash
# Start sys_monitor if not already running
tmux has-session -t sysmon 2>/dev/null || \
  tmux new-session -d -s sysmon "python ~/apps/sys_monitor/monitor.py start --keep-days 30"
```

After saving, apply it to the current session:
```bash
source ~/.bashrc   # or ~/.zshrc
```

From then on, the monitor starts automatically whenever you open a new login
shell.

---

## All Commands

### `start` — begin monitoring

```bash
python monitor.py start
```

| Option | Default | Description |
|--------|---------|-------------|
| `--interval SECS` | `1.0` | How often to poll the active window (seconds) |
| `--keep-days N` | *(keep forever)* | Delete data older than N days at startup and daily |

```bash
# Poll every 2 seconds instead of 1
python monitor.py start --interval 2

# Keep only the last 30 days of data
python monitor.py start --keep-days 30

# Both together
python monitor.py start --interval 2 --keep-days 90
```

---

### `report` — view activity data

```bash
python monitor.py report [options]
```

| Option | Description |
|--------|-------------|
| *(no options)* | Today's summary — totals per app |
| `--date YYYY-MM-DD` | Summary for a specific date |
| `--app NAME` | Filter results to apps matching NAME (partial match) |
| `--timeline` | Show individual sessions in chronological order |
| `--days N` | Show per-day totals for the last N days |
| `--chrome` | Show time spent per website in Chrome / Edge / Brave |

---

## Examples

**Today's summary:**
```bash
python monitor.py report
```

**Summary for a past date:**
```bash
python monitor.py report --date 2026-05-15
```

**Filter to a specific app:**
```bash
python monitor.py report --app chrome
python monitor.py report --app Code
```

**Raw session timeline (what you were doing, minute by minute):**
```bash
python monitor.py report --timeline
```
```
                         Timeline - 2026-05-16
+----------------------------------------------------------------------+
| Start    | End      | Duration | App        | Window title           |
|----------+----------+----------+------------+------------------------|
| 09:00:12 | 09:45:03 | 44m 51s  | Code.exe   | monitor.py - sys_mon.. |
| 09:45:03 | 10:05:18 | 20m 15s  | chrome.exe | github.com/user/repo   |
| 10:05:18 | 10:50:44 | 45m 26s  | Code.exe   | tracker.py - sys_mon.. |
+----------------------------------------------------------------------+
```

**Timeline filtered to one app:**
```bash
python monitor.py report --timeline --app chrome
```

**Chrome website breakdown:**
```bash
python monitor.py report --chrome
```
```
                Chrome - websites visited - 2026-05-16
+-------------------------------------------------------------------------+
| URL / Page                             | Time |     % | Bar             |
|----------------------------------------+------+-------+-----------------|
| github.com/user/repo                   |  45m | 58.4% | ######--------- |
| stackoverflow.com/questions/577...     |  20m | 26.0% | ####----------- |
| gitlab.com/org/project                 |  12m | 15.6% | ##------------- |
+-------------------------------------------------------------------------+
  Total browser time: 1h 17m   Unique URLs: 3
```

**Last 7 days overview:**
```bash
python monitor.py report --days 7
```
```
                       Last 7 days
+--------------------------------------------------+
| Date       | Apps | Total time | Activity        |
|------------+------+------------+-----------------|
| 2026-05-16 |    4 |  4h 08m    | ##############  |
| 2026-05-15 |    3 |  6h 22m    | ############### |
| 2026-05-14 |    2 |  1h 05m    | ####            |
+--------------------------------------------------+
```

**Last 30 days:**
```bash
python monitor.py report --days 30
```

---

## Chrome URL Tracking

When Chrome (or Edge / Brave) is the active window, the monitor reads the
current tab URL and uses it as the session identifier instead of the window
title. This lets `--chrome` break down browser time per website.

| Platform | Method | Requirement |
|----------|--------|-------------|
| Windows  | Windows UI Automation (reads address bar) | `pip install uiautomation` |
| macOS    | AppleScript (`tell application "Google Chrome"`) | Accessibility permission |
| Linux    | Chrome DevTools Protocol on `localhost:9222` | `--remote-debugging-port=9222` flag |

Without URL tracking set up, Chrome sessions still appear in the main summary
and timeline — they just show the window title instead of the URL, and
`--chrome` will report no data.

---

## Data Storage

All data is saved to `activity.db` (SQLite) in the same directory as
`monitor.py`. You can query it directly with any SQLite tool:

```bash
sqlite3 activity.db
```

```sql
-- Total time per app, all time
SELECT app_name, SUM(duration_s)/3600.0 AS hours
FROM sessions
GROUP BY app_name
ORDER BY hours DESC;

-- Sessions longer than 30 minutes
SELECT app_name, window_title, duration_s/60 AS minutes
FROM sessions
WHERE duration_s > 1800
ORDER BY duration_s DESC;

-- All Chrome URLs visited today
SELECT window_title AS url, SUM(duration_s)/60.0 AS minutes
FROM sessions
WHERE date(start_time) = date('now')
  AND window_title LIKE 'http%'
GROUP BY url
ORDER BY minutes DESC;

-- All activity on a specific date
SELECT * FROM sessions WHERE date(start_time) = '2026-05-16';
```

The `sessions` table schema:

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Auto-increment primary key |
| `app_name` | TEXT | Process name (e.g. `chrome.exe`, `Code`) |
| `window_title` | TEXT | Window title, or full URL for Chrome sessions |
| `start_time` | TEXT | ISO 8601 timestamp |
| `end_time` | TEXT | ISO 8601 timestamp |
| `duration_s` | REAL | Session length in seconds |

---

## Tips

- **`~idle~`** appears in reports when no window was focused (e.g. screen
  locked, all windows minimized).
- The monitor discards focus blips under 1 second (e.g. accidental clicks
  between apps).
- `monitor.py report` can be run at any time, even while the daemon is running.
- The database file (`activity.db`) is safe to copy or back up at any time.
- Leading status icons in terminal titles (spinner characters used by tools
  like Claude Code) are stripped before comparison, so they don't create false
  session splits.
