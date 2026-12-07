"""Configuration and filesystem locations for sentinel."""

import json
import sys
import os
from pathlib import Path

APP_NAME = "sentinel"


def data_dir() -> Path:
    """Where the database lives.

    Priority: SENTINEL_HOME, then a portable .data folder next to the package
    (so a shortcut can just run pythonw without any environment setup), then
    %LOCALAPPDATA%/Sentinel.
    """
    override = os.environ.get("SENTINEL_HOME")
    if override:
        return Path(override)
    import sys

    if getattr(sys, "frozen", False):
        # a frozen exe must not store data inside the unpacked temp folder
        beside_exe = Path(sys.executable).resolve().parent / ".data"
        if beside_exe.exists():
            return beside_exe
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "Sentinel"

    portable = Path(__file__).resolve().parent.parent / ".data"
    if portable.exists():
        return portable
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Sentinel"


def config_path() -> Path:
    return data_dir() / "config.json"


DEFAULT_CONFIG = {
    "controller": "http://127.0.0.1:39797",
    "interval": 1.0,
    "raw_keep_days": 7,
    "currency": "GB",
    "quota_gb": 80,
    "theme": "跟随系统",
    "topmost": False,
    "close_quits": False,
    "quota_warn_pct": 80,
}


def load_config() -> dict:
    path = config_path()
    config = dict(DEFAULT_CONFIG)
    if path.exists():
        try:
            config.update(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass
    return config


def save_config(config: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def db_path() -> Path:
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "sentinel.db"


def lock_path() -> Path:
    return data_dir() / "daemon.lock"


# --- autostart --------------------------------------------------------------
# A preference alone does nothing. Until 0.2.4 the switch only stored a flag,
# so "开机自动启动" never started anything; this writes the real run entry.

AUTOSTART_NAME = "Sentinel"


def autostart_command() -> list:
    """How to start the collector silently, for this build."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "daemon", "--quiet"]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else Path(sys.executable)
    # at logon the working directory is System32, so -m sentinel fails:
    # a tiny launcher fixes sys.path itself and works from anywhere
    launcher = Path(__file__).resolve().parent.parent / "run_daemon.py"
    if launcher.exists():
        return [str(runner), str(launcher)]
    return [str(runner), "-m", "sentinel", "daemon", "--quiet"]


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            winreg.QueryValueEx(key, AUTOSTART_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> bool:
    """Returns True when the registry matches the request."""
    if sys.platform != "win32":
        return False
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                command = " ".join(f'"{part}"' if " " in part else part
                                   for part in autostart_command())
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
        return autostart_enabled() == enabled
    except OSError:
        return False


# --- controller discovery ---------------------------------------------------
# The client picks a free port at start-up, so the value saved yesterday can be
# wrong today: 39797 became 39798 after a restart. Ask each candidate for
# /version and keep the one that answers like a Clash core.

def probe_controller(url: str, timeout: float = 1.5) -> bool:
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(url.rstrip("/") + "/version", timeout=timeout) as reply:
            payload = json.loads(reply.read(512).decode("utf-8", "replace"))
        return isinstance(payload, dict) and ("version" in payload or payload.get("meta"))
    except Exception:
        return False


def controller_candidates(preferred: str) -> list:
    from urllib.parse import urlsplit

    parts = urlsplit(preferred or "http://127.0.0.1:39797")
    host = parts.hostname or "127.0.0.1"
    try:
        base = parts.port or 39797
    except ValueError:
        base = 39797
    ports = []
    for delta in range(0, 13):
        ports += [base + delta, base - delta]
    ports += [9090, 9097, 9091, 6170, 9092]
    seen = set()
    ordered = []
    for port in ports:
        if port in seen or not (1 <= port <= 65535):
            continue
        seen.add(port)
        ordered.append(f"{parts.scheme or 'http'}://{host}:{port}")
    return ordered


def discover_controller(preferred: str) -> str | None:
    for url in controller_candidates(preferred):
        if probe_controller(url):
            return url
    return None


def remember_controller(url: str) -> None:
    config = load_config()
    if config.get("controller") != url:
        config["controller"] = url
        save_config(config)
