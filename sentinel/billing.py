"""Official plan usage, read from the client's own state file.

Bitz Net (and clients built the same way) keep the provider's answer in
`%APPDATA%\\bitz_net\\vortex.json` under `subscription_info`:

    quotaUsed     bytes the provider bills for this account
    quotaTotal    the plan size in bytes
    daysRemaining days until the plan expires
    resetDay      day of month the counter resets

That file also holds the account email, password and subscription URL. This
module reads four whitelisted fields and nothing else: no credential is ever
copied, logged or cached here.
"""

import json
import os
import time
from pathlib import Path

# only these keys are ever taken from the state file
FIELDS = ("quotaUsed", "quotaTotal", "daysRemaining", "resetDay", "plan_name")

CANDIDATES = (
    ("bitz", Path(os.environ.get("APPDATA", "")) / "bitz_net" / "vortex.json"),
    ("bitz", Path(os.environ.get("LOCALAPPDATA", "")) / "bitz_net" / "vortex.json"),
)


def _state_file() -> tuple:
    override = os.environ.get("SENTINEL_BILLING_FILE")
    if override:
        return "custom", Path(override)
    for source, path in CANDIDATES:
        try:
            if path and path.exists():
                return source, path
        except OSError:
            continue
    return None, None


def read() -> dict:
    """Return the official usage snapshot, or an empty dict when unavailable."""
    source, path = _state_file()
    if path is None:
        return {}
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8", "replace"))
    except (OSError, ValueError):
        return {}
    info = data.get("subscription_info")
    if not isinstance(info, dict):
        return {}

    snapshot = {key: info[key] for key in FIELDS if key in info}
    try:
        used = float(snapshot.get("quotaUsed", 0))
        total = float(snapshot.get("quotaTotal", 0))
    except (TypeError, ValueError):
        return {}
    if used < 0 or total <= 0:
        return {}

    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    record_sync(mtime, used)

    return {
        "source": source,
        "used": used,
        "total": total,
        "left": max(total - used, 0.0),
        "days_left": int(snapshot.get("daysRemaining") or 0),
        "reset_day": int(snapshot.get("resetDay") or 0),
        "plan": str(snapshot.get("plan_name") or ""),
        "updated_at": mtime,
        "age": max(0.0, time.time() - mtime),
    }


# --- sync history -----------------------------------------------------------
# The client keeps no log of its own subscription refreshes, so record every
# change we see. One line per refresh, appended only when the timestamp moves.

def _log_path() -> Path:
    from . import config

    return Path(config.data_dir()) / "sync-log.jsonl"


def record_sync(updated_at: float, used: float) -> None:
    try:
        path = _log_path()
        last = 0.0
        if path.exists() and path.stat().st_size < 512 * 1024:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if '"updated_at"' in line:
                        last = max(last, float(json.loads(line)["updated_at"]))
        if abs(updated_at - last) < 1.0:
            return
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"seen": time.time(), "updated_at": updated_at,
                                     "used": used}) + "\n")
    except (OSError, ValueError, KeyError):
        pass      # the log is a convenience, never a reason to fail a read


def sync_intervals(limit: int = 50) -> list:
    """Seconds between consecutive client refreshes, oldest first."""
    try:
        path = _log_path()
        if not path.exists():
            return []
        stamps = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if '"updated_at"' in line:
                    stamps.append(json.loads(line)["updated_at"])
    except (OSError, ValueError):
        return []
    stamps = sorted(set(stamps))[-limit:]
    return [round(b - a, 1) for a, b in zip(stamps, stamps[1:])]

