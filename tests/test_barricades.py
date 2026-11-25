"""Slice 6: barricades (doc 00 §4, doc 02 §4, doc 03 §5): plank choice order, opening rules per creature size,
the one-way exit, guns vs melee through the plank row, closet slots, hold-E repair (wind-up, interval, coins,
blocked while occupied, keeps progress). Pure: a real World on small hand-made maps, no pygame."""

import math

import pytest

import balance
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry
from mortui.mapdata import MapData
from mortui.systems import barricades as bar
from mortui.systems import combat
from mortui.weapons import hitscan, melee
from mortui.world.mapstate import PLANK, MapState
from mortui.world.world import World

STEP = 1 / 60
FULL = None  # set per test from balance (2)

# Rows 0-1: the closet (outside the room in the file), row 2: the wall with the plank row, then the room.
ROWS = [
    "..............",
    "..............",
    "##############",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "#aaaaaaaaaaaa#",
    "##############",
]


class Sim:
    def __init__(self, width=3, x=4, start=(6, 7)):
        data = MapData(len(ROWS[0]), len(ROWS))
        for y, row in enumerate(ROWS):
            for xx, ch in enumerate(row):
                data.set(xx, y, ch)
        data.add_room("Test Room")
        data.add_object("player_start", *start)
        self.obj = data.add_object("barricade", x, 0, 0, {"width": width})   # facing down, into the room
        self.clock = Clocks()
        self.events = EventBus(lambda: self.clock.now)
        self.log = []
        self.events.subscribe(self.log.append)
        self.world = World(MapState(data), 7, self.clock, self.events)
        self.p = self.world.player
        self.p.god = True
        self.b = self.world.barricades[self.obj.id]

    def step(self, n=1):
        for _ in range(n):
            self.clock.run_steps(self.clock.advance(STEP), self.world.update)

    def run(self, seconds):
        self.step(round(seconds / STEP))

    def put_player(self, x, y):
        self.p.x, self.p.y = x, y
        self.p.vx = self.p.vy = self.p.kbx = self.p.kby = 0.0

    def inside(self, key="zombie"):
        return bar.spawn_in_closet(self.world, key, self.b.id)

    def planks(self):
        return self.b.planks(self.world.map)

    def events_of(self, what):
        return [e for e in self.log if e.kind == "barricade" and e.data.get("what") == what]


# ---- pure choice rules ---------------------------------------------------------------------------
def test_windows_per_width():
    assert bar.windows(2, 2) == [(0, 1)]
    assert bar.windows(3, 2) == [(0, 1), (1, 2)]
    assert bar.windows(4, 2) == [(0, 1), (2, 3)]          # halves: two creatures side by side
    assert bar.windows(3, 1) == [(0,), (1,), (2,)]
    assert bar.windows(4, 1) == [(0,), (1,), (2,), (3,)]


def test_choose_window_closest_tile_first():
    full = balance.BARRICADE_PLANKS_PER_TILE
    assert bar.choose_window([full] * 3, 2, player_along=0.2) == (0, 1)
    assert bar.choose_window([full] * 3, 2, player_along=2.8) == (1, 2)
    assert bar.choose_window([full] * 3, 1, player_along=1.5) == (1,)


def test_choose_window_open_opening_wins():
    full = balance.BARRICADE_PLANKS_PER_TILE
    # tiles 2+3 already open: used at once even though the player is at tile 1
    assert bar.choose_window([full, 0, 0], 2, player_along=0.2) == (1, 2)
    assert bar.choose_window([full, 0, full], 1, player_along=0.2) == (1,)


def test_choose_window_fastest_opening_with_the_first_tile():
    full = balance.BARRICADE_PLANKS_PER_TILE
    # closest tile is tile 2 (index 1); of the openings holding it, (1, 2) has fewer planks left
    assert bar.choose_window([full, full, 1], 2, player_along=1.5) == (1, 2)
    assert bar.choose_window([1, full, full], 2, player_along=1.5) == (0, 1)


def test_choose_window_avoids_taken_tiles():
    full = balance.BARRICADE_PLANKS_PER_TILE
    assert bar.choose_window([full] * 4, 2, player_along=1.0, taken={0, 1}) == (2, 3)
    # nothing free: share
    assert bar.choose_window([full] * 2, 2, player_along=1.0, taken={0, 1}) == (0, 1)


