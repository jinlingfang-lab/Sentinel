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
CREATE INDEX IF NOT EXISTS idx_hourly_day_proc ON hourly (day, process);
CREATE INDEX IF NOT EXISTS idx_hourly_day_host ON hourly (day, host);
CREATE INDEX IF NOT EXISTS idx_hourly_day_chain ON hourly (day, chain);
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


_INITIALIZED_PATHS: set[str] = set()


def _proxied_expr() -> str:
    return "chain != '' AND UPPER(chain) NOT LIKE '%DIRECT%'"


def _direct_expr() -> str:
    return "(chain = '' OR UPPER(chain) LIKE '%DIRECT%')"


def connect(path: Path, readonly: bool = False) -> sqlite3.Connection:
    resolved = str(Path(path).resolve())
    existed = Path(path).exists()
    db = sqlite3.connect(path, timeout=10)
    if not (readonly and existed and resolved in _INITIALIZED_PATHS):
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        db.commit()
        _INITIALIZED_PATHS.add(resolved)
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


def totals(db: sqlite3.Connection, days: int | None = None, proxied_only: bool = False,
           proxied: bool | None = None, since_day: str | None = None):
    clauses = []
    params: list = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if since_day:
        clauses.append("day >= ?")
        params.append(since_day)
    if proxied_only or proxied is True:
        clauses.append(_proxied_expr())
    elif proxied is False:
        clauses.append(_direct_expr())
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(
        f"SELECT COALESCE(SUM(bytes),0), COUNT(DISTINCT day) FROM hourly {where}",
        params,
    ).fetchone()


def yesterday_total(db: sqlite3.Connection) -> int:
    row = db.execute(
        "SELECT COALESCE(SUM(bytes),0) FROM hourly WHERE day = date('now', 'localtime', '-1 day')"
    ).fetchone()
    return int(row[0] if row else 0)


def daily_average(db: sqlite3.Connection, days: int = 7, proxied_only: bool = True) -> float:
    total, days_seen = totals(db, days=days, proxied_only=proxied_only)
    if not days_seen:
        return 0.0
    return float(total) / max(1, int(days_seen))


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
               proxied: bool | None = None, search: str = "", limit: int = 400):
    """Rows for the records table: name, total bytes, proxied bytes, top sub-item, top chain, last_seen."""
    assert column in ("process", "host", "chain")
    clauses = []
    params: list = []
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    if proxied is True:
        clauses.append(_proxied_expr())
    elif proxied is False:
        clauses.append(_direct_expr())
    term = (search or "").strip().lower()
    if term:
        like = f"%{term}%"
        clauses.append("(LOWER(process) LIKE ? OR LOWER(host) LIKE ? OR LOWER(chain) LIKE ?)")
        params.extend([like, like, like])
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sub_where = ("AND " + " AND ".join(clauses)) if clauses else ""
    sub_col = "process" if column == "chain" else "host"
    return db.execute(
        f"""
        SELECT {column} AS name,
               SUM(bytes) AS total,
               SUM(CASE WHEN {_proxied_expr()} THEN bytes ELSE 0 END) AS proxied,
               (SELECT h.{sub_col} FROM hourly h WHERE h.{column} = t.{column}
                {sub_where}
                GROUP BY h.{sub_col} ORDER BY SUM(h.bytes) DESC LIMIT 1) AS top_sub,
               (SELECT h.chain FROM hourly h WHERE h.{column} = t.{column}
                {sub_where}
                GROUP BY h.chain ORDER BY SUM(h.bytes) DESC LIMIT 1) AS top_chain,
               (SELECT MAX(h.day || " " || printf("%02d", h.hour))
                FROM hourly h WHERE h.{column} = t.{column}
                {sub_where}) AS last_seen
        FROM hourly t {where}
        GROUP BY {column}
        ORDER BY total DESC
        LIMIT ?
        """,
        (*params, *params, *params, *params, limit),
    ).fetchall()


def detail_breakdown(db: sqlite3.Connection, dim: str, name: str,
                     days: int | None = None, limit: int = 16):
    """Breakdown rows for Process, Host, or Chain detail views."""
    assert dim in ("process", "host", "chain")
    clauses = [f"{dim} = ?"]
    params: list = [name]
    if days is not None:
        clauses.append("day >= date('now', 'localtime', '-%d day')" % (days - 1))
    where = "WHERE " + " AND ".join(clauses)

    if dim == "process":
        target_col, aux_col, sub_label = "host", "chain", "它连过的域名"
    elif dim == "host":
        target_col, aux_col, sub_label = "process", "chain", "访问此域名的进程"
    else:
        target_col, aux_col, sub_label = "process", "host", "使用此节点的进程"

    rows = db.execute(
        f"""
        SELECT {target_col} AS item,
               SUM(bytes) AS total,
               SUM(CASE WHEN {_proxied_expr()} THEN bytes ELSE 0 END) AS proxied,
               (SELECT h.{aux_col} FROM hourly h {where} AND h.{target_col} = t.{target_col}
                GROUP BY h.{aux_col} ORDER BY SUM(h.bytes) DESC LIMIT 1) AS top_aux
        FROM hourly t {where}
        GROUP BY {target_col}
        ORDER BY total DESC
        LIMIT ?
        """,
        (*params, *params, limit),
    ).fetchall()
    tot_row = db.execute(
        f"SELECT COALESCE(SUM(bytes),0), COALESCE(SUM(CASE WHEN {_proxied_expr()} THEN bytes ELSE 0 END),0) "
        f"FROM hourly {where}",
        params,
    ).fetchone()
    return sub_label, rows, int(tot_row[0] or 0), int(tot_row[1] or 0)


def entity_by_hour(db: sqlite3.Connection, dim: str, name: str, days: int = 1) -> list[float]:
    """24-hour byte totals for a single process, host, or chain."""
    assert dim in ("process", "host", "chain")
    hours = [0.0] * 24
    rows = db.execute(
        f"SELECT hour, SUM(bytes) FROM hourly WHERE {dim} = ? "
        "AND day >= date('now', 'localtime', '-%d day') GROUP BY hour" % (days - 1),
        (name,),
    ).fetchall()
    for hr, amount in rows:
        if 0 <= int(hr) < 24:
            hours[int(hr)] += float(amount or 0)
    return hours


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

