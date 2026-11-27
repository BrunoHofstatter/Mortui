"""Settings (doc 12 D4, slice 24). Pure module: no pygame.

The settings are save keys (`balance.SETTINGS`, defaults in `balance.SAVE_DEFAULTS`): a 0..1 number is a volume
slider, True / False is a toggle. Every way in (the Settings page, `settings set`, `save set`) goes through `set()`,
which clamps, snaps volumes to `SETTING_VOLUME_STEP` and writes the save only when the value really changes.
The App applies them (`App.apply_settings`: audio volumes, fullscreen, shake, FPS counter, hints).
"""

from __future__ import annotations

import balance

_TRUE = ("true", "on", "yes", "1")
_FALSE = ("false", "off", "no", "0")


def keys() -> tuple[str, ...]:
    return tuple(balance.SETTINGS)


def is_volume(key: str) -> bool:
    default = balance.SAVE_DEFAULTS.get(key)
    return isinstance(default, float)


def snap(value: float) -> float:
    """A volume clamped to 0..1 and snapped to the step (0.05 -> 20 steps). Rounded so 0.1 + 0.2 shows 30%."""
    step = float(balance.SETTING_VOLUME_STEP)
    v = max(0.0, min(1.0, float(value)))
    return round(max(0.0, min(1.0, round(v / step) * step)), 4)


def clean(key: str, value):
    """Any stored value -> a valid one: volumes snapped into 0..1, toggles as bool. Bad types -> the default."""
    default = balance.SAVE_DEFAULTS[key]
    if is_volume(key):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:   # NaN
            return snap(default)
        return snap(value)
    if isinstance(value, bool):
        return value
    return bool(default)


def get(save, key: str):
    return clean(key, save.get(key))


def values(save) -> dict:
    return {k: get(save, k) for k in keys()}


def step(key: str, value, direction: int):
    """One step: volumes +/- SETTING_VOLUME_STEP (direction > 0 = louder), toggles flip."""
    if is_volume(key):
        return snap(clean(key, value) + (1 if direction > 0 else -1) * float(balance.SETTING_VOLUME_STEP))
    return not clean(key, value)


def parse(key: str, raw: str):
    """Command text -> a value: volumes '0.5', '50%' or '50' (above 1 = percent); toggles on / off / true / false."""
    text = raw.strip().lower()
    if is_volume(key):
        pct = text.endswith("%")
        try:
            v = float(text.rstrip("%"))
        except ValueError:
            raise ValueError("expected a volume like 0.5 or 50%") from None
        if pct or v > 1:
            v /= 100.0
        if not 0 <= v <= 1:
            raise ValueError("a volume goes from 0 to 1 (0% to 100%)")
        return snap(v)
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise ValueError("expected on or off")


def set(save, key: str, value) -> tuple[object, bool]:
    """Change one setting. Returns (the stored value, changed?). Writes the save only on a real change."""
    if key not in keys():
        raise KeyError(key)
    new = clean(key, value)
    old = get(save, key)
    if new == old and save.get(key) == new:
        return new, False
    save.set(key, new)
    return new, new != old


def reset(save) -> list[str]:
    """Every setting back to its default (the rest of the save stays). Returns the keys that changed."""
    changed = []
    for key in keys():
        _v, did = set(save, key, balance.SAVE_DEFAULTS[key])
        if did:
            changed.append(key)
    return changed


def show(key: str, value) -> str:
    """Dev text (commands, panel): 50% / on / off."""
    if is_volume(key):
        return f"{round(clean(key, value) * 100)}%"
    return "on" if clean(key, value) else "off"


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, STR, Arg, CommandError

    def where(ctx) -> str:
        return "in memory (test mode)" if ctx.save.in_memory else (ctx.save.path or "save.json")

    def show_all(ctx):
        out = [f"Settings ({where(ctx)}):"]
        for key, value in values(ctx.save).items():
            mark = "" if value == clean(key, balance.SAVE_DEFAULTS[key]) else "   (changed)"
            out.append(f"  {key}: {show(key, value)}{mark}")
        return out

    def set_(ctx, key, value):
        try:
            v = parse(key, value)
        except ValueError as e:
            raise CommandError(f"Bad value '{value}' for setting '{key}': {e}.") from None
        got = ctx.change_setting(key, v, source="command")
        return f"Setting {key} = {show(key, got)} (applied, saved {where(ctx)})."

    def reset_(ctx):
        changed = ctx.reset_settings(source="command")
        return f"Settings back to the defaults ({len(changed)} changed: {', '.join(changed) or 'none'})."

    def fullscreen(ctx, state=None):
        on = (not get(ctx.save, "fullscreen")) if state is None else state == "on"
        ctx.change_setting("fullscreen", on, source="command")
        return f"{'Fullscreen' if on else 'Window'} (window {ctx.screen.window_size()[0]} x {ctx.screen.window_size()[1]})."

    def expect(ctx, key, value):
        try:
            want = parse(key, value)
        except ValueError as e:
            raise CommandError(f"Bad value '{value}' for setting '{key}': {e}.") from None
        got = get(ctx.save, key)
        if got != want:
            raise CommandError(f"settings expect: {key} is {show(key, got)}, expected {show(key, want)}.")
        return f"settings expect: {key} is {show(key, got)} (ok)."

    from mortui.core.commands import ONOFF
    reg.add("settings expect", expect, args=[Arg("key", CHOICE, choices=lambda ctx: list(keys()), what="setting"),
                                             Arg("value", STR)],
            help="test tool: fail (an error) unless the setting has this value", example="settings expect fps on")
    reg.add("settings", show_all, help="every setting (volumes, fullscreen, hints, shake, FPS) and where it's saved")
    reg.add("settings set", set_, args=[Arg("key", CHOICE, choices=lambda ctx: list(keys()), what="setting"),
                                        Arg("value", STR, help="volumes 0.5 or 50%; toggles on / off")],
            help="change a setting like the Settings page does (applied at once, saved)",
            example="settings set volume_music 30%")
    reg.add("settings reset", reset_, help="every setting back to its default (best rounds and hints stay)")
    reg.add("fullscreen", fullscreen, args=[Arg("state", ONOFF, optional=True)],
            help="fullscreen on / off (the Display setting; saved)", example="fullscreen on")
