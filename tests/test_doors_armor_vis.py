"""Slice 8: doors, armor stations, room visibility, seen icons, interaction priority & press-only E. Pure logic."""

from __future__ import annotations

import math

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.data import texts
from mortui.mapdata import MapData
from mortui.systems import armor, barricades, doors, economy, interact, player as player_sys, spawner
from mortui.weapons import hitscan
from mortui.world import mapstate as ms
from mortui.world.world import World

DT = 1 / 60


@pytest.fixture(scope="module")
def map_data():
    return MapData.load(paths.map_base(balance.MAP_NAME))


def make_world(map_data, seed=1042):
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(map_data), seed, clock, events)
    w.flow_budget = 100_000          # finish flow rebuilds in one step for pure-logic tests
    w.update(DT)                     # first visibility snap + initial flow build
    return w


def _letter(w, name: str) -> str:
    return next(k for k, r in w.map.data.rooms.items() if r.name == name)


def _step(w, n: int = 1):
    for _ in range(n):
        w.clock.advance(DT)
        w.clock.run_steps([DT], w.update)


# ---- prices (doc 11 §4.1, §4.4) ------------------------------------------------------------------
def test_door_prices_by_tier(map_data):
    assert economy.door_price(0) == 500
    assert economy.door_price(1) == 675
    assert economy.door_price(2) == 875
    assert economy.door_price(3) == 1175
    for bad in (-1, 4, "x", None):
        with pytest.raises(ValueError):
            economy.door_price(bad)
    # All 11 buyable doors on the mansion total 8,750 (doc 11 §4.1)
    buyable = [o for o in map_data.objects if o.type == "door"]
    assert len(buyable) == 11
    assert sum(economy.door_price(o.props["tier"]) for o in buyable) == 8750


def test_armor_prices_table():
    """Doc 11 §4.4 exact price table and mixed-combo rule."""
    expected = {
        ("helmet", "weak"): 350,
        ("chestplate", "weak"): 700,
        ("leggings", "weak"): 700,
        ("boots", "weak"): 350,
        ("helmet", "strong"): 1100,
        ("chestplate", "strong"): 1450,
        ("leggings", "strong"): 1450,
        ("boots", "strong"): 1100,
    }
    for (piece, tier), price in expected.items():
        assert economy.armor_price(piece, tier) == price
    assert sum(economy.armor_price(p, "weak") for p in balance.ARMOR_PIECES) == 2100
    assert sum(economy.armor_price(p, "strong") for p in balance.ARMOR_PIECES) == 5100
    # 2 strong small + 2 weak big == 2 strong big + 2 weak small == 3,600
    a = economy.armor_price("helmet", "strong") + economy.armor_price("boots", "strong") \
        + economy.armor_price("chestplate", "weak") + economy.armor_price("leggings", "weak")
    b = economy.armor_price("chestplate", "strong") + economy.armor_price("leggings", "strong") \
        + economy.armor_price("helmet", "weak") + economy.armor_price("boots", "weak")
    assert a == b == 3600


