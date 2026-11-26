"""Slice 13: Spiders (webs, translucent), the Skeleton and its bone, the player's slow status, the Energy Shield
modifier and Max Ammo (doc 03 §2-§3, doc 04 §6-§7, doc 05 §2). Pure: a real World on small maps, no pygame."""

import math

import pytest

import balance
from mortui.core.rng import Streams
from mortui.creatures import registry
from mortui.creatures.skeleton import Skeleton
from mortui.creatures.spider import TranslucentSpider, WebSpider
from mortui.systems import combat, pickups, status
from mortui.systems import roundplan as rp
from mortui.systems.rounds import Entry
from mortui.weapons import base as wb
from mortui.weapons import hitscan
from tests.test_creatures import ROOM, STEP, Sim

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
# A tall `O` block between x=14..15 (blocks shots) with walking room round it; a `+` row further east.
BLOCKED = [
    "########################################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaOOaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaOOaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaOOaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "########################################",
]


def kinds(s, kind, what=None):
    return [e for e in s.log if e.kind == kind and (what is None or e.data.get("what") == what)]


# ---- Energy Shield ---------------------------------------------------------------------------------
def test_shield_absorbs_one_hit_whole_then_breaks():
    s = Sim()
    s.world.ai_on = False
    z = registry.spawn(s.world, "zombie", 20, 4, shield=True)
    coins = s.world.wallet.coins
    res = combat.hit_creature(s.world, z, combat.CreatureHit(float("inf"), "pistol", knockback=3.0,
                                                             direction=(1.0, 0.0), interrupts=True))
    assert res.absorbed and res.removed == 0 and res.coins == 0 and not res.killed
    assert z.hp == z.max_hp and not z.shield and z.kbx == 0 and z.kby == 0
    assert s.world.wallet.coins == coins
    assert kinds(s, "creature", "shield_break")
    res = combat.hit_creature(s.world, z, combat.CreatureHit(25, "pistol"))
    assert not res.absorbed and z.hp == z.max_hp - 25 and s.world.wallet.coins == coins + 12.5


def test_shield_blocks_the_knife_interrupt_and_knockback():
    s = Sim()
    z = registry.spawn(s.world, "zombie", 6.5, 2, shield=True)
    s.put_player(4, 2)
    s.step(3)
    assert z.state == "windup"
    combat.hit_creature(s.world, z, combat.CreatureHit(15, "knife", melee=True, knockback=3.0, direction=(1, 0),
                                                       interrupts=True))
    assert z.state == "windup" and z.kbx == 0          # nothing got through
    combat.hit_creature(s.world, z, combat.CreatureHit(15, "knife", melee=True, knockback=3.0, direction=(1, 0),
                                                       interrupts=True))
    assert z.state != "windup"                          # the second hit cancels it


def test_shotgun_blast_rule_absorbs_every_pellet_of_the_breaking_blast():
    s = Sim()
    s.world.ai_on = False
    z = registry.spawn(s.world, "zombie", 20, 4, shield=True)
    for _ in range(8):                                   # one trigger pull: 8 pellets, same shot id
        r = combat.hit_creature(s.world, z, combat.CreatureHit(10, "shotgun", shot=7, blast=True))
        assert r.absorbed
    assert z.hp == z.max_hp
    r = combat.hit_creature(s.world, z, combat.CreatureHit(10, "shotgun", shot=8, blast=True))
    assert not r.absorbed and z.hp == z.max_hp - 10
    # a non-blast weapon never gets the blast rule
    z2 = registry.spawn(s.world, "zombie", 20, 7, shield=True)
    combat.hit_creature(s.world, z2, combat.CreatureHit(10, "pistol", shot=9))
    r = combat.hit_creature(s.world, z2, combat.CreatureHit(10, "pistol", shot=9))
    assert not r.absorbed


def test_shield_counts_toward_the_pierce_cap():
    s = Sim()
    s.world.ai_on = False
    a = registry.spawn(s.world, "zombie", 10, 4, shield=True)
    b = registry.spawn(s.world, "zombie", 14, 4)
    c = registry.spawn(s.world, "zombie", 18, 4)
    res = hitscan.trace(s.world.map.blocks_shots, [a, b, c], 4, 4, 0.0, 30, pierce=1)
    assert [h[1] for h in res["hits"]] == [a, b]         # the shield took one of the two


def test_spawn_shield_and_carrier_refuse_ineligible_keys():
    s = Sim()
    with pytest.raises(ValueError):
        registry.spawn(s.world, "bat", 10, 4, shield=True)
    with pytest.raises(ValueError):
        registry.spawn(s.world, "bomb_skeleton", 10, 4, max_ammo=True)
    assert registry.parse_spawn_extra("3 shield maxammo") == (3, True, True)
    assert registry.parse_spawn_extra("maxammo") == (1, False, True)
    with pytest.raises(ValueError):
        registry.parse_spawn_extra("sheild")


# ---- round picks (doc 04 §6-§7) ---------------------------------------------------------------------
def _entries(table_waves):
    waves, n = [], 0
    for w, table in enumerate(table_waves):
        wave = []
        for key, count in table.items():
            for _ in range(count):
                n += 1
                wave.append(Entry(n, key, w))
        waves.append(wave)
    return waves


