"""Slice 5: the ground flow field on small hand-made grids (plan §2.7). Pure, no pygame."""

from mortui.mapdata import MapData
from mortui.world import flowfield as ff
from mortui.world.mapstate import MapState

OPEN = [
    "##########",
    "#........#",
    "#........#",
    "#........#",
    "##########",
]

# A wall with a 1-tile gap: the only way from the left to the right half is through (5, 2).
GAP = [
    "###########",
    "#....#....#",
    "#.........#",
    "#....#....#",
    "###########",
]


def field_of(rows, root_xy):
    grid = ff.Grid.from_rows(rows)
    root = grid.index(*root_xy)
    b = ff.Builder(grid)
    return grid, b.build_now(root, 0)


def test_distances_are_walking_steps():
    grid, f = field_of(OPEN, (1, 1))
    assert ff.distance(f, grid, 1, 1) == 0
    assert ff.distance(f, grid, 8, 1) == 7
    assert ff.distance(f, grid, 8, 3) == 9          # side steps: 7 across + 2 down
    assert ff.distance(f, grid, 0, 0) == ff.UNREACHED  # a wall


def test_one_tile_gap_is_used():
    grid, f = field_of(GAP, (8, 1))
    assert ff.distance(f, grid, 1, 1) == 9          # 4 to the gap at (5, 2), 5 on: never through the wall
    path, here = [], (1, 1)
    while here is not None:
        path.append(here)
        here = ff.next_tile(f, grid, *here)
    assert (5, 2) in path
    assert path[-1] == (8, 1)


def test_arrows_never_cut_corners():
    grid, f = field_of(GAP, (8, 1))
    for y in range(grid.height):
        for x in range(grid.width):
            nxt = ff.next_tile(f, grid, x, y)
            if nxt is None:
                continue
            dx, dy = nxt[0] - x, nxt[1] - y
            assert grid.is_walkable(*nxt)
            assert ff.distance(f, grid, *nxt) < ff.distance(f, grid, x, y)
            if dx and dy:
                assert grid.is_walkable(x + dx, y) and grid.is_walkable(x, y + dy)


def test_open_floor_goes_diagonal():
    grid, f = field_of(OPEN, (8, 3))
    assert ff.next_tile(f, grid, 1, 1) == (2, 2)


def test_budgeted_build_equals_one_shot():
    grid = ff.Grid.from_rows(GAP)
    root = grid.index(2, 2)
    one = ff.bfs(grid, root)
    b = ff.Builder(grid)
    b.request(root, 0)
    steps = 0
    while b.running():
        b.step(3)
        steps += 1
    assert steps > 3
    assert list(b.field.dist) == list(one)
    assert b.field.root == root and b.field.revision == 0 and b.field.steps == steps


def test_double_buffer_keeps_last_finished_field_and_one_waiting_request():
    grid = ff.Grid.from_rows(OPEN)
    b = ff.Builder(grid)
    a, c, d = grid.index(1, 1), grid.index(8, 3), grid.index(5, 2)
    b.build_now(a, 0)
    first = b.field
    b.request(c, 0)
    b.step(2)                                       # running: creatures still use the finished field
    assert b.field is first and b.running()
    b.request(d, 0)
    b.request(grid.index(4, 2), 0)                  # replaces d: only the latest request waits
    assert b.pending == (grid.index(4, 2), 0)
    while b.running():
        b.step(2)
    assert b.field.root == grid.index(4, 2)         # c finished, then the waiting one ran
    assert b.builds == 3


def test_request_for_the_current_field_does_nothing():
    grid = ff.Grid.from_rows(OPEN)
    b = ff.Builder(grid)
    root = grid.index(3, 2)
    b.build_now(root, 0)
    b.request(root, 0)
    assert not b.running() and b.pending is None
    b.request(root, 1)                              # a new map revision: rebuild
    assert b.running()


def _door_map():
    rows = [
        "############",
        "#aaaa#bbbbb#",
        "#aaaa#bbbbb#",
        "#aaaa#bbbbb#",
        "############",
    ]
    data = MapData(len(rows[0]), len(rows))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            data.set(x, y, ch)
    data.add_room("Left")
    data.add_room("Right")
    door = data.add_object("door", 5, 1, rot=0, props={"tier": 0})
    return MapState(data), door


def test_closed_door_blocks_and_open_door_connects():
    state, door = _door_map()
    grid = ff.Grid.from_map(state)
    b = ff.Builder(grid)
    root = grid.index(2, 2)
    f = b.build_now(root, state.revision)
    assert ff.distance(f, grid, 8, 2) == ff.UNREACHED       # the locked room is never reached
    assert state.set_door_open(door.id, True)
    assert grid.sync(state)                                 # only the door tiles' neighbors change
    f = b.build_now(root, state.revision)
    assert f.revision == state.revision
    assert ff.distance(f, grid, 8, 2) > 0
    assert grid.nbrs == ff.Grid.from_map(state).nbrs        # incremental update == full rebuild


def test_root_for_a_point_in_a_wall_uses_the_nearest_walkable_tile():
    grid = ff.Grid.from_rows(OPEN)
    assert grid.root_for(1.5, 1.5) == grid.index(1, 1)
    assert grid.root_for(0.9, 1.5) == grid.index(1, 1)      # in the wall: the nearest walkable neighbor


def test_direction_points_to_the_arrow_tile_center():
    grid, f = field_of(OPEN, (8, 1))
    dx, dy = ff.direction(f, grid, 1.5, 1.5)
    assert dx == 1.0 and abs(dy) < 1e-9


def test_reached_counts_each_tile_once():
    grid, f = field_of(OPEN, (1, 1))
    assert f.reached == sum(1 for d in f.dist if d >= 0)


def test_back_to_the_running_root_drops_the_waiting_request():
    grid = ff.Grid.from_rows(OPEN)
    b = ff.Builder(grid)
    a, c = grid.index(1, 1), grid.index(8, 3)
    b.request(a, 0)
    b.step(2)
    b.request(c, 0)
    b.request(a, 0)                                 # the player came back before A finished
    assert b.pending is None
    while b.running():
        b.step(2)
    assert b.field.root == a and b.builds == 1


def test_a_running_job_never_sees_a_door_change():
    state, door = _door_map()
    grid = ff.Grid.from_map(state)
    b = ff.Builder(grid)
    b.before_start = lambda: grid.sync(state)       # what the World does
    root = grid.index(2, 2)
    b.request(root, state.revision)
    b.step(1)
    state.set_door_open(door.id, True)              # mid-job: the grid must not change yet
    b.request(root, state.revision)
    while b.running():
        b.step(1)
        if b.field is not None and b.field.revision == 0:
            assert list(b.field.dist) == list(ff.bfs(ff.Grid.from_map(_door_map()[0]), root))
    assert b.field.revision == state.revision       # the waiting request ran on the synced grid
    assert ff.distance(b.field, grid, 8, 2) > 0
