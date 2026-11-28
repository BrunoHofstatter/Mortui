"""Robotic Boomerang — slice 34 (doc 05 §3, §5.1, §6.3, §7). Pure module: no pygame.

Left click throws along aim (12 tiles, 16 t/s, stops at walls/O, never at creatures) and parks (stops spinning,
no damage). Left click again recalls it at any time (20 t/s straight to the player through walls, caught on
contact). Unlimited pierce; hits each creature at most once on the way out and once on the way back.
No ammo; limited by BOOMERANG_THROW_INTERVAL (0.6 s throw-to-throw) and BOOMERANG_CATCH_DELAY (0.1 s after catch).
Switching weapons lets it finish flying/spinning/returning; replacing the weapon removes it.
- U2 Spin: right click while parked spins for 1.5 s, dealing 40% damage every 0.25 s to touching creatures.
  One spin per throw; recalling stops the spin.
- U3 Vortex: spin lasts 2.5 s and pulls non-boss creatures within 3 tiles toward it at 3 t/s (kb_resist reduces).
"""

from __future__ import annotations

import math

import balance
from mortui.systems import combat, explosions, status
from mortui.weapons.moving import PlayerShot, targets
from mortui.world import physics


class Boomerang(PlayerShot):
    def __init__(self, world, player, gun, stats: dict, sid: int):
        self.gun = gun
        self.sid = sid
        self.level = stats["level"]
        self.x, self.y = player.position
        self.dx, self.dy = math.cos(player.facing), math.sin(player.facing)
        self.limit = stats["range"]
        self.damage = stats["damage"]
        self.knockback = stats["knockback"]
        self.can_spin = "spin" in stats["uniques"]
        self.vortex = "vortex" in stats["uniques"]
        self.state = "out"
        self.state_time = 0.0
        self.distance = 0.0
        self.hit_out: set[int] = set()
        self.hit_back: set[int] = set()
        self.spun = False
        self.spin_elapsed = 0.0
        self.spin_duration = balance.BOOMERANG_VORTEX_TIME if self.vortex else balance.BOOMERANG_SPIN_TIME
        self.spin_next: dict[int, float] = {}
        self.spin_angle = math.degrees(player.facing)
        self.trail: list[tuple[float, float]] = [(self.x, self.y)]

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.BOOMERANG_RADIUS

    def _record_trail(self) -> None:
        self.trail.append((self.x, self.y))
        cap = balance.BOOMERANG_TRAIL_POINTS
        if len(self.trail) > cap:
            del self.trail[:-cap]

    def recall(self, world) -> bool:
        if self.state == "return":
            return False
        self.state = "return"
        self.state_time = 0.0
        self.spin_next.clear()
        self.trail = [(self.x, self.y)]
        world.emit("weapon", f"recall {self.describe()}", what="recall", weapon=self.gun.key, shot=self.sid,
                   x=self.x, y=self.y)
        return True

    def start_spin(self, world) -> bool:
        if self.state != "parked" or self.spun or not self.can_spin:
            return False
        self.state = "spin"
        self.state_time = 0.0
        self.spun = True
        self.spin_elapsed = 0.0
        self.spin_duration = balance.BOOMERANG_VORTEX_TIME if self.vortex else balance.BOOMERANG_SPIN_TIME
        self.spin_next.clear()
        world.emit("weapon", f"spin {self.describe()}", what="spin", weapon=self.gun.key, shot=self.sid,
                   x=self.x, y=self.y, vortex=self.vortex, duration=self.spin_duration)
        self._spin_damage(world)
        return True

    def update(self, world, dt: float) -> bool:
        self.state_time += dt
        p = world.player
        if self.state == "out":
            self.spin_angle = (self.spin_angle + balance.BOOMERANG_SPIN_DEG_S * dt) % 360.0
            left = min(balance.BOOMERANG_SPEED_OUT * dt, self.limit - self.distance)
            r = balance.BOOMERANG_RADIUS
            step, wall = physics.sweep_circle_tiles(world.map.blocks_shots, self.x, self.y, self.dx, self.dy, left, r)
            for t, cid, creature in targets(world, self.x, self.y, self.dx, self.dy, step, r):
                if cid not in self.hit_out and not (wall and t >= step):
                    hit = combat.CreatureHit(self.damage, self.gun.key, shot=self.sid, direction=(self.dx, self.dy),
                                             knockback=self.knockback, note="outbound")
                    if combat.hit_creature(world, creature, hit) is not None:
                        self.hit_out.add(cid)
            self.x += step * self.dx
            self.y += step * self.dy
            self.distance += step
            self._record_trail()
            if wall or self.distance >= self.limit - balance.TIME_EPSILON:
                self.state = "parked"
                self.state_time = 0.0
                self.trail.clear()
            return True
        if self.state == "parked":
            return True
        if self.state == "spin":
            self.spin_angle = (self.spin_angle + balance.BOOMERANG_SHRED_DEG_S * dt) % 360.0
            self.spin_elapsed += dt
            if self.vortex:
                self._vortex_pull(world, dt)
            if self.spin_elapsed >= self.spin_duration - balance.TIME_EPSILON:
                self.state = "parked"
                self.state_time = 0.0
                return True
            self._spin_damage(world)
            return True
        if self.state == "return":
            if p is None or p.dead:
                return False
            self.spin_angle = (self.spin_angle + balance.BOOMERANG_SPIN_DEG_S * dt) % 360.0
            vx, vy = p.x - self.x, p.y - self.y
            dist = math.hypot(vx, vy)
            r = balance.BOOMERANG_RADIUS
            catch_r = p.hitbox + r
            if dist <= 1e-9:
                self._catch(world, p)
                return False
            self.dx, self.dy = vx / dist, vy / dist
            travel = min(balance.BOOMERANG_SPEED_BACK * dt, dist)
            for _t, cid, creature in targets(world, self.x, self.y, self.dx, self.dy, travel, r):
                if cid not in self.hit_back:
                    hit = combat.CreatureHit(self.damage, self.gun.key, shot=self.sid, direction=(self.dx, self.dy),
                                             knockback=self.knockback, note="return")
                    if combat.hit_creature(world, creature, hit) is not None:
                        self.hit_back.add(cid)
            self.x += travel * self.dx
            self.y += travel * self.dy
            self._record_trail()
            if dist - travel <= catch_r + balance.TIME_EPSILON:
                self._catch(world, p)
                return False
            return True
        return False

    def _spin_damage(self, world) -> None:
        now = world.time
        r = balance.BOOMERANG_RADIUS
        dmg = self.damage * balance.BOOMERANG_SPIN_DAMAGE
        near = sorted(world.spatial.query(self.x, self.y, r + world.max_creature_radius), key=lambda c: c.id)
        for c in near:
            if c.dead or c.in_closet:
                continue
            if math.hypot(c.x - self.x, c.y - self.y) <= c.hitbox + r + 1e-9:
                if now >= self.spin_next.get(c.id, -1.0) - balance.TIME_EPSILON:
                    hit = combat.CreatureHit(dmg, self.gun.key, shot=self.sid, knockback=0.0, note="spin")
                    combat.hit_creature(world, c, hit)
                    self.spin_next[c.id] = now + balance.BOOMERANG_SPIN_TICK

    def _vortex_pull(self, world, dt: float) -> None:
        pr = balance.BOOMERANG_PULL_RADIUS
        near = sorted(world.spatial.query(self.x, self.y, pr + world.max_creature_radius), key=lambda c: c.id)
        for c in near:
            if c.dead or c.in_closet or status.is_boss(c) or getattr(c, "pinned", False):
                continue
            dx, dy = self.x - c.x, self.y - c.y
            dist = math.hypot(dx, dy)
            if dist <= 1e-6 or dist > pr + 1e-9:
                continue
            if not explosions.sees(world, self.x, self.y, c.x, c.y, c.hitbox):
                continue
            resist = min(max(getattr(c, "kb_resist", 0.0), 0.0), 1.0)
            step = min(dist, balance.BOOMERANG_PULL_SPEED * (1.0 - resist) * dt)
            if step <= 0:
                continue
            blocked = world.map.blocks_flyer if getattr(c, "flies", False) else world.map.blocks_player
            c.x, c.y = physics.move_circle(blocked, c.x, c.y, c.hitbox, dx / dist * step, dy / dist * step)

    def _catch(self, world, p) -> None:
        self.gun.catch_ready = world.time + balance.BOOMERANG_CATCH_DELAY
        world.emit("weapon", f"caught boomerang #{self.sid} (out {len(self.hit_out)}, back {len(self.hit_back)})",
                   what="catch", weapon=self.gun.key, shot=self.sid, x=p.x, y=p.y)

    def refresh(self, changed) -> None:
        from mortui.weapons.upgrades import level_stats
        stats = level_stats(self.gun.key, self.level)
        self.damage = stats["damage"]
        self.knockback = stats["knockback"]
        self.limit = stats["range"]
        self.spin_duration = balance.BOOMERANG_VORTEX_TIME if self.vortex else balance.BOOMERANG_SPIN_TIME

    def describe(self) -> str:
        extra = ""
        if self.state == "spin":
            extra = f", spin {max(0.0, self.spin_duration - self.spin_elapsed):.2f} s"
        elif self.spun:
            extra = " (spun)"
        return (f"boomerang #{self.sid}: {self.state}, {self.distance:.1f}/{self.limit:g} tiles, "
                f"hits {len(self.hit_out)}/{len(self.hit_back)}{extra}")


def active_for(world, gun) -> Boomerang | None:
    if world is None or gun is None:
        return None
    for s in world.moving_shots:
        if isinstance(s, Boomerang) and s.gun is gun:
            return s
    return None
