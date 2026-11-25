"""The Zombie (doc 03 §2, doc 12 B3). Pure module: no pygame.

The backbone of every wave: slower than the player's walk (0.75x), dangerous when crowds corner and
body-block you. It plays exactly like the basic melee chaser of creatures/base.py (wind-up, dodge rule,
cooldown); what makes it a Zombie is its stats row (balance.ENEMIES["zombie"]) and its look: a part rig
(body, head, 2 arms + hands; arms bob out of step while walking; wind-up white flash + orange glow),
drawn by render/rigs.py from balance.CREATURE_RIGS["zombie"].
"""

from __future__ import annotations

from mortui.creatures.base import Creature


class Zombie(Creature):
    family = "zombie"
