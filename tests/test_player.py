"""Slice 3: the player (systems/player.py) and damage to the player (systems/combat.py). Pure: no pygame."""

import math

import pytest

import balance
from mortui.mapdata import MapData
from mortui.systems import combat
from mortui.systems import player as ps
from mortui.systems.combat import Hit
from mortui.world.mapstate import MapState

STEP = 1 / 60


class FakeWorld:
    """Just what systems/player.py reads: map, time, emit."""

    def __init__(self, rows=None):
        rows = rows or [
            "############",
            "#aaaaaaaaaa#",
            "#aaaaaaaaaa#",
            "#aaaaaaaaaa#",
            "#aaaaaaaaaa#",
            "#aaaaaaaaaa#",
            "############",
        ]
        data = MapData(len(rows[0]), len(rows))
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                data.set(x, y, ch)
        data.add_room("Test Room")
        data.add_object("player_start", 5, 2)
        self.map = MapState(data)
        self.time = 0.0
        self.events = []
        self.player = ps.create(self)

    def emit(self, kind, text, **data):
        self.events.append((kind, text, data))

    def step(self, n=1, dt=STEP):
        for _ in range(n):
            self.time += dt
            ps.update(self, self.player, dt)

    def texts(self, kind):
        return [t for k, t, _d in self.events if k == kind]


# ---- armor (doc 01 §4) ---------------------------------------------------------------------------
@pytest.mark.parametrize("defense, reduction", [(0, 0.0), (4, 0.12), (12, 0.36), (20, 0.60)])
def test_armor_formula_table(defense, reduction):
    assert combat.reduction(defense) == pytest.approx(reduction)


def test_full_sets():
    assert sum(balance.ARMOR_WEAK.values()) == 12 and sum(balance.ARMOR_STRONG.values()) == 20


def test_pierce_is_applied_before_the_cap():
    # 30 defense would be 90% -> capped at 60%. With pierce 0.5 the effective defense is 15 -> 45%,
    # not "60% x 0.5 = 30%" (pierce after the cap).
    assert combat.reduction(30, 0.5) == pytest.approx(0.45)
    assert combat.reduction(20, 0.35) == pytest.approx(13 * 0.03)
    assert combat.reduction(20, 1.0) == 0.0
    assert combat.final_damage(Hit(10, pierce=0.3), 20) == pytest.approx(10 * (1 - 14 * 0.03))


def test_one_hit_per_frame_keeps_the_biggest_after_armor():
    big_raw = Hit(5.0, "a")                     # 5 x 0.4 = 2.0 with 20 defense
    piercing = Hit(4.0, "b", pierce=1.0)        # 4 x 1.0 = 4.0
    assert combat.pick_hit([big_raw, piercing], 20) is piercing
    assert combat.pick_hit([big_raw, piercing], 0) is big_raw
    tie_a, tie_b = Hit(3.0, "a"), Hit(3.0, "b")
    assert combat.pick_hit([tie_a, tie_b], 0) is tie_a
    assert combat.pick_hit([], 0) is None


def test_queued_hits_in_one_step_apply_only_the_biggest():
    w = FakeWorld()
    p = w.player
    ps.queue_hit(p, Hit(3.0, "a"))
    ps.queue_hit(p, Hit(5.0, "b"))
    ps.queue_hit(p, Hit(4.0, "c"))
    w.step()
    assert p.hp == pytest.approx(15.0)
    assert sum("dropped" in t for t in w.texts("hurt")) == 2


# ---- HP display and death ------------------------------------------------------------------------
@pytest.mark.parametrize("hp, hearts", [(20, 5), (14, 3.5), (13.2, 3.5), (13.0, 3.25), (0.1, 0.25),
                                        (0.0009, 0), (0, 0), (16.01, 4.25),
                                        (16.0000000001, 4)])   # float noise is not a quarter heart
def test_heart_display_rounds_up_to_a_quarter(hp, hearts):
    assert ps.display_hearts(hp) == hearts


