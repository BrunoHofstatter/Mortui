"""Slice 4: the shared "shot hits creature" function, coins, hitscan, the knife, reloads, switching, the
click buffer, and the firing lane's numbers. Pure: a real World on a small hand-made map, no pygame."""

import math

import pytest

import balance
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.creatures import dummy as dummy_mod
from mortui.devmode.lane import Lane, coins_text
from mortui.mapdata import MapData
from mortui.systems import combat, economy
from mortui.weapons import base as wb
from mortui.weapons import hitscan, melee
from mortui.world.mapstate import MapState
from mortui.world.world import World

STEP = 1 / 60
ROOM = [
    "########################################",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa#",
    "########################################",
]


class Sim:
    def __init__(self, rows=None, start=(4, 4)):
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
        self.world = World(MapState(data), 7, self.clock, self.events)
        self.p = self.world.player
        self.lane = Lane()
        self.events.subscribe(self.lane.on_event)

    @property
    def now(self):
        return self.clock.now

    def step(self, n=1):
        for _ in range(n):
            self.clock.run_steps(self.clock.advance(STEP), self.world.update)

    def run(self, seconds):
        self.step(round(seconds / STEP))

    def face(self, x, y):
        self.p.forced_aim = (x, y)
        self.step()

    def dummy(self, x, y, **kw):
        return dummy_mod.spawn(self.world, x, y, **kw)

    def texts(self, kind, what=None):
        return [e.text for e in self.log if e.kind == kind and (what is None or e.data.get("what") == what)]


# ---- coins (doc 11 §1.1) -------------------------------------------------------------------------
def test_coin_rule_pays_for_hp_removed_and_overkill_pays_nothing():
    assert economy.hit_coins(100, 25) == (25, 12.5)
    assert economy.hit_coins(10, 25) == (10, 5.0)              # killing hit: only what was left
    assert economy.hit_coins(0, 25) == (0, 0.0)
    assert economy.hit_coins(100, 25, 0.4) == (25, 5.0)        # coin_mult (Bats)
    assert economy.hit_coins(float("inf"), 25) == (25, 12.5)   # infinite lane dummy


def test_four_pistol_hits_kill_a_100_hp_dummy_for_12_5_x4():
    s = Sim()
    d = s.dummy(12, 4.5, respawn=False)
    s.face(d.x, d.y)
    s.p.weapons.forced_trigger = "spam"
    s.run(1.3)
    assert d.dead
    coins = [e.amount for e in s.world.wallet.ledger if e.reason == "hit"]
    assert coins == [12.5] * 4
    assert s.world.wallet.coins == balance.STARTING_COINS + 50
    assert s.lane.kills[-1].hits == 4 and coins_text(s.lane.kills[-1].coins) == "12.5 x4"
    assert s.lane.kills[-1].time == pytest.approx(3 * wb.interval("pistol"), abs=1e-6)
    assert len(s.texts("kill")) == 1


def test_overkill_hit_pays_only_the_hp_left():
    s = Sim()
    d = s.dummy(12, 4.5, hp=60, respawn=False)
    s.face(d.x, d.y)
    s.p.weapons.forced_trigger = "spam"
    s.run(1.0)
    coins = [e.amount for e in s.world.wallet.ledger if e.reason == "hit"]
    assert coins == [12.5, 12.5, 5.0]
    assert any("overkill" in t for t in s.texts("hit"))


def test_hit_log_line_holds_the_whole_calculation():
    s = Sim()
    d = s.dummy(12, 4.5)
    s.face(d.x, d.y)
    wb.press_fire(s.world, s.p)
    s.step()
    line = s.texts("hit")[0]
    assert line == f"pistol -> dummy#{d.id}: 25 dmg, hp 100->75, coins +12.5 (x1)"


def test_dev_coins_are_marked_dev_and_not_income():
    s = Sim()
    economy.set_coins(s.world, 5000)
    assert s.world.wallet.coins == 5000 and s.world.wallet.earned == 0
    assert s.world.wallet.ledger[-1].reason == "dev"
    assert economy.spend(s.world, 500, "test door") and s.world.wallet.spent == 500
    assert not economy.spend(s.world, 10_000, "too much") and s.world.wallet.coins == 4500
    assert economy.shown(49.9999999999) == 50 and economy.shown(212.5) == 212


