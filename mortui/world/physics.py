"""Circles against the tile grid (plan §2.3, doc 01 §2). Pure module: no pygame.

Positions and radii are in TILES (tile (tx, ty) covers [tx, tx+1] x [ty, ty+1]). `blocked(tx, ty)` says
whether a tile stops this mover; for the player that is `MapState.blocks_player` (walls, closed doors,
`O` / `+`, plank rows, closets and outside).

Moving:
- A move is split into steps no longer than balance.PHYSICS_MAX_STEP (smaller than every hitbox
  radius), so even a capped long frame (DT_CAP, `spike 2`) can never jump over a wall.
- After each step the circle is pushed out of every blocked tile it overlaps, along the line from the
  tile's closest point to the circle center. Pushing out only removes the part of the move that goes
  INTO the wall, so moving at an angle slides along it, and tile seams never snag (the closest point of
  two tiles in a straight wall lies on the same line).
"""

from __future__ import annotations

import math
from typing import Callable

import balance

Blocked = Callable[[int, int], bool]


def _tile_range(x: float, y: float, r: float) -> tuple[int, int, int, int]:
    return math.floor(x - r), math.floor(x + r), math.floor(y - r), math.floor(y + r)


def overlaps(blocked: Blocked, x: float, y: float, r: float, slack: float = 1e-6) -> bool:
    """Does the circle overlap a blocked tile (by more than `slack`)?"""
    x0, x1, y0, y1 = _tile_range(x, y, r)
    limit = (r - slack) ** 2
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            if not blocked(tx, ty):
                continue
            cx = min(max(x, tx), tx + 1)
            cy = min(max(y, ty), ty + 1)
            if (x - cx) ** 2 + (y - cy) ** 2 < limit:
                return True
    return False


def push_out(blocked: Blocked, x: float, y: float, r: float) -> tuple[float, float]:
    """Move the circle out of the blocked tiles it overlaps: the DEEPEST overlap first, one tile per pass.
    (Pushing in grid order would let a neighbor tile's corner push sideways before the flat face does,
    which adds speed along walls.) A concave corner needs 2 passes."""
    rr = r * r
    for _ in range(balance.PHYSICS_PUSH_PASSES):
        best = None                                  # (distance², tx, ty, closest x, closest y)
        x0, x1, y0, y1 = _tile_range(x, y, r)
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                if not blocked(tx, ty):
                    continue
                cx = min(max(x, tx), tx + 1)
                cy = min(max(y, ty), ty + 1)
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                if d2 < rr and (best is None or d2 < best[0]):
                    best = (d2, tx, ty, cx, cy)
        if best is None:
            break
        d2, tx, ty, cx, cy = best
        if d2 > 1e-12:
            d = math.sqrt(d2)
            x += (x - cx) / d * (r - d)
            y += (y - cy) / d * (r - d)
        else:
            # The center is inside the tile (only after a teleport): leave by the nearest side.
            exits = ((x - tx, -1, 0), (tx + 1 - x, 1, 0), (y - ty, 0, -1), (ty + 1 - y, 0, 1))
            dist, ex, ey = min(exits)
            x += ex * (dist + r)
            y += ey * (dist + r)
    return x, y


def move_circle(blocked: Blocked, x: float, y: float, r: float, dx: float, dy: float) -> tuple[float, float]:
    """Move by (dx, dy), sliding along blocked tiles. Returns the new center."""
    dist = math.hypot(dx, dy)
    if dist <= 0:
        return x, y
    n = max(1, math.ceil(dist / balance.PHYSICS_MAX_STEP))
    sx, sy = dx / n, dy / n
    for _ in range(n):
        x, y = push_out(blocked, x + sx, y + sy, r)
    return x, y


def nearest_free(blocked: Blocked, x: float, y: float, r: float, search: int) -> tuple[float, float] | None:
    """The free spot nearest to (x, y) where the circle overlaps nothing: (x, y) itself if it fits,
    else the nearest tile center that fits, at most `search` tiles away. None if there is none."""
    if not overlaps(blocked, x, y, r):
        return x, y
    tx0, ty0 = math.floor(x), math.floor(y)
    best, best_d = None, None
    for ring in range(search + 1):
        if best_d is not None and (ring - 0.5) ** 2 > best_d:   # every center in this ring is farther
            break
        for ty in range(ty0 - ring, ty0 + ring + 1):
            for tx in range(tx0 - ring, tx0 + ring + 1):
                if max(abs(tx - tx0), abs(ty - ty0)) != ring:
                    continue
                cx, cy = tx + 0.5, ty + 0.5
                if blocked(tx, ty) or overlaps(blocked, cx, cy, r):
                    continue
                d = (cx - x) ** 2 + (cy - y) ** 2
                if best_d is None or d < best_d:
                    best, best_d = (cx, cy), d
    return best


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


