"""Swept player projectiles. Distances are in tiles and direction vectors are normalized."""
import math

import balance
from mortui.systems import combat
from mortui.weapons.hitscan import ray_circle
from mortui.world import physics


def targets(world, x, y, dx, dy, distance, radius=0.0):
    """Contacts along one unobstructed segment, nearest first with stable ties."""
    nearby = world.spatial.query_segment(x, y, x + dx * distance, y + dy * distance,
                                         world.max_creature_radius + radius)
    hits = []
    for c in nearby:
        if c.dead or c.in_closet:
            continue
        t = ray_circle(x, y, dx, dy, c.x, c.y, c.hitbox + radius)
        if t is not None and t <= distance:
            hits.append((t, c.id, c))
    return sorted(hits)


class PlayerShot:
    """Common read-only object interface for renderers and diagnostics."""
    state_time = 0.0

    @property
    def look(self):
        return self.gun.key

    @property
    def facing(self):
        return math.atan2(self.dy, self.dx)

    def debug_info(self, now=None):
        return {"shot": self.sid, "look": self.look, "state": self.state, "position": self.position,
                "state_time": self.state_time, "flight": self.describe()}


class Pulse(PlayerShot):
    def __init__(self, world, gun, stats, sid, held):
        p = world.player
        self.gun, self.sid = gun, sid
        self.x, self.y = p.position
        self.dx, self.dy = math.cos(p.facing), math.sin(p.facing)
        self.limit, self.cap = stats["range"], stats["pierce"]
        self.stage = 0
        if "charge" in stats["uniques"]:
            for stage, (threshold, distance, cap) in enumerate(balance.PULSE_CHARGE_STAGES, 1):
                if held + balance.TIME_EPSILON >= threshold:
                    self.stage, self.limit, self.cap = stage, distance, cap
        self.level = stats["level"]
        self.damage, self.push = stats["damage"], stats["knockback"]
        self.can_recall = "recall" in stats["uniques"]
        self.returning = False
        self.wait_until = None
        self.distance = 0.0
        self.width = balance.PULSE_WIDTH[0]
        self.hit = set()
        self.offsets = [i / (balance.PULSE_POINTS - 1) - 0.5 for i in range(balance.PULSE_POINTS)]
        self.points = [self.point(k) for k in self.offsets]
        # The muzzle cannot create a side point on the far side of a nearby wall.
        for i, (x, y) in enumerate(self.points):
            d = math.hypot(x - self.x, y - self.y)
            if d and physics.sweep_circle_tiles(world.map.blocks_shots, self.x, self.y,
                                                (x-self.x)/d, (y-self.y)/d, d, 0)[1]:
                self.points[i] = None

    @property
    def position(self):
        return self.x + self.dx * self.distance, self.y + self.dy * self.distance

    @property
    def state(self):
        return "return" if self.returning else "waiting" if self.wait_until is not None else "fly"

    @property
    def hitbox(self):
        return self.width / 2

    def point(self, offset):
        side = self.width * offset
        return (self.x + self.dx * self.distance - self.dy * side,
                self.y + self.dy * self.distance + self.dx * side)

    def recall(self):
        self.state_time = 0.0
        self.returning = True
        self.wait_until = None
        self.hit.clear()

    def update(self, world, dt):
        self.state_time += dt
        if self.wait_until is not None:
            return world.time < self.wait_until
        origin, old_width = self.distance, self.width
        travel = balance.PULSE_SPEED * dt
        self.distance = max(0, self.distance - travel) if self.returning else min(self.limit, self.distance + travel)
        if not self.returning:
            low, high = balance.PULSE_WIDTH
            self.width = low + (high - low) * self.distance / self.limit
        contacts = {}
        spans = []
        for i, old in enumerate(self.points):
            if old is None:
                spans.append(None)
                continue
            x, y = old
            end = self.point(self.offsets[i])
            vx, vy = end[0] - x, end[1] - y
            length = math.hypot(vx, vy)
            if not length:
                spans.append(None)
                continue
            dx, dy = vx / length, vy / length
            stop, wall = physics.sweep_circle_tiles(world.map.blocks_shots, x, y, dx, dy, length, 0)
            spans.append(stop / length)
            self.points[i] = None if wall else end
            for t, cid, creature in targets(world, x, y, dx, dy, stop):
                if cid not in self.hit and not (wall and t >= stop):
                    contacts[cid] = min(contacts.get(cid, (math.inf, cid, creature)), (t / length, cid, creature))
        # A small creature can fit between sample points. Sweep the face between adjacent
        # surviving points up to the first cutoff; the two edge sweeps above cover its ends.
        advance = self.distance - origin
        cx, cy = self.x + self.dx * origin, self.y + self.dy * origin
        if advance:
            nearby = world.spatial.query_segment(cx, cy, cx + self.dx * advance, cy + self.dy * advance,
                                                 self.width / 2 + world.max_creature_radius)
            sign = math.copysign(1, advance)
            for c in nearby:
                if c.dead or c.in_closet or c.id in self.hit:
                    continue
                axial = ((c.x - cx) * self.dx + (c.y - cy) * self.dy) * sign
                frac = max(0, (axial - c.hitbox) / abs(advance))
                if axial < -c.hitbox or frac > 1:
                    continue
                side = -(c.x - cx) * self.dy + (c.y - cy) * self.dx
                width = old_width + frac * (self.width - old_width)
                across = (side / width + 0.5) * (len(spans) - 1)
                if not 0 <= across <= len(spans) - 1:
                    continue
                i = min(math.floor(across), len(spans) - 2)
                a, b = spans[i:i + 2]
                if a is not None and b is not None and frac <= min(a, b):
                    contacts[c.id] = min(contacts.get(c.id, (math.inf, c.id, c)), (frac, c.id, c))
        for _, cid, creature in sorted(contacts.values()):
            share = balance.PULSE_RECALL_DAMAGE if self.returning else 1
            hit = combat.CreatureHit(self.damage * share, self.gun.key, shot=self.sid,
                                     direction=(self.dx, self.dy), knockback=0 if self.returning else self.push)
            if combat.hit_creature(world, creature, hit) is not None:
                self.hit.add(cid)
                if len(self.hit) >= self.cap:
                    return False
        if not any(self.points) or (self.returning and self.distance == 0):
            return False
        if not self.returning and self.distance >= self.limit:
            if not self.can_recall:
                return False
            self.wait_until = world.time + balance.PULSE_END_WAIT
            self.state_time = 0.0
        return True

    def refresh(self, changed):
        from mortui.weapons.upgrades import level_stats
        stats = level_stats(self.gun.key, self.level)
        self.damage, self.push = stats["damage"], stats["knockback"]
        if self.stage:
            _, self.limit, self.cap = balance.PULSE_CHARGE_STAGES[self.stage - 1]
        else:
            self.limit, self.cap = stats["range"], stats["pierce"]

    def describe(self):
        return (f"wave #{self.sid} stage {self.stage}, {self.distance:.1f}/{self.limit:g} tiles, "
                f"{sum(p is not None for p in self.points)} points, {len(self.hit)}/{self.cap} hits"
                + (" returning" if self.returning else " waiting" if self.wait_until else ""))


def recall(world, gun):
    for shot in reversed(world.moving_shots):
        if shot.gun is gun and isinstance(shot, Pulse):
            if shot.can_recall and not shot.returning:
                shot.recall()
                world.emit("weapon", f"recall wave #{shot.sid}", what="recall", weapon=gun.key, shot=shot.sid)
            break


def clear_for_gun(world, gun) -> int:
    """Remove active placed charges / out boomerangs when their weapon is replaced (doc 05 §3)."""
    if gun is None or not world.moving_shots:
        return 0
    keep = []
    removed = 0
    for s in world.moving_shots:
        if s.gun is gun and s.gun.key in ("tech_charge", "boomerang"):
            removed += 1
        else:
            keep.append(s)
    if removed:
        world.moving_shots[:] = keep
        world.emit("weapon", f"{gun.key} replaced: {removed} active object(s) disappeared", what="cleared",
                   weapon=gun.key, count=removed)
    return removed


def update(world, dt):
    if world.moving_shots:
        world.moving_shots[:] = [s for s in world.moving_shots if s.update(world, dt)]
