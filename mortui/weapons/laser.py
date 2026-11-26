"""Laser Pistol overheat (doc 05 §3, doc 12 C5). Pure module: no pygame.

No magazine, no reserve, no reload: a heat bar instead. Heat is stored as SHOTS (not percent), so there are no
rounding errors: each shot adds 1, and the shot that brings it to `heat_shots` (7) overheats.
- After `cool_delay` s without firing, heat drops by `cool_rate` of the bar per second (50% of 7 = 3.5 shots / s).
  Only the time past the delay counts, inside the step where the delay ends too.
- Overheat = the gun is locked for `overheat_lock` s while the bar drains to 0 on screen; then it fires again
  from 0 heat.
- Cooling is a game-time rule, so it keeps going while the gun is holstered (the loadout cools every heat gun
  every step, held or not).
"""

from __future__ import annotations

import balance

EPS = 1e-9


class Heat:
    """The heat state of one heat gun. Times are game times."""

    def __init__(self):
        self.heat = 0.0                     # shots' worth of heat
        self.last_fire = -1e9
        self.locked_until: float | None = None
        self.locked_at = 0.0
        self.overheats = 0

    def locked(self, now: float) -> bool:
        return self.locked_until is not None and now < self.locked_until - balance.TIME_EPSILON


def is_heat(stats: dict) -> bool:
    return stats.get("ammo") == "heat"


def add_shot(h: Heat, stats: dict, at: float) -> bool:
    """A shot fired at `at`: +1 heat. Returns True if this shot overheated the gun."""
    h.last_fire = at
    h.heat += 1.0
    if h.heat >= stats["heat_shots"] - EPS:
        h.heat = float(stats["heat_shots"])
        h.locked_at = at
        h.locked_until = at + stats["overheat_lock"]
        h.overheats += 1
        return True
    return False


def cool(h: Heat, stats: dict, now: float, dt: float) -> bool:
    """One game step (now = the end of the step). Returns True if an overheat lock ended in this step."""
    if h.locked_until is not None:
        if now >= h.locked_until - balance.TIME_EPSILON:
            h.locked_until = None
            h.heat = 0.0
            return True
        lock = stats["overheat_lock"]
        h.heat = stats["heat_shots"] * max(0.0, (h.locked_until - now) / lock)     # drains on screen
        return False
    if h.heat <= 0.0:
        return False
    start = max(now - dt, h.last_fire + stats["cool_delay"])
    if now > start:
        h.heat = max(0.0, h.heat - stats["heat_shots"] * stats["cool_rate"] * (now - start))
    return False


def fraction(h: Heat, stats: dict) -> float:
    """0..1 of the bar (the HUD)."""
    return min(1.0, max(0.0, h.heat / stats["heat_shots"]))


def set_heat(h: Heat, stats: dict, shots: float, now: float) -> bool:
    """`heat <shots>` test tool: set the heat (as if the last shot was just fired). Reaching the bar overheats."""
    h.locked_until = None
    h.heat = max(0.0, min(float(shots), float(stats["heat_shots"])))
    h.last_fire = now
    if h.heat >= stats["heat_shots"] - EPS:
        h.heat -= 1.0
        return add_shot(h, stats, now)
    return False
