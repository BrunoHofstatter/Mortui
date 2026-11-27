"""Slice 28: the unique upgrades of the Ray Gun, Laser Pistol, Hammer and Red Light Saber (doc 05 §6.3-§6.5).
Pure rules (rear angle, heat damage, heat speed, block arc) and real-World behavior:
- Ray Gun U2 rear shot (50%) / U3 (100%), own independent 0.5 s interval, uses 1 ammo, sprint / reload / empty guards,
  infinite pierce behind the player;
- Laser Pistol U2 heat damage (read before +1 heat: 0% cold, +45% at 90% heat), U3 heat speed (+0.15 / +0.10 scaled by
  heat fraction, only while holding it, caps apply);
- Hammer U2 360° full swing + knockback straight away + walls still block, U3 1.0 s stun (restarts, bosses / dummies /
  shielded / killed immune);
- Red Light Saber U2 0.2 s front 90° block window after each powered swing lands (hilt bash doesn't, switching ends it,
  blocks Skeleton bone, Queen web without slow or cobweb, and front melee; never blocks flank/rear or explosions),
  U3 reflect (2x saber damage back to living sender instantly; dead sender does nothing; shield absorbs reflect; works
  with god on);
- All 20/20 uniques of the 10 built weapons show real 12b texts in the Upgrade Machine.
Pure logic (no pygame)."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.bosses import queen as queen_mod
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import dummy
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import combat, explosions, machines, status
from mortui.systems import player as player_sys
from mortui.weapons import base as wb
from mortui.weapons import laser, projectiles, uniques, upgrades
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
PX, PY = 275.0, 108.0                         # open Music Room center (clear floor in all directions)


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events)
    w.flow_budget = 100_000
    w.ai_on = False
    w.seen = []
    events.subscribe(lambda e: w.seen.append(e), kinds=("status", "weapon", "hit", "hurt", "projectile", "kill"))
    player_sys.teleport(w, w.player, PX, PY)
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def aim(w, x, y):
    player_sys.set_intent(w.player, player_sys.Intent(aim=(x, y)))


def hold_gun(w, key, level):
    wb.give_gun(w, w.player, key, slot=1, level=level)
    steps(w, 20)


def hold_melee(w, key, level):
    wb.set_melee(w, w.player, key, level)
    wb.select(w, w.player, wb.MELEE)
    steps(w, 20)


def events(w, kind, what=None):
    return [e for e in w.seen if e.kind == kind and (what is None or e.data.get("what") == what)]


# ---- pure rules ------------------------------------------------------------------------------------------
def test_rear_angle_is_exact_opposite():
    assert uniques.angle_diff(uniques.rear_angle(0.0), math.pi) < 1e-9
    assert uniques.angle_diff(uniques.rear_angle(math.pi / 2), -math.pi / 2) < 1e-9
    assert uniques.angle_diff(uniques.rear_angle(-0.7), -0.7 + math.pi) < 1e-9


def test_laser_heat_damage_and_speed_formulas():
    assert uniques.heat_damage_mult(0.0) == pytest.approx(1.0)
    assert uniques.heat_damage_mult(0.5) == pytest.approx(1.25)
    assert uniques.heat_damage_mult(0.9) == pytest.approx(1.45)
    assert uniques.heat_damage_mult(1.0) == pytest.approx(1.50)
    assert uniques.heat_speed_bonus(0.0) == pytest.approx((0.0, 0.0))
    assert uniques.heat_speed_bonus(0.5) == pytest.approx((balance.LASER_HEAT_SPEED[0] * 0.5,
                                                           balance.LASER_HEAT_SPEED[1] * 0.5))
    assert uniques.heat_speed_bonus(1.0) == pytest.approx(balance.LASER_HEAT_SPEED)


def test_block_arc_front_90_degrees():
    assert uniques.in_block_arc(0.0, 0.0)
    assert uniques.in_block_arc(0.0, math.radians(45.0))
    assert uniques.in_block_arc(0.0, math.radians(-45.0))
    assert not uniques.in_block_arc(0.0, math.radians(46.0))
    assert not uniques.in_block_arc(0.0, math.pi)


def test_all_twenty_uniques_of_built_weapons_show_real_texts():
    from mortui.data import texts
    for key in balance.WEAPONS:
        for tier in (2, 3):
            assert upgrades.built_unique(key, tier), (key, tier)
            _name, desc, general = machines.text_for(key, tier)
            assert not general and desc == texts.UPGRADE_TEXTS[key][tier - 1], (key, tier)


# ---- Ray Gun U2 / U3: rear shot --------------------------------------------------------------------------
def test_ray_gun_u2_rear_shot_50_percent_and_independent_of_left_click(map_data):
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "ray_gun", 2)
    aim(w, PX + 10.0, PY)                              # facing east (+x)
    front = dummy.spawn(w, PX + 4.0, PY, hp=math.inf, pinned=True)
    back1 = dummy.spawn(w, PX - 4.0, PY, hp=math.inf, pinned=True)
    back2 = dummy.spawn(w, PX - 7.0, PY, hp=math.inf, pinned=True)
    steps(w, 2)
    gun = p.weapons.slots[1]
    mag0 = gun.mag
    # Left click (east) and right click (west) on the SAME step: independent timers!
    wb.press_fire(w, p)
    wb.press_alt(w, p)
    steps(w, 2)
    assert gun.mag == mag0 - 2
    assert w.unique_counts["rear_shots"] == 1
    hits = events(w, "hit")
    by_target = {e.data["target"]: e.data["damage"] for e in hits}
    assert by_target[front.id] == pytest.approx(84.0)                  # full U2 forward shot
    assert by_target[back1.id] == pytest.approx(42.0)                  # 50% U2 rear shot, pierces both
    assert by_target[back2.id] == pytest.approx(42.0)
    # Rear shot fires again after RAY_REAR_INTERVAL (0.5 s), while left click's 0.75 s cooldown is still running
    steps(w, 30)                                                       # +0.50 s
    wb.press_alt(w, p)
    steps(w, 2)
    assert w.unique_counts["rear_shots"] == 2
    assert gun.mag == mag0 - 3


def test_ray_gun_u3_rear_shot_full_damage_and_guards(map_data):
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "ray_gun", 3)
    aim(w, PX + 10.0, PY)
    back = dummy.spawn(w, PX - 4.0, PY, hp=math.inf, pinned=True)
    steps(w, 2)
    wb.press_alt(w, p)
    steps(w, 2)
    hits = events(w, "hit")
    assert hits[-1].data["target"] == back.id and hits[-1].data["damage"] == pytest.approx(100.0)
    assert p.weapons.last["mult"] == pytest.approx(1.0) and p.weapons.last["rear"] is True
    # Sprinting blocks rear shot
    steps(w, 35)
    p.forced_move = (1.0, 0.0, True)
    steps(w, 2)
    wb.press_alt(w, p)
    steps(w, 2)
    assert w.unique_counts["rear_shots"] == 1
    p.forced_move = None
    steps(w, 2)
    # Empty magazine starts reload instead of firing
    gun = p.weapons.slots[1]
    gun.mag = 0
    wb.press_alt(w, p)
    steps(w, 2)
    assert gun.reloading and w.unique_counts["rear_shots"] == 1


def test_ray_gun_u1_right_click_does_nothing(map_data):
    w = make_world(map_data)
    hold_gun(w, "ray_gun", 1)
    wb.press_alt(w, w.player)
    steps(w, 2)
    assert w.unique_counts["rear_shots"] == 0
    assert events(w, "weapon", "alt_none")


# ---- Laser Pistol U2 / U3: heat damage & heat speed ------------------------------------------------------
def test_laser_u2_heat_damage_scales_before_adding_shot_heat(map_data):
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "laser", 2)
    aim(w, PX + 10.0, PY)
    dummy.spawn(w, PX + 4.0, PY, hp=math.inf, pinned=True)
    steps(w, 2)
    gun = p.weapons.slots[1]
    s = wb.wstats(gun)
    base_dmg = s["damage"]                                             # 57 at U2
    # Cold (0% heat): x1.0
    wb.press_fire(w, p)
    steps(w, 2)
    hits = events(w, "hit")
    assert hits[-1].data["damage"] == pytest.approx(base_dmg)
    # Wait past fire_interval, set heat to 90% of bar (0.9 * heat_shots): +45% damage!
    steps(w, 25)
    laser.set_heat(gun.heat, s, 0.9 * s["heat_shots"], w.time)
    wb.press_fire(w, p)
    steps(w, 2)
    hits = events(w, "hit")
    assert hits[-1].data["damage"] == pytest.approx(base_dmg * 1.45)
    assert p.weapons.last["mult"] == pytest.approx(1.45)


def test_laser_u3_heat_speed_only_while_held_and_scales_with_heat(map_data):
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "laser", 3)
    gun = p.weapons.slots[1]
    s = wb.wstats(gun)
    # Cold: no bonus
    m0 = player_sys.speed_multipliers(p)
    assert m0["walk"] == pytest.approx(balance.WALK_MULTIPLIER)
    assert m0["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER)
    # 50% heat: half bonus
    laser.set_heat(gun.heat, s, 0.5 * s["heat_shots"], w.time)
    m50 = player_sys.speed_multipliers(p)
    assert m50["walk"] == pytest.approx(balance.WALK_MULTIPLIER + balance.LASER_HEAT_SPEED[0] * 0.5)
    assert m50["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER + balance.LASER_HEAT_SPEED[1] * 0.5)
    # 90% heat: 90% bonus
    laser.set_heat(gun.heat, s, 0.9 * s["heat_shots"], w.time)
    m90 = player_sys.speed_multipliers(p)
    assert m90["walk"] == pytest.approx(balance.WALK_MULTIPLIER + balance.LASER_HEAT_SPEED[0] * 0.9)
    # Holstered (switch to Pistol in slot 0): bonus gone!
    wb.select(w, p, 0)
    m_off = player_sys.speed_multipliers(p)
    assert m_off["walk"] == pytest.approx(balance.WALK_MULTIPLIER)
    assert m_off["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER)


# ---- Hammer U2 / U3: 360° full swing & 1.0 s stun --------------------------------------------------------
def test_hammer_u2_hits_360_degrees_and_pushes_straight_away(map_data):
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "hammer", 2)
    aim(w, PX + 10.0, PY)                              # facing east
    front = creatures.spawn(w, "tank", x=PX + 2.5, y=PY)
    back = creatures.spawn(w, "tank", x=PX - 2.5, y=PY)
    north = creatures.spawn(w, "tank", x=PX, y=PY - 2.5)
    steps(w, 2)
    wb.press_fire(w, p)
    steps(w, 15)
    assert front.hp < front.max_hp and back.hp < back.max_hp and north.hp < north.max_hp
    assert front.kbx > 0 and back.kbx < 0 and north.kby < 0            # pushed straight away from player
    assert not status.stunned(front, w.time)                           # U2 has no stun yet


def test_hammer_u3_stuns_surviving_unshielded_creatures_and_respects_immunities(map_data):
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "hammer", 3)
    aim(w, PX + 10.0, PY)
    z_ok = creatures.spawn(w, "zombie", x=PX - 2.4, y=PY)              # behind player, survives 30 dmg -> stunned
    z_shield = creatures.spawn(w, "zombie", x=PX + 2.4, y=PY)          # shielded -> shield absorbs, NOT stunned
    z_shield.shield = True
    z_low = creatures.spawn(w, "zombie", x=PX, y=PY + 2.4)             # dies to 30 dmg -> NOT stunned
    z_low.hp = 10.0
    boss = creatures.spawn(w, "tank", x=PX, y=PY - 2.4)
    boss.boss = True                                                   # boss immune
    steps(w, 2)
    wb.press_fire(w, p)
    steps(w, 12)                                                       # hit_delay 0.15 s = 9 steps
    assert status.stunned(z_ok, w.time)
    assert status.stun_left(z_ok, w.time) == pytest.approx(balance.HAMMER_STUN_TIME, abs=0.08)
    assert not z_shield.shield and not status.stunned(z_shield, w.time)
    assert z_low.dead and not status.stunned(z_low, w.time)
    assert not status.stunned(boss, w.time)
    assert w.unique_counts["hammer_stuns"] == 1


# ---- Red Light Saber U2 / U3: block & reflect ------------------------------------------------------------
def test_saber_u2_blocks_front_bone_and_melee_not_behind_or_explosion(map_data):
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "saber", 2)
    aim(w, PX + 10.0, PY)                              # facing east
    sk = creatures.spawn(w, "skeleton", x=PX + 5.0, y=PY)              # outside Saber reach (3.85 t)
    z_front = creatures.spawn(w, "tank", x=PX + 4.5, y=PY)
    z_back = creatures.spawn(w, "zombie", x=PX - 2.2, y=PY)
    steps(w, 2)
    hp0 = p.hp
    # Skeleton shoots from 5 tiles east (arrives in ~0.21 s = 12-13 steps); swing after 4 steps to parry it!
    projectiles.fire(w, sk, "bone", p.x, p.y)
    steps(w, 4)
    wb.press_fire(w, p)
    steps(w, 4)                                        # swing lands -> 0.2 s block window opens
    assert uniques.blocking(p, w.time)
    player_sys.queue_hit(p, combat.Hit(4.0, z_front.name, 0.0, (z_front.x, z_front.y), kind="melee", sender=z_front.id))
    steps(w, 8)                                        # bone arrives inside the block window
    assert p.hp == hp0                                 # both front bone and front melee blocked!
    assert w.unique_counts["blocks"] == 2
    assert w.unique_counts["reflects"] == 0            # U2 only blocks, never reflects
    assert sk.hp == sk.max_hp and z_front.hp == z_front.max_hp
    # Attack from behind IS NOT blocked (even inside a fresh block window)
    steps(w, 26)                                       # past saber 0.4 s cooldown
    wb.press_fire(w, p)
    steps(w, 4)
    assert uniques.blocking(p, w.time)
    player_sys.queue_hit(p, combat.Hit(4.0, z_back.name, 0.0, (z_back.x, z_back.y), kind="melee", sender=z_back.id))
    steps(w, 1)
    assert p.hp == pytest.approx(hp0 - 4.0)
    # Wait out i-frames, fresh block window, test explosion from front -> NOT blocked!
    steps(w, 40)
    hp1 = p.hp
    wb.press_fire(w, p)
    steps(w, 4)
    assert uniques.blocking(p, w.time)
    explosions.explode(w, PX + 1.8, PY, 2.5, "bomb_skeleton#99", player_damage=5.0)
    steps(w, 1)
    assert p.hp == pytest.approx(hp1 - 5.0)


def test_saber_u2_hilt_bash_and_switching_do_not_block(map_data):
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "saber", 2)
    aim(w, PX + 10.0, PY)
    p.weapons.melee.battery = 0                        # empty: hilt bash
    wb.press_fire(w, p)
    steps(w, 5)
    assert not uniques.blocking(p, w.time)
    # With battery, switching away immediately ends the block window
    p.weapons.melee.battery = 10
    steps(w, 60)                                       # past hilt cooldown
    wb.press_fire(w, p)
    steps(w, 4)
    assert uniques.blocking(p, w.time)
    wb.select(w, p, 0)
    assert not uniques.blocking(p, w.time)


def test_saber_u2_blocks_queen_web_without_slow_or_cobweb(map_data):
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "saber", 2)
    aim(w, PX + 10.0, PY)
    q = queen_mod.Queen(w.next_id(), queen_mod.KEY, PX + 2.5, PY)
    w.creatures.append(q)
    steps(w, 2)
    wb.press_fire(w, p)
    steps(w, 4)
    assert uniques.blocking(p, w.time)
    hp0 = p.hp
    projectiles.fire(w, q, "web", p.x, p.y, speed=18.0, damage=6.0, max_dist=13.0,
                     slow=(0.30, 2.0, queen_mod.WEB_SLOW_SOURCE), patch=True)
    steps(w, 6)
    assert p.hp == hp0
    assert status.slow_of(p, w.time)[0] == 0.0         # no slow from blocked web
    assert len(w.webs) == 0                            # no cobweb patch dropped
    assert w.unique_counts["blocks"] == 1


def test_saber_u3_reflects_bone_and_melee_for_2x_damage_and_skips_dead_sender(map_data):
    w = make_world(map_data)
    p = w.player
    p.god = True                                       # reflect still works with god on (scenarios!)
    hold_melee(w, "saber", 3)
    aim(w, PX + 10.0, PY)
    # 1. Skeleton bone reflected from 5 tiles away: 2 x 120 = 240 dmg kills 80 HP skeleton instantly and pays coins
    sk = creatures.spawn(w, "skeleton", x=PX + 5.0, y=PY)
    coins0 = w.wallet.coins
    projectiles.fire(w, sk, "bone", p.x, p.y)
    steps(w, 4)
    wb.press_fire(w, p)
    steps(w, 12)
    assert sk.dead and sk.death_cause == "saber"
    assert w.unique_counts["blocks"] == 1 and w.unique_counts["reflects"] == 1
    assert w.wallet.coins == pytest.approx(coins0 + sk.max_hp * balance.COINS_PER_HP)
    # 2. Tank melee hit reflected: takes 240 dmg (300 -> 60 HP)
    steps(w, 25)
    tank = creatures.spawn(w, "tank", x=PX + 5.0, y=PY)
    wb.press_fire(w, p)
    steps(w, 4)
    player_sys.queue_hit(p, combat.Hit(8.0, tank.name, 0.3, (tank.x, tank.y), kind="melee", sender=tank.id))
    steps(w, 1)
    assert tank.hp == pytest.approx(tank.max_hp - 120 * balance.SABER_REFLECT_MULT)
    assert w.unique_counts["reflects"] == 2
    # 3. Shielded Tank absorbs the reflect (shield breaks, 0 HP lost)
    tank.shield = True
    hp_before_shield = tank.hp
    player_sys.queue_hit(p, combat.Hit(8.0, tank.name, 0.3, (tank.x, tank.y), kind="melee", sender=tank.id))
    steps(w, 1)
    assert not tank.shield and tank.hp == hp_before_shield
    assert w.unique_counts["reflects"] == 3
    # 4. Dead sender: bone is blocked, nothing happens on reflect
    steps(w, 25)
    sk_dead = creatures.spawn(w, "skeleton", x=PX + 5.0, y=PY)
    projectiles.fire(w, sk_dead, "bone", p.x, p.y)
    sk_dead.die(w, "dev")
    steps(w, 4)
    wb.press_fire(w, p)
    steps(w, 12)
    assert w.unique_counts["blocks"] == 4
    assert w.unique_counts["reflects"] == 3            # no reflect on a dead sender
    assert events(w, "weapon", "reflect_dead")


# ---- review regression tests (Astra 6.2 high findings) ---------------------------------------------------
def test_grazing_queen_web_outside_front_arc_is_never_double_checked(map_data):
    """Finding #1: a Queen web arriving from 60 deg off facing (outside 45 deg half-arc) hits once: HP drops, slow &
    cobweb apply, and Saber does NOT block or reflect it in resolve_hits."""
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "saber", 3)
    aim(w, PX + 10.0, PY)                              # facing east (0 deg)
    ang = math.radians(60.0)                           # 60 deg south-east: outside front 90 deg (+/-45 deg)
    q = queen_mod.Queen(w.next_id(), queen_mod.KEY, PX + math.cos(ang) * 5.2, PY + math.sin(ang) * 5.2)
    w.creatures.append(q)
    steps(w, 2)
    hp0 = p.hp
    q_hp0 = q.hp
    # Aim slightly off-center (grazing the front rim of the player's hitbox)
    projectiles.fire(w, q, "web", p.x + 0.45, p.y, speed=20.0, damage=6.0, max_dist=13.0,
                     slow=(0.30, 2.0, queen_mod.WEB_SLOW_SOURCE), patch=True)
    steps(w, 6)
    wb.press_fire(w, p)
    steps(w, 12)
    assert p.hp < hp0                                  # damage landed (not blocked)
    assert status.slow_of(p, w.time)[0] == pytest.approx(0.30)
    assert len(w.webs) == 1
    assert w.unique_counts["blocks"] == 0 and w.unique_counts["reflects"] == 0
    assert q.hp == q_hp0


def test_ray_gun_rear_click_buffer_near_end_of_empty_reload(map_data):
    """Finding #2: a right click inside CLICK_BUFFER of an empty reload finishing fires the rear shot at reload end;
    a right click outside CLICK_BUFFER is dropped."""
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "ray_gun", 2)
    aim(w, PX + 10.0, PY)
    gun = p.weapons.slots[1]
    # 1. Click outside CLICK_BUFFER (0.25 s left on empty reload) -> dropped
    gun.mag = 0
    wb.press_reload(w, p)
    assert gun.reloading
    steps(w, round((balance.RELOAD_TIME_DEFAULT - 0.25) * 60))
    wb.press_alt(w, p)
    steps(w, 20)                                       # reload finishes
    assert not gun.reloading and gun.mag == 16 and w.unique_counts["rear_shots"] == 0
    # 2. Click inside CLICK_BUFFER (0.06 s left on empty reload) -> buffered and fires at reload end!
    gun.mag = 0
    wb.press_reload(w, p)
    steps(w, round((balance.RELOAD_TIME_DEFAULT - 0.06) * 60))
    wb.press_alt(w, p)
    steps(w, 6)                                        # reload finishes
    assert not gun.reloading and gun.mag == 15 and w.unique_counts["rear_shots"] == 1


def test_ray_gun_repeated_and_alternating_empty_clicks_emit_dry_each_time(map_data):
    """Finding #5: repeated right clicks and alternating left/right clicks with 0 ammo each emit a `dry` event."""
    w = make_world(map_data)
    p = w.player
    hold_gun(w, "ray_gun", 2)
    gun = p.weapons.slots[1]
    gun.mag = 0
    gun.reserve = 0
    for _ in range(3):
        wb.press_alt(w, p)
        steps(w, 2)
    assert len(events(w, "weapon", "dry")) == 3
    wb.press_fire(w, p)
    steps(w, 2)
    wb.press_alt(w, p)
    steps(w, 2)
    assert len(events(w, "weapon", "dry")) == 5


