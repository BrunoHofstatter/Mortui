"""Slice 1: rng streams are stable (crc32 seeds), independent, sorted before drawing; forced results."""

import random
import zlib

import pytest

from mortui.core.rng import STREAMS, Streams, stream_seed


def test_stream_seed_is_crc32_not_hash():
    assert stream_seed(1042, "chest") == zlib.crc32(b"1042:chest")
    assert stream_seed(1042, "chest") == 3967207487


def test_known_values_never_change():
    """Same seed -> same draws, across runs and Python launches (MT19937 seeded by an int)."""
    s = Streams(1042)
    r = random.Random(zlib.crc32(b"1042:spawn"))
    assert [s.randint("spawn", "t", 1, 100) for _ in range(5)] == [r.randint(1, 100) for _ in range(5)]
    s2 = Streams(1042)
    assert [s2.randint("spawn", "t", 1, 100) for _ in range(5)] == [47, 39, 7, 46, 9]   # pinned: a Python
    assert s2.choice("chest", "r", ["e", "d", "c", "b", "a"]) == "c"                    # update must not change them


def test_same_seed_same_draws():
    a, b = Streams(7), Streams(7)
    items = ["d", "a", "c", "b"]
    for _ in range(20):
        assert a.choice("chest", "roll", items) == b.choice("chest", "roll", items)
        assert a.random("tasks", "x") == b.random("tasks", "x")


def test_different_seeds_differ():
    a, b = Streams(1), Streams(2)
    assert [a.random("chest", "x") for _ in range(5)] != [b.random("chest", "x") for _ in range(5)]


def test_streams_are_independent():
    """An extra cosmetic draw (a particle) never shifts the next chest roll."""
    a, b = Streams(1042), Streams(1042)
    for _ in range(50):
        b.random("cosmetic", "particle")
        b.choice("ai", "zigzag", [1, 2, 3])
    pool = ["shotgun", "sniper", "rifle", "raygun"]
    assert [a.choice("chest", "roll", pool) for _ in range(10)] == [b.choice("chest", "roll", pool) for _ in range(10)]


def test_candidate_order_never_matters():
    a, b = Streams(5), Streams(5)
    pool = ["shotgun", "sniper", "rifle", "raygun", "hammer"]
    assert a.choice("chest", "roll", pool) == b.choice("chest", "roll", list(reversed(pool)))
    assert a.choice("chest", "roll", set(pool)) == b.choice("chest", "roll", sorted(pool))
    assert a.shuffle("spawn", "deal", pool) == b.shuffle("spawn", "deal", list(reversed(pool)))


def test_objects_sorted_by_id():
    class Obj:
        def __init__(self, id_):
            self.id = id_

    objs = [Obj(i) for i in (5, 3, 9, 1)]
    a, b = Streams(3), Streams(3)
    assert a.choice("spawn", "b", objs).id == b.choice("spawn", "b", list(reversed(objs))).id


def test_weighted():
    s = Streams(11)
    counts = {"near": 0, "far": 0}
    for _ in range(4000):
        counts[s.weighted("spawn", "extra", ["near", "far"], lambda c: 3 if c == "near" else 1)] += 1
    assert 2.4 < counts["near"] / counts["far"] < 3.8
    with pytest.raises(ValueError):
        s.weighted("spawn", "x", ["a"], lambda c: 0)


def test_forced_result_then_the_stream_continues_unchanged():
    a, b = Streams(9), Streams(9)
    pool = ["shotgun", "sniper", "rifle"]
    a.force("chest", "roll", "rifle")
    assert a.choice("chest", "roll", pool) == "rifle"
    b.choice("chest", "roll", pool)                              # unforced draw uses the stream too
    assert [a.choice("chest", "roll", pool) for _ in range(5)] == [b.choice("chest", "roll", pool) for _ in range(5)]


def test_forced_result_no_longer_legal_is_dropped_and_logged():
    log = []
    s = Streams(9, emit=lambda kind, text: log.append((kind, text)))
    s.force("chest", "roll", "pistol")
    got = s.choice("chest", "roll", ["shotgun", "sniper"])
    assert got in ("shotgun", "sniper")
    assert any(k == "error" and "pistol" in t for k, t in log)


def test_rng_log_events():
    log = []
    s = Streams(9, emit=lambda kind, text: log.append((kind, text)))
    s.choice("chest", "roll", ["a", "b"])
    assert log == []
    s.log = True
    s.choice("chest", "roll", ["a", "b"])
    s.random("cosmetic", "particle")                             # cosmetic is never logged (too many)
    assert len(log) == 1 and log[0][0] == "rng" and "chest" in log[0][1] and "roll" in log[0][1]


def test_unknown_stream_is_a_bug():
    with pytest.raises(ValueError):
        Streams(1).random("lunch", "x")
    assert len(STREAMS) == 8
