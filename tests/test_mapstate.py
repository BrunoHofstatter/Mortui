"""Slice 0: map state tile kinds and the tile -> rooms table."""

import pytest

from mortui.core import paths
from mortui.mapdata import MapData
from mortui.world import mapstate as ms


def _load():
    import balance
    return ms.MapState(MapData.load(paths.map_base(balance.MAP_NAME)))


@pytest.fixture(scope="module")
def state():
    """Shared and read-only. Tests that change the map make their own (fresh_state)."""
    return _load()


@pytest.fixture
def fresh_state():
    return _load()


def _letter(state, name):
    return next(letter for letter, room in state.data.rooms.items() if room.name == name)


def test_doors_and_gates_start_closed(state):
    assert state.doors, "the map has doors"
    for door_id, obj in state.doors.items():
        assert state.door_open[door_id] is False
        for tx, ty in obj.tiles():
            assert state.kind(tx, ty) == ms.DOOR_CLOSED
            assert state.blocks_player(tx, ty) and state.blocks_shots(tx, ty)


def test_door_tiles_count_as_both_rooms(state):
    for obj in state.doors.values():
        a, b = state.data.door_rooms(obj)
        tx, ty = next(iter(obj.tiles()))
        assert set(state.rooms_at(tx, ty)) == {a, b}


def test_open_door_is_floor_and_bumps_revision(fresh_state):
    state = fresh_state
    door_id, obj = next(iter(state.doors.items()))
    rev = state.revision
    assert state.set_door_open(door_id, True)
    assert state.revision == rev + 1
    tx, ty = next(iter(obj.tiles()))
    assert state.kind(tx, ty) == ms.DOOR_OPEN and not state.blocks_player(tx, ty)
    assert not state.set_door_open(door_id, True)        # no change, no bump
    assert state.revision == rev + 1
    state.set_door_open(door_id, False)
    assert state.kind(tx, ty) == ms.DOOR_CLOSED


def test_planks_and_closets_belong_to_their_barricade_room(state):
    for obj in state.barricades.values():
        room = state.data.object_room(obj)
        planks, closet, _front = obj.barricade_parts()
        for t in planks:
            assert state.kind(*t) == ms.PLANK
            assert state.blocks_player(*t) and state.blocks_shots(*t)
            assert state.rooms_at(*t) == (room,)
        for t in closet:
            assert state.kind(*t) == ms.CLOSET
            assert state.rooms_at(*t) == (room,)


def test_obstacles_get_the_room_they_sit_in(state):
    for y in range(state.height):
        for x in range(state.width):
            if state.kind(x, y) in (ms.TALL, ms.LOW):
                assert len(state.rooms_at(x, y)) == 1, (x, y)


def test_low_obstacles_let_shots_pass(state):
    low = next((x, y) for y in range(state.height) for x in range(state.width) if state.kind(x, y) == ms.LOW)
    tall = next((x, y) for y in range(state.height) for x in range(state.width) if state.kind(x, y) == ms.TALL)
    assert state.blocks_player(*low) and not state.blocks_shots(*low)
    assert state.blocks_player(*tall) and state.blocks_shots(*tall)


def test_player_start_is_in_the_music_room(state):
    start = state.player_start()
    x, y, _w, _h = start.rect
    assert state.rooms_at(x, y) == (_letter(state, "Music Room"),)


def test_walls_get_every_room_they_touch(state):
    """A wall between two rooms (or beside a door) belongs to both (plan §2.3)."""
    taxidermy, alchemy = _letter(state, "Taxidermy Room"), _letter(state, "Alchemy Lab")
    for tile in ((44, 155), (44, 161)):                 # walls beside the Taxidermy-Alchemy door
        assert state.kind(*tile) == ms.WALL_KIND
        assert set(state.rooms_at(*tile)) == {taxidermy, alchemy}
    for obj in state.doors.values():
        both = set(state.rooms_at(*next(iter(obj.tiles()))))
        x, y, w, h = obj.rect
        ends = [(x - 1, y), (x + w, y)] if obj.rot % 2 == 0 else [(x, y - 1), (x, y + h)]
        for t in ends:
            if state.kind(*t) == ms.WALL_KIND:
                assert both <= set(state.rooms_at(*t)), (obj.id, t)


def test_no_wall_next_to_a_room_is_roomless(state):
    for y in range(state.height):
        for x in range(state.width):
            if state.kind(x, y) != ms.WALL_KIND:
                continue
            near = [state.kind(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            if ms.FLOOR in near:
                assert state.rooms_at(x, y), (x, y)


def test_out_of_bounds_is_outside(state):
    for t in ((-1, 0), (0, -1), (state.width, 0), (0, state.height)):
        assert state.kind(*t) == ms.OUTSIDE
        assert state.rooms_at(*t) == ()
        assert state.blocks_player(*t) and state.blocks_shots(*t)
