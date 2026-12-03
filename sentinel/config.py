"""Configuration and filesystem locations for sentinel."""

import json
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
