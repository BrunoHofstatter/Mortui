"""Scenarios (doc 13 §5). Pure module: no pygame.

A scenario is a short header + an ordered list of console command lines, kept in dev/scenarios.py
(plain Python, loaded by path, hot-reloadable with `reload scenarios`). There is no second format: setup
lines are ordinary console commands, run through the same registry as the console and the dev keys.

Loading (doc 13 §5.2):
1. EVERY setup line (and the overlay names) is checked first. One bad line -> nothing runs, the match
   that was running stays, and the error names the line.
2. A fresh match is built from `difficulty` + `seed` (the same start the Play button will use).
3. The setup lines run in order. One that fails while running stops the rest and is reported.
4. The scenario's overlays are turned on.

Same seed + same setup = the same state every time (F9 / `scenario reset`).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from mortui.core.commands import CHOICE, Arg, CommandError, did_you_mean

DIFFICULTIES = ("easy", "hard")
REQUIRED = ("name", "about", "difficulty", "seed", "setup")
OPTIONAL = ("overlays",)
DEFAULT_ID = "sandbox"


class ScenarioError(Exception):
    """A scenario that can't load. The message names the scenario and the bad line."""


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str
    about: str
    difficulty: str
    seed: int
    setup: tuple[str, ...] = ()
    overlays: tuple[str, ...] = ()


# Used when dev/scenarios.py is missing or has no valid `sandbox`: test mode must always start.
FALLBACK_SANDBOX = Scenario(DEFAULT_ID, "Sandbox", "Empty match, nothing set up (built-in fallback).",
                            "easy", 0, (), ())


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parse_scenarios(data) -> tuple[dict[str, Scenario], list[str]]:
    """The SCENARIOS dict of the file -> (valid scenarios in file order, problems).
    A broken entry is left out and named in the problems; the others still load."""
    if not isinstance(data, dict):
        return {}, ["dev/scenarios.py: SCENARIOS must be a dict of id -> scenario"]
    out: dict[str, Scenario] = {}
    problems: list[str] = []
    for sid, entry in data.items():
        where = f"scenario {sid!r}"
        if not isinstance(sid, str) or not sid or any(c.isspace() for c in sid):
            problems.append(f"{where}: the id must be one word")
            continue
        if not isinstance(entry, dict):
            problems.append(f"{where}: must be a dict (name, about, difficulty, seed, setup)")
            continue
        bad = []
        missing = [k for k in REQUIRED if k not in entry]
        if missing:
            bad.append(f"missing {', '.join(missing)}")
        unknown = sorted(k for k in entry if k not in REQUIRED + OPTIONAL)
        if unknown:
            bad.append(f"unknown field {', '.join(map(str, unknown))} (fields: {', '.join(REQUIRED + OPTIONAL)})")
        for k in ("name", "about"):
            if k in entry and not isinstance(entry[k], str):
                bad.append(f"'{k}' must be text")
        if "difficulty" in entry and entry["difficulty"] not in DIFFICULTIES:
            bad.append(f"'difficulty' must be {' or '.join(DIFFICULTIES)} (got {entry['difficulty']!r})")
        if "seed" in entry and not (_is_int(entry["seed"]) and entry["seed"] >= 0):
            bad.append(f"'seed' must be a whole number >= 0 (got {entry['seed']!r})")
        for k in ("setup", "overlays"):
            v = entry.get(k, [])
            if not isinstance(v, (list, tuple)) or not all(isinstance(x, str) for x in v):
                bad.append(f"'{k}' must be a list of text lines")
        if bad:
            problems.append(f"{where}: {'; '.join(bad)}")
            continue
        out[sid] = Scenario(sid, entry["name"], entry["about"], entry["difficulty"], entry["seed"],
                            tuple(entry["setup"]), tuple(entry.get("overlays", ())))
    return out, problems