# ---- hitscan (doc 05 §2) -------------------------------------------------------------------------
def test_ray_stops_at_tall_obstacles_and_passes_low_ones():
    rows = [r for r in ROOM]
    rows[4] = "#aaaaaaa+aaaaaaOaaaaaaaaaaaaaaaaaaaaaaa#"
    s = Sim(rows)
    m = s.world.map
    # from x 4.5 along +x: `+` at 8 lets it pass, `O` at 15 stops it at its left face
    assert hitscan.ray_tiles(m.blocks_shots, 4.5, 4.5, 1, 0, 30) == pytest.approx(15 - 4.5)
    # walls stop it
    assert hitscan.ray_tiles(m.blocks_shots, 4.5, 4.5, -1, 0, 30) == pytest.approx(3.5)


def test_shots_never_reach_past_the_range():
    s = Sim()
    m = s.world.map
    assert hitscan.ray_tiles(m.blocks_shots, 1.5, 4.5, 1, 0, 10) == 10


def test_ray_circle_entry_and_misses():
    assert hitscan.ray_circle(0, 0, 1, 0, 5, 0, 1) == pytest.approx(4)
    assert hitscan.ray_circle(0, 0, 1, 0, 5, 2, 1) is None          # passes beside it
    assert hitscan.ray_circle(0, 0, 1, 0, -5, 0, 1) is None         # behind
    assert hitscan.ray_circle(0, 0, 1, 0, 0.5, 0, 1) == 0.0         # starts inside


def test_a_shot_hits_the_nearest_creature_only_without_pierce():
    s = Sim()
    near = s.dummy(10, 4.5)
    far = s.dummy(14, 4.5)
    s.face(far.x, far.y)
    wb.press_fire(s.world, s.p)
    s.step()
    assert near.hp == 75 and far.hp == 100


def test_a_creature_behind_a_wall_is_not_hit():
    rows = [r for r in ROOM]
    for y in range(1, 8):
        rows[y] = rows[y][:10] + "#" + rows[y][11:]
    s = Sim(rows)
    d = s.dummy(14, 4.5)
    s.face(d.x, d.y)
    wb.press_fire(s.world, s.p)
    s.step()
    assert d.hp == 100
    assert "wall" in s.texts("weapon", "shot")[0]


def test_guns_never_hit_creatures_inside_a_barricade_but_melee_does():
    s = Sim()
    d = s.dummy(6, 4.5)
    d.in_closet = True
    assert not combat.can_hit(d, combat.CreatureHit(25, "pistol"))
    assert combat.can_hit(d, combat.CreatureHit(15, "knife", melee=True))
    assert combat.hit_creature(s.world, d, combat.CreatureHit(25, "pistol")) is None
    assert d.hp == 100


# ---- firing, timers, buffer (doc 01 §7, doc 05 §2) -----------------------------------------------
def test_pistol_burst_over_a_magazine_on_an_infinite_dummy():
    s = Sim()
    d = s.dummy(12, 4.5, hp=float("inf"))
    s.p.forced_aim = (d.x, d.y)
    s.p.weapons.forced_trigger = "spam"
    mag = balance.WEAPONS["pistol"]["magazine"]
    s.run((mag - 1) * wb.interval("pistol") + STEP)
    streak = s.lane.burst("pistol")
    assert streak.hits == mag
    assert streak.burst() == pytest.approx(25 / wb.interval("pistol"), abs=1e-6)        # doc 05 §5.2
    assert s.p.weapons.slots[0].mag == 0


def test_fire_schedule_stays_exact_at_4x_timescale():
    s = Sim()
    d = s.dummy(12, 4.5, hp=float("inf"))
    s.face(d.x, d.y)
    s.clock.set_timescale(4)
    s.p.weapons.forced_trigger = "spam"
    s.run(0.5)                                     # 2 s of game time
    assert s.lane.burst("pistol").burst() == pytest.approx(25 / wb.interval("pistol"), abs=1e-6)


