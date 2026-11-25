"""Spatial hash (doc 00 §3, CLAUDE.md): creature <-> creature and shot <-> creature checks look only at
nearby cells, never at every pair. Pure module: no pygame.

Items are anything with `.x`, `.y` (tiles) and `.id`. The hash is rebuilt once per game step from the
living creatures (cheap: one dict insert each); queries return CANDIDATES (everything in the cells the
area touches), the caller does the exact test. Results are sorted by id, so the order never depends on
the dict (same seed = same result).
"""

from __future__ import annotations

import math


class SpatialHash:
    def __init__(self, cell: float):
        self.cell = float(cell)
        self.cells: dict[tuple[int, int], list] = {}
        self.count = 0
        self.candidates = 0                  # items returned by queries since the last `take_stats` (F2)
        self.queries = 0

    def clear(self) -> None:
        self.cells.clear()
        self.count = 0

    def key(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / self.cell), math.floor(y / self.cell)

    def insert(self, item) -> None:
        self.cells.setdefault(self.key(item.x, item.y), []).append(item)
        self.count += 1

    def rebuild(self, items) -> None:
        self.clear()
        cell = self.cell
        cells = self.cells
        floor = math.floor
        for it in items:
            k = (floor(it.x / cell), floor(it.y / cell))
            bucket = cells.get(k)
            if bucket is None:
                cells[k] = [it]
            else:
                bucket.append(it)
        self.count = sum(len(b) for b in cells.values())

    def query(self, x: float, y: float, r: float) -> list:
        """Candidates whose CENTER lies in a cell touching the box (x +/- r, y +/- r). An item of radius
        ri overlapping that box is only guaranteed if r already includes ri (pass r + the biggest radius)."""
        c = self.cell
        x0, x1 = math.floor((x - r) / c), math.floor((x + r) / c)
        y0, y1 = math.floor((y - r) / c), math.floor((y + r) / c)
        out = []
        cells = self.cells
        for cy in range(y0, y1 + 1):
            for cx in range(x0, x1 + 1):
                bucket = cells.get((cx, cy))
                if bucket:
                    out.extend(bucket)
        out.sort(key=_id)
        self.queries += 1
        self.candidates += len(out)
        return out

    def within(self, x: float, y: float, r: float) -> list:
        """Items whose center is within r of (x, y) (exact), sorted by id."""
        rr = r * r
        return [it for it in self.query(x, y, r) if (it.x - x) ** 2 + (it.y - y) ** 2 <= rr]

    def query_segment(self, x0: float, y0: float, x1: float, y1: float, pad: float) -> list:
        """Candidates near the segment: every item whose center is within `pad` of it is included (plus
        some farther ones). Walks the segment in half-cell steps and takes the cells around each point."""
        c = self.cell
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, math.ceil(length / (c * 0.5)))
        reach = math.ceil(pad / c) + 1                # cells around each sample point
        seen: set[tuple[int, int]] = set()
        cells = self.cells
        out = []
        for s in range(steps + 1):
            t = s / steps
            kx, ky = self.key(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            for cy in range(ky - reach, ky + reach + 1):
                for cx in range(kx - reach, kx + reach + 1):
                    k = (cx, cy)
                    if k in seen:
                        continue
                    seen.add(k)
                    bucket = cells.get(k)
                    if bucket:
                        out.extend(bucket)
        out.sort(key=_id)
        self.queries += 1
        self.candidates += len(out)
        return out

    def take_stats(self) -> tuple[int, int]:
        """(queries, candidates) since the last call, then zero (the F2 overlay reads it once per frame)."""
        q, n = self.queries, self.candidates
        self.queries = self.candidates = 0
        return q, n


def _id(item):
    return item.id
