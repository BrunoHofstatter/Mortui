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


def test_splasher_flask_blocked_by_saber_u2_no_splash_and_reflected_by_u3():
    s = Sim(rows=WIDE, start=(10, 5))
    s.world.ai_on = False
    sp = registry.spawn(s.world, "splasher", 16, 5)
    wb.set_melee(s.world, s.p, "saber", level=3)
    wb.select(s.world, s.p, "melee")
    s.p.facing = 0.0                                           # facing east toward Splasher
    projectiles.fire(s.world, sp, "flask", s.p.x, s.p.y)
    # Keep block window open during flight
    for _ in range(30):
        s.p.weapons.melee.block_until = s.world.time + 0.2
        s.step(1)
    assert s.world.splash_stats["blocked"] == 1
    assert s.world.splash_stats["total"] == 0                  # blocked flask NEVER splashes
    assert s.p.hp == balance.PLAYER_MAX_HP
    assert sp.dead                                             # U3 reflected 2x saber damage (240 > 90 HP)


def test_rounds_11_and_14_have_zero_standins():
    for r in (11, 12, 13, 14):
        for diff in ("easy", "hard"):
            for key in balance.ROUNDS[r]["counts"][diff]:
                assert registry.behavior(key) != "stand-in", f"round {r} {diff} creature {key} is still a stand-in"
