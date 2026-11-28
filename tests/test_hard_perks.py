"""Slice 35: the 4 hard perks (doc 09 §3.4, §3.8, §3.9, §3.11) — Energy Shield, Heaven's TP, +1 Weapon Slot,
Sacrifice of Arms. Pure logic, headless, fast."""

from __future__ import annotations

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import barricades, combat, explosions, perks, sidepanel, status
from mortui.systems import player as player_sys
from mortui.weapons import base as wb
from mortui.weapons import boomerang as bm_mod
from mortui.weapons import tech_charge as c4_mod
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
WEAPON_SLOT_SID = 57
SACRIFICE_SID = 66
HEAVENS_TP_SID = 118
ENERGY_SHIELD_SID = 119
QUICK_FIRE_SID = 30
BOB_SID = 116


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, coins=30_000, power=True):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events)
    w.flow_budget = 100_000
    w.wallet.coins = float(coins)
    w.power.on = power
    w.seen = []
    events.subscribe(lambda e: w.seen.append(e), kinds=("perk", "panel", "refusal", "buy", "hurt", "status", "weapon"))
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def stand_at(w, sid, dy=-1.6):
    obj = w.perk_stations[sid]
    cx, cy = obj.center
    player_sys.teleport(w, w.player, cx, cy + dy)


def press(w):
    w.interact.press_queued = True
    steps(w)


def refusals(w):
    return [e.data.get("what") for e in w.seen if e.kind == "refusal"]


# ==================================================================================================
# 1. ENERGY SHIELD (doc 09 §3.8)
# ==================================================================================================
def test_energy_shield_starts_up_blocks_hit_no_kb_no_regen_reset_and_recharges(map_data):
    w = make_world(map_data)
    p = w.player
    p.hp = 12.0
    p.last_damage = -10.0                                  # regen timer already long ago
    p.next_regen = 0.0
    perks.grant(w, p, "energy_shield")
    assert perks.shield_up(p, w.time)
    x0, y0 = p.x, p.y
    player_sys.queue_hit(p, combat.Hit(8.0, "zombie", origin=(p.x - 1.0, p.y), knockback=10.0))
    steps(w)
    assert p.hp >= 12.0                                    # full hit absorbed, zero HP lost (regen may even tick)
    assert p.last_damage == -10.0                          # regen timer NOT reset
    assert p.kbx == 0.0 and p.kby == 0.0 and p.x == pytest.approx(x0)   # knockback blocked
    assert not perks.shield_up(p, w.time)
    assert p.invulnerable(w.time)                          # 0.2 s invuln granted on absorb
    assert p.shield_blocks == 1
    assert any(e.kind == "perk" and e.data.get("what") == "shield_break" for e in w.seen)
    # Recharging: still down before 20 s, then comes back up at 20 s
    steps(w, round(10.0 / DT))
    assert not perks.shield_up(p, w.time)
    prog = perks.shield_recharge_progress(p, w.time)
    assert prog is not None and 0.45 < prog < 0.55
    steps(w, round(10.5 / DT))
    assert perks.shield_up(p, w.time)
    assert perks.shield_recharge_progress(p, w.time) is None
    assert any(e.kind == "perk" and e.data.get("what") == "shield_ready" for e in w.seen)


def test_energy_shield_blocks_poison_hit_web_slow_and_c4_self_damage(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "energy_shield")
    # Poison Zombie hit: shield absorbs it, player does NOT get poisoned
    player_sys.queue_hit(p, combat.Hit(4.0, "poison_zombie", poison=True))
    steps(w)
    assert p.hp == p.max_hp and not status.poisoned(p, w.time)
    assert not perks.shield_up(p, w.time)
    # Reset shield via cooldowns hook, wait past 0.2 s invuln, test Queen web shot slow
    steps(w, 15)
    perks._reset_shield(w)
    assert perks.shield_up(p, w.time)
    player_sys.queue_hit(p, combat.Hit(3.0, "spider_queen", slow=(0.45, 2.5, "web_shot")))
    steps(w)
    assert p.hp == p.max_hp and status.slow_of(p, w.time)[0] == 0.0
    # Reset shield, wait past 0.2 s invuln, test own Tech Charge blast self-damage
    steps(w, 15)
    perks._reset_shield(w)
    explosions.explode(w, p.x + 0.5, p.y, radius=4.0, source="tech_charge", player_damage=10.0,
                       creature_damage=30.0, style="player")
    steps(w)
    assert p.hp == p.max_hp and not perks.shield_up(p, w.time)


