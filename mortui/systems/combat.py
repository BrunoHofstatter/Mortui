"""Combat rules. Pure module: no pygame (plan §3).

Slice 3: the damage-to-player part (doc 01 §4-§5, doc 03 §Armor pierce):
    effective_defense = defense x (1 - armor_pierce)            # pierce BEFORE the cap
    reduction         = min(effective_defense x DEFENSE_PER_POINT, MAX_DAMAGE_REDUCTION)
    final_damage      = raw_damage x tier_mult x (1 - reduction)
One hit per frame: of the hits landing in the same game step only the one with the most damage AFTER
armor counts (ties: the first one queued).
Slice 4 adds the shared "shot hits creature" function here.
"""

from __future__ import annotations

from dataclasses import dataclass

import balance


@dataclass
class Hit:
    """One attack on the player. `origin` (tiles) = where the attacker's center is (None = no push)."""
    raw: float
    source: str = "dev"                         # who hit: "zombie#17", "dev", "tech charge"...
    pierce: float = 0.0                         # armor_pierce, 0..1
    origin: tuple[float, float] | None = None
    tier_mult: float = 1.0                      # round tier damage multiplier (slice 7)
    knockback: float | None = None              # start speed of the push; None = balance.HIT_KNOCKBACK


def reduction(defense: float, pierce: float = 0.0) -> float:
    """Fraction of damage blocked."""
    effective = defense * (1.0 - min(max(pierce, 0.0), 1.0))
    return min(effective * balance.DEFENSE_PER_POINT, balance.MAX_DAMAGE_REDUCTION)


def final_damage(hit: Hit, defense: float) -> float:
    return hit.raw * hit.tier_mult * (1.0 - reduction(defense, hit.pierce))


def pick_hit(hits: list[Hit], defense: float) -> Hit | None:
    """One hit per frame: the one that deals the most after armor (the first one on a tie)."""
    best, best_dmg = None, None
    for hit in hits:
        dmg = final_damage(hit, defense)
        if best_dmg is None or dmg > best_dmg:
            best, best_dmg = hit, dmg
    return best


def hit_line(hit: Hit, defense: float, hp_before: float, hp_after: float, note: str = "") -> str:
    """The log line with the whole calculation (doc 13 §6.4)."""
    tier = f" x{hit.tier_mult:g} tier" if hit.tier_mult != 1 else ""
    pct = reduction(defense, hit.pierce) * 100
    text = (f"{hit.source} -> player: raw {hit.raw:g}{tier}, pierce {hit.pierce:g}, defense {defense:g} "
            f"({pct:.0f}%), final {final_damage(hit, defense):.2f}, hp {hp_before:g}->{round(hp_after, 3):g}")
    return text + (f" ({note})" if note else "")
