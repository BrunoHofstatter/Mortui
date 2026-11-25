"""Camera: which part of the world is on screen. Position = world px of the screen's top-left."""

from __future__ import annotations

import balance


class Camera:
    def __init__(self, world_w_px: int, world_h_px: int):
        self.world_w = world_w_px
        self.world_h = world_h_px
        self.x = 0.0
        self.y = 0.0

    @property
    def w(self) -> int:
        return balance.SCREEN_W

    @property
    def h(self) -> int:
        return balance.SCREEN_H

    def center_on(self, wx: float, wy: float) -> None:
        self.x = wx - self.w / 2
        self.y = wy - self.h / 2
        self.clamp()

    def move(self, dx: float, dy: float) -> None:
        self.x += dx
        self.y += dy
        self.clamp()

    def clamp(self) -> None:
        """Keep the screen center inside the map (on its last pixel at most, so on its last tile)."""
        self.x = min(max(self.x, -self.w / 2), self.world_w - 1 - self.w / 2)
        self.y = min(max(self.y, -self.h / 2), self.world_h - 1 - self.h / 2)

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2

    def world_to_screen(self, wx: float, wy: float) -> tuple[int, int]:
        return round(wx - self.x), round(wy - self.y)

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        return sx + self.x, sy + self.y
