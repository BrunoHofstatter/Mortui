"""Slice 20: side panels & the 8 simple perks (doc 09 §1-§3, §5; doc 10 §1; doc 05 §2). The Golden Bullets shuffle bag
(exactly 1 lucky in every 10 kills, bonus x coin_mult), Quick Fire's interval division, speed caps, slows don't
stack, +1 Perk Slot can't be replaced; the station flow through the real E key (open, buy, replace screen, walk
away, refusals), Barricadman repairs, More HP, Fast Hands, Slow Bullets on creatures. Pure logic."""

from __future__ import annotations

import random

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import barricades, combat, perks, sidepanel, status
from mortui.systems import player as player_sys
from mortui.weapons import base as wb
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
QUICK_FIRE, SPEED, MORE_HP, GOLDEN, SLOW, PERK_SLOT, FAST_HANDS, BARRICADMAN = 30, 38, 58, 45, 117, 49, 65, 31
BOB = 116


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, coins=20_000, power=True):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events)
    w.flow_budget = 100_000
    w.wallet.coins = float(coins)
    w.power.on = power
    w.seen = []
    events.subscribe(lambda e: w.seen.append(e), kinds=("perk", "panel", "refusal", "buy", "status"))
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def stand_at(w, sid, dy=-1.6):
    """Next to the station (north of it: the stations stand by the south walls)."""
    obj = w.perk_stations[sid]
    cx, cy = obj.center
    player_sys.teleport(w, w.player, cx, cy + dy)


def press(w):
    w.interact.press_queued = True
    steps(w)


def refusals(w):
    return [e.data.get("what") for e in w.seen if e.kind == "refusal"]


# ---- pure rules ------------------------------------------------------------------------------------------
def test_golden_bag_exactly_one_lucky_in_every_ten():
    bag = perks.GoldenBag()
    r = random.Random(7)
    draw = lambda n, k: r.sample(range(n), k)
    results = [bag.next_kill(draw)[0] for _ in range(balance.GOLDEN_BAG_SIZE * 20)]
    for i in range(0, len(results), balance.GOLDEN_BAG_SIZE):
        assert sum(results[i:i + balance.GOLDEN_BAG_SIZE]) == balance.GOLDEN_LUCKY_PER_BAG
    assert bag.bags == 20 and bag.lucky == 20


def test_golden_bonus_times_coin_mult_and_forced_next_keeps_the_bag_fair():
    assert perks.golden_bonus(1.0) == balance.GOLDEN_BONUS
    assert perks.golden_bonus(0.4) == pytest.approx(balance.GOLDEN_BONUS * 0.4)      # a lucky Bat pays 40
    bag = perks.GoldenBag()
    bag.refill(lambda n, k: [n - 1])             # the lucky one is the last of the bag
    bag.force_next = True
    assert bag.next_kill(lambda n, k: [0])[0]    # forced: lucky now ...
    rest = [bag.next_kill(lambda n, k: [0])[0] for _ in range(balance.GOLDEN_BAG_SIZE - 1)]
    assert not any(rest)                         # ... and the bag's own lucky spot was used for it


def test_quick_fire_divides_the_fire_interval(map_data):
    w = make_world(map_data)
    p = w.player
    assert perks.fire_interval(p, 0.2) == 0.2
    perks.grant(w, p, "quick_fire")
    assert perks.fire_interval(p, 0.2) == pytest.approx(0.2 / balance.QUICK_FIRE_RATE)    # 0.167 s


