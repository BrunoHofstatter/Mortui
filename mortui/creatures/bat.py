"""Bats (doc 03 §2 Swarm, §5 flying field; doc 12 B3). Pure module: no pygame.

Tiny, very low HP, faster than Zombies, a bit slower than Spiders; coin_mult 0.4 (packs don't inflate the
economy). 1-tile barricade opening, never shielded, never the Max Ammo carrier. They come in PACKS
(systems/rounds.py, doc 04 §3.3).
- Flying: they move with MapState.blocks_flyer (over low obstacles `+`, never through walls `#`, `O` or closed
  doors) and follow the FLYING flow field (world.flow_fly: `+` walkable, built only while bats are alive).
  Melee: the basic wind-up strike of creatures/base.py.
- Zigzag Bat: same forward speed, plus a side-to-side weave in open space (ZIGZAG_AMPLITUDE tiles wide at
  ZIGZAG_FREQUENCY Hz): a sideways velocity added on top, so its forward speed never changes. "Open space" =
  both sides of its path are free for half the weave width.
"""

from __future__ import annotations

import math

import balance
from mortui.creatures.base import Creature


class Bat(Creature):
    family = "bat"
    flies = True

    def move_blocker(self, world):
        return world.map.blocks_flyer

    def flow_of(self, world):
        return world.flow_fly


class ZigzagBat(Bat):
    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.weave_phase = (cid * 2.399963) % (2 * math.pi)     # bats of a pack don't weave in step
        self.weaving = False

    def _steer(self, world, p):
        want = super()._steer(world, p)
        self.weaving = False
        if want is None or self.steer not in ("field", "direct"):
            return want
        side = lateral(world.time, self.weave_phase, self.speed)
        if side == 0.0:
            return want
        px, py = -want[1], want[0]                      # perpendicular to the way it flies
        half = balance.ZIGZAG_AMPLITUDE / 2
        blocked = self.move_blocker(world)
        for s in (1, -1):
            if blocked(math.floor(self.x + px * half * s), math.floor(self.y + py * half * s)):
                return want                             # not in open space: straight
        self.weaving = True
        return want[0] + px * side, want[1] + py * side

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["zigzag"] = (f"{balance.ZIGZAG_AMPLITUDE:g} tiles at {balance.ZIGZAG_FREQUENCY:g} Hz · "
                          + ("weaving" if self.weaving else "straight (walls near / not chasing)"))
        return info


def lateral(now: float, phase: float, speed: float) -> float:
    """Sideways velocity as a fraction of the forward speed: the derivative of a sine weave of total width
    ZIGZAG_AMPLITUDE (offset = A/2 sin(2 pi f t + phase))."""
    if speed <= 0:
        return 0.0
    w = 2 * math.pi * balance.ZIGZAG_FREQUENCY
    return balance.ZIGZAG_AMPLITUDE / 2 * w * math.cos(w * now + phase) / speed
