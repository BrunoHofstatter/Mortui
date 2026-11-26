"""The task framework (doc 08 §1). Pure module: no pygame.

Every task:
- reads its values from balance.TASKS[key][difficulty] (same mechanic on both difficulties, Hard only changes
  values) and fills its instruction text with them (data/texts.py TASK_INSTRUCTIONS),
- is ONE attempt: made by `make(key, difficulty, draw)` (a new random instance), started by `start(t)` when Ready
  is pressed, then driven by the TASK clock: `update(t)` (time limit, built-in timers) and its own input
  functions, all taking the task time `t` (s on the task clock, which stops under the pause menu),
- ends in `result` "win" or "fail" (with `why` and, if it has one, `solution()`),
- has a time limit (so it always ends) and optional hearts (a mistake costs 1; the last one fails it).

`draw` is where randomness comes from: StreamDraw (the match's `tasks` stream, doc 13 §8) in the game,
LocalDraw (random.Random(seed)) for `task <name> seed=n` and the 1,000-instance generator check (dev/validate.py).
Candidates are drawn by index from ranges, never from sets.

The registry (REGISTRY) holds the BUILT tasks in doc 08 §2 order; the power menu offers only these (plan §2.6).
"""

from __future__ import annotations

import random

import balance

DIFFICULTIES = ("easy", "hard")


class LocalDraw:
    """Draws from a private random.Random (practice seeds, generator checks). Never the global random."""

    def __init__(self, seed: int):
        self.r = random.Random(seed)

    def randint(self, what: str, a: int, b: int) -> int:
        return self.r.randint(a, b)

    def random(self, what: str) -> float:
        return self.r.random()

    def choice(self, what: str, items):
        items = list(items)
        return items[self.r.randrange(len(items))]


class StreamDraw:
    """Draws from one of the match's named streams (world.rng, `tasks`)."""

    def __init__(self, streams, stream: str = "tasks"):
        self.streams = streams
        self.stream = stream

    def randint(self, what: str, a: int, b: int) -> int:
        return self.streams.randint(self.stream, what, a, b)

    def random(self, what: str) -> float:
        return self.streams.random(self.stream, what)

    def choice(self, what: str, items):
        items = list(items)
        return items[self.streams.randint(self.stream, what, 0, len(items) - 1)]


class Task:
    """One attempt of one task. Subclasses set `key`, generate their instance in `setup()`, and call
    `win()` / `fail(why)` / `mistake(why)` from their input and `tick(t)`."""
    key = "task"
    has_hearts = False

    def __init__(self, difficulty: str, draw):
        if difficulty not in DIFFICULTIES:
            raise ValueError(f"difficulty must be one of {DIFFICULTIES}, got {difficulty!r}")
        self.difficulty = difficulty
        self.draw = draw
        self.v = dict(balance.TASKS[self.key][difficulty])     # copied: an attempt keeps its values (doc 13 §9)
        self.time_limit = float(self.v.get("time", 0.0))      # tasks with a built-in limit set it in setup()
        self.hearts_max = int(self.v.get("hearts", 0)) if self.has_hearts else 0
        self.hearts = self.hearts_max
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.result: str | None = None          # None (running / not started) | "win" | "fail"
        self.why = ""
        self.mistakes = 0
        self.setup()

    # ---- for subclasses ------------------------------------------------------------------------------
    def setup(self) -> None:
        pass

    def tick(self, t: float) -> None:
        """Built-in timers (called by update while running)."""

    def instruction_values(self) -> dict:
        return {k: nice(x) for k, x in self.v.items()}

    def instruction(self) -> str:
        from mortui.data import texts
        return texts.fill(texts.TASK_INSTRUCTIONS.get(self.key, ""), self.instruction_values())

    def solution(self) -> str | None:
        """The correct answer / solution shown on a fail (None = nothing extra, doc 08 §1)."""
        return None

    def answer_hint(self) -> str | None:
        """`task answer on`: the solution while playing."""
        return self.solution()

    def details(self) -> dict:
        return {}

    # ---- shared --------------------------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.started_at is not None and self.result is None

    def start(self, t: float) -> None:
        """Ready pressed: the clock starts now (the Ready click is not task input, doc 08 §1)."""
        if self.started_at is None:
            self.started_at = t

    def elapsed(self, t: float) -> float:
        if self.started_at is None:
            return 0.0
        end = self.ended_at if self.ended_at is not None else t
        return max(0.0, end - self.started_at)

    def time_left(self, t: float) -> float:
        return max(0.0, self.time_limit - self.elapsed(t))

    def update(self, t: float) -> None:
        if not self.running:
            return
        self.tick(t)
        if self.running and self.elapsed(t) >= self.time_limit - 1e-9:
            self.fail("time", t)

    def win(self, t: float) -> None:
        if self.result is None:
            self.result, self.ended_at, self.why = "win", t, ""

    def fail(self, why: str, t: float) -> None:
        if self.result is None:
            self.result, self.ended_at, self.why = "fail", t, why

    def mistake(self, why: str, t: float) -> None:
        """A heart lost (tasks with hearts); the last one fails the attempt."""
        self.mistakes += 1
        if self.has_hearts:
            self.hearts = max(0, self.hearts - 1)
            if self.hearts <= 0:
                self.fail(why, t)
        else:
            self.fail(why, t)

    def debug_info(self, t: float) -> dict:
        info = {"task": self.key, "difficulty": self.difficulty,
                "state": self.result or ("running" if self.running else "instructions"),
                "time left": f"{self.time_left(t):.2f} / {self.time_limit:g} s"}
        if self.has_hearts:
            info["hearts"] = f"{self.hearts}/{self.hearts_max}"
        if self.why:
            info["why"] = self.why
        info.update(self.details())
        return info


