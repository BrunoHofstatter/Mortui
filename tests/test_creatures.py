"""Slice 5: creatures (doc 03 §4-§5): the stand-in registry, chasing through the flow field, the dodge rule
with MELEE_HIT_LENIENCY, edge-to-edge ranges, knife cancels, separation, body blocking, death fade.
Pure: a real World on small hand-made maps, no pygame."""

import math

import pytest

import balance
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry
from mortui.creatures.standin import StandIn
from mortui.creatures.zombie import Zombie
from mortui.mapdata import MapData
from mortui.systems import combat
from mortui.weapons import base as wb
from mortui.world import physics
from mortui.world.mapstate import MapState
from mortui.world.world import World

STEP = 1 / 60
ROOM = [
    "##############################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "##############################",
]
# A long wall in the middle with gaps at both ends: a zombie behind it must walk round.
WALLED = [
    "##############################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaa##################aaaaa#",
    "#aaaaa##################aaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "##############################",
]


class Sim:
    def __init__(self, rows=None, start=(4, 2), seed=7):
        rows = rows or ROOM
        data = MapData(len(rows[0]), len(rows))
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                data.set(x, y, ch)
        data.add_room("Test Room")
        data.add_object("player_start", *start)
        self.clock = Clocks()
        self.events = EventBus(lambda: self.clock.now)
        self.log = []
        self.events.subscribe(self.log.append)
        self.world = World(MapState(data), seed, self.clock, self.events)
        self.p = self.world.player

    def step(self, n=1):
        for _ in range(n):
            self.clock.run_steps(self.clock.advance(STEP), self.world.update)

    def run(self, seconds):
        self.step(round(seconds / STEP))

    def put_player(self, x, y):
        self.p.x, self.p.y = x, y
        self.p.vx = self.p.vy = self.p.kbx = self.p.kby = 0.0

    def spawn(self, key, x, y):
        return registry.spawn(self.world, key, x, y)

    def creature_events(self, what):
        return [e for e in self.log if e.kind == "creature" and e.data.get("what") == what]


