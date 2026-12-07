"""Click every registered control and report whether it actually did something."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel import gui
from sentinel.ui import app as ui_app, win32


def state(app):
    return (
        app.page, app.range_label, app.dim, frozenset(app.filters),
        app.sort_key, app.sort_desc, app.detail, app.chart_mode, app.theme,
        app.live_paused, app.live_filter, app.live_active_only,
        app.live_sort_key, app.live_sort_desc, len(app.live_conns),
        app.toast_text, tuple(sorted(
            (k, str(v)) for k, v in app.settings.items())),
    )


def reset(app, page):
    app.page = page
    app.detail = None
    app.detail_dim = None
    app.range_label = "本周"
    app.dim = "域名"
    app.filters = set()
    app.sort_key = "名称"
    app.sort_desc = False
    app.theme = "深色"
    app.chart_mode = "live"
    app.live_paused = False
    app.live_filter = "全部"
    app.live_active_only = False
    app.live_sort_key = "speed"
    app.live_sort_desc = True
    app.live_conns = list(ui_app.DEMO_LIVE_CONNS)
    app.settings["interval"] = 2.0
    app.settings["topmost"] = True
    app.settings["close_quits"] = True
    app.settings["autostart"] = True
    app.settings["quota_warn_pct"] = 80
    app.settings["controller"] = "http://127.0.0.1:39797"
    app.toast_text = ""
    gui.set_palette("dark")
    app._records_dirty = True
    app.redraw()
    app.update()


def main() -> int:
    os.environ["SENTINEL_HOME"] = tempfile.mkdtemp(prefix="sentinel-test-")
    gui.messagebox.askyesno = lambda *a, **k: True
    gui.simpledialog.askinteger = lambda *a, **k: 3
    gui.simpledialog.askfloat = lambda *a, **k: 100.0
    gui.simpledialog.askstring = lambda *a, **k: "http://127.0.0.1:9090"
    win32.open_folder = lambda _p: True

    gui.enable_dpi_awareness()
    app = gui.App(demo=True, scale=1.0)
    app.update()

    total = passed = 0
    dead = []
    for page in ("仪表盘", "实时连接", "记录", "设置"):
        reset(app, page)
        hits = list(app.hits)
        print(f"\n== {page}: {len(hits)} 个可点区域 ==")
        for index, (box, action, hit_id, _cursor) in enumerate(hits):
            name = hit_id or getattr(action, "__name__", "lambda")
            # Skip non-interactive row highlight wrappers on Live page and active-tab nav link
            if hit_id and (hit_id.startswith("live:row:") or hit_id == f"nav:{page}"):
                continue
            cx = (box[0] + box[2]) / 2
            cy = (box[1] + box[3]) / 2
            changed = False
            for flip in (False, True):
                reset(app, page)
                if flip:
                    app.dim = "进程" if app.dim == "域名" else "域名"
                    app.range_label = "今日" if app.range_label != "今日" else "本月"
                    app.theme = "浅色" if app.theme == "深色" else "深色"
                    app.chart_mode = "24h" if app.chart_mode == "live" else "live"
                    app.live_filter = "代理"
                    app.settings["interval"] = 5.0
                    app._records_dirty = True
                    app.redraw()
                    app.update()
                before = state(app)
                app.canvas.event_generate("<Button-1>", x=int(cx * app.s), y=int(cy * app.s))
                app.update()
                if state(app) != before:
                    changed = True
                    break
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
    app.quit_app()
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
