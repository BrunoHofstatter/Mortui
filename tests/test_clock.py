"""Slice 1: game / task clocks, pause owners, timescale sub-steps, step, spike."""

import pytest

import balance
from mortui.core.clock import PAUSE_OWNERS, Clocks, substeps


@pytest.mark.parametrize("dt", [0.001, 1 / 60, 0.033, balance.DT_CAP])
@pytest.mark.parametrize("scale", [0.05, 0.1, 0.25, 1, 1.5, 2, 3.7, 4])
def test_substeps_never_exceed_the_cap(dt, scale):
    steps = substeps(dt, scale, balance.DT_CAP)
    assert steps and all(s <= balance.DT_CAP + 1e-12 for s in steps)
    assert sum(steps) == pytest.approx(dt * scale)
    assert len(set(round(s, 12) for s in steps)) == 1          # equal steps


def test_slow_motion_is_one_step():
    assert substeps(1 / 60, 0.25, balance.DT_CAP) == [pytest.approx(1 / 240)]


def test_long_frame_is_capped():
    c = Clocks()
    steps = c.advance(2.0)                                       # a window drag
    assert sum(steps) == pytest.approx(balance.DT_CAP)
    assert c.game_time == pytest.approx(balance.DT_CAP)


def test_spike_fakes_one_long_frame():
    c = Clocks()
    c.spike(2.0)
    steps = c.advance(1 / 60)
    assert c.last_real_dt == 2.0 and c.last_spike == 2.0
    assert sum(steps) == pytest.approx(balance.DT_CAP)
    c.advance(1 / 60)
    assert c.last_spike == 0.0 and c.last_real_dt == pytest.approx(1 / 60)


def test_timescale_4_at_full_cap_splits_and_stays_capped():
    c = Clocks()
    c.set_timescale(4)
    steps = c.advance(1.0)
    assert len(steps) == 4 and all(s == pytest.approx(balance.DT_CAP) for s in steps)
    assert c.game_time == pytest.approx(4 * balance.DT_CAP)


def test_timescale_clamped_and_presets_cycle():
    c = Clocks()
    assert c.set_timescale(100) == balance.DEV_TIMESCALE_MAX
    assert c.set_timescale(0) == balance.DEV_TIMESCALE_MIN
    c.set_timescale(1)
    seen = [c.next_timescale() for _ in range(len(balance.DEV_TIMESCALE_PRESETS))]
    assert seen[-1] == balance.DEV_TIMESCALE_PRESETS[0]
    assert set(seen) == set(balance.DEV_TIMESCALE_PRESETS)


@pytest.mark.parametrize("owner", PAUSE_OWNERS)
def test_every_pause_owner_stops_the_game_clock_and_drops_the_time(owner):
    c = Clocks()
    c.advance(0.01)
    c.pause(owner)
    for _ in range(100):
        assert c.advance(0.02) == []
    assert c.game_time == pytest.approx(0.01)
    c.resume(owner)
    c.advance(0.01)
    assert c.game_time == pytest.approx(0.02)                    # paused time dropped, not caught up


def test_owners_stack():
    c = Clocks()
    c.pause("console")
    c.pause("freeze")
    c.resume("console")
    assert c.paused and c.advance(0.01) == []
    c.resume("freeze")
    assert not c.paused and c.advance(0.01)


def test_unknown_owner_is_a_bug():
    with pytest.raises(ValueError):
        Clocks().pause("lunch")


def test_task_clock_runs_through_game_pauses_but_not_the_pause_menu():
    c = Clocks()
    c.task_active = True
    c.pause("power")                    # the power menu pauses the game; the task still runs
    c.pause("freeze")
    c.advance(0.02)
    assert c.game_time == 0 and c.task_time == pytest.approx(0.02)
    for owner in balance.TASK_CLOCK_PAUSE_OWNERS:
        c.pause(owner)
        c.advance(0.02)
        assert c.task_time == pytest.approx(0.02), owner
        c.resume(owner)
    assert "pause" in balance.TASK_CLOCK_PAUSE_OWNERS


def test_task_clock_only_with_an_active_task_and_untouched_by_timescale():
    c = Clocks()
    c.advance(0.02)
    assert c.task_time == 0
    c.task_active = True
    c.set_timescale(0.25)
    c.advance(0.02)
    assert c.task_time == pytest.approx(0.02)                    # real time
    c.set_timescale(0.25, tasks=True)
    c.advance(0.02)
    assert c.task_time == pytest.approx(0.02 + 0.005)


def test_step_only_while_frozen():
    c = Clocks()
    c.pause("freeze")
    c.pause("console")                  # typing `step 3` in the open console still steps
    c.step(3)
    steps = c.advance(0.02)
    assert steps == [balance.DEV_STEP_TIME] * 3
    assert c.advance(0.02) == []        # used up
    c.resume("freeze")
    c.resume("console")
    c.step(5)                           # not frozen: dropped
    assert len(c.advance(0.01)) == 1


def test_reset_times_keeps_pause_owners():
    c = Clocks()
    c.advance(0.02)
    c.pause("console")
    c.reset_times()
    assert c.game_time == 0 and c.task_time == 0 and c.owner_list() == ["console"]


def test_each_sub_step_sees_its_own_game_time():
    """Slice 3: at 4x a frame is several steps; timers inside step k must see the time at the end of step k."""
    c = Clocks()
    c.set_timescale(4.0)
    steps = c.advance(balance.DT_CAP)
    seen = []
    c.run_steps(steps, lambda dt: seen.append(c.now))
    assert len(seen) == 4
    assert seen == pytest.approx([balance.DT_CAP * k for k in (1, 2, 3, 4)])
    assert seen[-1] == c.game_time and c.now == c.game_time
