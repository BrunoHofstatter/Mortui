"""Slice 29: Poison Zombie (player poison DoT) & Splasher (14-tile flask + 1.5-tile splash). Pure: no pygame."""

import math

import pytest

import balance
from mortui.creatures import registry
from mortui.creatures.splasher import Splasher
from mortui.creatures.zombie import PoisonZombie
from mortui.systems import combat, player as player_sys, status
from mortui.systems.combat import Hit
from mortui.weapons import base as wb, projectiles
from tests.test_creatures import STEP, THIN_WALL, Sim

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

LOW_COVER = [
    "########################################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa++aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa++aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaa++aaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "########################################",
]

TALL_COVER = [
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


# ---- Poison Zombie & player poison -----------------------------------------------------------------
def test_poison_zombie_registers_and_applies_direct_hit_plus_4_ticks():
    s = Sim(rows=WIDE, start=(10, 5))
    pz = registry.spawn(s.world, "poison_zombie", 12.2, 5)
    assert isinstance(pz, PoisonZombie)
    assert registry.behavior("poison_zombie") == "poison_zombie"
    assert pz.key not in balance.SHIELD_NEVER and pz.key not in balance.MAX_AMMO_NEVER
    # Let Poison Zombie land one hit, then disable AI so it won't hit again.
    s.run(0.5)
    assert pz.landed == 1
    assert status.poisoned(s.p, s.world.time)
    hp_after_direct = s.p.hp
    assert hp_after_direct == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["poison_zombie"]["damage"])
    s.world.ai_on = False
    s.run(balance.POISON_DURATION + 0.1)
    assert not status.poisoned(s.p, s.world.time)
    assert s.p.poison_stats["ticks"] == 4
    expected = balance.PLAYER_MAX_HP - balance.ENEMIES["poison_zombie"]["damage"] - 4 * balance.POISON_TICK_DAMAGE
    assert s.p.hp == pytest.approx(expected)


def test_poison_ticks_scale_with_tier_and_apply_armor():
    s = Sim(rows=WIDE, start=(10, 5))
    player_sys.set_armor(s.world, s.p, "all", "strong")        # 20 defense -> 60% reduction (pierce 0)
    tier_dmg = balance.SCALING_TIERS[3]["easy"]["dmg"]         # 1.30
    pz = registry.spawn(s.world, "poison_zombie", 12.2, 5, tier=(1.67, tier_dmg))
    s.run(0.5)
    s.world.ai_on = False
    direct = balance.ENEMIES["poison_zombie"]["damage"] * tier_dmg * (1.0 - 0.60)
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - direct)
    s.run(balance.POISON_DURATION + 0.1)
    ticks = 4 * balance.POISON_TICK_DAMAGE * tier_dmg * (1.0 - 0.60)
    assert s.p.poison_stats["ticks"] == 4
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - direct - ticks)


def test_poison_ticks_reset_regen_timer_every_tick():
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    status.apply_poison(s.world, s.p, source="test")
    s.run(balance.POISON_DURATION + 0.1)                       # last tick fired at t = 4.0 -> regen starts at 14.0
    assert not status.poisoned(s.p, s.world.time)
    hp_after = s.p.hp
    assert hp_after == pytest.approx(balance.PLAYER_MAX_HP - 4.0)
    s.run(balance.REGEN_DELAY - 0.5)                           # t ~ 13.6: still no regen!
    assert s.p.hp == pytest.approx(hp_after)
    s.run(0.6)                                                 # t ~ 14.2: first regen pulse fires
    assert s.p.hp == pytest.approx(hp_after + balance.REGEN_AMOUNT)


def test_poison_ticks_grant_no_iframes_no_knockback_and_bypass_iframes():
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    status.apply_poison(s.world, s.p, source="test")
    # Put player inside an i-frame window right across t=1.0: tick MUST still deal damage!
    s.run(0.95)
    s.p.invuln_until = s.world.time + 0.2
    s.run(0.1)                                                 # crosses t=1.0
    assert s.p.poison_stats["ticks"] == 1
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - 1.0)
    assert s.p.kbx == 0.0 and s.p.kby == 0.0
    # After i-frames expire, wait for t=2.0 tick: it must NOT grant invulnerability or knockback!
    s.run(1.0)                                                 # crosses t=2.0
    assert s.p.poison_stats["ticks"] == 2
    assert not s.p.invulnerable(s.world.time)
    assert s.p.kbx == 0.0 and s.p.kby == 0.0
    # A normal melee hit right after the tick lands normally (no free i-frames from poison)
    before = s.p.hp
    player_sys.damage(s.world, s.p, Hit(3.0, "zombie#1", 0.0, (12.0, 5.0), kind="melee"))
    assert s.p.hp == pytest.approx(before - 3.0)


