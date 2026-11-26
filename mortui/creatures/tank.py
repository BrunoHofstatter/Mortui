"""The Tank, Original Monster #1 "Taxidermy Chimera" (doc 03 §2 Tank, doc 12 B3). Pure module: no pygame.

Very slow (0.55x), very high HP, heavy melee damage with armor_pierce, high knockback resistance (kb_resist:
combat.knockback_speed scales every push down) and it breaks planks much faster (plank_time 0.5 s). All of
that is its stats row (balance.ENEMIES["tank"]) on the basic melee chaser of creatures/base.py (wind-up,
dodge rule, cooldown). It is DRAWN bigger than its hitbox (a stuffed bear body, boar head with tusks and
antlers, stitches: CREATURE_RIGS["tank"]) but keeps the normal 1.6-tile hitbox and 2-tile barricade
footprint, so it never stalls on 2-wide barricades or narrow furniture paths.
"""

from __future__ import annotations

from mortui.creatures.base import Creature


class Tank(Creature):
    family = "tank"
