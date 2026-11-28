"""Weapon upgrade levels (doc 05 §6.1-§6.3). Pure module: no pygame.

Every weapon has 3 upgrades in a fixed order, U1 -> U2 -> U3 (`balance.WEAPONS[key]["upgrades"]`). A weapon's
`level` is 0..3; its EFFECTIVE stats are the base row with the levels up to it applied in order:
- the general part (damage at every step, total ammo at U1 / U3, magazine at U2; heat shots, knockback or battery for
  the special weapons). "total" = magazine + reserve, so a refilled gun gets reserve = total - magazine;
- the unique part: U2 = effect A, U3 = effect B (A stays). `uniques` lists them in order. Only the uniques in
  BUILT_UNIQUES do anything yet; the others are still sold with their general part (plan §2.6, slices 27-28).
Read live (never cached), so F5 and tests that change balance.WEAPONS see the new numbers at once.

Plain functions: level_stats(key, level), uniques(key, level), unique_at(key, tier), built_unique(key, tier),
damage_step(base, tier) (base x UPGRADE_DAMAGE_MULTS rounded up: what the tables in doc 05 §6.2 follow).
"""

from __future__ import annotations

import math

import balance
from mortui.weapons import uniques as _uniques

MAX_LEVEL = 3

# Every unique effect of all 14 built weapons is now built (slice 21: Pistol / Knife; slice 27: Shotgun / Sniper /
# Rifle / Rainbow; slice 28: Ray Gun / Laser / Hammer / Saber; slices 31-34: Pulse / Slime / Tech Charge / Boomerang).
BUILT_UNIQUES = frozenset({"double_barrel", "full_second", "light_feet", "stab", "charge", "recall", "fire",
                           "spreading_fire", "mini_charge", "double_blast", "spin", "vortex"}) | _uniques.BUILT


def rows(key: str) -> tuple:
    return balance.WEAPONS[key].get("upgrades", ())


def max_level(key: str) -> int:
    return min(MAX_LEVEL, len(rows(key)))


def level_stats(key: str, level: int = 0) -> dict:
    """The weapon's stats at upgrade `level` (0 = base): a fresh dict every call."""
    base = balance.WEAPONS[key]
    out = {k: v for k, v in base.items() if k != "upgrades"}
    has_mag = out["type"] == "gun" and out.get("ammo", "mag") == "mag"
    total = (base.get("magazine") or 0) + (base.get("reserve") or 0)
    found = []
    for row in rows(key)[:max(0, int(level))]:
        for field, value in row.items():
            if field == "unique":
                found.append(value)
            elif field == "total":
                total = value
            else:
                out[field] = value
    if has_mag:
        out["reserve"] = max(0, total - out["magazine"])
    out["level"] = max(0, min(int(level), max_level(key)))
    out["uniques"] = tuple(found)
    return out


def uniques(key: str, level: int) -> tuple[str, ...]:
    return level_stats(key, level)["uniques"]


def unique_at(key: str, tier: int) -> str | None:
    """The unique effect bought with upgrade `tier` (1..3); None for U1 (general only)."""
    r = rows(key)
    if not 1 <= tier <= len(r):
        return None
    return r[tier - 1].get("unique")


def built_unique(key: str, tier: int) -> bool:
    """Does upgrade `tier` do everything its text promises? U1 always (general only); U2 / U3 only if their unique
    effect is built (else the panel shows the general-only text and the buy logs `stand-in upgrade`)."""
    u = unique_at(key, tier)
    return u is None or u in BUILT_UNIQUES


def damage_step(base: float, tier: int) -> int:
    """base x UPGRADE_DAMAGE_MULTS[tier - 1], rounded UP to a whole number (doc 05 §6.1). The tiny epsilon keeps a
    float product like 150 x 1.34 = 201.00000000000003 at 201."""
    return math.ceil(base * balance.UPGRADE_DAMAGE_MULTS[tier - 1] - 1e-9)


def general_changes(key: str, tier: int) -> dict:
    """What upgrade `tier` changes in the general part (panel / log): {field: (before, after)}."""
    before, after = level_stats(key, tier - 1), level_stats(key, tier)
    out = {}
    for field in ("damage", "magazine", "reserve", "heat_shots", "knockback", "battery"):
        if before.get(field) != after.get(field):
            out[field] = (before.get(field), after.get(field))
    return out
