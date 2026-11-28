import math

import pytest

import balance
from mortui.systems import status
from mortui.weapons import base
from mortui.weapons.slime import SlimeBall
from tests.test_weapons import Sim


def ball(sim, level):
    gun = base.Gun("slime_gun", level)
    return SlimeBall(sim.p, gun, base.wstats(gun), 1)


@pytest.mark.parametrize("level,row", list(enumerate(((30, 55, 75, 90), (41, 74, 101, 121),
                                                (51, 92, 126, 151), (60, 110, 150, 180)))))
def test_bounce_damage_and_coins(level, row):
    s = Sim()
    shot = ball(s, level)
    for i in range(6):
        d = s.dummy(12, 4.5, hp=1000)
        shot.bounces = i
        coins = s.world.wallet.coins
        shot.land(s.world, d)
        damage = row[min(3, i)]
        assert d.hp == 1000 - damage and s.world.wallet.coins == coins + damage / 2
        assert (status.dot_dps(s.world, d, "burn") > 0) == (level >= 2 and i > 0)


def test_bank_spends_remaining_step_hits_first_creature_and_spreads_only_once():
    s = Sim(start=(6, 4))
    w, p = s.world, s.p
    p.facing = math.pi
    a = s.dummy(9, 4.5, hp=500, pinned=True)
    b = s.dummy(9, 6.5, hp=500, pinned=True)
    c = s.dummy(11, 6.5, hp=500, pinned=True)
    w.spatial.rebuild(w.creatures)
    shot = ball(s, 3)
    assert not shot.update(w, 1.5)
    assert shot.bounces == 1 and p.hp == p.max_hp and a.hp == 390
    s.run(3.2)
    assert (a.hp, b.hp, c.hp) == (360, 470, 500)
    assert not w.dots


def test_other_side_of_wall_is_safe_and_low_cover_allows_travel():
    s = Sim()
    d = s.dummy(10, s.p.y, hp=500)
    s.world.spatial.rebuild([d])
    shot = ball(s, 0)
    s.world.map.blocks_shots = lambda x, y: x == 8
    shot.update(s.world, .5)
    assert shot.bounces == 1 and d.hp == 500
    s.world.map.blocks_shots = lambda x, y: False
    assert not ball(s, 0).update(s.world, .5)
    assert d.hp == 470


def test_exact_corner_reflects_and_eleventh_wall_pops():
    s = Sim()
    s.world.map.blocks_shots = lambda x, y: x < 3 or x >= 7 or y < 3 or y >= 7
    s.p.facing = math.pi / 4
    shot = ball(s, 0)
    assert shot.update(s.world, .2)
    assert shot.bounces == 1 and shot.dx < 0 and shot.dy < 0
    s.p.facing = 0
    shot = ball(s, 0)
    assert not shot.update(s.world, 3)
    assert shot.bounces == 10 and shot.distance < 50


def test_range_is_total_across_banks_and_shield_prevents_burn():
    s = Sim()
    s.world.map.blocks_shots = lambda x, y: x < 3 or x >= 20
    shot = ball(s, 2)
    assert not shot.update(s.world, 4)
    assert shot.bounces >= 2 and shot.distance == pytest.approx(50)
    d = s.dummy(10, s.p.y, hp=500)
    d.shield = True
    shot.land(s.world, d)
    assert d.hp == 500 and not d.shield and not s.world.dots


def test_u2_burn_never_spreads_and_refresh_keeps_strongest():
    s = Sim()
    a = s.dummy(9, 4.5, hp=1000)
    b = s.dummy(9, 6.5, hp=1000)
    shot = ball(s, 2)
    shot.bounces = 3
    shot.land(s.world, a)
    shot.bounces = 1
    shot.land(s.world, a)
    before = a.hp
    s.run(3.2)
    assert (before - a.hp, b.hp) == (60, 1000)


def test_bounce_event_marks_u2_slime_ignited():
    s = Sim(start=(6, 4))
    s.p.facing = math.pi
    bounces = []
    s.world.events.subscribe(lambda ev: bounces.append(ev.data) if ev.data.get("what") == "bounce" else None,
                             kinds=("weapon",))
    ball(s, 1).update(s.world, .5)
    ball(s, 2).update(s.world, .5)
    assert [b["ignited"] for b in bounces[:2]] == [False, True]
