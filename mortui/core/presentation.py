"""Presentation data (slice 25): parts -> slides, read from dev/presentation.py. Pure module: no pygame.

The file (plain Python, loaded by path like dev/scenarios.py, so the copy next to Mortui.exe is the one used):

    PARTS = [
        {"name": "Creatures", "slides": [
            {"name": "Zombies", "difficulty": "easy", "seed": 1042, "setup": ["spawn zombie 8 at=ring:9"]},
            {"name": "Lineup", "scenario": "lineup"},          # a dev/scenarios.py scenario, its setup first
        ]},
    ]
    ALWAYS = ["buddha on"]        # every slide's setup ends with these lines

A slide may also have `"seed": "random"` (a new match seed every time it loads: e.g. the switch room changes) and
`waves`: a list of groups (each a list of command lines) run in turn, the first at once, then one every
`wave_every` game seconds (default PRESENT_WAVE_EVERY), A, B, A, B... (`next_wave` below; the runner lives in
scenes/presentation.py).

A slide is a scenario with no second format: `slide_scenario` turns it into a `Scenario` (setup = the base
scenario's setup + the slide's own lines + ALWAYS; difficulty / seed: the slide's, else the base's) that loads
through the same scenario loader as test mode (checked first, fresh match, setup run). Overlays never turn on
(the presentation hides every diagnostic). A broken part or slide is left out and named in the problems; the
rest still loads. Slide scenario ids are `present_<part>_<slide>` (1-based), so F9 and screenshots work.
"""

from __future__ import annotations

from dataclasses import dataclass

from mortui.core import scenarios as sc_mod

SLIDE_FIELDS = ("name", "scenario", "difficulty", "seed", "setup", "waves", "wave_every")
RANDOM = "random"                         # "seed": "random" -> a fresh match seed at every load
PART_FIELDS = ("name", "slides")
ID_PREFIX = "present"


@dataclass(frozen=True)
class Slide:
    name: str
    scenario: str | None = None           # base scenario id (dev/scenarios.py) or None
    difficulty: str | None = None
    seed: int | str | None = None         # a whole number, RANDOM, or None (the base scenario's)
    setup: tuple[str, ...] = ()
    waves: tuple[tuple[str, ...], ...] = ()
    wave_every: float | None = None       # game seconds between waves (None: PRESENT_WAVE_EVERY)


@dataclass(frozen=True)
class Part:
    name: str
    slides: tuple[Slide, ...]


@dataclass
class Deck:
    parts: list[Part]
    always: tuple[str, ...] = ()

    def slide_count(self) -> int:
        return sum(len(p.slides) for p in self.parts)

    def all_slides(self):
        """(part index, slide index, slide) for every slide, in file order (0-based)."""
        for pi, part in enumerate(self.parts):
            for si, slide in enumerate(part.slides):
                yield pi, si, slide


def slide_id(pi: int, si: int) -> str:
    """0-based indices -> the scenario id of that slide (1-based in the id)."""
    return f"{ID_PREFIX}_{pi + 1}_{si + 1}"


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _lines(v) -> bool:
    return isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v)


def parse(data, scenario_ids=None) -> tuple[Deck, list[str]]:
    """The file's names -> (deck, problems). `scenario_ids`: the base scenarios that exist (None = not checked)."""
    problems: list[str] = []
    if not isinstance(data, dict):
        return Deck([]), ["dev/presentation.py could not be read"]
    raw_parts = data.get("PARTS")
    if raw_parts is None:
        return Deck([]), ["dev/presentation.py has no PARTS"]
    always = data.get("ALWAYS", ())
    if not _lines(always):
        problems.append("ALWAYS must be a list of command lines (text)")
        always = ()
    if not isinstance(raw_parts, (list, tuple)):
        return Deck([], tuple(always)), problems + ["PARTS must be a list of parts"]
    parts: list[Part] = []
    for pi, raw in enumerate(raw_parts, 1):
        where = f"part {pi}"
        if not isinstance(raw, dict):
            problems.append(f"{where}: must be a dict (name, slides)")
            continue
        name = raw.get("name")
        if isinstance(name, str) and name.strip():
            where = f"part {pi} ({name})"
        bad = []
        if not (isinstance(name, str) and name.strip()):
            bad.append("'name' must be text")
        unknown = sorted(str(k) for k in raw if k not in PART_FIELDS)
        if unknown:
            bad.append(f"unknown field {', '.join(unknown)} (fields: {', '.join(PART_FIELDS)})")
        raw_slides = raw.get("slides")
        if not isinstance(raw_slides, (list, tuple)):
            bad.append("'slides' must be a list of slides")
        if bad:
            problems.append(f"{where}: {'; '.join(bad)}")
            continue
        slides = []
        for si, rs in enumerate(raw_slides, 1):
            slide, err = _parse_slide(rs, scenario_ids)
            if err:
                label = rs.get("name") if isinstance(rs, dict) and isinstance(rs.get("name"), str) else ""
                problems.append(f"{where}, slide {si}{f' ({label})' if label else ''}: {err}")
                continue
            slides.append(slide)
        if not slides:
            problems.append(f"{where}: no valid slide, left out")
            continue
        parts.append(Part(name.strip(), tuple(slides)))
    return Deck(parts, tuple(always)), problems


