"""Slice 12: light objects (load, room, check_map), the power-on wave, flicker, the Alchemy circuits, the light
proposal for the mansion. Pure: no pygame."""

import os
import sys

import balance
from mortui.core import paths
from mortui.mapdata import LIGHT_KINDS, MapData, check_map
from mortui.systems import power
from mortui.world import lights
from mortui.world.mapstate import MapState

ROWS = [
    "##########",
    "#aaaaaaaa#",
    "#a++aaaaa#",
    "#a++aaaaa#",
    "#aaaaaaaa#",
    "##########",
]


def _small() -> MapData:
    m = MapData(len(ROWS[0]), len(ROWS))
    for y, row in enumerate(ROWS):
        for x, ch in enumerate(row):
            m.grid[y][x] = ch
    m.add_room("Test")
    m.add_object("player_start", 5, 1)
    return m


def _mansion() -> MapData:
    return MapData.load(paths.map_base(balance.MAP_NAME))


def test_lights_load_and_belong_to_a_room():
    m = _small()
    m.add_object("light", 6, 2, props={"kind": "chandelier"})    # over the floor
    m.add_object("light", 2, 2, props={"kind": "candle"})        # on the table (+)
    m.add_object("light", 0, 0, props={"kind": "lamp"})          # in the wall: no room
    found = lights.build(MapState(m))
    assert [li.kind for li in found] == ["chandelier", "candle", "lamp"]
    assert [li.room for li in found] == ["a", "a", None]
    assert found[0].position == (6.5, 2.5) and found[0].look == "light_chandelier"
    assert m.object_room(m.objects[2]) == "a"                     # the candle on the table: its room


def test_check_map_warns_about_bad_lights_and_never_calls_them_overlaps():
    m = _small()
    m.add_object("perk_station", 5, 3)
    m.add_object("light", 5, 3, props={"kind": "lamp"})          # over a station: fine
    m.add_object("light", 0, 0, props={"kind": "lamp"})          # not in a room
    m.add_object("light", 6, 1, props={"kind": "torch"})         # unknown kind
    issues = check_map(m)
    msgs = [i.message for i in issues]
    assert not [i for i in issues if i.severity == "error"], msgs
    assert any("not inside a room" in t for t in msgs)
    assert any("unknown kind 'torch'" in t for t in msgs)


def test_light_survives_save_and_load(tmp_path):
    m = _small()
    m.add_object("light", 6, 2, props={"kind": "candle"})
    base = str(tmp_path / "m")
    m.save(base)
    back = MapData.load(base)
    li = [o for o in back.objects if o.type == "light"]
    assert len(li) == 1 and li[0].props["kind"] == "candle" and (li[0].x, li[0].y) == (6, 2)


def test_mansion_lights_all_known_and_in_one_room():
    state = MapState(_mansion())
    found = lights.build(state)
    assert found, "the mansion has no lights (run tools/propose_lights.py)"
    assert all(li.kind in LIGHT_KINDS and li.kind in balance.LIGHT_KINDS for li in found)
    assert all(li.room is not None for li in found)
    rooms = {state.data.room_name(li.room) for li in found}
    indoor = {state.data.room_name(r) for r in state.data.rooms} - set(balance.LIGHT_OUTDOOR_ROOMS)
    assert indoor <= rooms


def test_wave_spreads_through_the_door_graph():
    data = _mansion()
    music = next(r for r in data.rooms if data.room_name(r) == "Music Room")
    hops = lights.room_hops(data, music)
    assert hops[music] == 0
    assert all(hops[n] == 1 for n in data.room_graph()[music])
    delays = lights.wave_delays(hops)
    assert delays[music] == 0
    top = max(delays.values())
    assert abs(top - (balance.POWER_ON_FLICKER_TIME - balance.POWER_ON_ROOM_FLICKER)) < 1e-9
    assert all(delays[a] <= delays[b] for a in hops for b in hops if hops[a] <= hops[b])


def test_flicker_level_steps_then_stays_on():
    d = balance.POWER_ON_ROOM_FLICKER
    assert lights.flicker_level(-0.01) == 0.0
    assert lights.flicker_level(d) == 1.0 and lights.flicker_level(d + 5) == 1.0
    for frac, level in balance.POWER_ON_FLICKER_STEPS:
        assert lights.flicker_level(frac * d + 1e-6) == level


def test_power_room_level():
    ps = power.PowerState()
    assert power.room_level(ps, "a", 10.0) == 0.0                  # matches start with the power off
    ps.on, ps.since, ps.delays = True, None, {}
    assert power.room_level(ps, "a", 10.0) == 1.0                  # on without a wave: lit
    ps.since, ps.delays = 10.0, {"a": 0.0, "b": 1.0}
    assert power.room_level(ps, "b", 10.5) == 0.0                  # its turn hasn't come yet
    assert power.room_level(ps, "a", 10.0 + balance.POWER_ON_ROOM_FLICKER) == 1.0
    assert power.wave_done(ps, 11.0 + balance.POWER_ON_ROOM_FLICKER)
    assert not power.wave_done(ps, 10.9)


def test_flicker_stays_in_its_band():
    for n in range(5):
        for k in range(200):
            v = lights.flicker(n, k * 0.037, 0.3)
            assert 0.7 - 1e-9 <= v <= 1.0 + 1e-9
    assert lights.flicker(3, 1.23, 0.0) == 1.0


def test_alchemy_circuits_are_axis_aligned_and_in_the_lab():
    state = MapState(_mansion())
    segs = lights.circuits(state)
    assert segs
    lab = next(r for r in state.data.rooms if state.data.room_name(r) == "Alchemy Lab")
    for (ax, ay), (bx, by) in segs:
        assert ax == bx or ay == by
        assert lab in state.rooms_at(int(ax), int(ay)) and lab in state.rooms_at(int(bx), int(by))


def test_propose_lights_fills_every_indoor_room():
    sys.path.insert(0, os.path.join(paths.ROOT, "tools"))
    import propose_lights
    m = _mansion()
    m.objects = [o for o in m.objects if o.type != "light"]
    found = propose_lights.propose(m)
    rooms = {room for room, _k, _t in found}
    indoor = {m.room_name(r) for r in m.rooms} - set(balance.LIGHT_OUTDOOR_ROOMS)
    assert indoor <= rooms
    for _room, kind, (x, y) in found:
        assert kind in LIGHT_KINDS and m.tile_room(x, y) is not None