def test_death_epsilon_counts_as_zero():
    w = FakeWorld()
    p = w.player
    ps.set_hp(w, p, 1.0005)
    ps.damage(w, p, Hit(1.0))                   # leaves 0.0005 < DEATH_EPSILON
    assert p.dead and p.hp == 0.0
    assert any("died" in t for t in w.texts("player"))


def test_damage_6_shows_14_hp_and_3_5_hearts():
    w = FakeWorld()
    ps.damage(w, w.player, Hit(6.0))
    assert w.player.hp == 14 and ps.display_hearts(w.player.hp) == 3.5


def test_god_and_buddha():
    w = FakeWorld()
    p = w.player
    p.god = True
    ps.damage(w, p, Hit(50.0))
    assert p.hp == 20 and not p.dead and "god" in w.texts("hurt")[-1]
    p.god, p.buddha = False, True
    w.time += 1
    ps.damage(w, p, Hit(50.0))
    assert p.hp == 1.0 and not p.dead


# ---- invulnerability and knockback (doc 01 §5) ---------------------------------------------------
def test_invulnerability_blocks_damage_and_knockback_for_0_2_s():
    w = FakeWorld()
    p = w.player
    ps.damage(w, p, Hit(2.0, origin=(p.x + 1, p.y)))
    p.kbx = p.kby = 0.0
    w.step(6)                                   # 0.1 s later: still invulnerable
    ps.damage(w, p, Hit(2.0, origin=(p.x + 1, p.y)))
    assert p.hp == 18 and p.kbx == 0.0
    w.step(7)                                   # past 0.2 s
    ps.damage(w, p, Hit(2.0))
    assert p.hp == 16


def test_knockback_pushes_away_slows_down_and_is_capped():
    w = FakeWorld()
    p = w.player
    x0 = p.x
    ps.damage(w, p, Hit(1.0, origin=(p.x + 1, p.y)))       # attacker on the right
    assert p.kbx == pytest.approx(-balance.HIT_KNOCKBACK) and p.kby == 0
    w.step(3)
    assert p.x < x0 and abs(p.kbx) < balance.HIT_KNOCKBACK  # pushed left, slowing down
    w.step(120)
    assert p.kbx == 0.0                                     # stopped
    kx, ky = ps.add_push(balance.HIT_KNOCKBACK_MAX, 0.0, 1.0, 0.0, balance.HIT_KNOCKBACK)
    assert math.hypot(kx, ky) == pytest.approx(balance.HIT_KNOCKBACK_MAX)


# ---- regen (doc 01 §3) ---------------------------------------------------------------------------
def test_regen_pulse_times_10_11_5_13():
    w = FakeWorld()
    p = w.player
    ps.damage(w, p, Hit(19.5))                  # almost dead at t = 0
    pulses = []
    hp = p.hp
    for _ in range(int(20 / STEP)):
        w.step()
        if p.hp > hp:
            pulses.append(round(w.time, 3))
            hp = p.hp
    assert pulses == pytest.approx([10.0, 11.5, 13.0, 14.5, 16.0], abs=STEP)
    assert p.hp == 20                           # a pulse never goes above max


def test_regen_starts_at_exactly_10_s_after_the_last_damage():
    hp, nxt, n = ps.regen_step(14, 20, 9.999, 10.0)
    assert n == 0 and hp == 14
    hp, nxt, n = ps.regen_step(14, 20, 10.0 - 1e-9, 10.0)  # float sums like 9.9999999 count
    assert n == 1 and hp == 18 and nxt == pytest.approx(11.5)


def test_damage_resets_the_regen_timer():
    w = FakeWorld()
    p = w.player
    ps.damage(w, p, Hit(6.0))
    w.step(int(9 / STEP))
    ps.damage(w, p, Hit(1.0))                   # at 9 s: the 10 s start over
    w.step(int(9.5 / STEP))
    assert p.hp == 13                           # no pulse yet (18.5 s, next at 19 s)
    w.step(int(0.6 / STEP))
    assert p.hp == 17


