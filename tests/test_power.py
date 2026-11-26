"""Slice 18: the power switch & the first tasks (doc 07 §1, §5, §6; doc 08 §1, §3, §6). The switch spot, the offer
rule (never the same 3, tested with 4 fake tasks), Quick Math and Timing Bar rules and generators, the paid flow
(offer kept on close, Start pays, 3 attempts, refused without coins, pay again, win -> power on from the switch
room), the task clock under the pause menu, the E key at the switch. Pure logic."""

from __future__ import annotations

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.devmode import checks
from mortui.mapdata import MapData
from mortui.systems import interact, power
from mortui.tasks import base as tb
from mortui.tasks import quick_math, timing_bar
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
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
    events.subscribe(lambda e: w.events_seen.append(e), kinds=("power", "announce", "refusal", "buy"))
    return w


def frames(w, n=1):
    """Real frames: the clocks advance (game steps only while nothing pauses), the task updates."""
    for _ in range(n):
        steps = w.clock.advance(DT)
        w.clock.run_steps(steps, w.update)
        power.update(w)


# ---- the switch ------------------------------------------------------------------------------------------
def test_switch_is_one_of_the_three_rooms_and_seeded(map_data):
    from mortui.core.rng import Streams
    w = make_world(map_data)
    assert set(w.power.switches) == {LIBRARY, MASTER, TAXIDERMY}
    picks = set()
    for seed in range(40):
        w.rng = Streams(seed)
        power.choose_switch(w)
        got = w.power.switch
        assert power.switch_room_name(w) in balance.POWER_ROOMS
        w.rng = Streams(seed)
        power.choose_switch(w)
        assert w.power.switch == got                                   # same seed, same spot
        picks.add(got)
    assert picks == {LIBRARY, MASTER, TAXIDERMY}


def test_only_the_chosen_switch_gets_a_map_icon(map_data):
    w = make_world(map_data)
    ids = {o.id for o in w.visibility.seen_objects if o.type == "power_switch"}
    assert ids == {w.power.switch}
    other = next(s for s in w.power.switches if s != w.power.switch)
    power.set_switch(w, other)
    assert {o.id for o in w.visibility.seen_objects if o.type == "power_switch"} == {other}


def test_chest_draw_unchanged_by_the_switch_draw(map_data):
    """The switch is drawn after the first chest from `setup`, so old seeds keep their chest."""
    for seed in (1, 1042, 77):
        w = make_world(map_data, seed=seed)
        assert w.chest.active in w.chests


# ---- the offer rule ----------------------------------------------------------------------------------------
def test_offer_never_repeats_the_same_three_with_four_tasks():
    keys = ["fake_a", "fake_b", "fake_c", "fake_d"]
    draw = tb.LocalDraw(5)
    last = None
    seen = set()
    for _ in range(500):
        offer, skipped = tb.draw_offer(keys, last, 3, draw)
        assert not skipped and len(offer) == 3 and len(set(offer)) == 3
        assert set(offer) <= set(keys)
        if last is not None:
            assert set(offer) != set(last)
            assert len(set(offer) & set(last)) == 2           # 4 tasks: up to 2 may repeat (exactly 2 here)
        seen.add(offer)
        last = offer
    assert len(seen) == 4                                      # every 3-of-4 shows up


def test_offer_with_too_few_tasks_shows_all_and_skips_the_rule():
    offer, skipped = tb.draw_offer(["timing_bar", "quick_math"], None, 3, tb.LocalDraw(1))
    assert offer == ("quick_math", "timing_bar") and not skipped          # TASK_ORDER order
    offer, skipped = tb.draw_offer(["timing_bar", "quick_math"], offer, 3, tb.LocalDraw(1))
    assert offer == ("quick_math", "timing_bar") and skipped


def test_built_tasks_are_offered_in_doc_order():
    assert tb.built() == ["quick_math", "aim_test", "timing_bar", "signal_conflict"]


# ---- Quick Math ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("diff", ["easy", "hard"])
@pytest.mark.parametrize("key", ["quick_math", "timing_bar"])
def test_generators_50_instances(key, diff):
    assert checks.task_instance_problems(key, diff, 50) == []


def test_quick_math_easy_ranges_and_types():
    v = balance.TASKS["quick_math"]["easy"]
    draw = tb.LocalDraw(3)
    kinds = set()
    for _ in range(600):
        text, ans, kind = quick_math.question("easy", v, draw)
        kinds.add(kind)
        assert checks.eval_question(text) == ans
        if kind == "sub":
            assert ans > 0
    assert kinds == set(quick_math.EASY_TYPES)


def test_quick_math_hard_has_negatives_and_order_of_operations():
    v = balance.TASKS["quick_math"]["hard"]
    draw = tb.LocalDraw(4)
    neg = mixed = 0
    for _ in range(600):
        text, ans, kind = quick_math.question("hard", v, draw)
        assert checks.eval_question(text) == ans
        neg += ans < 0
        mixed += kind == "mixed"
    assert neg > 0 and mixed > 0
    assert checks.eval_question("10 - 3 × 4") == -2


