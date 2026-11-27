"""Slice 27: the unique upgrades of the Shotgun, Sniper, Rifle and Rainbow Rifle (doc 05 §6.3-§6.5). The pure rules (crit
zone, lone-target bonus, glancing count, trail schedule, trail touch) and the guns in a real World: Shotgun U2 10 pellets /
U3 glancing stun, Sniper U2 pierce 3 / U3 headshot, Rifle U2 faster fire / U3 lone target, Rainbow U2 slow trail / U3
speed trail. Pure logic (no pygame)."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import dummy
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import machines, status
from mortui.systems import player as player_sys
from mortui.weapons import base as wb
from mortui.weapons import uniques, upgrades
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
PX, PY = 262.0, 98.0                          # the Music Room lane spot (as tests/test_upgrades.py)


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events)
    w.flow_budget = 100_000
    w.ai_on = False
    w.seen = []
    events.subscribe(lambda e: w.seen.append(e), kinds=("status", "weapon", "hit"))
    player_sys.teleport(w, w.player, PX, PY)
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def aim(w, x, y):
    player_sys.set_intent(w.player, player_sys.Intent(aim=(x, y)))


def gun(w, key, level):
    wb.give_gun(w, w.player, key, slot=1, level=level)
    steps(w, 20)                                  # the switch time


def click(w, n_steps=2):
    wb.press_fire(w, w.player)
    steps(w, n_steps)


def events(w, kind, what=None):
    return [e for e in w.seen if e.kind == kind and (what is None or e.data.get("what") == what)]


class Fake:
    def __init__(self, x, y, dead=False, in_closet=False, hitbox=0.8):
        self.x, self.y, self.dead, self.in_closet, self.hitbox = x, y, dead, in_closet, hitbox


# ---- pure rules ------------------------------------------------------------------------------------------
def test_crit_zone_is_35_percent_of_the_radius():
    r = 0.8
    assert uniques.ray_offset(0, 0, 0.0, 5.0, 0.2) == pytest.approx(0.2)
    assert uniques.ray_offset(0, 0, math.pi / 2, 0.3, 5.0) == pytest.approx(0.3)
    assert uniques.is_crit(0.0, r)
    assert uniques.is_crit(balance.SNIPER_CRIT_ZONE * r, r)              # on the edge of the zone
    assert not uniques.is_crit(balance.SNIPER_CRIT_ZONE * r + 0.01, r)


@pytest.mark.parametrize("n, mult", [(0, 1.45), (1, 1.30), (2, 1.15), (3, 1.0), (7, 1.0)])
def test_lone_target_bonus(n, mult):
    assert uniques.lone_mult(n) == pytest.approx(mult)


def test_lone_neighbors_skip_the_dead_closets_and_far_ones():
    t = Fake(10, 10)
    others = [t, Fake(12.9, 10), Fake(10, 13.0), Fake(13.1, 10), Fake(11, 10, dead=True), Fake(9, 10, in_closet=True)]
    assert uniques.lone_neighbors(others, t) == 2                       # 2.9 and 3.0 tiles count; 3.1 doesn't


def test_glancing_rule():
    landed = [{"target": 1, "killed": False}, {"target": 2, "killed": False}, {"target": 2, "killed": False},
              {"target": 3, "killed": False}] * 1 + [{"target": 3, "killed": False}, {"target": 3, "killed": False},
                                                     {"target": 4, "killed": True},
                                                     {"target": 5, "absorbed": True}, {"target": 5, "absorbed": True}]
    assert uniques.glancing(landed) == {1: 1, 2: 2}                     # 3: 3 pellets; 4: killed; 5: shield took it


def test_trail_schedule_every_4th_slow_speed_offset_2():
    u2 = {"uniques": ("slow_trail",)}
    u3 = {"uniques": ("slow_trail", "speed_trail")}
    assert [uniques.trail_kind(n, u2) for n in range(1, 9)] == [None, None, None, "slow", None, None, None, "slow"]
    assert [uniques.trail_kind(n, u3) for n in range(1, 9)] == [None, "speed", None, "slow", None, "speed", None, "slow"]
    assert uniques.trail_kind(4, {"uniques": ()}) is None
    assert uniques.next_trail(0, u3) == ("speed", 2)
    assert uniques.next_trail(2, u3) == ("slow", 2)
    assert uniques.next_trail(5, u2) == ("slow", 3)
    assert uniques.next_trail(5, {"uniques": ()}) is None


def test_trail_touch_geometry():
    t = uniques.Trail(1, "slow", 0, 0, 10, 0, 0.0, "test")
    half = balance.RAINBOW_TRAIL_WIDTH / 2
    assert uniques.touches(t, 5, half + 0.4, 0.4)
    assert not uniques.touches(t, 5, half + 0.41, 0.4)
    assert uniques.touches(t, -0.5, 0, 0.0) is False or uniques.seg_dist(-0.5, 0, 0, 0, 10, 0) == pytest.approx(0.5)
    assert uniques.seg_dist(12, 0, 0, 0, 10, 0) == pytest.approx(2.0)   # past the end: to the end point


def test_all_eight_are_built_and_show_their_texts():
    from mortui.data import texts
    for key in ("shotgun", "sniper", "rifle", "rainbow"):
        for tier in (2, 3):
            assert upgrades.built_unique(key, tier), (key, tier)
            _name, desc, general = machines.text_for(key, tier)
            assert not general and desc == texts.UPGRADE_TEXTS[key][tier - 1]
    assert not upgrades.built_unique("ray_gun", 2)                      # slice 28


def test_u2_data_rows():
    assert upgrades.level_stats("shotgun", 2)["pellets"] == 10
    assert upgrades.level_stats("shotgun", 3)["pellets"] == 10                   # A stays
    s = upgrades.level_stats("shotgun", 2)
    assert s["pellets"] * s["knockback"] == pytest.approx(1.5)                  # max push per blast
    assert upgrades.level_stats("sniper", 2)["pierce"] == 3
    assert upgrades.level_stats("rifle", 2)["fire_interval"] == pytest.approx(
        balance.WEAPONS["rifle"]["fire_interval"] * 0.8)


# ---- Shotgun ----------------------------------------------------------------------------------------------
def test_shotgun_u2_fires_10_pellets(map_data):
    w = make_world(map_data)
    dummy.spawn(w, PX + 2.0, PY, hp=math.inf, pinned=True)
    gun(w, "shotgun", 2)
    aim(w, PX + 10, PY)
    click(w)
    shot = events(w, "weapon", "shot")[-1]
    assert len(shot.data["pellets"]) == 10
    assert w.player.weapons.last["pellets"] == 10


def _graze_spot(spread_deg, dist, outside):
    """A point `outside` tiles beyond the fan's edge ray, `dist` tiles out (the fan aims along +x)."""
    a = math.radians(spread_deg / 2)
    ex, ey = PX + math.cos(a) * dist, PY + math.sin(a) * dist
    return ex - math.sin(a) * outside, ey + math.cos(a) * outside


