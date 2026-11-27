"""The one place that knows where files are (plan §2.8).

Source run: everything is relative to the project folder.
Exe (PyInstaller onedir): balance.py, dev/, maps/, assets/ and rounds_list.py sit NEXT TO Mortui.exe,
so ROOT is the exe's folder. Frozen code lives in sys._MEIPASS (the _internal folder) and is not data.
"""

import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))

if FROZEN:
    ROOT = os.path.dirname(os.path.abspath(sys.executable))
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BALANCE_FILE = os.path.join(ROOT, "balance.py")
MAPS_DIR = os.path.join(ROOT, "maps")
ASSETS_DIR = os.path.join(ROOT, "assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
SVG_DIR = os.path.join(ASSETS_DIR, "svg")
PNG_DIR = os.path.join(ASSETS_DIR, "png")
SOUNDS_DIR = os.path.join(ASSETS_DIR, "sounds")
MUSIC_DIR = os.path.join(ASSETS_DIR, "music")
DEV_DIR = os.path.join(ROOT, "dev")
LOG_DIR = os.path.join(DEV_DIR, "logs")
SCREENS_DIR = os.path.join(DEV_DIR, "screens")
SCENARIOS_FILE = os.path.join(DEV_DIR, "scenarios.py")
PRESENTATION_FILE = os.path.join(DEV_DIR, "presentation.py")
CONSOLE_HISTORY_FILE = os.path.join(DEV_DIR, "console_history.txt")
SAVE_FILE = os.path.join(ROOT, "save.json")


def save_fallback_path() -> str:
    """Fallback location for save.json if the game folder is read-only (plan §2.8)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Mortui", "save.json")
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "mortui", "save.json")


def map_base(name: str) -> str:
    """maps/<name> without extension (MapData.load adds .txt / .json)."""
    return os.path.join(MAPS_DIR, name)


def ensure_dir(path: str) -> str | None:
    """Create a folder if needed. Returns the path, or None if it can't be written."""
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return None
