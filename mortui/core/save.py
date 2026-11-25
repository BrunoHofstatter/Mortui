"""The save (doc 12 D5, doc 13 §2). Pure module: no pygame.

Slice 2: the IN-MEMORY save. Test mode uses it always: it starts from balance.SAVE_DEFAULTS every launch
and never reads or writes save.json, so tests never burn the power hint counter, the hints seen or a best
round. Normal play uses it too until slice 9 adds the file (save.json next to the exe, defaults on a
missing or broken file).
Commands: `save show`, `save set <key> <value>`, `save reset`.
"""

from __future__ import annotations

import copy

import balance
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


def show_value(value) -> str:
    if isinstance(value, list):
        return ", ".join(value) if value else "(none)"
    return str(value)


class Save:
    """In-memory save. Values are copied, so changing one never changes balance.SAVE_DEFAULTS."""

    in_memory = True

    def __init__(self):
        self.data: dict = {}
        self.reset()

    def reset(self) -> None:
        self.data = copy.deepcopy(balance.SAVE_DEFAULTS)

    def keys(self) -> list[str]:
        return list(balance.SAVE_DEFAULTS)

    def get(self, key: str):
        if key in self.data:
            return self.data[key]
        return copy.deepcopy(balance.SAVE_DEFAULTS.get(key))

    def set_text(self, key: str, raw: str):
        """`save set`: parse by the default's type. Raises KeyError / ValueError."""
        if key not in balance.SAVE_DEFAULTS:
            raise KeyError(key)
        value = parse_value(balance.SAVE_DEFAULTS[key], raw)
        self.data[key] = value
        return value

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
        return "in memory, test mode never touches save.json" if ctx.save.in_memory else "save.json"

    def show(ctx):
        return [f"Save {where(ctx)}:"] + ["  " + line for line in ctx.save.lines()]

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