def test_knife_burst_matches_its_cooldown():
    s = Sim()
    d = s.dummy(6.6, 4.5, hp=float("inf"), pinned=True)
    s.face(d.x, d.y)
    wb.toggle_melee(s.world, s.p)
    s.p.weapons.forced_trigger = "spam"
    s.run(8.5)
    streak = s.lane.burst("knife")
    assert streak.hits == 5
    assert streak.burst() == pytest.approx(15 / 2.0, abs=1e-6)  # doc 05 §5.3: 7.5


def test_click_buffer_remembers_an_early_click():
    balance.WEAPONS["test_semi"] = dict(balance.WEAPONS["pistol"], fire_mode="semi", fire_interval=0.5)
    try:
        s = Sim()
        wb.give_gun(s.world, s.p, "test_semi")
        s.run(0.2)                                 # switch done
        wb.press_fire(s.world, s.p)
        s.step()
        gun = s.p.weapons.held_weapon()
        assert gun.shots == 1
        ready = gun.next_fire
        # A click 0.3 s before ready: too early, dropped.
        s.step(round((ready - 0.3 - s.now) / STEP))
        wb.press_fire(s.world, s.p)
        s.run(0.4)
        assert gun.shots == 1
        wb.press_fire(s.world, s.p)                # ready long ago: fires at once
        s.step()
        assert gun.shots == 2
        # A click 0.08 s before ready: remembered, fires the moment it is ready.
        ready = gun.next_fire
        s.step(round((ready - 0.08 - s.now) / STEP))
        wb.press_fire(s.world, s.p)
        fired_at = None
        for _ in range(20):
            s.step()
            if gun.shots == 3:
                fired_at = s.now
                break
        assert fired_at == pytest.approx(ready, abs=STEP + 1e-9)
        # Semi-auto: holding the button doesn't fire again.
        wb.set_trigger(s.p, True)
        s.p.intent.fire = True
        s.run(1.0)
        assert gun.shots == 3
    finally:
        del balance.WEAPONS["test_semi"]


def test_fire_interval_counts_while_holstered():
    s = Sim()
    d = s.dummy(12, 4.5, hp=float("inf"))
    s.face(d.x, d.y)
    wb.press_fire(s.world, s.p)
    s.step()
    gun = s.p.weapons.slots[0]
    ready = gun.next_fire
    wb.toggle_melee(s.world, s.p)
    s.run(wb.interval("pistol") + STEP)
    wb.toggle_melee(s.world, s.p)
    assert s.now > ready
    s.run(balance.WEAPON_SWITCH_TIME - balance.CLICK_BUFFER + STEP)
    wb.press_fire(s.world, s.p)
    s.run(balance.CLICK_BUFFER + STEP)       # only the switch time is waited
    assert gun.shots == 2


def test_knife_cooldown_counts_while_holding_a_gun():
    s = Sim()
    wb.toggle_melee(s.world, s.p)
    s.run(0.2)
    wb.press_fire(s.world, s.p)
    s.step()
    m = s.p.weapons.melee
    assert m.swings == 1
    wb.toggle_melee(s.world, s.p)                  # to the pistol
    s.run(2.0)
    wb.toggle_melee(s.world, s.p)                  # back: swings right after the switch time
    s.run(balance.WEAPON_SWITCH_TIME - balance.CLICK_BUFFER + STEP)
    wb.press_fire(s.world, s.p)
    s.run(balance.CLICK_BUFFER + STEP)
    assert m.swings == 2


def test_no_shooting_while_sprinting_and_auto_resumes():
    s = Sim()
    d = s.dummy(20, 4.5, hp=float("inf"))
    s.face(d.x, d.y)
    wb.give_gun(s.world, s.p, "rifle", slot=0)
    s.p.forced_move = (0, 1, True)                 # sprinting sideways
    s.p.weapons.forced_trigger = "on"
    s.run(0.5)
    assert s.p.weapons.slots[0].shots == 0
    s.p.forced_move = None
    s.run(0.3)
    assert s.p.weapons.slots[0].shots > 0


def test_switch_time_and_empty_slots():
    s = Sim()
    lo = s.p.weapons
    assert not wb.select(s.world, s.p, 1)          # slot 2 empty: nothing
    assert not wb.select(s.world, s.p, 0)          # already held: nothing
    assert wb.toggle_melee(s.world, s.p) and lo.held == wb.MELEE
    assert lo.switch_end == pytest.approx(s.now + balance.WEAPON_SWITCH_TIME)
    assert wb.toggle_melee(s.world, s.p) and lo.held == 0
    assert wb.cycle(s.world, s.p, 1) is False      # one gun: the wheel does nothing


