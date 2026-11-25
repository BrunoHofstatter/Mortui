"""Floor materials (doc 12 B6 room table; slice 12). Built once when the map chunks are baked, never during play.

Every room has a base material and zones of other materials (balance.FLOOR_MATERIALS): a carpet inset from the
walls, a runner through the middle, paths around props, oval rugs, the Alchemy Lab's carved circuits. Each
material is a small pattern texture (FLOOR_TEXTURES: boards, parquet, carpet, tiles, diamonds, grass, gravel,
hide, slabs) drawn with pygame.draw from fixed hashes (no random), FLOOR_TEXTURE_TILES square and world-aligned,
so neighboring tiles join seamlessly. Each texture gets its room's tint once (the same ROOM_TINTS mix as walls and
props), so the bake just copies one tile-sized piece per floor tile.

Rooms come from the tile -> rooms table (world/mapstate.py): obstacle tiles count as their room (a carpet runs
under the furniture), door / gate footprints take the floor of their first room, plank rows their barricade's.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.render.props import _mix_fill
from mortui.world import lights as lights_mod
from mortui.world import mapstate as ms

FLOORISH = (ms.FLOOR, ms.DOOR_CLOSED, ms.DOOR_OPEN, ms.PLANK)
_IN_ROOM = (ms.FLOOR, ms.TALL, ms.LOW)


def _h(*vals: int) -> float:
    """A fixed pseudo-random number 0..1 from whole numbers."""
    h = 2166136261
    for v in vals:
        h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 2246822519) & 0xFFFFFFFF
    h ^= h >> 13
    return h / 0xFFFFFFFF


def _vary(c, amount: int, r: float):
    d = round((r * 2 - 1) * amount)
    return tuple(min(255, max(0, v + d)) for v in c)


# ---- pattern textures --------------------------------------------------------------------------------------
def texture(material: str) -> pygame.Surface:
    """The material's pattern, FLOOR_TEXTURE_TILES tiles square (untinted)."""
    tex = balance.FLOOR_TEXTURES.get(material) or balance.FLOOR_TEXTURES[balance.FLOOR_DEFAULT_MATERIAL]
    px = balance.TILE_PX
    size = balance.FLOOR_TEXTURE_TILES * px
    surf = pygame.Surface((size, size))
    surf.fill(tex["color"])
    seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(material))
    _PATTERNS[tex["pattern"]](surf, tex, size, px, seed)
    return surf


def _wrap_rects(rect: pygame.Rect, size: int):
    """The rect and its copies shifted by the texture size, so shapes crossing an edge come back on the other side."""
    for dx in (-size, 0, size):
        for dy in (-size, 0, size):
            r = rect.move(dx, dy)
            if r.right > 0 and r.bottom > 0 and r.left < size and r.top < size:
                yield r