def test_poison_refreshes_duration_without_stacking_and_keeps_rhythm():
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    status.apply_poison(s.world, s.p, source="pz#1", tier=1.0)
    s.run(2.5)                                                 # ticks at 1.0 and 2.0 (2 ticks)
    assert s.p.poison_stats["ticks"] == 2
    # Re-apply at t=2.5: refreshes end to 6.5 without stacking tick damage; next tick still at 3.0!
    status.apply_poison(s.world, s.p, source="pz#2", tier=1.3)
    assert s.p.poison_stats["refreshes"] == 1
    assert s.p.poison.until == pytest.approx(s.world.time + balance.POISON_DURATION)
    assert s.p.poison.next_tick == pytest.approx(3.0, abs=0.05)
    assert s.p.poison.tier == pytest.approx(1.3)
    s.run(0.6)                                                 # crosses 3.0 -> 3rd tick fires (1.3 dmg, not stacked)
    assert s.p.poison_stats["ticks"] == 3
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - 2.0 - 1.3)
    s.run(4.0)                                                 # ticks at 4.0, 5.0, 6.0 -> expires at 6.5 (6 total)
    assert not status.poisoned(s.p, s.world.time)
    assert s.p.poison_stats["ticks"] == 6


def test_blocked_or_dropped_hit_does_not_apply_poison():
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    # 1. Invulnerable player: hit blocked -> no poison
    s.p.invuln_until = s.world.time + 0.2
    player_sys.damage(s.world, s.p, Hit(2.5, "poison_zombie#1", 0.0, (12, 5), kind="melee", poison=True))
    assert not status.poisoned(s.p, s.world.time)
    s.run(0.25)
    # 2. One-hit-per-frame drop: Tank hit (8.0) beats Poison Zombie (2.5) -> no poison
    player_sys.queue_hit(s.p, Hit(2.5, "poison_zombie#1", 0.0, (12, 5), kind="melee", poison=True))
    player_sys.queue_hit(s.p, Hit(8.0, "tank#2", 0.0, (12, 5), kind="melee"))
    player_sys.resolve_hits(s.world, s.p)
    assert not status.poisoned(s.p, s.world.time)
    s.run(0.25)
    # 3. Saber U2 front block: hit blocked -> no poison
    wb.set_melee(s.world, s.p, "saber", level=2)
    wb.select(s.world, s.p, "melee")
    s.p.facing = 0.0
    s.p.weapons.melee.block_until = s.world.time + 0.2
    player_sys.damage(s.world, s.p, Hit(2.5, "poison_zombie#1", 0.0, (12, 5), kind="melee", poison=True))
    assert not status.poisoned(s.p, s.world.time)


def test_poison_respects_god_buddha_and_clears_on_death():
    # god: 0 damage, still ticks
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    s.p.god = True
    status.apply_poison(s.world, s.p, source="test")
    s.run(1.1)
    assert s.p.poison_stats["ticks"] == 1 and s.p.hp == balance.PLAYER_MAX_HP
    # buddha: never drops below 1 HP
    s.p.god = False
    s.p.buddha = True
    s.p.hp = 1.5
    s.p.next_regen = s.world.time + balance.REGEN_DELAY
    s.run(2.1)
    assert s.p.hp == pytest.approx(1.0) and not s.p.dead
    # normal lethal poison kills and clears poison
    s.p.buddha = False
    s.run(1.1)
    assert s.p.dead and s.p.poison is None


