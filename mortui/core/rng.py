"""Named random streams (doc 13 §8, plan §2.8). Pure module: no pygame.

The game never uses the global `random` module. Each system draws from its own stream, all made from
the match seed, so an extra particle (cosmetic stream) never shifts the next chest roll.

- Stream seed = zlib.crc32(f"{seed}:{name}"). Not Python's hash(): that changes every launch.
- Candidates are SORTED by a stable id before drawing. Never draw from a set or depend on its order.
- Forcing (doc 13 §8.2): `force(stream, what, value)` makes the next draw for `what` return `value`.
  Only legal values: the feature checks legality before forcing, and the draw checks again (if the value
  is no longer a candidate it is dropped and logged). A forced draw still uses up one draw of the
  stream, so the draws after it are the same as without forcing.
- `log = True` (`rng log on`): every draw is emitted as an `rng` event (stream, what for, candidates, result).
"""

from __future__ import annotations

import random
import zlib
from collections import deque
from typing import Any, Callable, Sequence

from mortui.core.commands import ONOFF, Arg

STREAMS = ("setup", "spawn", "chest", "tasks", "perks", "gamble", "ai", "cosmetic")


def stream_seed(seed: int, name: str) -> int:
    return zlib.crc32(f"{seed}:{name}".encode("utf-8"))


def _key_of(item) -> Any:
    """Default stable id: `.id`, then `.key`, then the item itself."""
    for attr in ("id", "key"):
        v = getattr(item, attr, None)
        if v is not None:
            return v
    return item


def _short(items, limit: int = 8) -> str:
    items = list(items)
    text = ", ".join(str(i) for i in items[:limit])
    return text + (f", … ({len(items)})" if len(items) > limit else "")


