"""sentinel desktop window facade (delegates to sentinel.ui)."""

import argparse
from tkinter import messagebox, simpledialog

from .formatters import fmt_amount
from .ui import app as _app
from .ui import theme as _theme
from .ui import win32 as _win32

W, H = _theme.W, _theme.H
LIGHT = _theme.PALETTE
DARK = _theme.DARK_PALETTE

set_palette = _theme.set_palette
enable_dpi_awareness = _win32.enable_dpi_awareness
load_snapshot = _app.load_snapshot
App = _app.App


def readable(value_gb: float) -> str:
    """Format a GB float cleanly as GB or MB."""
    if value_gb >= 1.0:
        return f"{value_gb:.1f} GB"
    return f"{value_gb * 1024:.0f} MB"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel gui")
    parser.add_argument("--screenshot", default=None, help="save a PNG then exit")
    parser.add_argument(
        "--page",
        default="仪表盘",
        choices=["仪表盘", "实时", "实时连接", "记录", "流量记录", "设置", "系统设置"],
    )
    parser.add_argument("--chart", default="live", choices=["live", "24h"])
    parser.add_argument("--demo", action="store_true",
                        help="show sample numbers for design review")
    parser.add_argument("--scale", type=float, default=None,
                        help="override DPI scale, e.g. 1.0 to compare with the mock")
    parser.add_argument("--theme", default=None, choices=["dark", "light", "auto"])
    args = parser.parse_args(argv)

    enable_dpi_awareness()
    if not args.screenshot and not _win32.single_instance():
        print("sentinel is already running")
        return 0

    app = App(
        screenshot=args.screenshot,
        scale=args.scale,
        demo=args.demo,
        initial_theme=args.theme,
    )
    app.page = _app.normalize_page(args.page)
    app.chart_mode = args.chart
    if app.page == "记录":
        app._records_dirty = True
    elif app.page == "实时连接":
        app.refresh_live_connections()
    app.redraw()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
