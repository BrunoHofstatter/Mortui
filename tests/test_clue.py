"""Slice 19: clue extractor & 93 clues, clue placement & branch rule, reveal / line of sight / fade / pickup / panel,
round-1 rumor across relaunches (save.json vs test-mode in-memory save), Aim Test & Signal Conflict. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.core.save import Save
from mortui.data import clues as clue_data
from mortui.devmode import checks
from mortui.mapdata import MapData
from mortui.systems import clue, doors, interact, power
from mortui.tasks import aim_test, signal_conflict
from mortui.tasks import base as tb
from mortui.ui.messages import MessageQueue
from mortui.world import mapstate as ms
from mortui.world.world import World
from tools import extract_clues

DT = 1 / 60
DINING_SPOT = 114      # Dining Room spot behind the long table
LIBRARY, MASTER, TAXIDERMY = 50, 74, 75


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, seed=1042, coins=10_000, difficulty="easy"):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), seed, clock, events, difficulty=difficulty)
    w.flow_budget = 100_000
    w.wallet.coins = float(coins)
    w.events_seen = []
    events.subscribe(lambda e: w.events_seen.append(e), kinds=("clue", "announce", "power"))
    return w


def step(w, n=1):
    for _ in range(n):
        steps = w.clock.advance(DT)
        w.clock.run_steps(steps, w.update)
        power.update(w)


# ---- extractor & clues data -------------------------------------------------------------------------
def test_extractor_finds_31_per_room_unique_ids_and_matches_generated_file():
    fresh, problems = extract_clues.generate()
    assert problems == []
    with open(extract_clues.TARGET, encoding="utf-8") as f:
        assert f.read() == fresh
    assert len(clue_data.CLUES) == 93
    ids = [c["id"] for c in clue_data.CLUES]
    assert len(set(ids)) == 93
    for room in balance.POWER_ROOMS:
        mine = [c for c in clue_data.CLUES if c["room"] == room]
        assert len(mine) == 31
        for style, count in extract_clues.STYLE_COUNTS.items():
            assert sum(1 for c in mine if c["style"] == style) == count


def test_clue_display_rules():
    first_letter = [c for c in clue_data.CLUES if c["display"] == "first_letter"]
    numbers = [c for c in clue_data.CLUES if c["display"] == "numbers"]
    acrostics = [c for c in clue_data.CLUES if c["display"] == "lines"]
    assert len(first_letter) == 6 and len(numbers) == 6 and len(acrostics) == 6
    for c in first_letter:
        assert all(w[:1].isupper() for w in c["text"].split())
    for c in numbers:
        parts = [p.strip() for p in c["text"].split("·")]
        assert len(parts) >= 3 and all(p.isdigit() for p in parts)
    for c in acrostics:
        assert len(c["text"].splitlines()) >= 3
    for c in clue_data.CLUES:
        assert "*" not in c["text"]


# ---- placement & branch rule ------------------------------------------------------------------------
def test_clue_placement_distribution_and_switch_pool(map_data):
    branches = {"start": 0, "second": 0}
    for seed in range(120):
        w = make_world(map_data, seed=seed)
        cs = w.clue
        assert cs.branch in branches
        branches[cs.branch] += 1
        c = clue.clue(cs.clue_id)
        assert c is not None and c["room"] == power.switch_room_name(w)
        if cs.branch == "start":
            assert len(cs.notes) == 1
            sid = next(iter(cs.notes))
            assert clue.spot_room(w, sid) == balance.CLUE_START_ROOM
        else:
            assert len(cs.notes) == 2
            rooms = {clue.spot_room(w, sid) for sid in cs.notes}
            assert rooms == set(balance.CLUE_BRANCH_ROOMS)
    # 33% start / 67% second across 120 seeds: both well represented
    assert 20 <= branches["start"] <= 60
    assert 60 <= branches["second"] <= 100


def test_branch_rule_dining_first_removes_trophy_note(map_data):
    w = make_world(map_data, seed=1042)
    clue.set_spot(w, DINING_SPOT)
    assert w.clue.branch == "second" and len(w.clue.notes) == 2
    dining_note = next(n for n in w.clue.notes.values() if clue.spot_room(w, n.id) == "Dining Room")
    trophy_note = next(n for n in w.clue.notes.values() if clue.spot_room(w, n.id) == "Trophy Room")
    assert dining_note.alive and trophy_note.alive
    dining_letter = next(k for k, r in map_data.rooms.items() if r.name == "Dining Room")
    trophy_letter = next(k for k, r in map_data.rooms.items() if r.name == "Trophy Room")
    doors.unlock(w, [dining_letter], "door")
    assert w.clue.kept_room == "Dining Room"
    assert dining_note.alive
    assert not trophy_note.alive and trophy_note.why == "other_room" and trophy_note.alpha == 0.0
    # Opening Trophy afterwards doesn't bring its note back or touch the Dining note
    doors.unlock(w, [trophy_letter], "door")
    assert dining_note.alive and not trophy_note.alive


def test_branch_rule_trophy_first_removes_dining_note(map_data):
    w = make_world(map_data, seed=1042)
    clue.set_spot(w, DINING_SPOT)
    dining_note = next(n for n in w.clue.notes.values() if clue.spot_room(w, n.id) == "Dining Room")
    trophy_note = next(n for n in w.clue.notes.values() if clue.spot_room(w, n.id) == "Trophy Room")
    trophy_letter = next(k for k, r in map_data.rooms.items() if r.name == "Trophy Room")
    doors.unlock(w, [trophy_letter], "door")
    assert w.clue.kept_room == "Trophy Room"
    assert trophy_note.alive and not dining_note.alive and dining_note.why == "other_room"


def test_switch_move_updates_clue_pool_and_set_clue_checks_room(map_data):
    w = make_world(map_data, seed=1042)
    power.set_switch(w, LIBRARY)
    clue.set_clue(w, "L9")
    assert w.clue.clue_id == "L9"
    with pytest.raises(ValueError):
        clue.set_clue(w, "M9")
    power.set_switch(w, MASTER)
    assert w.clue.clue_id == "M9"


# ---- reveal, line of sight, fade, pickup, panel, no map icon ----------------------------------------
def test_note_hidden_behind_tall_obstacle_fades_in_out_and_no_map_icon(map_data):
    w = make_world(map_data, seed=1042)
    clue.set_spot(w, DINING_SPOT)
    dining_letter = next(k for k, r in map_data.rooms.items() if r.name == "Dining Room")
    doors.unlock(w, [dining_letter], "door")
    note = w.clue.notes[DINING_SPOT]
    p = w.player
    # Never on the minimap
    assert not any(o.type == "clue" for o in w.visibility.seen_objects)
    # 5 tiles south of #114, behind the tall obstacle (O): invisible even inside 7 tiles
    p.x, p.y = 297.5, 52.5
    d, visible = clue.sees(w, note, p.x, p.y)
    assert d < balance.CLUE_REVEAL_DISTANCE and not visible
    step(w, 30)
    assert note.alpha == 0.0 and note.state == "hidden" and not note.sees
    # East of the obstacle, clear LOS within 7 tiles: fades in over CLUE_FADE_TIME
    p.x, p.y = 302.5, 48.5
    d, visible = clue.sees(w, note, p.x, p.y)
    assert d < balance.CLUE_REVEAL_DISTANCE and visible
    half = round((balance.CLUE_FADE_TIME / 2) / DT)
    step(w, half)
    assert 0.3 < note.alpha < 0.7 and note.state == "shown"
    step(w, half + 5)
    assert note.alpha == pytest.approx(1.0)
    # Stepping beyond CLUE_REVEAL_DISTANCE fades it back out
    p.x, p.y = note.x + balance.CLUE_REVEAL_DISTANCE + 2.0, note.y
    step(w, round(balance.CLUE_FADE_TIME / DT) + 5)
    assert note.alpha == 0.0 and note.state == "hidden"


def test_pickup_opens_panel_without_pausing_and_c_toggles(map_data):
    w = make_world(map_data, seed=1042)
    clue.set_spot(w, DINING_SPOT)
    dining_letter = next(k for k, r in map_data.rooms.items() if r.name == "Dining Room")
    doors.unlock(w, [dining_letter], "door")
    p = w.player
    # Walk close with clear sight
    p.x, p.y = 298.9, 47.5
    step(w, 10)
    assert interact.prompt(w, p) == ("clue", "prompt", {})
    w.interact.press_queued = True
    step(w, 1)
    assert w.clue.taken and w.clue.panel_open and clue.panel_visible(w)
    assert not w.clue.notes[DINING_SPOT].alive and w.clue.notes[DINING_SPOT].state == "taken"
    assert not w.clock.paused                       # reading never pauses
    assert clue.toggle_panel(w) is False and not clue.panel_visible(w)
    assert clue.toggle_panel(w) is True and clue.panel_visible(w)


# ---- round-1 rumor & save persistence ---------------------------------------------------------------
def test_rumor_shows_first_two_normal_matches_across_relaunches_and_not_third(map_data, tmp_path):
    save_file = str(tmp_path / "save.json")
    # Match 1
    s1 = Save(save_file)
    w1 = make_world(map_data, seed=1)
    assert clue.round_ended(w1, 1, s1) is True
    assert w1.clue.rumor == "showing" and s1.get("power_hint_matches") == 1
    ev = [e for e in w1.events_seen if e.kind == "announce" and e.data.get("key") == "rumor_r1"]
    assert len(ev) == 1 and ev[0].data.get("duration") == math.inf
    # Dismiss removes it from the queue
    q = MessageQueue()
    q.push("rumor", kind="rumor", duration=math.inf, tag="rumor_r1")
    q.update(1.0)
    assert q.showing("rumor_r1")
    assert clue.dismiss_rumor(w1, "E") is True and w1.clue.rumor == "dismissed"
    q.dismiss("rumor_r1")
    assert not q.showing("rumor_r1") and q.active is None

    # Relaunch -> Match 2
    s2 = Save(save_file)
    assert s2.get("power_hint_matches") == 1
    w2 = make_world(map_data, seed=2)
    assert clue.round_ended(w2, 1, s2) is True
    assert w2.clue.rumor == "showing" and s2.get("power_hint_matches") == 2

    # Relaunch -> Match 3: no rumor
    s3 = Save(save_file)
    assert s3.get("power_hint_matches") == 2
    w3 = make_world(map_data, seed=3)
    assert clue.round_ended(w3, 1, s3) is False
    assert w3.clue.rumor is None and s3.get("power_hint_matches") == 2

    # Test-mode in-memory save never touches disk
    mem = Save()
    assert mem.in_memory
    w_test = make_world(map_data, seed=4)
    assert clue.round_ended(w_test, 1, mem) is True
    assert Save(save_file).get("power_hint_matches") == 2


# ---- Aim Test & Signal Conflict ---------------------------------------------------------------------
@pytest.mark.parametrize("diff", ["easy", "hard"])
@pytest.mark.parametrize("key", ["aim_test", "signal_conflict"])
def test_new_task_generators_50_instances(key, diff):
    assert checks.task_instance_problems(key, diff, 50) == []


def test_aim_test_click_empty_fade_and_win():
    t = aim_test.AimTest("hard", tb.LocalDraw(4))
    v = balance.TASKS["aim_test"]["hard"]
    assert t.time_limit == pytest.approx(v["targets"] * v["target_life"])
    assert f"{v['targets']} targets" in t.instruction()
    assert f"miss {v['hearts'] - 1}" in t.instruction()
    t.start(0.0)
    # Click empty space: costs nothing
    ox = 0.0 if t.pos[0] > t.radius * 2 else t.arena[0]
    oy = 0.0 if t.pos[1] > t.radius * 2 else t.arena[1]
    assert t.click(ox, oy, 0.2) is None
    assert t.hearts == v["hearts"] and t.index == 0
    # Let one target fade: loses a heart, advances to next target
    t.update(t.life + 0.01)
    assert t.hearts == v["hearts"] - 1 and t.index == 1 and t.running
    # Hit all remaining targets -> win
    now = t.life + 0.01
    while t.running:
        now += 0.1
        assert t.click(t.pos[0], t.pos[1], now) is True
    assert t.result == "win" and t.hits == v["targets"] - 1


def test_signal_conflict_grace_wrong_and_solution():
    t = signal_conflict.SignalConflict("easy", tb.LocalDraw(2))
    t.start(0.0)
    now = 0.0
    # Advance until a rule-switch prompt
    while t.running and not t.prompt["switch"]:
        now += t.grace + 0.05
        assert t.press_dir(signal_conflict.answer(t.prompt), now) is True
    assert t.running and t.prompt["switch"]
    # During switch_grace, even a wrong direction is ignored and costs no heart
    hearts_before = t.hearts
    wrong = next(d for d in signal_conflict.DIRECTIONS if d != signal_conflict.answer(t.prompt))
    assert t.press_dir(wrong, now + t.grace * 0.5) is None
    assert t.hearts == hearts_before
    # After grace, wrong presses cost hearts until failure, and solution shows the last prompt's rule + answer
    now += t.grace + 0.05
    while t.running:
        wrong = next(d for d in signal_conflict.DIRECTIONS if d != signal_conflict.answer(t.prompt))
        assert t.press_dir(wrong, now) is False
        now += t.grace + 0.05
    assert t.result == "fail" and t.hearts == 0
    sol = t.solution()
    assert sol and signal_conflict.answer(t.prompt).upper() in sol
