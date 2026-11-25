"""The save (doc 12 D5, doc 13 §2, plan §2.8). Pure module: no pygame.

- Normal play uses `save.json` next to the game (fallback `%APPDATA%/Mortui/save.json` if the game folder is
  read-only). Missing or broken files fall back to `balance.SAVE_DEFAULTS` without crashing.
- Test mode (and presentation mode) ALWAYS uses an in-memory `Save()` (path=None): it starts from defaults
  every launch and never reads or writes `save.json`.
Commands: `save show`, `save set <key> <value>`, `save reset`.
"""

from __future__ import annotations

import copy
import json
import os

import balance
from mortui.core import paths
from mortui.core.commands import CHOICE, STR, Arg, CommandError

_TRUE = ("true", "on", "yes", "1")
_FALSE = ("false", "off", "no", "0")


def parse_value(default, raw: str):
    """Text -> a value of the same type as the default. Raises ValueError with a readable reason."""
    if isinstance(default, bool):
        low = raw.lower()
        if low in _TRUE:
            return True
        if low in _FALSE:
            return False
        raise ValueError("expected true or false")
    if isinstance(default, int):
        try:
            return int(raw)
        except ValueError:
            raise ValueError("expected a whole number") from None
    if isinstance(default, float):
        try:
            return float(raw)
        except ValueError:
            raise ValueError("expected a number") from None
    if isinstance(default, list):
        return [w.strip() for w in raw.split(",") if w.strip()]
    return raw


def _valid_for_default(default, value) -> bool:
    """Check whether a value loaded from JSON matches the expected type of `default`."""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, list):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if isinstance(default, str):
        return isinstance(value, str)
    return True


def _coerce_for_default(default, value):
    if isinstance(default, float) and isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    return copy.deepcopy(value)


def show_value(value) -> str:
    if isinstance(value, list):
        return ", ".join(value) if value else "(none)"
    return str(value)


def best_round_key(difficulty: str) -> str:
    return f"best_round_{difficulty}"


class Save:
    """Save data, either in-memory (`path=None`, test mode) or backed by `save.json` (normal play).
    Values are always copied, so changing one never mutates `balance.SAVE_DEFAULTS`."""

    def __init__(self, path: str | None = None, fallback_path: str | None = None):
        self.path = path
        self.fallback_path = fallback_path
        self.error = ""
        self.data: dict = copy.deepcopy(balance.SAVE_DEFAULTS)
        if self.path is not None:
            self.load()

    @classmethod
    def for_play(cls) -> "Save":
        """Normal play save: `save.json` next to the game, with fallback if read-only."""
        return cls(paths.SAVE_FILE, paths.save_fallback_path())

    @property
    def in_memory(self) -> bool:
        return self.path is None

    def load(self) -> bool:
        """Read from disk into `self.data`, keeping defaults for missing or invalid keys.
        Never raises on missing or broken files. Returns True if a valid file was loaded."""
        self.data = copy.deepcopy(balance.SAVE_DEFAULTS)
        self.error = ""
        if self.path is None:
            return False
        candidates = [self.path]
        if self.fallback_path and self.fallback_path != self.path:
            candidates.append(self.fallback_path)
        for p in candidates:
            if not os.path.isfile(p):
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    raw = json.load(f)
            except (OSError, ValueError) as e:
                self.error = f"broken save ({p}): {e}; using defaults"
                return False
            if not isinstance(raw, dict):
                self.error = f"broken save ({p}): expected a JSON object; using defaults"
                return False
            for key, default in balance.SAVE_DEFAULTS.items():
                if key in raw and _valid_for_default(default, raw[key]):
                    self.data[key] = _coerce_for_default(default, raw[key])
            self.path = p
            return True
        return False

    def save(self) -> bool:
        """Write `self.data` to disk atomically. No-op in memory. Falls back if primary path is read-only."""
        if self.path is None:
            return False
        self.error = ""
        candidates = [self.path]
        if self.fallback_path and self.fallback_path != self.path:
            candidates.append(self.fallback_path)
        last_err = ""
        for p in candidates:
            folder = os.path.dirname(os.path.abspath(p))
            tmp = p + ".tmp"
            try:
                os.makedirs(folder, exist_ok=True)
                with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(self.data, f, indent=2, sort_keys=True)
                    f.write("\n")
                os.replace(tmp, p)
                self.path = p
                return True
            except OSError as e:
                last_err = f"can't write save ({p}): {e}"
                try:
                    if os.path.isfile(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
        self.error = last_err
        return False

    def reset(self) -> None:
        self.data = copy.deepcopy(balance.SAVE_DEFAULTS)
        self.save()

    def keys(self) -> list[str]:
        return list(balance.SAVE_DEFAULTS)

    def get(self, key: str):
        if key in self.data:
            return self.data[key]
        return copy.deepcopy(balance.SAVE_DEFAULTS.get(key))

    def set(self, key: str, value):
        if key not in balance.SAVE_DEFAULTS:
            raise KeyError(key)
        default = balance.SAVE_DEFAULTS[key]
        if not _valid_for_default(default, value):
            raise ValueError(f"bad value type for {key!r}")
        self.data[key] = _coerce_for_default(default, value)
        self.save()
        return self.data[key]

    def set_text(self, key: str, raw: str):
        """`save set`: parse by the default's type. Raises KeyError / ValueError."""
        if key not in balance.SAVE_DEFAULTS:
            raise KeyError(key)
        value = parse_value(balance.SAVE_DEFAULTS[key], raw)
        self.data[key] = value
        self.save()
        return value

    def record_round(self, difficulty: str, round_reached: int) -> bool:
        """Update the best round for `difficulty` if `round_reached` beats it. Returns True if it is a new best."""
        key = best_round_key(difficulty)
        if key not in balance.SAVE_DEFAULTS or round_reached <= 0:
            return False
        prev = int(self.get(key) or 0)
        if round_reached > prev:
            self.set(key, int(round_reached))
            return True
        return False

    def lines(self) -> list[str]:
        out = []
        for key in self.keys():
            value = self.get(key)
            mark = "" if value == balance.SAVE_DEFAULTS[key] else "   (changed)"
            out.append(f"{key}: {show_value(value)}{mark}")
        return out


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def where(ctx):
        if ctx.save.in_memory:
            return "in memory, test mode never touches save.json"
        return ctx.save.path or "save.json"

    def show(ctx):
        return [f"Save ({where(ctx)}):"] + ["  " + line for line in ctx.save.lines()]

    def set_(ctx, key, value):
        try:
            got = ctx.save.set_text(key, value)
        except ValueError as e:
            raise CommandError(f"Bad value '{value}' for save key '{key}': {e}.") from None
        return f"Save {key} = {show_value(got)} ({where(ctx)})."

    def reset(ctx):
        ctx.save.reset()
        return f"Save back to the defaults ({where(ctx)})."

    reg.add("save show", show, help="what the save holds")
    reg.add("save set", set_, args=[Arg("key", CHOICE, choices=lambda ctx: list(balance.SAVE_DEFAULTS), what="save key"),
                                    Arg("value", STR, help="lists: comma-separated, no spaces (or in quotes)")],
            help="change one save value", example="save set power_hint_matches 3")
    reg.add("save reset", reset, help="every save value back to its default")
