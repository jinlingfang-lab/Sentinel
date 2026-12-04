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
        if path and path.exists():
            return source, path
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

    return {
        "source": source,
        "used": used,
        "total": total,
        "left": max(total - used, 0.0),
        "days_left": int(snapshot.get("daysRemaining") or 0),
        "reset_day": int(snapshot.get("resetDay") or 0),
        "plan": str(snapshot.get("plan_name") or ""),
        "updated_at": path.stat().st_mtime,
        "age": max(0.0, time.time() - path.stat().st_mtime),
    }
