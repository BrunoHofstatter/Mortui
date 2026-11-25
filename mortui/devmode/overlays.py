"""Dev overlays (doc 13 §6.1). Test mode only. They only READ the world; they never change it.

Each overlay is on or off by itself: `overlay <name> [on|off]`, `overlay list`, `overlay clear`.
F10 (`hideall`) hides them all. They are drawn into the world view by the renderer (so they follow the
camera and zoom), plus an optional legend in screen space.

Slice 3: `hitboxes` (F3): the player's collision circle, interact radius and aim line.
Slice 2: `tiles` (what every tile IS right now, from world/mapstate.py) and `objects` (map objects with
their #id, footprint, barricade plank row / closet / front tiles). Later slices add their own overlays
to OVERLAYS (hitboxes, flow, spawns, ai, shots, rooms…); names are static so scenarios can be checked
without a running game.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.core.commands import CHOICE, ONOFF, Arg
from mortui.world import mapstate as ms

# name -> what it shows (for `overlay list`, Tab completion and scenario checks)
OVERLAYS = {
    "tiles": "every tile's kind right now: # wall, O tall, + low, doors, plank rows, closets",
    "objects": "map objects with their #id and footprint; barricade planks / closet / front tiles",
    "hitboxes": "real collision circles (the player), the interact radius and the aim line (F3)",
}

# Tile kind -> (balance.OVERLAY_TILE_COLORS key, letter drawn on the tile)
_TILE_MARKS = {
    ms.WALL_KIND: ("wall", "#"),
    ms.TALL: ("tall", "O"),
    ms.LOW: ("low", "+"),
    ms.DOOR_CLOSED: ("door_closed", "D"),
    ms.DOOR_OPEN: ("door_open", "d"),
    ms.PLANK: ("plank", "P"),
    ms.CLOSET: ("closet", "C"),
}
_LEGEND = (("wall", "#", "wall"), ("tall", "O", "tall: blocks shots"), ("low", "+", "low: shots pass"),
           ("door_closed", "D", "door closed"), ("door_open", "d", "door open"),
           ("plank", "P", "plank row"), ("closet", "C", "closet"))


def _brighter(c, f: float = 0.5):
    return tuple(round(v + (255 - v) * f) for v in c)


class Overlays:
    def __init__(self, app):
        self.app = app
        self.on: set[str] = set()
        self._tile_chunks: dict[tuple[int, int], tuple[int, int, pygame.Surface]] = {}  # -> (state id, rev, surf)
        self._fills: dict[tuple, pygame.Surface] = {}
        self._labels: dict[tuple, pygame.Surface] = {}

    def clear_caches(self) -> None:
        self._tile_chunks.clear()
        self._fills.clear()
        self._labels.clear()

    def set(self, name: str, on: bool) -> None:
        (self.on.add if on else self.on.discard)(name)

    # ---- drawing ---------------------------------------------------------------------------------
    def draw_world(self, target: pygame.Surface, cam, scene) -> None:
        """Into the world view (1:1 world px, before zoom scaling)."""
        state = getattr(scene, "state", None)
        if state is None:
            return
        if "tiles" in self.on:
            self._draw_tiles(target, cam, state)
        if "objects" in self.on:
            self._draw_objects(target, cam, state)
        if "hitboxes" in self.on:
            self._draw_hitboxes(target, cam, getattr(scene, "world", None))

    def draw_screen(self, target: pygame.Surface) -> None:
        """Legends, in screen space (bottom-left)."""
        if "tiles" not in self.on:
            return
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        parts = []
        for key, letter, label in _LEGEND:
            color = balance.OVERLAY_TILE_COLORS[key]
            parts.append((assets.text("ui", size, letter, _brighter(color)), assets.text("ui", size, label, color)))
        h = max(s.get_height() for pair in parts for s in pair)
        w = sum(a.get_width() + b.get_width() + 3 * m for a, b in parts) + m
        y = target.get_height() - h - 2 * m
        box = pygame.Surface((w, h + m), pygame.SRCALPHA)
        box.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(box, (m, y - m // 2))
        x = 2 * m
        for a, b in parts:
            target.blit(a, (x, y))
            x += a.get_width() + m
            target.blit(b, (x, y))
            x += b.get_width() + 2 * m

    # `tiles`: one cached surface per map chunk, rebuilt when the map revision changes (doors).
    def _draw_tiles(self, target, cam, state) -> None:
        n = balance.CHUNK_TILES
        px = balance.TILE_PX
        cp = n * px
        sw, sh = target.get_size()
        ox, oy = round(cam.x), round(cam.y)
        cols, rows = -(-state.width // n), -(-state.height // n)
        blits = []
        for cy in range(max(0, oy // cp), min(rows - 1, (oy + sh - 1) // cp) + 1):
            for cx in range(max(0, ox // cp), min(cols - 1, (ox + sw - 1) // cp) + 1):
                cached = self._tile_chunks.get((cx, cy))
                if cached is None or cached[0] != id(state) or cached[1] != state.revision:
                    cached = (id(state), state.revision, self._bake_tiles(state, cx, cy))
                    self._tile_chunks[(cx, cy)] = cached
                blits.append((cached[2], (cx * cp - ox, cy * cp - oy)))
        target.fblits(blits)

    def _bake_tiles(self, state, cx: int, cy: int) -> pygame.Surface:
        n, px = balance.CHUNK_TILES, balance.TILE_PX
        surf = pygame.Surface((n * px, n * px), pygame.SRCALPHA)
        x0, y0 = cx * n, cy * n
        glyphs = {}
        for kind, (key, letter) in _TILE_MARKS.items():
            color = balance.OVERLAY_TILE_COLORS[key]
            glyphs[kind] = ((*color, balance.OVERLAY_TILE_ALPHA),
                            self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, letter, _brighter(color)))
        for y in range(y0, min(y0 + n, state.height)):
            for x in range(x0, min(x0 + n, state.width)):
                mark = glyphs.get(state.kinds[y * state.width + x])
                if mark is None:
                    continue
                rx, ry = (x - x0) * px, (y - y0) * px
                surf.fill(mark[0], (rx + 1, ry + 1, px - 2, px - 2))
                surf.blit(mark[1], mark[1].get_rect(center=(rx + px // 2, ry + px // 2)))
        return surf

    # `objects`: drawn every frame, only what is on screen.
    def _draw_objects(self, target, cam, state) -> None:
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        lw = balance.OVERLAY_LINE_PX
        fills = balance.OVERLAY_BARRICADE_FILL
        labels = []
        for obj in state.data.objects:
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            if obj.type == "barricade":
                planks, closet, front = obj.barricade_parts()
                r = r.union(pygame.Rect(front[0][0] * px, front[0][1] * px, px, px)).union(
                    pygame.Rect(front[-1][0] * px, front[-1][1] * px, px, px))
            if not r.colliderect(view):
                continue
            color = balance.OVERLAY_OBJECT_COLORS.get(obj.type, balance.OVERLAY_OBJECT_DEFAULT_COLOR)
            if obj.type == "barricade":
                for part, tiles in (("closet", closet), ("planks", planks), ("front", front)):
                    tile = self._fill(fills[part])
                    target.fblits([(tile, (tx * px - view.x, ty * px - view.y)) for tx, ty in tiles])
                rect = pygame.Rect(x * px - view.x, y * px - view.y, w * px, h * px)
            else:
                rect = r.move(-view.x, -view.y)
            pygame.draw.rect(target, color, rect, lw)
            labels.append((self._label(obj, color), rect))
        for surf, rect in labels:                     # labels last, so outlines never cover them
            target.blit(surf, surf.get_rect(midbottom=(rect.centerx, rect.top - 1)))

    # `hitboxes`: the real circles (from the objects' own hitbox values, not the drawing).
    def _draw_hitboxes(self, target, cam, world) -> None:
        p = getattr(world, "player", None)
        if p is None:
            return
        px = balance.TILE_PX
        lw = balance.OVERLAY_LINE_PX
        center = cam.world_to_screen(p.x * px, p.y * px)
        pygame.draw.circle(target, balance.OVERLAY_INTERACT_COLOR, center, round(balance.INTERACT_RADIUS * px), 1)
        pygame.draw.circle(target, balance.OVERLAY_HITBOX_COLOR, center, round(p.hitbox * px), lw)
        reach = (balance.INTERACT_RADIUS * px)
        end = (center[0] + math.cos(p.facing) * reach, center[1] + math.sin(p.facing) * reach)
        pygame.draw.line(target, balance.OVERLAY_FACING_COLOR, center, end, 1)

    def _fill(self, color) -> pygame.Surface:
        key = (tuple(color), balance.OVERLAY_TILE_ALPHA, balance.TILE_PX)
        surf = self._fills.get(key)
        if surf is None:
            px = balance.TILE_PX
            surf = pygame.Surface((px, px), pygame.SRCALPHA)
            surf.fill((*color, balance.OVERLAY_TILE_ALPHA), (1, 1, px - 2, px - 2))
            self._fills[key] = surf
        return surf

    def _label(self, obj, color) -> pygame.Surface:
        text = f"#{obj.id} {obj.type}"
        if obj.type == "door":
            text += f" tier {obj.props.get('tier')}"
        elif obj.type == "gate":
            text += f" {obj.props.get('opens')}"
        elif obj.type == "barricade":
            text += f" w{obj.barricade_width}"
        key = (text, tuple(color))
        surf = self._labels.get(key)
        if surf is None:
            t = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, color)
            surf = pygame.Surface((t.get_width() + 4, t.get_height()), pygame.SRCALPHA)
            surf.fill((0, 0, 0, balance.OVERLAY_LABEL_ALPHA))
            surf.blit(t, (2, 0))
            self._labels[key] = surf
        return surf


# ---- commands (doc 13 §6.1) ----------------------------------------------------------------------
def register_commands(reg) -> None:
    def overlay(ctx, name, state=None):
        ov = ctx.require_dev().overlays
        on = (name not in ov.on) if state is None else state == "on"
        ov.set(name, on)
        extra = " (diagnostics are hidden: F10 / 'hideall off')" if ctx.dev.hidden and on else ""
        return f"Overlay {name} {'on' if on else 'off'}.{extra}"

    def overlay_list(ctx):
        on = ctx.dev.overlays.on if ctx.dev is not None else set()
        return [f"{n}: {'on' if n in on else 'off'} — {about}" for n, about in OVERLAYS.items()]

    def overlay_clear(ctx):
        ctx.require_dev().overlays.on.clear()
        return "Every overlay off."

    reg.add("overlay", overlay, args=[Arg("name", CHOICE, choices=lambda ctx: list(OVERLAYS), what="overlay"),
                                      Arg("state", ONOFF, optional=True)],
            help="show / hide one overlay (no state = toggle)", example="overlay tiles on")
    reg.add("overlay list", overlay_list, help="every overlay, on or off, and what it shows")
    reg.add("overlay clear", overlay_clear, help="turn every overlay off")
