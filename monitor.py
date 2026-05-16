#!/usr/bin/env python3
"""
sys_monitor — active window activity tracker
Usage:
  monitor.py start [--interval SECS]
  monitor.py report [--date YYYY-MM-DD] [--app APP] [--timeline] [--days N]
"""

import argparse
import signal
import sys
import time
from datetime import date, datetime
from typing import Optional
from urllib.parse import urlparse

from rich.console import Console
from rich.table import Table
from rich import box
from rich.live import Live
from rich.text import Text

import db
from tracker import Tracker

console = Console()


# ── helpers ────────────────────────────────────────────────────────────────

def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def safe(text: str) -> str:
    """Strip characters that can't be encoded by the current console."""
    import sys
    enc = "cp1252" if sys.platform == "win32" else "utf-8"
    return text.encode(enc, errors="replace").decode(enc)


def bar(fraction: float, width: int = 20) -> str:
    filled = round(fraction * width)
    return "#" * filled + "-" * (width - filled)


def display_title(title: str, max_len: int = 60) -> str:
    """Return domain for URL titles, truncated page title otherwise."""
    if title.startswith(("http://", "https://")):
        try:
            parsed = urlparse(title)
            label = parsed.netloc + (parsed.path if parsed.path != "/" else "")
            label = label.rstrip("/")
        except Exception:
            label = title
    else:
        label = title
    label = safe(label)
    return (label[: max_len - 3] + "...") if len(label) > max_len else label


# ── commands ───────────────────────────────────────────────────────────────

def cmd_start(interval: float, keep_days: Optional[int]):
    tracker = Tracker(poll_interval=interval, keep_days=keep_days)

    def _shutdown(sig, frame):
        console.print("\n[yellow]Stopping monitor…[/yellow]")
        tracker.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    tracker.start()
    retention = f", keeping last {keep_days} days" if keep_days else ""
    console.print(f"[green]Monitoring started[/green] (poll every {interval}s{retention}) — press Ctrl+C to stop")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        _shutdown(None, None)


def cmd_report(target_date: date, app_filter: Optional[str], show_timeline: bool,
               days: Optional[int], show_chrome: bool):
    db.init_db()

    if days is not None:
        _show_weekly(days)
        return

    if show_chrome:
        _show_chrome(target_date)
        return

    if show_timeline:
        _show_timeline(target_date, app_filter)
    else:
        _show_summary(target_date, app_filter)


def _show_summary(target_date: date, app_filter: Optional[str]):
    rows = db.query_summary(target_date, app_filter)
    if not rows:
        console.print(f"[dim]No data for {target_date}[/dim]")
        return

    total_s = sum(r["total_s"] for r in rows)

    table = Table(
        title=f"Activity summary - {target_date}",
        box=box.ASCII,
        show_lines=False,
    )
    table.add_column("App", style="cyan", no_wrap=True)
    table.add_column("Sessions", justify="right")
    table.add_column("Duration", justify="right", style="green")
    table.add_column("Share %", justify="right")
    table.add_column("Bar", no_wrap=True)

    for r in rows:
        frac = r["total_s"] / total_s if total_s else 0
        table.add_row(
            safe(r["app_name"]),
            str(r["sessions"]),
            fmt_duration(r["total_s"]),
            f"{frac*100:.1f}%",
            bar(frac, 20),
        )

    console.print(table)
    console.print(f"  Total tracked: [bold]{fmt_duration(total_s)}[/bold]   Apps: {len(rows)}")


def _show_timeline(target_date: date, app_filter: Optional[str]):
    rows = db.query_timeline(target_date, app_filter)
    if not rows:
        console.print(f"[dim]No data for {target_date}[/dim]")
        return

    table = Table(
        title=f"Timeline - {target_date}",
        box=box.SIMPLE,
        show_lines=True,
    )
    table.add_column("Start", style="dim", no_wrap=True)
    table.add_column("End", style="dim", no_wrap=True)
    table.add_column("Duration", justify="right", style="green")
    table.add_column("App", style="cyan")
    table.add_column("Window title")

    for r in rows:
        start = r["start_time"][11:19]
        end = r["end_time"][11:19] if r["end_time"] else "..."
        title = display_title(r["window_title"] or "")
        table.add_row(start, end, fmt_duration(r["duration_s"] or 0), safe(r["app_name"]), title)

    console.print(table)


