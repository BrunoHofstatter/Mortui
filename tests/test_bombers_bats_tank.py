"""Slice 14: Bomb Skeletons (fuse, knife cancel, blast with line of sight, friendly damage, Volatile death blast),
Bats (flying field over `+`, zigzag weave, packs) and the Tank (doc 03 §2, doc 04 §3.3). Pure: no pygame."""

import math

import pytest

import balance
from mortui.creatures import registry
from mortui.creatures.bat import Bat, ZigzagBat, lateral
from mortui.creatures.bomber import BombSkeleton, VolatileBomber
from mortui.creatures.tank import Tank
from mortui.systems import combat, explosions
from mortui.systems import roundplan as rp
from mortui.systems.rounds import Director, Entry
from mortui.world import flowfield
from tests.test_creatures import STEP, Sim
from tests.test_rounds import FakeEnv

WIDE = [
    "########################################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "########################################",
]
# A full-height `+` row (a long low table) splits the room, with a gap far south: Bats fly straight over it,
# a Zombie must walk round. A wall pillar block shows Bats stop at `#`.
TABLE = [
    "########################################",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaa+aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#########################################",
]
TABLE = [r[:40] for r in TABLE]


# ---- packs (doc 04 §3.3) -------------------------------------------------------------------------
def test_bat_pack_split():
    assert rp.pack_sizes(20, 10) == [10, 10]
    assert rp.pack_sizes(23, 10) == [8, 8, 7]
    assert rp.pack_sizes(7, 10) == [7]
    assert rp.pack_sizes(0, 10) == []
    assert sum(rp.pack_sizes(35, 10)) == 35 and len(rp.pack_sizes(35, 10)) == 4


def test_packs_go_whole_and_queue_when_more_packs_than_barricades():
    entries = [Entry(i + 1, "bat" if i < 23 else "zombie", 0) for i in range(26)]
    packs, others = rp.make_packs(entries, balance.BAT_KEYS, 10)
    assert [len(p) for p in packs] == [8, 8, 7] and len(others) == 3
    dealt = rp.deal_packs(packs, [(15, 3), (16, 9)])
    assert [b for _p, (b, _d) in dealt] == [15, 16, 15]           # the third pack queues at the closest again
    assert all(len({e.key for e in p}) == 1 for p in packs)


def test_director_puts_each_pack_on_one_barricade_and_bats_come_out_pack_gap_apart():
    env = FakeEnv(bars={15: (7, 10), 16: (24, 10)}, out_after=5.0, life=5.0)
    d = Director("hard")
    d.start_round(env, 8, delay=0.0)
    for _ in range(60):
        env.advance(0.05)
        d.update(env, 0.05)
    deals = [e for e in env.log if e[3].get("what") == "deal"]
    assert deals and "bat packs" in deals[0][2]
    bats = [e for e in d.entries if e.key == "bat" and e.pack is not None]
    by_pack = {}
    for e in bats:
        by_pack.setdefault(e.pack, set()).add(e.barricade)
    assert all(len(bars) == 1 for bars in by_pack.values())       # a pack comes out of one hole
    times = sorted(env.spawned_at[15])
    gaps = [round(b - a, 3) for a, b in zip(times, times[1:])]
    assert gaps and min(gaps) <= balance.BAT_PACK_GAP + 0.05 + 1e-9


# ---- Bomb Skeletons ---------------------------------------------------------------------------------
def test_bomber_fuse_keeps_chasing_and_explodes_after_the_fuse():
    s = Sim(rows=WIDE, start=(5, 5))
    b = registry.spawn(s.world, "bomb_skeleton", 12, 5)
    assert isinstance(b, BombSkeleton)
    hp0 = s.p.hp
    fused_at = None
    for _ in range(240):
        s.step()
        if fused_at is None and b.fuse_start is not None:
            fused_at = s.world.time
            pos = (b.x, b.y)
        if b.dead:
            break
    assert fused_at is not None and b.dead and b.exploded
    assert s.world.time - fused_at == pytest.approx(balance.ENEMIES["bomb_skeleton"]["windup"], abs=2 * STEP)
    assert s.p.hp < hp0                                               # it caught up and the blast hit
    expl = [e for e in s.log if e.kind == "explosion"]
    assert len(expl) == 1 and expl[0].data["style"] == "enemy"


def test_knife_cancels_the_fuse_and_killing_defuses():
    s = Sim(rows=WIDE, start=(5, 5))
    s.p.god = True
    b = registry.spawn(s.world, "bomb_skeleton", 8.5, 5)
    for _ in range(30):
        s.step()
        if b.fuse_start is not None:
            break
    assert b.fuse_start is not None and b.state == "fuse"
    combat.hit_creature(s.world, b, combat.CreatureHit(1, "knife", melee=True, knockback=3.0,
                                                       direction=(1.0, 0.0), interrupts=True))
    assert b.fuse_start is None and b.cancelled == 1
    s.step(3)
    assert not [e for e in s.log if e.kind == "explosion"]
    # a fresh one dies mid-fuse: defused, no blast
    b2 = registry.spawn(s.world, "bomb_skeleton", 5.5, 8.6)
    s.world.ai_on = True
    for _ in range(30):
        s.step()
        if b2.fuse_start is not None:
            break
    assert b2.fuse_start is not None
    combat.hit_creature(s.world, b2, combat.CreatureHit(b2.hp, "pistol"))
    s.step(30)
    assert not [e for e in s.log if e.kind == "explosion"]
    assert [e for e in s.log if e.kind == "creature" and e.data.get("what") == "defused"]


