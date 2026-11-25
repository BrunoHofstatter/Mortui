"""The stand-in (plan §2.6): a creature whose own behavior isn't built yet. Pure module: no pygame.

It is the basic melee chaser of creatures/base.py with ITS OWN stats from balance.ENEMIES (HP, speed,
damage, hitbox, plank time, coin mult), drawn as a labeled circle of its hitbox. So every creature key can
spawn from slice 5 on and all 20 rounds can be played from slice 7; each creature slice replaces one
stand-in with the real thing (registered in creatures/registry.py).
Rows without a cooldown (the Bombers' fuse) attack again after STANDIN_COOLDOWN. Its melee reach is the
row's attack_range capped at STANDIN_MAX_REACH, so the ranged ones (Skeleton 8, Splasher 14) walk up and
strike instead of hitting from projectile range.
"""

from __future__ import annotations

import balance
from mortui.creatures.base import Creature


class StandIn(Creature):
    family = "standin"

    @property
    def reach(self) -> float:
        return min(self.stats["attack_range"], balance.STANDIN_MAX_REACH)
