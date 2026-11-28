"""Explosions (doc 03 §2 Bomb Skeletons, doc 12 B7). Pure module: no pygame.

One blast = a circle of `radius` tiles around (x, y) that reaches only what it can SEE: a target is hit when
its circle comes within the radius (edge) AND nothing that blocks shots (walls, closed doors, `O`, plank rows)
stands between the blast and the target's edge. `+` doesn't stop it.
- The player: one Hit through the normal path (armor with the blast's armor_pierce, invulnerability, one hit
  per frame, a push away from the center).
- Creatures (`creature_damage` > 0): small damage + knockback away from the center through the shared
  combat.hit_creature, so Energy Shields absorb it and creatures still inside a barricade are never hurt. Enemy
  blasts pay NO coins (doc 11 §1: only the player's damage pays).
Bomber blasts are dirtier and darker than the player's own (look: render/effects.py, "explosion" event with
style "enemy"). The Tech Charge (slice 33) will reuse this with the player's numbers.
"""

from __future__ import annotations

import math

from mortui.systems import combat
from mortui.systems import player as player_sys
from mortui.systems.combat import Hit
from mortui.world import physics


def sees(world, x: float, y: float, tx: float, ty: float, r: float) -> bool:
    """Is the target circle (tx, ty, r) in the blast's line of sight from (x, y)?"""
    dx, dy = tx - x, ty - y
    dist = math.hypot(dx, dy)
    edge = dist - r
    if dist < 1e-9 or edge <= 0:
        return True
    return physics.ray_tiles(world.map.blocks_shots, x, y, dx / dist, dy / dist, edge) >= edge - 1e-9


def explode(world, x: float, y: float, radius: float, source: str, player_damage: float = 0.0,
            pierce: float = 0.0, tier: float = 1.0, creature_damage: float = 0.0, creature_knockback: float = 0.0,
            pays: bool = False, exclude: int | None = None, style: str = "enemy",
            player_knockback: float | None = None, shot: int = 0, hit_dummies: bool | None = None) -> dict:
    """One blast. Returns {"player": hit or None, "creatures": [ids hit]} (the event carries the same)."""
    out = {"player": None, "creatures": []}
    if hit_dummies is None:
        hit_dummies = style == "player"
    world.emit("explosion", f"{source} explodes at {x:.2f},{y:.2f} (radius {radius:g})", x=x, y=y, radius=radius,
               source=source, style=style, shot=shot)
    p = world.player
    if p is not None and not p.dead and player_damage > 0:
        if math.hypot(p.x - x, p.y - y) - p.hitbox <= radius and sees(world, x, y, p.x, p.y, p.hitbox):
            hit = Hit(player_damage, source, pierce, (x, y), tier, knockback=player_knockback,
                      kind="explosion", sender=exclude)
            player_sys.queue_hit(p, hit)
            out["player"] = hit
    if creature_damage > 0 or creature_knockback > 0:
        for c in list(world.spatial.query(x, y, radius + world.max_creature_radius)):
            if c.dead or c.id == exclude or (not hit_dummies and getattr(c, "family", "") == "dummy"):
                continue
            if math.hypot(c.x - x, c.y - y) - c.hitbox > radius or not sees(world, x, y, c.x, c.y, c.hitbox):
                continue
            d = math.hypot(c.x - x, c.y - y)
            direction = ((c.x - x) / d, (c.y - y) / d) if d > 1e-9 else (1.0, 0.0)
            res = combat.hit_creature(world, c, combat.CreatureHit(creature_damage, source, knockback=creature_knockback,
                                                                   direction=direction, pays=pays, shot=shot))
            if res is not None:
                out["creatures"].append(c.id)
    return out