def test_volatile_explodes_when_killed_but_not_by_dev_kills():
    s = Sim(rows=WIDE, start=(5, 5))
    s.world.ai_on = False
    v = registry.spawn(s.world, "volatile_bomber", 20, 5)
    assert isinstance(v, VolatileBomber)
    registry.kill(s.world, v)
    assert not [e for e in s.log if e.kind == "explosion"]
    v2 = registry.spawn(s.world, "volatile_bomber", 20, 8)
    combat.hit_creature(s.world, v2, combat.CreatureHit(v2.hp, "pistol"))
    assert len([e for e in s.log if e.kind == "explosion"]) == 1


def test_blast_damages_nearby_creatures_without_coins_and_needs_line_of_sight():
    s = Sim(rows=WIDE, start=(30, 9))
    s.world.ai_on = False
    z = registry.spawn(s.world, "zombie", 11.5, 5)
    far = registry.spawn(s.world, "zombie", 20, 5)
    coins = s.world.wallet.coins
    s.world.spatial.rebuild([c for c in s.world.creatures if not c.dead])
    out = explosions.explode(s.world, 10, 5, balance.BOMB_RADIUS, "test", creature_damage=25,
                             creature_knockback=1.5, pays=False)
    assert out["creatures"] == [z.id] and z.hp == z.max_hp - 25 and far.hp == far.max_hp
    assert s.world.wallet.coins == coins and (z.kbx > 0)
    # behind a wall: no hit
    rows = [r[:12] + "#" + r[13:] for r in WIDE]
    s2 = Sim(rows=rows, start=(30, 9))
    s2.world.ai_on = False
    z2 = registry.spawn(s2.world, "zombie", 14.0, 5)
    s2.world.spatial.rebuild([c for c in s2.world.creatures if not c.dead])
    assert not explosions.sees(s2.world, 11.0, 5, z2.x, z2.y, z2.hitbox)
    out = explosions.explode(s2.world, 11.0, 5, balance.BOMB_RADIUS, "test", creature_damage=25)
    assert out["creatures"] == []


def test_blast_never_reaches_into_a_closet_and_shield_absorbs_it():
    s = Sim(rows=WIDE, start=(30, 9))
    s.world.ai_on = False
    z = registry.spawn(s.world, "zombie", 11, 5, shield=True)
    s.world.spatial.rebuild([c for c in s.world.creatures if not c.dead])
    explosions.explode(s.world, 10, 5, balance.BOMB_RADIUS, "test", creature_damage=25)
    assert z.hp == z.max_hp and not z.shield
    z.in_closet = True
    assert combat.hit_creature(s.world, z, combat.CreatureHit(25, "bomb", pays=False)) is None


# ---- Bats -------------------------------------------------------------------------------------------
def test_flying_grid_walks_over_low_obstacles_but_not_walls():
    s = Sim(rows=TABLE, start=(30, 4))
    m = s.world.map
    assert m.blocks_creature(16, 4) and not m.blocks_flyer(16, 4)
    assert m.blocks_flyer(0, 4)
    grid = s.world.flow_fly.grid
    assert grid.is_walkable(16, 4) and not s.world.flow.grid.is_walkable(16, 4)


def test_bat_flies_straight_over_the_table_while_a_zombie_walks_round():
    s = Sim(rows=TABLE, start=(30, 4))
    s.p.god = True
    bat = registry.spawn(s.world, "bat", 6, 4)
    zom = registry.spawn(s.world, "zombie", 6, 6)
    assert isinstance(bat, Bat) and bat.flies
    s.run(0.3)
    assert s.world.flow_fly.field is not None
    s.run(2.0)
    assert bat.x > 17                                  # crossed the + row near y=4
    assert zom.x < 16 or zom.y > 8.5                   # the zombie had to go south round the table


def test_flying_field_only_runs_while_bats_are_alive():
    s = Sim(rows=TABLE, start=(30, 4))
    s.run(0.5)
    assert s.world.flow_fly.builds == 0
    bat = registry.spawn(s.world, "bat", 6, 4)
    s.run(0.5)
    assert s.world.flow_fly.builds >= 1
    registry.kill(s.world, bat)
    built = s.world.flow_fly.builds
    s.put_player(20, 9)
    s.run(1.0)
    assert s.world.flow_fly.builds == built


def test_zigzag_keeps_its_forward_speed_and_weaves():
    assert lateral(0.0, 0.0, 8.4) > 0
    s = Sim(rows=WIDE, start=(36, 5))
    s.p.god = True
    z = registry.spawn(s.world, "zigzag_bat", 4, 5.5)
    assert isinstance(z, ZigzagBat)
    ys = []
    for _ in range(90):
        s.step()
        ys.append(z.y)
    assert max(ys) - min(ys) > 0.8                     # it weaved side to side
    fwd = z.vx                                         # flying east
    assert fwd == pytest.approx(z.speed, rel=0.15)


# ---- Tank --------------------------------------------------------------------------------------------
def test_tank_resists_knockback_and_uses_its_armor_pierce():
    s = Sim()
    s.world.ai_on = False
    t = registry.spawn(s.world, "tank", 20, 4)
    z = registry.spawn(s.world, "zombie", 20, 7)
    assert isinstance(t, Tank)
    for c in (t, z):
        combat.hit_creature(s.world, c, combat.CreatureHit(1, "knife", melee=True, knockback=3.0, direction=(1, 0)))
    assert t.kbx == pytest.approx(z.kbx * (1 - balance.ENEMIES["tank"]["kb_resist"]))
    assert t._melee_hit(t.stats).pierce == balance.ENEMIES["tank"]["armor_pierce"] and balance.ENEMIES["tank"]["plank_time"] < 1.0
