"""The Skeleton (doc 03 §2 Ranged, §5 Ranged positioning; doc 12 B3). Pure module: no pygame.

Mid-range (attack_range 8 tiles, edge to edge), Zombie speed. It follows the ground flow field until the player
is within attack_range AND in line of sight: nothing that blocks shots between them (`#`, `O`, closed doors,
plank rows; `+` doesn't). Then it stands, winds up (the back hand raises a glowing purple bone: white flash +
orange glow tell) and throws a fast, NON-homing bone at where the player is at the release
(weapons/projectiles.py; strafe sideways to make it miss). No melee: point-blank it keeps throwing.
A knife hit cancels the wind-up like any other (unless an Energy Shield takes the hit).
"""

from __future__ import annotations

import math

from mortui.creatures.base import Creature
from mortui.weapons import projectiles
from mortui.world import physics

SHOT_KIND = "bone"


class Skeleton(Creature):
    family = "skeleton"
    ranged = True
    shot_kind = SHOT_KIND

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.thrown = 0

    def melee_clear(self, world, other) -> bool:
        """Line of sight for its shot (doc 03 §5): no tile that blocks shots between it and the target's edge."""
        return shot_clear(world, self, other)

    def _resolve_attack(self, world, p, now: float) -> None:
        """End of the wind-up: throw at where the player is NOW (no leading)."""
        self.windup_start = None
        self.attack_time = now
        self.cooldown_until = now + self.cooldown
        self._set_state("attack")
        self.thrown += 1
        self.facing = math.atan2(p.y - self.y, p.x - self.x)
        shot = projectiles.fire(world, self, self.shot_kind, p.x, p.y)
        world.emit("creature", f"{self.name} throws (player {self.edge_distance(p):.2f} tiles away, edge to edge)",
                   what="attack", target=self.id, key=self.key, landed=None, shot=shot.id if shot else None,
                   x=self.x, y=self.y, angle=self.facing)

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["attacks"] = f"{self.attacks} wind-ups, {self.thrown} thrown, {self.landed} hit the player"
        return info


def shot_clear(world, c, other) -> bool:
    dx, dy = other.x - c.x, other.y - c.y
    dist = math.hypot(dx, dy)
    edge = dist - other.hitbox
    if dist < 1e-9 or edge <= 0:
        return True
    return physics.ray_tiles(world.map.blocks_shots, c.x, c.y, dx / dist, dy / dist, edge) >= edge - 1e-9
