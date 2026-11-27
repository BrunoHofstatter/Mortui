"""Bakes the static map into 32 x 32-tile chunk surfaces once (plan §2.3).

Baked: floors (tinted per room), walls (dark, tinted with the rooms they touch), `O` darker, `+` lighter,
closets, and the FLOOR under door, gate and plank footprints. Doors, gates and planks are drawn as
objects on top (renderer.py) and are never re-baked during play. Room tints are baked in, so changing
them needs `reload map` (doc 13 §9).

Slice 11: props. Every obstacle group is drawn once (render/props.py: shadow, base block, its kind's art,
tint, outline) and blitted into each chunk it overlaps, on top of the tiles. `reload assets` / `art` re-bake.

Slice 12: floor materials (render/floors.py: one tinted pattern texture per room and material, a tile-sized piece
copied per floor tile, carpet borders, oval rugs, the Alchemy Lab's carved channels), then the props, then the
light fixtures (SVG light_<kind>, world/lights.py) on top. Layer order: tiles, rugs, channels, props, fixtures.
"""

from __future__ import annotations

import pygame

import time

import balance
from mortui.render.floors import FLOORISH, FloorBake
from mortui.render.props import PropBake
from mortui.world import lights as lights_mod
from mortui.world import mapstate as ms


def _mix(a, b, t: float):
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def _scale(c, f: float):
    return (round(c[0] * f), round(c[1] * f), round(c[2] * f))


def _shift(c, d: int):
    return tuple(min(255, max(0, v + d)) for v in c)


class TileColors:
    """Tile color rules, with a cache per (kind, rooms, checker) so the bake stays fast."""

    def __init__(self, state: ms.MapState):
        self.state = state
        self._room_names = {letter: room.name for letter, room in state.data.rooms.items()}
        self._cache: dict = {}

    def _tint(self, base, rooms: tuple[str, ...]):
        if not rooms:
            return base
        out = [0.0, 0.0, 0.0]
        for letter in rooms:
            name = self._room_names.get(letter, "")
            tint = balance.ROOM_TINTS.get(name)
            strength = balance.ROOM_TINT_STRENGTH_OVERRIDE.get(name, balance.ROOM_TINT_STRENGTH)
            c = _mix(base, tint, strength) if tint else base
            for i in range(3):
                out[i] += c[i]
        return tuple(round(v / len(rooms)) for v in out)

    def color(self, kind: int, rooms: tuple[str, ...], checker: int):
        key = (kind, rooms, checker)
        c = self._cache.get(key)
        if c is not None:
            return c
        floor = _shift(balance.COLOR_FLOOR, balance.FLOOR_CHECKER if checker else 0)
        if kind in (ms.FLOOR, ms.DOOR_CLOSED, ms.DOOR_OPEN, ms.PLANK):
            c = self._tint(floor, rooms)                    # floor under footprints too
        elif kind == ms.TALL:
            c = self._tint(_scale(balance.COLOR_FLOOR, balance.OBSTACLE_TALL_DARKEN), rooms)
        elif kind == ms.LOW:
            c = self._tint(_mix(balance.COLOR_FLOOR, (255, 255, 255), balance.OBSTACLE_LOW_LIGHTEN), rooms)
        elif kind == ms.WALL_KIND:
            c = self._tint(balance.COLOR_WALL, rooms)
        elif kind == ms.CLOSET:
            c = self._tint(balance.COLOR_CLOSET, rooms)
        else:
            c = None
        self._cache[key] = c
        return c


