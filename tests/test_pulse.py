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


def test_change_weapon_cancels_charge_and_no_ammo_is_spent():
    sim = Sim()
    gun = equip(sim, 3)
    sim.p.intent.fire = True
    base.press_fire(sim.world, sim.p)
    sim.run(.6)
    base.toggle_melee(sim.world, sim.p)
    sim.p.intent.fire = False
    sim.step()
    assert gun.charge_start is None and gun.mag == 8 and not sim.world.moving_shots


def test_fully_widened_wave_hits_a_small_target_between_samples():
    from mortui.creatures import registry
    sim = Sim()
    gun = equip(sim, 3)
    w = sim.world
    wave = moving.Pulse(w, gun, base.wstats(gun), 1, 0)
    w.map.blocks_shots = lambda x, y: False
    assert wave.update(w, 1)
    wave.recall()
    # At full width the neighboring points are 1.33 tiles apart. A Baby is only 0.85 wide.
    baby = registry.spawn(w, "baby_zombie", sim.p.x + 6, sim.p.y + 2 / 3)
    w.spatial.rebuild([baby])
    wave.update(w, .25)
    assert baby.dead


def test_pulse_charge_info_and_stage_events():
    sim = Sim()
    equip(sim, 3)
    stages = []
    sim.world.events.subscribe(lambda ev: stages.append(ev.data["stage"]) if ev.data.get("what") == "charge_stage" else None,
                               kinds=("weapon",))
    assert base.pulse_charge_info(sim.world, sim.p) is None
    sim.p.intent.fire = True
    base.press_fire(sim.world, sim.p)
    sim.run(.25)
    info = base.pulse_charge_info(sim.world, sim.p)
    assert info is not None and info[1] == 0 and 0.1 < info[2] < 0.5
    sim.run(.35)
    info = base.pulse_charge_info(sim.world, sim.p)
    assert info is not None and info[1] == 1 and stages == [1]
    sim.run(.55)
    info = base.pulse_charge_info(sim.world, sim.p)
    assert info is not None and info[1] == 2 and info[2] == pytest.approx(1.0) and stages == [1, 2]
    sim.p.intent.fire = False
    sim.step()
    assert base.pulse_charge_info(sim.world, sim.p) is None
