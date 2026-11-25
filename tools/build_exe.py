"""Builds dist/Mortui/Mortui.exe (plan §2.5, risk R3).

    py tools/build_exe.py

PyInstaller onedir (fewer antivirus false alarms than onefile), windowed (no console).
`balance` and `dev` are EXCLUDED from the frozen bundle: plain .py copies sit next to Mortui.exe and are
the ones the game loads, so balance values (and later presentation parts) can be edited without a rebuild.
Copied next to the exe: balance.py, dev/ (without logs / screens / history), maps/ (without backups),
assets/, and design/04-rounds-list.py as rounds_list.py.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BUILD = os.path.join(ROOT, "build")
APP = os.path.join(DIST, "Mortui")

DEV_SKIP = ("logs", "screens", "console_history.txt", "__pycache__")
MAPS_SKIP = ("backups",)


def run_pyinstaller() -> None:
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


def main() -> int:
    if os.path.isdir(APP):
        shutil.rmtree(APP)
    run_pyinstaller()
    copy_data()
    exe = os.path.join(APP, "Mortui.exe")
    if not os.path.exists(exe):
        print("BUILD FAILED: no Mortui.exe")
        return 1
    print(f"OK: {exe}  ({folder_size_mb(APP):.1f} MB folder)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