# ---- reloads (doc 01 §7) -------------------------------------------------------------------------
def test_empty_click_starts_a_reload_and_reload_continues_while_holstered():
    s = Sim()
    gun = s.p.weapons.slots[0]
    gun.mag = 0
    wb.press_fire(s.world, s.p)
    s.step()
    assert gun.reloading
    end = gun.reload_end
    wb.toggle_melee(s.world, s.p)                  # holster it: the reload keeps going
    s.run(balance.RELOAD_TIME_DEFAULT + 0.05)
    assert not gun.reloading and gun.mag == 13 and gun.reserve == 277
    assert s.now >= end
    assert s.p.weapons.held == wb.MELEE


def test_reload_never_starts_by_itself_and_r_needs_a_gun_in_hand():
    s = Sim()
    gun = s.p.weapons.slots[0]
    gun.mag = 0
    wb.toggle_melee(s.world, s.p)
    s.run(1.0)
    assert not gun.reloading                       # holstering an empty gun doesn't reload it
    assert wb.press_reload(s.world, s.p) == "no gun in your hands"
    wb.toggle_melee(s.world, s.p)
    assert wb.press_reload(s.world, s.p) is None and gun.reloading
    assert wb.press_reload(s.world, s.p) == "already reloading"


def test_reload_is_not_cancelled_by_shooting_and_no_reserve_means_dry():
    s = Sim()
    gun = s.p.weapons.slots[0]
    gun.mag = 3
    wb.press_reload(s.world, s.p)
    s.p.weapons.forced_trigger = "spam"
    s.run(0.6)
    assert gun.reloading and gun.mag == 3          # no shots during the reload
    s.p.weapons.forced_trigger = None
    s.run(1.0)
    assert gun.mag == 13 and gun.reserve == 290 - 10
    gun.mag, gun.reserve = 0, 0
    wb.press_fire(s.world, s.p)
    s.step()
    assert not gun.reloading
    assert any("click, empty" in t for t in s.texts("weapon", "dry"))


def test_fill_all_ends_running_reloads():
    s = Sim()
    gun = s.p.weapons.slots[0]
    gun.mag = 2
    wb.press_reload(s.world, s.p)
    wb.fill_all(s.world, s.p, "max ammo")
    assert not gun.reloading and gun.mag == 13 and gun.reserve == 290


# ---- knife (doc 01 §6) ---------------------------------------------------------------------------
def test_knife_arc_and_reach():
    # reach is edge-to-edge (doc 03 §4): player_r (0.6) + reach (1.6) + creature_r (0.8) = 3.0 center-to-center
    assert melee.in_arc(0, 0, 0, 90, 1.6, 2.9, 0, 0.8, origin_r=0.6)
    assert not melee.in_arc(0, 0, 0, 90, 1.6, 3.1, 0, 0.8, origin_r=0.6)
    assert not melee.in_arc(0, 0, 0, 90, 1.6, -1.5, 0, 0.8, origin_r=0.6)     # behind
    assert melee.in_arc(0, 0, 0, 90, 1.6, 1.8, 1.8, 0.8, origin_r=0.6)        # 45 degrees: on the arc's edge


class _Target:
    def __init__(self, cid, x, y, r):
        self.id, self.x, self.y, self.hitbox = cid, x, y, r


def test_knife_never_reaches_through_a_wall():
    rows = [r for r in ROOM]
    for y in range(1, 8):
        rows[y] = rows[y][:6] + "#" + rows[y][7:]
    walled = MapState_from(rows)
    open_room = MapState_from(ROOM)
    target = _Target(1, 7.85, 5.0, 0.9)                 # edge 1.55 tiles from (5.4, 5.0): in reach
    assert melee.targets(open_room.blocks_melee, [target], 5.4, 5.0, 0.0, 90, 1.6) == [target]
    assert melee.targets(walled.blocks_melee, [target], 5.4, 5.0, 0.0, 90, 1.6) == []
    # ... and through the real swing: a dummy right behind the wall is never hit
    s = Sim(rows, start=(3, 4))
    d = s.dummy(7.9, 5.0, pinned=True)
    s.p.x, s.p.y = 5.4, 5.0
    s.face(d.x, d.y)
    wb.toggle_melee(s.world, s.p)
    s.run(0.2)
    wb.press_fire(s.world, s.p)
    s.run(0.3)
    assert s.p.weapons.melee.swings == 1 and d.hp == 100


