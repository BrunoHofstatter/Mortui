"""Room darkness (doc 12 A7, plan §2.3): reads world.visibility, never changes it.

At load: one mask per room at TILE resolution (white where the tile -> rooms table puts that room, so walls,
furniture and closets belong to their room; a wall between two rooms is in both masks).
When drawn: the tiles around the view get the darkest level, every room brighter than that is laid on with
BLEND_RGB_MAX (mask x its light), the small 32-bit image is smooth-scaled to world pixels and multiplied over
the world (BLEND_MULT). The scaled image is cached on a LIGHT_CACHE_TILES grid with the room lights it was
made from, so it is rebuilt only when the camera crosses the grid or a room is fading. No per-pixel Python.

The slice 12 lighting (power dimming, light sources, vignette) builds on top of this.
"""

from __future__ import annotations

import math

import pygame

import balance


class Darkness:
    NAMES = ("TILE_PX", "LIGHT_CACHE_TILES", "ROOM_LIGHT_DARK")

    def __init__(self, state):
        self.state = state
        self.letters = tuple(sorted(state.data.rooms))
        self.masks: dict[str, pygame.Surface] = {}
        self.bounds: dict[str, pygame.Rect] = {}
        self._key = None
        self._scaled: pygame.Surface | None = None
        self._small: pygame.Surface | None = None
        self._tmp: pygame.Surface | None = None
        self.rebuilds = 0                           # how many times the image was made (perf overlay / tests)
        self.build_masks()

    def build_masks(self) -> None:
        st = self.state
        w, h = st.width, st.height
        bufs = {r: bytearray(w * h * 4) for r in self.letters}
        boxes = {r: [w, h, -1, -1] for r in self.letters}
        white = b"\xff\xff\xff\xff"
        for i, rooms in enumerate(st.rooms):
            if not rooms:
                continue
            x, y = i % w, i // w
            for r in rooms:
                buf = bufs.get(r)
                if buf is None:
                    continue
                buf[i * 4:i * 4 + 4] = white
                b = boxes[r]
                b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)
        self.masks = {}
        self.bounds = {}
        for r in self.letters:
            surf = pygame.image.frombytes(bytes(bufs[r]), (w, h), "RGBA").convert()
            self.masks[r] = surf
            x0, y0, x1, y1 = boxes[r]
            self.bounds[r] = pygame.Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1) if x1 >= 0 else pygame.Rect(0, 0, 0, 0)
        self._key = None

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES) or any(n.startswith("ROOM_LIGHT") for n in changed):
            self._key = None

    def draw(self, target: pygame.Surface, cam, vis) -> None:
        if vis.reveal:
            return
        px = balance.TILE_PX
        g = balance.LIGHT_CACHE_TILES
        tx0 = (math.floor(cam.x / px) // g - 1) * g
        ty0 = (math.floor(cam.y / px) // g - 1) * g
        tx1 = (math.ceil((cam.x + cam.w) / px) // g + 2) * g
        ty1 = (math.ceil((cam.y + cam.h) / px) // g + 2) * g
        levels = tuple(round(vis.level(r) * 255) for r in self.letters)
        key = (tx0, ty0, tx1, ty1, levels, round(balance.ROOM_LIGHT_DARK * 255))
        if key != self._key or self._scaled is None:
            self._build(tx0, ty0, tx1 - tx0, ty1 - ty0, levels)
            self._key = key
        target.blit(self._scaled, (tx0 * px - round(cam.x), ty0 * px - round(cam.y)), special_flags=pygame.BLEND_MULT)

    def _build(self, tx0: int, ty0: int, tw: int, th: int, levels) -> None:
        px = balance.TILE_PX
        dark = max(0, min(255, round(balance.ROOM_LIGHT_DARK * 255)))
        if self._small is None or self._small.get_size() != (tw, th):
            self._small = pygame.Surface((tw, th), 0, 32)
            self._tmp = pygame.Surface((tw, th), 0, 32)
        small, tmp = self._small, self._tmp
        small.fill((dark, dark, dark))
        region = pygame.Rect(tx0, ty0, tw, th)
        for r, v in zip(self.letters, levels):
            if v <= dark or not self.bounds[r].colliderect(region):
                continue
            src = region.clip(self.masks[r].get_rect())
            if src.w <= 0 or src.h <= 0:
                continue
            tmp.fill((0, 0, 0))
            tmp.blit(self.masks[r], (src.x - tx0, src.y - ty0), area=src)
            if v < 255:
                tmp.fill((v, v, v), special_flags=pygame.BLEND_MULT)
            small.blit(tmp, (0, 0), special_flags=pygame.BLEND_RGB_MAX)
        size = (tw * px, th * px)
        if self._scaled is None or self._scaled.get_size() != size:
            self._scaled = pygame.Surface(size, 0, 32)
        pygame.transform.smoothscale(small, size, self._scaled)
        self.rebuilds += 1
