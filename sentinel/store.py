"""SQLite storage: hourly aggregates, live counter, metadata.

Everything is aggregated into (day, hour, process, host, chain) buckets while the
connection is alive, so a long download is counted as it happens rather than
waiting for the connection to close.
"""

import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS hourly (
    day TEXT NOT NULL,
    hour INTEGER NOT NULL,
    process TEXT NOT NULL,
    host TEXT NOT NULL,
    chain TEXT NOT NULL,
    bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, hour, process, host, chain)
);
CREATE INDEX IF NOT EXISTS idx_hourly_day ON hourly (day);
CREATE TABLE IF NOT EXISTS live (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    ts REAL NOT NULL,
    down_bps REAL NOT NULL,
    up_bps REAL NOT NULL,
    connections INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    db.commit()
    return db


def add_bytes(db: sqlite3.Connection, stamp: float, process: str, host: str,
              chain: str, amount: int) -> None:
    if amount <= 0:
        return
    local = time.localtime(stamp)
    day = time.strftime("%Y-%m-%d", local)
    hour = local.tm_hour
    db.execute(
        """
        INSERT INTO hourly (day, hour, process, host, chain, bytes)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(day, hour, process, host, chain)
        DO UPDATE SET bytes = bytes + excluded.bytes
        """,
        (day, hour, process, host, chain, amount),
    )


def set_live(db: sqlite3.Connection, down_bps: float, up_bps: float,
             connections: int) -> None:
    db.execute(
        "INSERT INTO live (id, ts, down_bps, up_bps, connections) VALUES (1, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET ts=excluded.ts, down_bps=excluded.down_bps, "
        "up_bps=excluded.up_bps, connections=excluded.connections",
        (time.time(), down_bps, up_bps, connections),
    )


def get_live(db: sqlite3.Connection):
    row = db.execute("SELECT ts, down_bps, up_bps, connections FROM live WHERE id=1").fetchone()
    if not row:
        return {"ts": 0, "down_bps": 0, "up_bps": 0, "connections": 0, "stale": True}
    ts, down, up, connections = row
    return {
        "ts": ts,
        "down_bps": down,
        "up_bps": up,
        "connections": connections,
        "stale": (time.time() - ts) > 10,
    }


def _window(days: int | None) -> str:
    if days is None:
        return ""
    return "WHERE day >= date('now', 'localtime', '-%d day')" % (days - 1)


def totals(db: sqlite3.Connection, days: int | None = None, proxied_only: bool = False):
    clauses = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if proxied_only:
        clauses.append("chain NOT LIKE '%DIRECT%'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        f"SELECT COALESCE(SUM(bytes),0), COUNT(DISTINCT day) FROM hourly {where}"
    ).fetchone()


def top_by(db: sqlite3.Connection, column: str, days: int | None = None,
           proxied_only: bool = False, limit: int = 10):
    assert column in ("process", "host", "chain")
    clauses = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if proxied_only:
        clauses.append("chain NOT LIKE '%DIRECT%'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        f"SELECT {column}, SUM(bytes) AS b FROM hourly {where} "
        f"GROUP BY {column} ORDER BY b DESC LIMIT ?",
        (limit,),
    ).fetchall()


def by_hour(db: sqlite3.Connection, days: int = 1, proxied_only: bool = False):
    clauses = ["day >= date('now', 'localtime', '-%d day')" % (days - 1)]
    if proxied_only:
        clauses.append("chain NOT LIKE '%DIRECT%'")
    where = "WHERE " + " AND ".join(clauses)
    return db.execute(
        f"SELECT day, hour, SUM(bytes) AS b FROM hourly {where} GROUP BY day, hour "
        "ORDER BY day, hour",
    ).fetchall()


def split_by_chain(db: sqlite3.Connection, days: int | None = None):
    clauses = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        "SELECT CASE WHEN chain LIKE '%DIRECT%' THEN 'direct' ELSE 'proxied' END AS kind, "
        f"SUM(bytes) FROM hourly {where} GROUP BY kind",
    ).fetchall()


def prune(db: sqlite3.Connection, keep_days: int = 365) -> int:
    cursor = db.execute(
        "DELETE FROM hourly WHERE day < date('now', 'localtime', '-%d day')" % keep_days
    )
    return cursor.rowcount


def table_rows(db: sqlite3.Connection, column: str, days: int | None = None,
               proxied: bool | None = None, limit: int = 30):
    """Rows for the records table: name, total bytes, proxied bytes, top host, top chain."""
    assert column in ("process", "host")
    clauses = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if proxied is True:
        clauses.append("chain NOT LIKE '%DIRECT%'")
    elif proxied is False:
        clauses.append("chain LIKE '%DIRECT%'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        f"""
        SELECT {column} AS name,
               SUM(bytes) AS total,
               SUM(CASE WHEN chain NOT LIKE '%DIRECT%' THEN bytes ELSE 0 END) AS proxied,
               (SELECT h.host FROM hourly h WHERE h.{column} = t.{column}
                {("AND " + " AND ".join(clauses)) if clauses else ""}
                GROUP BY h.host ORDER BY SUM(h.bytes) DESC LIMIT 1) AS top_host,
               (SELECT h.chain FROM hourly h WHERE h.{column} = t.{column}
                {("AND " + " AND ".join(clauses)) if clauses else ""}
                GROUP BY h.chain ORDER BY SUM(h.bytes) DESC LIMIT 1) AS top_chain,
               (SELECT MAX(h.day || " " || printf("%02d", h.hour))
                FROM hourly h WHERE h.{column} = t.{column}
                {("AND " + " AND ".join(clauses)) if clauses else ""}) AS last_seen
        FROM hourly t {where}
        GROUP BY {column}
        ORDER BY total DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def hosts_for(db: sqlite3.Connection, process: str, days: int | None = None,
              limit: int = 5):
    clauses = ["process = ?"]
    params: list = [process]
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    where = "WHERE " + " AND ".join(clauses)
    return db.execute(
        f"SELECT host, SUM(bytes) AS b FROM hourly {where} GROUP BY host "
        "ORDER BY b DESC LIMIT ?",
        (*params, limit),
    ).fetchall()


def export_rows(db: sqlite3.Connection, days: int | None = None,
                proxied: bool | None = None):
    clauses = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if proxied is True:
        clauses.append("chain NOT LIKE '%DIRECT%'")
    elif proxied is False:
        clauses.append("chain LIKE '%DIRECT%'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        f"SELECT day, hour, process, host, chain, bytes FROM hourly {where} "
        "ORDER BY day, hour, bytes DESC"
    ).fetchall()


def set_meta(db: sqlite3.Connection, key: str, value: str) -> None:
    db.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def get_meta(db: sqlite3.Connection, key: str, default: str = "") -> str:
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def clear_all(db: sqlite3.Connection) -> None:
    db.execute("DELETE FROM hourly")
    db.execute("DELETE FROM live")

