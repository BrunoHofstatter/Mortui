"""Slice 17: the lucky chest (doc 06). Pool exclusions, odds per option, small-pool guards, prices, the roll flow
(rolling -> waiting -> taken / disposed / expired), take rules, the menu's pause owner and the move rules
(first move = at most 1 locked door away, doc 06 §5 example). Pure logic."""

from __future__ import annotations

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.mapdata import MapData
from mortui.systems import chest, doors, interact
from mortui.weapons import base as weapons
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60
MUSIC, DINING, TROPHY, RECEPTION, GARDEN, MASTER, TAXIDERMY = 28, 33, 39, 43, 52, 72, 73


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, seed=1042, coins=100_000):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), seed, clock, events)
    w.flow_budget = 100_000
    w.wallet.coins = float(coins)
    w.update(DT)
    return w


def step(w, seconds: float):
    for _ in range(round(seconds / DT)):
        w.clock.advance(DT)
        w.clock.run_steps([DT], w.update)


def at_chest(w, cid=MUSIC):
    """Make `cid` the active chest and stand the player one tile in front of it."""
    if w.chest.active != cid:
        chest.move(w, to=cid, source="test")
    x, y, cw, ch = w.chests[cid].rect
    p = w.player
    p.x, p.y = x + cw / 2, y + ch + 1.0
    return p


def events_of(w, kind, what=None):
    return [e for e in w.events.recent if e.kind == kind and (what is None or e.data.get("what") == what)]


# ---- start & pool ----------------------------------------------------------------------------------
def test_start_chest_is_in_a_start_room(map_data):
    for seed in range(1, 40):
        w = make_world(map_data, seed)
        assert chest.room_name(w, w.chest.active) in balance.CHEST_START_ROOMS
    assert len({make_world(map_data, s).chest.active for s in range(1, 40)}) == 3     # all three come up


def test_pool_never_has_pistol_or_knife_and_skips_owned(map_data):
    w = make_world(map_data)
    p = w.player
    assert "pistol" not in chest.pool_all() and "knife" not in chest.pool_all()
    assert set(chest.pool(p)) == set(chest.pool_all())          # Pistol + Knife owned: nothing chest-only owned
    weapons.give_gun(w, p, "rifle")
    weapons.set_melee(w, p, "hammer")
    assert "rifle" not in chest.pool(p) and "hammer" not in chest.pool(p)
    ex = chest.exclusions(w.chest, p)
    assert ex["rifle"] == "owned" and ex["hammer"] == "owned" and ex["pistol"] == "never in the pool"


def test_no_repeat_only_for_random_rolls(map_data):
    w = make_world(map_data)
    p, st = w.player, w.chest
    st.last_rolled = "sniper"
    assert "sniper" not in chest.candidates(st, p, "normal", ())
    assert "sniper" not in chest.candidates(st, p, "eliminate", ("shotgun", "rifle", "laser"))
    assert "sniper" in chest.candidates(st, p, "pick", ("sniper", "rifle", "laser"))
    assert chest.candidates(st, p, "exact", ("sniper",)) == ["sniper"]


def test_odds_per_option(map_data):
    w = make_world(map_data)
    p, st = w.player, w.chest
    n = len(chest.pool(p))
    normal = chest.odds(st, p, "normal")
    assert len(normal) == n and all(v == pytest.approx(1 / n) for v in normal.values())
    elim = chest.odds(st, p, "eliminate", ("shotgun", "rifle", "laser"))
    assert set(elim) == set(chest.pool(p)) - {"shotgun", "rifle", "laser"}
    assert all(v == pytest.approx(1 / (n - 3)) for v in elim.values())
    pick = chest.odds(st, p, "pick", ("shotgun", "rifle", "laser"))
    assert pick == {k: pytest.approx(1 / 3) for k in ("shotgun", "rifle", "laser")}
    assert chest.odds(st, p, "exact", ("saber",)) == {"saber": 1.0}
    st.last_rolled = "ray_gun"                                       # the no-repeat rule thins random rolls
    assert len(chest.odds(st, p, "normal")) == n - 1


def test_no_repeat_skipped_when_it_would_empty_the_pool(map_data, monkeypatch):
    w = make_world(map_data)
    p, st = w.player, w.chest
    monkeypatch.setattr(balance, "CHEST_NEVER", tuple(k for k in balance.WEAPONS if k != "rifle"))
    st.last_rolled = "rifle"
    assert chest.candidates(st, p, "normal", ()) == ["rifle"]


def test_prices_are_fixed_multiples():
    assert [chest.price(o) for o in chest.OPTIONS] == [700, 1050, 1750, 2800]


