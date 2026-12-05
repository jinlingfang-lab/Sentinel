"""Build sentinel with PyInstaller.

    pip install pyinstaller
    python build.py              # -> dist/sentinel/sentinel.exe  (onedir, what the releases ship)
    python build.py --onefile    # -> dist/sentinel.exe           (single file, slower start)

The onedir layout is the default because it starts instantly and is what the
GitHub releases zips. Keep the `_internal` folder next to `sentinel.exe` when
you move it.
"""

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def main(argv: list[str]) -> int:
    try:
        import PyInstaller.__main__ as pyi
    except ImportError:
        print("PyInstaller is missing: pip install pyinstaller", file=sys.stderr)
        return 1

    onefile = "--onefile" in argv
    for folder in (DIST, BUILD):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    separator = ";" if os.name == "nt" else ":"
    args = [
        str(ROOT / "run.py"),
        "--name", "sentinel",
        "--onefile" if onefile else "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--icon", str(ROOT / "assets" / "sentinel.ico"),
        "--add-data", f"{ROOT / 'assets'}{separator}assets",
        "--hidden-import", "PIL._tkinter_finder",
        "--collect-submodules", "sentinel",
    ]
    print(" ".join(args))
    pyi.run(args)

    name = "sentinel.exe" if os.name == "nt" else "sentinel"
    exe = DIST / name if onefile else DIST / "sentinel" / name
    if not exe.exists():
        print(f"build failed: {exe} was not produced", file=sys.stderr)
        return 1
    if onefile:
        print(f"built {exe} ({exe.stat().st_size / 1024 ** 2:.1f} MB, single file)")
    else:
        total = sum(f.stat().st_size for f in (DIST / "sentinel").rglob("*") if f.is_file())
        print(f"built {exe} ({exe.stat().st_size / 1024 ** 2:.1f} MB, "
              f"{total / 1024 ** 2:.1f} MB with _internal)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
