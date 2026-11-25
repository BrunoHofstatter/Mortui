"""Slice 3: circles against the tile grid (world/physics.py). Pure: no pygame."""

import math

import balance
from mortui.world import physics


def grid(rows: list[str]):
    """'#' = blocked. Row 0 is the top. Outside the grid = blocked."""
    h, w = len(rows), len(rows[0])

    def blocked(tx, ty):
        return not (0 <= tx < w and 0 <= ty < h) or rows[ty][tx] == "#"
    return blocked


ROOM = grid([
    "##########",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "##########",
])
R = 0.6


def test_free_move_is_exact():
    x, y = physics.move_circle(ROOM, 3.0, 3.0, R, 1.25, -0.5)
    assert (x, y) == (4.25, 2.5) or (math.isclose(x, 4.25) and math.isclose(y, 2.5))


def test_slides_along_a_wall_at_an_angle():
    # Against the top wall (y = 1), moving up-right: y stops at 1 + r, x keeps its full move.
    x, y = physics.move_circle(ROOM, 3.0, 1.0 + R, R, 2.0, -2.0)
    assert math.isclose(y, 1.0 + R, abs_tol=1e-9)
    assert math.isclose(x, 5.0, abs_tol=1e-9)


def test_tile_seams_never_snag():
    # Slide along the whole top wall (many tile seams) in small steps: x advances every step.
    x, y = 2.0, 1.0 + R
    for _ in range(100):
        nx, ny = physics.move_circle(ROOM, x, y, R, 0.1, -0.1)
        assert nx > x + 0.099
        x, y = nx, ny
        if x > 8.0:
            break
    assert x > 8.0


def test_concave_corner_stops_without_overlap():
    x, y = physics.move_circle(ROOM, 3.0, 3.0, R, 50.0, -50.0)
    assert math.isclose(x, 9.0 - R, abs_tol=1e-6) and math.isclose(y, 1.0 + R, abs_tol=1e-6)
    assert not physics.overlaps(ROOM, x, y, R)


def test_never_tunnels_through_a_one_tile_wall():
    wall = grid([
        "#########",
        "#...#...#",
        "#...#...#",
        "#...#...#",
        "#########",
    ])
    # A huge move (far more than any capped frame) toward the thin wall.
    x, y = physics.move_circle(wall, 2.0, 2.5, R, 30.0, 0.3)
    assert x <= 4.0 - R + 1e-6
    # The longest real step: sprint with the speed cap + max knockback over DT_CAP, from right next to it.
    step = (balance.PLAYER_SPEED * balance.SPEED_CAP_SPRINT + balance.HIT_KNOCKBACK_MAX) * balance.DT_CAP
    x, y = physics.move_circle(wall, 4.0 - R, 2.5, R, step, 0.0)
    assert x <= 4.0 - R + 1e-6


def test_staircase_wall_slides_instead_of_sticking():
    # A stepped 45-degree wall (like the Music Room's): walls up and to the left of the diagonal.
    size = 14

    def blocked(tx, ty):
        if not (0 <= tx < size and 0 <= ty < size):
            return True
        return ty < size - tx - 1 - 3          # staircase: one step per column

    x, y = 8.3, 9.0                             # not exactly under a tile corner (a dead-center hit stops)
    x, y = physics.nearest_free(blocked, x, y, R, 10)
    start = (x, y)
    for _ in range(60):                         # holding "up" for a second (dt 1/60, 8 tiles/s)
        x, y = physics.move_circle(blocked, x, y, R, 0.0, -8.0 / 60)
        assert not physics.overlaps(blocked, x, y, R, slack=1e-3)
    moved = math.hypot(x - start[0], y - start[1])
    assert moved > 2.0, f"stuck on the stairs: moved only {moved:.2f} tiles"
    assert x > start[0]                         # it slid along the slope (right), not just stopped


def test_overlaps_and_push_out_from_inside():
    assert physics.overlaps(ROOM, 1.3, 3.0, R)
    assert not physics.overlaps(ROOM, 1.0 + R, 3.0, R)
    x, y = physics.push_out(ROOM, 1.3, 3.0, R)
    assert not physics.overlaps(ROOM, x, y, R)


def test_nearest_free_spot():
    assert physics.nearest_free(ROOM, 4.0, 3.0, R, 5) == (4.0, 3.0)        # fits: unchanged
    spot = physics.nearest_free(ROOM, 0.5, 0.5, R, 5)                     # inside the corner wall
    assert spot is not None and not physics.overlaps(ROOM, spot[0], spot[1], R)
    assert spot == (2.5, 2.5)                  # tile centers next to a wall are 0.5 from it: r 0.6 overlaps
    assert physics.nearest_free(grid(["###", "###", "###"]), 1.5, 1.5, R, 3) is None