def test_melee_reaches_over_low_obstacles():
    rows = [r for r in ROOM]
    rows[5] = rows[5][:6] + "+" + rows[5][7:]
    m = MapState_from(rows)
    target = _Target(1, 7.85, 5.5, 0.9)
    assert melee.targets(m.blocks_melee, [target], 5.4, 5.5, 0.0, 90, 1.6) == [target]


def MapState_from(rows):
    data = MapData(len(rows[0]), len(rows))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            data.set(x, y, ch)
    data.add_room("Test Room")
    return MapState(data)


def test_knife_hits_several_once_each_with_knockback_and_coins():
    s = Sim()
    a = s.dummy(6.9, 3.9)
    b = s.dummy(6.9, 5.6)
    s.face(8, 4.75)
    wb.toggle_melee(s.world, s.p)
    s.run(0.2)
    before = (a.x, b.x)
    wb.press_fire(s.world, s.p)
    s.step()
    assert a.hp == 100                              # the hit lands after hit_delay
    s.run(0.15)
    assert a.hp == 85 and b.hp == 85
    assert [e.amount for e in s.world.wallet.ledger if e.reason == "hit"] == [7.5, 7.5]
    s.run(0.5)
    assert a.x > before[0] and b.x > before[1]      # pushed away from the player


def test_knockback_distance_follows_kb_resist():
    assert combat.knockback_speed(3.0, 0.0) == pytest.approx(3.0 * balance.CREATURE_KNOCKBACK_DECAY)
    assert combat.knockback_speed(3.0, 0.5) == pytest.approx(1.5 * balance.CREATURE_KNOCKBACK_DECAY)
    assert combat.knockback_speed(3.0, 1.0) == 0


# ---- lane ----------------------------------------------------------------------------------------
def test_lane_streak_breaks_on_a_long_gap():
    lane = Lane(interval_of=lambda w: 0.2)
    for i in range(5):
        lane.add_hit(i * 0.2, 1, "pistol", 25, 25, 12.5, False)
    lane.add_hit(5.0, 1, "pistol", 25, 25, 12.5, False)          # after a reload
    assert lane.burst("pistol").hits == 5                          # the finished streak stays shown
    assert lane.burst("pistol").burst() == pytest.approx(125)
    assert coins_text([12.5, 12.5, 7.5]) == "12.5 x2 + 7.5"


def test_dummy_stands_up_again():
    s = Sim()
    d = s.dummy(12, 4.5, hp=25)
    s.face(d.x, d.y)
    wb.press_fire(s.world, s.p)
    s.step()
    assert d.dead
    s.run(balance.DUMMY_RESPAWN_TIME + 0.05)
    assert not d.dead and d.hp == 25 and d.lives == 2


def test_refresh_clamps_magazine_after_balance_reload():
    s = Sim()
    gun = s.p.weapons.slots[0]
    assert gun.mag == balance.WEAPONS["pistol"]["magazine"]
    old = balance.WEAPONS["pistol"]["magazine"]
    try:
        balance.WEAPONS["pistol"]["magazine"] = 6
        wb.refresh(s.p)
        assert gun.mag == 6
    finally:
        balance.WEAPONS["pistol"]["magazine"] = old


def test_dummy_command_defaults_work_through_registry():
    from mortui.core.commands import Registry

    class Ctx:
        def __init__(self, world):
            self._world = world
        def require_world(self):
            return self._world

    s = Sim()
    reg = Registry()
    dummy_mod.register_commands(reg)
    out = reg.run("dummy hp=100 dist=5 angle=0", Ctx(s.world))
    assert len(s.world.creatures) == 1
    d = s.world.creatures[0]
    assert d.hp == 100 and d.coin_mult == 1.0 and d.kb_resist == 0.0 and out
