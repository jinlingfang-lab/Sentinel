"""Command line entry point: `python -m sentinel <daemon|report|config>`."""

import argparse
import sys
import time

from . import __version__, config, daemon, store


def ensure_daemon() -> str:
    """Start the collector if it is not already running, so the GUI has data."""
    import subprocess

    lock = daemon.acquire_lock()
    if lock is None:
        return "already running"
    lock.close()
    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x08000000        # DETACHED_PROCESS | CREATE_NO_WINDOW
    # a frozen build has no "-m sentinel" form: sys.executable is sentinel.exe itself
    if getattr(sys, "frozen", False):
        command = [sys.executable, "daemon", "--quiet"]
    else:
        command = [sys.executable, "-m", "sentinel", "daemon", "--quiet"]
    try:
        subprocess.Popen(command, close_fds=True, creationflags=flags,
                         cwd=str(config.data_dir().parent))
        return "started"
    except Exception as exc:
        return f"failed: {exc!r}"


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def print_report(days: int | None, proxied_only: bool, top: int) -> None:
    db = store.connect(config.db_path())
    try:
        total, days_seen = store.totals(db, days=days, proxied_only=proxied_only)
        scope = f"last {days} day(s)" if days else "all time"
        label = "proxied only" if proxied_only else "all traffic"
        print(f"== {scope}, {label} ==")
        print(f"  total {human(total)} over {days_seen} recorded day(s)\n")

        if not proxied_only:
            print("== proxied vs direct ==")
            for kind, size in store.split_by_chain(db, days=days):
                print(f"  {kind:<8} {human(size or 0):>12}")
            print()

        print(f"== top processes ==")
        for name, size in store.top_by(db, "process", days, proxied_only, top):
            print(f"  {(name or '(unknown)'):<30} {human(size):>12}")

        print(f"\n== top hosts ==")
        for name, size in store.top_by(db, "host", days, proxied_only, top):
            print(f"  {(name or '(unknown)'):<42} {human(size):>12}")
    finally:
        db.close()


def print_config() -> None:
    settings = config.load_config()
    print(f"config file: {config.config_path()}")
    print(f"database:    {config.db_path()}")
    for key, value in settings.items():
        print(f"  {key}: {value}")


def set_config(key: str, value: str) -> None:
    settings = config.load_config()
    if key not in settings:
        raise SystemExit(f"unknown key: {key}")
    current = settings[key]
    if isinstance(current, bool):
        parsed = value.lower() in ("1", "true", "yes", "on")
    elif isinstance(current, int):
        parsed = int(value)
    elif isinstance(current, float):
        parsed = float(value)
    else:
        parsed = value
    settings[key] = parsed
    config.save_config(settings)
    print(f"{key} = {parsed}")


def print_sync(every: bool = False) -> None:
    """Report when the proxy client refreshed its cached subscription figures."""
    from . import billing

    info = billing.read()
    if not info:
        print("没有找到客户的订阅缓存（或用 SENTINEL_BILLING_FILE 指定）")
        return
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(info["updated_at"]))
    age = info["age"]
    minutes = int(age // 60)
    freshness = "刚刚" if minutes < 1 else f"{minutes} 分钟前"
    print(f"客户端缓存：{stamp}（{freshness}）")
    print(f"已用 {info['used'] / 1024 ** 3:.2f} GB / {info['total'] / 1024 ** 3:.0f} GB"
          f" · 剩 {info['left'] / 1024 ** 3:.2f} GB"
          f" · {info['days_left']} 天后到期")

    gaps = billing.sync_intervals()
    if not gaps:
        print("\n还没有历史：Sentinel 每读到一次新时间戳就记一行，跑上几小时才能算出间隔。")
        return
    gaps_minutes = [gap / 60 for gap in gaps]
    average = sum(gaps_minutes) / len(gaps_minutes)
    shortest, longest = min(gaps_minutes), max(gaps_minutes)
    print(f"\n已记录 {len(gaps) + 1} 次刷新，间隔："
          f"平均 {average:.0f} 分钟 · 最短 {shortest:.0f} · 最长 {longest:.0f}")
    if every:
        print()
        for gap in gaps_minutes:
            print(f"  {gap:6.1f} 分钟")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    p_daemon = sub.add_parser("daemon", help="collect in the background")
    p_daemon.add_argument("--duration", type=float, default=0)
    p_daemon.add_argument("--quiet", action="store_true")

    p_report = sub.add_parser("report", help="print a summary from the database")
    p_report.add_argument("--days", type=int, default=None)
    p_report.add_argument("--proxied-only", action="store_true")
    p_report.add_argument("--top", type=int, default=12)

    p_sync = sub.add_parser("sync", help="when the proxy client last refreshed its own cache")
    p_sync.add_argument("--list", action="store_true", help="one line per observed refresh")

    p_config = sub.add_parser("config", help="show or change settings")
    p_config.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"))

    p_gui = sub.add_parser("gui", help="open the small status window")
    p_gui.add_argument("--screenshot", default=None, help="save a PNG then exit")
    p_gui.add_argument("--page", default="仪表盘",
                       choices=["仪表盘", "实时", "实时连接", "记录", "流量记录", "设置", "系统设置"])
    p_gui.add_argument("--chart", default="live", choices=["live", "24h"])
    p_gui.add_argument("--scale", type=float, default=None)
    p_gui.add_argument("--theme", default=None, choices=["dark", "light", "auto"])
    p_gui.add_argument("--demo", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "daemon":
        return daemon.run(args.duration, args.quiet)
    if args.command == "report":
        print_report(args.days, args.proxied_only, args.top)
        return 0
    if args.command == "sync":
        print_sync(args.list)
        return 0
    if args.command == "config":
        if args.set:
            set_config(*args.set)
        else:
            print_config()
        return 0
    if args.command == "gui":
        from . import gui

        if not args.screenshot and not args.demo:
            # opening the window should be enough: no separate terminal to keep alive
            print(f"collector: {ensure_daemon()}", file=sys.stderr)

        argv = ["--page", args.page, "--chart", args.chart]
        if args.screenshot:
            argv += ["--screenshot", args.screenshot]
        if args.scale:
            argv += ["--scale", str(args.scale)]
        if args.theme:
            argv += ["--theme", args.theme]
        if args.demo:
            argv += ["--demo"]
        return gui.main(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
