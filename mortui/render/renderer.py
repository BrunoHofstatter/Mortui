"""Renderer: reads the world, draws it. Never changes state.

Slice 0: baked map chunks, placeholder doors / gates / plank rows on top. Slice 1: camera zoom (view
surface, scaled once). Slice 3: the player through its part rig (render/rigs.py).
Slice 4: creatures (the lane dummy: normal / hit flash / dead images made at load) and shot effects
(render/effects.py, fed by events through the scene).
Slice 2: dev overlays (test mode) are drawn into the world view, after the world and before zoom scaling,
through the `overlays(target, cam)` callable the scene passes in. The renderer itself knows nothing of them.
"""

from __future__ import annotations

import pygame

import balance
from mortui.render.assets import Assets
from mortui.render.camera import Camera
from mortui.render.effects import Effects
from mortui.render.mapbake import MapChunks
from mortui.render.rigs import PlayerRig
from mortui.world.world import World


class Renderer:
    def __init__(self, world: World, assets: Assets):
        self.world = world
        self.state = world.map
        self.assets = assets
        self.chunks = MapChunks(self.state)
        self.chunks_drawn = 0
        self._view: pygame.Surface | None = None       # zoomed view (test mode `cam zoom`)
        self.player_rig = PlayerRig(assets)            # every part rasterized and rotated now, not in play
        self.effects = Effects()
        self.creature_imgs: dict[str, tuple] = {}
        self.load_creatures()

    # Looks of the creatures that exist so far, with their hitbox radius (tiles) and dead tint.
    def _creature_looks(self) -> dict[str, tuple[float, tuple]]:
        return {balance.DUMMY_LOOK: (balance.DUMMY_HITBOX_RADIUS, balance.COLOR_DUMMY_DEAD_TINT)}

    def load_creatures(self) -> None:
        """(normal, white flash, dead) per look, made now so nothing is rasterized during play."""
        self.creature_imgs = {}
        px = balance.TILE_PX
        for look, (radius, tint) in self._creature_looks().items():
            size = max(1, round(radius * 2 * px))
            img = self.assets.image(look, (size, size))
            white = img.copy()
            white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            dead = img.copy()
            dead.fill(tint, special_flags=pygame.BLEND_RGB_MULT)
            self.creature_imgs[look] = (img, white, dead)

    # Values that change how already-loaded images look: F5 clears the asset caches for them.
    _ASSET_NAMES = ("SVG_SCALE", "SHAPE_FALLBACK_COLOR", "FONT_FILES", "COLOR_OUTLINE")
    _CREATURE_NAMES = ("DUMMY_LOOK", "DUMMY_HITBOX_RADIUS", "COLOR_DUMMY_DEAD_TINT", "TILE_PX")

    def refresh(self, changed: list[str]) -> None:
        """After F5: reload what was copied at creation. (Baked map values need a map reload.)"""
        if any(name in changed for name in self._ASSET_NAMES):
            self.assets.clear()
            self.player_rig.load()
            self.load_creatures()
        else:
            self.player_rig.refresh(changed)
            if any(name in changed for name in self._CREATURE_NAMES):
                self.load_creatures()
        self.effects.refresh(changed)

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
        self._draw_creatures(target, cam)
        p = self.world.player
        if p is not None:
            self.player_rig.draw(target, cam, p, self.world.time)
        self.effects.draw(target, cam, self.world.time)

    def _draw_creatures(self, target: pygame.Surface, cam: Camera) -> None:
        """Dead ones first (under the living), then by id. Only those on screen."""
        if not self.world.creatures:
            return
        px = balance.TILE_PX
        now = self.world.time
        w, h = target.get_size()
        blits = []
        for c in sorted(self.world.creatures, key=lambda c: (not c.dead, c.id)):
            imgs = self.creature_imgs.get(c.look)
            if imgs is None:
                continue
            if c.dead:
                img = imgs[2]
            elif 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH:
                img = imgs[1]
            else:
                img = imgs[0]
            sx, sy = cam.world_to_screen(c.x * px, c.y * px)
            iw, ih = img.get_size()
            if -iw < sx < w + iw and -ih < sy < h + ih:
                blits.append((img, (sx - iw // 2, sy - ih // 2)))
        target.fblits(blits)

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
