"""The Splasher / Original Monster #2 ("Apothecary", doc 03 §2 Ranged, §5, doc 12 B3). Pure module: no pygame.

Long-range (attack_range 14 tiles, edge to edge), Zombie speed, 0.20 armor_pierce. Shares the Skeleton's
ranged positioning and aiming model: follows the ground flow field until within attack_range AND clear line of
sight (no `#`, `O`, closed door or plank row; `+` doesn't block), then stands, winds up (raises a glowing purple
flask) and throws a fast, non-homing flask at where the player is at release. No melee: keeps throwing at
point-blank. The flask shatters into a SPLASHER_RADIUS (1.5-tile) purple splash when it hits the player, a wall /
solid obstacle, or reaches PROJ_MAX_DISTANCE (20 tiles); the splash hurts ONLY the player, never other creatures.
"""

from __future__ import annotations

import balance
from mortui.creatures.skeleton import Skeleton

SHOT_KIND = "flask"


class Splasher(Skeleton):
    family = "splasher"
    shot_kind = SHOT_KIND

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.splashes = 0

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["attacks"] = f"{self.attacks} wind-ups, {self.thrown} thrown, {self.splashes} splashes, {self.landed} hit the player"
        info["flask"] = (f"speed {balance.SPLASHER_PROJ_SPEED:g} t/s · max {balance.PROJ_MAX_DISTANCE:g} t · "
                         f"splash r {balance.SPLASHER_RADIUS:g} t (player only)")
        return info
