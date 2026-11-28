"""Tech Charge ("C4") — slice 33 (doc 05 §3, §5.1, §6.3, §7). Pure module: no pygame.

Left click throws a charge toward the mouse point (stopping at the click point, a shot-blocking wall/O, or
C4_THROW_RANGE 20 tiles; passes over `+` and creatures). Right click while holding the Tech Charge detonates
all landed charges at once (no mid-air blasts). Switching weapons leaves placed charges where they are; replacing
the Tech Charge removes them.
- U2 Mini charge: up to 2 charges out; the 2nd throw (after fire_interval 0.5 s) is a mini charge (50% damage,
  50% self-damage = 4 HP, radius 2). Hand shows the detonator once max charges are out.
- U3 Double blast: each charge (mini included) explodes twice; 2nd right click allowed >= C4_SECOND_BLAST_DELAY
  (0.5 s) after the 1st. Next throw waits fire_interval after the last blast.
"""

from __future__ import annotations

import math

import balance
from mortui.systems import explosions, perks
from mortui.weapons.moving import PlayerShot
from mortui.world import physics


class TechCharge(PlayerShot):
    def __init__(self, world, player, gun, stats: dict, sid: int, mini: bool = False):
        self.gun = gun
        self.sid = sid
        self.level = stats["level"]
        self.mini = bool(mini)
        self.x, self.y = player.position
        self.start_x, self.start_y = player.position
        aim = player.forced_aim if player.forced_aim is not None else player.intent.aim
        if aim is not None:
            vx, vy = aim[0] - self.x, aim[1] - self.y
            dist = math.hypot(vx, vy)
            if dist > 1e-9:
                self.dx, self.dy = vx / dist, vy / dist
                self.target_dist = min(dist, stats["range"])
            else:
                self.dx, self.dy = math.cos(player.facing), math.sin(player.facing)
                self.target_dist = 0.0
        else:
            self.dx, self.dy = math.cos(player.facing), math.sin(player.facing)
            self.target_dist = stats["range"]
        self.angle = math.atan2(self.dy, self.dx)
        self.distance = 0.0
        self.state = "fly"
        self.state_time = 0.0
        self.landed_at: float | None = None
        self.damage = stats["damage"]
        self.knockback = stats["knockback"]
        self.double_blast = "double_blast" in stats["uniques"]
        self.blasts_left = 2 if self.double_blast else 1
        self.next_blast = -1.0
        self.last_blast_at = -1.0
        if self.target_dist <= balance.TIME_EPSILON:
            self._land(world)

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def facing(self) -> float:
        return self.angle

    @property
    def hitbox(self) -> float:
        return balance.C4_HITBOX_RADIUS

    @property
    def radius(self) -> float:
        return balance.C4_MINI_RADIUS if self.mini else balance.C4_RADIUS

    @property
    def effective_damage(self) -> float:
        return self.damage * (balance.C4_MINI_SCALE if self.mini else 1.0)

    @property
    def effective_self_damage(self) -> float:
        return balance.C4_SELF_DAMAGE * (balance.C4_MINI_SCALE if self.mini else 1.0)

    @property
    def effective_knockback(self) -> float:
        return self.knockback * (balance.C4_MINI_SCALE if self.mini else 1.0)

    @property
    def arc_frac(self) -> float:
        """0..1 flight progress for visual parabolic arc (0 when landed)."""
        if self.state != "fly" or self.target_dist <= balance.TIME_EPSILON:
            return 0.0
        return max(0.0, min(1.0, self.distance / self.target_dist))

    def can_detonate(self, now: float) -> bool:
        return self.state == "landed" and self.blasts_left > 0 and now >= self.next_blast - balance.TIME_EPSILON

    def _land(self, world) -> None:
        if self.state == "landed":
            return
        self.state = "landed"
        self.state_time = 0.0
        self.landed_at = world.time
        world.emit("weapon", self.describe(), what="land", weapon=self.gun.key, shot=self.sid,
                   x=self.x, y=self.y, mini=self.mini)

    def update(self, world, dt: float) -> bool:
        self.state_time += dt
        if self.blasts_left <= 0:
            return False
        if self.state == "landed":
            return True
        left = min(balance.C4_THROW_SPEED * dt, self.target_dist - self.distance)
        if left <= balance.TIME_EPSILON:
            self._land(world)
            return True
        step, wall = physics.sweep_circle_tiles(world.map.blocks_shots, self.x, self.y, self.dx, self.dy,
                                                left, balance.C4_HITBOX_RADIUS)
        self.x += step * self.dx
        self.y += step * self.dy
        self.distance += step
        if wall or self.distance >= self.target_dist - balance.TIME_EPSILON:
            self._land(world)
        return True

    def detonate(self, world) -> dict:
        out = explosions.explode(
            world, self.x, self.y, self.radius, self.gun.key,
            player_damage=self.effective_self_damage, pierce=0.0, tier=1.0,
            creature_damage=self.effective_damage, creature_knockback=self.effective_knockback,
            pays=True, style="player",
            player_knockback=self.effective_knockback * balance.C4_SELF_PUSH_MULT,
            shot=self.sid, hit_dummies=True,
        )
        self.blasts_left -= 1
        self.last_blast_at = world.time
        self.next_blast = world.time + balance.C4_SECOND_BLAST_DELAY
        world.emit("weapon", f"detonate {self.describe()} ({len(out['creatures'])} hit)", what="detonate",
                   weapon=self.gun.key, shot=self.sid, x=self.x, y=self.y, radius=self.radius, mini=self.mini,
                   blasts_left=self.blasts_left, hits=len(out["creatures"]))
        return out

    def refresh(self, changed) -> None:
        from mortui.weapons.upgrades import level_stats
        stats = level_stats(self.gun.key, self.level)
        self.damage = stats["damage"]
        self.knockback = stats["knockback"]

    def describe(self) -> str:
        kind = "mini charge" if self.mini else "charge"
        return (f"{kind} #{self.sid}: {self.state} at {self.x:.1f},{self.y:.1f}, r {self.radius:g}, "
                f"blasts {self.blasts_left}")


