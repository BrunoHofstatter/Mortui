"""The Zombie & Poison Zombie (doc 03 §2, §4, doc 12 B3). Pure module: no pygame.

- Zombie: the backbone of every wave: slower than the player's walk (0.75x), dangerous when crowds corner and
  body-block you. It plays like the basic melee chaser of creatures/base.py (wind-up, dodge rule, cooldown);
  its look is a part rig (body, head, 2 arms + hands; arms bob out of step while walking; wind-up white flash +
  orange glow), drawn by render/rigs.py from balance.CREATURE_RIGS["zombie"].
- Poison Zombie (slice 29): same melee chaser with lighter direct damage (2.5 x tier) whose landing melee hits
  apply poison to the player (POISON_TICK_DAMAGE x tier every POISON_TICK_INTERVAL for POISON_DURATION, refreshed
  on re-hit without stacking, resets regen, no i-frames or knockback).
"""

from __future__ import annotations

import balance
from mortui.creatures.base import Creature
from mortui.systems.combat import Hit


class Zombie(Creature):
    family = "zombie"


class BabyZombie(Zombie):
    family = "baby_zombie"
    dropped = False


class CarrierZombie(Zombie):
    family = "carrier_zombie"

    def die(self, world, cause):
        if self.dead:
            return
        closet = self.barricade
        super().die(world, cause)
        from mortui.creatures import registry
        for _ in range(balance.CARRIER_BABIES):
            baby = registry.spawn(world, "baby_zombie", self.x, self.y, origin=self.name,
                                  barricade=closet, tier=(self.tier_hp, self.tier_dmg))
            baby.dropped = True


class PoisonZombie(Zombie):
    family = "poison_zombie"

    def _melee_hit(self, s: dict) -> Hit:
        return Hit(s["damage"], self.name, s["armor_pierce"], (self.x, self.y), self.tier_dmg,
                   kind="melee", sender=self.id, sender_ref=self, poison=True)

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["poison"] = (f"{balance.POISON_TICK_DAMAGE * self.tier_dmg:g}/tick every "
                          f"{balance.POISON_TICK_INTERVAL:g} s for {balance.POISON_DURATION:g} s (refreshes)")
        return info
