"""Slice 5: the spatial hash returns every neighbor in range (never misses one). Pure, no pygame."""

import math
import random

from mortui.world.spatial import SpatialHash


class P:
    def __init__(self, i, x, y):
        self.id, self.x, self.y = i, x, y


def _points(n=300, seed=5, size=40.0):
    r = random.Random(seed)                     # test data only (the game uses its named rng streams)
    return [P(i, r.uniform(0, size), r.uniform(0, size)) for i in range(n)]


def test_within_matches_brute_force():
    pts = _points()
    h = SpatialHash(2.0)
    h.rebuild(pts)
    assert h.count == len(pts)
    r = random.Random(9)
    for _ in range(200):
        x, y, rad = r.uniform(-2, 42), r.uniform(-2, 42), r.uniform(0.1, 6.0)
        want = sorted(p.id for p in pts if math.hypot(p.x - x, p.y - y) <= rad)
        assert [p.id for p in h.within(x, y, rad)] == want


def test_query_is_sorted_by_id_and_a_superset():
    pts = _points(80)
    h = SpatialHash(2.0)
    h.rebuild(pts)
    got = h.query(20, 20, 3)
    assert [p.id for p in got] == sorted(p.id for p in got)
    inside = {p.id for p in pts if abs(p.x - 20) <= 3 and abs(p.y - 20) <= 3}
    assert inside <= {p.id for p in got}


def test_segment_query_finds_everything_near_the_segment():
    pts = _points(400)
    h = SpatialHash(2.0)
    h.rebuild(pts)
    r = random.Random(3)
    for _ in range(100):
        x0, y0, x1, y1 = (r.uniform(0, 40) for _ in range(4))
        pad = r.uniform(0.3, 1.0)
        got = {p.id for p in h.query_segment(x0, y0, x1, y1, pad)}
        for p in pts:
            if _seg_dist(p.x, p.y, x0, y0, x1, y1) <= pad:
                assert p.id in got


def test_stats_count_candidates_once():
    h = SpatialHash(2.0)
    h.rebuild([P(1, 1, 1), P(2, 1.5, 1.5)])
    h.query(1, 1, 1)
    assert h.take_stats() == (1, 2)
    assert h.take_stats() == (0, 0)


def _seg_dist(px, py, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
    return math.hypot(px - (x0 + dx * t), py - (y0 + dy * t))
