"""Slice 2: scenarios are checked first, then run; one bad line runs nothing; same seed + same setup ->
the same rng draws. Pure: a fake match built from Streams, no pygame."""

from __future__ import annotations

import pytest

from mortui.core import loader, paths
from mortui.core import scenarios as sc_mod
from mortui.core.commands import INT, Arg, CommandError, Registry
from mortui.core.rng import Streams
from mortui.core.scenarios import Scenario, ScenarioError


class FakeApp:
    """Just enough of the App for scenarios.load: a registry, a 'match' with rng streams, a ran list."""

    def __init__(self):
        self.reg = Registry()
        self.ran: list[str] = []
        self.match: Streams | None = None
        self.matches_built = 0
        self.overlays: set[str] = set()
        self.draws: list = []

        def mark(ctx, word):
            ctx.ran.append(word)
            return f"marked {word}"

        def draw(ctx, n=1):
            for _ in range(n):
                ctx.draws.append(ctx.match.randint("spawn", "test", 1, 1000))
            return f"drew {n}"

        def boom(ctx):
            raise CommandError("boom refused while running")

        self.reg.add("mark", mark, args=[Arg("word")], help="t")
        self.reg.add("draw", draw, args=[Arg("n", INT, optional=True, default=1)], help="t")
        self.reg.add("boom", boom, help="t")
        sc_mod.register_commands(self.reg)

    def start(self, sc: Scenario) -> None:
        self.match = Streams(sc.seed)
        self.matches_built += 1
        self.draws = []
        self.overlays = set()

    def run_line(self, line: str):
        try:
            return True, self.reg.run(line, self)
        except CommandError as e:
            return False, [str(e)]

    def load(self, sc: Scenario, overlay_names=("tiles", "objects")):
        return sc_mod.load(sc, self.reg, self, overlay_names=overlay_names, start_match=self.start,
                           run_line=self.run_line, overlays_on=lambda names: self.overlays.update(names))


def _sc(setup, overlays=(), seed=1001, sid="t"):
    return Scenario(sid, "Test", "about", "easy", seed, tuple(setup), tuple(overlays))


def test_good_scenario_runs_every_line_in_order_and_turns_overlays_on():
    app = FakeApp()
    result = app.load(_sc(["mark a", "mark b; mark c"], overlays=["tiles"]))
    assert app.ran == ["a", "b", "c"]
    assert result.ran == 2 and not result.failed
    assert app.overlays == {"tiles"}
    assert app.matches_built == 1


def test_one_bad_line_runs_nothing_and_names_the_line():
    app = FakeApp()
    with pytest.raises(ScenarioError) as e:
        app.load(_sc(["mark a", "makr b", "mark c"]))
    assert app.ran == []                      # not even the good first line
    assert app.matches_built == 0             # the old match stays
    msg = str(e.value)
    assert "line 2" in msg and "makr" in msg and "Did you mean 'mark'" in msg


def test_bad_argument_and_bad_overlay_also_run_nothing():
    app = FakeApp()
    with pytest.raises(ScenarioError, match="line 1"):
        app.load(_sc(["draw many"]))
    with pytest.raises(ScenarioError, match="overlay 'tilez'"):
        app.load(_sc(["mark a"], overlays=["tilez"]))
    assert app.ran == [] and app.matches_built == 0


def test_setup_cannot_load_a_scenario():
    app = FakeApp()
    with pytest.raises(ScenarioError, match="can't load or reset"):
        app.load(_sc(["scenario reset"]))


def test_a_line_failing_while_running_stops_the_rest():
    app = FakeApp()
    result = app.load(_sc(["mark a", "boom", "mark c"]))
    assert app.ran == ["a"]
    assert result.ran == 1
    assert "line 2 'boom'" in result.failed and "boom refused" in result.failed


def test_same_seed_same_setup_same_draws():
    a, b = FakeApp(), FakeApp()
    a.load(_sc(["draw 5", "draw 3"], seed=1042))
    b.load(_sc(["draw 5", "draw 3"], seed=1042))
    assert a.draws == b.draws and len(a.draws) == 8
    # Loading again (F9) gives the same draws again: nothing of the old match survives.
    first = list(a.draws)
    a.load(_sc(["draw 5", "draw 3"], seed=1042))
    assert a.draws == first
    c = FakeApp()
    c.load(_sc(["draw 5", "draw 3"], seed=7))
    assert c.draws != first


def test_overrides_replace_seed_and_difficulty():
    sc = _sc([], seed=5)
    assert sc_mod.with_overrides(sc) is sc
    got = sc_mod.with_overrides(sc, seed=9, difficulty="hard")
    assert (got.seed, got.difficulty, got.id) == (9, "hard", "t")


def test_parse_scenarios_keeps_good_ones_and_names_bad_ones():
    data = {
        "ok": {"name": "A", "about": "b", "difficulty": "easy", "seed": 1, "setup": ["mark a"]},
        "no_seed": {"name": "A", "about": "b", "difficulty": "easy", "setup": []},
        "bad_diff": {"name": "A", "about": "b", "difficulty": "medium", "seed": 1, "setup": []},
        "bad_setup": {"name": "A", "about": "b", "difficulty": "hard", "seed": 1, "setup": "mark a"},
        "typo": {"name": "A", "about": "b", "difficulty": "hard", "seed": 1, "setup": [], "overlay": []},
        "two words": {"name": "A", "about": "b", "difficulty": "hard", "seed": 1, "setup": []},
    }
    good, problems = sc_mod.parse_scenarios(data)
    assert list(good) == ["ok"]
    text = "\n".join(problems)
    assert "'no_seed': missing seed" in text
    assert "'bad_diff'" in text and "medium" in text
    assert "'bad_setup'" in text and "'setup' must be a list" in text
    assert "'typo'" in text and "unknown field overlay" in text
    assert "'two words'" in text
    assert sc_mod.parse_scenarios([])[1]


def test_scenario_file_parses_and_has_sandbox():
    data = loader.load_data_file(paths.SCENARIOS_FILE, "dev/scenarios.py")
    good, problems = sc_mod.parse_scenarios(data["SCENARIOS"])
    assert not problems
    assert sc_mod.DEFAULT_ID in good
    assert good["sandbox"].difficulty == "easy"