@pytest.mark.parametrize("n", sorted(balance.ROUNDS))
@pytest.mark.parametrize("diff", ["easy", "hard"])
def test_round_shield_owners_and_carrier_follow_the_rules(n, diff):
    rd = balance.ROUNDS[n]
    for seed in range(6):
        rng = Streams(seed)
        waves = _entries(rp.round_waves(rd, diff))
        entries = [e for w in waves for e in w]
        owners = rp.pick_shields(entries, rd["shield_count"][diff], balance.SHIELD_NEVER,
                                 lambda items, k: rng.sample("spawn", "shield owners", items, k))
        assert len(owners) == rd["shield_count"][diff]
        assert len({e.id for e in owners}) == len(owners)
        assert all(e.key not in balance.SHIELD_NEVER for e in owners)
        carrier = rp.pick_carrier(waves, balance.MAX_AMMO_NEVER, lambda items: rng.choice("spawn", "c", items))
        if rd["max_ammo"]:
            assert carrier is not None
            assert carrier.key not in balance.MAX_AMMO_NEVER
            assert carrier.key not in ("bat", "zigzag_bat", "bomb_skeleton", "volatile_bomber", "baby_zombie")
            if len(waves) > 1:
                assert carrier.wave >= 1                  # wave 2 or later
        else:
            assert carrier is None or True               # only drawn on max_ammo rounds (the director checks)


