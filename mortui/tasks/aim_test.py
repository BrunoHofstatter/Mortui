"""Aim Test (doc 08 §4). Pure module: no pygame.

Targets appear one at a time at random spots in the arena (balance.AIM_ARENA_SIZE px, the task screen's box) and
shrink from `target_radius` to nothing over `target_life`. A click inside the current radius hits it and the next
one appears at once; a target that disappears unclicked costs a heart (and the next one appears). A click on empty
space costs nothing. After `targets` targets (hit or missed) with a heart left the attempt is won; the last heart
lost fails it. The time limit is built in: targets x target_life (doc 08 §4). Nothing extra shows on a fail.

Positions are arena px (0, 0 = top-left), drawn from the task's `draw` (LocalDraw / StreamDraw): x and y uniform
inside the arena with the full radius inside it, at least AIM_MIN_JUMP radii from the last target (up to
AIM_SPOT_TRIES draws, then the last draw is kept).
"""

from __future__ import annotations

import math

import balance
from mortui.tasks import base


def spot(draw, arena: tuple[float, float], r: float, last: tuple[float, float] | None) -> tuple[float, float]:
    """A target center inside the arena (the whole circle inside), away from the last one if it can."""
    w, h = arena
    x = y = 0.0
    for _ in range(max(1, balance.AIM_SPOT_TRIES)):
        x = r + draw.random("aim x") * max(0.0, w - 2 * r)
        y = r + draw.random("aim y") * max(0.0, h - 2 * r)
        if last is None or math.hypot(x - last[0], y - last[1]) >= r * balance.AIM_MIN_JUMP:
            break
    return x, y


class AimTest(base.Task):
    key = "aim_test"
    has_hearts = True

    def setup(self) -> None:
        self.total = int(self.v["targets"])
        self.radius = float(self.v["target_radius"])
        self.life = float(self.v["target_life"])
        self.time_limit = self.total * self.life         # built in (doc 08 §4)
        self.arena = tuple(float(c) for c in balance.AIM_ARENA_SIZE)
        self.index = 0                                   # targets done (hit or missed)
        self.hits = 0
        self.pos = spot(self.draw, self.arena, self.radius, None)
        self.shown_at: float | None = None               # task time the current target appeared
        self.last_click: tuple[float, float, float, bool] | None = None   # (t, x, y, hit) for the screen

    def start(self, t: float) -> None:
        super().start(t)
        if self.shown_at is None:
            self.shown_at = t

    def current_radius(self, t: float) -> float:
        """The current target's radius now (0 when it has faded)."""
        if self.shown_at is None or not self.running:
            return self.radius if self.shown_at is None else 0.0
        k = (t - self.shown_at) / self.life if self.life > 0 else 1.0
        return max(0.0, self.radius * (1.0 - k))

    def _next(self, t: float) -> None:
        self.index += 1
        if self.index >= self.total:
            if self.hearts > 0:
                self.win(t)
            return
        self.pos = spot(self.draw, self.arena, self.radius, self.pos)
        self.shown_at = t

    def tick(self, t: float) -> None:
        """Targets that faded unclicked: a heart each, the next appears when the last one vanished."""
        while self.running and self.shown_at is not None and t - self.shown_at >= self.life - 1e-9:
            gone = self.shown_at + self.life
            self.mistake("a target faded", gone)
            if self.running:
                self._next(gone)

    # ---- input ----------------------------------------------------------------------------------------
    def click(self, x: float, y: float, t: float) -> bool | None:
        """A left click at arena px (x, y). True = hit; None = empty space or not running (costs nothing)."""
        if not self.running:
            return None
        self.tick(t)
        if not self.running:
            return None
        r = self.current_radius(t)
        hit = r > 0 and math.hypot(x - self.pos[0], y - self.pos[1]) <= r
        self.last_click = (t, x, y, hit)
        if not hit:
            return None
        self.hits += 1
        self._next(t)
        return True

    def instruction_values(self) -> dict:
        return {"targets": self.total, "hearts": self.hearts_max, "misses": max(0, self.hearts_max - 1)}

    def answer_hint(self) -> str | None:
        return f"target at {self.pos[0]:.0f}, {self.pos[1]:.0f}"

    def details(self) -> dict:
        return {"targets": f"{self.index}/{self.total} (hits {self.hits})",
                "target": f"{self.pos[0]:.0f},{self.pos[1]:.0f} r {self.radius:g} px, life {self.life:g} s"}
