"""Timing Bar (doc 08 §6). Pure module: no pygame.

A marker moves back and forth along a horizontal bar (`marker_speed` bar widths / s). Space while the marker is
inside the green zone (`zone_width` of the bar, also striped) is a hit: the zone jumps to a new random spot (at
least TIMING_BAR_MIN_JUMP zone widths away) and, on Hard, the marker gets `speed_gain_per_hit` faster. Space
outside the zone costs a heart. `hits` hits win; no hearts left or the timer fails. Holding Space counts once
(`press` / `release`). Nothing extra shows on a fail.

The marker's position is a pure function of the task time: the unfolded distance s grows at the current speed
from the last hit, and the bar folds it back and forth (0 -> 1 -> 0 ...).
"""

from __future__ import annotations

import balance
from mortui.tasks import base


def fold(s: float) -> float:
    """Unfolded distance (bar widths) -> position on the bar 0..1, bouncing at both ends."""
    m = s % 2.0
    return m if m <= 1.0 else 2.0 - m


def next_zone(old: float | None, width: float, u: float) -> float:
    """A zone's left edge in [0, 1 - width] from a uniform number u in [0, 1). With an old zone, the new one is at
    least TIMING_BAR_MIN_JUMP zone widths away (if the bar has room for that)."""
    top = max(0.0, 1.0 - width)
    if old is None:
        return u * top
    d = width * balance.TIMING_BAR_MIN_JUMP
    left = max(0.0, old - d)
    right = max(0.0, top - (old + d))
    if left + right <= 0:
        return u * top
    x = u * (left + right)
    return x if x < left else old + d + (x - left)


class TimingBar(base.Task):
    key = "timing_bar"
    has_hearts = True

    def setup(self) -> None:
        self.hits_needed = int(self.v["hits"])
        self.hits = 0
        self.width = float(self.v["zone_width"])
        self.speed = float(self.v["marker_speed"])
        self.gain = float(self.v["speed_gain_per_hit"])
        self.zone = next_zone(None, self.width, self.draw.random("timing zone"))
        self.base_s = 0.0
        self.base_t: float | None = None
        self.held = False
        self.last_press: tuple[float, float, bool] | None = None     # (task time, marker, hit) for the screen

    def start(self, t: float) -> None:
        super().start(t)
        if self.base_t is None:
            self.base_t = t

    def distance(self, t: float) -> float:
        if self.base_t is None:
            return self.base_s
        end = self.ended_at if self.ended_at is not None else t
        return self.base_s + self.speed * max(0.0, end - self.base_t)

    def marker(self, t: float) -> float:
        return fold(self.distance(t))

    def in_zone(self, pos: float) -> bool:
        return self.zone - 1e-9 <= pos <= self.zone + self.width + 1e-9

    # ---- input ----------------------------------------------------------------------------------------
    def press(self, t: float) -> bool | None:
        """Space down. None = ignored (held, or not running); True = hit; False = miss (a heart)."""
        if not self.running or self.held:
            return None
        self.held = True
        pos = self.marker(t)
        if self.in_zone(pos):
            self.hits += 1
            self.base_s, self.base_t = self.distance(t), t
            self.speed *= 1.0 + self.gain
            self.last_press = (t, pos, True)
            if self.hits >= self.hits_needed:
                self.win(t)
            else:
                self.zone = next_zone(self.zone, self.width, self.draw.random("timing zone"))
            return True
        self.last_press = (t, pos, False)
        self.mistake("missed the zone", t)
        return False

    def release(self) -> None:
        self.held = False

    def instruction_values(self) -> dict:
        return {"hits": self.hits_needed}

    def answer_hint(self) -> str | None:
        return f"zone {self.zone:.2f}-{self.zone + self.width:.2f}"

    def details(self) -> dict:
        return {"hits": f"{self.hits}/{self.hits_needed}", "zone": f"{self.zone:.3f} + {self.width:g}",
                "speed": f"{self.speed:.3f} bars/s", "held": self.held}