# ---- Splasher & flask splash -----------------------------------------------------------------------
def test_splasher_stops_at_14_tiles_throws_flask_over_low_cover_and_hits_still_player():
    s = Sim(rows=LOW_COVER, start=(5, 5))
    s.p.god = True
    sp = registry.spawn(s.world, "splasher", 24, 5)
    assert isinstance(sp, Splasher)
    assert "splasher" in balance.RANGED_KEYS
    s.run(3.5)
    # Stopped within 14 tiles (edge to edge) and threw across `+` cover
    assert sp.edge_distance(s.p) <= balance.ENEMIES["splasher"]["attack_range"] + 0.3
    assert sp.thrown >= 1
    assert s.world.splash_stats["direct"] >= 1
    assert s.world.splash_stats["hits"] >= 1


def test_splasher_blocked_by_tall_cover_and_point_blank_keeps_throwing():
    # Tall cover blocks LOS so Splasher must walk around (doesn't shoot at t=0.8)
    s = Sim(rows=TALL_COVER, start=(10, 5))
    sp = registry.spawn(s.world, "splasher", 20, 5)
    s.run(0.7)
    assert sp.thrown == 0
    # Point-blank: no melee attack, keeps throwing flasks
    s2 = Sim(rows=WIDE, start=(10, 5))
    s2.p.god = True
    sp2 = registry.spawn(s2.world, "splasher", 12.0, 5)
    s2.run(0.8)
    assert sp2.thrown >= 1 and s2.world.splash_stats["direct"] >= 1


def test_splasher_direct_hit_applies_damage_once_with_armor_pierce_and_tier():
    s = Sim(rows=WIDE, start=(5, 5))
    player_sys.set_armor(s.world, s.p, "all", "strong")        # 20 defense
    tier_dmg = balance.SCALING_TIERS[3]["easy"]["dmg"]         # 1.30
    sp = registry.spawn(s.world, "splasher", 15, 5, tier=(1.67, tier_dmg))
    s.world.ai_on = False
    projectiles.fire(s.world, sp, "flask", s.p.x, s.p.y)
    s.run(1.0)
    assert s.world.splash_stats["total"] == 1
    assert s.world.splash_stats["direct"] == 1
    assert s.world.splash_stats["hits"] == 1
    assert sp.landed == 1 and sp.splashes == 1
    # pierce 0.20 on 20 defense -> effective 16 -> 48% reduction (NOT 60%)
    expected = balance.ENEMIES["splasher"]["damage"] * tier_dmg * (1.0 - combat.reduction(20, 0.20))
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - expected)


def test_splasher_wall_splash_hits_near_wall_and_blocked_behind_wall():
    # Open side of wall (wall is at x=14 in THIN_WALL; player stands at x=12.6, y=3.5 -> edge 13.2, dist to wall 0.8 <= 1.5)
    s = Sim(rows=THIN_WALL, start=(3, 3))
    s.world.ai_on = False
    s.put_player(12.6, 4.8)                                    # south of shot line y=3.5, within 1.5 tiles of (13.95, 3.5)
    sp = registry.spawn(s.world, "splasher", 6, 3.5)
    projectiles.fire(s.world, sp, "flask", 14.5, 3.5)          # misses player directly, hits wall at x=14, y=3.5
    s.run(1.0)
    assert s.world.splash_stats["wall"] == 1
    assert s.world.splash_stats["hits"] == 1
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["splasher"]["damage"])

    # Far side of wall: player at x=15.6, y=3.5 (distance to wall impact 1.65, edge 1.05 <= 1.5, BUT behind wall!)
    s2 = Sim(rows=THIN_WALL, start=(3, 3))
    s2.world.ai_on = False
    s2.put_player(15.6, 3.5)
    sp2 = registry.spawn(s2.world, "splasher", 6, 3.5)
    projectiles.fire(s2.world, sp2, "flask", 14.5, 3.5)
    s2.run(1.0)
    assert s2.world.splash_stats["wall"] == 1
    assert s2.world.splash_stats["hits"] == 0
    assert s2.p.hp == balance.PLAYER_MAX_HP


