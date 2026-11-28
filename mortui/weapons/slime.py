"""Slime balls spend a single travel budget across swept wall reflections and creature hits."""
import math

import balance
from mortui.systems import combat, status
from mortui.weapons.moving import PlayerShot, targets
from mortui.world import physics


def contact_normal(blocked, x, y, dx, dy, radius):
    """At first circle/tile contact sum distinct incoming face or rounded-corner normals.
    Simultaneous perpendicular face hits reverse both velocity components."""
    normals = set()
    for ty in range(math.floor(y - radius) - 1, math.floor(y + radius) + 2):
        for tx in range(math.floor(x - radius) - 1, math.floor(x + radius) + 2):
            if not blocked(tx, ty):
                continue
            nx = x - min(max(x, tx), tx + 1)
            ny = y - min(max(y, ty), ty + 1)
            length = math.hypot(nx, ny)
            if 0 < length <= radius + balance.TIME_EPSILON and dx * nx + dy * ny < 0:
                normals.add((nx / length, ny / length))
    if len(normals) > 1:
        return -dx, -dy
    return next(iter(normals), None)


class SlimeBall(PlayerShot):
    state = "fly"

    @property
    def position(self):
        return self.x, self.y

    @property
    def hitbox(self):
        return balance.SLIME_RADIUS

    def __init__(self, player, gun, stats, sid):
        self.gun, self.sid = gun, sid
        self.x, self.y = player.position
        self.dx, self.dy = math.cos(player.facing), math.sin(player.facing)
        self.level = stats["level"]
        self.direct_damage = stats["damage"]
        self.limit = stats["range"]
        self.distance = 0.0
        self.bounces = 0
        self.path = [player.position]

    def refresh(self, changed):
        from mortui.weapons.upgrades import level_stats
        stats = level_stats(self.gun.key, self.level)
        self.direct_damage, self.limit = stats["damage"], stats["range"]

    def update(self, world, dt):
        self.state_time += dt
        left = min(balance.SLIME_SPEED * dt, self.limit - self.distance)
        r = balance.SLIME_RADIUS
        blocked = world.map.blocks_shots
        while left > 0:
            step, wall = physics.sweep_circle_tiles(blocked, self.x, self.y, self.dx, self.dy, left, r)
            hits = targets(world, self.x, self.y, self.dx, self.dy, step, r)
            if hits and (not wall or hits[0][0] < step):
                self.land(world, hits[0][2])
                return False
            self.x += step * self.dx
            self.y += step * self.dy
            self.distance += step
            left -= step
            if not wall:
                break
            if self.bounces >= balance.SLIME_MAX_BOUNCES:
                return False
            normal = contact_normal(blocked, self.x, self.y, self.dx, self.dy, r)
            if normal is None:  # e.g. a door closed around the ball
                return False
            nx, ny = normal
            dot = self.dx * nx + self.dy * ny
            self.dx -= 2 * dot * nx
            self.dy -= 2 * dot * ny
            self.bounces += 1
            self.path.append((self.x, self.y))
            self.x += nx * balance.TIME_EPSILON
            self.y += ny * balance.TIME_EPSILON
            world.emit("weapon", self.describe(), what="bounce", weapon=self.gun.key, shot=self.sid,
                       bounces=self.bounces, ignited=self.level >= 2, x=self.x, y=self.y)
        return self.distance < self.limit - balance.TIME_EPSILON

    def land(self, world, creature):
        row = balance.SLIME_DAMAGE[self.level]
        index = min(self.bounces, len(row) - 1)
        damage = row[index] if index else self.direct_damage
        hit = combat.CreatureHit(damage, self.gun.key, shot=self.sid, direction=(self.dx, self.dy),
                                 note=f"{self.bounces} bounces")
        result = combat.hit_creature(world, creature, hit)
        if self.level >= 2 and index and result and result.removed > 0 and not result.killed:
            status.ignite(world, creature, balance.SLIME_BURN_DPS[index], spread=self.level >= 3)

    def describe(self):
        return f"slime #{self.sid}: {self.bounces} bounces, {self.distance:.1f}/{self.limit:g} tiles"
