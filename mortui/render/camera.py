"""Camera: which part of the world is on screen. Position = world px of the view's top-left.

Zoom (test mode, `cam zoom`): the view covers SCREEN / zoom world px; the renderer draws it 1:1 into a
view surface of that size and scales it onto the screen, so nothing else needs to know about zoom.
Modes: "free" (WASD / arrows fly it) and "follow" (it eases toward the player every frame, leaning
toward the mouse: doc 01 §9). Pure module: no pygame.
"""

from __future__ import annotations

import math

import balance


class Camera:
    def __init__(self, world_w_px: int, world_h_px: int):
        self.world_w = world_w_px
        self.world_h = world_h_px
        self.x = 0.0
        self.y = 0.0
        self.zoom = 1.0
        self.mode = "free"

    @property
    def w(self) -> int:
        return max(1, round(balance.SCREEN_W / self.zoom))

    @property
    def h(self) -> int:
        return max(1, round(balance.SCREEN_H / self.zoom))

    def set_zoom(self, zoom: float) -> float:
        """Zoom around the view center. Returns the zoom used (clamped to the CAMERA_ZOOM limits)."""
        cx, cy = self.center
        self.zoom = min(max(zoom, balance.CAMERA_ZOOM_MIN), balance.CAMERA_ZOOM_MAX)
        self.center_on(cx, cy)
        return self.zoom

    def center_on(self, wx: float, wy: float) -> None:
        self.x = wx - self.w / 2
        self.y = wy - self.h / 2
        self.clamp()

    def move(self, dx: float, dy: float) -> None:
        self.x += dx
        self.y += dy
        self.clamp()

    def clamp(self) -> None:
        """Keep the view center inside the map (on its last pixel at most, so on its last tile)."""
        self.x = min(max(self.x, -self.w / 2), self.world_w - 1 - self.w / 2)
        self.y = min(max(self.y, -self.h / 2), self.world_h - 1 - self.h / 2)

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2

    def world_to_screen(self, wx: float, wy: float) -> tuple[int, int]:
        """World px -> view px (the renderer's target; equals screen px at zoom 1)."""
        return round(wx - self.x), round(wy - self.y)

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        """Internal 1280x720 screen px (e.g. the mouse) -> world px, at any zoom."""
        return sx / self.zoom + self.x, sy / self.zoom + self.y

    # ---- follow (doc 01 §9) ----------------------------------------------------------------------
    def lean(self, mouse_x: float, mouse_y: float) -> tuple[float, float]:
        """World px to lean toward the mouse: its offset from the SCREEN center (not its world position,
        so the lean never feeds back on itself) x CAMERA_LOOKAHEAD, in world px at this zoom."""
        k = balance.CAMERA_LOOKAHEAD / self.zoom
        return (mouse_x - balance.SCREEN_W / 2) * k, (mouse_y - balance.SCREEN_H / 2) * k

    def follow(self, wx: float, wy: float, lean: tuple[float, float], dt: float) -> None:
        """Ease the view center toward (wx, wy) + lean, world px. Frame-rate independent: the same
        fraction of the gap closes per second at any frame rate (1 - e^(-k dt) per frame)."""
        gx, gy = wx + lean[0], wy + lean[1]
        a = 1.0 - math.exp(-balance.CAMERA_SMOOTHING * max(dt, 0.0))
        cx, cy = self.center
        self.center_on(cx + (gx - cx) * a, cy + (gy - cy) * a)