def _boards(surf, tex, size, px, seed):
    length = balance.FLOOR_BOARD_TILES[0] * px
    width = max(2, round(balance.FLOOR_BOARD_TILES[1] * px))
    for row in range(size // width):
        y = row * width
        off = int(_h(seed, row) * (length // px)) * px
        for k in range(size // length + 1):
            x = off + k * length - length
            color = _vary(tex["color"] if (row + k) % 3 else tex["accent"], tex["vary"], _h(seed, row, k % (size // length)))
            for r in _wrap_rects(pygame.Rect(x, y, length, width), size):
                surf.fill(color, r)
                surf.fill(tex["line"], (r.x, r.y, 1, r.h))
            gy = y + 2 + int(_h(seed, row, k, 7) * max(1, width - 4))
            for r in _wrap_rects(pygame.Rect(x + 6, gy, length // 2, 1), size):
                surf.fill(_vary(color, 4, 0.0), r)
        surf.fill(tex["line"], (0, y + width - 1, size, 1))


def _parquet(surf, tex, size, px, seed):
    slats = 4
    w = px // slats
    n = size // px
    for ty in range(n):
        for tx in range(n):
            across = (tx + ty) % 2 == 0
            for s in range(slats):
                color = _vary(tex["color"], tex["vary"], _h(seed, tx, ty, s))
                r = (tx * px + s * w, ty * px, w, px) if across else (tx * px, ty * px + s * w, px, w)
                surf.fill(color, r)
                line = (r[0], r[1], 1, r[3]) if across else (r[0], r[1], r[2], 1)
                surf.fill(tex["line"], line)
    step = balance.FLOOR_PARQUET_INLAY_TILES * px
    for k in range(0, size, step):
        surf.fill(tex["accent"], (k, 0, 2, size))
        surf.fill(tex["accent"], (0, k, size, 2))


def _carpet(surf, tex, size, px, seed):
    cell = balance.FLOOR_TILE_TILES * px
    for i in range(size * size // 16):
        x, y = int(_h(seed, i, 1) * size), int(_h(seed, i, 2) * size)
        surf.fill(_vary(tex["color"], tex["vary"] + 2, _h(seed, i, 3)), (x, y, 2, 2))
    for cy in range(0, size, cell):
        for cx in range(0, size, cell):
            c = (cx + cell // 2, cy + cell // 2)
            r = cell // 4
            pts = [(c[0], c[1] - r), (c[0] + r, c[1]), (c[0], c[1] + r), (c[0] - r, c[1])]
            pygame.draw.polygon(surf, tex["accent"], pts)
            surf.fill(tex["accent"], (cx, cy, 2, 2))


def _tiles(surf, tex, size, px, seed):
    cell = balance.FLOOR_TILE_TILES * px
    for j, cy in enumerate(range(0, size, cell)):
        for i, cx in enumerate(range(0, size, cell)):
            base = tex["color"] if (i + j) % 2 == 0 else tex["accent"]
            surf.fill(_vary(base, tex["vary"], _h(seed, i, j)), (cx, cy, cell, cell))
            surf.fill(tex["line"], (cx, cy, cell, 1))
            surf.fill(tex["line"], (cx, cy, 1, cell))


def _diamonds(surf, tex, size, px, seed):
    cell = balance.FLOOR_TILE_TILES * px
    h = cell // 2
    for j, cy in enumerate(range(0, size, cell)):
        for i, cx in enumerate(range(0, size, cell)):
            surf.fill(_vary(tex["color"], tex["vary"], _h(seed, i, j)), (cx, cy, cell, cell))
            pts = [(cx + h, cy), (cx + cell, cy + h), (cx + h, cy + cell), (cx, cy + h)]
            pygame.draw.polygon(surf, _vary(tex["accent"], tex["vary"], _h(seed, i, j, 5)), pts)
            pygame.draw.polygon(surf, tex["line"], pts, 1)


def _scatter(surf, tex, size, px, seed, draw):
    n = balance.FLOOR_DETAIL_PER_TILE * (size // px) ** 2
    for i in range(n):
        x, y = int(_h(seed, i, 1) * size), int(_h(seed, i, 2) * size)
        draw(i, x, y, _h(seed, i, 3), _h(seed, i, 4))


def _grass(surf, tex, size, px, seed):
    def blade(i, x, y, a, b):
        color = tex["accent"] if a < 0.5 else tex["line"]
        length = 3 + int(b * 4)
        lean = int((a - 0.5) * 4)
        for r in _wrap_rects(pygame.Rect(x - 3, y - length, 7, length + 1), size):
            ox, oy = r.x - (x - 3), r.y - (y - length)
            pygame.draw.line(surf, color, (x + ox, y + oy), (x + lean + ox, y - length + oy))
    _scatter(surf, tex, size, px, seed, blade)


def _gravel(surf, tex, size, px, seed):
    def stone(i, x, y, a, b):
        color = _vary(tex["accent"] if a < 0.55 else tex["line"], tex["vary"], b)
        rad = 1 + int(b * 2)
        for r in _wrap_rects(pygame.Rect(x - rad, y - rad, rad * 2, rad * 2), size):
            pygame.draw.circle(surf, color, r.center, rad)
    _scatter(surf, tex, size, px, seed, stone)


def _hide(surf, tex, size, px, seed):
    def spot(i, x, y, a, b):
        if i % 3:
            return
        w, h = 4 + int(a * 10), 3 + int(b * 7)
        for r in _wrap_rects(pygame.Rect(x, y, w, h), size):
            pygame.draw.ellipse(surf, _vary(tex["accent"], 6, a), r)
    _scatter(surf, tex, size, px, seed, spot)


def _slabs(surf, tex, size, px, seed):
    cell = balance.FLOOR_TILE_TILES * px
    for j, cy in enumerate(range(0, size, cell)):
        off = (cell // 2) if j % 2 else 0
        for i in range(size // cell + 1):
            x = off + i * cell - cell
            color = _vary(tex["color"] if (i + j) % 3 else tex["accent"], tex["vary"], _h(seed, i % (size // cell), j))
            for r in _wrap_rects(pygame.Rect(x, cy, cell, cell), size):
                surf.fill(color, r)
                surf.fill(tex["line"], (r.x, r.y, 1, r.h))
                surf.fill(tex["line"], (r.x, r.y, r.w, 1))
            k = int(_h(seed, i, j, 9) * 4)
            for r in _wrap_rects(pygame.Rect(x + 4 + k * 3, cy + 6 + k * 4, 6, 1), size):
                surf.fill(_vary(color, 6, 0.0), r)


_PATTERNS = {"boards": _boards, "parquet": _parquet, "carpet": _carpet, "tiles": _tiles, "diamonds": _diamonds,
             "grass": _grass, "gravel": _gravel, "hide": _hide, "slabs": _slabs}


# ---- which material where ------------------------------------------------------------------------------
class FloorBake:
    """Per floor tile: its texture piece; plus carpet edges, rugs and circuit grooves for the chunk bake."""

    def __init__(self, state):
        self.state = state
        data = state.data
        self.names = {r: data.room_name(r) for r in data.rooms}
        n = state.width * state.height
        self.key: list[tuple | None] = [None] * n          # tile -> (room, material)
        self.edges = bytearray(n)                           # carpet border sides: 1 up, 2 down, 4 left, 8 right
        self.textures: dict[tuple, pygame.Surface] = {}
        self._raw: dict[str, pygame.Surface] = {}
        self.rugs: list[tuple[pygame.Surface, pygame.Rect]] = []
        self.circuits = lights_mod.circuits(state)
        self.zone_tiles: dict[str, int] = {}                # "Room: material" -> tiles (test panel / log)
        self._assign()
        self._build_rugs()

    def spec(self, room: str | None) -> dict:
        return balance.FLOOR_MATERIALS.get(self.names.get(room, ""), {})

    def _room_tiles(self) -> dict[str, list[int]]:
        st = self.state
        out: dict[str, list[int]] = {}
        for i, kind in enumerate(st.kinds):
            if kind in _IN_ROOM and len(st.rooms[i]) == 1:
                out.setdefault(st.rooms[i][0], []).append(i)
        return out

    def _assign(self) -> None:
        st = self.state
        w = st.width
        per_room = self._room_tiles()
        mat = {}
        for room, tiles in per_room.items():
            spec = self.spec(room)
            base = spec.get("base", balance.FLOOR_DEFAULT_MATERIAL)
            for i in tiles:
                mat[i] = base
            inside = set(tiles)
            xs = [i % w for i in tiles]
            ys = [i // w for i in tiles]
            bx, by, bw, bh = min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
            for material, inset in spec.get("carpet", []):
                dist = self._edge_distance(inside)
                for i in tiles:
                    if dist.get(i, 0) >= inset:
                        mat[i] = material
            for material, axis, width, offset in spec.get("runner", []):
                if axis == "x":
                    start = round(by + bh / 2 - width / 2) + offset
                    for i in tiles:
                        if start <= i // w < start + width:
                            mat[i] = material
                else:
                    start = round(bx + bw / 2 - width / 2) + offset
                    for i in tiles:
                        if start <= i % w < start + width:
                            mat[i] = material
            for material, kinds, reach in spec.get("around", []):
                near = set()
                for g in st.prop_groups:
                    if g.room == room and g.kind in kinds:
                        for tx, ty in g.tiles:
                            for yy in range(ty - reach, ty + reach + 1):
                                for xx in range(tx - reach, tx + reach + 1):
                                    near.add(yy * w + xx)
                for i in tiles:
                    if i in near:
                        mat[i] = material
        # Doors / gates take their first room's base floor, plank rows their barricade's.
        for i, kind in enumerate(st.kinds):
            rooms = st.rooms[i]
            if kind in (ms.DOOR_CLOSED, ms.DOOR_OPEN, ms.PLANK) and rooms:
                mat[i] = self.spec(sorted(rooms)[0]).get("base", balance.FLOOR_DEFAULT_MATERIAL)
        for i, m in mat.items():
            rooms = st.rooms[i]
            room = sorted(rooms)[0] if rooms else None
            self.key[i] = (room, m)
            label = f"{self.names.get(room, '-')}: {m}"
            self.zone_tiles[label] = self.zone_tiles.get(label, 0) + 1
        # Carpet borders: carpet-pattern tiles whose neighbor has another material.
        for i, m in mat.items():
            tex = balance.FLOOR_TEXTURES.get(m, {})
            if tex.get("pattern") != "carpet" or m == self.spec(st.rooms[i][0] if st.rooms[i] else None).get("base"):
                continue
            x, y = i % w, i // w
            bits = 0
            for bit, (nx, ny) in ((1, (x, y - 1)), (2, (x, y + 1)), (4, (x - 1, y)), (8, (x + 1, y))):
                j = ny * w + nx
                if not st.in_bounds(nx, ny) or mat.get(j) != m:
                    bits |= bit
            self.edges[i] = bits

    def _edge_distance(self, inside: set[int]) -> dict[int, int]:
        """Tile -> steps (8 neighbors) to the nearest tile outside the room (walls, doors, outside)."""
        st = self.state
        w = st.width
        dist: dict[int, int] = {}
        q = deque()
        for i in inside:
            x, y = i % w, i // w
            if any((y + dy) * w + (x + dx) not in inside for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                dist[i] = 0
                q.append(i)
        while q:
            i = q.popleft()
            x, y = i % w, i // w
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    j = (y + dy) * w + (x + dx)
                    if j in inside and j not in dist:
                        dist[j] = dist[i] + 1
                        q.append(j)
        return dist

    # ---- textures ----
    def tinted(self, room: str | None, material: str) -> pygame.Surface:
        key = (room, material)
        surf = self.textures.get(key)
        if surf is None:
            raw = self._raw.get(material)
            if raw is None:
                raw = self._raw[material] = texture(material)
            surf = raw.copy()
            name = self.names.get(room, "")
            tint = balance.ROOM_TINTS.get(name)
            if tint:
                _mix_fill(surf, tint, balance.ROOM_TINT_STRENGTH_OVERRIDE.get(name, balance.ROOM_TINT_STRENGTH))
            surf = surf.convert()
            self.textures[key] = surf
        return surf

    def tile_blit(self, i: int, x: int, y: int, dest: tuple[int, int]):
        """(texture, dest, area) for floor tile i at map tile (x, y), or None (no material)."""
        key = self.key[i]
        if key is None:
            return None
        px = balance.TILE_PX
        n = balance.FLOOR_TEXTURE_TILES
        return self.tinted(*key), dest, pygame.Rect((x % n) * px, (y % n) * px, px, px)

    def draw_edges(self, surf: pygame.Surface, i: int, rx: int, ry: int) -> None:
        bits = self.edges[i]
        if not bits:
            return
        key = self.key[i]
        color = balance.FLOOR_TEXTURES[key[1]]["line"]
        name = self.names.get(key[0], "")
        tint = balance.ROOM_TINTS.get(name)
        if tint:
            s = balance.ROOM_TINT_STRENGTH_OVERRIDE.get(name, balance.ROOM_TINT_STRENGTH)
            color = tuple(round(c + (t - c) * s) for c, t in zip(color, tint))
        px = balance.TILE_PX
        inset, lw = balance.FLOOR_CARPET_BORDER
        if lw <= 0:
            return
        if bits & 1:
            surf.fill(color, (rx, ry + inset, px, lw))
        if bits & 2:
            surf.fill(color, (rx, ry + px - inset - lw, px, lw))
        if bits & 4:
            surf.fill(color, (rx + inset, ry, lw, px))
        if bits & 8:
            surf.fill(color, (rx + px - inset - lw, ry, lw, px))

    # ---- rugs (smooth shapes, world pixels) ----
    def _build_rugs(self) -> None:
        st = self.state
        w = st.width
        per_room = self._room_tiles()
        px = balance.TILE_PX
        for room, tiles in sorted(per_room.items()):
            spec = self.spec(room)
            if not spec.get("rugs"):
                continue
            xs = [i % w for i in tiles]
            ys = [i // w for i in tiles]
            bx, by, bw, bh = min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
            for material, spots in spec["rugs"]:
                for fx, fy, rw, rh in spots:
                    cx, cy = (bx + fx * bw) * px, (by + fy * bh) * px
                    self.rugs.append(self._rug(room, material, cx, cy, rw * px, rh * px))

    def _rug(self, room, material, cx, cy, w, h):
        """An animal-hide-like oval: a body and four leg lobes, filled with the material, outlined."""
        lw = balance.FLOOR_RUG_OUTLINE_PX
        pad = lw + 2
        leg_w, leg_h = w * 0.28, h * 0.32
        size = (math.ceil(w + leg_w + 2 * pad), math.ceil(h + leg_h + 2 * pad))
        ox, oy = size[0] / 2, size[1] / 2
        shapes = [pygame.Rect(0, 0, round(w), round(h))]
        shapes[0].center = (round(ox), round(oy))
        for sx in (-1, 1):
            for sy in (-1, 1):
                r = pygame.Rect(0, 0, round(leg_w), round(leg_h))
                r.center = (round(ox + sx * w * 0.42), round(oy + sy * h * 0.42))
                shapes.append(r)
        outline = pygame.Surface(size, pygame.SRCALPHA)
        line = balance.FLOOR_TEXTURES[material]["line"]
        for r in shapes:
            pygame.draw.ellipse(outline, (*line, 255), r.inflate(2 * lw, 2 * lw))
        fill = pygame.Surface(size, pygame.SRCALPHA)
        tex = self.tinted(room, material)
        for yy in range(0, size[1], tex.get_height()):
            for xx in range(0, size[0], tex.get_width()):
                fill.blit(tex, (xx, yy))
        mask = pygame.Surface(size, pygame.SRCALPHA)
        for r in shapes:
            pygame.draw.ellipse(mask, (255, 255, 255, 255), r)
        fill.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        name = self.names.get(room, "")
        tint = balance.ROOM_TINTS.get(name)
        if tint:
            _mix_fill(outline, tint, balance.ROOM_TINT_STRENGTH_OVERRIDE.get(name, balance.ROOM_TINT_STRENGTH))
        outline.blit(fill, (0, 0))
        rect = outline.get_rect(center=(round(cx), round(cy)))
        return outline.convert_alpha(), rect

    def draw_circuits(self, surf: pygame.Surface, x0: int, y0: int) -> None:
        """The carved channels (power off look) into a chunk whose top-left is at world px (x0, y0)."""
        if not self.circuits:
            return
        px = balance.TILE_PX
        color = balance.COLOR_CIRCUIT_GROOVE
        lw = balance.CIRCUIT_GROOVE_PX
        rect = surf.get_rect()
        for (ax, ay), (bx, by) in self.circuits:
            a = (round(ax * px) - x0, round(ay * px) - y0)
            b = (round(bx * px) - x0, round(by * px) - y0)
            seg = pygame.Rect(min(a[0], b[0]) - 8, min(a[1], b[1]) - 8, abs(a[0] - b[0]) + 16, abs(a[1] - b[1]) + 16)
            if not seg.colliderect(rect):
                continue
            pygame.draw.line(surf, color, a, b, lw)
            for p in (a, b):
                pygame.draw.circle(surf, color, p, balance.CIRCUIT_NODE_PX)