def test_shotgun_u3_stuns_a_grazed_zombie_not_a_point_blank_one(map_data):
    w = make_world(map_data)
    s = upgrades.level_stats("shotgun", 3)
    gx, gy = _graze_spot(s["spread_angle"], 6.0, 0.55)
    grazed = creatures.spawn(w, "zombie", x=gx, y=gy)
    near = creatures.spawn(w, "zombie", x=PX + 1.6, y=PY)                # every pellet: dies
    gun(w, "shotgun", 3)
    aim(w, PX + 10, PY)
    click(w)
    assert near.dead
    assert not grazed.dead and status.stunned(grazed, w.time)
    stuns = events(w, "status", "stun")
    assert len(stuns) == 1 and stuns[0].data["target"] == grazed.id
    assert w.unique_counts["stuns"] == 1
    assert grazed.stun_until == pytest.approx(stuns[0].time + balance.SHOTGUN_STUN_TIME)


def test_shotgun_u3_many_pellets_on_a_tough_creature_dont_stun(map_data):
    w = make_world(map_data)
    tank = creatures.spawn(w, "tank", x=PX + 2.0, y=PY)
    tank.hp = tank.max_hp = 10_000
    gun(w, "shotgun", 3)
    aim(w, PX + 10, PY)
    click(w)
    assert w.player.weapons.last["hits"] >= 3
    assert not status.stunned(tank, w.time) and w.unique_counts["stuns"] == 0


