"""Slice 22: the Round 10 boss (doc 04 §9.1, doc 02 §3, plan §2.7). The HP lock (damage can't skip a phase line), the
brood spot rules on a small grid, the big-body field never empty with the player flush against a wall or a pillar,
the director's boss mode (phases release the waves, the cap ignores the brood, untriggered waves dropped), the gate
rules, the queen's immunities, her web shot and modes, the coins she pays, no spiders after round 10. Pure logic."""

from __future__ import annotations

import copy
import math

import pytest

import balance
from mortui.bosses import queen as queen_mod
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import registry as creatures
from mortui.mapdata import MapData
from mortui.systems import boss, combat, doors, status
from mortui.systems import player as player_sys
from mortui.systems import rounds
from mortui.world import flowfield
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
PHASES = balance.BOSSES["spider_queen"]["phases"]


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, difficulty="easy"):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), 1042, clock, events, difficulty=difficulty)
    w.flow_budget = 100_000
    w.events_seen = []
    events.subscribe(lambda ev: w.events_seen.append(ev))
    return w


def steps(w, n=1):
    for _ in range(n):
        w.clock.run_steps(w.clock.advance(DT), w.update)


def fight(map_data, difficulty="easy", god=True):
    """Round 10 begun, the player walked in: locked in with the queen (still dropping)."""
    w = make_world(map_data, difficulty)
    w.player.god = god
    w.rounds.start_round(w.spawn_env, 10)
    w.rounds.skip_break()
    steps(w, 2)
    assert w.boss.state == "waiting"
    boss.enter(w)
    steps(w, 2)
    assert w.boss.state == "fight"
    return w, boss.queen(w)


def _kill_brood(w):
    """Every creature but the queen dies (dev kill), no eggs left."""
    for c in list(w.creatures):
        if not c.dead and not getattr(c, "boss", False):
            creatures.kill(w, c)
    w.boss.eggs.clear()


def whats(w, kind, what):
    return [ev for ev in w.events_seen if ev.kind == kind and ev.data.get("what") == what]


# ==================================================================================================
# HP lock (doc 04 §9.1)
# ==================================================================================================
def test_lock_line_and_allowed_damage_pure():
    assert queen_mod.lock_line(4000, PHASES, 1) == 3000
    assert queen_mod.lock_line(4000, PHASES, 3) == 1000
    assert queen_mod.lock_line(4000, PHASES, 4) == 0
    assert queen_mod.allowed_damage(3100, 5000, 3000) == 100
    assert queen_mod.allowed_damage(3000, 5000, 3000) == 0
    assert queen_mod.allowed_damage(3500, 200, 3000) == 200
    assert queen_mod.allowed_damage(50, float("inf"), 0) == 50
    assert [queen_mod.phase_of(hp, 4000, PHASES) for hp in (4000, 3001, 3000, 1999, 1000, 1)] == [1, 1, 2, 3, 4, 4]


def test_damage_can_never_skip_a_phase_line(map_data):
    w, q = fight(map_data)
    steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)               # the entrance drop is phase 1's summon
    assert q.state != "drop" and not q.invulnerable(w.time)
    seen = []
    for line_phase in (2, 3, 4):
        r = combat.hit_creature(w, q, combat.CreatureHit(10_000, "sniper"))     # one huge hit
        assert q.hp == pytest.approx(q.max_hp * PHASES[line_phase - 1])         # held on the line
        assert r.removed == pytest.approx(q.max_hp * 0.25) and q.phase_due
        steps(w, 1)
        assert q.phase == line_phase and q.state == "summon" and q.invulnerable(w.time)
        r = combat.hit_creature(w, q, combat.CreatureHit(500, "pistol"))        # during the summon: nothing
        assert r.removed == 0 and r.coins == 0 and q.locked_hits
        seen.append(q.phase)
        steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
    assert seen == [2, 3, 4]
    r = combat.hit_creature(w, q, combat.CreatureHit(10_000, "sniper"))         # last phase: no line left
    assert r.killed and q.dead


def test_a_partly_locked_hit_pays_only_what_it_removed_and_she_pays_2000_on_easy(map_data):
    w, q = fight(map_data)
    before = w.wallet.totals.get("hit", 0.0)
    for _ in range(4):
        steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
        for dmg in (333, 333, 333, 5000):                                       # the last one runs into the line
            combat.hit_creature(w, q, combat.CreatureHit(dmg, "pistol"))
        steps(w, 1)
    assert q.dead
    paid = w.wallet.totals.get("hit", 0.0) - before
    brood = sum(ev.data["coins"] for ev in w.events_seen if ev.kind == "hit" and ev.data["target"] != q.id)
    assert paid - brood == pytest.approx(4000 * balance.COINS_PER_HP)


