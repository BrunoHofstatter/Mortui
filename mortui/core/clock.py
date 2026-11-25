"""Game clock, task clock and pause owners (plan §2.2, doc 00 §3, doc 13 §7). Pure module: no pygame.

- Real frame time is capped at balance.DT_CAP (a window drag on Windows freezes pygame; the long
  frame afterwards would push things through walls).
- The GAME clock stops while any pause owner is active. Paused time is dropped, never caught up.
- Timescale multiplies dt. Above 1x the frame is split into equal sub-steps, each <= DT_CAP.
- The TASK clock (power tasks) runs only while a task is active and none of
  balance.TASK_CLOCK_PAUSE_OWNERS is active (the pause menu). Other owners (the power menu itself,
  freeze...) don't stop it. Timescale touches it only with `timescale <x> tasks`.
- `step n` (while frozen) runs n ticks of DEV_STEP_TIME; `spike s` fakes one long frame.

Every gameplay timer reads `game_time`; never pygame.time.get_ticks().
"""

from __future__ import annotations

import math

import balance
from mortui.core.commands import FLOAT, INT, ONOFF, Arg, CommandError

PAUSE_OWNERS = ("menu", "chest", "power", "console", "freeze", "pause")


def substeps(dt: float, timescale: float, cap: float) -> list[float]:
    """Split one capped frame `dt` at `timescale` into equal steps, none longer than `cap`."""
    scaled = dt * timescale
    if scaled <= 0:
        return []
    n = max(1, math.ceil(scaled / cap - 1e-9))
    return [scaled / n] * n


class Clocks:
    def __init__(self):
        self.owners: set[str] = set()
        self.timescale = 1.0
        self.slowmo = 1.0                      # temporary gameplay slow-motion multiplier (death transition)
        self.scale_tasks = False
        self.task_active = False
        self.pending_steps = 0
        self._spike: float | None = None
        self.reset_times()

    def reset_match(self, keep: tuple[str, ...] = ("console",)) -> None:
        """A fresh match (scenario load / reset): nothing of the old one survives, so the same seed + the
        same setup gives the same state. Pause owners go (menus, freeze…) except `keep` (the open console
        is dev UI, not match state); timescale back to 1x; no pending step or spike; both clocks at 0."""
        self.owners &= set(keep)
        self.timescale = 1.0
        self.slowmo = 1.0
        self.scale_tasks = False
        self.task_active = False
        self.pending_steps = 0
        self._spike = None
        self.reset_times()

    def reset_times(self) -> None:
        """A new match: both clocks start at 0."""
        self.game_time = 0.0
        self.task_time = 0.0
        self.ticks = 0                         # game steps simulated
        self.last_real_dt = 0.0
        self.last_dt = 0.0                     # capped real dt of the last frame
        self.last_steps: list[float] = []
        self.last_spike = 0.0
        self._step_now: float | None = None     # game time at the end of the step being simulated

    # ---- pause owners ----------------------------------------------------------------------------
    def pause(self, owner: str) -> None:
        if owner not in PAUSE_OWNERS:
            raise ValueError(f"unknown pause owner {owner!r}")
        self.owners.add(owner)

    def resume(self, owner: str) -> None:
        self.owners.discard(owner)

    def set_paused(self, owner: str, paused: bool) -> None:
        self.pause(owner) if paused else self.resume(owner)

    @property
    def now(self) -> float:
        """Game time for gameplay: the end of the game step being simulated (so each sub-step of a 4x frame
        sees its own time), else the latest game time. World.time and event times read this."""
        return self._step_now if self._step_now is not None else self.game_time

    def run_steps(self, steps: list[float], fn) -> None:
        """Call fn(dt) for each step `advance` returned, with `now` at the end of that step."""
        t = self.game_time - sum(steps)
        try:
            for i, dt in enumerate(steps):
                t = self.game_time if i == len(steps) - 1 else t + dt
                self._step_now = t
                fn(dt)
        finally:
            self._step_now = None

    @property
    def paused(self) -> bool:
        return bool(self.owners)

    @property
    def frozen(self) -> bool:
        return "freeze" in self.owners

    def owner_list(self) -> list[str]:
        return [o for o in PAUSE_OWNERS if o in self.owners]       # stable order for panels

    @property
    def task_running(self) -> bool:
        return self.task_active and not (self.owners & set(balance.TASK_CLOCK_PAUSE_OWNERS))

    # ---- dev controls ----------------------------------------------------------------------------
    def set_timescale(self, x: float, tasks: bool = False) -> float:
        x = min(max(x, balance.DEV_TIMESCALE_MIN), balance.DEV_TIMESCALE_MAX)
        self.timescale = x
        self.scale_tasks = tasks
        return x

    def next_timescale(self) -> float:
        presets = list(balance.DEV_TIMESCALE_PRESETS)
        try:
            i = presets.index(self.timescale)
            x = presets[(i + 1) % len(presets)]
        except ValueError:
            x = presets[0]
        return self.set_timescale(x, self.scale_tasks)

    def set_slowmo(self, scale: float) -> None:
        """Temporary slow-motion multiplier (e.g. death transition): slows both game_time and step dt together."""
        self.slowmo = max(0.0, float(scale))

    def step(self, n: int = 1) -> None:
        self.pending_steps += n

    def spike(self, seconds: float) -> None:
        self._spike = seconds

    # ---- per frame -------------------------------------------------------------------------------
    def advance(self, real_dt: float) -> list[float]:
        """One frame. Returns the game steps (dt each) to simulate this frame, in order."""
        self.last_spike = 0.0
        if self._spike is not None:
            real_dt = self._spike
            self.last_spike = real_dt
            self._spike = None
        self.last_real_dt = real_dt
        dt = min(max(real_dt, 0.0), balance.DT_CAP)
        self.last_dt = dt

        if self.task_running:
            self.task_time += dt * (self.timescale if self.scale_tasks else 1.0)

        if self.paused:
            steps = []
            if self.frozen and self.pending_steps > 0:
                steps = [balance.DEV_STEP_TIME] * self.pending_steps
            self.pending_steps = 0                 # steps asked for while not frozen are dropped
        else:
            self.pending_steps = 0
            steps = substeps(dt, self.timescale * self.slowmo, balance.DT_CAP)
        self.game_time += sum(steps)
        self.ticks += len(steps)
        self.last_steps = steps
        return steps

    def debug_info(self) -> dict:
        steps = self.last_steps
        step_txt = f"{len(steps)} × {steps[0] * 1000:.1f} ms" if steps else "none"
        return {
            "frame": f"{self.last_real_dt * 1000:.1f} ms" + (f" (spike {self.last_spike:.2f} s)" if self.last_spike else ""),
            "dt (capped)": f"{self.last_dt * 1000:.1f} ms",
            "game steps": step_txt,
            "game time": f"{self.game_time:.3f} s",
            "task clock": f"{self.task_time:.3f} s" + ("" if self.task_running else
                                                       (" (stopped)" if self.task_active else " (no task)")),
            "timescale": f"{self.timescale:g}×" + (" + tasks" if self.scale_tasks else ""),
            "paused by": ", ".join(self.owner_list()) or "-",
        }


