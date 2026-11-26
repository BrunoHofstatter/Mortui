"""Bomb Skeleton & Volatile Bomb Skeleton (doc 03 §2 Hazards, doc 12 B3, B7). Pure module: no pygame.

Small skeletons running at the player with a lit bomb (1.55x: faster than your sprint), 1-tile barricade
opening, low HP, no Energy Shield, never the Max Ammo carrier.
- Fuse on contact: when the player comes within the trigger range (attack_range 1.5 tiles, EDGE to edge, with a
  clear melee line) the bomb starts a `windup` (0.3 s) flashing fuse. It KEEPS CHASING at full speed during the
  fuse (state "fuse") and explodes wherever it is when the fuse ends: walking away doesn't beat it.
- The knife beats it: a knife hit (`interrupts`) cancels the fuse and knocks the bomber away (unless an Energy
  Shield took the hit, which never happens here). It can light a new fuse when it gets back in range.
- The blast (systems/explosions.py): BOMB_RADIUS tiles with line of sight; the player takes `damage` with the
  row's armor_pierce (hidden round scaling too); nearby creatures take BOMB_FRIENDLY_DAMAGE (x the round's HP
  scale) + BOMB_FRIENDLY_KNOCKBACK, paying no coins. The bomber dies in its own blast (pays nothing).
- Bomb Skeleton: killing it before the fuse ends defuses it (no blast). Volatile: it ALSO explodes when killed
  (chains through other Volatiles). Dev kills (`kill`, `killall`, `endround`) never explode.
"""

from __future__ import annotations

import math

import balance
from mortui.creatures.base import Creature
from mortui.systems import explosions, status


class BombSkeleton(Creature):
    family = "bomber"
    volatile = False

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.fuse_start: float | None = None
        self.exploded = False
        self.fuses = self.cancelled = 0

    @property
    def hold_reach(self) -> float:
        return 0.0                           # presses on into the player

    def can_reach(self, world, other) -> bool:
        return False                         # no melee strike: the fuse is its attack (update)

    def fuse_left(self, now: float) -> float:
        if self.fuse_start is None:
            return 0.0
        return max(0.0, self.fuse_start + self.stats["windup"] - now)

    def windup_left(self, now: float) -> float:
        return self.fuse_left(now)

    def update(self, world, dt: float) -> None:
        super().update(world, dt)
        if self.dead:
            return
        now = world.time
        if status.stunned(self, now):
            return                           # a stun cancelled the fuse (on_stun); no new one while stunned
        if self.fuse_start is not None:
            if now >= self.fuse_start + self.stats["windup"] - balance.TIME_EPSILON:
                self.explode(world, "fuse")
            return
        p = world.player
        active = world.ai_on and p is not None and not p.dead and not p.notarget
        pushed = math.hypot(self.kbx, self.kby) > balance.CREATURE_KNOCKBACK_STOP
        if (active and not pushed and self.barricade is None
                and self.edge_distance(p) <= self.reach and self.melee_clear(world, p)):
            self.fuse_start = now
            self.fuses += 1
            self.attacks += 1
            self._set_state("fuse")
            world.emit("creature", f"{self.name} lights its fuse ({self.stats['windup']:g} s, player "
                                   f"{self.edge_distance(p):.2f} tiles away)", what="fuse", target=self.id, key=self.key,
                       x=self.x, y=self.y)

    def interrupt(self, world, source: str) -> None:
        if self.fuse_start is not None and not self.dead:
            self.fuse_start = None
            self.cancelled += 1
            self._set_state("walk")
            world.emit("creature", f"{self.name} fuse cancelled by {source}", what="interrupt", target=self.id,
                       key=self.key)
            return
        super().interrupt(world, source)

    def explode(self, world, why: str) -> None:
        """The blast where it stands; it dies in it."""
        if self.exploded:
            return
        self.exploded = True
        self.fuse_start = None
        s = self.stats
        world.emit("creature", f"{self.name} explodes ({why})", what="explode", target=self.id, key=self.key,
                   x=self.x, y=self.y)
        out = explosions.explode(world, self.x, self.y, balance.BOMB_RADIUS, self.name, player_damage=s["damage"],
                                 pierce=s["armor_pierce"], tier=self.tier_dmg,
                                 creature_damage=balance.BOMB_FRIENDLY_DAMAGE * self.tier_hp,
                                 creature_knockback=balance.BOMB_FRIENDLY_KNOCKBACK, pays=False, exclude=self.id)
        self.landed += 1 if out["player"] is not None else 0
        if not self.dead:
            self.hp = 0.0
            self.die(world, "its own blast")
            world.emit("kill", f"{self.name} killed by its own blast", target=self.id, weapon="own blast",
                       look=self.look, family=self.family, x=self.x, y=self.y)

    def die(self, world, cause: str) -> None:
        if self.dead:
            return
        fusing = self.fuse_start is not None
        super().die(world, cause)
        self.fuse_start = None
        if self.volatile and not self.exploded and not self.dev_killed:
            self.explode(world, f"killed by {cause}")
        elif fusing and not self.exploded:
            world.emit("creature", f"{self.name} defused: killed during its fuse", what="defused", target=self.id,
                       key=self.key)

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["attack"] = (f"fuse {self.stats['windup']:g} s at {self.reach:g} tiles (edge to edge) · blast "
                          f"{balance.BOMB_RADIUS:g} tiles" + (" · VOLATILE (explodes when killed)" if self.volatile else ""))
        info["attacks"] = f"{self.fuses} fuses, {self.cancelled} cancelled, {self.landed} blasts hit the player"
        if now is not None:
            info["windup left"] = f"fuse {self.fuse_left(now):.2f} s"
        return info


class VolatileBomber(BombSkeleton):
    volatile = True
