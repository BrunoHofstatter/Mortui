"""Slices 15-16: Shotgun (fixed fan, pass-through, per-pellet knockback, one blast = one shield hit), Sniper (pierce 1,
shields count), Rifle, Rainbow Rifle (bursts), Ray Gun (unlimited range + pierce), Laser Pistol (heat as shots),
Hammer, Red Light Saber (battery, hilt bash, no fuse cancel). Lane burst numbers vs doc 05 §5.2 / §5.3.
Pure: a real World on a small hand-made map, no pygame."""

import math

import pytest

import balance
from mortui.creatures.bomber import BombSkeleton
from mortui.weapons import base as wb
from mortui.weapons import hitscan, laser
from tests.test_weapons import Sim

STEP_TOL = 1 / 60 + 1e-6
LONG = ["#" * 60] + ["#" + "a" * 58 + "#" for _ in range(9)] + ["#" * 60]


def give(s, key, settle=0.2):
    wb.give_gun(s.world, s.p, key)
    s.run(settle)
    return next(g for _i, g in s.p.weapons.guns() if g.key == key)


def at_edge(s, dist, angle_deg=0.0, from_center=False):
    """A dummy center `dist` tiles from the player's edge (lane semantics), or from the player's center (the shot
    origin) with from_center."""
    r = balance.DUMMY_HITBOX_RADIUS
    a = math.radians(angle_deg)
    d = dist + r + (0.0 if from_center else s.p.hitbox)
    return s.p.x + math.cos(a) * d, s.p.y + math.sin(a) * d


def hits_on(s, target_id):
    return [e for e in s.log if e.kind == "hit" and e.data.get("target") == target_id]


def burst_close(value, expected, pct=0.05):
    return abs(value - expected) <= expected * pct


# ---- Shotgun -------------------------------------------------------------------------------------
def test_shotgun_point_blank_burst_matches_doc_229():
    s = Sim()
    give(s, "shotgun")
    x, y = at_edge(s, 0.0)
    d = s.dummy(x, y, hp=float("inf"), pinned=True)
    s.p.forced_aim = (d.x, d.y)
    s.p.weapons.forced_trigger = "spam"
    s.run(4.0)
    streak = s.lane.burst("shotgun")
    assert streak.shots == 6 and streak.hits == 48                  # 6 blasts x 8 pellets, all on it
    assert burst_close(streak.burst(), 160 / 0.70)                  # doc 05 §5.2: 229


@pytest.mark.parametrize("dist, offset, expected", [
    (1.2, 0.0, 6),          # <= ~1.2 tiles: 6+ pellets, one-shot even aiming dead center
    (1.8, 0.0, 4),          # ~1.8: 4 dead center ...
    (1.8, 0.5, 5),          # ... 5 aimed slightly off-center (half a pellet gap)
    (2.7, 0.0, 4),          # ~2.7: 4 (2 blasts)
    (5.0, 0.0, 2),          # ~5: 2
    (8.0, 0.0, 0),          # 8+: 0-1 (the 8-tile range ends at its edge)
])
def test_shotgun_distance_table(dist, offset, expected):
    """Doc 05 §5.2 'Shotgun by distance': distances from the shot origin (the player's center) to the Zombie's edge."""
    s = Sim()
    give(s, "shotgun")
    x, y = at_edge(s, dist, from_center=True)
    d = s.dummy(x, y, hp=float("inf"))
    gap = balance.WEAPONS["shotgun"]["spread_angle"] / (balance.WEAPONS["shotgun"]["pellets"] - 1)
    a = math.radians(gap * offset)
    s.p.forced_aim = (s.p.x + math.cos(a) * 10, s.p.y + math.sin(a) * 10)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step(2)
    assert len(hits_on(s, d.id)) == expected