def test_next_slot_finishes_a_started_tile_first():
    full = balance.BARRICADE_PLANKS_PER_TILE
    assert bar.next_slot([full, full - 1], (0, 1), player_along=0.0) == 1
    assert bar.next_slot([full, full], (0, 1), player_along=1.9) == 1
    assert bar.next_slot([0, full], (0, 1), player_along=0.0) == 1
    assert bar.next_slot([0, 0], (0, 1), player_along=0.0) is None
    assert bar.next_slot([full, full], (0, 1), player_along=0.0, busy={0}) == 1


def test_repair_slot_most_broken_first():
    full = balance.BARRICADE_PLANKS_PER_TILE
    assert bar.repair_slot([full, 0, full - 1], player_along=0.0) == 1
    assert bar.repair_slot([0, full, 0], player_along=2.9) == 2
    assert bar.repair_slot([full, full], player_along=0.0) is None


# ---- map state -----------------------------------------------------------------------------------
def test_map_state_planks_and_exit_blocker():
    s = Sim()
    st = s.world.map
    tiles = s.b.tiles
    assert all(st.kind(tx, ty) == PLANK for tx, ty in tiles)
    assert s.planks() == [balance.BARRICADE_PLANKS_PER_TILE] * 3
    tx, ty = tiles[0]
    st.set_planks(tx, ty, 0)
    assert st.kind(tx, ty) == PLANK and st.blocks_player(tx, ty) and st.blocks_shots(tx, ty)
    assert st.blocks_creature(tx, ty)                       # outside creatures: still a wall
    assert not st.exit_blocker(s.b.id)(tx, ty)             # its own creature inside: the way out
    assert st.exit_blocker(s.b.id + 1000)(tx, ty)          # anybody else: no
    assert st.exit_blocker(s.b.id)(*tiles[1])              # a tile with planks left: no
    rev = st.revision
    st.set_planks(*tiles[1], 1)
    assert st.revision == rev                               # plank changes never rebuild flow fields


# ---- creatures inside ----------------------------------------------------------------------------
def test_zombie_breaks_exactly_four_planks_and_steps_out():
    s = Sim()
    z = s.inside("zombie")
    assert z.in_closet and z.barricade == s.b.id
    s.run(4 * balance.ENEMIES["zombie"]["plank_time"] + 0.6)    # + walking onto its spot
    assert sum(s.planks()) == 3 * balance.BARRICADE_PLANKS_PER_TILE - 4
    s.run(2.0)
    assert z.barricade is None and not z.in_closet
    assert len(s.events_of("plank_break")) == 4
    assert len(s.events_of("exit")) == 1
    assert z.id not in s.b.occupants
    left = s.planks()
    assert left.count(0) == 2 and left.count(balance.BARRICADE_PLANKS_PER_TILE) == 1


def test_plank_time_per_plank():
    s = Sim()
    s.inside("zombie")
    pt = balance.ENEMIES["zombie"]["plank_time"]
    breaks = []
    for _ in range(round((2 * pt + 0.3) / STEP)):
        s.step()
        if len(s.events_of("plank_break")) > len(breaks):
            breaks.append(s.clock.now)
    assert len(breaks) == 2
    assert breaks[1] - breaks[0] == pytest.approx(pt, abs=STEP + 1e-9)


def test_one_way_exit_never_back_in():
    s = Sim()
    z = s.inside("zombie")
    s.run(8.0)
    assert z.barricade is None
    # shove it hard back toward the opening: plank tiles are walls for creatures outside
    for _ in range(120):
        z.kbx, z.kby = 0.0, -20.0
        s.step()
    assert z.barricade is None
    assert s.b.outer(z.x, z.y) >= z.hitbox - 1e-6


def test_small_creature_needs_one_tile():
    s = Sim()
    bat = s.inside("bat")
    s.run(2 * balance.ENEMIES["bat"]["plank_time"] + 1.5)
    assert bat.barricade is None
    assert len(s.events_of("plank_break")) == balance.BARRICADE_PLANKS_PER_TILE


def test_four_wide_two_side_by_side():
    s = Sim(width=4, x=3)
    a = s.inside("zombie")
    b2 = s.inside("zombie")
    s.step(2)
    assert set(a.window) | set(b2.window) == {0, 1, 2, 3}
    s.run(2 * balance.ENEMIES["zombie"]["plank_time"] + 0.6)
    assert s.planks() == [1, 1, 1, 1] or sorted(s.planks()) == [0, 1, 1, 2] or sum(s.planks()) == 4
    assert sum(s.planks()) == 4                             # both halves at the same time: 2 + 2 planks
    s.run(2 * balance.ENEMIES["zombie"]["plank_time"])
    assert sum(s.planks()) == 0


