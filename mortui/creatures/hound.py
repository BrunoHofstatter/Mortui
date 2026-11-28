"""Latching Hounds reserve pounce slots by distance, then drain on the game clock."""
import math

import balance
from mortui.creatures.base import Creature
from mortui.systems import player, status
from mortui.world import physics


def assign_pounces(world):
    p = world.player
    waiting = [c for c in world.creatures if c.key == "hound" and not c.dead and c.barricade is None
               and c.state != "latched"]
    if not waiting or p is None:
        return
    slots = max(0, balance.HOUND_MAX_LATCHED - len(world.latched_hounds))
    eligible = [c for c in waiting if world.time >= c.cooldown_until and not status.stunned(c, world.time)
                and c.clear_approach(world, p)]
    eligible.sort(key=lambda c: (c.state != "windup", c.edge_distance(p), c.id))
    chosen = set(eligible[:slots])
    for c in waiting:
        c.circle = c not in chosen and (not slots or c in eligible)


class Hound(Creature):
    family = "hound"
    circle = False
    last_drain = -math.inf
    drain_ticks = 0

    def clear_approach(self, world, p):
        return physics.walk_clear(world.map.blocks_creature, self.x, self.y, p.x, p.y, self.hitbox)

    def can_reach(self, world, other):
        return (self.barricade is None and not self.circle and self.edge_distance(other) <= self.reach
                and self.clear_approach(world, other))

    def _steer(self, world, p):
        if not self.circle or self.barricade is not None or not self.clear_approach(world, p):
            return super()._steer(world, p)
        dx, dy = self.x - p.x, self.y - p.y
        dist = math.hypot(dx, dy) or 1.0
        radial = (balance.HOUND_CIRCLE_RADIUS - dist) / balance.HOUND_CIRCLE_RADIUS
        vx, vy = radial * dx - dy, radial * dy + dx
        length = math.hypot(vx, vy) or 1.0
        self.steer = "circle"
        self.goal = self.x + vx / length, self.y + vy / length
        return vx / length, vy / length

    def _resolve_attack(self, world, p, now):
        from mortui.systems import perks
        self.windup_start = None
        if not self.can_reach(world, p) or len(world.latched_hounds) >= balance.HOUND_MAX_LATCHED:
            self.missed += 1
            self._set_state("walk")
            return
        if perks.absorb_pounce(world, p, self):
            self.cooldown_until = now + self.cooldown
            self._set_state("walk")
            return
        if p.invulnerable(now):
            self.missed += 1
            self._set_state("walk")
            return
        self.angle = math.atan2(self.y - p.y, self.x - p.x)
        self.steer, self.goal = "latched", None
        self.landed += 1
        self._set_state("latched")
        self.next_drain = now + balance.HOUND_DRAIN_INTERVAL
        world.latched_hounds[self.id] = self
        self._slow(world)
        self.follow(world)
        world.emit("creature", f"{self.name} latched", what="attack", key=self.key, target=self.id,
                   landed=True, x=self.x, y=self.y, angle=self.facing)

    def follow(self, world):
        p = world.player
        distance = self.hitbox + p.hitbox
        self.x, self.y = physics.move_circle(world.map.blocks_creature, p.x, p.y, self.hitbox,
                                             distance * math.cos(self.angle), distance * math.sin(self.angle))
        self.facing = self.angle + math.pi
        self.vx = self.vy = self.kbx = self.kby = 0.0

    def _slow(self, world):
        count = len(world.latched_hounds)
        if count:
            amounts = balance.HOUND_LATCH_SLOW_BY_COUNT
            world.player.slows["hounds"] = amounts[min(count, len(amounts)) - 1], math.inf
        else:
            world.player.slows.pop("hounds", None)

    def detach(self, world):
        if world.latched_hounds.pop(self.id, None) is not None:
            self.cooldown_until = world.time + self.cooldown
            self._set_state("walk")
            self._slow(world)
            world.emit("creature", f"{self.name} detached", what="detach", key=self.key, target=self.id)

    def on_hit(self, world, hit, removed):
        super().on_hit(world, hit, removed)
        if hit.melee:
            self.detach(world)

    def die(self, world, cause):
        self.detach(world)
        super().die(world, cause)

    def _walk(self, world, want, dt, blocked=None):
        if self.state == "windup" and world.player is not None:
            # Close the gap over the pounce wind-up. Ground blockers still apply along the lunge.
            p = world.player
            dx, dy = p.x - self.x, p.y - self.y
            dist = math.hypot(dx, dy)
            if dist:
                step = min(max(0, dist - self.hitbox - p.hitbox), dt * self.reach / self.stats["windup"])
                self.x, self.y = physics.move_circle(self.blocker(world), self.x, self.y, self.hitbox,
                                                     step * dx / dist, step * dy / dist)
        elif self.state != "latched":
            super()._walk(world, want, dt, blocked)

    def update(self, world, dt):
        if self.state != "latched":
            super().update(world, dt)
            return
        p = world.player
        if p.dead or p.notarget:
            self.detach(world)
            return
        self.state_time += dt
        if world.ai_on and not status.stunned(self, world.time) and world.time + balance.TIME_EPSILON >= self.next_drain:
            self.next_drain = world.time + balance.HOUND_DRAIN_INTERVAL
            self.last_drain = world.time
            self.drain_ticks += 1
            player.damage_status(world, p, self._melee_hit(self.stats), "hound")

    def debug_info(self, now=None):
        return dict(super().debug_info(now), circling=self.circle, drain_ticks=self.drain_ticks)
