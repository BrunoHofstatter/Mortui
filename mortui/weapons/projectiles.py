"""Moving shots (doc 03 §2 Ranged, doc 05 §2 "Moving objects"). Pure module: no pygame.

Slice 13: the ENEMY part. A Skeleton's bone (later the Splasher's flask, slice 29) is a small circle flying in
a straight line at a fixed speed, aimed at where the player was when it was released (no homing, no leading).
Each step it is moved with a SWEPT test (segment vs circle and a grid walk), so a fast shot never skips
through the player or a thin wall when dt is large:
- it hits the player when its path enters the player's circle (+ its own radius): one Hit through the normal
  path (armor, pierce, invulnerability, one hit per frame, a push away along the flight);
- it stops at the first tile that blocks shots (walls, closed doors, `O`, plank rows); it flies over `+`;
- it vanishes after PROJ_MAX_DISTANCE tiles;
- creatures never stop it, and it never hurts them.
Slice 22: the Spider Queen's web glob ("web"): its own speed / damage / range from balance.BOSSES, it slows the player
it hits (`slow`, the strongest slow counts) and leaves a cobweb patch where it stops (`patch`).
The player's own moving shots (Pulse Cannon, Slime Gun, Tech Charge, Boomerang) join this file later.

Plain functions: fire (the creature's release), update (once per step, after the creatures), clear.
Events ("projectile"): fire, hit (the player), wall, range.
"""

from __future__ import annotations

import math

import balance
from mortui.systems import player as player_sys
from mortui.systems.combat import Hit
from mortui.weapons.hitscan import ray_circle
from mortui.world.physics import ray_tiles


class EnemyShot:
    """One flying enemy shot."""
    __slots__ = ("id", "kind", "owner", "owner_name", "owner_ref", "x", "y", "x0", "y0", "dx", "dy", "speed",
                 "travelled", "max_dist", "damage", "pierce", "tier", "born", "dead", "end", "end_time", "state_time",
                 "slow", "patch")

    def __init__(self, sid: int, kind: str, owner, x: float, y: float, angle: float, speed: float, now: float):
        self.id = sid
        self.kind = kind
        self.owner = owner.id
        self.owner_name = owner.name
        self.owner_ref = owner
        self.x, self.y = x, y
        self.x0, self.y0 = x, y
        self.dx, self.dy = math.cos(angle), math.sin(angle)
        self.speed = speed
        self.travelled = 0.0
        self.max_dist = balance.PROJ_MAX_DISTANCE
        s = owner.stats
        self.damage = s["damage"]
        self.pierce = s["armor_pierce"]
        self.tier = owner.tier_dmg
        self.born = now
        self.dead = False
        self.end = ""                           # "player" | "wall" | "range"
        self.end_time = 0.0
        self.state_time = 0.0
        self.slow: tuple | None = None          # (amount, seconds, source): slows the player it hits (Queen web)
        self.patch = False                      # leaves a cobweb patch where it stops (Queen web)

    # ---- what other systems read ----------------------------------------------------------------
    @property
    def look(self) -> str:
        return balance.ENEMY_SHOT_LOOK[self.kind]

    @property
    def state(self) -> str:
        return "gone" if self.dead else "fly"

    @property
    def facing(self) -> float:
        return math.atan2(self.dy, self.dx)

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.ENEMY_SHOT_RADIUS[self.kind]

    def debug_info(self) -> dict:
        return {"id": self.id, "kind": self.kind, "by": self.owner_name, "pos": (round(self.x, 2), round(self.y, 2)),
                "speed": self.speed, "travelled": f"{self.travelled:.1f} / {self.max_dist:g}",
                "damage": f"{self.damage:g} x{self.tier:g} tier, pierce {self.pierce:g}", "state": self.state}


def speed_of(kind: str) -> float:
    return {"bone": balance.SKELETON_PROJ_SPEED}[kind]


def fire(world, owner, kind: str, tx: float, ty: float, speed: float | None = None, damage: float | None = None,
         max_dist: float | None = None, slow: tuple | None = None, patch: bool = False) -> EnemyShot | None:
    """Release a shot from `owner` toward the point (tx, ty) (where the player is now). The Spider Queen's web (slice
    22) passes its own speed / damage / range, a slow for the player it hits and `patch` (a cobweb where it stops)."""
    dx, dy = tx - owner.x, ty - owner.y
    if math.hypot(dx, dy) < 1e-9:
        dx, dy = math.cos(owner.facing), math.sin(owner.facing)
    angle = math.atan2(dy, dx)
    shot = EnemyShot(world.next_id(), kind, owner, owner.x, owner.y, angle,
                     speed_of(kind) if speed is None else speed, world.time)
    if damage is not None:
        shot.damage = damage
    if max_dist is not None:
        shot.max_dist = max_dist
    shot.slow = slow
    shot.patch = patch
    world.projectiles.append(shot)
    if len(world.projectiles) > balance.ENEMY_SHOTS_MAX:
        del world.projectiles[0:len(world.projectiles) - balance.ENEMY_SHOTS_MAX]
    world.emit("projectile", f"{owner.name} throws a {kind} at {tx:.1f},{ty:.1f} ({math.degrees(angle):.0f} deg, "
                             f"{shot.speed:g} t/s)", what="fire", shot=shot.id, shot_kind=kind, x=shot.x, y=shot.y,
               angle=angle, owner=owner.id, key=owner.key)
    return shot


