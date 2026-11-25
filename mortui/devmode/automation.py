"""Automation (doc 13 §11, plan §2.2): run the game without playing by hand. Pure module: no pygame.

    py main.py --test --scenario <id> --run <s> --shots <t1,t2…> --quit --hidden
    py main.py --test --smoke --hidden

- Automation runs a FIXED STEP: every frame is fed exactly balance.DEV_AUTOMATION_STEP of real time
  (1/60 s) and nobody waits for the clock, so same seed + same scenario + same commands = the same result,
  positions included. Timescale still works (sub-steps).
- `--run` and `--shots` count GAME time from the scenario load. A shot is saved at the end of the first
  frame whose game time reached it: dev/screens/<scenario>_<t>.png.
- TICK BUDGET: a run gets at most balance.DEV_TICK_BUDGET_MULT x the frames it needs (+ EXTRA). If game
  time hasn't got there by then (a pause owner never closed, timescale left at 0.05…), the run FAILS and
  says the scenario, the game time reached and who is pausing.
- `--quit`: exit code 0 if nothing went wrong, 1 if an exception, an `error` event or a failed check
  happened (startup checks included).
- `--smoke`: loads every scenario and runs each for DEV_SMOKE_TIME at DEV_SMOKE_TIMESCALE; pass / fail list.

The app (mortui/app.py) drives the frames; this module only holds the plan and the rules.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import balance


def parse_shots(text: str | None) -> list[float]:
    """'1,2.5' -> [1.0, 2.5]. Raises ValueError with a readable reason."""
    if not text:
        return []
    out = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            t = float(part)
        except ValueError:
            raise ValueError(f"'{part}' is not a time in seconds") from None
        if not (t >= 0 and math.isfinite(t)):
            raise ValueError(f"'{part}' must be 0 or more seconds")
        out.append(t)
    return sorted(set(out))


def shot_name(scenario: str, t: float) -> str:
    """dev/screens/<scenario>_<t>.png, one decimal: `--shots 1` -> sandbox_1.0.png."""
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in scenario) or "match"
    return f"{safe}_{t:.1f}.png"


def budget_frames(seconds: float, step: float, timescale: float = 1.0) -> int:
    """Frames a run of `seconds` game time may take before it counts as stuck."""
    needed = math.ceil(seconds / (step * max(timescale, 1.0)) - 1e-9) if seconds > 0 else 0
    return int(needed * balance.DEV_TICK_BUDGET_MULT) + balance.DEV_TICK_BUDGET_EXTRA


def reached(game_time: float, t: float, step: float) -> bool:
    """Game time has reached t (half a step of slack against float sums like 0.9999999)."""
    return game_time >= t - step / 2


@dataclass
class Run:
    """One automated stretch of game time: shots to take, an end, a tick budget."""
    scenario: str
    end: float                                  # game seconds
    shots: list[float] = field(default_factory=list)
    step: float = 0.0
    timescale: float = 1.0
    frames: int = 0
    budget: int = 0
    taken: list[float] = field(default_factory=list)
    failure: str = ""

    def __post_init__(self):
        self.step = self.step or balance.DEV_AUTOMATION_STEP
        self.shots = sorted(self.shots)
        self.end = max([self.end] + self.shots)
        self.budget = budget_frames(self.end, self.step, self.timescale)

    def due_shots(self, game_time: float) -> list[float]:
        """Shots whose time has come (called once per frame, after drawing). Each is returned once."""
        due = [t for t in self.shots if t not in self.taken and reached(game_time, t, self.step)]
        self.taken.extend(due)
        return due

    def finished(self, game_time: float) -> bool:
        return reached(game_time, self.end, self.step) and len(self.taken) == len(self.shots)

    def tick(self, game_time: float, paused_by: list[str], timescale: float) -> bool:
        """Count one frame. Returns False (and sets `failure`) once the budget has run out."""
        self.frames += 1
        if self.frames > self.budget and not self.finished(game_time):
            self.failure = budget_message(self.scenario, game_time, self.end, self.frames - 1, paused_by, timescale)
            return False
        return True


def budget_message(scenario: str, game_time: float, end: float, frames: int, paused_by: list[str],
                   timescale: float) -> str:
    who = ", ".join(paused_by) if paused_by else "nobody"
    hint = ""
    if paused_by:
        hint = " That pause owner never closed, so the game clock stopped."
    elif timescale < 1:
        hint = f" Timescale is {timescale:g}x."
    return (f"Tick budget ran out in scenario '{scenario}': game time {game_time:.2f} s of {end:g} s "
            f"after {frames} frames. Paused by: {who}.{hint}")


@dataclass
class SmokeResult:
    scenario: str
    ok: bool
    note: str = ""

    def line(self) -> str:
        return f"{'PASS' if self.ok else 'FAIL'}  {self.scenario}" + (f"  - {self.note}" if self.note else "")


def smoke_report(results: list[SmokeResult], startup_errors: list[str]) -> tuple[bool, list[str]]:
    """The pass / fail list printed by --smoke. All scenarios pass and no startup error = green."""
    lines = [f"Smoke test: {len(results)} scenario(s), {balance.DEV_SMOKE_TIME:g} s each "
             f"at {balance.DEV_SMOKE_TIMESCALE:g}x"]
    for err in startup_errors:
        lines.append(f"FAIL  startup check - {err}")
    lines += [r.line() for r in results]
    ok = bool(results) and all(r.ok for r in results) and not startup_errors
    failed = sum(not r.ok for r in results) + len(startup_errors)
    lines.append("SMOKE OK" if ok else f"SMOKE FAILED ({failed} problem(s))" if results else "SMOKE FAILED (no scenarios)")
    return ok, lines