def test_boss_hp_command_respects_the_lock(map_data):
    w, q = fight(map_data)
    steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
    assert boss.set_hp(w, 10) == pytest.approx(3000) and q.phase_due
    steps(w, 1)
    assert q.phase == 2


# ==================================================================================================
# Brood spots (doc 04 §9.1) on a small grid
# ==================================================================================================
def _grid(w, h, blocked=()):
    return [(y * w + x, x + 0.5, y + 0.5) for y in range(h) for x in range(w) if (x, y) not in blocked]


def _first(pool):
    return pool[0]


def test_brood_spots_keep_ring_player_distance_and_spacing():
    cands = _grid(30, 30)
    boss_xy, player = (15.0, 15.0), (15.0, 24.0)
    spots, ring = queen_mod.brood_spots(8, boss_xy, player, cands, (3.0, 8.0), 12.0, 5.0, 2.0, _first)
    assert len(spots) == 8 and ring == 8.0
    for i, (_i, x, y) in enumerate(spots):
        d = math.hypot(x - boss_xy[0], y - boss_xy[1])
        assert 3.0 <= d <= 8.0
        assert math.hypot(x - player[0], y - player[1]) >= 5.0
        for _j, x2, y2 in spots[i + 1:]:
            assert math.hypot(x - x2, y - y2) >= 2.0


def test_brood_ring_grows_when_the_boss_is_cornered():
    # a narrow corridor 2 tiles wide: in the corner the boss stands in there is little room inside 8 tiles
    cands = _grid(40, 2)
    spots, ring = queen_mod.brood_spots(4, (1.0, 1.0), None, cands, (3.0, 8.0), 12.0, 5.0, 2.0, _first)
    assert len(spots) == 4 and 8.0 < ring <= 12.0
    assert all(3.0 <= math.hypot(x - 1.0, y - 1.0) <= ring for _i, x, y in spots)


def test_brood_spots_return_fewer_when_even_the_max_ring_is_full():
    cands = _grid(6, 6)
    spots, ring = queen_mod.brood_spots(10, (3.0, 3.0), None, cands, (2.0, 3.0), 4.0, 5.0, 2.0, _first)
    assert 0 < len(spots) < 10 and ring == 4.0


def test_brood_spots_skip_tiles_near_the_player_and_never_outside_candidates():
    cands = _grid(20, 20, blocked={(x, 10) for x in range(20)})          # a wall row
    spots, _ring = queen_mod.brood_spots(4, (10.0, 6.0), (10.0, 14.0), cands, (3.0, 8.0), 12.0, 5.0, 2.0, _first)
    ok = {(c[1], c[2]) for c in cands}
    assert all((x, y) in ok and y != 10.5 for _i, x, y in spots)


# ==================================================================================================
# The big-body field (plan §2.7)
# ==================================================================================================
def test_clearance_matches_a_brute_force_count():
    rows = ["..........",
            "..#.......",
            "..........",
            "......##..",
            "..........",
            ".........."]
    w, h = len(rows[0]), len(rows)
    walk = bytes(0 if ch == "#" else 1 for row in rows for ch in row)
    clear = flowfield.clearance(walk, w, h, 3)
    for y in range(h):
        for x in range(w):
            if not walk[y * w + x]:
                assert clear[y * w + x] == 0
                continue
            d = 1
            while d < 3 and all(0 <= x + dx < w and 0 <= y + dy < h and walk[(y + dy) * w + x + dx]
                                for dx in range(-d, d + 1) for dy in range(-d, d + 1)):
                d += 1
            assert clear[y * w + x] == d, (x, y)


