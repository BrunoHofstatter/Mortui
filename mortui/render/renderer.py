"""Renderer: reads the world, draws it. Never changes state.

Slice 0: baked map chunks, placeholder doors / gates / plank rows on top, and the test marker (the test
SVG through the look chain) at the player start.
"""

from __future__ import annotations

import pygame

import balance
from mortui.render.assets import Assets
from mortui.render.camera import Camera
from mortui.render.mapbake import MapChunks
from mortui.world.mapstate import MapState


class Renderer:
    def __init__(self, state: MapState, assets: Assets):
        self.state = state
        self.assets = assets
        self.chunks = MapChunks(state)
        self.chunks_drawn = 0
        self.marker = self._load_marker()

    # Values that change how already-loaded images look: F5 clears the asset caches for them.
    _ASSET_NAMES = ("SVG_SCALE", "SHAPE_FALLBACK_COLOR", "FONT_FILES", "COLOR_OUTLINE")

    def _load_marker(self):
        size = balance.TEST_MARKER_TILES * balance.TILE_PX
        return self.assets.image(balance.TEST_MARKER_LOOK, (size, size))   # loaded now, not during play

    def refresh(self, changed: list[str]) -> None:
        """After F5: reload what was copied at creation. (Baked map values need a map reload.)"""
        if any(name in changed for name in self._ASSET_NAMES):
            self.assets.clear()
        if any(name.startswith("TEST_MARKER_") for name in changed) or any(n in changed for n in self._ASSET_NAMES):
            self.marker = self._load_marker()

    def draw(self, target: pygame.Surface, cam: Camera) -> None:
        target.fill(balance.COLOR_BACKGROUND)
        self.chunks_drawn = self.chunks.draw(target, cam.x, cam.y)
        self._draw_map_objects(target, cam)
        start = self.state.player_start()
        if start is not None:
            cx, cy = start.center
            px = balance.TILE_PX
            pos = cam.world_to_screen(cx * px, cy * px)
            target.blit(self.marker, self.marker.get_rect(center=pos))

    def _draw_map_objects(self, target: pygame.Surface, cam: Camera) -> None:
        """Doors, gates and plank rows: drawn on top of the baked floor (they change during play)."""
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        outline = balance.COLOR_OUTLINE
        for door_id, obj in self.state.doors.items():
            if self.state.door_open[door_id]:
                continue
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            if not r.colliderect(view):
                continue
            r.move_ip(-view.x, -view.y)
            target.fill(balance.COLOR_GATE if obj.type == "gate" else balance.COLOR_DOOR, r)
            pygame.draw.rect(target, outline, r, 1)
        for obj in self.state.barricades.values():
            planks, _closet, _front = obj.barricade_parts()
            for tx, ty in planks:
                r = pygame.Rect(tx * px, ty * px, px, px)
                if not r.colliderect(view):
                    continue
                r.move_ip(-view.x, -view.y)
                target.fill(balance.COLOR_PLANK, r)
                pygame.draw.rect(target, outline, r, 1)
