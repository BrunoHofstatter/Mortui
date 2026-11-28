"""Slice 34: Robotic Boomerang — throw, wall/range park, recall mid-flight & through walls, unlimited
pierce (once out, once back), throw_interval 0.6 s & catch_delay 0.1 s timing, switching vs replacing,
U2 spin (1.5 s, 40% / 0.25 s, one per throw, recall stops), U3 vortex (2.5 s, 3-tile pull, kb_resist,
bosses immune), no ammo / Max Ammo ignored. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.creatures import registry
from mortui.systems import machines
from mortui.weapons import base, boomerang as bm_mod, upgrades
from tests.test_weapons import Sim


def equip(sim: Sim, level: int = 0):
    slot = base.give_gun(sim.world, sim.p, "boomerang", level=level)
    sim.run(0.4)
    return sim.p.weapons.slots[slot]


def test_boomerang_upgrade_table_and_no_ammo():
    assert [upgrades.level_stats("boomerang", lv)["damage"] for lv in range(4)] == [40, 54, 67, 80]
    s = Sim()
    equip(s, 0)
    assert machines.ammo_full(s.p)
    assert base.start_reload(s.world, s.p, s.p.weapons.held_weapon()) == "it has no ammo"


def test_throw_pierces_parks_at_range_or_wall_and_recalls_through_walls():
    s = Sim(start=(6, 4))
    gun = equip(s, 0)
    w = s.world
    w.map.blocks_shots = lambda x, y: False
    x0, y0 = s.p.x, s.p.y
    line = [s.dummy(x0 + 2.5 + i * 2.5, y0, hp=500, pinned=True) for i in range(4)]
    s.p.facing = 0.0
    base.press_fire(w, s.p)
    s.run(0.9)
    bm = bm_mod.active_for(w, gun)
    assert bm is not None and bm.state == "parked" and bm.x == pytest.approx(x0 + balance.WEAPONS["boomerang"]["range"], abs=0.05)
    # Every target in the 12-tile line hit once on the way out (40 dmg each)
    assert [d.hp for d in line] == [460, 460, 460, 460]
    # Parked boomerang does NO damage
    s.run(0.5)
    assert [d.hp for d in line] == [460, 460, 460, 460]
    # Put a solid wall between player and boomerang: recall still flies straight through it!
    w.map.blocks_shots = lambda x, y: x == 10
    base.press_fire(w, s.p)
    s.run(0.75)
    assert bm_mod.active_for(w, gun) is None
    # Every target hit once more on the way back
    assert [d.hp for d in line] == [420, 420, 420, 420]

    # Wall parks an outbound throw early
    s2 = Sim(start=(6, 4))
    g2 = equip(s2, 0)
    s2.world.map.blocks_shots = lambda x, y: x == 11
    s2.p.facing = 0.0
    base.press_fire(s2.world, s2.p)
    s2.run(0.5)
    bm2 = bm_mod.active_for(s2.world, g2)
    assert bm2 is not None and bm2.state == "parked" and bm2.x < 11.0


def test_midflight_recall_throw_interval_and_catch_delay():
    # Short throw + immediate mid-flight recall -> gated by 0.6 s throw_interval
    s = Sim(start=(6, 4))
    gun = equip(s, 0)
    w = s.world
    w.map.blocks_shots = lambda x, y: False
    d = s.dummy(s.p.x + 2.5, s.p.y, hp=500, pinned=True)
    s.p.facing = 0.0
    t0 = w.time
    base.press_fire(w, s.p)
    s.run(0.25)                                   # 4 tiles out, past dummy, still flying
    bm = bm_mod.active_for(w, gun)
    assert bm is not None and bm.state == "out" and d.hp == 460
    base.press_fire(w, s.p)                       # recall mid-flight (NOT blocked by throw_interval!)
    s.run(0.25)
    assert bm_mod.active_for(w, gun) is None and d.hp == 420
    # Elapsed ~0.50 s < 0.60 s throw_interval: cannot throw yet
    base.press_fire(w, s.p)
    s.step()
    assert bm_mod.active_for(w, gun) is None
    # Past 0.60 s from t0: throws again
    s.run(max(0.0, t0 + 0.62 - w.time))
    base.press_fire(w, s.p)
    s.step()
    assert bm_mod.active_for(w, gun) is not None

    # Long 12-tile trip (>0.6 s total) -> gated by 0.1 s catch_delay, not extra 0.6 s
    s2 = Sim(start=(6, 4))
    g2 = equip(s2, 0)
    s2.world.map.blocks_shots = lambda x, y: False
    s2.p.facing = 0.0
    base.press_fire(s2.world, s2.p)
    s2.run(0.85)                                  # parked at 12 tiles
    base.press_fire(s2.world, s2.p)               # recall
    while bm_mod.active_for(s2.world, g2) is not None:
        s2.step()
    # Immediately after catch (<0.1 s): cannot throw yet
    base.press_fire(s2.world, s2.p)
    s2.step()
    assert bm_mod.active_for(s2.world, g2) is None
    # Clear click buffer so we verify explicit re-throw after catch_delay
    s2.p.weapons.press_time = None
    s2.run(0.12)
    base.press_fire(s2.world, s2.p)
    s2.step()
    assert bm_mod.active_for(s2.world, g2) is not None


def test_switching_finishes_flight_and_return_replacing_removes_it():
    s = Sim(start=(6, 4))
    slot = base.give_gun(s.world, s.p, "boomerang", slot=1, level=0)
    s.run(0.3)
    gun = s.p.weapons.slots[slot]
    s.world.map.blocks_shots = lambda x, y: False
    s.p.facing = 0.0
    base.press_fire(s.world, s.p)
    s.run(0.2)
    # Switch to Pistol mid-flight: boomerang flies on and parks
    base.select(s.world, s.p, 0)
    s.run(0.8)
    bm = bm_mod.active_for(s.world, gun)
    assert bm is not None and bm.state == "parked"
    # Switch back, recall, switch away: boomerang returns and is caught while holstered
    base.select(s.world, s.p, slot)
    s.run(0.2)
    base.press_fire(s.world, s.p)
    s.step()
    base.select(s.world, s.p, 0)
    s.run(0.8)
    assert bm_mod.active_for(s.world, gun) is None
    # Throw again, then replace slot -> boomerang disappears immediately
    base.select(s.world, s.p, slot)
    s.run(0.2)
    base.press_fire(s.world, s.p)
    s.run(0.2)
    assert bm_mod.active_for(s.world, gun) is not None
    base.give_gun(s.world, s.p, "shotgun", slot=slot)
    assert not s.world.moving_shots


def test_u2_spin_ticks_once_per_throw_and_recall_stops_spin():
    s = Sim(start=(6, 4))
    gun = equip(s, 2)
    w = s.world
    w.map.blocks_shots = lambda x, y: False
    d = s.dummy(s.p.x + balance.WEAPONS["boomerang"]["range"], s.p.y, hp=1000, pinned=True)
    s.p.facing = 0.0
    base.press_fire(w, s.p)
    s.run(0.85)
    bm = bm_mod.active_for(w, gun)
    assert bm is not None and bm.state == "parked" and d.hp == 933    # 1000 - 67 outbound hit
    # Right click starts 1.5 s spin -> 6 ticks of 40% x 67 = 26.8 = 160.8 dmg
    base.press_alt(w, s.p)
    s.run(1.65)
    assert bm.state == "parked" and bm.spun
    assert d.hp == pytest.approx(933 - 6 * (67 * balance.BOOMERANG_SPIN_DAMAGE), abs=0.05)
    # Second right click on the same throw does nothing (one spin per throw)
    hp_before = d.hp
    base.press_alt(w, s.p)
    s.run(0.5)
    assert bm.state == "parked" and d.hp == hp_before

    # Recall during spin stops the spin immediately
    s2 = Sim(start=(6, 4))
    g2 = equip(s2, 2)
    s2.world.map.blocks_shots = lambda x, y: False
    s2.p.facing = 0.0
    base.press_fire(s2.world, s2.p)
    s2.run(0.85)
    base.press_alt(s2.world, s2.p)
    s2.run(0.2)
    bm2 = bm_mod.active_for(s2.world, g2)
    assert bm2 is not None and bm2.state == "spin"
    base.press_fire(s2.world, s2.p)
    s2.step()
    assert bm2.state == "return"


def test_u3_vortex_pulls_creatures_respects_kb_resist_and_spares_bosses():
    tall = ["#" * 40] + ["#" + "a" * 38 + "#" for _ in range(15)] + ["#" * 40]
    s = Sim(rows=tall, start=(6, 7))
    gun = equip(s, 3)
    w = s.world
    w.ai_on = False
    w.map.blocks_shots = lambda x, y: False
    w.map.blocks_player = lambda x, y: False
    bx, by = s.p.x + balance.WEAPONS["boomerang"]["range"], s.p.y
    z = registry.spawn(w, "zombie", bx, by + 2.4)          # 2.4 tiles from parked boomerang, kb_resist 0
    z.hp = z.max_hp = 500.0
    tank = registry.spawn(w, "tank", bx, by - 2.4)         # 2.4 tiles away, kb_resist 0.75
    far = registry.spawn(w, "zombie", bx, by + 4.5)        # 4.5 tiles away (> 3-tile pull radius)
    boss_like = registry.spawn(w, "zombie", bx + 2.2, by)
    boss_like.boss = True
    s.p.facing = 0.0
    base.press_fire(w, s.p)
    s.run(0.85)
    bm = bm_mod.active_for(w, gun)
    assert bm is not None and bm.state == "parked"
    z_d0 = math.hypot(z.x - bm.x, z.y - bm.y)
    t_d0 = math.hypot(tank.x - bm.x, tank.y - bm.y)
    f_d0 = math.hypot(far.x - bm.x, far.y - bm.y)
    b_d0 = math.hypot(boss_like.x - bm.x, boss_like.y - bm.y)
    base.press_alt(w, s.p)
    s.run(0.6)
    assert bm.state == "spin"
    z_d1 = math.hypot(z.x - bm.x, z.y - bm.y)
    t_d1 = math.hypot(tank.x - bm.x, tank.y - bm.y)
    f_d1 = math.hypot(far.x - bm.x, far.y - bm.y)
    b_d1 = math.hypot(boss_like.x - bm.x, boss_like.y - bm.y)
    # Zombie pulled strongly (~1.8 tiles over 0.6 s), Tank pulled 4x slower (kb_resist 0.75), far & boss untouched
    assert z_d0 - z_d1 > 1.2
    assert 0.25 < t_d0 - t_d1 < 0.65
    assert f_d1 == pytest.approx(f_d0)
    assert b_d1 == pytest.approx(b_d0)
    # Spins full 2.5 s (still spinning at 2.0 s, parked at 2.7 s)
    s.run(1.4)
    assert bm.state == "spin"
    s.run(0.7)
    assert bm.state == "parked"


def test_shield_absorbs_one_pass_and_return_hits():
    s = Sim(start=(6, 4))
    equip(s, 0)
    w = s.world
    w.map.blocks_shots = lambda x, y: False
    d = s.dummy(10.0, 4.0, hp=500, pinned=True)
    d.shield = True
    s.p.facing = 0.0
    base.press_fire(w, s.p)
    s.run(0.4)
    assert d.hp == 500 and not d.shield
    base.press_fire(w, s.p)
    s.run(0.5)
    assert d.hp == 460
