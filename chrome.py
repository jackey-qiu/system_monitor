"""Platform-specific active Chrome tab URL fetching."""

import sys
from typing import Optional

# Process names treated as Chrome-family browsers
CHROME_APPS = {
    "chrome.exe", "msedge.exe", "brave.exe", "chromium.exe",          # Windows
    "Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium",    # macOS
    "chrome", "chromium", "chromium-browser", "brave-browser",         # Linux
}


def is_chrome(app_name: str) -> bool:
    return app_name in CHROME_APPS


# ── Platform implementations ───────────────────────────────────────────────

if sys.platform == "win32":
    import ctypes as _ctypes

    _user32 = _ctypes.windll.user32
    _com_initialized = False

    def _ensure_com():
        global _com_initialized
        if not _com_initialized:
            try:
                import comtypes
                comtypes.CoInitialize()
                _com_initialized = True
            except Exception:
                pass

    def get_url() -> Optional[str]:
        """Read the Chrome address bar via Windows UI Automation.

        Requires: pip install uiautomation
        Falls back to None (window title used instead) if not installed.
        """
        try:
            import uiautomation as auto
        except ImportError:
            return None

        try:
            _ensure_com()

            # Match the foreground window by HWND to avoid hitting VS Code
            # (which shares the Chrome_WidgetWin_1 class name)
            hwnd = _user32.GetForegroundWindow()
            if not hwnd:
                return None

            desktop = auto.GetRootControl()
            for win in desktop.GetChildren():
                if win.NativeWindowHandle != hwnd:
                    continue
                # Try both address bar name variants across Chrome versions
                for name in ("Address and search bar", "Omnibox"):
                    addr = win.EditControl(Name=name)
                    if addr.Exists(0, 0):
                        val = addr.GetValuePattern().Value
                        if val and ("." in val or val.startswith("http")):
                            return val if val.startswith("http") else f"https://{val}"
            return None
        except Exception:
            return None

elif sys.platform == "darwin":
    import subprocess as _sp

    _SCRIPTS = {
        "Google Chrome":   'tell application "Google Chrome" to get URL of active tab of front window',
        "Microsoft Edge":  'tell application "Microsoft Edge" to get URL of active tab of front window',
        "Brave Browser":   'tell application "Brave Browser" to get URL of active tab of front window',
        "Chromium":        'tell application "Chromium" to get URL of active tab of front window',
    }

    def get_url(app_name: str = "Google Chrome") -> Optional[str]:
        script = _SCRIPTS.get(app_name, _SCRIPTS["Google Chrome"])
        try:
            result = _sp.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=2,
            )
            url = result.stdout.strip()
            return url if url.startswith("http") else None
        except Exception:
            return None

else:
    # Linux — Chrome DevTools Protocol (CDP)
    # Start Chrome with: google-chrome --remote-debugging-port=9222
    import json
    import urllib.request

    _CDP_URL = "http://localhost:9222/json"

    def get_url() -> Optional[str]:
        try:
            with urllib.request.urlopen(_CDP_URL, timeout=0.4) as resp:
                tabs = json.loads(resp.read())
            for tab in tabs:
                if tab.get("type") == "page":
                    url = tab.get("url", "")
                    return url if url.startswith("http") else None
            return None
        except Exception:
            return None
