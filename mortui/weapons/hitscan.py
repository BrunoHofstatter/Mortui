"""Instant-hit shots (doc 05 §2). Pure module: no pygame.

A shot is a ray from the player's CENTER along the aim, up to the gun's range (GUN_MAX_RANGE by default):
- it stops at the first tile that blocks shots (walls, closed doors, `O`, plank rows; `+` lets it pass),
  found with a grid walk (DDA), so it can never skip a thin wall;
- creatures are circles: the ray hits those whose circle it enters before the wall, nearest first (ties
  by id); a gun with `pierce` n goes through n creatures and stops in the next one (INF: the Ray Gun goes
  through all of them to the wall). An Energy Shield hit counts toward the cap like any hit;
- the Shotgun fires a fixed fan of pellets (`pellet_angles`), resolved one at a time left to right: each
  pellet is traced against the creatures still alive, so a pellet whose creature died to earlier pellets of
  the same blast flies on to the one behind (overkill pass-through);
- creatures still inside a barricade are never candidates for guns (combat.can_hit).
Every hit goes through combat.hit_creature. The shot event carries the ray and its hits for the tracer,
the `shots` overlay and the firing lane.
Slice 27: `apply` asks weapons/uniques.hit_mult for each hit of a gun with a per-hit unique (Sniper U3 headshot, Rifle U3
lone target): the damage multiplier, a note for the hit's log line, and whether it is a crit ("weapon" crit event).
"""

from __future__ import annotations

import math

import balance
from mortui.systems import combat
from mortui.weapons import uniques
from mortui.world.physics import ray_tiles  # noqa: F401 - the grid walk lives in physics (creatures use it too)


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
    cap = len(found) if pierce == math.inf else int(pierce) + 1        # INF pierce (Ray Gun): every creature
    hits = [(t, c) for t, _id, c in found[:cap]]
    if len(found) >= cap and found and pierce != math.inf:
        length, stop = hits[-1][0], "creature"
    else:
        length, stop = wall, ("range" if wall >= max_range else "wall")
    return {"end": (x0 + dx * length, y0 + dy * length), "length": length, "stop": stop, "hits": hits,
            "origin": (x0, y0), "angle": angle}


def gun_range(stats: dict) -> float:
    return balance.GUN_MAX_RANGE if stats.get("range") is None else stats["range"]


def pellet_angles(angle: float, stats: dict) -> list[float]:
    """The fixed fan (doc 05 §2): `pellets` evenly spaced over `spread_angle`, left to right. One ray without."""
    n = stats.get("pellets", 1)
    if n < 2:
        return [angle]
    spread = math.radians(stats["spread_angle"])
    return [angle - spread / 2 + spread * i / (n - 1) for i in range(n)]


def apply(world, p, key: str, result: dict, shot_id: int, blast: bool = False, stats: dict | None = None,
          base_mult: float = 1.0, base_note: str = "") -> list[dict]:
    """Apply a traced shot of gun `key`: every hit, in order, through combat.hit_creature. Knockback pushes along
    the aim (a Shotgun blast's pellets too: 8 x 0.15 = 1.2 tiles; a Ray Gun rear shot pushes along the rear ray).
    `blast`: a Shotgun pellet (one blast = one Energy Shield hit, doc 05 §2). `stats`: the gun's effective stats
    (its upgrade level; default: the base row). `base_mult` / `base_note`: shot-wide unique multiplier and note
    (Laser U2 heat damage, Ray Gun U2 / U3 rear shot)."""
    if stats is None:
        stats = balance.WEAPONS[key]
    x0, y0 = result.get("origin", (p.x, p.y))
    angle = result.get("angle", p.facing)
    push_angle = p.facing if blast else angle
    direction = (math.cos(push_angle), math.sin(push_angle))
    per_hit = uniques.has(stats, uniques.HEADSHOT) or uniques.has(stats, uniques.LONE_TARGET)
    landed = []
    for t, c in result["hits"]:
        mult, note, crit = uniques.hit_mult(world, stats, c, x0, y0, angle) if per_hit else (1.0, "", False)
        total_mult = base_mult * mult
        notes = [x for x in (base_note, note) if x]
        hit = combat.CreatureHit(stats["damage"] * total_mult, key, knockback=stats["knockback"], direction=direction,
                                 shot=shot_id, blast=blast, note=", ".join(notes))
        res = combat.hit_creature(world, c, hit)
        if res is not None:
            landed.append({"target": c.id, "t": round(t, 3), "killed": res.killed, "absorbed": res.absorbed,
                           "crit": crit and not res.absorbed, "mult": total_mult, "damage": res.damage})
            if crit and not res.absorbed:
                world.unique_counts["crits"] += 1
                world.emit("weapon", f"{key} CRIT on {c.name}: x{balance.SNIPER_CRIT_MULT:g} ({res.damage:g} dmg)",
                           what="crit", weapon=key, target=c.id, x=c.x, y=c.y, shot=shot_id, r=c.hitbox)
    result["landed"] = landed
    return landed