def test_big_body_field_never_empty_with_the_player_flush_against_a_wall_or_pillar(map_data):
    state = ms.MapState(map_data)
    arena = boss.arena_room(state)
    big = flowfield.BigBody(state, balance.BOSS_FIELD_CLEARANCE)
    mid = map_data.room_label_points()[arena]
    target = flowfield.nearest_valid(big.grid, mid[0], mid[1], 4)
    r = balance.PLAYER_HITBOX_RADIUS
    w = state.width
    spots = []
    blocked_kinds = (ms.WALL_KIND, ms.TALL, ms.LOW, ms.DOOR_CLOSED, ms.PLANK)
    for i, k in enumerate(state.kinds):
        if k != ms.FLOOR or state.rooms[i] != (arena,):
            continue
        tx, ty = i % w, i // w
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if state.kind(tx + dx, ty + dy) in blocked_kinds:
                x = tx + 0.5 + dx * (0.5 - r)                            # the player's edge on the wall
                y = ty + 0.5 + dy * (0.5 - r)
                spots.append((x, y, state.kind(tx + dx, ty + dy)))
    assert any(k == ms.TALL for _x, _y, k in spots) and any(k == ms.WALL_KIND for _x, _y, k in spots)
    tested = 0
    for x, y, _k in spots[::5]:
        root = big.root_for(x, y, balance.BOSS_FIELD_ROOT_SEARCH)
        assert root is not None, (x, y)
        field = big.builder.build_now(root, state.revision)
        assert field.dist[target] >= 0, (x, y)                           # she can always get to you
        tested += 1
    assert tested > 50


# ==================================================================================================
# The director's boss mode (doc 04 §9: phases start the waves)
# ==================================================================================================
def test_round_10_waits_for_the_boss_then_spawns_only_in_the_arena(map_data):
    w, q = fight(map_data)
    d = w.rounds
    assert d.boss_mode and d.boss_due == 1 and d.allowed_rooms == {w.boss.arena}
    steps(w, 30)
    assert d.next_wave == 1                                              # phase 1's wave only
    arena_bars = {bid for bid, obj in w.map.barricades.items() if w.map.data.object_room(obj) == w.boss.arena}
    assert d.last_choice and {b for b, _ in d.last_choice} <= arena_bars


def test_nothing_spawns_before_the_lockin(map_data):
    w = make_world(map_data)
    w.player.god = True
    w.rounds.start_round(w.spawn_env, 10)
    w.rounds.skip_break()
    steps(w, 300)
    assert w.boss.state == "waiting" and w.rounds.next_wave == 0
    assert not [c for c in w.creatures if not c.dead]


def test_brood_ignores_the_alive_cap(map_data):
    w, q = fight(map_data)
    steps(w, round((balance.BOSS_PHASE_INVULN + 0.5) / DT))
    brood = [c for c in w.creatures if getattr(c, "brood", False) and not c.dead]
    assert len(brood) == sum(balance.ROUNDS[10]["boss_waves"]["easy"][0].values())
    env = w.spawn_env
    assert env.cap_count() == env.alive_count() - len(brood) - 1          # not the brood, not the queen


def test_a_dead_boss_drops_the_waves_that_never_started(map_data):
    w, q = fight(map_data)
    steps(w, 5)
    boss.kill_queen(w)
    steps(w, 2)
    d = w.rounds
    assert w.boss.state == "dead" and d.next_wave == len(d.waves)
    assert sum(1 for e in d.entries if e.status == "skipped") == sum(len(wv) for wv in d.waves[1:])


def test_boss_release_with_skip_before_drops_earlier_waves():
    class Env:
        def emit(self, *a, **k):
            pass
    d = rounds.Director("easy")
    env = Env()
    d.waves = [[rounds.Entry(i * 10 + j, "zombie", i) for j in range(2)] for i in range(4)]
    d.entries = [e for wv in d.waves for e in wv]
    d.boss_release(env, 3, skip_before=True)
    assert d.next_wave == 2 and d.boss_due == 3
    assert [e.status for e in d.entries] == ["skipped"] * 4 + ["planned"] * 4


# ==================================================================================================
# Gates (doc 02 §3)
# ==================================================================================================
def test_gates_round_10_opens_and_after_boss_waits_for_the_library(map_data):
    w = make_world(map_data)
    music = doors.find(w, "music", "gate")[0]
    library = doors.find(w, "library", "gate")[0]
    assert not w.map.door_open[music] and not w.map.door_open[library]
    w.player.god = True
    w.rounds.start_round(w.spawn_env, 10)
    steps(w, 2)
    assert not w.map.door_open[music]                                    # not during the break
    w.rounds.skip_break()
    steps(w, 2)
    assert w.map.door_open[music] and not w.map.door_open[library]
    assert [ev for ev in w.events_seen if ev.kind == "announce" and ev.data.get("key") == "gates_open"]
    boss.enter(w)
    steps(w, 2)
    assert not w.map.door_open[music] and not w.map.door_open[library]   # both slam
    assert boss.heaven_closed(w)
    boss.kill_queen(w)
    steps(w, 2)
    assert w.map.door_open[music] and not w.map.door_open[library]       # the Library is still locked
    assert not boss.heaven_closed(w)
    doors.set_all(w, True, kind="door")
    steps(w, 1)
    assert w.map.door_open[library]