def with_overrides(sc: Scenario, seed: int | None = None, difficulty: str | None = None) -> Scenario:
    """`--seed` / `--difficulty` (or `scenario load … seed=`) replace the scenario's own values."""
    changes = {}
    if seed is not None:
        changes["seed"] = int(seed)
    if difficulty is not None:
        changes["difficulty"] = difficulty
    return replace(sc, **changes) if changes else sc


def check(sc: Scenario, registry, ctx, overlay_names) -> list[str]:
    """Every problem of a scenario's setup lines and overlays (empty = it may load)."""
    errors = []
    for i, line in enumerate(sc.setup, 1):
        if not line.strip():
            continue
        try:
            calls = registry.parse(line, ctx)
        except CommandError as e:
            errors.append(f"setup line {i} '{line}': {e}")
            continue
        for call in calls:
            if call.command.name in ("scenario load", "scenario reset", "reload map", "restart"):
                errors.append(f"setup line {i} '{line}': a scenario's setup can't load or reset a scenario")
    names = list(overlay_names)
    for name in sc.overlays:
        if name not in names:
            errors.append(f"overlays: {did_you_mean(name, names, 'overlay')}")
    return errors


@dataclass
class LoadResult:
    scenario: Scenario
    ran: int = 0                          # setup lines that ran fine
    failed: str = ""                      # the line that failed while running, with its error
    output: list[str] | None = None


def load(sc: Scenario, registry, ctx, *, overlay_names, start_match: Callable[[Scenario], None],
         run_line: Callable[[str], tuple[bool, list[str]]], overlays_on: Callable[[tuple], None]) -> LoadResult:
    """Check, build a fresh match, run the setup, turn the overlays on (doc 13 §5.2).
    Raises ScenarioError (and does NOTHING) if any line or overlay is bad."""
    errors = check(sc, registry, ctx, overlay_names)
    if errors:
        more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
        raise ScenarioError(f"Scenario '{sc.id}' not loaded, nothing ran. {errors[0]}{more}")
    start_match(sc)
    result = LoadResult(sc, output=[])
    for i, line in enumerate(sc.setup, 1):
        if not line.strip():
            continue
        ok, out = run_line(line)
        result.output.extend(out)
        if not ok:
            result.failed = f"setup line {i} '{line}': {out[0] if out else 'failed'}"
            break
        result.ran += 1
    overlays_on(sc.overlays)
    return result


def describe(sc: Scenario) -> str:
    return f"{sc.id}: {sc.name} ({sc.difficulty}, seed {sc.seed}) — {sc.about}"


# ---- commands (doc 13 §5.2) ----------------------------------------------------------------------
def register_commands(reg) -> None:
    def ids(ctx):
        return list(getattr(ctx, "scenarios", None) or {})

    def show(ctx):
        cur = ctx.require_match().scenario_info
        return [f"Scenario {describe(cur)}", f"setup: {len(cur.setup)} line(s); F9 / 'scenario reset' loads it again."]

    def list_(ctx):
        book = ctx.scenarios
        if not book:
            return "No scenarios loaded (dev/scenarios.py)."
        return [describe(sc) for sc in book.values()]

    def load_(ctx, id, seed=None, difficulty=None):
        return ctx.load_scenario(id, seed=seed, difficulty=difficulty)

    def reset(ctx):
        return ctx.reset_scenario()

    def seed_ok(v):
        return None if v >= 0 else "must be 0 or more"

    reg.add("scenario", show, help="the scenario that's loaded")
    reg.add("scenario list", list_, help="every scenario in dev/scenarios.py")
    reg.add("scenario load", load_, args=[Arg("id", CHOICE, choices=ids, what="scenario")],
            options=[Arg("seed", "int", check=seed_ok, help="instead of the scenario's seed"),
                     Arg("difficulty", CHOICE, choices=list(DIFFICULTIES), help="instead of the scenario's")],
            help="fresh match from that scenario (checked first, then run)", example="scenario load sandbox seed=7")
    reg.add("scenario reset", reset, help="load the same scenario again from scratch (F9)")