def test_choice_rules(map_data):
    w = make_world(map_data)
    p = w.player
    assert chest.choice_problem(p, "normal", ()) is None
    assert chest.choice_problem(p, "pick", ("shotgun", "rifle")) is not None          # needs exactly 3
    assert chest.choice_problem(p, "pick", ("shotgun", "shotgun", "rifle")) is not None
    assert chest.choice_problem(p, "exact", ("pistol",)) is not None                   # never in the pool
    weapons.give_gun(w, p, "rifle")
    assert "owned" in chest.choice_problem(p, "exact", ("rifle",))


# ---- small-pool guards (plan §2.6) -----------------------------------------------------------------
def test_small_pool_disables_options_and_a_refused_roll_keeps_coins_and_uses(map_data, monkeypatch):
    w = make_world(map_data, coins=5000)
    p = at_chest(w)
    monkeypatch.setattr(balance, "CHEST_NEVER", tuple(k for k in balance.WEAPONS
                         if k not in ("shotgun", "hammer", "saber")))
    assert chest.pool(p) == ["shotgun", "hammer", "saber"]
    assert chest.option_problem(p, "eliminate") is not None          # 3 left: removing 3 leaves nothing
    assert chest.option_problem(p, "pick") is None
    assert chest.option_problem(p, "normal") is None
    coins, uses = w.wallet.coins, w.chest.uses
    ok, why = chest.roll(w, p, "eliminate", ("shotgun", "hammer", "saber"))
    assert not ok and "Eliminate" in why
    assert w.wallet.coins == coins and w.chest.uses == uses and w.chest.phase == "idle"
    weapons.give_gun(w, p, "shotgun")
    assert chest.option_problem(p, "pick") is not None               # 2 left
    ok, _ = chest.roll(w, p, "pick", ("shotgun", "hammer", "saber"))
    assert not ok and w.wallet.coins == coins and w.chest.uses == uses


def test_not_enough_coins_is_refused_without_a_use(map_data):
    w = make_world(map_data, coins=699)
    p = at_chest(w)
    ok, _ = chest.roll(w, p, "normal")
    assert not ok and w.wallet.coins == 699 and w.chest.uses == 0
    assert w.interact.refusal[0] == "no_coins"


# ---- roll flow -------------------------------------------------------------------------------------
@pytest.mark.parametrize("option,chosen,cost", [
    ("normal", (), 700), ("eliminate", ("shotgun", "sniper", "rifle"), 1050),
    ("pick", ("shotgun", "sniper", "rifle"), 1750), ("exact", ("saber",), 2800)])
def test_every_option_pays_its_price(map_data, option, chosen, cost):
    w = make_world(map_data, coins=3000)
    p = at_chest(w)
    ok, _ = chest.roll(w, p, option, chosen)
    assert ok and w.wallet.coins == 3000 - cost and w.chest.uses == 1
    got = w.chest.weapon
    if option == "eliminate":
        assert got not in chosen
    elif option in ("pick", "exact"):
        assert got in chosen
    assert w.chest.last_rolled == got