def nice(x):
    """30.0 -> 30 (instruction texts show whole seconds without the .0)."""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


# ---- typed answers (doc 08 §1) ------------------------------------------------------------------
def type_char(buffer: str, ch: str) -> str:
    """Digits and one leading minus sign; at most TASK_INPUT_MAX_CHARS characters."""
    if len(buffer) >= balance.TASK_INPUT_MAX_CHARS:
        return buffer
    if ch.isdigit() and len(ch) == 1 and ch in "0123456789":
        return buffer + ch
    if ch == "-" and buffer == "":
        return "-"
    return buffer


def backspace(buffer: str) -> str:
    return buffer[:-1]


def parse_answer(buffer: str) -> int | None:
    """The typed whole number, or None (empty / a lone minus: Enter does nothing)."""
    if buffer in ("", "-"):
        return None
    try:
        return int(buffer)
    except ValueError:
        return None


# ---- the registry ------------------------------------------------------------------------------------
def registry() -> dict[str, type]:
    """Built tasks by key, in doc 08 §2 order."""
    from mortui.tasks import aim_test, quick_math, signal_conflict, timing_bar
    built = {c.key: c for c in (quick_math.QuickMath, aim_test.AimTest, timing_bar.TimingBar,
                                signal_conflict.SignalConflict)}
    return {k: built[k] for k in balance.TASK_ORDER if k in built}


def built() -> list[str]:
    return list(registry())


def make(key: str, difficulty: str, draw) -> Task:
    reg = registry()
    if key not in reg:
        raise KeyError(f"task {key!r} isn't built (built: {', '.join(reg)})")
    return reg[key](difficulty, draw)


# ---- the offer (doc 07 §5) ------------------------------------------------------------------------
def draw_offer(keys, last, k: int, draw) -> tuple[tuple[str, ...], bool]:
    """K tasks from `keys` (sorted first). A new offer is never the exact same set as `last` (up to k - 1 may
    repeat). With k or fewer tasks there is no choice: all of them, and the rule is skipped (returns
    (offer, skipped=True); plan §2.6). Offer order = TASK_ORDER order."""
    pool = sorted(keys, key=_order)
    if len(pool) <= k:
        return tuple(pool), last is not None
    same = tuple(sorted(last, key=_order)) if last else None
    out = None
    for _ in range(balance.TASK_OFFER_TRIES):
        rest = list(pool)
        got = []
        for _i in range(k):
            got.append(rest.pop(draw.randint("offer", 0, len(rest) - 1)))
        out = tuple(sorted(got, key=_order))
        if out != same:
            return out, False
    # (Practically unreachable) every try matched the last offer: swap one task for one that wasn't in it.
    others = [t for t in pool if t not in out]
    swapped = list(out)
    swapped[-1] = others[draw.randint("offer", 0, len(others) - 1)]
    return tuple(sorted(swapped, key=_order)), False


def _order(key: str) -> tuple:
    order = balance.TASK_ORDER
    return (order.index(key) if key in order else len(order), key)
