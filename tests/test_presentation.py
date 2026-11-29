"""Slice 25: presentation data (parse, problems, slide -> scenario, next / prev clamping), the real
dev/presentation.py, and the clue showcase (a note on every spot of a room, own texts, picking one leaves the
rest). Pure logic: no window."""

from __future__ import annotations

import pytest

import balance
from mortui.core import loader, paths
from mortui.core import presentation as pres
from mortui.core import scenarios as sc_mod
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.mapdata import MapData
from mortui.systems import clue
from mortui.world import mapstate as ms
from mortui.world.world import World

BASE = {"lineup": sc_mod.Scenario("lineup", "Lineup", "x", "hard", 7, ("ai off", "labels on"), ("hitboxes",))}


def slide(**kw):
    out = {"name": "S", "difficulty": "easy", "seed": 1, "setup": ["god on"]}
    out.update(kw)
    return out


# ---- parse ------------------------------------------------------------------------------------------------
def test_parse_keeps_order_and_names():
    data = {"PARTS": [{"name": "A", "slides": [slide(name="one"), slide(name="two")]},
                      {"name": "B", "slides": [slide(name="three")]}],
            "ALWAYS": ["buddha on"]}
    deck, problems = pres.parse(data)
    assert problems == []
    assert [p.name for p in deck.parts] == ["A", "B"]
    assert [s.name for s in deck.parts[0].slides] == ["one", "two"]
    assert deck.always == ("buddha on",)
    assert deck.slide_count() == 3
    assert [(pi, si) for pi, si, _ in deck.all_slides()] == [(0, 0), (0, 1), (1, 0)]


def test_bad_slides_are_left_out_and_named():
    data = {"PARTS": [{"name": "A", "slides": [
        slide(name="ok"),
        slide(name="bad diff", difficulty="medium"),
        slide(name="bad seed", seed=-1),
        {"name": "no seed", "difficulty": "easy"},
        slide(name="typo", setpu=[]),
        slide(name="lines", setup="god on"),
        "not a dict",
    ]}]}
    deck, problems = pres.parse(data)
    assert [s.name for s in deck.parts[0].slides] == ["ok"]
    assert len(problems) == 6
    assert any("bad diff" in p and "difficulty" in p for p in problems)
    assert any("unknown field setpu" in p for p in problems)
    assert any("needs 'difficulty' and 'seed'" in p for p in problems)


def test_bad_parts_and_files():
    deck, problems = pres.parse({"PARTS": [{"name": "Empty", "slides": []}, {"slides": [slide()]}, 3]})
    assert deck.parts == []
    assert len(problems) == 3
    assert pres.parse({})[1] == ["dev/presentation.py has no PARTS"]
    assert pres.parse({"PARTS": "x"})[1] == ["PARTS must be a list of parts"]
    assert "ALWAYS" in pres.parse({"PARTS": [], "ALWAYS": [1]})[1][0]


def test_base_scenario_must_exist_when_checked():
    data = {"PARTS": [{"name": "A", "slides": [{"name": "L", "scenario": "lineup"}, {"name": "X", "scenario": "nope"}]}]}
    deck, problems = pres.parse(data, scenario_ids={"lineup"})
    assert [s.name for s in deck.parts[0].slides] == ["L"]
    assert "no scenario 'nope'" in problems[0]
    deck, problems = pres.parse(data)               # unchecked: both kept
    assert len(deck.parts[0].slides) == 2 and problems == []


# ---- slide -> scenario ------------------------------------------------------------------------------------
def test_slide_scenario_setup_order_and_defaults():
    data = {"PARTS": [{"name": "Creatures", "slides": [
        slide(name="Own", difficulty="hard", seed=5, setup=["spawn zombie 3"]),
        {"name": "Built", "scenario": "lineup", "setup": ["anim walk all"]},
        {"name": "Seeded", "scenario": "lineup", "seed": 9, "difficulty": "easy"},
    ]}], "ALWAYS": ["god off", "buddha on"]}
    deck, _ = pres.parse(data, set(BASE))
    own = pres.slide_scenario(deck, 0, 0, BASE)
    assert own.id == "present_1_1" and own.difficulty == "hard" and own.seed == 5
    assert own.setup == ("spawn zombie 3", "god off", "buddha on")
    assert own.overlays == ()
    built = pres.slide_scenario(deck, 0, 1, BASE)
    assert built.setup == ("ai off", "labels on", "anim walk all", "god off", "buddha on")
    assert (built.difficulty, built.seed) == ("hard", 7)
    assert built.overlays == ()                      # the presentation never turns overlays on
    seeded = pres.slide_scenario(deck, 0, 2, BASE)
    assert (seeded.difficulty, seeded.seed) == ("easy", 9)


def test_slide_ids_and_step_clamp():
    assert pres.slide_id(0, 0) == "present_1_1"
    assert pres.slide_id(4, 6) == "present_5_7"
    assert pres.step(0, 5, -1) == 0
    assert pres.step(4, 5, 1) == 4
    assert pres.step(2, 5, 1) == 3
    assert pres.step(0, 0, 1) == 0


def test_the_real_file_parses_with_buddha_everywhere():
    data = loader.load_data_file(paths.PRESENTATION_FILE, "dev/presentation.py")
    scen = loader.load_data_file(paths.SCENARIOS_FILE, "dev/scenarios.py")
    scenarios, _ = sc_mod.parse_scenarios(scen["SCENARIOS"])
    deck, problems = pres.parse(data, set(scenarios))
    assert problems == []
    assert deck.parts and all(p.slides for p in deck.parts)
    for pi, si, _s in deck.all_slides():
        sc = pres.slide_scenario(deck, pi, si, scenarios)
        assert sc.setup[-1] == "buddha on"
        assert "god on" not in sc.setup[sc.setup.index("god off"):]


