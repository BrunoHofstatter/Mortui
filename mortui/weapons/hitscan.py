"""Instant-hit shots (doc 05 §2). Pure module: no pygame.

A shot is a ray from the player's CENTER along the aim, up to the gun's range (GUN_MAX_RANGE by default):
- it stops at the first tile that blocks shots (walls, closed doors, `O`, plank rows; `+` lets it pass),
  found with a grid walk (DDA), so it can never skip a thin wall;
- creatures are circles: the ray hits those whose circle it enters before the wall, nearest first (ties
  by id); a gun with `pierce` n goes through n creatures and stops in the next one;
- creatures still inside a barricade are never candidates for guns (combat.can_hit).
Every hit goes through combat.hit_creature. The shot event carries the ray and its hits for the tracer,
the `shots` overlay and the firing lane.
"""

from __future__ import annotations

import math

import balance
from mortui.systems import combat


def ray_tiles(blocked, x0: float, y0: float, dx: float, dy: float, max_dist: float) -> float:
    """Distance along the unit ray (dx, dy) from (x0, y0) to the first blocked tile it enters, else max_dist.
    0 if it starts inside a blocked tile."""
    tx, ty = math.floor(x0), math.floor(y0)
    if blocked(tx, ty):
        return 0.0
    inf = float("inf")
    if dx > 0:
        step_x, t_max_x, t_dx = 1, (tx + 1 - x0) / dx, 1 / dx
    elif dx < 0:
        step_x, t_max_x, t_dx = -1, (x0 - tx) / -dx, -1 / dx
    else:
        step_x, t_max_x, t_dx = 0, inf, inf
    if dy > 0:
        step_y, t_max_y, t_dy = 1, (ty + 1 - y0) / dy, 1 / dy
    elif dy < 0:
        step_y, t_max_y, t_dy = -1, (y0 - ty) / -dy, -1 / dy
    else:
        step_y, t_max_y, t_dy = 0, inf, inf
    while True:
        if t_max_x < t_max_y:
            t = t_max_x
            tx += step_x
            t_max_x += t_dx
        else:
            t = t_max_y
            ty += step_y
            t_max_y += t_dy
        if t > max_dist:
            return max_dist
        if blocked(tx, ty):
            return t


def ray_circle(x0: float, y0: float, dx: float, dy: float, cx: float, cy: float, r: float) -> float | None:
    """Distance along the unit ray to where it enters the circle (0 if it starts inside), or None."""
    fx, fy = x0 - cx, y0 - cy
    c = fx * fx + fy * fy - r * r
    if c <= 0:
        return 0.0
    b = fx * dx + fy * dy
    if b >= 0:                                  # pointing away
        return None
    disc = b * b - c
    if disc < 0:
        return None
    return -b - math.sqrt(disc)


def trace(blocked, creatures, x0: float, y0: float, angle: float, max_range: float, pierce: int = 0) -> dict:
    """Where a ray goes and whom it hits, in order. `creatures` = the candidates (alive, hittable).
    Returns {"end": (x, y), "length", "stop": "wall" | "range" | "creature", "hits": [(t, creature)]}."""
    dx, dy = math.cos(angle), math.sin(angle)
    wall = ray_tiles(blocked, x0, y0, dx, dy, max_range)
    found = []
    for c in creatures:
        t = ray_circle(x0, y0, dx, dy, c.x, c.y, c.hitbox)
        if t is not None and t <= wall:
            found.append((t, c.id, c))
    found.sort(key=lambda f: (f[0], f[1]))
    hits = [(t, c) for t, _id, c in found[:pierce + 1]]
    if len(found) > pierce:
        length, stop = hits[-1][0], "creature"
    else:
        length, stop = wall, ("range" if wall >= max_range else "wall")
    return {"end": (x0 + dx * length, y0 + dy * length), "length": length, "stop": stop, "hits": hits}


def gun_range(stats: dict) -> float:
    return balance.GUN_MAX_RANGE if stats.get("range") is None else stats["range"]


def apply(world, p, key: str, result: dict, shot_id: int) -> list[dict]:
    """Apply a traced shot of gun `key`: every hit, in order, through combat.hit_creature."""
    stats = balance.WEAPONS[key]
    direction = (math.cos(p.facing), math.sin(p.facing))
    landed = []
    for t, c in result["hits"]:
        hit = combat.CreatureHit(stats["damage"], key, knockback=stats["knockback"], direction=direction, shot=shot_id)
        res = combat.hit_creature(world, c, hit)
        if res is not None:
            landed.append({"target": c.id, "t": round(t, 3), "killed": res.killed})
    result["landed"] = landed
    return landed