def test_saber_reflect_carries_positive_shot_id(map_data):
    """Finding #6: reflected hits get a positive shot_id matching the reflect event so Overlays never leaks _pending[0]."""
    w = make_world(map_data)
    p = w.player
    hold_melee(w, "saber", 3)
    aim(w, PX + 10.0, PY)
    sk = creatures.spawn(w, "skeleton", x=PX + 5.0, y=PY)
    projectiles.fire(w, sk, "bone", p.x, p.y)
    steps(w, 4)
    wb.press_fire(w, p)
    steps(w, 12)
    ref = events(w, "weapon", "reflect")
    hits = [e for e in events(w, "hit") if e.data.get("target") == sk.id]
    assert len(ref) == 1 and ref[0].data["shot"] > 0
    assert len(hits) == 1 and hits[0].data["shot"] == ref[0].data["shot"]


def test_validation_rejects_broken_slice28_data(monkeypatch):
    """Finding #3: check_uniques and balance.load_checks catch non-360 Hammer U2 arc, missing U3 rear override, and
    missing OVERLAY_UNIQUE_COLORS keys."""
    from copy import deepcopy
    from mortui.devmode import checks

    # 1. Hammer U2 arc = 180 instead of 360
    bad_weapons = deepcopy(balance.WEAPONS)
    h_ups = list(bad_weapons["hammer"]["upgrades"])
    h_ups[1] = dict(h_ups[1], arc=180)
    bad_weapons["hammer"]["upgrades"] = tuple(h_ups)
    monkeypatch.setattr(balance, "WEAPONS", bad_weapons)
    rep = checks.Report()
    checks.check_uniques(rep)
    assert any("360" in e for e in rep.errors), rep.errors

    # 2. Missing explicit U3 rear override on Ray Gun
    bad_weapons2 = deepcopy(balance.WEAPONS)
    r_ups = list(bad_weapons2["ray_gun"]["upgrades"])
    r_ups[2] = {k: v for k, v in r_ups[2].items() if k != "rear"}
    bad_weapons2["ray_gun"]["upgrades"] = tuple(r_ups)
    monkeypatch.setattr(balance, "WEAPONS", bad_weapons2)
    rep2 = checks.Report()
    checks.check_uniques(rep2)
    assert any("rear" in e for e in rep2.errors), rep2.errors

    # 3. Missing key in OVERLAY_UNIQUE_COLORS (mutate in place so loader-copied load_checks.__globals__ sees it)
    monkeypatch.delitem(balance.OVERLAY_UNIQUE_COLORS, "block_idle")
    assert any("OVERLAY_UNIQUE_COLORS" in e for e in balance.load_checks())