# ---- clue showcase ----------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, seed=1042):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    return World(ms.MapState(map_data), seed, clock, events, difficulty="easy")


def test_showcase_puts_a_note_with_its_own_text_on_every_spot(map_data):
    w = make_world(map_data)
    ids = clue.showcase(w, "Dining Room")
    assert ids == sorted(clue.spots_in(w, "Dining Room"))
    assert sorted(w.clue.notes) == ids
    texts = [n.clue_id for n in w.clue.notes.values()]
    assert len(set(texts)) == len(texts)             # no repeats
    assert all(t in {c["id"] for c in clue.clue_data.CLUES} for t in texts)
    assert w.clue.branch == clue.SHOWCASE
    again = make_world(map_data)                     # same seed, same texts
    clue.showcase(again, "Dining Room")
    assert [n.clue_id for n in again.clue.notes.values()] == texts


def test_showcase_pickup_leaves_the_rest(map_data):
    w = make_world(map_data)
    ids = clue.showcase(w, "Dining Room")
    first, second = ids[0], ids[1]
    assert clue.pick_up(w, first)
    assert w.clue.clue_id == w.clue.notes[first].clue_id and w.clue.panel_open
    assert not w.clue.notes[first].alive
    assert all(w.clue.notes[s].alive for s in ids[1:])
    assert clue.pick_up(w, second)                   # a second note can be read too
    assert w.clue.clue_id == w.clue.notes[second].clue_id
    assert clue.shown_clue(w)["id"] == w.clue.notes[second].clue_id


def test_showcase_refuses_a_room_without_spots(map_data):
    w = make_world(map_data)
    with pytest.raises(ValueError):
        clue.showcase(w, "Kitchen")


# ---- rework 2026-11-29: waves, random seed --------------------------------------------------------------------
def test_waves_and_random_seed_parse():
    data = {"PARTS": [{"name": "A", "slides": [
        slide(name="Fight", waves=[["spawn zombie 3"], ["spawn bat 2", "spawn tank"]], wave_every=10),
        slide(name="Rand", seed="random"),
        slide(name="Bad waves", waves=[[]]),
        slide(name="Bad every", waves=[["spawn zombie"]], wave_every=0),
        slide(name="Every alone", wave_every=5),
        slide(name="Bad seed", seed="sometimes"),
    ]}]}
    deck, problems = pres.parse(data)
    fight, rand = deck.parts[0].slides
    assert fight.waves == (("spawn zombie 3",), ("spawn bat 2", "spawn tank")) and fight.wave_every == 10.0
    assert rand.seed == pres.RANDOM
    assert len(problems) == 4
    assert pres.slide_scenario(deck, 0, 1, {}, fresh_seed=77).seed == 77
    assert pres.slide_scenario(deck, 0, 0, {}, fresh_seed=77).seed == 1        # a fixed seed stays
    assert pres.slide_scenario(deck, 0, 0, {}).setup == ("god on",)            # waves are not setup lines
    assert pres.find(deck, "present_1_2") == (0, 1) and pres.find(deck, "present_9_9") is None


def test_next_wave_alternates_waits_and_skips_over_the_cap():
    w = pres.Waves((("a",), ("b",)), every=15.0, next_at=0.0)
    assert pres.next_wave(w, 0.0, alive=0, cap=30) == (0, "fire")           # the first group at once
    assert pres.next_wave(w, 14.9, alive=0, cap=30) == (None, "")
    assert pres.next_wave(w, 15.0, alive=5, cap=30) == (1, "fire")
    assert pres.next_wave(w, 30.0, alive=30, cap=30) == (None, "skip")       # too many alive: A is skipped...
    assert pres.next_wave(w, 45.0, alive=0, cap=30) == (1, "fire")           # ...and the turn moved on to B
    assert (w.fired, w.skipped) == (3, 1)
    w.on = False
    assert pres.next_wave(w, 100.0, alive=0, cap=30) == (None, "")
    w.on = True
    assert pres.next_wave(w, 100.0, alive=0, cap=30) == (0, "fire")


def test_the_real_file_has_the_agreed_coins_and_no_aim_lock():
    data = loader.load_data_file(paths.PRESENTATION_FILE, "dev/presentation.py")
    deck, problems = pres.parse(data)
    assert problems == []
    for pi, si, s in deck.all_slides():
        assert not any(line.split()[0] == "aim" for line in s.setup), s.name      # the mouse always aims
        free = s.name == "Free play"
        assert ("coins 3141592" in s.setup) != free, s.name


def test_waves_now_skips_the_timer_and_the_cap_and_keeps_on_off():
    w = pres.Waves((("a",), ("b",)), every=15.0, next_at=10.0)
    w.force = True
    assert pres.next_wave(w, 2.0, alive=99, cap=30) == (0, "fire")           # before the timer, over the cap
    assert w.next_at == 17.0 and not w.force                                  # the timer starts again from now
    assert pres.next_wave(w, 10.0, alive=0, cap=30) == (None, "")             # the old due time is gone
    w.on = False
    w.force = True
    assert pres.next_wave(w, 11.0, alive=0, cap=30) == (1, "fire")
    assert not w.on                                                           # still off
    assert pres.next_wave(w, 60.0, alive=0, cap=30) == (None, "")