def _show_chrome(target_date: date):
    rows = db.query_chrome_domains(target_date)
    if not rows:
        console.print(f"[dim]No Chrome URL data for {target_date}.[/dim]")
        console.print("[dim]Make sure uiautomation is installed (Windows) or Accessibility is granted (macOS).[/dim]")
        return

    total_s = sum(r["total_s"] for r in rows)

    table = Table(
        title=f"Chrome - websites visited - {target_date}",
        box=box.ASCII,
        show_lines=False,
    )
    _URL_W = 38  # chars — matches display_title max_len so Rich never needs to truncate
    table.add_column("URL / Page", style="cyan", min_width=_URL_W, max_width=_URL_W, no_wrap=True)
    table.add_column("Time", justify="right", style="green")
    table.add_column("%", justify="right")
    table.add_column("Bar", no_wrap=True)

    for r in rows:
        frac = r["total_s"] / total_s if total_s else 0
        table.add_row(
            display_title(r["url"], max_len=_URL_W),
            fmt_duration(r["total_s"]),
            f"{frac*100:.1f}%",
            bar(frac, 15),
        )

    console.print(table)
    console.print(f"  Total browser time: [bold]{fmt_duration(total_s)}[/bold]   Unique URLs: {len(rows)}")


def _show_weekly(days: int):
    rows = db.query_daily_totals(days)
    if not rows:
        console.print(f"[dim]No data for the last {days} days[/dim]")
        return

    max_s = max(r["total_s"] for r in rows) if rows else 1

    table = Table(title=f"Last {days} days", box=box.ASCII)
    table.add_column("Date", style="cyan")
    table.add_column("Apps", justify="right")
    table.add_column("Total time", justify="right", style="green")
    table.add_column("Activity")

    for r in rows:
        frac = r["total_s"] / max_s if max_s else 0
        table.add_row(r["day"], str(r["apps"]), fmt_duration(r["total_s"]), bar(frac, 30))

    console.print(table)


# ── entry point ────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="System activity monitor")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # start
    p_start = sub.add_parser("start", help="Begin monitoring active window")
    p_start.add_argument("--interval", type=float, default=1.0, metavar="SECS",
                         help="Poll interval in seconds (default: 1)")
    p_start.add_argument("--keep-days", type=int, default=None, metavar="N",
                         help="Delete data older than N days on start and daily (default: keep forever)")

    # report
    p_report = sub.add_parser("report", help="Show activity reports")
    p_report.add_argument("--date", metavar="YYYY-MM-DD", default=None,
                          help="Date to report (default: today)")
    p_report.add_argument("--app", metavar="APP", default=None,
                          help="Filter by app name (partial match)")
    p_report.add_argument("--timeline", action="store_true",
                          help="Show raw session timeline instead of summary")
    p_report.add_argument("--days", type=int, default=None, metavar="N",
                          help="Show per-day totals for the last N days")
    p_report.add_argument("--chrome", action="store_true",
                          help="Show time spent per website in Chrome/Edge/Brave")

    args = parser.parse_args()

    if args.cmd == "start":
        cmd_start(args.interval, args.keep_days)

    elif args.cmd == "report":
        target_date = date.today()
        if args.date:
            try:
                target_date = date.fromisoformat(args.date)
            except ValueError:
                console.print(f"[red]Invalid date: {args.date}[/red]")
                sys.exit(1)
        cmd_report(target_date, args.app, args.timeline, args.days, args.chrome)


if __name__ == "__main__":
    main()