def test_splasher_max_range_splash_hurts_only_player_never_creatures():
    s = Sim(rows=WIDE, start=(25, 5))                          # Splasher at (5, 5): 20-tile max range lands at (25, 5)
    s.world.ai_on = False
    sp = registry.spawn(s.world, "splasher", 5, 5)
    z = registry.spawn(s.world, "zombie", 25.0, 6.0)           # Zombie right inside the 1.5-tile splash!
    s.put_player(25.0, 3.7)                                    # Player 1.3 tiles north (edge 0.7 <= 1.5)
    projectiles.fire(s.world, sp, "flask", 35, 5)              # flies east 20 tiles, never hits player directly
    s.run(1.5)
    assert s.world.splash_stats["range"] == 1
    assert s.world.splash_stats["hits"] == 1
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["splasher"]["damage"])
    assert z.hp == z.max_hp                                    # splash NEVER hurts other creatures!

    # Outside 1.5-tile splash radius -> misses
    s2 = Sim(rows=WIDE, start=(25, 2))                         # 3.0 tiles north of (25, 5), edge 2.4 > 1.5
    s2.world.ai_on = False
    sp2 = registry.spawn(s2.world, "splasher", 5, 5)
    projectiles.fire(s2.world, sp2, "flask", 35, 5)
    s2.run(1.5)
    assert s2.world.splash_stats["range"] == 1
    assert s2.world.splash_stats["hits"] == 0
    assert s2.p.hp == balance.PLAYER_MAX_HP


@pytest.mark.parametrize("level", [2, 3])
def test_splasher_flask_blocked_by_saber_u2_no_splash_and_reflected_by_u3(level):
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    sp = registry.spawn(s.world, "splasher", 16, 5)
    sp.max_hp = sp.hp = 300.0                                  # > 2x U3 saber (240) so 1x vs 2x is distinguishable
    wb.set_melee(s.world, s.p, "saber", level=level)
    wb.select(s.world, s.p, "melee")
    s.p.facing = 0.0                                           # facing east toward Splasher
    projectiles.fire(s.world, sp, "flask", s.p.x, s.p.y)
    for _ in range(30):
        s.p.weapons.melee.block_until = s.world.time + 0.2
        s.step(1)
    assert s.world.splash_stats["blocked"] == 1
    assert s.world.splash_stats["total"] == 0                  # blocked flask NEVER splashes
    assert s.p.hp == balance.PLAYER_MAX_HP
    if level == 2:
        assert sp.hp == pytest.approx(300.0)                   # U2 blocks without reflection
    else:
        expected_reflect = 2.0 * wb.wstats(s.p.weapons.melee)["damage"]
        assert sp.hp == pytest.approx(300.0 - expected_reflect)
        # Stock 90-HP Splasher is killed outright by U3 reflect
        s2 = Sim(rows=WIDE, start=(10, 5))
        s2.world.ai_on = False
        sp2 = registry.spawn(s2.world, "splasher", 16, 5)
        wb.set_melee(s2.world, s2.p, "saber", level=3)
        wb.select(s2.world, s2.p, "melee")
        s2.p.facing = 0.0
        projectiles.fire(s2.world, sp2, "flask", s2.p.x, s2.p.y)
        for _ in range(30):
            s2.p.weapons.melee.block_until = s2.world.time + 0.2
            s2.step(1)
        assert sp2.dead and s2.world.splash_stats["total"] == 0


WALL_AT_25 = [
    "##############################",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaa#aaa#",
    "##############################",
]

SINGLE_PILLAR = [
    "########################################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaOaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "########################################",
]


@pytest.mark.parametrize("fps", [60, 72])
@pytest.mark.parametrize("exact_edge", [False, True])
def test_flask_wall_at_exact_max_range_consistent_across_framerates(fps, exact_edge):
    s = Sim(rows=WALL_AT_25, start=(24, 6))
    s.world.ai_on = False
    s.put_player(24.1, 6.5)
    # Wall tile starts at x=25. exact_edge=False reproduces firing from x=5; exact_edge=True places circle
    # contact at x = 25 - r - x0 == PROJ_MAX_DISTANCE (20.0) so wall and max-range coincide at the endpoint.
    x0 = 5.0 - balance.ENEMY_SHOT_RADIUS["flask"] if exact_edge else 5.0
    sp = registry.spawn(s.world, "splasher", x0, 5.0)
    sp.x, sp.y = x0, 5.0
    projectiles.fire(s.world, sp, "flask", 30.0, 5.0)
    dt = 1.0 / fps
    for _ in range(int(fps * 1.5)):
        s.clock.run_steps(s.clock.advance(dt), s.world.update)
    assert s.world.splash_stats["wall"] == 1
    assert s.world.splash_stats["range"] == 0
    assert s.world.splash_stats["hits"] == 1
    assert s.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["splasher"]["damage"])


