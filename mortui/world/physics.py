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