def max_placed(stats: dict) -> int:
    return balance.C4_U2_MAX_PLACED if "mini_charge" in stats["uniques"] else balance.C4_MAX_PLACED


def active_for(world, gun) -> list[TechCharge]:
    return [s for s in world.moving_shots if isinstance(s, TechCharge) and s.gun is gun and s.blasts_left > 0]


def show_detonator(world, gun) -> bool:
    """True when the player's hand should show the remote detonator instead of a charge block."""
    if world is None or gun is None or gun.key != "tech_charge":
        return False
    active = active_for(world, gun)
    if not active:
        return False
    from mortui.weapons import upgrades
    s = upgrades.level_stats(gun.key, gun.level)
    inf = bool(world.player is not None and getattr(world.player, "weapons", None) is not None
               and world.player.weapons.infammo)
    return len(active) >= max_placed(s) or (gun.reserve <= 0 and not inf)


def next_detonate_time(world, gun) -> float | None:
    """Earliest game time a landed charge of `gun` can detonate (None if none are landed)."""
    times = [c.next_blast for c in active_for(world, gun) if c.state == "landed"]
    return min(times) if times else None


def detonate_all(world, p, gun, anchor: float) -> list[dict]:
    """Detonate every landed, ready charge belonging to `gun`. Updates `gun.next_fire`."""
    from mortui.weapons import upgrades
    now = world.time
    ready = [c for c in active_for(world, gun) if c.can_detonate(now)]
    if not ready:
        return []
    results = [c.detonate(world) for c in ready]
    world.moving_shots[:] = [s for s in world.moving_shots if not (isinstance(s, TechCharge) and s.blasts_left <= 0)]
    s = upgrades.level_stats(gun.key, gun.level)
    gun.next_fire = max(gun.next_fire, anchor + perks.fire_interval(p, s["fire_interval"]))
    p.weapons.last = {
        "pellets": len(results),
        "hits": sum(len(r["creatures"]) for r in results),
        "mult": 1.0,
        "rear": False,
        "damage": sum(c.effective_damage * len(r["creatures"]) for c, r in zip(ready, results)),
    }
    return results
