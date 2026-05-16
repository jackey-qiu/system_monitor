"""Active-window polling loop — Windows, macOS, and Linux."""

import re
import sys
import time
import threading
from datetime import datetime
from typing import Optional, Tuple

import psutil

import db
import chrome as chrome_mod

_IDLE_APP = "~idle~"
_IDLE_TITLE = ""
_MIN_SESSION_S = 1.0  # discard focus blips shorter than this


def _normalize_title(title: str) -> str:
    # Strip leading non-ASCII chars (spinner icons, status glyphs updated every second)
    return re.sub(r"^[^\x20-\x7E]+", "", title).strip()


# ── Platform-specific active window detection ──────────────────────────────

if sys.platform == "win32":
    import ctypes
    import ctypes.wintypes

    _user32 = ctypes.windll.user32

    def _get_active_window() -> Tuple[str, str]:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return _IDLE_APP, _IDLE_TITLE

        length = _user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, buf, length + 1)
        title = _normalize_title(buf.value or "")

        pid = ctypes.wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            app = psutil.Process(pid.value).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            app = f"pid:{pid.value}"

        return app, title

elif sys.platform == "darwin":
    import subprocess as _subprocess

    _OSASCRIPT = [
        "osascript", "-e",
        """
tell application "System Events"
    set frontApp to first application process whose frontmost is true
    set appName to name of frontApp
    try
        set winTitle to name of front window of frontApp
    on error
        set winTitle to ""
    end try
    return appName & "|" & winTitle
end tell
""",
    ]

    def _get_active_window() -> Tuple[str, str]:
        try:
            result = _subprocess.run(
                _OSASCRIPT, capture_output=True, text=True, timeout=2
            )
            if result.returncode != 0 or not result.stdout.strip():
                return _IDLE_APP, _IDLE_TITLE
            parts = result.stdout.strip().split("|", 1)
            app = parts[0].strip() or _IDLE_APP
            title = _normalize_title(parts[1].strip() if len(parts) > 1 else "")
            return app, title
        except Exception:
            return _IDLE_APP, _IDLE_TITLE

else:
    # Linux — requires xdotool (sudo apt install xdotool / brew install xdotool)
    import subprocess as _subprocess

    def _get_active_window() -> Tuple[str, str]:
        try:
            win_id = _subprocess.run(
                ["xdotool", "getactivewindow"],
                capture_output=True, text=True, timeout=2,
            ).stdout.strip()
            if not win_id:
                return _IDLE_APP, _IDLE_TITLE

            title = _subprocess.run(
                ["xdotool", "getwindowname", win_id],
                capture_output=True, text=True, timeout=2,
            ).stdout.strip()

            pid_str = _subprocess.run(
                ["xdotool", "getwindowpid", win_id],
                capture_output=True, text=True, timeout=2,
            ).stdout.strip()

            try:
                app = psutil.Process(int(pid_str)).name()
            except Exception:
                app = f"pid:{pid_str}"

            return app, _normalize_title(title)
        except FileNotFoundError:
            raise RuntimeError(
                "xdotool not found — install it: sudo apt install xdotool"
            )
        except Exception:
            return _IDLE_APP, _IDLE_TITLE


# ── Tracker ────────────────────────────────────────────────────────────────

class Tracker:
    def __init__(self, poll_interval: float = 1.0, keep_days: Optional[int] = None):
        self._interval = poll_interval
        self._keep_days = keep_days
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._current_app = ""
        self._current_title = ""
        self._session_start: Optional[datetime] = None

    def start(self):
        db.init_db()
        if self._keep_days is not None:
            db.purge_old_sessions(self._keep_days)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._flush_current()

    def _flush_current(self):
        if self._session_start and self._current_app:
            end = datetime.now()
            duration = (end - self._session_start).total_seconds()
            if duration >= _MIN_SESSION_S:
                db.insert_session(
                    self._current_app, self._current_title, self._session_start, end
                )
            self._session_start = None
            self._current_app = ""

    def _run(self):
        last_purge_day = datetime.now().date()
        while not self._stop_event.is_set():
            # Purge once per day at midnight rollover
            if self._keep_days is not None:
                today = datetime.now().date()
                if today != last_purge_day:
                    db.purge_old_sessions(self._keep_days)
                    last_purge_day = today

            try:
                app, title = _get_active_window()
            except Exception:
                app, title = _IDLE_APP, _IDLE_TITLE

            # For Chrome-family browsers, replace window title with the live URL
            if chrome_mod.is_chrome(app):
                try:
                    if sys.platform == "darwin":
                        url = chrome_mod.get_url(app)
                    else:
                        url = chrome_mod.get_url()
                    if url:
                        title = url
                except Exception:
                    pass

            if app != self._current_app or title != self._current_title:
                self._flush_current()
                self._current_app = app
                self._current_title = title
                self._session_start = datetime.now()

            self._stop_event.wait(self._interval)
