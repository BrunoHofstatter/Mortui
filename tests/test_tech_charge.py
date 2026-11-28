"""Slice 33: Tech Charge ("C4") — throw, land, remote detonate, LOS blast, self-damage + push,
Energy Shield, barricades, Volatile chain, U2 mini charge & detonator hand, U3 double blast,
switching vs replacing, Max Ammo / Specialis refill. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.creatures import registry
from mortui.systems import machines, player as player_sys
from mortui.weapons import base, tech_charge as c4, upgrades
from tests.test_weapons import Sim


def equip(sim: Sim, level: int = 0):
    slot = base.give_gun(sim.world, sim.p, "tech_charge", level=level)
    sim.run(0.4)
    return sim.p.weapons.slots[slot]


def test_tech_charge_upgrade_table_and_charges():
    assert [upgrades.level_stats("tech_charge", lv)["damage"] for lv in range(4)] == [150, 201, 251, 300]
    assert [upgrades.level_stats("tech_charge", lv)["reserve"] for lv in range(4)] == [20, 25, 30, 35]
    assert base.start_reload(Sim().world, Sim().p, base.Gun("tech_charge")) == "it never reloads (charges)"


def test_throw_lands_at_click_point_passes_creatures_and_low_cover_stops_at_wall():
    s = Sim(start=(6, 4))
    gun = equip(s, 0)
    # Creature between player and aim point does NOT stop the charge
    d = s.dummy(9, 4, hp=1000, pinned=True)
    s.p.forced_aim = (12.0, 4.0)
    base.press_fire(s.world, s.p)
    s.run(0.12)
    ch, = c4.active_for(s.world, gun)
    assert ch.state == "fly"
    # Mid-air right click does nothing
    base.press_alt(s.world, s.p)
    s.step()
    assert ch.state == "fly" and d.hp == 1000
    s.run(0.35)
    assert ch.state == "landed" and ch.x == pytest.approx(12.0, abs=0.05) and ch.y == pytest.approx(4.0, abs=0.05)
    assert gun.reserve == 19
    assert c4.show_detonator(s.world, gun)
    # Max 1 placed at U0: left click does nothing while out
    base.press_fire(s.world, s.p)
    s.step()
    assert len(c4.active_for(s.world, gun)) == 1 and gun.reserve == 19

    # Wall stop test
    s2 = Sim(start=(6, 4))
    g2 = equip(s2, 0)
    s2.world.map.blocks_shots = lambda x, y: x == 10
    s2.p.forced_aim = (18.0, 4.0)
    base.press_fire(s2.world, s2.p)
    s2.run(0.4)
    ch2, = c4.active_for(s2.world, g2)
    assert ch2.state == "landed" and ch2.x < 10.0

    # 20-tile max throw range (player_start (6, 4) puts player center at (7.0, 5.0))
    s3 = Sim(start=(6, 4))
    g3 = equip(s3, 0)
    s3.world.map.blocks_shots = lambda x, y: False
    x0, y0 = s3.p.x, s3.p.y
    s3.p.forced_aim = (x0 + 40.0, y0)
    base.press_fire(s3.world, s3.p)
    s3.run(1.2)
    ch3, = c4.active_for(s3.world, g3)
    assert ch3.state == "landed" and ch3.x == pytest.approx(x0 + balance.C4_THROW_RANGE, abs=0.05)


def test_detonate_los_coins_shield_barricade_and_throw_interval():
    s = Sim(start=(6, 4))
    gun = equip(s, 0)
    w = s.world
    w.map.blocks_shots = lambda x, y: x == 11 and y == 4
    near = s.dummy(9.5, 4.5, hp=500, pinned=True)
    shielded = s.dummy(10.0, 5.7, hp=500, pinned=True)
    shielded.shield = True
    behind_pillar = s.dummy(12.2, 4.5, hp=500, pinned=True)
    in_closet = s.dummy(10.0, 3.3, hp=500, pinned=True)
    in_closet.in_closet = True
    s.p.forced_aim = (10.0, 4.5)
    base.press_fire(w, s.p)
    s.run(0.35)
    coins0 = w.wallet.coins
    base.press_alt(w, s.p)
    s.step()
    assert near.hp == 350
    assert shielded.hp == 500 and not shielded.shield
    assert behind_pillar.hp == 500
    assert in_closet.hp == 500
    assert w.wallet.coins == pytest.approx(coins0 + 75.0)
    assert not c4.active_for(w, gun)
    # Next throw must wait 0.5 s after detonation
    base.press_fire(w, s.p)
    s.run(0.2)
    assert not c4.active_for(w, gun)
    s.run(0.35)
    base.press_fire(w, s.p)
    s.step()
    assert len(c4.active_for(w, gun)) == 1


def test_self_damage_armor_push_and_pillar_cover():
    # Standing close takes 8 HP (reduced by armor) and gets pushed away
    s = Sim(start=(10, 4))
    equip(s, 0)
    s.p.forced_aim = (12.0, 5.0)
    base.press_fire(s.world, s.p)
    s.run(0.2)
    x0 = s.p.x
    base.press_alt(s.world, s.p)
    s.run(0.1)
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.C4_SELF_DAMAGE)
    assert s.p.x < x0 - 0.1

    # Armor reduces self-damage
    s2 = Sim(start=(10, 4))
    equip(s2, 0)
    player_sys.set_armor(s2.world, s2.p, "chestplate", "strong")     # 6 defense -> 18% reduction
    s2.p.forced_aim = (12.0, 5.0)
    base.press_fire(s2.world, s2.p)
    s2.run(0.2)
    base.press_alt(s2.world, s2.p)
    s2.step()
    assert s2.p.hp == pytest.approx(balance.PLAYER_MAX_HP - 8.0 * (1.0 - 6 * balance.DEFENSE_PER_POINT))

    # Pillar blocks self-damage
    s3 = Sim(start=(8, 4))
    equip(s3, 0)
    s3.p.x, s3.p.y = 9.4, 4.5
    s3.p.forced_aim = (11.6, 4.5)
    base.press_fire(s3.world, s3.p)
    s3.run(0.25)
    s3.world.map.blocks_shots = lambda x, y: x == 10 and y == 4
    base.press_alt(s3.world, s3.p)
    s3.step()
    assert s3.p.hp == balance.PLAYER_MAX_HP


def test_volatile_chain_explosion():
    s = Sim(start=(6, 4))
    equip(s, 0)
    w = s.world
    w.ai_on = False
    vol = registry.spawn(w, "volatile_bomber", 11.0, 4.0)
    bystander = registry.spawn(w, "zombie", 13.0, 4.0)     # 2 tiles from Volatile, >3 tiles from C4 at 9.2
    s.p.forced_aim = (9.2, 4.0)
    base.press_fire(w, s.p)
    s.run(0.25)
    base.press_alt(w, s.p)
    s.step()
    assert vol.dead and vol.exploded
    assert bystander.hp < bystander.max_hp


def test_u2_mini_charge_detonator_hand_and_u3_double_blast():
    s = Sim(start=(6, 4))
    gun = equip(s, 3)
    w = s.world
    d_full = s.dummy(10.0, 4.0, hp=1000, pinned=True)
    d_mini = s.dummy(16.0, 4.0, hp=1000, pinned=True)
    d_mini_far = s.dummy(18.9, 4.0, hp=1000, pinned=True)   # >2.0 edge distance from mini at 16.0
    # 1st throw (full charge)
    s.p.forced_aim = (10.0, 4.0)
    base.press_fire(w, s.p)
    s.run(0.25)
    assert len(c4.active_for(w, gun)) == 1 and not c4.show_detonator(w, gun)
    # 2nd throw blocked before 0.5 s
    s.p.forced_aim = (16.0, 4.0)
    base.press_fire(w, s.p)
    s.step()
    assert len(c4.active_for(w, gun)) == 1
    # After 0.5 s: throws mini charge, now 2 out -> detonator hand!
    s.run(0.35)
    base.press_fire(w, s.p)
    s.run(0.6)
    placed = c4.active_for(w, gun)
    assert len(placed) == 2 and not placed[0].mini and placed[1].mini
    assert placed[1].radius == balance.C4_MINI_RADIUS
    assert c4.show_detonator(w, gun)
    assert gun.reserve == 33
    # 1st right click: both explode once (300 dmg full, 150 dmg mini), both stay with 1 blast left
    base.press_alt(w, s.p)
    s.step()
    assert d_full.hp == 700 and d_mini.hp == 850 and d_mini_far.hp == 1000
    assert [c.blasts_left for c in c4.active_for(w, gun)] == [1, 1]
    # Early 2nd right click (<0.5 s) does nothing
    s.run(0.2)
    base.press_alt(w, s.p)
    s.step()
    assert d_full.hp == 700
    # After 0.5 s: 2nd right click blows both up a second time and clears them
    s.run(0.35)
    base.press_alt(w, s.p)
    s.step()
    assert d_full.hp == 400 and d_mini.hp == 700
    assert not c4.active_for(w, gun)
    # Next throw waits 0.5 s after the LAST blast
    base.press_fire(w, s.p)
    s.run(0.2)
    assert not c4.active_for(w, gun)
    s.run(0.35)
    base.press_fire(w, s.p)
    s.step()
    assert len(c4.active_for(w, gun)) == 1


def test_u3_double_blast_self_damage_hits_both_times():
    s = Sim(start=(10, 4))
    equip(s, 3)
    s.p.forced_aim = (11.5, 4.0)
    base.press_fire(s.world, s.p)
    s.run(0.2)
    base.press_alt(s.world, s.p)
    s.step()
    assert s.p.hp == pytest.approx(12.0)
    s.run(0.55)
    base.press_alt(s.world, s.p)
    s.step()
    assert s.p.hp == pytest.approx(4.0)


def test_switching_keeps_charges_replacing_removes_them_and_refill_works():
    s = Sim(start=(6, 4))
    slot = base.give_gun(s.world, s.p, "tech_charge", slot=1, level=0)
    s.run(0.3)
    gun = s.p.weapons.slots[slot]
    s.p.forced_aim = (10.0, 4.0)
    base.press_fire(s.world, s.p)
    s.run(0.3)
    assert len(c4.active_for(s.world, gun)) == 1
    # Switch to Pistol: charge stays, right click does NOT detonate while not holding Tech Charge
    base.select(s.world, s.p, 0)
    s.run(0.2)
    base.press_alt(s.world, s.p)
    s.step()
    assert len(c4.active_for(s.world, gun)) == 1
    # Specialis / Max Ammo detects missing charges and refills
    assert not machines.ammo_full(s.p)
    base.fill_all(s.world, s.p, "test")
    assert gun.reserve == 20 and machines.ammo_full(s.p)
    # Replacing Tech Charge removes all placed charges immediately
    base.give_gun(s.world, s.p, "rifle", slot=slot)
    assert not s.world.moving_shots