def test_energy_shield_ignores_poison_ticks_and_eats_biggest_hit_in_frame(map_data):
    w = make_world(map_data)
    p = w.player
    # Apply poison BEFORE granting shield: ongoing poison ticks must NOT break the shield
    status.apply_poison(w, p)
    perks.grant(w, p, "energy_shield")
    steps(w, round((balance.POISON_TICK_INTERVAL + 0.1) / DT))
    assert perks.shield_up(p, w.time)                      # shield untouched by poison tick
    assert p.hp < p.max_hp                                 # poison tick still dealt damage
    # Same-frame multi-hit: eats the biggest hit, 0.2 s invuln blocks the rest
    p.hp = p.max_hp
    p.poison = None
    player_sys.queue_hit(p, combat.Hit(2.0, "bat"))
    player_sys.queue_hit(p, combat.Hit(14.0, "tank"))
    steps(w)
    assert p.hp == p.max_hp and not perks.shield_up(p, w.time)
    break_ev = [e for e in w.seen if e.kind == "perk" and e.data.get("what") == "shield_break"][-1]
    assert break_ev.data["source"] == "tank"


def test_energy_shield_blocks_hound_pounce_and_bounces_hound_back(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "energy_shield")
    h = creatures.spawn(w, "hound", p.x + 1.0, p.y)
    x_before = h.x
    h._resolve_attack(w, p, w.time)
    assert h.state != "latched" and not perks.shield_up(p, w.time)
    assert h.cooldown_until > w.time                       # cooldown triggered
    steps(w, 8)
    assert h.x > x_before + 0.5                            # bounced away
    assert p.hp == p.max_hp


# ==================================================================================================
# 2. HEAVEN'S TP (doc 09 §3.9)
# ==================================================================================================
def test_heavens_tp_teleports_detaches_hounds_stops_repair_keeps_reloads_and_objects(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "heavens_tp")
    perks.grant(w, p, "weapon_slot")
    wb.give_gun(w, p, "tech_charge", slot=1)
    wb.give_gun(w, p, "boomerang", slot=2)
    # Place a Tech Charge and throw Boomerang
    wb.select(w, p, 1)
    p.weapons.switch_end = -1.0
    wb.press_fire(w, p)
    steps(w, 2)
    assert len(c4_mod.active_for(w, p.weapons.slots[1])) == 1
    wb.select(w, p, 2)
    p.weapons.switch_end = -1.0
    wb.press_fire(w, p)
    steps(w, 2)
    assert bm_mod.active_for(w, p.weapons.slots[2]) is not None
    # Start reloading Pistol in slot 1
    wb.select(w, p, 0)
    p.weapons.switch_end = -1.0
    p.weapons.slots[0].mag = 0
    wb.press_reload(w, p)
    assert p.weapons.slots[0].reloading
    # Move far away (to Garden #57), latch a Hound via its real pounce, open a side panel
    stand_at(w, WEAPON_SLOT_SID)
    h = creatures.spawn(w, "hound", p.x + 0.5, p.y)
    h._resolve_attack(w, p, w.time)
    assert h.state == "latched"
    press(w)
    assert w.panel.open
    # Cast Heaven's TP
    ok = perks.use_heavens_tp(w, p, source="T")
    assert ok
    sx, sy = w.map.player_start().center
    assert p.x == pytest.approx(sx, abs=0.5) and p.y == pytest.approx(sy, abs=0.5)
    assert not perks.has(p, "heavens_tp")                  # consumed and slot freed
    assert h.state != "latched"                            # latched Hound detached
    assert not w.panel.open                                # side panel closed
    assert p.invulnerable(w.time)                          # 1 s invuln active
    assert p.heavens_invuln_until == pytest.approx(w.time + balance.HEAVENS_TP_INVULN)
    # Reloads, placed Tech Charges, and flying Boomerang keep going
    assert p.weapons.slots[0].reloading
    assert len(c4_mod.active_for(w, p.weapons.slots[1])) == 1
    assert bm_mod.active_for(w, p.weapons.slots[2]) is not None
    # Invuln blocks incoming hits during the 1 s window
    player_sys.queue_hit(p, combat.Hit(10.0, "zombie", origin=(p.x - 1.0, p.y), knockback=8.0))
    steps(w)
    assert p.hp == p.max_hp
    # Can buy Heaven's TP again later
    stand_at(w, HEAVENS_TP_SID)
    press(w)
    press(w)
    assert perks.has(p, "heavens_tp")