# ---- doors: buying, walking, shooting, unlocking, spawning ---------------------------------------
def test_music_dining_door_before_and_after_buying(map_data):
    """Slice 8 Done-when: before buying, can't walk / shoot / see through and Dining barricades are unreachable;
    after buying, all work and Dining barricades join the reachable spawn list."""
    w = make_world(map_data)
    p = w.player
    music, dining = _letter(w, "Music Room"), _letter(w, "Dining Room")
    door_ids = doors.find(w, "music-dining")
    assert len(door_ids) == 1
    did = door_ids[0]
    door_obj = w.map.doors[did]
    dining_bars = [bid for bid, b in w.barricades.items() if w.map.data.object_room(b.obj) == dining]
    assert len(dining_bars) == 3

    # Stand just south of the Music <-> Dining door
    cx, cy = door_obj.center
    p.x, p.y = cx, cy + 1.4
    _step(w)

    # Before buying: wall blocks walking & shots, Dining is a tease (locked), barricades unreachable
    assert w.map.kind(int(cx), int(cy)) == ms.DOOR_CLOSED
    assert w.map.blocks_player(int(cx), int(cy))
    assert w.map.blocks_shots(int(cx), int(cy))
    res = hitscan.trace(w.map.blocks_shots, (), cx, cy + 1.4, -math.pi / 2, 10.0)
    assert res["stop"] == "wall" and res["end"][1] > cy
    assert dining not in w.unlocked
    assert w.visibility.status(dining) == "tease"
    reachable = dict(spawner.barricade_dists(w))
    for bid in dining_bars:
        assert bid not in reachable

    # Not enough coins -> refused, stays closed
    economy.set_coins(w, 600)
    assert not doors.buy(w, p, did)
    assert not w.map.door_open[did]
    assert w.wallet.coins == 600
    assert interact.prompt(w, p)[:2] == ("no_coins", "refusal")

    # Buy with enough coins -> 675 paid, door opens, Dining unlocked, walkable + shootable + visible + spawnable
    economy.set_coins(w, 3000)
    rev_before = w.map.revision
    assert doors.buy(w, p, did)
    assert w.wallet.coins == 3000 - 675
    assert w.map.door_open[did]
    assert w.map.revision == rev_before + 1
    assert not w.map.blocks_player(int(cx), int(cy))
    assert not w.map.blocks_shots(int(cx), int(cy))
    assert dining in w.unlocked
    res2 = hitscan.trace(w.map.blocks_shots, (), cx, cy + 1.4, -math.pi / 2, 10.0)
    assert res2["end"][1] < cy - 1.0                     # ray passes clean through the doorway

    # Flow field rebuilds and visibility updates -> Dining becomes visible and its barricades reachable
    _step(w, 2)
    assert w.visibility.status(dining) == "visible"
    reachable2 = dict(spawner.barricade_dists(w))
    for bid in dining_bars:
        assert bid in reachable2 and reachable2[bid] > 0

    # Buying an already-open door is a no-op (pays nothing)
    assert not doors.buy(w, p, did)
    assert w.wallet.coins == 3000 - 675


def test_door_opens_from_either_side_and_tracks_side(map_data):
    w = make_world(map_data)
    did = doors.find(w, "dining-music")[0]           # order doesn't matter
    obj = w.map.doors[did]
    cx, cy = obj.center
    seen_events = []
    w.events.subscribe(seen_events.append, kinds=("map",))

    # Buy from the Dining (north, side 0) side
    w.player.x, w.player.y = cx, cy - 1.4
    economy.set_coins(w, 2000)
    assert doors.buy(w, w.player, did)
    ev = next(e for e in seen_events if e.data.get("what") == "door")
    assert ev.data["open"] is True and ev.data["side"] == 0

    # Can't close while player stands in the doorway
    w.player.x, w.player.y = cx, cy
    with pytest.raises(ValueError):
        doors.set_open(w, did, False)

    # Step clear -> can close in test mode; re-open from south (side 1)
    w.player.x, w.player.y = cx, cy + 1.6
    assert doors.set_open(w, did, False)
    seen_events.clear()
    assert doors.buy(w, w.player, did)
    ev2 = next(e for e in seen_events if e.data.get("what") == "door")
    assert ev2.data["side"] == 1


def test_gate_is_locked_and_cannot_be_bought(map_data):
    w = make_world(map_data)
    gid = doors.find(w, "music", kind="gate")[0]
    obj = w.map.doors[gid]
    cx, cy = obj.center
    w.player.x, w.player.y = cx + 1.2, cy
    economy.set_coins(w, 5000)
    assert not doors.buy(w, w.player, gid)
    assert not w.map.door_open[gid]
    assert interact.prompt(w, w.player) == ("gate_locked", "prompt", {})