def test_shotgun_overkill_pellets_pass_through_left_to_right():
    s = Sim()
    give(s, "shotgun")
    x, y = at_edge(s, 0.0)
    front = s.dummy(x, y, respawn=False)                              # 100 HP: 5 pellets kill it
    back = s.dummy(x + 2 * balance.DUMMY_HITBOX_RADIUS + 0.2, y, hp=float("inf"))
    s.p.forced_aim = (front.x, front.y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step(2)
    on_front = hits_on(s, front.id)
    assert len(on_front) == 5 and front.dead                         # the 6th..8th pellets don't hit the corpse
    assert sum(e.data["coins"] for e in on_front) == 50              # no overkill pellets paid
    assert len(hits_on(s, back.id)) >= 1                              # they flew on into the one behind
    shot = next(e for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot")
    assert len(shot.data["pellets"]) == 8 and shot.data["ammo"] == 1  # one blast = one ammo


def test_shotgun_knockback_is_per_pellet():
    s = Sim()
    give(s, "shotgun")
    x, y = at_edge(s, 0.0)
    d = s.dummy(x, y, hp=float("inf"))
    s.p.forced_aim = (d.x, d.y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step()
    from mortui.systems import combat
    full = combat.knockback_speed(0.15, 0.0) * 8                     # 8 pellets x 0.15 tiles = 1.2 tiles
    decayed = full * math.exp(-balance.CREATURE_KNOCKBACK_DECAY / 60)  # the push already slowed for one step
    assert decayed - 1e-6 <= math.hypot(d.kbx, d.kby) <= full + 1e-6


def test_shotgun_blast_is_absorbed_whole_by_a_shield():
    s = Sim()
    give(s, "shotgun")
    x, y = at_edge(s, 0.0)
    d = s.dummy(x, y)
    d.shield = True
    s.p.forced_aim = (d.x, d.y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step()
    assert d.hp == 100 and not d.shield                              # all 8 pellets absorbed, 0 coins
    assert all(e.data["coins"] == 0 for e in hits_on(s, d.id))
    s.run(0.8)
    wb.press_fire(s.world, s.p)
    s.step()
    assert d.dead or d.hp < 100                                       # the next blast hurts


# ---- Sniper / Ray Gun: pierce --------------------------------------------------------------------
def test_sniper_pierces_one_and_a_shield_counts_toward_the_cap():
    s = Sim()
    give(s, "sniper")
    x, y = at_edge(s, 2.0)
    line = [s.dummy(x + i * 2.0, y, hp=1000) for i in range(3)]
    s.p.forced_aim = (line[0].x, line[0].y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step()
    assert [d.hp for d in line] == [850, 850, 1000]                  # pierce 1: two creatures
    line[0].shield = True
    s.run(1.1)
    wb.press_fire(s.world, s.p)
    s.step()
    assert [d.hp for d in line] == [850, 700, 1000]                  # the shield took a pierce slot


def test_ray_gun_reaches_past_30_tiles_and_pierces_everything():
    s = Sim(rows=LONG, start=(3, 5))
    give(s, "ray_gun")
    xs = [10, 20, 34, 44, 52]                                         # 34+ is past GUN_MAX_RANGE (30)
    line = [s.dummy(x, s.p.y, hp=1000) for x in xs]
    s.p.forced_aim = (58, s.p.y)
    s.step()
    wb.press_fire(s.world, s.p)
    s.step()
    assert all(d.hp == 950 for d in line)
    shot = next(e for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot")
    assert shot.data["stop"] == "wall" and shot.data["x1"] == pytest.approx(59.0, abs=1e-6)


def test_pierce_inf_trace_hits_all_in_order():
    class C:
        def __init__(self, cid, x):
            self.id, self.x, self.y, self.hitbox = cid, x, 0.5, 0.8
    cs = [C(3, 9.0), C(1, 5.0), C(2, 7.0)]
    r = hitscan.trace(lambda x, y: x >= 20, cs, 0.5, 0.5, 0.0, 100, math.inf)
    assert [c.id for _t, c in r["hits"]] == [1, 2, 3] and r["stop"] == "wall"


# ---- Rifle & Rainbow Rifle -----------------------------------------------------------------------
def test_rifle_burst_is_200():
    s = Sim()
    give(s, "rifle")
    d = s.dummy(12, s.p.y, hp=float("inf"))
    s.p.forced_aim = (d.x, d.y)
    s.p.weapons.forced_trigger = "on"
    s.run(3.2)
    streak = s.lane.burst("rifle")
    assert streak.hits == 30 and burst_close(streak.burst(), 200)


def test_rainbow_burst_timing_and_lane_number():
    s = Sim()
    gun = give(s, "rainbow")
    d = s.dummy(12, s.p.y, hp=float("inf"))
    s.p.forced_aim = (d.x, d.y)
    s.p.weapons.forced_trigger = "on"
    s.run(7.4)
    times = [e.time for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot"]
    assert len(times) == 60 and gun.mag == 0
    t0 = times[0]
    rel = [round(t - t0, 4) for t in times[:6]]
    assert rel == pytest.approx([0, 0.06, 0.12, 0.36, 0.42, 0.48], abs=STEP_TOL)    # events land on step ends
    assert burst_close(s.lane.burst("rainbow").burst(), 17 * 3 / 0.36)          # doc 05 §5.2: 142


def test_rainbow_burst_stops_on_sprint_and_empty_magazine():
    s = Sim()
    gun = give(s, "rainbow")
    s.p.forced_aim = (30, s.p.y)
    gun.mag = 2
    wb.press_fire(s.world, s.p)
    s.run(0.3)
    assert gun.mag == 0
    assert any(e.data.get("what") == "burst_stop" and e.data["why"] == "empty" for e in s.log if e.kind == "weapon")
    wb.fill_all(s.world, s.p, "test")
    s.run(0.4)
    wb.press_fire(s.world, s.p)
    s.step()
    assert gun.burst_left == 2
    s.p.sprinting = True                                              # what player.update sets while sprinting
    wb.update(s.world, s.p, 1 / 60)
    assert gun.burst_left == 0 and gun.mag == 59
    assert balance.WEAPONS["rainbow"]["reload_time"] == 1.8


# ---- Laser Pistol: heat --------------------------------------------------------------------------
def test_laser_heat_is_stored_as_shots_and_the_7th_overheats():
    st = balance.WEAPONS["laser"]
    h = laser.Heat()
    for i in range(6):
        assert not laser.add_shot(h, st, i * 0.18)
    assert h.heat == 6.0
    assert laser.add_shot(h, st, 6 * 0.18)
    assert h.locked(6 * 0.18 + 4.6) and not h.locked(6 * 0.18 + 4.7)


def test_laser_cools_after_the_delay_at_half_the_bar_per_second():
    st = balance.WEAPONS["laser"]
    h = laser.Heat()
    laser.add_shot(h, st, 0.0)
    laser.add_shot(h, st, 0.18)                                       # heat 2, last shot at 0.18
    laser.cool(h, st, 0.5, 0.5)
    assert h.heat == pytest.approx(2.0)                               # still inside the 0.4 s delay
    laser.cool(h, st, 0.68, 0.18)                                     # 0.1 s past the delay (0.58..0.68)
    assert h.heat == pytest.approx(2.0 - 7 * 0.5 * 0.1)


def test_laser_in_play_overheats_locks_4_7_s_and_ignores_r_and_max_ammo():
    s = Sim()
    gun = give(s, "laser")
    d = s.dummy(12, s.p.y, hp=float("inf"))
    s.p.forced_aim = (d.x, d.y)
    assert wb.press_reload(s.world, s.p) is not None                  # R does nothing
    s.p.weapons.forced_trigger = "on"
    s.run(1.3)
    shots = [e for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot"]
    assert len(shots) == 7 and gun.heat.locked(s.now)
    assert burst_close(s.lane.burst("laser").burst(), 34 / 0.18)               # doc 05 §5.2: 189 over its 7 shots
    wb.fill_all(s.world, s.p, "max ammo")
    assert gun.heat.locked(s.now)                                     # Max Ammo doesn't affect it
    over = next(e for e in s.log if e.kind == "weapon" and e.data.get("what") == "overheat").time
    s.run(4.4)
    assert len([e for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot"]) == 7
    s.run(0.4)
    after = [e.time for e in s.log if e.kind == "weapon" and e.data.get("what") == "shot"][7]
    assert after - over == pytest.approx(4.7, abs=STEP_TOL)


def test_laser_cools_while_holstered_and_bursts_of_6_never_overheat():
    s = Sim()
    gun = give(s, "laser")
    s.p.forced_aim = (30, s.p.y)
    s.p.weapons.forced_trigger = "on"
    s.run(6 * 0.18 - 0.05)
    s.p.weapons.forced_trigger = None
    assert gun.heat.heat == pytest.approx(6.0) and not gun.heat.locked(s.now)
    wb.toggle_melee(s.world, s.p)                                     # holstered
    s.run(0.4 + 6 / 3.5 + 0.05)
    assert gun.heat.heat == 0.0


# ---- melee: Hammer & Red Light Saber -------------------------------------------------------------
@pytest.mark.parametrize("key, dps", [("knife", 7.5), ("hammer", 5.0), ("saber", 100.0)])
def test_melee_lane_burst_matches_doc_5_3(key, dps):
    s = Sim()
    wb.set_melee(s.world, s.p, key)
    x, y = at_edge(s, 0.5)
    d = s.dummy(x, y, hp=float("inf"), pinned=True)
    s.p.forced_aim = (d.x, d.y)
    wb.toggle_melee(s.world, s.p)
    s.p.weapons.forced_trigger = "spam"
    s.run(6.5)
    assert burst_close(s.lane.burst(key).burst(), dps)


def test_hammer_reaches_farther_and_pushes_harder():
    s = Sim()
    wb.set_melee(s.world, s.p, "hammer")
    x, y = at_edge(s, 2.0)                                            # past the knife's 1.6, inside the hammer's 2.2
    d = s.dummy(x, y)
    s.p.forced_aim = (d.x, d.y)
    wb.toggle_melee(s.world, s.p)
    s.run(0.2)
    wb.press_fire(s.world, s.p)
    s.run(0.25)
    assert d.hp == 85
    from mortui.systems import combat
    assert math.hypot(d.kbx, d.kby) <= combat.knockback_speed(5.0, 0.0) + 1e-6


def test_saber_battery_costs_1_kj_per_swing_then_the_hilt_bash():
    s = Sim()
    wb.set_melee(s.world, s.p, "saber")
    m = s.p.weapons.melee
    assert m.battery == balance.SABER_BATTERY
    m.battery = 1
    x, y = at_edge(s, 0.5)
    d = s.dummy(x, y, hp=1000, pinned=True)
    s.p.forced_aim = (d.x, d.y)
    wb.toggle_melee(s.world, s.p)
    s.run(0.2)
    wb.press_fire(s.world, s.p)
    s.run(0.1)
    assert d.hp == 940 and m.battery == 0 and not m.hilt() is False
    assert any(e.data.get("what") == "battery_empty" for e in s.log if e.kind == "weapon")
    s.run(0.6)
    wb.press_fire(s.world, s.p)
    s.run(0.1)
    assert d.hp == 925                                                # hilt: the knife's 15
    assert m.next_swing - s.now == pytest.approx(2.0 - 0.1, abs=0.02)  # the knife's 2.0 s cooldown
    wb.fill_all(s.world, s.p, "max ammo")
    assert m.battery == balance.SABER_BATTERY                         # Max Ammo recharges it
    m.battery = 3
    wb.press_fire(s.world, s.p)                                       # a miss costs 1 kJ too
    s.p.forced_aim = (s.p.x - 5, s.p.y)
    s.run(2.2)
    wb.press_fire(s.world, s.p)
    s.run(0.1)
    assert m.battery == 2


def test_saber_never_cancels_a_fuse_but_the_hammer_does():
    from tests.test_creatures import Sim as CSim
    from mortui.systems import combat
    for key, cancels in (("saber", False), ("hammer", True)):
        s = CSim()
        b = s.spawn("bomb_skeleton", 8.0, 2.5)
        assert isinstance(b, BombSkeleton)
        b.hp = 500
        b.fuse_start = 0.0
        st = balance.WEAPONS[key]
        combat.hit_creature(s.world, b, combat.CreatureHit(st["damage"], key, melee=True, knockback=st["knockback"],
                                                           direction=(1.0, 0.0), interrupts=st["interrupts"]))
        assert (b.fuse_start is None) == cancels


def test_saber_one_shots_a_round_1_bomb_skeleton():
    assert balance.WEAPONS["saber"]["damage"] >= balance.ENEMIES["bomb_skeleton"]["hp"]


# ---- slots -----------------------------------------------------------------------------------------
def test_wheel_cycles_guns_only_and_a_duplicate_refreshes_its_own_slot():
    s = Sim()
    give(s, "sniper")                                                 # slot 2
    lo = s.p.weapons
    assert lo.held == 1
    wb.cycle(s.world, s.p, 1)
    assert lo.held == 0
    wb.toggle_melee(s.world, s.p)
    wb.cycle(s.world, s.p, 1)                                         # from melee: back to the last gun
    assert lo.held == 0
    lo.slots[1].mag = 1
    wb.give_gun(s.world, s.p, "sniper")
    assert lo.slots[1].key == "sniper" and lo.slots[1].mag == 5 and lo.slots[0].key == "pistol"


def test_switch_mid_burst_stops_it_and_fire_interval_counts_while_holstered():
    s = Sim()
    gun = give(s, "rainbow")
    s.p.forced_aim = (30, s.p.y)
    wb.press_fire(s.world, s.p)
    s.step()
    wb.select(s.world, s.p, 0)
    s.run(0.2)
    assert gun.mag == 59 and gun.burst_left == 0
