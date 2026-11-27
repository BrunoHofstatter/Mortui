"""Slice 21: the Upgrade Machine & upgrades (doc 05 §2, §6; doc 10 §2; doc 11 §4.5). The price table, the damage steps
(x 1.34 / 1.67 / 2.00 rounded up), an upgraded Pistol keeps 4 hits per Zombie on each Easy tier, stun restarts
instead of stacking, damage over time ticks pay coins; the machine through the real E key (open on the held weapon,
buy, refill, MAX, refusals, walk away), the Pistol U2 / U3 pair, Knife U2 light feet and the U3 stab + bleed,
general-only text for unbuilt uniques. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import combat, economy, machines, sidepanel, status
from mortui.systems import player as player_sys
from mortui.systems import roundplan as rp
from mortui.weapons import base as wb
from mortui.weapons import upgrades
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
MACHINE = 25

# doc 11 §4.5 (U1, U2, U3) for all 14 weapons, as written in the doc.
PRICE_TABLE = {
    "pistol": (1200, 2150, 2875), "knife": (1200, 2150, 2875), "rainbow": (1350, 2425, 3250),
    "saber": (1350, 2425, 3250), "rifle": (1425, 2575, 3425), "shotgun": (1425, 2575, 3425),
    "sniper": (1500, 2700, 3600), "pulse_cannon": (1500, 2700, 3600), "laser": (1500, 2700, 3600),
    "boomerang": (1500, 2700, 3600), "ray_gun": (1575, 2825, 3775), "slime_gun": (1575, 2825, 3775),
    "hammer": (1575, 2825, 3775), "tech_charge": (1650, 2975, 3950),
}
# doc 05 §6.2: damage base / U1 / U2 / U3, and the other general values.
DAMAGE_TABLE = {
    "pistol": (25, 34, 42, 50), "rifle": (20, 27, 34, 40), "rainbow": (17, 23, 29, 34), "shotgun": (20, 27, 34, 40),
    "sniper": (150, 201, 251, 300), "ray_gun": (50, 67, 84, 100), "laser": (34, 46, 57, 68),
    "knife": (15, 20, 25, 30), "hammer": (15, 20, 25, 30), "saber": (60, 81, 101, 120),
}
TOTAL_AMMO = {"pistol": (303, 400, 400, 500), "rifle": (250, 350, 350, 450), "rainbow": (360, 450, 450, 540),
              "shotgun": (48, 60, 60, 72), "sniper": (40, 50, 50, 60), "ray_gun": (60, 80, 80, 100)}
MAGAZINE_U2 = {"pistol": 16, "rifle": 40, "rainbow": 75, "shotgun": 8, "sniper": 7, "ray_gun": 16}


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
    events.subscribe(lambda e: w.seen.append(e),
                     kinds=("panel", "refusal", "buy", "status", "machine", "weapon", "hit"))
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def at_machine(w):
    player_sys.teleport(w, w.player, 356.5, 64.2)


def press(w):
    w.interact.press_queued = True
    steps(w)


def seen(w, kind, what):
    return [e for e in w.seen if e.kind == kind and e.data.get("what") == what]


# ---- pure tables ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", sorted(PRICE_TABLE))
def test_price_table(key):
    assert tuple(economy.upgrade_price(key, t) for t in (1, 2, 3)) == PRICE_TABLE[key]


def test_damage_steps_round_up():
    assert upgrades.damage_step(25, 1) == 34          # 33.5 -> 34
    assert upgrades.damage_step(150, 1) == 201        # 201.00000000000003 stays 201
    assert upgrades.damage_step(150, 2) == 251        # 250.5 -> 251
    assert upgrades.damage_step(17, 2) == 29          # 28.39 -> 29
    for key, (base, *steps_) in DAMAGE_TABLE.items():
        assert balance.WEAPONS[key]["damage"] == base
        for tier, want in enumerate(steps_, start=1):
            assert upgrades.level_stats(key, tier)["damage"] == want, (key, tier)
            if key not in ("knife", "hammer"):        # plan §9 #23: the table writes 20 / 25 / 30 for those
                assert upgrades.damage_step(base, tier) == want, (key, tier)


def test_general_upgrades_ammo_heat_knockback_battery():
    for key, totals in TOTAL_AMMO.items():
        for lv, total in enumerate(totals):
            s = upgrades.level_stats(key, lv)
            assert s["magazine"] + s["reserve"] == total, (key, lv)
        assert upgrades.level_stats(key, 1)["magazine"] == balance.WEAPONS[key]["magazine"]
        assert upgrades.level_stats(key, 2)["magazine"] == MAGAZINE_U2[key]
    assert [upgrades.level_stats("laser", lv)["heat_shots"] for lv in range(4)] == [8, 9, 10, 12]
    assert [upgrades.level_stats("knife", lv)["knockback"] for lv in range(4)] == [8.0, 8.8, 9.8, 11.2]
    assert [upgrades.level_stats("hammer", lv)["knockback"] for lv in range(4)] == [15, 16.5, 17.5, 20]
    assert [upgrades.level_stats("saber", lv)["battery"] for lv in range(4)] == [100, 130, 160, 200]


def test_upgraded_pistol_keeps_four_hits_per_zombie_on_easy():
    zombie = balance.ENEMIES["zombie"]["hp"]
    for tier in (1, 2, 3, 4):
        hp_mult, _dmg = rp.tier_mults(balance.SCALING_TIERS, tier, "easy")
        hp = rp.scaled_hp(zombie, hp_mult)
        dmg = upgrades.level_stats("pistol", tier - 1)["damage"]
        assert math.ceil(hp / dmg - 1e-9) == 4, (tier, hp, dmg)


def test_unbuilt_unique_shows_general_only_text(monkeypatch):
    from mortui.data import texts
    # All 10 built weapons' uniques are built from slice 28 on; hide two to keep the stand-in fallback tested.
    monkeypatch.setattr(upgrades, "BUILT_UNIQUES", upgrades.BUILT_UNIQUES - {"rear_shot", "stun"})
    name, desc, general = machines.text_for("ray_gun", 2)
    assert general and desc == texts.UPGRADE_GENERAL_ONLY["gun"][1] == "Hits harder, bigger magazine."
    assert name == "Upgrade II"
    name, desc, general = machines.text_for("pistol", 2)
    assert not general and name == "Double barrel" and desc == texts.UPGRADE_TEXTS["pistol"][1]
    _name, desc, general = machines.text_for("hammer", 3)
    assert general and desc == texts.UPGRADE_GENERAL_ONLY["hammer"][2]
    assert machines.text_for("shotgun", 1) == ("Upgrade I", texts.UPGRADE_TEXTS["shotgun"][0], False)


# ---- status: stun and damage over time ---------------------------------------------------------------------
def test_stun_restarts_instead_of_stacking(map_data):
    w = make_world(map_data)
    w.ai_on = False
    c = creatures.spawn(w, "zombie", x=262.0, y=98.0)
    assert status.stun(w, c, 1.0, "test")
    steps(w, 30)                                          # 0.5 s left
    assert status.stunned(c, w.time)
    status.stun(w, c, 1.0, "test")                        # restarts: 1.0 s from now, not 1.5
    assert abs(status.stun_left(c, w.time) - 1.0) < 1e-9
    steps(w, 61)
    assert not status.stunned(c, w.time)


def test_stun_cancels_windup_and_stops_moving(map_data):
    w = make_world(map_data)
    p = w.player
    player_sys.teleport(w, p, 262.0, 98.0)
    c = creatures.spawn(w, "zombie", x=263.6, y=98.0)
    for _ in range(120):
        steps(w)
        if c.state == "windup":
            break
    assert c.state == "windup"
    status.stun(w, c, 1.0, "test")
    steps(w)
    assert c.state == "idle" and c.windup_start is None
    x0 = c.x
    player_sys.teleport(w, p, 270.0, 98.0)
    steps(w, 30)
    assert abs(c.x - x0) < 1e-6 and c.attacks == 1      # stood still, no new attack


def test_bosses_are_immune(map_data):
    w = make_world(map_data)
    c = creatures.spawn(w, "zombie", x=262.0, y=98.0)
    c.boss = True
    assert not status.stun(w, c, 1.0, "test")
    assert not status.apply_dot(w, c, "bleed", 30, None, "test")


def test_dot_ticks_pay_coins_and_strongest_counts(map_data):
    w = make_world(map_data, coins=0)
    w.ai_on = False
    c = creatures.spawn(w, "tank", x=262.0, y=98.0)
    hp0 = c.hp
    status.apply_dot(w, c, "burn", 10, 3.0, "weak")
    status.apply_dot(w, c, "burn", 20, 1.0, "strong")
    steps(w, 31)                                         # 1 tick at 0.5 s: the strong one (20 x 0.5)
    assert c.hp == hp0 - 10
    assert w.wallet.coins == pytest.approx(10 * balance.COINS_PER_HP * c.coin_mult)
    steps(w, 60)                                         # ticks at 1.0 and 1.5: the strong one ended at 1.0
    ticks = [e for e in w.seen if e.kind == "hit" and e.data.get("dot")]
    assert [t.data["damage"] for t in ticks] == [10, 5, 5]   # after the strong one ends the weak one counts
    hit = ticks[0]
    assert hit.data["weapon"] == "burn"


def test_bleed_until_it_dies_reaches_into_closets(map_data):
    w = make_world(map_data, coins=0)
    w.ai_on = False
    c = creatures.spawn(w, "zombie", x=262.0, y=98.0)
    c.in_closet = True                                   # guns can't hit it; the bleed still does
    status.apply_dot(w, c, "bleed", balance.KNIFE_BLEED_DPS, None, "test")
    steps(w, 60 * 4)
    assert c.dead and c.death_cause == "bleed"
    assert c.id not in w.dots
    assert w.wallet.coins == pytest.approx(100 * balance.COINS_PER_HP)


# ---- the machine through the real E key --------------------------------------------------------------------
def test_machine_opens_on_held_weapon_and_buys_next(map_data):
    w = make_world(map_data)
    p = w.player
    wb.toggle_melee(w, p)                                # the knife in your hands
    at_machine(w)
    steps(w, 10)
    press(w)
    assert w.panel.open and w.panel.kind == "upgrade" and w.panel.selected == machines.QKEY
    press(w)                                             # held E from opening never buys: this is a new press
    assert p.weapons.melee.level == 1
    assert w.wallet.coins == 20_000 - 1200
    assert w.panel.open                                  # stays open on the next square
    sidepanel.select(w, p, 0)
    p.weapons.slots[0].mag = 1
    press(w)
    gun = p.weapons.slots[0]
    assert gun.level == 1 and gun.mag == 13 and gun.reserve == 387     # refilled to U1's ammo
    assert seen(w, "machine", "upgrade")


def test_holding_e_does_not_buy_and_select_empty_slot_keeps_selection(map_data):
    w = make_world(map_data)
    p = w.player
    at_machine(w)
    steps(w, 10)
    p.forced_use = True
    steps(w, 5)                                          # E held: opens once, never buys
    assert w.panel.open and p.weapons.slots[0].level == 0
    p.forced_use = None
    steps(w)
    assert sidepanel.select(w, p, 1) is None and w.panel.selected == 0     # slot 2 is empty


def test_max_refusals_and_walk_away(map_data):
    w = make_world(map_data, coins=0)
    p = w.player
    at_machine(w)
    steps(w, 10)
    press(w)
    press(w)
    assert seen(w, "refusal", "no_coins") and p.weapons.slots[0].level == 0
    w.wallet.coins = 20_000.0
    for _ in range(4):
        press(w)
    assert p.weapons.slots[0].level == 3
    assert seen(w, "machine", "upgrade_max")
    assert machines.buy_state(w, p, p.weapons.slots[0]) == "max"
    player_sys.teleport(w, p, 356.5, 70.0)
    steps(w)
    assert not w.panel.open and w.panel.last_close == "walked away"
    w.power.on = False
    at_machine(w)
    steps(w)
    press(w)
    assert not w.panel.open and seen(w, "refusal", "needs_power")


def test_standin_upgrade_logged(map_data, monkeypatch):
    monkeypatch.setattr(upgrades, "BUILT_UNIQUES", upgrades.BUILT_UNIQUES - {"rear_shot"})
    w = make_world(map_data)
    p = w.player
    wb.give_gun(w, p, "ray_gun")
    at_machine(w)
    steps(w, 10)
    press(w)
    press(w)
    press(w)
    assert p.weapons.slots[1].level == 2
    got = seen(w, "machine", "standin_upgrade")
    assert len(got) == 1 and got[0].data["unique"] == "rear_shot"


def test_replacing_a_weapon_loses_its_upgrades(map_data):
    w = make_world(map_data)
    p = w.player
    wb.set_level(w, p, 0, 3)
    wb.give_gun(w, p, "pistol", slot=0)
    assert p.weapons.slots[0].level == 0
    wb.set_level(w, p, wb.MELEE, 2)
    wb.set_melee(w, p, "hammer")
    assert p.weapons.melee.level == 0


def test_laser_upgrade_resets_heat_and_grows_bar(map_data):
    from mortui.weapons import laser
    w = make_world(map_data)
    p = w.player
    wb.give_gun(w, p, "laser")
    gun = p.weapons.slots[1]
    laser.set_heat(gun.heat, wb.wstats(gun), wb.wstats(gun)["heat_shots"], w.time)
    assert gun.heat.locked(w.time)
    wb.set_level(w, p, 1, 1)
    assert gun.heat.heat == 0 and not gun.heat.locked(w.time)
    assert wb.wstats(gun)["heat_shots"] == 9


# ---- Pistol U2 / U3 ------------------------------------------------------------------------------------------
def fire_pistol(w, level, mag=None, seconds=0.4):
    p = w.player
    wb.set_level(w, p, 0, level)
    if mag is not None:
        p.weapons.slots[0].mag = mag
    wb.select(w, p, 0)
    steps(w, 10)
    p.weapons.forced_trigger = "spam"
    steps(w, round(seconds * 60))
    p.weapons.forced_trigger = None
    return [e for e in w.seen if e.kind == "weapon" and e.data.get("what") == "shot"]


@pytest.mark.parametrize("level, second", [(2, 0.5), (3, 1.0)])
def test_pistol_pairs(map_data, level, second):
    w = make_world(map_data)
    shots = fire_pistol(w, level, seconds=.65)
    times = [round(e.time, 3) for e in shots]
    assert len(shots) == 4                               # two complete pairs
    assert times[1] - times[0] == pytest.approx(balance.PISTOL_DOUBLE_GAP, abs=1e-6)
    assert times[2] - times[0] == pytest.approx(wb.interval("pistol"), abs=1e-6)
    assert [e.data["share"] for e in shots] == [1.0, second, 1.0, second]
    assert w.player.weapons.slots[0].mag == 16 - 4       # 2 ammo per shot


def test_pistol_pair_with_one_bullet_fires_one(map_data):
    w = make_world(map_data)
    shots = fire_pistol(w, 3, mag=1, seconds=0.1)
    assert len(shots) == 1


def test_pistol_u3_second_bullet_full_damage(map_data):
    w = make_world(map_data)
    from mortui.creatures import dummy
    p = w.player
    player_sys.teleport(w, p, 262.0, 98.0)
    dummy.spawn(w, 267.0, 98.0, hp=math.inf, pinned=True)
    player_sys.set_intent(p, player_sys.Intent(aim=(270.0, 98.0)))
    fire_pistol(w, 3, seconds=balance.PISTOL_DOUBLE_GAP + 2 * DT)
    hits = [e.data["damage"] for e in w.seen if e.kind == "hit"]
    assert hits[:2] == [50, 50]


# ---- Knife U2 / U3 ------------------------------------------------------------------------------------------
def test_knife_light_feet_only_while_held(map_data):
    w = make_world(map_data)
    p = w.player
    wb.set_level(w, p, wb.MELEE, 2)
    base = player_sys.speed_multipliers(p)
    assert base["walk"] == balance.WALK_MULTIPLIER
    wb.toggle_melee(w, p)
    m = player_sys.speed_multipliers(p)
    assert m["walk"] == pytest.approx(balance.WALK_MULTIPLIER + balance.KNIFE_SPEED_BONUS[0])
    assert m["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER + balance.KNIFE_SPEED_BONUS[1])


def test_knife_stab_damage_bleed_cooldown(map_data):
    w = make_world(map_data, coins=0)
    w.ai_on = False
    p = w.player
    player_sys.teleport(w, p, 262.0, 98.0)
    player_sys.set_intent(p, player_sys.Intent(aim=(270.0, 98.0)))
    wb.set_level(w, p, wb.MELEE, 3)
    wb.toggle_melee(w, p)
    c = creatures.spawn(w, "tank", x=264.6, y=98.0)
    steps(w, 10)
    wb.press_alt(w, p)
    steps(w, 10)
    stab = 30 * balance.KNIFE_STAB_MULT
    assert c.hp == c.max_hp - stab
    assert c.kbx == 0 and c.kby == 0                     # no knockback
    assert status.dot_dps(w, c, "bleed") == balance.KNIFE_BLEED_DPS
    wb.press_alt(w, p)                                   # on cooldown: nothing
    steps(w, 5)
    assert p.weapons.melee.stabs == 1
    hp = c.hp
    steps(w, 60)
    assert c.hp == hp - balance.KNIFE_BLEED_DPS          # 2 ticks of 15 in 1 s
    assert wb.stab_progress(w, p) is not None


def test_right_click_with_a_gun_does_nothing(map_data):
    w = make_world(map_data)
    p = w.player
    wb.press_alt(w, p)
    steps(w)
    assert seen(w, "weapon", "alt_none") and p.weapons.alt_time is None
