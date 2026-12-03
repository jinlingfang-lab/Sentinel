"""Build a standalone sentinel.exe with PyInstaller.

    pip install pyinstaller
    python build.py

Output: dist/sentinel.exe (windowed, icon embedded, assets bundled).
The frozen app looks for `assets/` next to the executable first, so shipping
the exe on its own still works: the icon and the rail logo are embedded.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def main() -> int:
    try:
        import PyInstaller.__main__ as pyi
    except ImportError:
        print("PyInstaller is missing: pip install pyinstaller", file=sys.stderr)
        return 1

    for folder in (DIST, BUILD):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    separator = ";" if os.name == "nt" else ":"
    args = [
        str(ROOT / "sentinel" / "__main__.py"),
        "--name", "sentinel",
        "--onefile",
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

    exe = DIST / ("sentinel.exe" if os.name == "nt" else "sentinel")
    if not exe.exists():
        print("build failed: no executable produced", file=sys.stderr)
        return 1
    print(f"built {exe} ({exe.stat().st_size / 1024 ** 2:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