def _parse_slide(rs, scenario_ids) -> tuple[Slide | None, str]:
    if not isinstance(rs, dict):
        return None, f"must be a dict ({', '.join(SLIDE_FIELDS)})"
    bad = []
    name = rs.get("name")
    if not (isinstance(name, str) and name.strip()):
        bad.append("'name' must be text")
    unknown = sorted(str(k) for k in rs if k not in SLIDE_FIELDS)
    if unknown:
        bad.append(f"unknown field {', '.join(unknown)} (fields: {', '.join(SLIDE_FIELDS)})")
    base = rs.get("scenario")
    if base is not None and not isinstance(base, str):
        bad.append("'scenario' must be a scenario id (text)")
    elif base is not None and scenario_ids is not None and base not in scenario_ids:
        bad.append(f"no scenario {base!r} in dev/scenarios.py")
    diff = rs.get("difficulty")
    if diff is not None and diff not in sc_mod.DIFFICULTIES:
        bad.append(f"'difficulty' must be {' or '.join(sc_mod.DIFFICULTIES)} (got {diff!r})")
    seed = rs.get("seed")
    if seed is not None and seed != RANDOM and not (_is_int(seed) and seed >= 0):
        bad.append(f"'seed' must be a whole number >= 0 or \"{RANDOM}\" (got {seed!r})")
    if base is None and (diff is None or seed is None):
        bad.append("needs 'difficulty' and 'seed' (or a base 'scenario')")
    setup = rs.get("setup", ())
    if not _lines(setup):
        bad.append("'setup' must be a list of command lines (text)")
    waves = rs.get("waves", ())
    if not (isinstance(waves, (list, tuple)) and all(_lines(g) and g for g in waves)):
        bad.append("'waves' must be a list of groups, each a non-empty list of command lines (text)")
        waves = ()
    every = rs.get("wave_every")
    if every is not None and not (isinstance(every, (int, float)) and not isinstance(every, bool) and every > 0):
        bad.append(f"'wave_every' must be a number of seconds > 0 (got {every!r})")
    if every is not None and not waves:
        bad.append("'wave_every' needs 'waves'")
    if bad:
        return None, "; ".join(bad)
    return Slide(name.strip(), base, diff, seed, tuple(setup), tuple(tuple(g) for g in waves),
                 float(every) if every is not None else None), ""


def slide_scenario(deck: Deck, pi: int, si: int, scenarios: dict, fresh_seed: int = 0) -> sc_mod.Scenario:
    """The Scenario a slide loads as (`fresh_seed`: the seed of a "random" slide). Raises KeyError for a missing slide
    or base scenario."""
    slide = deck.parts[pi].slides[si]
    base = scenarios[slide.scenario] if slide.scenario is not None else None
    setup = (base.setup if base is not None else ()) + slide.setup + tuple(deck.always)
    part = deck.parts[pi]
    return sc_mod.Scenario(
        id=slide_id(pi, si),
        name=f"{part.name}: {slide.name}",
        about=f"Presentation, part {pi + 1} ({part.name}), slide {si + 1}/{len(part.slides)}"
              + (f", built on scenario '{slide.scenario}'" if slide.scenario else ""),
        difficulty=slide.difficulty if slide.difficulty is not None else base.difficulty,
        seed=fresh_seed if slide.seed == RANDOM else slide.seed if slide.seed is not None else base.seed,
        setup=setup,
        overlays=(),
    )


def find(deck: Deck, sid: str) -> tuple[int, int] | None:
    """A slide scenario id -> (part, slide) 0-based, or None."""
    for pi, si, _slide in deck.all_slides():
        if slide_id(pi, si) == sid:
            return pi, si
    return None


@dataclass
class Waves:
    """A slide's waves while it plays (scenes/presentation.py keeps one per match scene)."""
    groups: tuple[tuple[str, ...], ...]
    every: float
    next_at: float                        # game time of the next wave
    index: int = 0                        # the next group
    on: bool = True
    fired: int = 0
    skipped: int = 0
    force: bool = False                   # `waves now`: the next check fires, whatever the timer, cap or on / off


def next_wave(w: Waves, now: float, alive: int, cap: int) -> tuple[int | None, str]:
    """One check (every frame). Returns (group index to run now or None, what happened: "" | "fire" | "skip").
    Forced (`waves now`): the next group at once, even over the cap or while off (on / off stays as it was); the
    timer starts again from now. Otherwise: due and under the cap: that group, the next one queued. Due at or over
    the cap: skipped (the turn moves on, so the A / B order stays). Off: nothing (the timer waits)."""
    if not w.groups:
        return None, ""
    if w.force:
        w.force = False
    elif not w.on or now < w.next_at:
        return None, ""
    elif alive >= cap:
        w.next_at = now + w.every
        w.index = (w.index + 1) % len(w.groups)
        w.skipped += 1
        return None, "skip"
    w.next_at = now + w.every
    group = w.index
    w.index = (w.index + 1) % len(w.groups)
    w.fired += 1
    return group, "fire"


def step(index: int, count: int, delta: int) -> int:
    """Next / previous slide inside a part: clamped to the part (no wrap-around)."""
    if count <= 0:
        return 0
    return max(0, min(count - 1, index + delta))