def test_speed_perk_adds_and_caps_hold():
    m = player_sys.combine_speed([("speed perk", balance.SPEED_PERK_WALK, balance.SPEED_PERK_SPRINT)])
    assert m["walk"] == pytest.approx(balance.WALK_MULTIPLIER + balance.SPEED_PERK_WALK)       # 1.15
    assert m["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER + balance.SPEED_PERK_SPRINT)  # 1.60
    big = player_sys.combine_speed([("a", 5.0, 5.0), ("b", 1.0, 1.0)])
    assert big["walk"] == balance.SPEED_CAP_WALK and big["sprint"] == balance.SPEED_CAP_SPRINT
    assert big["walk_raw"] > balance.SPEED_CAP_WALK


def test_slows_dont_stack_strongest_counts(map_data):
    w = make_world(map_data)
    c = creatures.spawn(w, "zombie", w.player.x + 5, w.player.y)
    status.set_slow(c, "slow_bullets", 0.30, 10.0)
    status.set_slow(c, "trail", 0.20, 10.0)
    status.set_slow(c, "other", 0.25, 10.0)
    assert status.slow_of(c, 0.0) == (0.30, "slow_bullets")
    status.set_slow(c, "slow_bullets", 0.30, -1.0)       # ran out: the next strongest counts
    assert status.slow_of(c, 0.0) == (0.25, "other")


def test_perk_slot_is_never_replaced_and_always_fits(map_data):
    w = make_world(map_data)
    p = w.player
    for k in ("quick_fire", "speed", "fast_hands"):
        perks.grant(w, p, k)
    assert perks.free_slots(p) == 0
    assert not perks.needs_replace(p, "perk_slot")          # it adds the slot it takes
    perks.grant(w, p, "perk_slot")
    assert perks.slots(p) == balance.PERK_SLOTS + 1 and perks.free_slots(p) == 0
    assert "perk_slot" not in perks.replaceable(p)
    assert perks.needs_replace(p, "more_hp")


# ---- the station flow through the real E key ------------------------------------------------------------
def test_open_buy_closes_and_pays(map_data):
    w = make_world(map_data)
    p = w.player
    stand_at(w, QUICK_FIRE)
    press(w)
    assert w.panel.open and w.panel.station == QUICK_FIRE and w.panel.view == "station"
    steps(w, 5)                                  # E not pressed again: nothing bought while open
    assert not perks.has(p, "quick_fire")
    press(w)
    assert perks.has(p, "quick_fire") and not w.panel.open
    assert w.wallet.coins == 20_000 - perks.price("quick_fire")
    press(w)                                     # again: the panel says Owned, E refuses
    press(w)
    assert "perk_owned" in refusals(w) and w.wallet.coins == 20_000 - 1000


def test_holding_e_from_opening_never_buys(map_data):
    w = make_world(map_data)
    stand_at(w, QUICK_FIRE)
    w.player.forced_use = True                   # E held down for many steps
    steps(w, 30)
    assert w.panel.open and not perks.has(w.player, "quick_fire")


def test_refusals_power_coins_and_coming_soon(map_data, monkeypatch):
    w = make_world(map_data, coins=100, power=False)
    stand_at(w, QUICK_FIRE)
    press(w)
    assert not w.panel.open and "needs_power" in refusals(w)
    w.power.on = True
    press(w)
    press(w)
    assert "no_coins" in refusals(w) and not perks.has(w.player, "quick_fire") and w.wallet.coins == 100
    # All 13/13 perks are built as of slice 36; monkeypatch BUILT to keep the Coming Soon fallback covered.
    monkeypatch.setattr(perks, "BUILT", tuple(k for k in perks.BUILT if k != "bob_the_builder"))
    stand_at(w, BOB)
    press(w)
    assert w.panel.open and perks.station_state(w, w.player, BOB) == "soon"
    press(w)
    assert "perk_soon" in refusals(w)


def test_walking_away_closes_without_buying(map_data):
    w = make_world(map_data)
    p = w.player
    stand_at(w, QUICK_FIRE)
    press(w)
    assert w.panel.open
    obj = w.perk_stations[QUICK_FIRE]
    d0 = perks.distance(obj, p.x, p.y)
    p.forced_move = (0.0, -1.0, False)           # walk north, away from the station
    closed_at = None
    for _ in range(120):
        steps(w)
        if not w.panel.open:
            closed_at = perks.distance(obj, p.x, p.y)
            break
    assert closed_at is not None and closed_at > sidepanel.close_range() and d0 < closed_at
    assert closed_at > balance.INTERACT_RADIUS + balance.MENU_CLOSE_MARGIN - 1e-6    # not at the E range edge
    assert not perks.has(p, "quick_fire") and w.wallet.coins == 20_000


def test_replace_screen_gives_up_the_chosen_perk(map_data):
    w = make_world(map_data)
    p = w.player
    for k in ("quick_fire", "more_hp", "fast_hands"):
        perks.grant(w, p, k)
    p.hp = p.max_hp                              # 28
    stand_at(w, GOLDEN)
    press(w)
    press(w)
    assert w.panel.open and w.panel.view == "replace"
    assert not perks.has(p, "golden_bullets")
    sidepanel.select(w, p, 1)                    # 2 = More HP
    press(w)
    assert perks.owned(p) == ["quick_fire", "fast_hands", "golden_bullets"]
    assert p.max_hp == balance.PLAYER_MAX_HP and p.hp == balance.PLAYER_MAX_HP    # More HP's effect ended at once
    assert w.wallet.coins == 20_000 - perks.price("golden_bullets")


def test_panel_blocks_shooting(map_data):
    w = make_world(map_data)
    p = w.player
    stand_at(w, QUICK_FIRE)
    press(w)
    shots = p.weapons.slots[0].shots
    wb.press_fire(w, p)
    wb.set_trigger(p, True)
    steps(w, 20)
    assert p.weapons.slots[0].shots == shots
    sidepanel.close(w, "Esc")
    wb.press_fire(w, p)
    steps(w, 2)
    assert p.weapons.slots[0].shots > shots


# ---- the effects ------------------------------------------------------------------------------------------
def test_more_hp_fills_new_hearts(map_data):
    w = make_world(map_data)
    p = w.player
    p.hp = 15.0
    perks.grant(w, p, "more_hp")
    assert p.max_hp == balance.PLAYER_MAX_HP + balance.MORE_HP_BONUS and p.hp == 15.0 + balance.MORE_HP_BONUS


def test_fast_hands_reload_and_switch(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "fast_hands")
    gun = p.weapons.slots[0]
    gun.mag = 0
    wb.press_reload(w, p)
    assert gun.reload_end - gun.reload_start == pytest.approx(wb.reload_time("pistol") * balance.FAST_HANDS_RELOAD_MULT)
    wb.select(w, p, wb.MELEE)
    assert p.weapons.switch_end - w.time == pytest.approx(balance.FAST_HANDS_SWITCH_TIME)


def test_barricadman_repairs_faster_for_more_coins(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "barricadman")
    b = next(iter(w.barricades.values()))
    barricades.set_planks(w, b.id, [0] * b.width)
    cx, cy = b.point(b.width / 2, -0.9)
    player_sys.teleport(w, p, cx, cy)
    coins = w.wallet.coins
    p.forced_use = True
    t0 = w.time
    first = None
    for _ in range(200):
        steps(w)
        if b.planks_left(w.map) > 0 and first is None:
            first = w.time - t0
            break
    assert first == pytest.approx(balance.BARRICADMAN_WINDUP + balance.BARRICADMAN_INTERVAL, abs=2 * DT)
    assert w.wallet.coins - coins == pytest.approx(balance.BARRICADE_REPAIR_COINS * balance.BARRICADMAN_COIN_MULT)


def test_slow_bullets_slow_the_creature_and_restart(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "slow_bullets")
    c = creatures.spawn(w, "zombie", p.x + 4, p.y)
    base = c.speed
    hit = combat.CreatureHit(1.0, "pistol")
    combat.hit_creature(w, c, hit)
    steps(w)
    assert c.speed == pytest.approx(base * (1 - balance.SLOW_BULLETS_AMOUNT))
    steps(w, round(1.0 / DT))
    combat.hit_creature(w, c, hit)               # restarts the 1.5 s
    steps(w, round(1.0 / DT))
    assert c.slow_now == pytest.approx(balance.SLOW_BULLETS_AMOUNT)
    steps(w, round(0.7 / DT))
    assert c.slow_now == 0.0 and c.speed == pytest.approx(base)
    enemy = combat.CreatureHit(1.0, "bomb", pays=False)        # an enemy blast never slows
    combat.hit_creature(w, c, enemy)
    steps(w)
    assert c.slow_now == 0.0


def test_golden_bullets_pays_on_kills(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "golden_bullets")
    w.perks.golden.force_next = True
    c = creatures.spawn(w, "zombie", p.x + 4, p.y)
    coins = w.wallet.coins
    combat.hit_creature(w, c, combat.CreatureHit(1000.0, "pistol"))
    gained = w.wallet.coins - coins
    assert gained == pytest.approx(c.max_hp * balance.COINS_PER_HP * c.coin_mult + balance.GOLDEN_BONUS * c.coin_mult)
    assert w.perks.golden.lucky == 1 and any(e.data.get("what") == "golden" for e in w.seen)
