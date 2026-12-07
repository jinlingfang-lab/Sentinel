"""Poll a Clash-compatible controller and account for every connection."""

import json
import time
import urllib.request

from . import config, store


def fetch_connections(controller: str, timeout: float = 5.0):
    with urllib.request.urlopen(controller.rstrip("/") + "/connections", timeout=timeout) as response:
        return json.load(response).get("connections") or []


def fetch_live_connections(controller: str, timeout: float = 3.0) -> list[dict]:
    """Fetch active connections safely for the Live Connections UI."""
    try:
        return fetch_connections(controller, timeout=timeout)
    except Exception:
        return []


def close_connection(controller: str, conn_id: str, timeout: float = 3.0) -> bool:
    """Close a single active connection via the Clash/mihomo DELETE API."""
    if not conn_id:
        return False
    url = f"{controller.rstrip('/')}/connections/{conn_id}"
    req = urllib.request.Request(url, method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:
        return False


def fetch_core_info(controller: str, timeout: float = 2.0) -> dict:
    """Query core name, version, and routing mode from /version and /configs."""
    base = controller.rstrip("/")
    info = {"name": "mihomo", "version": "", "mode": "", "label": "mihomo · 运行中"}
    try:
        with urllib.request.urlopen(base + "/version", timeout=timeout) as resp:
            ver = json.loads(resp.read(1024).decode("utf-8", "replace"))
        if isinstance(ver, dict):
            info["version"] = str(ver.get("version") or "")
            info["name"] = "mihomo" if ver.get("meta") else "clash"
    except Exception:
        pass
    try:
        with urllib.request.urlopen(base + "/configs", timeout=timeout) as resp:
            cfg = json.loads(resp.read(4096).decode("utf-8", "replace"))
        if isinstance(cfg, dict):
            mode = str(cfg.get("mode") or "").lower()
            info["mode"] = mode
            mode_cn = {"rule": "规则模式", "global": "全局模式", "direct": "直连模式"}.get(mode, mode or "运行中")
            info["label"] = f"{info['name']} · {mode_cn}"
    except Exception:
        pass
    return info


class Accountant:
    """Turns the core's per-connection byte counters into hourly buckets.

    The core reports cumulative bytes per connection, so the delta between two
    polls is what actually moved in that interval. Connections that appear and
    disappear between polls are still counted once, with their full total.
    """

    def __init__(self, db, controller: str):
        self.db = db
        self.controller = controller
        self.seen = {}
        self._seeded = False
        self.last_poll = time.time()

    def poll(self):
        try:
            connections = fetch_connections(self.controller)
        except OSError:
            # the client picks a free port when it starts, so a saved port can
            # go stale after a restart; find the live one before giving up
            found = config.discover_controller(self.controller)
            if not found:
                raise
            self.controller = found
            config.remember_controller(found)
            connections = fetch_connections(self.controller)
        now = time.time()
        elapsed = max(now - self.last_poll, 1e-6)
        down_speed = up_speed = 0.0
        current = {}

        if not self._seeded:
            for item in connections:
                identifier = str(item.get("id"))
                down = int(item.get("download") or 0)
                up = int(item.get("upload") or 0)
                current[identifier] = (down, up)
            self.seen = current
            self._seeded = True
            self.last_poll = now
            store.set_live(self.db, 0.0, 0.0, len(connections))
            self.db.commit()
            return len(connections), 0.0, 0.0

        for item in connections:
            identifier = str(item.get("id"))
            down = int(item.get("download") or 0)
            up = int(item.get("upload") or 0)
            current[identifier] = (down, up)

            previous = self.seen.get(identifier)
            if previous is None:
                delta_down, delta_up = down, up
            else:
                delta_down, delta_up = down - previous[0], up - previous[1]
            if delta_down <= 0 and delta_up <= 0:
                continue

            metadata = item.get("metadata") or {}
            chain = " > ".join(item.get("chains") or [])
            store.add_bytes(
                self.db,
                now,
                metadata.get("process") or "",
                metadata.get("host") or "",
                chain,
                delta_down + delta_up,
            )
            down_speed += delta_down / elapsed
            up_speed += delta_up / elapsed

        self.seen = current
        self.last_poll = now
        store.set_live(self.db, down_speed, up_speed, len(connections))
        self.db.commit()
        return len(connections), down_speed, up_speed
