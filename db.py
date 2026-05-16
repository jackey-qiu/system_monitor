import sqlite3
from pathlib import Path
from datetime import datetime, date
from typing import Optional, List

DB_PATH = Path(__file__).parent / "activity.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                app_name    TEXT NOT NULL,
                window_title TEXT NOT NULL,
                start_time  TEXT NOT NULL,
                end_time    TEXT,
                duration_s  REAL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_app ON sessions(app_name)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_start ON sessions(start_time)")


def purge_old_sessions(keep_days: int) -> int:
    """Delete sessions older than keep_days days and reclaim disk space."""
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM sessions WHERE start_time < date('now', ?)",
            [f"-{keep_days} days"],
        )
        deleted = cur.rowcount
    if deleted:
        # VACUUM must run outside a transaction
        conn = _connect()
        conn.execute("VACUUM")
        conn.close()
    return deleted


def insert_session(app_name: str, window_title: str, start_time: datetime, end_time: datetime):
    duration = (end_time - start_time).total_seconds()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (app_name, window_title, start_time, end_time, duration_s) VALUES (?,?,?,?,?)",
            (app_name, window_title, start_time.isoformat(), end_time.isoformat(), duration),
        )


def query_summary(target_date: Optional[date] = None, app_filter: Optional[str] = None) -> List[sqlite3.Row]:
    """Return per-app totals for a given date (defaults to today)."""
    if target_date is None:
        target_date = date.today()
    day_str = target_date.isoformat()

    sql = """
        SELECT
            app_name,
            COUNT(*)           AS sessions,
            SUM(duration_s)    AS total_s,
            MIN(start_time)    AS first_seen,
            MAX(end_time)      AS last_seen
        FROM sessions
        WHERE date(start_time) = ?
    """
    params: list = [day_str]
    if app_filter:
        sql += " AND app_name LIKE ?"
        params.append(f"%{app_filter}%")
    sql += " GROUP BY app_name ORDER BY total_s DESC"

    with _connect() as conn:
        return conn.execute(sql, params).fetchall()


def query_timeline(target_date: Optional[date] = None, app_filter: Optional[str] = None) -> List[sqlite3.Row]:
    """Return raw sessions ordered by time."""
    if target_date is None:
        target_date = date.today()
    day_str = target_date.isoformat()

    sql = "SELECT app_name, window_title, start_time, end_time, duration_s FROM sessions WHERE date(start_time) = ?"
    params: list = [day_str]
    if app_filter:
        sql += " AND app_name LIKE ?"
        params.append(f"%{app_filter}%")
    sql += " ORDER BY start_time"

    with _connect() as conn:
        return conn.execute(sql, params).fetchall()


def query_chrome_domains(target_date: Optional[date] = None) -> List[sqlite3.Row]:
    """Return per-domain totals for Chrome-family sessions on a given date."""
    if target_date is None:
        target_date = date.today()
    day_str = target_date.isoformat()
    # Only rows whose window_title is a URL (stored by chrome tracker)
    sql = """
        SELECT
            window_title               AS url,
            COUNT(*)                   AS visits,
            SUM(duration_s)            AS total_s
        FROM sessions
        WHERE date(start_time) = ?
          AND (window_title LIKE 'http://%' OR window_title LIKE 'https://%')
        GROUP BY window_title
        ORDER BY total_s DESC
    """
    with _connect() as conn:
        return conn.execute(sql, [day_str]).fetchall()


def query_daily_totals(days: int = 7) -> List[sqlite3.Row]:
    """Return per-day totals for the last N days."""
    sql = """
        SELECT
            date(start_time)   AS day,
            COUNT(DISTINCT app_name) AS apps,
            SUM(duration_s)    AS total_s
        FROM sessions
        WHERE start_time >= date('now', ?)
        GROUP BY day
        ORDER BY day DESC
    """
    with _connect() as conn:
        return conn.execute(sql, [f"-{days} days"]).fetchall()