# ---- armor stations ------------------------------------------------------------------------------
def test_armor_buy_replace_and_refusals(map_data):
    w = make_world(map_data)
    p = w.player
    assert len(w.armor_stations) == 8
    weak_chest = next(sid for sid, o in w.armor_stations.items()
                      if o.props == {"piece": "chestplate", "tier": "weak"})
    strong_chest = next(sid for sid, o in w.armor_stations.items()
                        if o.props == {"piece": "chestplate", "tier": "strong"})

    # Not enough coins
    economy.set_coins(w, 500)
    assert not armor.buy(w, p, weak_chest)
    assert p.armor["chestplate"] == "none"
    assert interact.prompt(w, p)[:2] == ("no_coins", "refusal")

    # Buy weak chestplate (700) -> defense 4 (12%)
    economy.set_coins(w, 1000)
    assert armor.buy(w, p, weak_chest)
    assert w.wallet.coins == 300
    assert p.armor["chestplate"] == "weak"
    assert player_sys.defense(p) == 4

    # Buy same weak chestplate again -> "Already wearing better", coins unchanged
    assert not armor.buy(w, p, weak_chest)
    assert w.wallet.coins == 300
    assert interact.prompt(w, p)[:2] == ("armor_better", "refusal")

    # Buy strong chestplate (1,450) -> replaces weak with NO refund, defense 6
    economy.set_coins(w, 2000)
    assert armor.buy(w, p, strong_chest)
    assert w.wallet.coins == 2000 - 1450
    assert p.armor["chestplate"] == "strong"
    assert player_sys.defense(p) == 6

    # Try to buy weak chestplate while wearing strong -> refused, keeps strong
    assert not armor.buy(w, p, weak_chest)
    assert p.armor["chestplate"] == "strong"
    assert w.wallet.coins == 2000 - 1450
    assert interact.prompt(w, p)[:2] == ("armor_better", "refusal")


# ---- room visibility, doorway, fading, hidden creatures, seen icons ------------------------------
def test_visibility_rooms_doorway_fade_and_creatures(map_data):
    w = make_world(map_data)
    vis = w.visibility
    music = _letter(w, "Music Room")
    dining = _letter(w, "Dining Room")
    ballroom = _letter(w, "Ballroom")
    trophy = _letter(w, "Trophy Room")
    garden = _letter(w, "Garden")
    kitchen = _letter(w, "Kitchen")
    alchemy = _letter(w, "Alchemy Lab")

    # Start in Music Room: Music visible; Dining, Trophy, Ballroom are teases; Garden/Kitchen/Alchemy dark
    assert vis.visible == {music}
    assert vis.tease == {dining, trophy, ballroom}
    assert vis.status(garden) == "dark" and vis.status(kitchen) == "dark" and vis.status(alchemy) == "dark"
    assert vis.level(music) == pytest.approx(balance.ROOM_LIGHT_VISIBLE)
    assert vis.level(dining) == pytest.approx(balance.ROOM_LIGHT_TEASE)
    assert vis.level(alchemy) == pytest.approx(balance.ROOM_LIGHT_DARK)

    # Creature in Dining (tease) is hidden; creature in a Dining closet is hidden too
    dining_bar = next(b for b in w.barricades.values() if w.map.data.object_room(b.obj) == dining)
    closet_tx, closet_ty = dining_bar.closet[0]
    assert not vis.shows(closet_tx + 0.5, closet_ty + 0.5)
    # Creature in a Music Room closet is drawn
    music_bar = next(b for b in w.barricades.values() if w.map.data.object_room(b.obj) == music)
    mcx, mcy = music_bar.closet[0]
    assert vis.shows(mcx + 0.5, mcy + 0.5)

    # Reveal turns darkness off and shows dark-room creatures, without changing `seen`
    vis.reveal = True
    assert vis.shows(closet_tx + 0.5, closet_ty + 0.5)
    assert vis.level(alchemy) == pytest.approx(balance.ROOM_LIGHT_VISIBLE)
    vis.reveal = False
    assert not vis.shows(closet_tx + 0.5, closet_ty + 0.5)

    # Open Music <-> Dining: Dining fades in over ROOM_FADE_TIME
    did = doors.find(w, "music-dining")[0]
    doors.set_open(w, did, True)
    _step(w, 2)
    assert dining in vis.visible
    assert balance.ROOM_LIGHT_TEASE < vis.level(dining) < balance.ROOM_LIGHT_VISIBLE
    _step(w, int(balance.ROOM_FADE_TIME / DT) + 5)
    assert vis.level(dining) == pytest.approx(balance.ROOM_LIGHT_VISIBLE)
    assert vis.shows(closet_tx + 0.5, closet_ty + 0.5)

    # Stand IN the open doorway: both rooms are in `here`, so Kitchen & Garden become teases
    cx, cy = w.map.doors[did].center
    w.player.x, w.player.y = cx, cy
    _step(w)
    assert set(vis.here) == {music, dining}
    assert vis.visible == {music, dining}
    assert {ballroom, trophy, kitchen, garden} <= vis.tease


