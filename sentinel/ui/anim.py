"""Coalesced 60fps cubic ease-out animation engine for Tkinter."""

import time


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


class Animator:
    """Manages named animations on a single coalesced ~60fps Tk timer."""

    def __init__(self, root):
        self.root = root
        self._tweens: dict[str, dict] = {}
        self._values: dict[str, object] = {}
        self._timer = None

    def value(self, key: str, default=0.0):
        return self._values.get(key, default)

    def set_value(self, key: str, val) -> None:
        self._values[key] = val

    def is_running(self, key: str) -> bool:
        return key in self._tweens

    def cancel(self, key: str) -> None:
        self._tweens.pop(key, None)

    def tween(self, key: str, start, end, duration: float, on_frame=None, on_done=None) -> None:
        """Animate scalar or tuple from `start` to `end` over `duration` seconds."""
        if duration <= 0:
            self._values[key] = end
            self._tweens.pop(key, None)
            if on_frame:
                on_frame(end)
            if on_done:
                on_done()
            return
        self._values[key] = start
        self._tweens[key] = {
            "start": start,
            "end": end,
            "started": time.perf_counter(),
            "duration": float(duration),
            "on_frame": on_frame,
            "on_done": on_done,
        }
        if self._timer is None:
            self._timer = self.root.after(16, self._step)

    @staticmethod
    def _interp(a, b, u: float):
        if isinstance(a, tuple) and isinstance(b, tuple):
            return tuple(x + (y - x) * u for x, y in zip(a, b))
        return a + (b - a) * u

    def _step(self) -> None:
        self._timer = None
        try:
            if not self.root.winfo_exists():
                self._tweens.clear()
                return
        except Exception:
            self._tweens.clear()
            return

        now = time.perf_counter()
        finished = []
        callbacks = []
        for key, item in list(self._tweens.items()):
            progress = min(1.0, (now - item["started"]) / item["duration"])
            u = ease_out_cubic(progress)
            val = self._interp(item["start"], item["end"], u)
            self._values[key] = val
            if item["on_frame"]:
                callbacks.append((item["on_frame"], val))
            if progress >= 1.0:
                finished.append((key, item.get("on_done")))

        for fn, val in callbacks:
            try:
                fn(val)
            except Exception:
                pass

        for key, on_done in finished:
            self._tweens.pop(key, None)
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass

        if self._tweens and self._timer is None:
            self._timer = self.root.after(16, self._step)
