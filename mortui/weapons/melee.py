"""Melee swings (doc 01 §6, doc 05 §4). Pure module: no pygame.

A swing lands `hit_delay` after the click, from the player's center at that moment, toward the aim of the
click. It hits every creature whose circle reaches into the arc (`arc` degrees wide, `reach` tiles
edge-to-edge between the player's hitbox and the creature's), each at most once, and only if the line from the player's center to the creature's
near edge is clear for melee (walls, closed doors and `O` stop it; `+` and plank rows don't, so melee
reaches into barricades). Knockback pushes away from the player; the knife cancels wind-ups.
"""

from __future__ import annotations

import math

from mortui.systems import combat
from mortui.weapons.hitscan import ray_tiles


def angle_diff(a: float, b: float) -> float:
    """Smallest difference between two angles (radians), 0..pi."""
    d = (a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def in_arc(px: float, py: float, angle: float, arc_deg: float, reach: float, cx: float, cy: float,
           r: float, origin_r: float = 0.0) -> bool:
    """Does a circle (cx, cy, r) reach into the swing's sector? Edge-to-edge distance (between player
    hitbox `origin_r` and creature hitbox `r`) <= reach, and its angular half-width added to the arc's
    half-angle (so a big creature at the arc's edge still counts)."""
    dx, dy = cx - px, cy - py
    dist = math.hypot(dx, dy)
    if dist - origin_r - r > reach:
        return False
    if arc_deg >= 360 - 1e-9 or dist <= r:       # full 360° swing (Hammer U2), or the player is inside its circle
        return True
    widen = math.asin(min(1.0, r / dist))
    return angle_diff(math.atan2(dy, dx), angle) <= math.radians(arc_deg) / 2 + widen


def targets(blocked, creatures, px: float, py: float, angle: float, arc_deg: float, reach: float,
            origin_r: float = 0.0) -> list:
    """Creatures the swing hits, nearest first (ties by id)."""
    out = []
    for c in creatures:
        if not in_arc(px, py, angle, arc_deg, reach, c.x, c.y, c.hitbox, origin_r):
            continue
        dist = math.hypot(c.x - px, c.y - py)
        edge = max(0.0, dist - c.hitbox)
        if dist > 1e-9 and edge > 0:
            dx, dy = (c.x - px) / dist, (c.y - py) / dist
            if ray_tiles(blocked, px, py, dx, dy, edge) < edge - 1e-9:
                continue                         # a wall between the player and the creature
        out.append((dist, c.id, c))
    out.sort(key=lambda o: (o[0], o[1]))
    return [c for _d, _id, c in out]


def resolve(world, p, key: str, stats: dict, angle: float, swing_id: int) -> dict:
    """The swing lands now: hit every creature in the arc. Returns what happened (for the event)."""
    reach = p.hitbox + stats["reach"] + world.max_creature_radius
    candidates = [c for c in world.spatial.query(p.x, p.y, reach) if not c.dead]     # spatial hash
    hit_list = targets(world.map.blocks_melee, candidates, p.x, p.y, angle, stats["arc"], stats["reach"], p.hitbox)
    landed = []
    for c in hit_list:
        dist = math.hypot(c.x - p.x, c.y - p.y)
        direction = ((c.x - p.x) / dist, (c.y - p.y) / dist) if dist > 1e-9 else (math.cos(angle), math.sin(angle))
        hit = combat.CreatureHit(stats["damage"], key, melee=True, knockback=stats["knockback"], direction=direction,
                                 interrupts=stats["interrupts"], shot=swing_id)
        res = combat.hit_creature(world, c, hit)
        if res is not None:
            landed.append({"target": c.id, "creature": c, "killed": res.killed, "absorbed": res.absorbed,
                           "x": c.x, "y": c.y})
    return {"landed": landed}
