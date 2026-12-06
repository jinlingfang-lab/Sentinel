"""Poll a Clash-compatible controller and account for every connection."""

import json
import time
import urllib.request

from . import config, store


def fetch_connections(controller: str, timeout: float = 5.0):
    with urllib.request.urlopen(controller + "/connections", timeout=timeout) as response:
        return json.load(response)["connections"]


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