def test_seen_only_marks_objects_in_visible_rooms(map_data):
    w = make_world(map_data)
    vis = w.visibility
    music = _letter(w, "Music Room")
    # Even if the view covers the ENTIRE map, only visible rooms' SEEN_TYPES objects become seen
    vis.mark_seen(w, 0, 0, w.map.width, w.map.height)
    music_objs = {o.id for o in vis.seen_objects if w.map.data.object_room(o) == music}
    assert music_objs and vis.seen == music_objs

    # Reveal does NOT let dark-room objects be marked seen
    vis.reveal = True
    vis.mark_seen(w, 0, 0, w.map.width, w.map.height)
    assert vis.seen == music_objs


# ---- interaction priority & press-only E ---------------------------------------------------------
def test_interact_priority_and_press_only_e(map_data):
    w = make_world(map_data)
    p = w.player
    did = doors.find(w, "music-dining")[0]
    door_obj = w.map.doors[did]
    cx, cy = door_obj.center

    # Press-only E: holding E continuously when short on coins fires refusal once, not every frame
    p.x, p.y = cx, cy + 1.2
    economy.set_coins(w, 0)
    refusals = []
    w.events.subscribe(refusals.append, kinds=("refusal",))
    p.forced_use = True
    _step(w, 5)
    assert len(refusals) == 1
    # Release and press again -> fires a second time
    p.forced_use = False
    _step(w)
    p.forced_use = True
    _step(w)
    assert len(refusals) == 2
    p.forced_use = False
    _step(w)

    # Refusal clears after REFUSAL_TIME, restoring the door prompt with formatted price
    _step(w, int(balance.REFUSAL_TIME / DT) + 2)
    key, kind, args = interact.prompt(w, p)
    assert (key, kind, args) == ("door", "prompt", {"price": 675})
    assert texts.fill(texts.PROMPTS[key], args) == "Press E – Open door: 675"

    # Closest interactable wins: compare barricade #18 (at 262,92) vs door #2 (at 273,93)
    b18 = w.barricades[18]
    barricades.set_planks(w, 18, [0, 0])
    fx, fy = b18.front[0]
    p.x, p.y = fx + 0.5, fy + 0.5
    assert interact.target(w, p)[:2] == ("barricade", 18)

    # Armor stand prompt shows formatted Iron / Steel name + price
    sid = next(s for s, o in w.armor_stations.items() if o.props == {"piece": "chestplate", "tier": "weak"})
    ax, ay = w.armor_stations[sid].center
    p.x, p.y = ax, ay - 1.5
    key, kind, args = interact.prompt(w, p)
    assert (key, kind) == ("armor", "prompt")
    assert texts.fill(texts.PROMPTS[key], args) == "Press E – Buy Iron Chestplate: 700"