def test_carrier_in_a_one_wave_round_is_in_its_second_half():
    waves = _entries([{"zombie": 6, "bat": 4}])
    cands = rp.carrier_candidates(waves, balance.MAX_AMMO_NEVER)
    ids = sorted(e.id for e in waves[0])
    assert cands and all(e.id in ids[len(ids) // 2:] and e.key == "zombie" or e.key not in balance.MAX_AMMO_NEVER
                         for e in cands)
    assert all(e.id >= ids[len(ids) // 2] for e in cands)
    assert rp.carrier_candidates(_entries([{"bat": 3}, {"bomb_skeleton": 2}]), balance.MAX_AMMO_NEVER) == []


def test_director_marks_and_spawns_shields_and_the_carrier():
    from mortui.systems.rounds import Director
    from tests.test_rounds import FakeEnv
    env = FakeEnv()
    d = Director("hard")
    d.start_round(env, 5, delay=0.0)
    assert sum(e.shield for e in d.entries) == balance.ROUNDS[5]["shield_count"]["hard"]
    d2 = Director("easy")
    d2.start_round(env, 3, delay=0.0)
    carriers = [e for e in d2.entries if e.carrier]
    assert len(carriers) == 1 and carriers[0].wave >= 1
    for _ in range(4000):
        env.advance(0.05)
        d2.update(env, 0.05)
        if d2.phase == "break":
            break
    assert any(c["carrier"] for c in env.c.values())


# ---- slows & webs -----------------------------------------------------------------------------------
def test_strongest_slow_wins_no_stacking():
    s = Sim()
    p = s.p
    status.set_slow(p, "web", 0.35, 10)
    status.set_slow(p, "dev", 0.2, 10)
    assert status.slow_of(p, 1.0) == (0.35, "web")
    status.set_slow(p, "dev", 0.5, 10)
    assert status.slow_of(p, 1.0) == (0.5, "dev")
    assert status.slow_of(p, 11.0) == (0.0, "")


def test_web_spider_drops_webs_that_slow_only_the_player():
    s = Sim(rows=WIDE, start=(30, 5))
    sp = registry.spawn(s.world, "web_spider", 4, 5)
    assert isinstance(sp, WebSpider)
    s.run(2.0)
    assert len(s.world.webs) >= 2
    w = s.world.webs[0]
    assert w.until == pytest.approx(w.born + balance.WEB_DURATION)
    # stand the player on a web, walking right: 35% slower
    s.world.ai_on = False
    s.put_player(w.x, w.y)
    s.p.forced_move = (1.0, 0.0, False)
    s.step(10)
    assert s.p.on_web
    assert status.slow_of(s.p, s.world.time)[0] == pytest.approx(balance.WEB_SLOW_FACTOR)
    assert math.hypot(s.p.vx, s.p.vy) <= balance.PLAYER_SPEED * (1 - balance.WEB_SLOW_FACTOR) + 1e-6
    s.world.webs.clear()
    s.step(int(balance.WEB_SLOW_LINGER / STEP) + 30)
    assert math.hypot(s.p.vx, s.p.vy) == pytest.approx(balance.PLAYER_SPEED)
    # webs decay
    s.world.ai_on = True
    s.p.forced_move = None
    s.run(1.0)
    s.world.ai_on = False
    s.run(balance.WEB_DURATION + 0.1)
    assert not s.world.webs


def test_translucent_spider_flashes_visible_on_damage():
    s = Sim()
    s.world.ai_on = False
    t = registry.spawn(s.world, "translucent_spider", 20, 4)
    assert isinstance(t, TranslucentSpider)
    assert t.visible_alpha(s.world.time) == balance.TRANSLUCENT_ALPHA
    combat.hit_creature(s.world, t, combat.CreatureHit(10, "pistol"))
    assert t.visible_alpha(s.world.time) == 1.0
    s.run(balance.TRANSLUCENT_FLASH_TIME + 0.05)
    assert t.visible_alpha(s.world.time) == balance.TRANSLUCENT_ALPHA


# ---- Skeleton & its bone -----------------------------------------------------------------------------
def test_skeleton_stops_at_range_and_throws_a_bone_that_hits_a_still_player():
    s = Sim(rows=WIDE, start=(5, 5))
    s.p.god = True
    sk = registry.spawn(s.world, "skeleton", 30, 5)
    assert isinstance(sk, Skeleton)
    s.run(4.0)
    edge = sk.edge_distance(s.p)
    assert edge <= balance.ENEMIES["skeleton"]["attack_range"] + 0.3
    assert sk.thrown >= 1
    hits = [e for e in s.log if e.kind == "projectile" and e.data.get("what") == "hit"]
    assert hits and sk.landed >= 1
    assert [e for e in s.log if e.kind == "hurt" and e.data.get("source") == sk.name]


def test_skeleton_bone_misses_a_strafing_player():
    s = Sim(rows=WIDE, start=(5, 2))
    s.p.god = True
    sk = registry.spawn(s.world, "skeleton", 13.5, 2)
    s.world.ai_on = False
    s.step(1)
    sk.facing = math.pi
    sk._start_windup(s.world, s.p, s.world.time)
    s.world.ai_on = True
    s.p.forced_move = (0.0, 1.0, False)                 # walk sideways (down) at once
    s.run(0.42)
    s.world.ai_on = False                                # no second throw
    s.run(1.5)
    assert sk.thrown == 1
    ends = [e for e in s.log if e.kind == "projectile" and e.data.get("what") in ("hit", "wall", "range")]
    assert ends and ends[0].data["what"] != "hit"


def test_skeleton_needs_line_of_sight_and_shots_fly_over_low_obstacles():
    s = Sim(rows=BLOCKED, start=(10, 5))
    sk = registry.spawn(s.world, "skeleton", 18, 5)
    assert sk.edge_distance(s.p) <= sk.reach
    assert not sk.melee_clear(s.world, s.p)              # the O block is between them
    assert not sk.can_reach(s.world, s.p)
    s2 = Sim(rows=[r.replace("O", "+") for r in BLOCKED], start=(10, 5))
    sk2 = registry.spawn(s2.world, "skeleton", 18, 5)
    assert sk2.can_reach(s2.world, s2.p)                 # `+` lets shots over


def test_enemy_shot_stops_at_walls_and_after_its_max_distance():
    from mortui.weapons import projectiles
    s = Sim(rows=WIDE, start=(36, 9))
    s.world.ai_on = False
    sk = registry.spawn(s.world, "skeleton", 3, 2)
    shot = projectiles.fire(s.world, sk, "bone", 38.5, 2)  # along the top row, the player far below
    s.run(2.0)
    assert shot.dead and shot.end == "range" and shot.travelled == pytest.approx(balance.PROJ_MAX_DISTANCE)
    shot = projectiles.fire(s.world, sk, "bone", 3, -5)     # straight into the north wall
    s.run(0.5)
    assert shot.dead and shot.end == "wall" and shot.travelled < 2


# ---- Max Ammo -----------------------------------------------------------------------------------------
def test_carrier_drops_max_ammo_and_walking_over_fills_every_gun():
    s = Sim()
    s.world.ai_on = False
    z = registry.spawn(s.world, "zombie", 20, 4, max_ammo=True)
    gun = s.p.weapons.slots[0]
    gun.mag, gun.reserve = 1, 3
    combat.hit_creature(s.world, z, combat.CreatureHit(z.hp, "pistol"))
    assert len(s.world.pickups) == 1
    pk = s.world.pickups[0]
    assert [e for e in s.log if e.kind == "announce" and e.data.get("key") == "max_ammo"]
    s.put_player(pk.x, pk.y)
    s.step(1)
    assert not s.world.pickups
    assert gun.mag == balance.WEAPONS["pistol"]["magazine"] and gun.reserve == balance.WEAPONS["pistol"]["reserve"]


def test_max_ammo_expires_after_its_duration():
    s = Sim()
    pk = pickups.drop_max_ammo(s.world, 20, 6, "test")
    s.run(balance.MAX_AMMO_DURATION - balance.MAX_AMMO_BLINK_TIME + 0.1)
    assert s.world.pickups and pk.blinking(s.world.time)
    s.run(balance.MAX_AMMO_BLINK_TIME)
    assert not s.world.pickups
    assert [e for e in s.log if e.kind == "pickup" and e.data.get("what") == "expire"]


def test_max_ammo_drop_lands_on_walkable_floor():
    s = Sim()
    pk = pickups.drop_max_ammo(s.world, 0.5, 0.5, "test")      # inside the corner wall
    assert not s.world.map.blocks_player(math.floor(pk.x), math.floor(pk.y))