def test_regen_never_banks_up_while_full():
    hp, nxt, n = ps.regen_step(20, 20, 100.0, 5.0)
    assert n == 0 and nxt == 100.0
    hp, nxt, n = ps.regen_step(10, 20, 100.0, nxt)          # HP lowered by a command: one pulse now
    assert n == 1 and hp == 14


# ---- movement (doc 01 §2) ------------------------------------------------------------------------
def test_reaches_full_speed_fast_and_diagonals_are_normalized():
    w = FakeWorld()
    p = w.player
    ps.set_intent(p, ps.Intent(1, 0))
    w.step(int(balance.PLAYER_ACCEL_TIME / STEP) + 1)
    assert p.speed == pytest.approx(balance.PLAYER_SPEED)
    ps.set_intent(p, ps.Intent(1, 1))
    w.step(10)
    assert p.speed == pytest.approx(balance.PLAYER_SPEED)
    ps.set_intent(p, ps.Intent(0, 0))           # opposite keys cancel -> no move
    w.step(int(balance.PLAYER_DECEL_TIME / STEP) + 1)
    assert p.speed == 0


def test_sprint_only_while_moving():
    w = FakeWorld()
    p = w.player
    ps.set_intent(p, ps.Intent(0, 0, sprint=True))
    w.step(5)
    assert p.state == "idle"
    ps.set_intent(p, ps.Intent(0, 1, sprint=True))
    w.step(5)
    assert p.state == "sprint" and p.speed == pytest.approx(balance.PLAYER_SPEED * balance.SPRINT_MULTIPLIER)


def test_walls_hold_at_4x_timescale_and_after_a_spike():
    w = FakeWorld()
    p = w.player
    p.facing = 0
    ps.set_intent(p, ps.Intent(1, -0.4, sprint=True))
    for _ in range(200):                        # DT_CAP steps: what 4x and `spike 2` produce
        w.step(dt=balance.DT_CAP)
        ps.damage(w, p, Hit(0.01, origin=(p.x - 0.5, p.y + 0.5)))   # pushes into the corner too
        assert 1 + p.hitbox - 1e-6 <= p.x <= 11 - p.hitbox + 1e-6
        assert 1 + p.hitbox - 1e-6 <= p.y <= 6 - p.hitbox + 1e-6
    assert not w.texts("error")


def test_facing_follows_the_aim():
    w = FakeWorld()
    p = w.player
    ps.set_intent(p, ps.Intent(aim=(p.x, p.y + 3)))
    w.step()
    assert p.facing == pytest.approx(math.pi / 2)


def test_teleport_lands_on_a_free_spot():
    w = FakeWorld()
    p = w.player
    x, y = ps.teleport(w, p, 0.5, 0.5)          # inside the corner wall
    assert (x, y) == (2.5, 2.5)
    assert ps.room_names_at(w, x, y) == ["Test Room"]


def test_tp_target_parsing():
    assert ps.parse_tp(None, "12 30.5") == ("xy", 12.0, 30.5)
    assert ps.parse_tp(None, "#49") == ("object", 49)
    assert ps.parse_tp(None, "lib") == ("room", "Library")          # from the real map's room names
    assert ps.parse_tp(None, "music") == ("room", "Music Room")
    with pytest.raises(Exception):
        ps.parse_tp(None, "libary room x")


def test_noclip_off_inside_a_wall_moves_to_a_free_spot():
    w = FakeWorld()
    p = w.player
    ps.set_noclip(w, p, True)
    ps.set_intent(p, ps.Intent(0, -1))
    w.step(60)                                  # walks up into the wall
    assert p.y < 1.0
    ps.set_noclip(w, p, False)
    w.step()
    assert not w.texts("error") and p.y >= 1 + p.hitbox - 1e-6
