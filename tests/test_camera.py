"""Slice 0: camera clamping and coordinate conversion; window letterbox math."""

import balance
from mortui.render.camera import Camera


def test_center_never_leaves_the_map():
    px = balance.TILE_PX
    cam = Camera(374 * px, 218 * px)
    for dx, dy in ((10**6, 10**6), (-10**6, -10**6), (10**6, -10**6), (-10**6, 10**6)):
        cam.move(dx, dy)
        cx, cy = cam.center
        assert 0 <= cx < cam.world_w and 0 <= cy < cam.world_h
    cam.move(10**6, 10**6)
    cx, cy = cam.center
    assert (int(cx // px), int(cy // px)) == (373, 217)    # the last tile, not one past it


def test_world_screen_round_trip():
    cam = Camera(10_000, 10_000)
    cam.center_on(5000, 4000)
    sx, sy = cam.world_to_screen(5100, 3900)
    assert (sx, sy) == (balance.SCREEN_W // 2 + 100, balance.SCREEN_H // 2 - 100)
    assert cam.screen_to_world(sx, sy) == (5100, 3900)


def test_letterbox_keeps_16_9_and_centers():
    from mortui.render.screen import letterbox
    logical = (balance.SCREEN_W, balance.SCREEN_H)
    assert tuple(letterbox((1280, 720), logical)) == (0, 0, 1280, 720)
    tall = letterbox((1000, 1000), logical)                 # bars above and below
    assert tall.w == 1000 and abs(tall.h - 562) <= 1 and abs(tall.centery - 500) <= 1
    wide = letterbox((1600, 600), logical)                  # bars left and right
    assert wide.h == 600 and abs(wide.w - 1067) <= 1 and abs(wide.centerx - 800) <= 1
    assert tuple(letterbox((800, 450), logical)) == (0, 0, 800, 450)


def test_follow_is_frame_rate_independent_and_leans_from_the_screen_center():
    def run(dt, frames):
        cam = Camera(10_000, 10_000)
        cam.center_on(5000, 5000)
        for _ in range(frames):
            cam.follow(5400, 5000, (0.0, 0.0), dt)
        return cam.center[0]
    assert abs(run(1 / 30, 15) - run(1 / 120, 60)) < 1e-6        # same half second, same place
    cam = Camera(10_000, 10_000)
    assert cam.lean(balance.SCREEN_W / 2, balance.SCREEN_H / 2) == (0.0, 0.0)
    lx, ly = cam.lean(balance.SCREEN_W, balance.SCREEN_H / 2)
    assert lx == balance.SCREEN_W / 2 * balance.CAMERA_LOOKAHEAD and ly == 0