def test_rolling_then_waiting_then_expired(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    chest.roll(w, p, "normal")
    assert w.chest.phase == "rolling"
    step(w, balance.CHEST_ROLL_TIME - 0.1)
    assert w.chest.phase == "rolling"
    step(w, 0.2)
    assert w.chest.phase == "waiting"
    assert interact.prompt(w, p)[0] == "chest_take"
    step(w, balance.CHEST_WEAPON_WAIT - 0.2)
    assert w.chest.phase == "waiting"
    step(w, 0.3)
    assert w.chest.phase == "idle" and events_of(w, "chest", "expire")


def test_exact_is_instant(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    chest.roll(w, p, "exact", ("ray_gun",))
    assert w.chest.phase == "waiting" and w.chest.weapon == "ray_gun"


def test_forced_roll_is_legal_only(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    w.rng.force("chest", "roll", "laser")
    chest.roll(w, p, "normal")
    assert w.chest.weapon == "laser"


# ---- the menu & E / F ------------------------------------------------------------------------------
def test_menu_pauses_and_roll_unpauses(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    assert interact.target(w, p)[0] == "chest" and interact.prompt(w, p)[0] == "chest"
    w.interact.press_queued = True
    step(w, DT)
    assert w.chest.menu_open and "chest" in w.clock.owners
    t = w.time
    step(w, 1.0)                                                     # the clock stands still
    assert w.time == pytest.approx(t)
    chest.roll(w, p, "normal")
    assert not w.chest.menu_open and "chest" not in w.clock.owners
    assert not chest.open_menu(w, p)                                 # not while rolling
    assert interact.target(w, p) is None                             # nothing to do while it cycles


def test_close_menu_costs_nothing(map_data):
    w = make_world(map_data, coins=1000)
    p = at_chest(w)
    chest.open_menu(w, p)
    chest.close_menu(w)
    assert w.wallet.coins == 1000 and w.chest.uses == 0 and not w.clock.paused


def test_locked_chest_says_where_the_active_one_is(map_data):
    w = make_world(map_data)
    at_chest(w, MUSIC)
    p = w.player
    x, y, cw, ch = w.chests[DINING].rect
    p.x, p.y = x - 1.0, y + ch / 2
    assert interact.target(w, p)[0] == "chest_locked"
    assert interact.prompt(w, p)[0] == "chest_locked"
    w.interact.press_queued = True
    step(w, DT)
    key, _t, args = w.interact.refusal
    assert key == "chest_locked" and args["room"] == "Music Room"


def test_f_disposes_only_in_range(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    chest.roll(w, p, "exact", ("shotgun",))
    p.y += 10
    assert not interact.press_f(w, p) and w.chest.phase == "waiting"
    p.y -= 10
    assert interact.press_f(w, p) and w.chest.phase == "idle"


# ---- take rules ------------------------------------------------------------------------------------
def test_take_gun_free_slot_then_replaces_the_held_gun(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    lo = p.weapons
    chest.roll(w, p, "exact", ("rifle",))
    assert chest.take(w, p)
    assert [g.key if g else None for g in lo.slots] == ["pistol", "rifle"]
    rifle = lo.slots[1]
    assert rifle.mag == balance.WEAPONS["rifle"]["magazine"] and rifle.reserve == balance.WEAPONS["rifle"]["reserve"]
    weapons.select(w, p, 0)                                          # hold the Pistol: it gets replaced
    chest.roll(w, p, "exact", ("sniper",))
    assert chest.take(w, p)
    assert [g.key for g in lo.slots] == ["sniper", "rifle"] and lo.held == 0


def test_take_gun_with_full_slots_while_holding_melee_is_refused(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    weapons.give_gun(w, p, "rifle")
    weapons.select(w, p, weapons.MELEE)
    chest.roll(w, p, "exact", ("shotgun",))
    assert not chest.take(w, p)
    assert w.interact.refusal[0] == "hold_gun" and w.chest.phase == "waiting"
    weapons.select(w, p, 1)
    assert chest.take(w, p) and [g.key for g in p.weapons.slots] == ["pistol", "shotgun"]


def test_take_melee_replaces_the_knife(map_data):
    w = make_world(map_data)
    p = at_chest(w)
    chest.roll(w, p, "exact", ("saber",))
    assert chest.take(w, p)
    assert p.weapons.melee.key == "saber" and p.weapons.melee.battery == balance.SABER_BATTERY


# ---- moving ----------------------------------------------------------------------------------------
def test_first_move_example_from_doc_06(map_data):
    """Chest in the Trophy Room, Music, Dining and Trophy unlocked: Music, Dining, Reception Hall, Garden."""
    w = make_world(map_data)
    at_chest(w, TROPHY)
    doors.set_open(w, 2, True)                    # Music <-> Dining
    doors.set_open(w, 3, True)                    # Music <-> Trophy
    cands, rule = chest.move_candidates(w)
    assert "first move" in rule
    assert {chest.room_name(w, c) for c in cands} == {"Music Room", "Dining Room", "Reception Hall", "Garden"}


def test_later_moves_go_anywhere_else(map_data):
    w = make_world(map_data)
    at_chest(w, TROPHY)
    w.chest.moves = 1
    cands, _rule = chest.move_candidates(w)
    assert set(cands) == set(w.chests) - {TROPHY}


def test_moves_after_three_uses_and_is_announced(map_data):
    w = make_world(map_data)
    p = at_chest(w, MUSIC)
    for i in range(3):
        chest.roll(w, p, "exact", (("shotgun", "sniper", "rifle")[i],))
        assert w.chest.active == MUSIC
        chest.dispose(w, p)
    new = w.chest.active
    assert new != MUSIC and w.chest.uses == 0 and w.chest.moves == 1
    assert chest.room_name(w, new) in ("Dining Room", "Trophy Room")    # only Music unlocked: 1 door away
    vis = w.visibility
    assert new in vis.announced and new in vis.map_icon_ids()
    room = chest.room_of(w, new)
    others = [o.id for o in vis.seen_objects if o.id != new and w.map.data.object_room(o) == room]
    assert all(o not in vis.map_icon_ids() for o in others)          # the room's other stations stay hidden
    ann = events_of(w, "announce")
    assert ann and ann[-1].data["key"] == "chest_moved"


def test_uses_count_take_dispose_and_expire(map_data):
    w = make_world(map_data)
    p = at_chest(w, MUSIC)
    chest.roll(w, p, "exact", ("shotgun",))
    chest.take(w, p)
    chest.roll(w, p, "exact", ("hammer",))
    chest.dispose(w, p)
    assert w.chest.active == MUSIC and w.chest.uses == 2
    chest.roll(w, p, "normal")
    assert w.chest.active == MUSIC                                   # moves only once the 3rd is done
    step(w, balance.CHEST_ROLL_TIME + balance.CHEST_WEAPON_WAIT + 0.2)
    assert w.chest.active != MUSIC