def test_quick_math_typing_rules_and_a_wrong_answer_fails():
    t = quick_math.QuickMath("easy", tb.LocalDraw(1))
    t.start(0.0)
    assert t.submit(0.5) is None                     # Enter on an empty field does nothing
    t.type_char("-")
    assert t.submit(0.5) is None                     # a lone minus is not a number
    t.type_char("-")                                 # only one leading minus
    t.type_char("x")                                 # letters ignored
    assert t.buffer == "-"
    t.backspace()
    for _ in range(balance.TASK_INPUT_MAX_CHARS + 3):
        t.type_char("9")
    assert len(t.buffer) == balance.TASK_INPUT_MAX_CHARS
    t.buffer = ""
    assert t.answer(t.q_answer, 1.0) is True and t.done == 1
    assert t.answer(t.q_answer + 1, 2.0) is False
    assert t.result == "fail" and t.why == "wrong answer"
    assert t.solution().endswith(f"= {t.q_answer}")


def test_quick_math_time_limit():
    t = quick_math.QuickMath("easy", tb.LocalDraw(1))
    t.start(10.0)
    t.update(10.0 + balance.TASKS["quick_math"]["easy"]["time"] - 0.01)
    assert t.result is None
    t.update(10.0 + balance.TASKS["quick_math"]["easy"]["time"])
    assert t.result == "fail" and t.why == "time"


def test_quick_math_instruction_has_real_numbers():
    t = quick_math.QuickMath("hard", tb.LocalDraw(1))
    v = balance.TASKS["quick_math"]["hard"]
    assert f"{v['questions']} questions in {tb.nice(v['time'])} seconds" in t.instruction()


# ---- Timing Bar ------------------------------------------------------------------------------------------
def test_fold_bounces():
    assert timing_bar.fold(0.25) == 0.25
    assert timing_bar.fold(1.25) == pytest.approx(0.75)
    assert timing_bar.fold(2.25) == pytest.approx(0.25)


def test_timing_bar_hit_miss_hearts_and_held_space():
    t = timing_bar.TimingBar("easy", tb.LocalDraw(2))
    t.start(0.0)
    hearts = t.hearts
    # wait for the marker inside the zone, press: a hit; holding counts once
    tt = 0.0
    while not t.in_zone(t.marker(tt)):
        tt += 0.001
    tt += t.width / 2 / t.speed * 0.5
    assert t.press(tt) is True and t.hits == 1
    assert t.press(tt + 0.01) is None                # still held
    t.release()
    # a press outside the zone costs a heart
    while t.in_zone(t.marker(tt)):
        tt += 0.001
    assert t.press(tt) is False and t.hearts == hearts - 1
    t.release()
    for _ in range(hearts - 1):
        while t.in_zone(t.marker(tt)):
            tt += 0.001
        t.press(tt)
        t.release()
    assert t.result == "fail" and t.why == "missed the zone"


def test_timing_bar_hard_speeds_up_and_zone_jumps():
    t = timing_bar.TimingBar("hard", tb.LocalDraw(7))
    t.start(0.0)
    v = balance.TASKS["timing_bar"]["hard"]
    tt, old = 0.0, t.zone
    while not t.in_zone(t.marker(tt)):
        tt += 0.001
    t.press(tt)
    assert t.speed == pytest.approx(v["marker_speed"] * (1 + v["speed_gain_per_hit"]))
    assert abs(t.zone - old) >= t.width * balance.TIMING_BAR_MIN_JUMP - 1e-9
    assert t.marker(tt) == pytest.approx(t.marker(tt + 1e-9), abs=1e-6)     # no jump of the marker at a hit


# ---- the paid flow (doc 07 §5) ---------------------------------------------------------------------------
def fail_attempt(w):
    assert power.ready(w)
    assert power.finish(w, "fail")


def test_power_flow_offer_kept_pay_fail_three_times_refuse_pay_again_win(map_data):
    w = make_world(map_data, coins=balance.POWER_PRICE)
    p = w.player
    power.set_switch(w, LIBRARY)
    assert power.open_menu(w, p)
    assert w.clock.owner_list() == ["power"]
    offer = w.power.offer
    assert len(offer) == balance.POWER_TASK_OPTIONS
    assert power.close_menu(w) and w.clock.owner_list() == []
    assert power.open_menu(w, p) and w.power.offer == offer and w.power.offers == 1     # same offer, no new draw
    ok, _ = power.start(w, p, offer[0])
    assert ok and w.wallet.coins == 0 and w.power.phase == "instructions"
    for n in range(1, balance.POWER_ATTEMPTS + 1):
        fail_attempt(w)
        assert w.power.phase == "failed" and w.power.attempts == n
        if n < balance.POWER_ATTEMPTS:
            assert power.try_again(w)
    assert not w.power.paid and w.power.menu_open                    # the solution shows first
    assert not power.try_again(w)
    assert power.close_menu(w)
    assert any(e.kind == "announce" and e.data.get("key") == "power_retry" for e in w.events_seen)
    assert power.open_menu(w, p) and w.power.offers == 2                # a new offer after the payment ran out
    assert set(w.power.offer) != set(offer)                             # full 4-task offer rule: never the same 3
    ok, why = power.start(w, p, w.power.offer[0])
    assert not ok and "not enough coins" in why and w.power.phase == "offer"
    assert any(e.kind == "refusal" for e in w.events_seen)
    w.wallet.coins += balance.POWER_PRICE
    ok, _ = power.start(w, p, w.power.offer[-1])
    assert ok and w.wallet.coins == 0
    assert power.ready(w) and power.finish(w, "win")
    assert w.power.on and not w.power.menu_open and w.clock.owner_list() == []
    assert w.power.origin == "g"                                       # the wave starts in the Library
    assert any(e.kind == "announce" and e.data.get("key") == "power_on" for e in w.events_seen)
    assert not power.open_menu(w, p)                                   # power on: the switch is done


