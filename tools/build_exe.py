"""Builds dist/Mortui/Mortui.exe (plan §2.5, risk R3) and the submission zip (slice 26).

    py tools/build_exe.py              build dist/Mortui/
    py tools/build_exe.py --zip        build, then zip dist/Mortui-<version>.zip (the Moodle upload)
    py tools/build_exe.py --zip-only   zip the existing build again (e.g. after a README change)

PyInstaller onedir (fewer antivirus false alarms than onefile), windowed (no console).
`balance` and `dev` are EXCLUDED from the frozen bundle: plain .py copies sit next to Mortui.exe and are
the ones the game loads, so balance values (and later presentation parts) can be edited without a rebuild.
Copied next to the exe: balance.py, dev/ (without logs / screens / history), maps/ (without backups),
assets/, and design/04-rounds-list.py as rounds_list.py.
The exe gets the app icon (assets/svg/app_icon.svg, rasterized here into an .ico) and file properties with
balance.GAME_VERSION. Test mode stays behind the --test flag (main.py); nothing extra is needed here.

The zip (doc 00 §18, plan slice 26):
    README.txt   how to start, controls, the SmartScreen note
    Mortui/      the built game (double-click Mortui.exe, no Python needed)
    design/      the design documents (design/scratch left out)
    source/      the source code: every file git tracks or would track, minus design/ (it sits next to it)
                 and assets/music/ (45 MB, already in Mortui/assets/music/)
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BUILD = os.path.join(ROOT, "build")
APP = os.path.join(DIST, "Mortui")

ICON_SVG = os.path.join(ROOT, "assets", "svg", "app_icon.svg")
ICON_FILE = os.path.join(BUILD, "mortui.ico")
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)       # Windows icon sizes: build-tool constants, not game balance
VERSION_FILE = os.path.join(BUILD, "version_info.txt")
README = os.path.join(ROOT, "README.txt")
SOURCE_SKIP_PREFIXES = ("design/", "assets/music/")
DESIGN_SKIP_PREFIXES = ("design/scratch/",)

DEV_SKIP = ("logs", "screens", "console_history.txt", "__pycache__")
MAPS_SKIP = ("backups",)


def game_version() -> str:
    sys.path.insert(0, ROOT)
    import balance
    return str(balance.GAME_VERSION)


def make_icon() -> str:
    """app_icon.svg -> a multi-size .ico made of PNG entries (Windows Vista and up). pygame only, no Pillow."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    os.makedirs(BUILD, exist_ok=True)
    pngs: list[tuple[int, bytes]] = []
    for size in ICON_SIZES:
        surf = pygame.image.load_sized_svg(ICON_SVG, (size, size))
        tmp = os.path.join(BUILD, f"icon_{size}.png")
        pygame.image.save(surf, tmp)
        with open(tmp, "rb") as f:
            pngs.append((size, f.read()))
        os.remove(tmp)
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(header) + 16 * len(pngs)
    entries, blobs = b"", b""
    for size, data in pngs:
        dim = 0 if size >= 256 else size          # 0 means 256 in an ICONDIRENTRY
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open(ICON_FILE, "wb") as f:
        f.write(header + entries + blobs)
    return ICON_FILE


VERSION_TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={tup}, prodvers={tup}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', 'Mortui'),
      StringStruct('ProductName', 'Mortui'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('ProductVersion', '{version}'),
      StringStruct('OriginalFilename', 'Mortui.exe'),
      StringStruct('InternalName', 'Mortui')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def make_version_file(version: str) -> str:
    """PyInstaller's version resource: the exe's Properties -> Details tab."""
    nums = [int(n) for n in version.split(".") if n.isdigit()]
    nums = (nums + [0, 0, 0, 0])[:4]
    tup = "(" + ", ".join(str(n) for n in nums) + ")"
    os.makedirs(BUILD, exist_ok=True)
    with open(VERSION_FILE, "w", encoding="utf-8") as f:
        f.write(VERSION_TEMPLATE.format(tup=tup, version=version))
    return VERSION_FILE


def run_pyinstaller(icon: str, version_file: str) -> None:
    cmd = [
        sys.executable, "-m", "PyInstaller", os.path.join(ROOT, "main.py"),
        "--name", "Mortui",
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--exclude-module", "balance",
        "--exclude-module", "dev",
        "--exclude-module", "tests",
        "--exclude-module", "tools",
        "--distpath", DIST,
        "--workpath", BUILD,
        "--specpath", BUILD,
        "--log-level", "WARN",
        "--icon", icon,
        "--version-file", version_file,
    ]
    print("running:", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def copy_data() -> None:
    shutil.copy2(os.path.join(ROOT, "balance.py"), os.path.join(APP, "balance.py"))
    shutil.copy2(os.path.join(ROOT, "design", "04-rounds-list.py"), os.path.join(APP, "rounds_list.py"))
    for name, skip in (("assets", ()), ("maps", MAPS_SKIP), ("dev", DEV_SKIP)):
        src = os.path.join(ROOT, name)
        dst = os.path.join(APP, name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*skip))


def folder_size_mb(path: str) -> float:
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(dirpath, f))
    return total / (1024 * 1024)


def project_files() -> list[str]:
    """Every file git tracks or would track (respects .gitignore: no logs, screens, save.json, dist/ ...)."""
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8").stdout
    return sorted({f for f in out.splitlines() if f and os.path.isfile(os.path.join(ROOT, f))})


def make_zip(version: str) -> str:
    if not os.path.exists(os.path.join(APP, "Mortui.exe")):
        raise SystemExit("no build yet: run py tools/build_exe.py --zip")
    if not os.path.exists(README):
        raise SystemExit("README.txt is missing next to main.py")
    out = os.path.join(DIST, f"Mortui-{version}.zip")
    if os.path.exists(out):
        os.remove(out)
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(README, "README.txt")
        count += 1
        for dirpath, _dirs, names in os.walk(APP):
            for name in names:
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, DIST).replace(os.sep, "/")
                if "__pycache__" in rel:
                    continue
                z.write(full, rel)
                count += 1
        for f in project_files():
            if f.startswith("design/"):
                if f.startswith(DESIGN_SKIP_PREFIXES):
                    continue
                arc = f
            elif f.startswith(SOURCE_SKIP_PREFIXES):
                continue
            else:
                arc = "source/" + f
            z.write(os.path.join(ROOT, f), arc)
            count += 1
    mb = os.path.getsize(out) / (1024 * 1024)
    print(f"OK: {out}  ({count} files, {mb:.1f} MB)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Mortui.exe and the submission zip.")
    ap.add_argument("--zip", action="store_true", help="also zip dist/Mortui-<version>.zip")
    ap.add_argument("--zip-only", action="store_true", help="only zip the existing build again")
    args = ap.parse_args()
    version = game_version()
    if not args.zip_only:
        icon = make_icon()
        version_file = make_version_file(version)
        if os.path.isdir(APP):
            shutil.rmtree(APP)
        run_pyinstaller(icon, version_file)
        copy_data()
        exe = os.path.join(APP, "Mortui.exe")
        if not os.path.exists(exe):
            print("BUILD FAILED: no Mortui.exe")
            return 1
        print(f"OK: {exe}  ({folder_size_mb(APP):.1f} MB folder, version {version})")
    if args.zip or args.zip_only:
        make_zip(version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
