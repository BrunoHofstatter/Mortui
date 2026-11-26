"""Slice 23: the Specialis Machine and Rota Fortunae (doc 10 §3-§5). Fair odds (chance x payout = 1 for every wheel /
color), the wheels' segments, the Max bet (coins rounded down to 10, capped), the spin always lands on the drawn
segment; Dragon's Wrath's target list (hitbox touching the radius, closets included, bosses excluded), one per round,
no coins; the ammo refill; the Rota panel through the real E key (one spin at a time, the result pays in another
room); the round-8 rumor. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import barricades as bar
from mortui.systems import gamble, machines, sidepanel
from mortui.systems import player as player_sys
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
SPECIALIS_SPOT = (235.5, 93.2)          # under the dragon (#59), in reach
ROTA_SPOT = (7.2, 158.5)                # east of the wheel (#120), in reach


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
    events.subscribe(lambda e: w.seen.append(e), kinds=("panel", "refusal", "buy", "machine", "gamble", "kill",
                                                       "coins", "announce"))
    creatures.set_ai(w, False)
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def press(w):
    w.interact.press_queued = True
    steps(w)


def seen(w, kind, what=None):
    return [e for e in w.seen if e.kind == kind and (what is None or e.data.get("what") == what)]


def refusals(w):
    return [e.data.get("what") for e in seen(w, "refusal")]


# ---- Rota Fortunae: pure ---------------------------------------------------------------------------------
@pytest.mark.parametrize("wheel", gamble.WHEELS)
@pytest.mark.parametrize("color", gamble.COLORS)
def test_fair_odds(wheel, color):
    assert gamble.fair(wheel, color) == pytest.approx(1.0, abs=1e-12)
    assert balance.GAMBLE_BET_STEP * gamble.payout(wheel, color) == int(balance.GAMBLE_BET_STEP
                                                                         * gamble.payout(wheel, color))


def test_doc_odds():
    assert (gamble.chance("even", "red"), gamble.payout("even", "red")) == (0.5, 2.0)
    assert (gamble.chance("lopsided", "black"), gamble.payout("lopsided", "black")) == (pytest.approx(2 / 3), 1.5)
    assert (gamble.chance("lopsided", "red"), gamble.payout("lopsided", "red")) == (pytest.approx(1 / 3), 3.0)


def test_unfair_wheel_refuses_to_load(monkeypatch):
    monkeypatch.setitem(balance.GAMBLE_PAYOUTS, "lopsided", {"red": 3.0, "black": 1.4})
    assert any("isn't fair" in e for e in balance.load_checks())


def test_segments_spread_evenly():
    even = gamble.segments("even")
    assert even.count("red") == 6 and even.count("black") == 6
    assert all(even[i] != even[(i + 1) % 12] for i in range(12))
    lop = gamble.segments("lopsided")
    assert lop.count("red") == 4 and lop.count("black") == 8
    assert all(not (lop[i] == "red" and lop[(i + 1) % 12] == "red") for i in range(12))


@pytest.mark.parametrize("coins,want", [(0, 0), (9.99, 0), (10, 10), (19.5, 10), (257.5, 250), (1234.9, 1230),
                                        (2999.99, 2990), (3000, 3000), (12_000, 3000)])
def test_max_bet_rounds_down_and_caps(coins, want):
    assert gamble.max_bet(coins) == want


def test_clamp_bet():
    assert gamble.clamp_bet(0) == balance.GAMBLE_MIN_BET
    assert gamble.clamp_bet(255) == 250
    assert gamble.clamp_bet(99_999) == balance.GAMBLE_MAX_BET


@pytest.mark.parametrize("wheel", gamble.WHEELS)
def test_spin_lands_on_the_drawn_segment(wheel):
    for seg in range(12):
        for off in (-balance.GAMBLE_LAND_SPREAD, 0.0, balance.GAMBLE_LAND_SPREAD):
            assert gamble.landed_segment(wheel, gamble.target_angle(wheel, seg, off)) == seg
            sp = gamble.Spin(1, wheel, "red", 100, 5.0, seg, start_angle=123.0 + seg, offset=off)
            assert sp.end_angle - sp.start_angle >= balance.GAMBLE_SPIN_TURNS * 360.0
            assert gamble.landed_segment(wheel, sp.angle(sp.ends)) == seg
            assert sp.angle(sp.started) == pytest.approx(sp.start_angle)


# ---- Rota Fortunae: in play --------------------------------------------------------------------------------
def test_spin_pays_and_result_counts_in_another_room(map_data):
    w = make_world(map_data, coins=1000)
    player_sys.teleport(w, w.player, *ROTA_SPOT)
    press(w)
    assert w.panel.open and w.panel.kind == "rota"
    sidepanel.select(w, w.player, 1)                 # 2 = the Lopsided wheel
    gamble.set_color(w, "red")
    gamble.set_bet(w, 300)
    w.gamble.force_next = "win"
    press(w)                                          # E = Spin
    assert not w.panel.open and w.panel.last_close == "spin"
    assert w.wallet.coins == pytest.approx(700)
    assert w.gamble.spinning()
    player_sys.teleport(w, w.player, 235.5, 93.2)    # the Ballroom
    steps(w, round(balance.GAMBLE_SPIN_TIME / DT) + 2)
    assert not w.gamble.spinning()
    sp = w.gamble.spin
    assert sp.won and sp.landed == "red" and sp.profit == pytest.approx(600)
    assert w.wallet.coins == pytest.approx(700 + 900)
    assert w.wallet.totals.get("gamble") == pytest.approx(900)


def test_one_spin_at_a_time(map_data):
    w = make_world(map_data, coins=1000)
    player_sys.teleport(w, w.player, *ROTA_SPOT)
    w.gamble.force_next = "lose"
    assert gamble.spin(w, w.player, "test")
    assert w.wallet.coins == pytest.approx(1000 - balance.GAMBLE_START_BET)
    press(w)                                          # E at the wheel while it spins
    assert not w.panel.open and refusals(w)[-1] == "wheel_spinning"
    assert not gamble.spin(w, w.player, "test")
    steps(w, round(balance.GAMBLE_SPIN_TIME / DT) + 2)
    assert not w.gamble.spin.won and w.wallet.coins == pytest.approx(1000 - balance.GAMBLE_START_BET)
    press(w)
    assert w.panel.open and w.panel.kind == "rota"


def test_rota_refusals(map_data):
    w = make_world(map_data, coins=50, power=False)
    player_sys.teleport(w, w.player, *ROTA_SPOT)
    press(w)
    assert not w.panel.open and refusals(w)[-1] == "needs_power"
    w.power.on = True
    press(w)
    assert w.panel.open
    gamble.bet_max(w)
    assert w.gamble.bet == 50
    gamble.set_bet(w, 100)
    assert gamble.spin_state(w) == "poor"
    press(w)
    assert refusals(w)[-1] == "no_coins" and w.wallet.coins == 50 and w.panel.open


def test_round_8_rumor(map_data):
    w = make_world(map_data)
    assert not gamble.round_ended(w, 7)
    assert gamble.round_ended(w, 8)
    ev = seen(w, "announce")[-1]
    assert ev.data["key"] == "rumor_r8" and ev.data["msg_kind"] == "rumor"
    assert not gamble.round_ended(w, 8)                # once per match


# ---- the Specialis Machine ---------------------------------------------------------------------------------
def test_wrath_hitbox_touching_the_radius():
    r = balance.DRAGONS_WRATH_RADIUS
    assert machines.in_wrath(0, 0, r + 0.5 - 0.01, 0, 0.5)
    assert not machines.in_wrath(0, 0, r + 0.5 + 0.01, 0, 0.5)
    assert machines.in_wrath(0, 0, (r + 0.3) / math.sqrt(2), (r + 0.3) / math.sqrt(2), 0.31)


def test_wrath_targets_closets_included_bosses_excluded(map_data):
    w = make_world(map_data)
    p = w.player
    player_sys.teleport(w, p, 235.5, 100.5)
    near = creatures.spawn(w, "zombie", p.x + 6, p.y)
    edge = creatures.spawn(w, "zombie", p.x, p.y + 1)
    edge.x = p.x + balance.DRAGONS_WRATH_RADIUS + edge.hitbox - 0.02          # its hitbox just reaches in
    edge.y = p.y
    far = creatures.spawn(w, "zombie", p.x, p.y + 2)
    far.x, far.y = p.x + balance.DRAGONS_WRATH_RADIUS + far.hitbox + 0.05, p.y
    boss = creatures.spawn(w, "tank", p.x - 4, p.y)
    boss.boss = True
    # a closet within the radius (walls don't block it)
    b = min(w.barricades.values(), key=lambda b: math.hypot(b.center[0] - p.x, b.center[1] - p.y))
    inside = bar.spawn_in_closet(w, "zombie", b.id)
    assert inside.barricade is not None
    got = machines.wrath_targets(w, p)
    ids = [c.id for c in got]
    assert near.id in ids and edge.id in ids and far.id not in ids and boss.id not in ids
    if math.hypot(inside.x - p.x, inside.y - p.y) - inside.hitbox <= balance.DRAGONS_WRATH_RADIUS:
        assert inside.id in ids
    assert ids == sorted(ids)


def test_wrath_once_per_round_no_coins(map_data):
    w = make_world(map_data, coins=10_000)
    p = w.player
    w.rounds.round = 11
    player_sys.teleport(w, p, *SPECIALIS_SPOT)
    zs = [creatures.spawn(w, "zombie", p.x + 3 + i, p.y + 3, shield=(i == 0)) for i in range(4)]
    press(w)
    assert w.panel.open and w.panel.kind == "specialis"
    sidepanel.select(w, p, 1)                          # 2 = Dragon's Wrath
    press(w)                                           # E buys it
    assert all(z.dead for z in zs)                     # the shield doesn't stop it
    assert w.wallet.coins == pytest.approx(10_000 - balance.DRAGONS_WRATH_PRICE)
    assert not [e for e in seen(w, "coins") if e.data.get("amount", 0) > 0]
    assert machines.card_state(w, p, "wrath") == "used"
    press(w)
    assert refusals(w)[-1] == "wrath_used"
    assert w.wallet.coins == pytest.approx(10_000 - balance.DRAGONS_WRATH_PRICE)
    w.rounds.round = 12                                # a new round frees it
    assert machines.card_state(w, p, "wrath") == "buy"
    press(w)
    assert w.wallet.coins == pytest.approx(10_000 - 2 * balance.DRAGONS_WRATH_PRICE)


def test_volatile_killed_by_wrath_does_not_explode(map_data):
    w = make_world(map_data, coins=10_000)
    p = w.player
    player_sys.teleport(w, p, *SPECIALIS_SPOT)
    v = creatures.spawn(w, "volatile_bomber", p.x + 3, p.y + 3)
    w.seen.clear()
    machines.buy_wrath(w, p)
    steps(w, 5)
    assert v.dead and p.hp == p.max_hp


def test_ammo_refill(map_data):
    from mortui.weapons import base as wb
    w = make_world(map_data, coins=3000)
    p = w.player
    player_sys.teleport(w, p, *SPECIALIS_SPOT)
    press(w)
    assert w.panel.kind == "specialis" and machines.selected_card(w) == "ammo"
    assert machines.ammo_full(p) and machines.card_state(w, p, "ammo") == "full"
    press(w)
    assert refusals(w)[-1] == "ammo_full" and w.wallet.coins == 3000
    gun = p.weapons.slots[0]
    gun.mag, gun.reserve = 1, 0
    assert machines.card_state(w, p, "ammo") == "buy"
    press(w)
    s = wb.wstats(gun)
    assert (gun.mag, gun.reserve) == (s["magazine"], s["reserve"])
    assert w.wallet.coins == pytest.approx(3000 - balance.AMMO_REFILL_PRICE)


def test_specialis_needs_power(map_data):
    w = make_world(map_data, power=False)
    player_sys.teleport(w, w.player, *SPECIALIS_SPOT)
    press(w)
    assert not w.panel.open and refusals(w)[-1] == "needs_power"