def test_flask_swept_circle_hits_grazing_obstacle_corner_and_face():
    # Corner graze: O tile at (14, 5), flask (r=0.22) travels east along y=4.9 (0.12-tile overlap)
    s = Sim(rows=SINGLE_PILLAR, start=(18, 5))
    s.world.ai_on = False
    s.put_player(18.0, 4.9)
    sp = registry.spawn(s.world, "splasher", 10.0, 4.9)
    sp.x, sp.y = 10.0, 4.9
    projectiles.fire(s.world, sp, "flask", 18.0, 4.9)
    s.run(0.8)
    assert s.world.splash_stats["wall"] == 1
    assert s.world.splash_stats["direct"] == 0
    assert s.world.splash_stats["hits"] == 0
    assert s.p.hp == balance.PLAYER_MAX_HP

    # Diagonal face graze: at x=14 centerline is at y=4.7786 (clear of corner), then enters top face [14..15] at y=4.78
    s2 = Sim(rows=SINGLE_PILLAR, start=(18, 5))
    s2.world.ai_on = False
    s2.put_player(18.0, 4.95)
    sp2 = registry.spawn(s2.world, "splasher", 11.0, 4.65)
    sp2.x, sp2.y = 11.0, 4.65
    projectiles.fire(s2.world, sp2, "flask", 18.0, 4.95)
    s2.run(0.8)
    assert s2.world.splash_stats["wall"] == 1
    assert s2.world.splash_stats["direct"] == 0
    assert s2.world.splash_stats["hits"] == 0
    assert s2.p.hp == balance.PLAYER_MAX_HP


def test_f5_reload_refreshes_active_poison_and_airborne_flask(monkeypatch):
    # Active poison: shortening duration & interval mid-effect takes effect immediately on refresh
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    status.apply_poison(s.world, s.p, source="pz#1")
    s.run(0.4)
    monkeypatch.setattr(balance, "POISON_DURATION", 2.0)
    monkeypatch.setattr(balance, "POISON_TICK_INTERVAL", 0.5)
    status.refresh(s.world, {"POISON_DURATION", "POISON_TICK_INTERVAL"})
    assert s.p.poison.until == pytest.approx(2.0)
    assert s.p.poison.next_tick == pytest.approx(0.5)
    s.run(1.8)                                                 # t = 2.2: 4 ticks at 0.5, 1.0, 1.5, 2.0, then expired
    assert not status.poisoned(s.p, s.world.time)
    assert s.p.poison_stats["ticks"] == 4

    # Airborne flask: default shot refreshes splash_radius / speed / max_dist; explicit overrides stay intact
    s2 = Sim(rows=THIN_WALL, start=(3, 3))
    s2.world.ai_on = False
    s2.put_player(12.6, 6.2)                                   # 2.7 tiles south of y=3.5 (outside default 1.5, inside 3.0)
    sp = registry.spawn(s2.world, "splasher", 6.0, 3.5)
    default_shot = projectiles.fire(s2.world, sp, "flask", 14.5, 3.5)
    custom_shot = projectiles.fire(s2.world, sp, "flask", 14.5, 3.5,
                                   speed=10.0, damage=2.0, max_dist=8.0, splash_radius=0.5)
    s2.run(0.1)
    monkeypatch.setattr(balance, "SPLASHER_RADIUS", 3.0)
    monkeypatch.setattr(balance, "SPLASHER_PROJ_SPEED", 24.0)
    monkeypatch.setattr(balance, "PROJ_MAX_DISTANCE", 15.0)
    projectiles.refresh(s2.world, {"SPLASHER_RADIUS", "SPLASHER_PROJ_SPEED", "PROJ_MAX_DISTANCE"})
    assert default_shot.splash_radius == pytest.approx(3.0)
    assert default_shot.speed == pytest.approx(24.0)
    assert default_shot.max_dist == pytest.approx(15.0)
    assert custom_shot.splash_radius == pytest.approx(0.5)
    assert custom_shot.speed == pytest.approx(10.0)
    assert custom_shot.damage == pytest.approx(2.0)
    assert custom_shot.max_dist == pytest.approx(8.0)
    s2.run(1.0)
    assert s2.world.splash_stats["hits"] == 1
    assert s2.p.hp == pytest.approx(balance.PLAYER_MAX_HP - balance.ENEMIES["splasher"]["damage"])