# ---- commands (doc 13 §7) ------------------------------------------------------------------------
def register_commands(reg) -> None:
    def freeze(ctx, state=None):
        c = ctx.clock
        on = (not c.frozen) if state is None else state == "on"
        c.set_paused("freeze", on)
        return "Game frozen (F8 steps one tick)." if on else "Game running."

    def step(ctx, n=1):
        c = ctx.clock
        if not c.frozen:
            raise CommandError("'step' works while frozen: use 'freeze' (F7) first.")
        c.step(n)
        return f"Stepping {n} tick{'s' if n != 1 else ''} of {balance.DEV_STEP_TIME * 1000:.2f} ms."

    def timescale(ctx, x, tasks=None):
        got = ctx.clock.set_timescale(x, tasks == "tasks")
        return f"Timescale {got:g}×" + (", power task clock too." if tasks else ".")

    def timescale_next(ctx):
        got = ctx.clock.next_timescale()
        return f"Timescale {got:g}×."

    def spike(ctx, seconds):
        ctx.clock.spike(seconds)
        return f"Next frame takes {seconds:g} s; the game moves at most {balance.DT_CAP} s."

    def in_limits(x):
        lo, hi = balance.DEV_TIMESCALE_MIN, balance.DEV_TIMESCALE_MAX
        return None if lo <= x <= hi else f"must be {lo:g} to {hi:g}"

    reg.add("freeze", freeze, args=[Arg("state", ONOFF, optional=True)],
            help="stop / start the game clock (no argument = toggle, F7)", example="freeze")
    reg.add("step", step, args=[Arg("n", INT, optional=True, default=1,
                                    check=lambda n: None if n >= 1 else "must be 1 or more")],
            help="while frozen: advance n ticks (F8)", example="step 10")
    reg.add("timescale", timescale,
            args=[Arg("x", FLOAT, check=in_limits, help="game speed, 1 = normal"),
                  Arg("tasks", "choice", optional=True, choices=["tasks"], help="also the power task clock")],
            help="slow down / speed up the game (F6 cycles presets)", example="timescale 0.25")
    reg.add("timescale next", timescale_next, help="next preset (F6)")
    reg.add("spike", spike, args=[Arg("seconds", FLOAT, check=lambda s: None if s > 0 else "must be > 0")],
            help="fake one long frame (window drag) to test the dt cap", example="spike 2")