def test_every_creature_key_spawns_zombie_real_others_stand_in():
    s = Sim()
    assert set(balance.ENEMY_KEYS) == set(balance.ENEMIES)
    for i, key in enumerate(balance.ENEMIES):
        c = s.spawn(key, 3 + (i % 8) * 3, 3 + (i // 8) * 3)
        assert isinstance(c, registry.CLASSES.get(key, StandIn))
        assert (key in registry.CLASSES) != isinstance(c, StandIn)
        assert c.max_hp == balance.ENEMIES[key]["hp"]
        assert c.hitbox == balance.ENEMIES[key]["hitbox"] / 2
        assert c.look == key
    s.run(0.5)                                         # all of them chase without errors
    assert not [e for e in s.log if e.kind == "error"]


def test_zombie_walks_round_a_wall_to_the_player():
    s = Sim(WALLED, start=(15, 1))
    s.p.god = True
    z = s.spawn("zombie", 15.5, 7.5)                   # straight below, behind the wall
    reached = None
    for i in range(round(8 / STEP)):
        s.step()
        assert not physics.overlaps(s.world.map.blocks_creature, z.x, z.y, z.hitbox, slack=1e-3)
        if z.edge_distance(s.p) <= balance.ENEMIES["zombie"]["attack_range"]:
            reached = i * STEP
            break
    assert reached is not None, f"zombie stuck at {z.x:.2f},{z.y:.2f} ({z.steer})"
    path_tiles = 10 + 7                                # down the side gap and back along the top, roughly
    assert reached < path_tiles / z.speed * 2


def test_windup_starts_in_range_edge_to_edge_and_the_hit_lands():
    s = Sim()
    s.put_player(10.5, 4.5)
    rng = balance.ENEMIES["zombie"]["attack_range"]
    z = s.spawn("zombie", 10.5 + 0.6 + 0.8 + rng - 0.05, 4.5)   # just inside range, edge to edge
    s.world.ai_on = True
    s.step()
    assert z.state == "windup"
    s.run(balance.ENEMIES["zombie"]["windup"] + 2 * STEP)
    assert z.landed == 1
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["zombie"]["damage"])


def test_stepping_back_during_the_windup_dodges():
    s = Sim()
    s.put_player(10.5, 4.5)
    z = s.spawn("zombie", 10.5 + 2.4, 4.5)             # edge 1.0 < 1.3: starts a wind-up
    s.step()
    assert z.state == "windup"
    s.put_player(10.5 - 2.0, 4.5)                      # edge now 3.0 > 1.3 + 0.3
    s.run(balance.ENEMIES["zombie"]["windup"])
    assert z.missed == 1 and z.landed == 0
    assert s.p.hp == balance.PLAYER_MAX_HP
    assert "dodged" in s.creature_events("attack")[-1].text


def test_leniency_still_hits_just_outside_attack_range():
    s = Sim()
    s.put_player(10.5, 4.5)
    z = s.spawn("zombie", 10.5 + 2.4, 4.5)
    s.step()
    assert z.state == "windup"
    rng = balance.ENEMIES["zombie"]["attack_range"]
    edge = rng + balance.MELEE_HIT_LENIENCY - 0.05     # out of range, inside range + leniency
    s.put_player(z.x - z.hitbox - s.p.hitbox - edge, 4.5)
    s.run(balance.ENEMIES["zombie"]["windup"])
    assert z.landed == 1


def test_knife_hit_cancels_the_windup():
    s = Sim()
    s.put_player(10.5, 4.5)
    z = s.spawn("zombie", 10.5 + 2.4, 4.5)
    s.step()
    assert z.state == "windup"
    combat.hit_creature(s.world, z, combat.CreatureHit(15, "knife", melee=True, interrupts=True, knockback=3.0,
                                                       direction=(1.0, 0.0)))
    assert z.state == "walk" and z.windup_start is None
    assert s.creature_events("interrupt")
    s.step()                                           # the same push must not start a new wind-up at once
    assert z.state != "windup" and z.attacks == 1


def test_notarget_and_ai_off_never_attack():
    s = Sim()
    s.put_player(10.5, 4.5)
    z = s.spawn("zombie", 12.5, 4.5)
    s.p.notarget = True
    s.run(1.0)
    assert z.attacks == 0
    s.p.notarget = False
    registry.set_ai(s.world, False)
    x, y = z.x, z.y
    s.run(1.0)
    assert z.attacks == 0 and (z.x, z.y) == (x, y)


def test_separation_spreads_a_stack():
    s = Sim()
    s.p.notarget = True
    a = s.spawn("zombie", 15.5, 4.5)
    b = s.spawn("zombie", 15.5, 4.5)
    s.run(1.0)
    assert math.hypot(a.x - b.x, a.y - b.y) > (a.hitbox + b.hitbox) * 0.8


def test_player_cannot_walk_through_a_zombie():
    s = Sim()
    registry.set_ai(s.world, False)
    s.put_player(6.5, 4.5)
    z = s.spawn("zombie", 10.5, 4.5)
    s.p.forced_move = (1.0, 0.0, False)
    for _ in range(round(1.5 / STEP)):
        s.step()
        assert math.hypot(z.x - s.p.x, z.y - s.p.y) >= z.hitbox + s.p.hitbox - 1e-6
    assert s.p.x < z.x


def test_death_fades_then_the_creature_is_removed():
    s = Sim()
    z = s.spawn("zombie", 15.5, 4.5)
    registry.kill(s.world, z)
    assert z.dead and z.state == "dying" and z in s.world.creatures
    s.run(balance.DEATH_FADE_TIME + 2 * STEP)
    assert z not in s.world.creatures


def test_four_pistol_hits_kill_a_zombie_for_50_coins():
    s = Sim()
    registry.set_ai(s.world, False)
    s.put_player(4.5, 4.5)
    z = s.spawn("zombie", 14.5, 4.5)
    s.p.forced_aim = (z.x, z.y)
    s.p.weapons.forced_trigger = "spam"
    s.run(3 * wb.interval("pistol") + 2 * STEP)
    assert z.dead
    assert [e.amount for e in s.world.wallet.ledger if e.reason == "hit"] == [12.5] * 4


def test_same_seed_same_setup_same_positions():
    def run():
        s = Sim(WALLED, start=(15, 1))
        s.p.god = True
        for x in (3.5, 8.5, 15.5, 22.5, 26.5):
            s.spawn("zombie", x, 7.5)
        s.run(3.0)
        return [(round(c.x, 9), round(c.y, 9), c.state) for c in s.world.creatures]

    assert run() == run()


def test_hitscan_finds_creatures_through_the_spatial_hash():
    s = Sim()
    registry.set_ai(s.world, False)
    s.put_player(2.5, 4.5)
    far = s.spawn("zombie", 27.5, 4.5)                 # 25 tiles away, still inside the pistol's range
    s.p.forced_aim = (far.x, far.y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step()
    assert far.hp < far.max_hp


THIN_WALL = [
    "##############################",
    "#aaaaaaaaaaaaa#aaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa#aaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa#aaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa#aaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa#aaaaaaaaaaaaaa#",
    "##############################",
]


def test_no_attack_through_a_wall():
    s = Sim(THIN_WALL, start=(3, 3))
    s.put_player(13.4, 3.5)                            # left of the 1-tile wall at x = 14
    z = s.spawn("zombie", 15.9, 3.5)                   # right of it, edge to edge ~0.7
    assert z.edge_distance(s.p) < balance.ENEMIES["zombie"]["attack_range"]
    s.run(1.0)
    assert z.attacks == 0 and s.p.hp == balance.PLAYER_MAX_HP


def test_ranged_stand_ins_walk_up_and_strike_in_melee(monkeypatch):
    # Both ranged creatures (skeleton, splasher) are built from slice 29 on; hide splasher to keep the stand-in cap tested.
    monkeypatch.delitem(registry.CLASSES, "splasher", raising=False)
    s = Sim()
    s.p.god = True
    s.put_player(3.5, 4.5)
    sk = s.spawn("splasher", 20.5, 4.5)                # 14-tile row range: must still walk up
    s.run(0.3)
    assert sk.attacks == 0 and sk.x < 20.5
    assert sk.reach == balance.STANDIN_MAX_REACH


def test_flow_budget_is_per_frame_not_per_step():
    s = Sim()
    s.world.begin_frame()
    s.world.flow.request(s.world.flow.grid.index(20, 4), s.world.map.revision)   # a fresh job
    for _ in range(4):                                 # 4 steps in one frame (timescale 4)
        s.world.update(STEP)
    assert s.world.perf["flow_nodes"] <= balance.FLOW_NODES_PER_FRAME


def test_a_door_never_closes_on_someone():
    from tests.test_flowfield import _door_map
    from mortui.systems import doors
    state, door = _door_map()
    clock = Clocks()
    world = World(state, 1, clock, EventBus(lambda: clock.now))
    doors.set_open(world, door.id, True)
    x, y = door.center
    world.player.x, world.player.y = x, y
    with pytest.raises(ValueError):
        doors.set_open(world, door.id, False)
    assert state.door_open[door.id]


def test_unsubscribe_a_bound_method():
    class S:
        def __init__(self):
            self.n = 0

        def on(self, ev):
            self.n += 1

    bus = EventBus()
    a = S()
    bus.subscribe(a.on)
    bus.unsubscribe(a.on)                              # a NEW bound method object
    bus.emit("dev", "x")
    assert a.n == 0