def test_balance_reload_rejects_bad_poison_interval_and_malformed_flask_data(tmp_path, monkeypatch):
    import shutil
    from mortui.core import loader, paths

    src = open(paths.BALANCE_FILE, encoding="utf-8", newline="").read()
    shutil.copy(paths.ROOT + "/design/04-rounds-list.py", tmp_path / "rounds_list.py")

    def try_bad(patch_line: str, needle: str):
        dst = tmp_path / "balance.py"
        with open(dst, "w", encoding="utf-8", newline="") as f:
            f.write(src + "\n" + patch_line + "\n")
        res = loader.reload_balance(str(dst))
        assert not res.ok, f"expected reload rejection for {patch_line!r}"
        assert needle in res.error, f"expected {needle!r} in {res.error!r}"

    try:
        try_bad("POISON_TICK_INTERVAL = 1e-20", "POISON_TICK_INTERVAL")
        try_bad('ENEMY_SHOT_SIZE = {**ENEMY_SHOT_SIZE, "flask": (0.5,)}', "ENEMY_SHOT_SIZE")
        try_bad('ENEMY_SHOT_RADIUS = {**ENEMY_SHOT_RADIUS, "flask": -2.0}', "ENEMY_SHOT_RADIUS")
        try_bad('DECAL_COLORS = {k: v for k, v in DECAL_COLORS.items() if k != "purple_splat"}', "purple_splat")
        assert balance.POISON_TICK_INTERVAL == pytest.approx(1.0)
        assert len(balance.ENEMY_SHOT_SIZE["flask"]) == 2
        assert balance.ENEMY_SHOT_RADIUS["flask"] > 0
        assert "purple_splat" in balance.DECAL_COLORS
    finally:
        assert loader.reload_balance(paths.BALANCE_FILE).ok

    # Catch-up loop guard: even if interval is forced tiny at runtime under god mode, update_poison never hangs
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    s.p.god = True
    s.run(1.0)
    status.apply_poison(s.world, s.p, source="test")
    monkeypatch.setattr(balance, "POISON_TICK_INTERVAL", 1e-20)
    s.p.poison.next_tick = s.world.time
    s.run(0.05)
    assert s.p.poison_stats["ticks"] >= 1


def test_flask_shatter_fx_respects_room_visibility():
    from collections import deque
    from types import SimpleNamespace
    import pygame
    from mortui.render.hazards import HazardLook

    class ToggleVis:
        def __init__(self, visible: bool):
            self.visible = visible

        def shows(self, x: float, y: float) -> bool:
            return self.visible

    vis = ToggleVis(True)
    look = object.__new__(HazardLook)
    look.world = SimpleNamespace(visibility=vis)
    look.splashes = deque([(0.0, 4.0, 4.0, 1.5)])
    look.particles_enabled = True
    cam = SimpleNamespace(x=0.0, y=0.0)
    surf = pygame.Surface((256, 256))

    # Visible room: splash ring + shards draw non-black pixels
    surf.fill((0, 0, 0))
    look._draw_splashes(surf, cam, 0.05, 32)
    assert pygame.mask.from_threshold(surf, (0, 0, 0), (1, 1, 1)).count() < 256 * 256

    # Room visibility turns off (e.g. gate closes): same active splash draws nothing
    vis.visible = False
    surf.fill((0, 0, 0))
    look._draw_splashes(surf, cam, 0.08, 32)
    assert pygame.mask.from_threshold(surf, (0, 0, 0), (1, 1, 1)).count() == 256 * 256


def test_rounds_11_and_14_have_zero_standins():
    for r in (11, 12, 13, 14):
        for diff in ("easy", "hard"):
            for key in balance.ROUNDS[r]["counts"][diff]:
                assert registry.behavior(key) != "stand-in", f"round {r} {diff} creature {key} is still a stand-in"