def test_heavens_tp_refused_in_round_10_boss_fight(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "heavens_tp")
    w.boss.state = "fight"
    x0, y0 = p.x, p.y
    ok = perks.use_heavens_tp(w, p, source="T")
    assert not ok
    assert perks.has(p, "heavens_tp")                      # NOT consumed
    assert "heaven_closed" in refusals(w)
    assert p.x == pytest.approx(x0) and p.y == pytest.approx(y0)


def test_heavens_tp_stops_active_barricade_repair(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "heavens_tp")
    b = next(iter(w.barricades.values()))
    barricades.set_planks(w, b.id, [0] * b.width)
    cx, cy = b.point(b.width / 2, -0.9)
    player_sys.teleport(w, p, cx, cy)
    p.forced_use = True
    steps(w, 5)
    assert w.repair.bid is not None
    assert perks.use_heavens_tp(w, p, source="T")
    assert w.repair.bid is None


# ==================================================================================================
# 3. +1 WEAPON SLOT (doc 09 §3.4)
# ==================================================================================================
def test_weapon_slot_adds_third_slot_and_losing_it_drops_slot_3_and_clears_world_objects(map_data):
    w = make_world(map_data)
    p = w.player
    assert len(p.weapons.slots) == balance.WEAPON_SLOTS
    perks.grant(w, p, "weapon_slot")
    assert len(p.weapons.slots) == balance.WEAPON_SLOTS + 1
    wb.give_gun(w, p, "shotgun", slot=1, level=1)
    wb.give_gun(w, p, "tech_charge", slot=2, level=2)
    # Place a Tech Charge from slot 3
    wb.select(w, p, 2)
    p.weapons.switch_end = -1.0
    wb.press_fire(w, p)
    steps(w, 2)
    assert len(w.moving_shots) == 1
    # Check replace warning mentions the gun in slot 3 + upgrade level
    warn = perks.replace_warning(p, "quick_fire", "weapon_slot")
    assert warn is not None and "Tech Charge" in warn and "U2" in warn
    # Losing +1 Weapon Slot drops slot 3 (Tech Charge), clears its placed charges, switches to slot 1
    perks.remove(w, p, "weapon_slot")
    assert len(p.weapons.slots) == balance.WEAPON_SLOTS
    assert [g.key for _, g in p.weapons.guns()] == ["pistol", "shotgun"]
    assert len(w.moving_shots) == 0
    assert p.weapons.held == 0


# ==================================================================================================
# 4. SACRIFICE OF ARMS (doc 09 §3.11)
# ==================================================================================================
def test_sacrifice_multiplies_player_damage_not_coins_not_self_or_enemy_damage(map_data):
    w = make_world(map_data)
    p = w.player
    c1 = creatures.spawn(w, "tank", p.x + 5, p.y)
    hp1 = c1.hp
    combat.hit_creature(w, c1, combat.CreatureHit(20.0, "pistol"))
    d_base = hp1 - c1.hp
    perks.grant(w, p, "sacrifice_of_arms")
    c2 = creatures.spawn(w, "tank", p.x + 6, p.y)
    hp2 = c2.hp
    combat.hit_creature(w, c2, combat.CreatureHit(20.0, "pistol"))
    d_sac = hp2 - c2.hp
    assert d_sac == pytest.approx(d_base * balance.SACRIFICE_DAMAGE_MULT)
    # Melee, bleed, burn, Tech Charge blast, Saber reflect all get x1.5
    for src in ("knife", "bleed", "burn", "tech_charge", "saber_reflect", "boomerang"):
        h0 = c2.hp
        combat.hit_creature(w, c2, combat.CreatureHit(10.0, src))
        assert h0 - c2.hp == pytest.approx(10.0 * balance.SACRIFICE_DAMAGE_MULT)
    # Enemy blast (pays=False) is NOT multiplied
    h0 = c2.hp
    combat.hit_creature(w, c2, combat.CreatureHit(10.0, "bomb", pays=False))
    assert h0 - c2.hp == pytest.approx(10.0)
    # Kill coins remain unchanged (based on creature max_hp * COINS_PER_HP)
    z = creatures.spawn(w, "zombie", p.x + 4, p.y)
    coins0 = w.wallet.coins
    combat.hit_creature(w, z, combat.CreatureHit(500.0, "pistol"))
    assert w.wallet.coins - coins0 == pytest.approx(z.max_hp * balance.COINS_PER_HP * z.coin_mult)
    # Tech Charge self-damage is NOT multiplied by Sacrifice
    hp_p = p.hp
    explosions.explode(w, p.x + 0.5, p.y, radius=4.0, source="tech_charge", player_damage=6.0,
                       creature_damage=20.0, style="player")
    steps(w)
    assert hp_p - p.hp == pytest.approx(6.0)


