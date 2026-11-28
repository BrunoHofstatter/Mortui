import math
import pytest

import balance
from mortui.systems import combat
from tests.test_barricades import Sim as Closet
from tests.test_creatures import Sim


def test_carrier_releases_tier_matched_baby_in_same_closet(monkeypatch):
    sim = Closet(width=2)
    c = sim.inside("carrier_zombie")
    c.set_tier(2, 1.5)
    monkeypatch.setattr(balance, "CREATURE_MAX", 0)  # dropping bypasses even a full spawn budget
    c.die(sim.world, "knife")
    c.die(sim.world, "knife")
    baby, = [b for b in sim.world.creatures if not b.dead]
    assert baby.dropped and baby.position == c.position and baby.barricade == sim.b.id
    assert not baby.shield and baby.tier_hp == 2 and baby.tier_dmg == 1.5
    assert sim.world.spawn_env.cap_count() == 0 and sim.world.spawn_env.alive_count() == 1
    sim.run(5)
    assert baby.barricade is None and baby.planks_broken == 2


def test_three_latches_drain_follow_and_release_for_nearest():
    sim = Sim(start=(14, 4))
    p, w = sim.p, sim.world
    pack = [sim.spawn("hound", p.x + 2 * math.cos(a), p.y + 2 * math.sin(a)) for a in range(5)]
    sim.run(.4)
    assert len(w.latched_hounds) == 3
    waiting = [h for h in pack if h.circle]
    assert len(waiting) == 2 and all(h.landed == 0 for h in waiting)
    assert p.slows["hounds"][0] == .35
    hp = p.hp
    sim.run(.5)
    assert hp - p.hp == pytest.approx(1.5)
    h = next(iter(w.latched_hounds.values()))
    angle = h.angle
    sim.put_player(p.x + .5, p.y)
    sim.step()
    assert math.atan2(h.y - p.y, h.x - p.x) == pytest.approx(angle)
    combat.hit_creature(w, h, combat.CreatureHit(1, "pistol"))
    assert h.id in w.latched_hounds
    combat.hit_creature(w, h, combat.CreatureHit(1, "knife", melee=True))
    assert h.id not in w.latched_hounds and p.slows["hounds"][0] == .30
    closest = min(waiting, key=lambda c: (c.edge_distance(p), c.id))
    sim.step()
    assert not closest.circle
    sim.run(1)
    assert len(w.latched_hounds) == 3 and h.id not in w.latched_hounds


@pytest.mark.parametrize("melee_key", ("knife", "hammer", "saber"))
def test_any_melee_weapon_detaches_latched_hound(melee_key):
    sim = Sim(start=(14, 4))
    p, w = sim.p, sim.world
    h = sim.spawn("hound", p.x + 1.5, p.y)
    sim.run(.4)
    assert h.id in w.latched_hounds
    combat.hit_creature(w, h, combat.CreatureHit(1, melee_key, melee=True))
    assert h.id not in w.latched_hounds and h.state == "walk"
