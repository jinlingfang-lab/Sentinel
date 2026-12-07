"""Build sentinel with PyInstaller and embed Windows publisher metadata.

    pip install pyinstaller
    python build.py              # -> dist/sentinel/sentinel.exe + dist/Sentinel-<ver>-win64.zip
    python build.py --onefile    # -> dist/sentinel.exe           (single file, slower start)

The onedir layout is the default because it starts instantly and is what the
GitHub releases ship. Keep the `_internal` folder next to `sentinel.exe` when
you move it.
"""

import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
LOCAL_PYI_LIB = ROOT / "build_tools" / "lib"
LOCAL_PYI_CACHE = ROOT / "build_tools" / "cache"

PUBLISHER = "jinlingfang-lab"
PRODUCT_NAME = "Sentinel"
FILE_DESCRIPTION = "Sentinel - Desktop VPN & Proxy Traffic Monitor"


def _read_version() -> str:
    init_file = ROOT / "sentinel" / "__init__.py"
    text = init_file.read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    return match.group(1) if match else "0.0.0"


def _version_tuple(version: str) -> tuple[int, int, int, int]:
    nums = [int(p) for p in re.findall(r"\d+", version)[:4]]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums[:4])


def _write_version_file(target: Path, version: str) -> Path:
    ver_tuple = _version_tuple(version)
    ver_dot = ".".join(str(n) for n in ver_tuple)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          u'080404B0',
          [
            StringStruct(u'CompanyName', u'{PUBLISHER}'),
            StringStruct(u'FileDescription', u'{FILE_DESCRIPTION}'),
            StringStruct(u'FileVersion', u'{ver_dot}'),
            StringStruct(u'InternalName', u'sentinel'),
            StringStruct(u'LegalCopyright', u'Copyright (c) 2026 {PUBLISHER} (MIT License)'),
            StringStruct(u'OriginalFilename', u'sentinel.exe'),
            StringStruct(u'ProductName', u'{PRODUCT_NAME}'),
            StringStruct(u'ProductVersion', u'{version}')
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct(u'Translation', [2052, 1200])])
  ]
)
"""
    target.write_text(content, encoding="utf-8")
    return target


def _package_zip(onedir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(onedir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(onedir.parent))


def main(argv: list[str]) -> int:
    if LOCAL_PYI_LIB.exists() and str(LOCAL_PYI_LIB) not in sys.path:
        sys.path.insert(0, str(LOCAL_PYI_LIB))
    if LOCAL_PYI_CACHE.exists() and not os.environ.get("PYINSTALLER_CONFIG_DIR"):
        os.environ["PYINSTALLER_CONFIG_DIR"] = str(LOCAL_PYI_CACHE)

    try:
        import PyInstaller.__main__ as pyi
    except ImportError:
        print("PyInstaller is missing: pip install pyinstaller", file=sys.stderr)
        return 1

    version = _read_version()
    onefile = "--onefile" in argv
    for folder in (DIST, BUILD):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    version_file = _write_version_file(BUILD / "version_info.txt", version)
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
    if os.name == "nt":
        args += ["--version-file", str(version_file)]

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
        if os.name == "nt":
            zip_path = DIST / f"Sentinel-{version}-win64.zip"
            _package_zip(DIST / "sentinel", zip_path)
            print(f"packaged {zip_path} ({zip_path.stat().st_size / 1024 ** 2:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