def test_shotgun_u3_shield_absorbing_the_blast_gives_no_stun(map_data):
    w = make_world(map_data)
    gx, gy = _graze_spot(upgrades.level_stats("shotgun", 3)["spread_angle"], 6.0, 0.55)
    z = creatures.spawn(w, "zombie", x=gx, y=gy, shield=True)
    gun(w, "shotgun", 3)
    aim(w, PX + 10, PY)
    click(w)
    assert not z.shield and not status.stunned(z, w.time)


# ---- Sniper -----------------------------------------------------------------------------------------------
def test_sniper_u2_hits_4_in_a_line(map_data):
    w = make_world(map_data)
    for i in range(5):
        dummy.spawn(w, PX + 3 + 2.0 * i, PY, hp=math.inf, pinned=True)
    gun(w, "sniper", 2)
    aim(w, PX + 20, PY)
    click(w)
    assert w.player.weapons.last["hits"] == 4


@pytest.mark.parametrize("offset, crit", [(0.0, True), (0.2, True), (0.4, False)])
def test_sniper_u3_headshot(map_data, offset, crit):
    w = make_world(map_data)
    d = dummy.spawn(w, PX + 5.0, PY, hp=math.inf, pinned=True)
    gun(w, "sniper", 3)
    aim(w, PX + 5.0, PY + offset)                  # the ray passes ~offset tiles from the dummy's center
    click(w)
    hits = [e for e in events(w, "hit") if e.data["target"] == d.id]
    dmg = upgrades.level_stats("sniper", 3)["damage"]
    assert hits[0].data["damage"] == pytest.approx(dmg * (balance.SNIPER_CRIT_MULT if crit else 1.0))
    assert len(events(w, "weapon", "crit")) == (1 if crit else 0)
    assert w.unique_counts["crits"] == (1 if crit else 0)


def test_sniper_u3_each_pierced_creature_on_its_own(map_data):
    w = make_world(map_data)
    a = dummy.spawn(w, PX + 4.0, PY, hp=math.inf, pinned=True)
    b = dummy.spawn(w, PX + 8.0, PY + 0.5, hp=math.inf, pinned=True)    # 0.5 off the line: no crit
    gun(w, "sniper", 3)
    aim(w, PX + 20, PY)
    click(w)
    crits = events(w, "weapon", "crit")
    assert [e.data["target"] for e in crits] == [a.id]
    assert len([e for e in events(w, "hit") if e.data["target"] == b.id]) == 1


def test_sniper_u3_shield_absorbs_no_crit(map_data):
    w = make_world(map_data)
    creatures.spawn(w, "zombie", x=PX + 5.0, y=PY, shield=True)
    gun(w, "sniper", 3)
    aim(w, PX + 20, PY)
    click(w)
    assert w.unique_counts["crits"] == 0


# ---- Rifle ------------------------------------------------------------------------------------------------
def test_rifle_u2_fires_faster(map_data):
    w = make_world(map_data)
    dummy.spawn(w, PX + 5.0, PY, hp=math.inf, pinned=True)
    gun(w, "rifle", 2)
    aim(w, PX + 20, PY)
    w.player.weapons.forced_trigger = "on"
    steps(w, 60)
    w.player.weapons.forced_trigger = None
    shots = events(w, "weapon", "shot")
    every = upgrades.level_stats("rifle", 2)["fire_interval"]
    assert len(shots) >= int(1.0 / every)                         # 1 s of trigger
    assert (shots[-1].time - shots[0].time) / (len(shots) - 1) == pytest.approx(every, abs=DT / (len(shots) - 1))


@pytest.mark.parametrize("neighbors, mult", [(0, 1.45), (1, 1.30), (2, 1.15), (3, 1.0)])
def test_rifle_u3_lone_target(map_data, neighbors, mult):
    w = make_world(map_data)
    d = dummy.spawn(w, PX + 6.0, PY, hp=math.inf, pinned=True)
    for i in range(neighbors):
        n = dummy.spawn(w, PX + 6.0 + 2.0 * math.cos(0.9 + 0.7 * i), PY + 2.0 * math.sin(0.9 + 0.7 * i), hp=math.inf, pinned=True)
        assert math.hypot(n.x - d.x, n.y - d.y) <= balance.RIFLE_LONE_RADIUS
    far = dummy.spawn(w, PX + 9.3, PY + 1.0, hp=math.inf, pinned=True)       # 3.4 tiles away: never counts
    assert math.hypot(far.x - d.x, far.y - d.y) > balance.RIFLE_LONE_RADIUS
    gun(w, "rifle", 3)
    aim(w, PX + 20, PY)
    click(w)
    hit = [e for e in events(w, "hit") if e.data["target"] == d.id][0]
    assert hit.data["damage"] == pytest.approx(upgrades.level_stats("rifle", 3)["damage"] * mult)
    assert w.player.weapons.last["mult"] == pytest.approx(mult)