def step_shot(world, s: EnemyShot, dt: float) -> None:
    """Move one shot for dt with swept tests: the player first (if their circle comes before the wall), then the
    wall, then the range limit."""
    s.state_time += dt
    step = min(s.speed * dt, s.max_dist - s.travelled)
    if step <= 0:
        _end(world, s, "range")
        return
    wall = ray_tiles(world.map.blocks_shots, s.x, s.y, s.dx, s.dy, step)
    p = world.player
    if p is not None and not p.dead:
        t = ray_circle(s.x, s.y, s.dx, s.dy, p.x, p.y, p.hitbox + s.hitbox)
        if t is not None and t <= min(step, wall):
            s.x += s.dx * t
            s.y += s.dy * t
            s.travelled += t
            from mortui.weapons import uniques
            if uniques.try_block(world, p, math.atan2(-s.dy, -s.dx), "projectile", s.owner, s.owner_name,
                                 sender_obj=s.owner_ref):
                _end(world, s, "blocked")
                return
            origin = (s.x - s.dx, s.y - s.dy)           # pushed away along the flight
            player_sys.queue_hit(p, Hit(s.damage, s.owner_name, s.pierce, origin, s.tier,
                                        kind="projectile", sender=s.owner, sender_ref=s.owner_ref))
            if s.slow is not None:                       # the Queen's web: slowed (strongest slow counts)
                from mortui.systems import status
                amount, secs, source = s.slow
                status.set_slow(p, source, amount, world.time + secs)
                world.emit("status", f"player slowed {amount * 100:.0f}% for {secs:g} s by {s.owner_name}'s {s.kind}",
                           what="slow", source=source, amount=amount, x=p.x, y=p.y)
            owner = next((c for c in world.creatures if c.id == s.owner), None)
            if owner is not None:
                owner.landed += 1
            _end(world, s, "player")
            return
    if wall < step:
        s.x += s.dx * wall
        s.y += s.dy * wall
        s.travelled += wall
        _end(world, s, "wall")
        return
    s.x += s.dx * step
    s.y += s.dy * step
    s.travelled += step
    if s.travelled >= s.max_dist - 1e-9:
        _end(world, s, "range")


def _end(world, s: EnemyShot, why: str) -> None:
    s.dead = True
    s.end = why
    s.end_time = world.time
    if s.patch and why != "blocked":                 # the Queen's web leaves a cobweb where it lands (blocked: none)
        from mortui.systems import status
        if why == "wall":                            # stopped AT the wall: the patch goes a little back onto the floor
            x, y = s.x - s.dx * balance.WEB_RADIUS, s.y - s.dy * balance.WEB_RADIUS
        else:
            x, y = s.x, s.y
        status.drop_web(world, x, y, s.owner)
    text = {"player": "hits the player", "blocked": "is blocked by the player", "wall": "hits a wall",
            "range": f"falls after {s.travelled:.1f} tiles"}[why]
    world.emit("projectile", f"{s.kind} #{s.id} of {s.owner_name} {text}", what=("hit" if why == "player" else why),
               shot=s.id, shot_kind=s.kind, x=s.x, y=s.y, angle=s.facing, owner=s.owner)


def update(world, dt: float) -> None:
    if not world.projectiles:
        return
    for s in world.projectiles:
        if not s.dead:
            step_shot(world, s, dt)
    world.projectiles[:] = [s for s in world.projectiles if not s.dead]


def clear(world) -> int:
    n = len(world.projectiles)
    world.projectiles.clear()
    return n


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg

    def shots(ctx, what=None):
        world = ctx.require_world()
        if what == "clear":
            return f"{clear(world)} enemy shot(s) removed."
        if not world.projectiles:
            return "No enemy shots in the air."
        return [f"{len(world.projectiles)} enemy shot(s):"] + [
            f"  #{s.id} {s.kind} by {s.owner_name} at {s.x:.1f},{s.y:.1f} · {s.travelled:.1f}/{s.max_dist:g} tiles"
            for s in world.projectiles[:balance.DEV_LOG_TAIL]]

    reg.add("enemyshots", shots, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="list the enemy shots in the air (clear: remove them)")