# ==================================================================================================
# The queen herself
# ==================================================================================================
def test_queen_is_immune_to_stun_dot_slow_bullets_and_cancels(map_data):
    w, q = fight(map_data)
    steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
    assert not status.stun(w, q, 2.0, "test")
    assert not status.apply_dot(w, q, "bleed", 30, None, "knife")
    q.state, q.windup_start, q.attack_kind = "windup", w.time, "bite"
    combat.hit_creature(w, q, combat.CreatureHit(10, "knife", melee=True, interrupts=True, knockback=3.0,
                                                 direction=(1.0, 0.0)))
    assert q.state == "windup"                                           # no melee weapon cancels her attacks
    assert math.hypot(q.kbx, q.kby) == pytest.approx(combat.knockback_speed(3.0, q.kb_resist))
    assert q.kb_resist >= 0.9


def test_queen_stats_are_fixed_per_difficulty(map_data):
    _w, easy = fight(map_data, "easy")
    _w, hard = fight(map_data, "hard")
    assert easy.max_hp == 4000 and hard.max_hp == 5000
    assert easy.tier_dmg == 1.0 and hard.tier_dmg == pytest.approx(1.2)
    assert easy.stats["armor_pierce"] == 0 and easy.coin_mult == 1.0


def test_web_shot_slows_30_percent_for_2_s_and_leaves_a_web(map_data):
    w, q = fight(map_data)
    steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
    _kill_brood(w)
    p = w.player
    player_sys.teleport(w, p, q.x + 8.0, q.y)
    q.forced_attack = "web"
    webs = len(w.webs)
    for _ in range(120):
        steps(w, 1)
        if "queen web" in p.slows:
            break
    amount, until = p.slows["queen web"]
    assert amount == pytest.approx(0.30) and until - w.time == pytest.approx(2.0, abs=0.05)
    assert len(w.webs) == webs + 1


def test_modes_ranged_with_3_brood_melee_with_fewer_and_no_hugging(map_data):
    w, q = fight(map_data)
    steps(w, round((balance.BOSS_PHASE_INVULN + 0.3) / DT))
    assert q.brood_alive >= 3 and q.mode == "ranged"
    p = w.player
    player_sys.teleport(w, p, q.x + q.hitbox + p.hitbox + 1.0, q.y)      # hugging her
    assert q.melee_mode(p)
    _kill_brood(w)
    steps(w, 1)
    assert q.mode == "melee"


def test_queen_never_wedges_between_the_pillars(map_data):
    """She walks the big-body field across the whole arena (corner to corner, past the pillars) and arrives."""
    w, q = fight(map_data)
    steps(w, round(balance.BOSS_PHASE_INVULN / DT) + 2)
    _kill_brood(w)
    w.rounds.boss_dead(w.spawn_env)                                      # no barricade waves for this walk
    p = w.player
    p.notarget = False
    q.forced_attack = None
    state = w.map
    arena = w.boss.arena
    pillars = [i for i, k in enumerate(state.kinds) if k == ms.TALL and state.rooms[i] == (arena,)]
    xs = [i % state.width for i in pillars]
    ys = [i // state.width for i in pillars]
    corners = [(min(xs) - 6, min(ys) - 6), (max(xs) + 6, max(ys) + 6), (min(xs) - 6, max(ys) + 6)]
    for cx, cy in corners:
        player_sys.teleport(w, p, cx + 0.5, cy + 0.5)
        for _ in range(int(12 / DT)):
            steps(w, 1)
            if q.edge_distance(p) <= q.bstats["bite"]["range"] + 0.5:
                break
        assert q.edge_distance(p) <= q.bstats["bite"]["range"] + 0.5, (cx, cy, q.x, q.y, q.steer)


# ==================================================================================================
# Load checks (doc 04 §9.1: no spiders after round 10)
# ==================================================================================================
def test_no_spiders_after_round_10_load_check():
    assert balance.check_bosses() == []
    ns = balance.check_bosses.__globals__                                # the namespace balance.py ran in
    old = ns["ROUNDS"]
    rounds_copy = copy.deepcopy(old)
    rounds_copy[12]["counts"]["easy"]["spider"] = 3
    ns["ROUNDS"] = rounds_copy
    try:
        errors = balance.check_bosses()
    finally:
        ns["ROUNDS"] = old
    assert any("round 12" in e and "spider" in e for e in errors)
