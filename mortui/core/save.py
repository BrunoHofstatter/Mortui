"""The save (doc 12 D5, doc 13 §2, plan §2.8). Pure module: no pygame.

- Normal play uses `save.json` next to the game (fallback `%APPDATA%/Mortui/save.json` if the game folder is
  read-only). Missing or broken files fall back to `balance.SAVE_DEFAULTS` without crashing.
- If both primary and fallback saves exist, `load()` reads valid candidates and prefers the newer valid one;
  if the primary is broken/unreadable, `load()` continues to the fallback before giving defaults.
- Writes use a unique temp file + atomic replace and merge concurrent updates from disk (best rounds by max)
  so two running instances don't erase each other's best rounds.
- Test mode (and presentation mode) ALWAYS uses an in-memory `Save()` (path=None): it starts from defaults
  every launch and never reads or writes `save.json`.
Commands: `save show`, `save set <key> <value>`, `save reset` (settings keys apply at once, slice 24).
Slice 24: the settings live here too (`balance.SETTINGS`, core/settings.py); an older file gains them.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile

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


def _read_dict(path: str) -> tuple[dict | None, str]:
    """Read and type-validate a JSON save file. Returns (data_dict, error_str)."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        return None, f"broken save ({path}): {e}; using defaults"
    if not isinstance(raw, dict):
        return None, f"broken save ({path}): expected a JSON object; using defaults"
    out = copy.deepcopy(balance.SAVE_DEFAULTS)
    for key, default in balance.SAVE_DEFAULTS.items():
        if key in raw and _valid_for_default(default, raw[key]):
            out[key] = _coerce_for_default(default, raw[key])
    return out, ""


def _merge_disk(disk: dict, mem: dict, explicit: set[str]) -> dict:
    """Merge in-memory updates onto the latest disk snapshot so concurrent instances don't clobber each other."""
    merged = copy.deepcopy(disk)
    for key, default in balance.SAVE_DEFAULTS.items():
        if key in explicit:
            if key.startswith("best_round_") and isinstance(default, int):
                merged[key] = max(int(disk.get(key, 0)), int(mem.get(key, 0)))
            else:
                merged[key] = copy.deepcopy(mem[key])
        elif key.startswith("best_round_") and isinstance(default, int):
            merged[key] = max(int(disk.get(key, 0)), int(mem.get(key, 0)))
    return merged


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

    def _candidates(self) -> list[str]:
        if self.path is None:
            return []
        out = [self.path]
        if self.fallback_path and self.fallback_path != self.path:
            out.append(self.fallback_path)
        return out

    def load(self) -> bool:
        """Read valid candidate files; if both primary and fallback exist and are valid, pick the newer one
        (and merge higher best rounds). If primary is broken, continue to fallback before using defaults."""
        self.data = copy.deepcopy(balance.SAVE_DEFAULTS)
        self.error = ""
        if self.path is None:
            return False
        valid: list[tuple[float, int, str, dict]] = []
        errors: list[str] = []
        for idx, p in enumerate(self._candidates()):
            if not os.path.isfile(p):
                continue
            parsed, err = _read_dict(p)
            if parsed is None:
                errors.append(err)
                continue
            try:
                mtime = os.path.getmtime(p)
            except OSError:
                mtime = 0.0
            valid.append((mtime, -idx, p, parsed))
        if not valid:
            if errors:
                self.error = errors[0]
            return False
        # Prefer the newer valid save (tie-break: primary over fallback via -idx).
        valid.sort(reverse=True)
        chosen_path = valid[0][2]
        chosen_data = copy.deepcopy(valid[0][3])
        # Merge best rounds from any older valid candidate so no high score is lost across primary/fallback.
        for _mt, _o, _p, other in valid[1:]:
            for key, default in balance.SAVE_DEFAULTS.items():
                if key.startswith("best_round_") and isinstance(default, int):
                    chosen_data[key] = max(int(chosen_data.get(key, 0)), int(other.get(key, 0)))
        self.data = chosen_data
        self.path = chosen_path
        return True

    def save(self, merge: bool = True, explicit_keys: set[str] | None = None) -> bool:
        """Write `self.data` to disk using a unique temp file + atomic replace.
        When `merge=True`, merges with the latest valid disk snapshot first so concurrent writers don't
        overwrite each other's best rounds. Falls back if primary path is read-only."""
        if self.path is None:
            return False
        self.error = ""
        last_err = ""
        explicit = explicit_keys or set()
        for p in self._candidates():
            folder = os.path.dirname(os.path.abspath(p))
            tmp_path = None
            try:
                os.makedirs(folder, exist_ok=True)
                to_write = copy.deepcopy(self.data)
                if merge and os.path.isfile(p):
                    disk, _err = _read_dict(p)
                    if disk is not None:
                        to_write = _merge_disk(disk, to_write, explicit)
                fd, tmp_path = tempfile.mkstemp(prefix=".save_", suffix=".tmp", dir=folder)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(to_write, f, indent=2, sort_keys=True)
                    f.write("\n")
                os.replace(tmp_path, p)
                tmp_path = None
                self.data = to_write
                self.path = p
                return True
            except OSError as e:
                last_err = f"can't write save ({p}): {e}"
                if tmp_path is not None:
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
        self.error = last_err
        return False

    def reset(self) -> None:
        self.data = copy.deepcopy(balance.SAVE_DEFAULTS)
        self.save(merge=False)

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
        self.save(merge=True, explicit_keys={key})
        return self.data[key]

    def set_text(self, key: str, raw: str):
        """`save set`: parse by the default's type. Raises KeyError / ValueError."""
        if key not in balance.SAVE_DEFAULTS:
            raise KeyError(key)
        value = parse_value(balance.SAVE_DEFAULTS[key], raw)
        self.data[key] = value
        self.save(merge=True, explicit_keys={key})
        return value

    def record_round(self, difficulty: str, round_reached: int) -> bool:
        """Update the best round for `difficulty` if `round_reached` beats it. Returns True if it is a new best."""
        key = best_round_key(difficulty)
        if key not in balance.SAVE_DEFAULTS or round_reached <= 0:
            return False
        prev = int(self.get(key) or 0)
        if round_reached > prev:
            self.data[key] = int(round_reached)
            self.save(merge=True, explicit_keys={key})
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
        if key in balance.SETTINGS and hasattr(ctx, "apply_settings"):
            ctx.apply_settings((key,))                  # a setting changed this way applies at once too
        return f"Save {key} = {show_value(got)} ({where(ctx)})."

    def reset(ctx):
        ctx.save.reset()
        if hasattr(ctx, "apply_settings"):
            ctx.apply_settings()
        return f"Save back to the defaults ({where(ctx)})."

    reg.add("save show", show, help="what the save holds")
    reg.add("save set", set_, args=[Arg("key", CHOICE, choices=lambda ctx: list(balance.SAVE_DEFAULTS), what="save key"),
                                    Arg("value", STR, help="lists: comma-separated, no spaces (or in quotes)")],
            help="change one save value", example="save set power_hint_matches 3")
    reg.add("save reset", reset, help="every save value back to its default")