def test_closet_slots():
    s = Sim(width=2, x=5)
    s.inside("zombie")
    with pytest.raises(ValueError, match="full"):
        s.inside("bat")
    s2 = Sim(width=2, x=5)
    s2.inside("bat")
    s2.inside("hound")
    assert bar.free_slots(s2.world, s2.b) == 0
    with pytest.raises(ValueError, match="full"):
        s2.inside("bat")


def test_spawn_on_closet_tile_goes_inside():
    s = Sim()
    tx, ty = s.b.closet[0]
    c = registry.spawn(s.world, "zombie", tx + 0.9, ty + 1.0)
    assert c.barricade == s.b.id and c.id in s.b.occupants


def test_killall_leaves_closets_unless_asked():
    s = Sim()
    s.inside("zombie")
    registry.spawn(s.world, "zombie", 9.0, 7.0)
    assert registry.killall(s.world) == 1
    assert len(s.b.occupants) == 1
    assert registry.killall(s.world, closets=True) == 1
    assert s.b.occupants == []


def test_death_inside_frees_the_slot():
    s = Sim()
    z = s.inside("zombie")
    s.run(0.5)
    registry.kill(s.world, z)
    assert s.b.occupants == [] and s.b.breaking == {}


# ---- guns vs melee -------------------------------------------------------------------------------
def test_pistol_cant_hit_inside_knife_can():
    s = Sim()
    z = s.inside("zombie")
    s.run(0.3)                                             # at the planks
    assert z.in_closet
    s.put_player(z.x, 3.0 + s.p.hitbox + 0.01)             # on the front tile, right below it
    gun = combat.CreatureHit(25, "pistol")
    knife = combat.CreatureHit(15, "knife", melee=True)
    assert not combat.can_hit(z, gun)
    assert combat.can_hit(z, knife)
    angle = math.atan2(z.y - s.p.y, z.x - s.p.x)
    ray = hitscan.trace(s.world.map.blocks_shots, [z], s.p.x, s.p.y, angle, 30.0)
    assert ray["hits"] == [] and ray["stop"] == "wall"
    assert ray["length"] <= s.p.y - 3.0 + 1e-6               # stopped at the plank row
    stats = balance.WEAPONS["knife"]
    hit = melee.targets(s.world.map.blocks_melee, [z], s.p.x, s.p.y, angle, stats["arc"], stats["reach"],
                        s.p.hitbox)
    assert hit == [z]


def test_knife_knocks_it_deeper_and_loses_the_plank():
    s = Sim()
    z = s.inside("zombie")
    s.run(0.6)
    assert z.state == "break" and z.break_slot is not None
    before = s.b.outer(z.x, z.y)
    combat.hit_creature(s.world, z, combat.CreatureHit(15, "knife", melee=True, knockback=3.0,
                                                       direction=(0.0, -1.0), interrupts=True))
    assert z.break_slot is None and s.b.breaking == {}
    s.step(10)
    assert s.b.outer(z.x, z.y) < before                       # pushed deeper
    assert sum(s.planks()) == 3 * balance.BARRICADE_PLANKS_PER_TILE


def test_creature_in_open_doorway_attacks_a_blocking_player():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 0, 0])
    z = s.inside("zombie")
    s.put_player(z.x, 3.0 + s.p.hitbox + 0.01)
    s.p.god = True
    s.run(2.5)
    assert any(e.kind == "creature" and e.data.get("what") == "attack" for e in s.log)


# ---- repair --------------------------------------------------------------------------------------
def _front(s):
    return s.b.point(s.b.width / 2, s.p.hitbox + 0.05)


def test_repair_timing_and_coins():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 0, 0])
    s.put_player(*_front(s))
    coins = s.world.wallet.coins
    s.p.forced_use = True
    s.run(balance.BARRICADE_REPAIR_WINDUP + balance.BARRICADE_REPAIR_INTERVAL - 0.05)
    assert sum(s.planks()) == 0                             # first plank lands at windup + interval
    s.run(0.1)
    assert sum(s.planks()) == 1
    s.run(10)
    assert sum(s.planks()) == 6
    assert s.world.wallet.coins == coins + 6 * balance.BARRICADE_REPAIR_COINS
    assert len(s.events_of("repair_done")) == 1 and s.world.repair.bid is None