class Streams:
    def __init__(self, seed: int, emit: Callable[..., None] | None = None):
        self.seed = int(seed)
        self.emit = emit
        self.log = False
        self._rngs = {name: random.Random(stream_seed(self.seed, name)) for name in STREAMS}
        self.draws = {name: 0 for name in STREAMS}
        self.forced: dict[tuple[str, str], deque] = {}

    # ---- forcing ---------------------------------------------------------------------------------
    def force(self, stream: str, what: str, value) -> None:
        self._rng(stream)
        self.forced.setdefault((stream, what), deque()).append(value)
        self._emit(f"forced {stream}/{what} next = {value}")

    def forced_list(self) -> list[str]:
        return [f"{s}/{w}: {', '.join(str(v) for v in q)}" for (s, w), q in sorted(self.forced.items()) if q]

    def _take_forced(self, stream: str, what: str, legal: Callable[[Any], bool]):
        q = self.forced.get((stream, what))
        while q:
            value = q.popleft()
            if legal(value):
                return True, value
            self._emit(f"forced {stream}/{what} = {value} dropped: no longer allowed", kind="error")
        return False, None

    # ---- draws -----------------------------------------------------------------------------------
    def random(self, stream: str, what: str) -> float:
        r = self._rng(stream)
        ok, value = self._take_forced(stream, what, lambda v: isinstance(v, float) and 0 <= v < 1)
        x = r.random()
        if ok:
            x = value
        self._count(stream, what, "[0, 1)", x, ok)
        return x

    def uniform(self, stream: str, what: str, a: float, b: float) -> float:
        r = self._rng(stream)
        x = a + (b - a) * r.random()
        self._count(stream, what, f"[{a}, {b}]", x, False)
        return x

    def randint(self, stream: str, what: str, a: int, b: int) -> int:
        r = self._rng(stream)
        ok, value = self._take_forced(stream, what, lambda v: isinstance(v, int) and a <= v <= b)
        x = r.randint(a, b)
        if ok:
            x = value
        self._count(stream, what, f"{a}..{b}", x, ok)
        return x

    def choice(self, stream: str, what: str, candidates: Sequence, key: Callable | None = None):
        """One candidate. Candidates are sorted by `key` (a stable id) first."""
        r = self._rng(stream)
        items = self._sorted(candidates, key)
        if not items:
            raise ValueError(f"rng {stream}/{what}: no candidates")
        ids = [(key or _key_of)(i) for i in items]
        ok, value = self._take_forced(stream, what, lambda v: v in ids)
        idx = r.randrange(len(items))
        if ok:
            idx = ids.index(value)
        self._count(stream, what, _short(ids), ids[idx], ok)
        return items[idx]

    def weighted(self, stream: str, what: str, candidates: Sequence, weights: Callable[[Any], float],
                 key: Callable | None = None):
        """One candidate, chance proportional to weights(c). Sorted by stable id first."""
        r = self._rng(stream)
        items = self._sorted(candidates, key)
        ws = [float(weights(i)) for i in items]
        total = sum(ws)
        if not items or total <= 0:
            raise ValueError(f"rng {stream}/{what}: no candidates with weight")
        ids = [(key or _key_of)(i) for i in items]
        ok, value = self._take_forced(stream, what, lambda v: v in ids and ws[ids.index(v)] > 0)
        x = r.random() * total
        idx = len(items) - 1
        acc = 0.0
        for j, w in enumerate(ws):
            acc += w
            if x < acc:
                idx = j
                break
        if ok:
            idx = ids.index(value)
        self._count(stream, what, _short(f"{i}:{w:g}" for i, w in zip(ids, ws)), ids[idx], ok)
        return items[idx]

    def shuffle(self, stream: str, what: str, items: Sequence, key: Callable | None = None) -> list:
        """A new shuffled list. Sorted by stable id first, so the input order never matters."""
        r = self._rng(stream)
        out = self._sorted(items, key)
        r.shuffle(out)
        self._count(stream, what, f"{len(out)} items", _short((key or _key_of)(i) for i in out), False)
        return out

    def sample(self, stream: str, what: str, items: Sequence, k: int, key: Callable | None = None) -> list:
        r = self._rng(stream)
        pool = self._sorted(items, key)
        out = r.sample(pool, min(k, len(pool)))
        self._count(stream, what, _short((key or _key_of)(i) for i in pool), _short((key or _key_of)(i) for i in out), False)
        return out

    # ---- helpers ---------------------------------------------------------------------------------
    def _rng(self, stream: str) -> random.Random:
        r = self._rngs.get(stream)
        if r is None:
            raise ValueError(f"unknown rng stream {stream!r} (streams: {', '.join(STREAMS)})")
        return r

    @staticmethod
    def _sorted(items, key) -> list:
        return sorted(items, key=key or _key_of)

    def _count(self, stream: str, what: str, candidates: str, result, forced: bool) -> None:
        self.draws[stream] += 1
        if self.log and stream != "cosmetic":
            mark = " (forced)" if forced else ""
            self._emit(f"{stream} #{self.draws[stream]} {what}: [{candidates}] -> {result}{mark}")

    def _emit(self, text: str, kind: str = "rng") -> None:
        if self.emit is not None:
            self.emit(kind, text)

    def debug_info(self) -> dict:
        info = {"seed": self.seed, "rng log": "on" if self.log else "off"}
        info.update({f"draws {s}": n for s, n in self.draws.items()})
        forced = self.forced_list()
        info["forced"] = "; ".join(forced) if forced else "-"
        return info


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def rng_show(ctx):
        rng = ctx.require_world().rng
        return [f"{k}: {v}" for k, v in rng.debug_info().items()]

    def rng_log(ctx, state):
        rng = ctx.require_world().rng
        rng.log = state == "on"
        return f"rng log {state}: every draw (but cosmetic) goes to the event log." if rng.log else "rng log off."

    reg.add("rng", rng_show, help="seed, draws per stream and forced results waiting")
    reg.add("rng log", rng_log, args=[Arg("state", ONOFF)], help="log every random draw", example="rng log on")