# ---- Rainbow ----------------------------------------------------------------------------------------------
def fire_rainbow(w, level, seconds):
    dummy.spawn(w, PX + 8.0, PY, hp=math.inf, pinned=True)
    gun(w, "rainbow", level)
    aim(w, PX + 20, PY)
    w.player.weapons.forced_trigger = "on"
    steps(w, round(seconds * 60))
    w.player.weapons.forced_trigger = None
    return [e for e in events(w, "weapon", "trail")]


def test_rainbow_u2_slow_trail_every_4th_burst(map_data):
    w = make_world(map_data)
    trails = fire_rainbow(w, 2, 3.4)            # 8 bursts (0.45 s apart)
    g = w.player.weapons.held_weapon()
    assert g.bursts == 8
    assert [e.data["trail_kind"] for e in trails] == ["slow", "slow"]
    assert [e.data["source"] for e in trails] == ["rainbow burst 4", "rainbow burst 8"]
    t = trails[0].data
    assert (t["x0"], t["y0"]) == pytest.approx((PX, PY), abs=0.05)
    assert t["x1"] == pytest.approx(PX + 8.0 - balance.DUMMY_HITBOX_RADIUS, abs=0.05)   # to the first hit


def test_rainbow_u3_speed_trail_offset_2(map_data):
    w = make_world(map_data)
    trails = fire_rainbow(w, 3, 2.4)            # 6 bursts
    assert [e.data["trail_kind"] for e in trails] == ["speed", "slow", "speed"]


def test_slow_trail_slows_creatures_no_stacking_bosses_immune(map_data):
    w = make_world(map_data)
    z = creatures.spawn(w, "zombie", x=PX + 4.0, y=PY + 1.0)        # touching a 1-wide strip along y = PY
    far = creatures.spawn(w, "zombie", x=PX + 4.0, y=PY + 3.0)
    boss_like = creatures.spawn(w, "zombie", x=PX + 7.0, y=PY + 0.5)
    boss_like.boss = True
    uniques.lay(w, "slow", PX, PY, PX + 10, PY, "test")
    steps(w)
    assert z.slow_now == pytest.approx(balance.RAINBOW_SLOW)
    assert far.slow_now == 0.0 and boss_like.slow_now == 0.0
    status.set_slow(z, "dev", 0.5, w.time + 5)                     # the strongest counts, no stacking
    steps(w)
    assert z.slow_now == pytest.approx(0.5)
    steps(w, round((balance.RAINBOW_TRAIL_TIME + balance.RAINBOW_SLOW_LINGER) * 60) + 2)
    assert not w.trails
    assert uniques.SLOW_SOURCE not in [s for s, (_a, u) in z.slows.items() if u >= w.time]


def test_speed_trail_boost_adds_and_restarts(map_data):
    w = make_world(map_data)
    p = w.player
    uniques.lay(w, "speed", PX, PY, PX + 6, PY, "test")
    steps(w)
    m = player_sys.speed_multipliers(p)
    walk, sprint = balance.RAINBOW_SPEED_BONUS
    assert p.speed_trail_on
    assert m["walk"] == pytest.approx(balance.WALK_MULTIPLIER + walk)
    assert m["sprint"] == pytest.approx(balance.SPRINT_MULTIPLIER + sprint)
    player_sys.teleport(w, p, PX, PY + 4)                          # off the trail
    steps(w, round(1.5 * 60))
    assert p.speed_trail_on
    player_sys.teleport(w, p, PX + 3, PY)                          # touching again restarts the 2 s
    steps(w)
    player_sys.teleport(w, p, PX, PY + 4)
    steps(w, round(1.9 * 60))
    assert p.speed_trail_on
    steps(w, round(0.2 * 60))
    assert not p.speed_trail_on
    assert w.unique_counts["boosts"] == 1                          # the restart isn't a new boost
    assert len(events(w, "status", "speed_trail_end")) == 1
