import pytest

from mortui.weapons import base, moving
from tests.test_weapons import Sim


def equip(sim, level):
    slot = base.give_gun(sim.world, sim.p, "pulse_cannon", level=level)
    sim.run(0.6)
    return sim.p.weapons.slots[slot]


@pytest.mark.parametrize("hold,stage,limit,cap", [(0, 0, 8, 6), (.6, 1, 11, 5), (1.1, 2, 14, 4)])
def test_charge_uses_one_round_on_release(hold, stage, limit, cap):
    sim = Sim()
    gun = equip(sim, 2)
    sim.p.intent.fire = bool(hold)
    base.press_fire(sim.world, sim.p)
    sim.run(hold)
    assert gun.mag == 8
    sim.p.intent.fire = False
    sim.step()
    wave, = sim.world.moving_shots
    assert (wave.stage, wave.limit, wave.cap, gun.mag) == (stage, limit, cap, 7)


def test_swept_points_cut_individually_and_never_return():
    sim = Sim()
    gun = equip(sim, 3)
    wave = moving.Pulse(sim.world, gun, base.wstats(gun), 1, 0)
    sim.world.map.blocks_shots = lambda x, y: x == 7 and y >= 5
    assert wave.update(sim.world, .5)
    mask = [p is None for p in wave.points]
    assert any(mask) and not all(mask)
    width = wave.width
    wave.recall()
    assert wave.update(sim.world, .2)
    assert [p is None for p in wave.points] == mask and wave.width == width
    assert not wave.update(sim.world, 1)
    assert wave.distance == 0


def test_wait_and_recall_hits_twice_for_half_damage():
    sim = Sim()
    gun = equip(sim, 3)
    d = sim.dummy(sim.p.x + 4, sim.p.y, hp=1000, pinned=True)
    base.press_fire(sim.world, sim.p)
    sim.run(.65)
    wave, = sim.world.moving_shots
    assert wave.wait_until and d.hp == 880
    base.press_alt(sim.world, sim.p)
    sim.run(.6)
    assert d.hp == 820 and not sim.world.moving_shots and gun.mag == 7


def test_shield_spends_one_of_six_hits_and_stops_wave():
    sim = Sim()
    equip(sim, 0)
    group = [sim.dummy(sim.p.x + 2 + i * .7, sim.p.y, hp=200, pinned=True) for i in range(7)]
    group[0].shield = True
    base.press_fire(sim.world, sim.p)
    sim.run(.6)
    assert [c.hp for c in group] == [200, 140, 140, 140, 140, 140, 200]
    assert not group[0].shield and not sim.world.moving_shots
