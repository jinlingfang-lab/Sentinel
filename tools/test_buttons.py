"""Click every registered control and report whether it actually did something.

Each click starts from a baseline that differs from the control's current value,
so idempotent toggles still prove they work. Modal dialogs answer with real
values instead of being cancelled.
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel import gui


def state(app):
    return (
        app.page, app.range_label, app.dim, frozenset(app.filters),
        app.sort_key, app.sort_desc, app.detail, app.chart_mode, app.theme,
        app.toast_text, tuple(sorted(
            (k, str(v)) for k, v in app.settings.items() if k != "controller")),
    )


BASELINE = dict(range_label="自定义", dim="域名", filters=set(), sort_key="占比",
                sort_desc=False, theme="深色", detail=None)


def reset(app, page):
    app.page = page
    app.detail = None
    app.range_label = BASELINE["range_label"]
    app.dim = BASELINE["dim"]
    app.filters = set()
    app.sort_key = BASELINE["sort_key"]
    app.sort_desc = BASELINE["sort_desc"]
    app.theme = BASELINE["theme"]
    app.custom_days = 3
    app.settings["interval"] = 2.0
    app.settings["topmost"] = True
    app.settings["keep_running"] = True
    app.settings["autostart"] = True
    app.toast_text = ""
    gui.set_palette("dark")
    app.redraw()
    app.update()


def main() -> int:
    os.environ["SENTINEL_HOME"] = tempfile.mkdtemp(prefix="sentinel-test-")
    gui.messagebox.askyesno = lambda *a, **k: True
    gui.simpledialog.askinteger = lambda *a, **k: 3
    gui.simpledialog.askfloat = lambda *a, **k: 100.0

    gui.enable_dpi_awareness()
    app = gui.App(demo=True)
    app.update()

    total = passed = 0
    dead = []
    for page in ("仪表盘", "记录", "设置"):
        reset(app, page)
        hits = list(app.hits)
        print(f"\n== {page}: {len(hits)} 个可点区域 ==")
        for index, (box, action) in enumerate(hits):
            name = getattr(action, "__name__", "lambda")
            cx = (box[0] + box[2]) / 2
            cy = (box[1] + box[3]) / 2
            changed = False
            # an already-active chip cannot change anything; retry from the opposite state
            for flip in (False, True):
                reset(app, page)
                if flip:
                    app.dim = "进程" if app.dim == "域名" else "域名"
                    app.range_label = "今日" if app.range_label != "今日" else "本月"
                    app.theme = "浅色" if app.theme == "深色" else "深色"
                    app.chart_mode = "24h" if app.chart_mode == "live" else "live"
                    app.settings["interval"] = 5.0
                    app.redraw()
                    app.update()
                before = state(app)
                app.canvas.event_generate("<Button-1>", x=int(cx * app.s), y=int(cy * app.s))
                app.update()
                if state(app) != before:
                    changed = True
                    break
            after = state(app)
            total += 1
            if not changed:
                dead.append((page, index, name, tuple(round(v) for v in box)))
                print(f"  [DEAD] {index:02d} {name} box={tuple(round(v) for v in box)}")
            else:
                passed += 1
                print(f"  [ok]   {index:02d} {name}")

    print(f"\n结果: {passed}/{total} 有反应")
    for entry in dead:
        print("  dead:", entry)
    app.destroy()
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
