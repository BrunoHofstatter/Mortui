"""Slice 2: automation timing (game time, fixed step), tick budgets, shot names, smoke report,
the in-memory save, the bug record text, and a fresh match resetting the clocks. Pure, no pygame."""

from __future__ import annotations

import pytest

import balance
from mortui.core.clock import Clocks
from mortui.core.save import Save, parse_value
from mortui.devmode import automation as auto
from mortui.devmode.bugrecord import build_text

STEP = 1 / 60


def test_parse_shots():
    assert auto.parse_shots("2, 1,1") == [1.0, 2.0]
    assert auto.parse_shots(None) == [] and auto.parse_shots("") == []
    with pytest.raises(ValueError, match="'x'"):
        auto.parse_shots("1,x")
    with pytest.raises(ValueError):
        auto.parse_shots("-1")


def test_shot_name_matches_the_plan():
    assert auto.shot_name("sandbox", 1) == "sandbox_1.0.png"         # plan slice 2 "Done when"
    assert auto.shot_name("a b", 2.25) == "a_b_2.2.png"


def _simulate(run: auto.Run, frames_max: int, step_per_frame: float, paused=False):
    """Fixed-step frames like App._drive: game time advances by step_per_frame unless paused."""
    gt = 0.0
    for _ in range(frames_max):
        if not paused:
            gt += step_per_frame
        shots = run.due_shots(gt)
        if not run.tick(gt, ["freeze"] if paused else [], 1.0):
            return gt, False
        if run.finished(gt):
            return gt, True
        assert shots is not None
    return gt, None


def test_run_takes_shots_at_their_game_time_and_finishes():
    run = auto.Run("sandbox", 2.0, [1.0, 0.5], step=STEP)
    gt, ok = _simulate(run, 10_000, STEP)
    assert ok is True
    assert run.taken == [0.5, 1.0]
    assert run.frames == 120                      # 2 s at 1/60, float sums don't add a frame
    assert gt == pytest.approx(2.0)


def test_shot_after_run_end_extends_the_run():
    run = auto.Run("s", 1.0, [3.0], step=STEP)
    assert run.end == 3.0


def test_stuck_pause_owner_fails_the_budget_with_a_clear_message():
    run = auto.Run("sandbox", 1.0, [], step=STEP)
    gt, ok = _simulate(run, 100_000, STEP, paused=True)
    assert ok is False
    assert run.frames == run.budget + 1
    assert "Tick budget ran out in scenario 'sandbox'" in run.failure
    assert "Paused by: freeze" in run.failure


def test_budget_allows_slow_timescale_but_not_forever():
    run = auto.Run("s", 1.0, [], step=STEP)
    gt, ok = _simulate(run, 100_000, STEP * 0.1)     # timescale 0.1: 10x the frames
    assert ok is True
    assert auto.budget_frames(1.0, STEP, 4.0) < auto.budget_frames(1.0, STEP, 1.0)


def test_zero_run_finishes_on_the_first_frame():
    run = auto.Run("s", 0.0, [], step=STEP)
    assert _simulate(run, 10, STEP)[1] is True and run.frames == 1


def test_smoke_report():
    ok, lines = auto.smoke_report([auto.SmokeResult("a", True), auto.SmokeResult("b", True)], [])
    assert ok and lines[-1] == "SMOKE OK"
    ok, lines = auto.smoke_report([auto.SmokeResult("a", True), auto.SmokeResult("b", False, "boom")], [])
    assert not ok and "FAIL  b  - boom" in lines and lines[-1].startswith("SMOKE FAILED")
    ok, lines = auto.smoke_report([auto.SmokeResult("a", True)], ["map broken"])
    assert not ok and any("startup check" in line for line in lines)
    assert auto.smoke_report([], [])[0] is False


def test_save_starts_from_defaults_and_parses_by_type():
    s = Save()
    assert s.data == balance.SAVE_DEFAULTS and s.data is not balance.SAVE_DEFAULTS
    assert s.set_text("power_hint_matches", "3") == 3
    assert s.set_text("hints_seen", "doors,power") == ["doors", "power"]
    assert s.data["hints_seen"] == ["doors", "power"]
    assert balance.SAVE_DEFAULTS["hints_seen"] == []          # the defaults are never changed
    with pytest.raises(ValueError):
        s.set_text("best_round_easy", "ten")
    with pytest.raises(KeyError):
        s.set_text("best_round", "1")
    assert any("(changed)" in line for line in s.lines())
    s.reset()
    assert s.data == balance.SAVE_DEFAULTS
    assert parse_value(True, "off") is False and parse_value(1.5, "2") == 2.0


def test_bug_record_text_has_everything():
    text = build_text({"seed": 1042, "scenario": "sandbox"}, ["[0.000] console: freeze"],
                      ["[    0.000] dev   match start"], trace="Traceback...\nRuntimeError: x")
    assert "seed: 1042" in text and "scenario: sandbox" in text
    assert "console: freeze" in text and "RuntimeError: x" in text and "match start" in text
    assert "(none)" in build_text({}, [], [])


def test_fresh_match_resets_clocks_but_keeps_the_open_console():
    c = Clocks()
    c.pause("freeze")
    c.pause("console")
    c.pause("menu")
    c.set_timescale(0.25, tasks=True)
    c.step(3)
    c.spike(2.0)
    c.advance(STEP)
    c.reset_match()
    assert c.owner_list() == ["console"]
    assert c.timescale == 1.0 and not c.scale_tasks
    assert c.game_time == 0.0 and c.ticks == 0
    c.resume("console")
    assert c.advance(STEP) == [STEP]                 # no leftover spike or steps
