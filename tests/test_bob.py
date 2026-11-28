"""Slice 36: Bob the Builder? perk & temporary plank wall (doc 09 §3.13, doc 04 §3.1, plan §2.7 & §9 #5).
Pure logic tests (no pygame): placement on hand-made grids, Dial's weighted flow field vs plain spawn field,
creature breaking (1-tile vs 2-tile, widening a 1-tile gap, Tank vs Zombie timings, Bats blocked), shots blocked
both ways, no coins / not repairable, 20 s crumble, 45 s cooldown & reset, and Spider Queen one-hit smash."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.bosses import queen as queen_mod
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import bob, boss, doors, explosions, interact, perks, spawner, status
from mortui.systems import player as player_sys
from mortui.weapons import base as wb
from mortui.weapons import hitscan, projectiles
from mortui.world import flowfield as ff
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
BOB_STATION = 116


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, open_doors=True, coins=20_000, power=True):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events)
    w.flow_budget = 200_000
    w.wallet.coins = float(coins)
    w.power.on = power
    if open_doors:
        for did, obj in w.map.doors.items():
            if obj.type == "door":
                doors.set_open(w, did, True, source="test")
    w.seen = []
    events.subscribe(lambda e: w.seen.append(e), kinds=("bob", "perk", "projectile", "hit", "coins", "boss"))
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def grid_checker(rows: list[str], blocked: str = "#O+"):
    h, w = len(rows), len(rows[0])

    def hard(tx: int, ty: int) -> bool:
        return not (0 <= tx < w and 0 <= ty < h) or rows[ty][tx] in blocked

    return hard


# ==================================================================================================
# 1. Pure placement on hand-made grids
# ==================================================================================================
def test_snap_orientation_horizontal_and_vertical():
    # Aiming east (0 deg) or west (180 deg) -> vertical wall (axis 0, 1)
    center, axis, normal = bob.snap_line(10.5, 10.5, 0.0, length=9, distance=2)
    assert center == (12, 10) and axis == (0, 1) and normal == (1, 0)
    center_w, axis_w, normal_w = bob.snap_line(10.5, 10.5, math.pi, length=9, distance=2)
    assert center_w == (8, 10) and axis_w == (0, 1) and normal_w == (-1, 0)
    # Aiming south (90 deg) or north (-90 deg) -> horizontal wall (axis 1, 0)
    center_s, axis_s, normal_s = bob.snap_line(10.5, 10.5, math.pi / 2, length=9, distance=2)
    assert center_s == (10, 12) and axis_s == (1, 0) and normal_s == (0, 1)
    center_n, axis_n, normal_n = bob.snap_line(10.5, 10.5, -math.pi / 2, length=9, distance=2)
    assert center_n == (10, 8) and axis_n == (1, 0) and normal_n == (0, -1)


def test_placement_stops_at_walls_and_never_jumps_through():
    # 5-wide doorway flanked by walls, with open space BEYOND the walls that must NEVER be jumped into.
    rows = [
        "...........",
        "....#......",
        "....#......",
        "...........",  # y=3..7 open doorway (5 tiles) at x=4
        "...........",
        "...........",
        "...........",
        "...........",
        "....#......",
        "....#......",
        "...........",
    ]
    plan = bob.plan_placement(grid_checker(rows), lambda x, y: False, 2.5, 5.5, 0.0, length=9, distance=2)
    assert plan["built"] == [(4, y) for y in range(3, 8)]
    assert (4, 2) in plan["stops"] and (4, 8) in plan["stops"]
    assert (4, 1) not in plan["built"] and (4, 9) not in plan["built"]


def test_placement_leaves_gaps_for_creatures_and_continues_outward():
    rows = ["#" * 11] + ["#" + "." * 9 + "#" for _ in range(9)] + ["#" * 11]
    # Creature occupies center (5, 5) and (5, 3); rest of the 9-wide corridor must still build.
    gaps_set = {(5, 5), (5, 3)}
    plan = bob.plan_placement(grid_checker(rows), lambda x, y: (x, y) in gaps_set, 3.5, 5.5, 0.0, length=9, distance=2)
    assert len(plan["tiles"]) == 9
    assert plan["gaps"] == [(5, 3), (5, 5)]
    assert len(plan["built"]) == 7


def test_placement_hard_blocked_at_center_builds_nothing():
    rows = ["#####", "#...#", "#####"]
    # Player at (2.5, 1.5) aiming south -> center (2, 3) is out of bounds / wall
    plan = bob.plan_placement(grid_checker(rows), lambda x, y: False, 2.5, 1.5, math.pi / 2, length=9, distance=2)
    assert plan["built"] == [] and plan["tiles"] == []


def test_placement_blocks_stations_machines_chests_and_allows_open_doorway(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "bob_the_builder")
    # Forbidden tiles include perk stations, armor stations, machines and chests.
    forbid = w.bob.forbidden(w)
    for sid, obj in w.perk_stations.items():
        for t in obj.tiles():
            assert t in forbid
    for cid, obj in w.chests.items():
        for t in obj.tiles():
            assert t in forbid
    # Open doorway #11 (Reception <-> Trophy at x=239, y=159..163, 5 wide) IS allowed.
    player_sys.teleport(w, p, 241.5, 161.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    assert w.bob.wall is not None
    assert w.bob.wall.built_count() == 5
    for tx, ty in w.bob.wall.tiles:
        assert tx == 239 and w.map.kind(tx, ty) == ms.BOB_WALL
    # Crumbling restores DOOR_OPEN cleanly.
    bob.crumble(w, reason="test")
    for ty in range(159, 164):
        assert w.map.kind(239, ty) == ms.DOOR_OPEN


def test_zero_tile_placement_keeps_cooldown(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "bob_the_builder")
    # Stand right east of the closed Ballroom gate at x=252, y=108 aiming straight west into it.
    player_sys.teleport(w, p, 254.0, 108.0)
    p.facing = math.pi
    assert not bob.use(w, p, source="test")
    assert w.bob.wall is None
    assert perks.bob_ready(p, w.time)


# ==================================================================================================
# 2. Dial's weighted flow field & plain spawn field
# ==================================================================================================
def test_dials_weighted_field_detour_vs_break_and_matches_one_shot():
    # Two parallel corridors between left (x=1) and right (x=7):
    # Top path through (4, 1) has a Bob wall tile (extra cost 20 -> total +20).
    # Bottom detour length: around a short barrier (extra ~4 tiles < 20) -> takes detour!
    short_detour = [
        "#########",
        "#.......#",
        "###.#.###",
        "#.......#",
        "#########",
    ]
    grid = ff.Grid.from_rows(short_detour, weighted=True)
    bob_idx = grid.index(4, 1)
    grid.set_extra_cost({bob_idx: 20})
    root = grid.index(7, 1)
    one = ff.bfs(grid, root)
    b = ff.Builder(grid)
    b.request(root, 0)
    while b.running():
        b.step(3)
    assert list(b.field.dist) == list(one)
    assert b.field.weighted
    # From (1, 1), straight through (4, 1) would be 6 + 20 = 26; going down through (3,2) is much shorter!
    assert ff.distance(b.field, grid, 1, 1) < 20
    # No diagonal corner-cut across the Bob wall tile at (4, 1): from (3, 2) must not step diagonally into (4, 1).
    nxt = ff.next_tile(b.field, grid, 3, 2)
    assert nxt != (4, 1)

    # Now make the detour LONGER than +20 tiles: path must go THROUGH the Bob wall at (4, 1)!
    long_detour = ["#" * 18, "#................#"] + ["#" + "#" * 16 + "#"]
    # Single sealed corridor: only way through is the Bob wall at (8, 1)
    grid2 = ff.Grid.from_rows(long_detour, weighted=True)
    grid2.set_extra_cost({grid2.index(8, 1): 20})
    f2 = ff.Builder(grid2).build_now(grid2.index(15, 1), 0)
    assert ff.distance(f2, grid2, 1, 1) == 14 + 20
    assert ff.next_tile(f2, grid2, 7, 1) == (8, 1)


def test_plain_spawn_distance_ignores_bob_wall_cost(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "bob_the_builder")
    player_sys.teleport(w, p, 245.5, 161.5)
    p.facing = math.pi
    steps(w, 5)
    dists_before = dict(spawner.barricade_dists(w))
    assert dists_before
    assert bob.use(w, p, source="test")
    steps(w, 5)
    dists_after = dict(spawner.barricade_dists(w))
    # Weighted ground flow adds +20 west of the corridor wall, while spawn distances stay identical!
    assert w.flow.field.weighted
    assert not w.flow_plain.field.weighted
    assert dists_after == dists_before


# ==================================================================================================
# 3. Solid obstacle: shots blocked both ways, Bats blocked, not repairable, 0 coins
# ==================================================================================================
def test_blocks_shots_both_ways_and_not_repairable(map_data):
    w = make_world(map_data)
    p = w.player
    perks.grant(w, p, "bob_the_builder")
    player_sys.teleport(w, p, 245.5, 161.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    wall = w.bob.wall
    assert wall.built_count() == 9

    # Target Zombie behind the wall: Pistol shot stops at the Bob wall and deals 0 damage.
    z = creatures.spawn(w, "zombie", 240.0, 161.5)
    hp0 = z.hp
    res = hitscan.trace(w.map.blocks_shots, [z], p.x, p.y, math.pi, 30.0)
    assert res["stop"] == "wall" and res["hits"] == []
    assert z.hp == hp0

    # Skeleton behind the wall: cannot shoot through it, and a forced bone stops on the wall.
    sk = creatures.spawn(w, "skeleton", 240.0, 161.5)
    assert not sk.can_reach(w, p)
    shot = projectiles.fire(w, sk, "bone", p.x, p.y)
    steps(w, 30)
    assert shot.dead and shot.end == "wall"
    assert p.hp == p.max_hp

    # Explosion LOS blocked by Bob's wall.
    assert not explosions.sees(w, 240.0, 161.5, p.x, p.y, p.hitbox)

    # Not repairable with E even when damaged.
    wall.planks[4] = 1
    assert interact.target(w, p) is None or interact.target(w, p)[0] != "barricade"


# ==================================================================================================
# 4. Creature breaking: 1-tile vs 2-tile, Bats, Tank vs Zombie, widening 1-tile gap, Boss one-hit
# ==================================================================================================
def test_bat_and_spider_break_one_tile_two_planks_no_coins(map_data):
    w = make_world(map_data)
    p = w.player
    p.god = True
    perks.grant(w, p, "bob_the_builder")
    # Put player inside Alchemy Lab east of the 3-wide tunnel (x=44..57, y=157..159), build 3-wide wall at x=50
    player_sys.teleport(w, p, 52.5, 158.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    wall = w.bob.wall
    assert wall.built_count() == 3 and wall.planks_left() == 6

    bat = creatures.spawn(w, "bat", 47.0, 158.5)
    coins0 = w.wallet.coins
    # Bat is physically blocked by BOB_WALL before breaking.
    assert w.map.blocks_flyer(50, 158)
    # Run ~4.5 s so Bat flies up, breaks 1 tile (2 planks at 1.0 s each) and crosses past x=51.
    steps(w, int(5.0 / DT))
    assert bat.x > 50.8
    assert wall.broken == 2
    assert w.wallet.coins == coins0  # 0 coins paid


def test_zombie_and_tank_break_two_tiles_four_planks_at_plank_time(map_data):
    # Tank (plank_time 0.5 s) breaks 2 tiles (4 planks) in ~2.0 s after reaching the wall.
    w = make_world(map_data)
    p = w.player
    p.god = True
    perks.grant(w, p, "bob_the_builder")
    player_sys.teleport(w, p, 52.5, 158.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    wall = w.bob.wall
    tank = creatures.spawn(w, "tank", 48.2, 158.5)
    # Step player east of the tunnel so the Tank walks well past x=50 after breaking through.
    player_sys.teleport(w, p, 56.0, 158.5)
    steps(w, int(4.5 / DT))
    assert wall.broken >= 4 and tank.x > 51.0

    # Zombie (plank_time 1.2 s) breaks 2 tiles (4 planks) in ~4.8 s after reaching the wall.
    w2 = make_world(map_data)
    p2 = w2.player
    p2.god = True
    perks.grant(w2, p2, "bob_the_builder")
    player_sys.teleport(w2, p2, 52.5, 158.5)
    p2.facing = math.pi
    assert bob.use(w2, p2, source="test")
    wall2 = w2.bob.wall
    z = creatures.spawn(w2, "zombie", 48.5, 158.5)
    player_sys.teleport(w2, p2, 56.0, 158.5)
    steps(w2, int(2.0 / DT))
    assert z.x < 50.0  # hasn't finished all 4 planks yet (needs ~4.8 s)
    steps(w2, int(5.0 / DT))
    assert wall2.broken >= 4 and z.x > 51.0


def test_two_tile_creature_widens_existing_one_tile_gap(map_data):
    w = make_world(map_data)
    p = w.player
    p.god = True
    perks.grant(w, p, "bob_the_builder")
    player_sys.teleport(w, p, 52.5, 158.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    wall = w.bob.wall
    # Pre-break the middle tile (slot 1: x=50, y=158) so only a 1-tile gap exists in the 3-wide tunnel.
    wall.planks[1] = 0
    w.map.clear_bob_tiles([wall.tiles[1]])
    z = creatures.spawn(w, "zombie", 48.5, 158.5)
    player_sys.teleport(w, p, 56.0, 158.5)
    steps(w, int(4.5 / DT))
    # Zombie widened the 1-tile gap by breaking 1 adjacent tile (2 planks) and passed through!
    assert wall.broken >= 2 and z.x > 51.0


def test_stun_cancels_bob_plank_in_progress(map_data):
    w = make_world(map_data)
    p = w.player
    p.god = True
    perks.grant(w, p, "bob_the_builder")
    player_sys.teleport(w, p, 52.5, 158.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    wall = w.bob.wall
    z = creatures.spawn(w, "zombie", 49.0, 158.5)
    steps(w, int(0.8 / DT))
    assert z.state == "break" and z.bob_break_slot is not None
    status.stun(w, z, 1.0, "test")
    assert z.bob_break_slot is None and not wall.breaking


def test_spider_queen_breaks_bob_wall_in_one_hit(map_data):
    w = make_world(map_data)
    p = w.player
    p.god = True
    perks.grant(w, p, "bob_the_builder")
    # Put player and Spider Queen in the Ballroom with a Bob wall between them.
    player_sys.teleport(w, p, 200.5, 110.5)
    p.facing = math.pi
    assert bob.use(w, p, source="test")
    assert w.bob.wall is not None and w.bob.wall.planks_left() == 18
    q = boss.spawn_queen(w, 195.0, 110.5)
    q.state = "walk"
    q.invuln_until = 0.0
    w.flow_big = ff.BigBody(w.map, balance.BOSS_FIELD_CLEARANCE)
    w.boss.state = "fight"
    steps(w, int(3.0 / DT))
    assert w.bob.wall is None
    assert w.bob.boss_smashes == 1
    assert any(e.kind == "bob" and e.data.get("what") == "boss_smash" for e in w.seen)


# ==================================================================================================
# 5. Lifetime (20 s), cooldown (45 s), reset, buying at station #116 & losing perk
# ==================================================================================================
def test_wall_crumbles_at_20s_cooldown_45s_and_reset(map_data):
    w = make_world(map_data)
    p = w.player
    # Buy Bob the Builder? at station #116 for 1,500 coins (all 13/13 perks built!).
    assert len(perks.BUILT) == 13 and "bob_the_builder" in perks.BUILT
    obj = w.perk_stations[BOB_STATION]
    player_sys.teleport(w, p, obj.center[0], obj.center[1] - 1.6)
    w.interact.press_queued = True
    steps(w)
    assert w.panel.open
    w.interact.press_queued = True
    steps(w)
    assert perks.has(p, "bob_the_builder")
    assert w.wallet.coins == 20_000 - 1500
    assert perks.bob_ready(p, w.time)

    # Build a wall in open floor.
    player_sys.teleport(w, p, 245.5, 161.5)
    p.facing = math.pi
    assert bob.use(w, p, source="B")
    assert w.bob.wall is not None
    assert not perks.bob_ready(p, w.time)
    assert perks.bob_cooldown_left(p, w.time) == pytest.approx(balance.BOB_COOLDOWN, abs=0.1)
    assert not bob.use(w, p, source="B")  # on cooldown

    # Still standing at 19.5 s; crumbles cleanly past 20.0 s.
    steps(w, int(19.5 / DT))
    assert w.bob.wall is not None
    steps(w, int(1.0 / DT))
    assert w.bob.wall is None
    assert not w.map.bob_prev  # every tile restored

    # Still cooling down at ~20.5 s; `cooldowns reset` hook makes it ready immediately.
    assert not perks.bob_ready(p, w.time)
    done = [r for r in (h(w) for h in perks.COOLDOWN_HOOKS) if r]
    assert "Bob the Builder?" in done
    assert perks.bob_ready(p, w.time)

    # Losing the perk crumbles any active wall immediately.
    assert bob.use(w, p, source="B")
    assert w.bob.wall is not None
    perks.remove(w, p, "bob_the_builder", source="test")
    assert w.bob.wall is None
    assert not w.map.bob_prev