def sweep_circle_tiles(blocked: Blocked, x0: float, y0: float, dx: float, dy: float,
                       max_dist: float, r: float) -> tuple[float, bool]:
    """Distance along unit ray (dx, dy) from (x0, y0) until a circle of radius r first contacts a blocked tile,
    plus whether contact occurred within [0, max_dist]. Returns (0.0, True) if already overlapping a blocked tile,
    and (max_dist, False) when unobstructed."""
    if r <= 0.0:
        t = ray_tiles(blocked, x0, y0, dx, dy, max_dist)
        if t < max_dist:
            return t, True
        tx, ty = math.floor(x0 + dx * max_dist), math.floor(y0 + dy * max_dist)
        return (max_dist, True) if blocked(tx, ty) else (max_dist, False)
    if overlaps(blocked, x0, y0, r, slack=0.0):
        return 0.0, True
    x1, y1 = x0 + dx * max_dist, y0 + dy * max_dist
    tx0 = math.floor(min(x0, x1) - r - 1e-9)
    tx1 = math.floor(max(x0, x1) + r + 1e-9)
    ty0 = math.floor(min(y0, y1) - r - 1e-9)
    ty1 = math.floor(max(y0, y1) + r + 1e-9)
    best = max_dist + 1e-9
    hit = False
    rr = r * r
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            if not blocked(tx, ty):
                continue
            # Flat faces of the tile inflated by r
            if dx > 1e-12:
                t = (tx - r - x0) / dx
                if 0.0 <= t <= best:
                    y = y0 + dy * t
                    if ty <= y <= ty + 1:
                        best, hit = t, True
            elif dx < -1e-12:
                t = (tx + 1 + r - x0) / dx
                if 0.0 <= t <= best:
                    y = y0 + dy * t
                    if ty <= y <= ty + 1:
                        best, hit = t, True
            if dy > 1e-12:
                t = (ty - r - y0) / dy
                if 0.0 <= t <= best:
                    x = x0 + dx * t
                    if tx <= x <= tx + 1:
                        best, hit = t, True
            elif dy < -1e-12:
                t = (ty + 1 + r - y0) / dy
                if 0.0 <= t <= best:
                    x = x0 + dx * t
                    if tx <= x <= tx + 1:
                        best, hit = t, True
            # Rounded corners: ray against circles of radius r at the 4 tile vertices
            for cx, cy in ((tx, ty), (tx + 1, ty), (tx, ty + 1), (tx + 1, ty + 1)):
                ox, oy = x0 - cx, y0 - cy
                b = ox * dx + oy * dy
                c = ox * ox + oy * oy - rr
                if c < -1e-12:
                    return 0.0, True
                if b >= 0.0:
                    continue
                if c <= 0.0:
                    best, hit = 0.0, True
                    continue
                disc = b * b - c
                if disc <= 1e-12:
                    continue
                t = -b - math.sqrt(disc)
                if 0.0 <= t <= best:
                    best, hit = t, True
    return (min(best, max_dist), True) if hit else (max_dist, False)


def walk_clear(blocked: Blocked, x0: float, y0: float, x1: float, y1: float, r: float) -> bool:
    """Can a circle of radius r walk straight from (x0, y0) to (x1, y1)? Three grid walks (the center
    line and both edges of the swept band, WALK_CLEAR_MARGIN inside it so a circle touching a wall still
    counts) must reach the end without a blocked tile."""
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1e-9:
        return True
    ux, uy = dx / dist, dy / dist
    edge = max(0.0, r - balance.WALK_CLEAR_MARGIN)
    for side in (0.0, edge, -edge):
        sx, sy = x0 - uy * side, y0 + ux * side
        if ray_tiles(blocked, sx, sy, ux, uy, dist) < dist:
            return False
    return True


def push_from_circles(x: float, y: float, r: float, others) -> tuple[float, float]:
    """Move a circle out of other circles it overlaps (each `(ox, oy, orad)`), one after the other.
    Used for body blocking: the player can't walk into creatures."""
    for ox, oy, orad in others:
        dx, dy = x - ox, y - oy
        need = r + orad
        d2 = dx * dx + dy * dy
        if d2 >= need * need:
            continue
        d = math.sqrt(d2)
        if d < 1e-9:
            dx, dy, d = 1.0, 0.0, 1.0
        x += dx / d * (need - d)
        y += dy / d * (need - d)
    return x, y