def test_sacrifice_two_to_one_drop_choice_via_station_panel(map_data):
    w = make_world(map_data)
    p = w.player
    wb.give_gun(w, p, "ray_gun", slot=1, level=2)
    stand_at(w, SACRIFICE_SID)
    press(w)
    assert w.panel.open and w.panel.view == "station"
    press(w)
    # 2 guns -> 1 slot: opens the Sacrifice gun-choice screen ("drop")
    assert w.panel.open and w.panel.view == "sacrifice"
    assert not perks.has(p, "sacrifice_of_arms")
    # Pick 1 (drop Pistol, keep Ray Gun U2)
    sidepanel.select(w, p, 0)
    press(w)
    assert not w.panel.open and perks.has(p, "sacrifice_of_arms")
    assert len(p.weapons.slots) == 1
    assert p.weapons.slots[0].key == "ray_gun" and p.weapons.slots[0].level == 2
    assert p.weapons.held == 0
    # Cancelling Sacrifice leaves coins and guns untouched
    perks.remove(w, p, "sacrifice_of_arms")
    assert len(p.weapons.slots) == 2 and p.weapons.slots[1] is None  # empty slot restored!
    wb.give_gun(w, p, "shotgun", slot=1)
    coins_before = w.wallet.coins
    press(w)
    press(w)
    assert w.panel.view == "sacrifice"
    sidepanel.close(w, "Esc")
    assert not perks.has(p, "sacrifice_of_arms")
    assert len(p.weapons.slots) == 2 and w.wallet.coins == coins_before


def test_sacrifice_three_to_one_replacing_weapon_slot_keep_choice_clears_objects(map_data):
    w = make_world(map_data)
    p = w.player
    for k in ("weapon_slot", "speed", "fast_hands"):
        perks.grant(w, p, k)
    wb.give_gun(w, p, "tech_charge", slot=1)
    wb.give_gun(w, p, "boomerang", slot=2)
    # Place Tech Charge + throw Boomerang
    wb.select(w, p, 1)
    p.weapons.switch_end = -1.0
    wb.press_fire(w, p)
    steps(w, 2)
    wb.select(w, p, 2)
    p.weapons.switch_end = -1.0
    wb.press_fire(w, p)
    steps(w, 2)
    assert len(w.moving_shots) == 2
    # Buy Sacrifice at station with full perk slots -> replace screen -> pick weapon_slot -> sacrifice "keep" screen
    stand_at(w, SACRIFICE_SID)
    press(w)
    press(w)
    assert w.panel.view == "replace"
    sidepanel.select(w, p, 0)                              # 1 = +1 Weapon Slot
    press(w)
    assert w.panel.view == "sacrifice"
    assert perks.sacrifice_mode(p, "weapon_slot") == "keep"
    # Keep slot 2 (Tech Charge): drops Pistol and Boomerang (Boomerang vanishes, Tech Charge stays!)
    sidepanel.select(w, p, 1)
    press(w)
    assert not w.panel.open
    assert perks.has(p, "sacrifice_of_arms") and not perks.has(p, "weapon_slot")
    assert len(p.weapons.slots) == 1 and p.weapons.slots[0].key == "tech_charge"
    assert len(w.moving_shots) == 1 and w.moving_shots[0].gun.key == "tech_charge"


def test_sacrifice_with_one_gun_buys_immediately_and_compacts_slot(map_data):
    w = make_world(map_data)
    p = w.player
    # Put the single gun in slot 2 (slot 1 empty) to test compacting
    p.weapons.slots[1] = p.weapons.slots[0]
    p.weapons.slots[0] = None
    p.weapons.held = 1
    stand_at(w, SACRIFICE_SID)
    press(w)
    press(w)
    assert not w.panel.open and perks.has(p, "sacrifice_of_arms")
    assert len(p.weapons.slots) == 1 and p.weapons.slots[0].key == "pistol" and p.weapons.held == 0


def test_weapon_slot_and_sacrifice_together_give_two_slots_and_losing_weapon_slot_drops_slot_2(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "sacrifice_of_arms")
    assert perks.weapon_slots(p) == 1 and len(p.weapons.slots) == 1
    perks.grant(w, p, "weapon_slot")
    assert perks.weapon_slots(p) == 2 and len(p.weapons.slots) == 2
    wb.give_gun(w, p, "sniper", slot=1)
    perks.remove(w, p, "weapon_slot")
    assert perks.weapon_slots(p) == 1 and len(p.weapons.slots) == 1
    assert p.weapons.slots[0].key == "pistol"
