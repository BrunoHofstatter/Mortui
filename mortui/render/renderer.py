"""Renderer: reads the world, draws it. Never changes state.

Slice 0: baked map chunks, placeholder doors / gates / plank rows on top, and the test marker (the test
SVG through the look chain) at the player start. Slice 1: camera zoom (view surface, scaled once).
Slice 2: dev overlays (test mode) are drawn into the world view, after the world and before zoom scaling,
through the `overlays(target, cam)` callable the scene passes in. The renderer itself knows nothing of them.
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
        self._view: pygame.Surface | None = None       # zoomed view (test mode `cam zoom`)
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

    def draw(self, target: pygame.Surface, cam: Camera, overlays=None) -> None:
        """Draw the world. At zoom 1 straight onto the target; zoomed (test mode) into a view surface of
        the camera's size, then scaled onto the target. `overlays(view, cam)` draws on top of the world."""
        if cam.zoom == 1 and (cam.w, cam.h) == target.get_size():
            self._draw_world(target, cam)
            if overlays is not None:
                overlays(target, cam)
            return
        size = (cam.w, cam.h)
        if self._view is None or self._view.get_size() != size:
            self._view = pygame.Surface(size).convert()
        self._draw_world(self._view, cam)
        if overlays is not None:
            overlays(self._view, cam)
        pygame.transform.scale(self._view, target.get_size(), target)

    def _draw_world(self, target: pygame.Surface, cam: Camera) -> None:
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