class MapChunks:
    def __init__(self, state: ms.MapState, assets=None, region: tuple[int, int, int, int] | None = None):
        self.state = state
        self.assets = assets
        self.region = region                                # tiles (x0, y0, x1, y1): bake only these chunks
                                                            # (the main menu's background, slice 24); None = all
        self.props: PropBake | None = None
        self.floors: FloorBake | None = None
        self.fixtures: list[tuple[pygame.Surface, pygame.Rect]] = []
        self.bake_ms = 0.0                                  # last bake's wall time (test panels / log)
        self.chunk_tiles = balance.CHUNK_TILES
        self.tile_px = balance.TILE_PX
        self.chunk_px = self.chunk_tiles * self.tile_px
        self.cols = -(-state.width // self.chunk_tiles)
        self.rows = -(-state.height // self.chunk_tiles)
        self.chunks: dict[tuple[int, int], pygame.Surface] = {}
        self.bake()

    def bake(self) -> None:
        t0 = time.perf_counter()
        colors = TileColors(self.state)
        self.floors = FloorBake(self.state)
        self.props = PropBake(self.state, self.assets)
        props = self.props.build()
        self.fixtures = self._fixtures()
        cp = self.chunk_px
        per_chunk: dict[tuple[int, int], list] = {}
        for surf, rect in self.floors.rugs + props + self.fixtures:
            for cy in range(max(0, rect.top // cp), min(self.rows - 1, (rect.bottom - 1) // cp) + 1):
                for cx in range(max(0, rect.left // cp), min(self.cols - 1, (rect.right - 1) // cp) + 1):
                    per_chunk.setdefault((cx, cy), []).append((surf, (rect.x - cx * cp, rect.y - cy * cp)))
        rug_ids = {id(s) for s, _ in self.floors.rugs}
        self.chunks.clear()
        n = self.chunk_tiles
        for cy in range(self.rows):
            for cx in range(self.cols):
                if self.region is not None:
                    x0, y0, x1, y1 = self.region
                    if cx * n > x1 or (cx + 1) * n <= x0 or cy * n > y1 or (cy + 1) * n <= y0:
                        continue
                surf = self._bake_chunk(cx, cy, colors)
                if surf is not None:
                    blits = per_chunk.get((cx, cy)) or []
                    n_rugs = sum(1 for s, _ in blits if id(s) in rug_ids)          # rugs come first
                    if n_rugs:
                        surf.blits(blits[:n_rugs], doreturn=False)
                    self.floors.draw_circuits(surf, cx * cp, cy * cp)
                    if blits[n_rugs:]:
                        surf.blits(blits[n_rugs:], doreturn=False)
                    self.chunks[(cx, cy)] = surf
        self.bake_ms = (time.perf_counter() - t0) * 1000

    def _bake_chunk(self, cx: int, cy: int, colors: TileColors) -> pygame.Surface | None:
        st, n, px = self.state, self.chunk_tiles, self.tile_px
        x0, y0 = cx * n, cy * n
        x1, y1 = min(x0 + n, st.width), min(y0 + n, st.height)
        if all(st.kinds[y * st.width + x] == ms.OUTSIDE for y in range(y0, y1) for x in range(x0, x1)):
            return None
        surf = pygame.Surface((self.chunk_px, self.chunk_px)).convert()
        surf.fill(balance.COLOR_BACKGROUND)
        outline = balance.COLOR_OUTLINE
        lw = balance.OBSTACLE_OUTLINE_PX
        floors = self.floors
        pieces = []
        edged = []
        for y in range(y0, y1):
            for x in range(x0, x1):
                i = y * st.width + x
                kind = st.kinds[i]
                rx, ry = (x - x0) * px, (y - y0) * px
                if kind in FLOORISH:
                    piece = floors.tile_blit(i, x, y, (rx, ry))
                    if piece is not None:
                        pieces.append(piece)
                        if floors.edges[i]:
                            edged.append((i, rx, ry))
                        continue
                c = colors.color(kind, st.rooms[i], (x + y) & 1)
                if c is None:
                    continue
                surf.fill(c, (rx, ry, px, px))
                if kind in (ms.TALL, ms.LOW) and lw > 0:
                    # Outline where the obstacle group ends.
                    if st.kind(x, y - 1) != kind:
                        surf.fill(outline, (rx, ry, px, lw))
                    if st.kind(x, y + 1) != kind:
                        surf.fill(outline, (rx, ry + px - lw, px, lw))
                    if st.kind(x - 1, y) != kind:
                        surf.fill(outline, (rx, ry, lw, px))
                    if st.kind(x + 1, y) != kind:
                        surf.fill(outline, (rx + px - lw, ry, lw, px))
        if pieces:
            surf.blits(pieces, doreturn=False)
        for i, rx, ry in edged:
            floors.draw_edges(surf, i, rx, ry)
        return surf

    def _fixtures(self) -> list[tuple[pygame.Surface, pygame.Rect]]:
        """Light fixtures (doc 12 A6): the unlit drawing of every light, centered on its tile. The glow is drawn
        on top during play (render/lighting.py)."""
        px = balance.TILE_PX
        out = []
        for li in lights_mod.build(self.state):
            d = max(2, round(li.stats()["size"] * px))
            img = self.assets.art(li.look, (d, d)) if self.assets is not None else None
            if img is None:
                img = pygame.Surface((d, d), pygame.SRCALPHA)
                pygame.draw.circle(img, balance.COLOR_LIGHT_FIXTURE_FALLBACK, (d // 2, d // 2), d // 2)
                pygame.draw.circle(img, balance.COLOR_OUTLINE, (d // 2, d // 2), d // 2, 1)
            out.append((img, img.get_rect(center=(round(li.x * px), round(li.y * px)))))
        return out

    def draw(self, target: pygame.Surface, cam_x: float, cam_y: float) -> int:
        """Blit the chunks on screen. Returns how many were drawn."""
        sw, sh = target.get_size()
        cp = self.chunk_px
        ox, oy = round(cam_x), round(cam_y)                 # same origin for culling and drawing
        c0, c1 = max(0, ox // cp), min(self.cols - 1, (ox + sw - 1) // cp)
        r0, r1 = max(0, oy // cp), min(self.rows - 1, (oy + sh - 1) // cp)
        blits = []
        for cy in range(r0, r1 + 1):
            for cx in range(c0, c1 + 1):
                surf = self.chunks.get((cx, cy))
                if surf is not None:
                    blits.append((surf, (cx * cp - ox, cy * cp - oy)))
        target.fblits(blits)
        return len(blits)