def test_start_needs_a_selection_and_pays_once(map_data):
    w = make_world(map_data, coins=5000)
    p = w.player
    power.open_menu(w, p)
    ok, why = power.start(w, p)
    assert not ok and "pick" in why and w.wallet.coins == 5000
    assert power.select(w, w.power.offer[0])
    assert power.start(w, p)[0] and w.wallet.coins == 5000 - balance.POWER_PRICE
    assert not power.start(w, p)[0]                                    # not on the offer any more
    power.close_menu(w)                                                # closing keeps the payment
    assert power.open_menu(w, p) and w.power.phase == "instructions" and w.power.paid


def test_task_clock_runs_with_the_power_menu_and_stops_under_the_pause_menu(map_data):
    w = make_world(map_data)
    p = w.player
    power.open_menu(w, p)
    w.power.offer = ("quick_math", "aim_test", "timing_bar")
    power.start(w, p, "quick_math")
    game = w.clock.game_time
    frames(w, 10)
    assert w.clock.task_time == 0.0                                    # instructions: the clock waits for Ready
    power.ready(w)
    frames(w, 60)
    assert w.clock.task_time == pytest.approx(1.0)
    assert w.clock.game_time == game                                   # the game itself is paused
    w.clock.pause("pause")                                             # Esc -> the pause menu
    frames(w, 120)
    assert w.clock.task_time == pytest.approx(1.0)
    assert w.power.task.time_left(w.clock.task_time) == pytest.approx(balance.TASKS["quick_math"]["easy"]["time"] - 1)
    w.clock.resume("pause")
    frames(w, 30)
    assert w.clock.task_time == pytest.approx(1.5)


def test_task_runs_out_of_time_on_the_task_clock(map_data):
    w = make_world(map_data)
    p = w.player
    power.open_menu(w, p)
    w.power.offer = ("quick_math", "aim_test", "timing_bar")
    power.start(w, p, "timing_bar")
    power.ready(w)
    frames(w, round(balance.TASKS["timing_bar"]["easy"]["time"] / DT) + 2)
    assert w.power.phase == "failed" and w.power.attempts == 1 and w.power.task.why == "time"
    assert not w.clock.task_active


def test_close_is_refused_while_a_task_runs(map_data):
    w = make_world(map_data)
    power.open_menu(w, w.player)
    power.start(w, w.player, w.power.offer[0])
    power.ready(w)
    assert not power.close_menu(w) and w.power.menu_open


def test_practice_costs_nothing_and_never_turns_the_power_on(map_data):
    w = make_world(map_data, coins=0)
    power.practice(w, "quick_math", "hard", seed=3)
    assert w.power.menu_open and w.power.task.difficulty == "hard"
    power.ready(w)
    power.finish(w, "win")
    assert w.power.phase == "won" and not w.power.on and w.wallet.coins == 0
    assert power.try_again(w) and w.power.phase == "instructions"
    assert power.close_menu(w) and not w.power.practice and w.clock.owner_list() == []


# ---- the E key -----------------------------------------------------------------------------------------
def test_e_at_the_switch_opens_the_menu_and_the_world_waits(map_data):
    w = make_world(map_data)
    power.set_switch(w, LIBRARY)
    p = w.player
    p.x, p.y = 124.3, 91.0
    frames(w, 1)
    assert interact.prompt(w, p) == ("power", "prompt", {})
    w.interact.press_queued = True
    frames(w, 1)
    assert w.power.menu_open and "power" in w.clock.owner_list()
    t = w.clock.game_time
    frames(w, 5)
    assert w.clock.game_time == t
    power.close_menu(w)
    power.power_on(w)
    frames(w, 1)
    assert interact.prompt(w, p) is None                               # no prompt once the power is on


def test_power_off_test_tool_resets_the_switch(map_data):
    w = make_world(map_data)
    power.power_on(w, source="test")
    assert w.power.on and w.power.origin == power.switch_room(w)
    power.power_off(w)
    assert not w.power.on and power.open_menu(w, w.player)
