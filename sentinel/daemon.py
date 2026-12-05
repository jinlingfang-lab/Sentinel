"""Background collector: one instance only, no window, keeps recording."""

import sys
import time
import urllib.error

from . import billing, collector, config, store


def acquire_lock():
    """Hold an OS-level lock so a second daemon exits instead of double counting."""
    path = config.lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+")
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return handle


def run(duration: float = 0.0, quiet: bool = False) -> int:
    lock = acquire_lock()
    if lock is None:
        print("daemon already running", file=sys.stderr)
        return 1

    settings = config.load_config()
    db = store.connect(config.db_path())
    accountant = collector.Accountant(db, settings["controller"])
    interval = float(settings.get("interval", 1.0))

    started = time.time()
    polls = 0
    errors = 0
    if not quiet:
        print(f"collecting from {settings['controller']} every {interval}s", flush=True)

    try:
        while True:
            if duration and time.time() - started >= duration:
                break
            try:
                connections, down, up = accountant.poll()
                errors = 0
                polls += 1
                # the client has no log of its own refreshes: read its cache
                # periodically so the interval can be measured later
                if polls % 30 == 1:
                    billing.read()
                if not quiet and polls % 30 == 0:
                    days, _ = store.totals(db, days=1)
                    print(
                        f"  {time.strftime('%H:%M:%S')} conns={connections} "
                        f"down={down / 1024:.1f}KB/s today={days / 1024 ** 3:.3f}GB",
                        flush=True,
                    )
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                errors += 1
                if not quiet and errors == 1:
                    print(f"  controller unreachable ({error}); retrying", flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        store.prune(db, 365)
        if not quiet:
            total, days_seen = store.totals(db)
            print(
                f"stopped after {polls} polls; recorded {total / 1024 ** 3:.3f} GB "
                f"over {days_seen} day(s)",
                flush=True,
            )
        db.close()
    return 0


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="sentinel daemon")
    parser.add_argument("--duration", type=float, default=0, help="0 = run forever")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    return run(args.duration, args.quiet)