def test_repair_blocked_while_occupied_and_resumes():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 2, 0])
    s.put_player(*_front(s))
    s.p.forced_use = True
    s.inside("bat")                                         # sits in the closet breaking nothing yet
    s.world.ai_on = False
    s.run(5)
    assert sum(s.planks()) == 2 and s.world.repair.bid is None
    assert any(e.kind == "refusal" for e in s.log)
    registry.killall(s.world, closets=True)
    s.run(balance.BARRICADE_REPAIR_WINDUP + balance.BARRICADE_REPAIR_INTERVAL + 0.05)
    assert sum(s.planks()) == 3


def test_creature_spawning_mid_repair_blocks_it_and_planks_stay():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 0, 0])
    s.put_player(*_front(s))
    s.p.forced_use = True
    s.world.ai_on = False
    s.run(balance.BARRICADE_REPAIR_WINDUP + 2 * balance.BARRICADE_REPAIR_INTERVAL + 0.05)
    assert sum(s.planks()) == 2
    s.inside("bat")
    s.run(3)
    assert sum(s.planks()) == 2 and s.world.repair.state == "blocked"
    assert len(s.events_of("repair_blocked")) == 1
    registry.killall(s.world, closets=True)
    s.run(balance.BARRICADE_REPAIR_WINDUP + balance.BARRICADE_REPAIR_INTERVAL + 0.05)
    assert sum(s.planks()) == 3


def test_leaving_range_stops_and_keeps_progress():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 0, 0])
    s.put_player(*_front(s))
    s.p.forced_use = True
    s.run(balance.BARRICADE_REPAIR_WINDUP + balance.BARRICADE_REPAIR_INTERVAL + 0.05)
    assert sum(s.planks()) == 1
    s.put_player(10.5, 8.5)                                  # far away
    s.step()
    assert s.world.repair.bid is None
    assert len(s.events_of("repair_stop")) == 1
    s.run(3)
    assert sum(s.planks()) == 1                              # kept, nothing more
    s.put_player(*_front(s))
    s.run(balance.BARRICADE_REPAIR_WINDUP + balance.BARRICADE_REPAIR_INTERVAL + 0.05)
    assert sum(s.planks()) == 2                              # a fresh wind-up, then on from there


def test_releasing_e_stops():
    s = Sim()
    bar.set_planks(s.world, s.b.id, [0, 0, 0])
    s.put_player(*_front(s))
    s.p.forced_use = True
    s.run(1.0)
    s.p.forced_use = False
    s.step()
    assert s.world.repair.bid is None
    s.run(3)
    assert sum(s.planks()) == 0


def test_prompt_texts():
    from mortui.data import texts
    from mortui.systems import interact
    s = Sim()
    s.put_player(*_front(s))
    assert interact.prompt(s.world, s.p) is None                  # nothing to repair
    bar.set_planks(s.world, s.b.id, [1, 2, 2])
    assert interact.prompt(s.world, s.p) == ("repair", "prompt", {})
    s.inside("bat")
    assert interact.prompt(s.world, s.p) == ("cant_repair", "prompt", {})
    for key in ("repair", "cant_repair"):
        assert key in texts.PROMPTS
    assert "cant_repair" in texts.REFUSALS


def test_parse_values():
    full = balance.BARRICADE_PLANKS_PER_TILE
    assert bar.parse_values("break") == [0]
    assert bar.parse_values("full") == [full]
    assert bar.parse_values("2,0,1") == [2, 0, 1]
    with pytest.raises(ValueError):
        bar.parse_values("3")
    with pytest.raises(ValueError):
        bar.parse_values("x")


def test_choose_window_leaves_an_opening_to_a_closer_rival():
    full = balance.BARRICADE_PLANKS_PER_TILE
    # the player is at the right end; the creature on the left must not walk past the one on the right
    assert bar.choose_window([full] * 4, 2, player_along=3.5, me=1.0, rivals=[3.0]) == (0, 1)
    assert bar.choose_window([full] * 4, 2, player_along=3.5, me=3.0, rivals=[1.0]) == (2, 3)
    assert bar.choose_window([full] * 4, 2, player_along=3.5, me=1.0) == (2, 3)
