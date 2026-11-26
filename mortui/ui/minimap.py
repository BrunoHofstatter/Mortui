"""Corner minimap (top-right, north-up) and Hold-Tab full mansion map (doc 02 §8, doc 12 B6, C1).

Reads World only; never changes state.
- Locked rooms are grayed out; unlocked rooms show in their room tint color (balance.ROOM_TINTS).
- Player shown as a directional arrow (north-up; map never rotates). No enemies, no door/gate/barricade icons.
- Station icons (lucky chests, perk stations, armor stations, machines, power switch) appear ONLY for
  `world.visibility.map_icon_ids()` = seen (on screen in a visible room) UNION announced (moving chest).
- Full map (Tab held): semi-transparent overlay, game does NOT pause, all 11 rooms named from the start.
  Once the clue note is picked up (or while `clue browse` runs) the clue stands in a column right of the map
  (slice 19): the map is laid out narrower then (re-baked only when that changes).
- Performance: per-room patches are baked ONCE at match load; the composite map surface and scaled full map
  are updated ONLY when `world.unlocked` changes (at most 11 times a match).
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.data import texts
from mortui.ui import widgets
from mortui.world import mapstate as ms


def _mix(a, b, t: float):
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def _room_map_color(name: str) -> tuple[int, int, int]:
    """Bright, legible minimap fill color from the room's tint (doc 12 B6)."""
    tint = balance.ROOM_TINTS.get(name, balance.COLOR_FLOOR)
    return _mix(balance.COLOR_FLOOR, tint, 0.70)


def _draw_arrow(target: pygame.Surface, cx: float, cy: float, angle: float, radius: int) -> None:
    """Crisp directional arrow pointing along `angle` (radians, 0 = east, +y = south)."""
    ca, sa = math.cos(angle), math.sin(angle)
    px, py = -sa, ca
    tip = (cx + ca * radius * 1.25, cy + sa * radius * 1.25)
    left = (cx - ca * radius * 0.85 + px * radius * 0.75, cy - sa * radius * 0.85 + py * radius * 0.75)
    back = (cx - ca * radius * 0.35, cy - sa * radius * 0.35)
    right = (cx - ca * radius * 0.85 - px * radius * 0.75, cy - sa * radius * 0.85 - py * radius * 0.75)
    pts = [tip, left, back, right]
    pygame.draw.polygon(target, balance.COLOR_MINIMAP_PLAYER, pts)
    pygame.draw.polygon(target, balance.COLOR_OUTLINE, pts, 1)


def _draw_station_icon(target: pygame.Surface, obj_type: str, sx: int, sy: int, r: int,
                       announced_only: bool = False, locked: bool = False) -> None:
    """Distinct shape + color per station type (doc 12 A5: never color alone). A locked lucky chest is gray."""
    color = balance.MINIMAP_ICON_COLORS.get(obj_type, balance.COLOR_MENU_BORDER)
    if locked:
        color = balance.COLOR_MINIMAP_CHEST_LOCKED
    outline = balance.COLOR_OUTLINE
    if announced_only:
        pygame.draw.circle(target, balance.COLOR_MENU_GLOW, (sx, sy), r + 3, 1)
    if obj_type == "lucky_chest":
        rect = pygame.Rect(sx - r, sy - max(2, r - 1), r * 2, max(4, (r - 1) * 2))
        pygame.draw.rect(target, color, rect)
        pygame.draw.rect(target, outline, rect, 1)
    elif obj_type == "armor_station":
        pts = [(sx, sy - r), (sx + r, sy - r // 3), (sx + r * 3 // 4, sy + r // 2),
               (sx, sy + r), (sx - r * 3 // 4, sy + r // 2), (sx - r, sy - r // 3)]
        pygame.draw.polygon(target, color, pts)
        pygame.draw.polygon(target, outline, pts, 1)
    elif obj_type == "perk_station":
        pygame.draw.circle(target, color, (sx, sy), r)
        pygame.draw.circle(target, outline, (sx, sy), r, 1)
        pygame.draw.circle(target, balance.COLOR_MINIMAP_PLAYER, (sx, sy), max(1, r // 3))
    elif obj_type == "power_switch":
        pts = [(sx, sy - r - 1), (sx + r, sy + r), (sx - r, sy + r)]
        pygame.draw.polygon(target, color, pts)
        pygame.draw.polygon(target, outline, pts, 1)
    else:
        # Machines (upgrade, specialis, rota_fortunae): diamond
        pts = [(sx, sy - r), (sx + r, sy), (sx, sy + r), (sx - r, sy)]
        pygame.draw.polygon(target, color, pts)
        pygame.draw.polygon(target, outline, pts, 1)


def _draw_pickup_icon(target: pygame.Surface, sx: float, sy: float, r: int) -> None:
    """Max Ammo on the floor (doc 04 §7): a white-gold square with a dark cross (shape + color)."""
    rect = pygame.Rect(round(sx) - r, round(sy) - r, r * 2, r * 2)
    pygame.draw.rect(target, balance.COLOR_MINIMAP_PICKUP, rect)
    pygame.draw.rect(target, balance.COLOR_OUTLINE, rect, 1)
    pygame.draw.line(target, balance.COLOR_OUTLINE, (rect.centerx, rect.top + 1), (rect.centerx, rect.bottom - 2), 1)


class Minimap:
    NAMES = ("ROOM_TINTS", "MINIMAP_SIZE", "MINIMAP_ZOOM", "FULLMAP_MARGIN", "FONT_SIZE_FULLMAP_ROOM",
             "CLUE_FULLMAP_W", "CLUE_FULLMAP_GAP",
             "COLOR_MINIMAP_BG", "COLOR_MINIMAP_LOCKED", "COLOR_MINIMAP_WALL", "COLOR_MINIMAP_OBSTACLE",
             "COLOR_MINIMAP_ROOM_TEXT", "COLOR_MINIMAP_ROOM_LOCKED_TEXT")

    def __init__(self, app, world):
        self.app = app
        self.world = world
        self.forced_fullmap = False                    # test command `fullmap on|off`
        self._locked_base: pygame.Surface | None = None
        self._room_patches: dict[str, tuple[tuple[int, int], pygame.Surface]] = {}
        self._current_map: pygame.Surface | None = None
        self._full_labeled: pygame.Surface | None = None
        self._full_rect = pygame.Rect(0, 0, 1, 1)
        self._full_scale = 1.0
        self._mini_surf: pygame.Surface | None = None
        self._crop_surf: pygame.Surface | None = None  # reused every frame (zero per-frame allocations)
        self._last_unlocked: frozenset | None = None
        self._clue_column = False                     # the full map leaves room for the clue on its right
        self.clue_panel = None                        # ui/clue_panel.CluePanel (the match scene sets it)
        self._label_points = world.map.data.room_label_points()
        app.assets.font("ui", balance.FONT_SIZE_MINIMAP_ROOM)
        app.assets.font("ui", balance.FONT_SIZE_FULLMAP_ROOM)
        self.bake()

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.bake()

    def bake(self) -> None:
        """Pre-bake 1 px/tile locked base and per-room unlocked patches once at match load."""
        st = self.world.map
        w, h = st.width, st.height
        base = pygame.Surface((w, h)).convert()
        base.fill(balance.COLOR_MINIMAP_BG)
        wall_c = balance.COLOR_MINIMAP_WALL
        obs_c = balance.COLOR_MINIMAP_OBSTACLE
        locked_c = balance.COLOR_MINIMAP_LOCKED

        room_tiles: dict[str, list[tuple[int, int, int]]] = {}
        kinds = st.kinds
        rooms = st.rooms
        for y in range(h):
            row = y * w
            for x in range(w):
                k = kinds[row + x]
                if k == ms.OUTSIDE or k == ms.CLOSET:
                    continue
                if k in (ms.WALL_KIND, ms.PLANK):
                    base.set_at((x, y), wall_c)
                elif k in (ms.TALL, ms.LOW):
                    base.set_at((x, y), obs_c)
                    r = rooms[row + x]
                    if len(r) == 1:
                        room_tiles.setdefault(r[0], []).append((x, y, k))
                else:
                    # Floor / doors
                    base.set_at((x, y), locked_c)
                    r = rooms[row + x]
                    if len(r) == 1:
                        room_tiles.setdefault(r[0], []).append((x, y, k))

        self._locked_base = base
        self._room_patches = {}
        for letter, tiles in room_tiles.items():
            if not tiles:
                continue
            xs = [t[0] for t in tiles]
            ys = [t[1] for t in tiles]
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            patch = pygame.Surface((x1 - x0 + 1, y1 - y0 + 1), pygame.SRCALPHA)
            name = st.data.room_name(letter)
            fc = (*_room_map_color(name), 255)
            oc = (*_mix(_room_map_color(name), balance.COLOR_MINIMAP_OBSTACLE, 0.55), 255)
            for tx, ty, k in tiles:
                patch.set_at((tx - x0, ty - y0), oc if k in (ms.TALL, ms.LOW) else fc)
            self._room_patches[letter] = ((x0, y0), patch.convert_alpha())

        self._current_map = base.copy()
        self._mini_surf = pygame.Surface((balance.MINIMAP_SIZE, balance.MINIMAP_SIZE)).convert()
        self._crop_surf = None
        self._last_unlocked = None
        self._sync_unlocked()

    def _sync_unlocked(self) -> None:
        from mortui.systems import clue as clue_sys
        unlocked = frozenset(self.world.unlocked)
        column = clue_sys.shown_clue(self.world) is not None
        if unlocked == self._last_unlocked and self._full_labeled is not None and column == self._clue_column:
            return
        self._clue_column = column
        self._last_unlocked = unlocked
        self._current_map.blit(self._locked_base, (0, 0))
        for letter in sorted(unlocked):
            entry = self._room_patches.get(letter)
            if entry is not None:
                pos, patch = entry
                self._current_map.blit(patch, pos)
        # Pre-scale full map surface + bake all 11 room name labels onto it once per door unlock
        sw, sh = balance.SCREEN_W, balance.SCREEN_H
        m = balance.FULLMAP_MARGIN
        pad = balance.MENU_PAD_PX
        side = balance.CLUE_FULLMAP_W + balance.CLUE_FULLMAP_GAP if column else 0
        avail_w = max(64, sw - 2 * m - 2 * pad - side)
        avail_h = max(64, sh - 2 * m - 2 * pad)
        mw, mh = self._current_map.get_size()
        scale = min(avail_w / mw, avail_h / mh)
        dw, dh = max(1, round(mw * scale)), max(1, round(mh * scale))
        self._full_scale = scale
        labeled = pygame.transform.scale(self._current_map, (dw, dh)).convert()
        assets = self.app.assets
        data = self.world.map.data
        for letter, (lx, ly) in sorted(self._label_points.items()):
            name = data.room_name(letter)
            color = balance.COLOR_MINIMAP_ROOM_TEXT if letter in unlocked else balance.COLOR_MINIMAP_ROOM_LOCKED_TEXT
            surf = assets.text("ui", balance.FONT_SIZE_FULLMAP_ROOM, name, color)
            rect = surf.get_rect(center=(round(lx * scale), round(ly * scale)))
            pill = rect.inflate(8, 2)
            bg = pygame.Surface(pill.size, pygame.SRCALPHA)
            bg.fill((*balance.COLOR_MINIMAP_BG, 165))
            labeled.blit(bg, pill)
            labeled.blit(surf, rect)
        self._full_labeled = labeled
        self._full_rect = pygame.Rect((sw - dw - side) // 2, (sh - dh) // 2, dw, dh)

    def fullmap_open(self) -> bool:
        return self.forced_fullmap or self.app.input.key_held(pygame.K_TAB)

    # ---- drawing ---------------------------------------------------------------------------------
    def draw_corner(self, target: pygame.Surface) -> pygame.Rect:
        """Top-right square minimap + room name underneath. Returns the full bounding rect (incl. room name)."""
        self._sync_unlocked()
        world = self.world
        p = world.player
        size = balance.MINIMAP_SIZE
        m = balance.HUD_MARGIN
        sw = target.get_width()
        box = pygame.Rect(sw - m - size, m, size, size)

        if p is not None:
            mw, mh = self._current_map.get_size()
            zoom = max(0.5, float(balance.MINIMAP_ZOOM))
            view_tiles = max(10, min(max(mw, mh), round(size / zoom)))
            if self._crop_surf is None or self._crop_surf.get_size() != (view_tiles, view_tiles):
                self._crop_surf = pygame.Surface((view_tiles, view_tiles)).convert()
            half = view_tiles / 2.0
            x0 = p.x - half
            y0 = p.y - half
            crop = self._crop_surf
            crop.fill(balance.COLOR_MINIMAP_BG)
            ix0, iy0 = math.floor(x0), math.floor(y0)
            src_x = max(0, ix0)
            src_y = max(0, iy0)
            src_w = min(mw, ix0 + view_tiles) - src_x
            src_h = min(mh, iy0 + view_tiles) - src_y
            if src_w > 0 and src_h > 0:
                crop.blit(self._current_map, (src_x - ix0, src_y - iy0), (src_x, src_y, src_w, src_h))
            pygame.transform.scale(crop, (size, size), self._mini_surf)
            self._mini_surf.set_alpha(balance.MINIMAP_ALPHA)
            target.blit(self._mini_surf, box.topleft)

            # Seen + announced station icons (only those inside the minimap box)
            vis = world.visibility
            shown_ids = vis.map_icon_ids()
            clip = target.get_clip()
            inner = box.inflate(-balance.MENU_BORDER_PX * 2, -balance.MENU_BORDER_PX * 2)
            target.set_clip(inner.clip(clip) if clip else inner)
            px_per_tile = size / view_tiles
            for obj in vis.seen_objects:
                if obj.id not in shown_ids:
                    continue
                ox, oy = obj.center
                sx = round(box.left + (ox - ix0) * px_per_tile)
                sy = round(box.top + (oy - iy0) * px_per_tile)
                if inner.inflate(16, 16).collidepoint(sx, sy):
                    ann_only = obj.id in vis.announced and obj.id not in vis.seen
                    _draw_station_icon(target, obj.type, sx, sy, balance.MINIMAP_ICON_PX, ann_only,
                                       obj.type == "lucky_chest" and obj.id != self.world.chest.active)
            for pk in world.pickups:                       # Max Ammo while it lies on the floor
                sx = box.left + (pk.x - ix0) * px_per_tile
                sy = box.top + (pk.y - iy0) * px_per_tile
                if inner.collidepoint(sx, sy):
                    _draw_pickup_icon(target, sx, sy, balance.MINIMAP_PICKUP_PX)
            # Player arrow (at exact sub-tile center, pointing in aim direction)
            px_s = box.left + (p.x - ix0) * px_per_tile
            py_s = box.top + (p.y - iy0) * px_per_tile
            _draw_arrow(target, px_s, py_s, p.facing, balance.MINIMAP_ARROW_PX)
            target.set_clip(clip)

        pygame.draw.rect(target, balance.COLOR_MENU_BORDER, box, balance.MENU_BORDER_PX)
        widgets.draw_corner_ornaments(target, box)

        # Room name under the minimap (doc 02 §8, doc 12 C1)
        here = world.visibility.here
        name_fn = world.map.data.room_name
        room_text = " / ".join(name_fn(r) for r in here) if here else texts.HUD_NO_ROOM
        label = self.app.assets.text("ui", balance.FONT_SIZE_MINIMAP_ROOM, room_text, balance.COLOR_MINIMAP_ROOM_TEXT)
        lrect = label.get_rect(midtop=(box.centerx, box.bottom + 4))
        shadow = self.app.assets.text("ui", balance.FONT_SIZE_MINIMAP_ROOM, room_text, balance.COLOR_OUTLINE)
        target.blit(shadow, lrect.move(1, 1))
        target.blit(label, lrect)
        return box.union(lrect)

    def draw_full(self, target: pygame.Surface) -> pygame.Rect | None:
        """Semi-transparent full mansion overlay while Tab is held (game does NOT pause). Zero per-frame allocs.
        Returns the clue column's rect (None without a clue)."""
        self._sync_unlocked()
        world = self.world
        pad = balance.MENU_PAD_PX
        panel = self._full_rect.inflate(pad * 2, pad * 2)
        widgets.draw_panel(target, panel, open_k=1.0, alpha=balance.FULLMAP_ALPHA)
        self._full_labeled.set_alpha(balance.FULLMAP_ALPHA)
        target.blit(self._full_labeled, self._full_rect.topleft)
        pygame.draw.rect(target, balance.COLOR_MENU_BORDER, self._full_rect, 1)

        scale = self._full_scale
        ox0, oy0 = self._full_rect.left, self._full_rect.top

        # Seen + announced station icons (drawn on top of baked room labels)
        vis = world.visibility
        shown_ids = vis.map_icon_ids()
        for obj in vis.seen_objects:
            if obj.id not in shown_ids:
                continue
            cx, cy = obj.center
            sx = round(ox0 + cx * scale)
            sy = round(oy0 + cy * scale)
            ann_only = obj.id in vis.announced and obj.id not in vis.seen
            _draw_station_icon(target, obj.type, sx, sy, balance.FULLMAP_ICON_PX, ann_only,
                               obj.type == "lucky_chest" and obj.id != self.world.chest.active)

        for pk in world.pickups:
            _draw_pickup_icon(target, ox0 + pk.x * scale, oy0 + pk.y * scale, balance.MINIMAP_PICKUP_PX + 1)
        # Player arrow on top
        p = world.player
        if p is not None and not p.dead:
            _draw_arrow(target, ox0 + p.x * scale, oy0 + p.y * scale, p.facing, balance.FULLMAP_ARROW_PX)
        if self._clue_column and self.clue_panel is not None:          # the clue next to the map (doc 07 §3)
            return self.clue_panel.draw(target, world, panel.right + balance.CLUE_FULLMAP_GAP, panel.top,
                                        balance.CLUE_FULLMAP_W)
        return None


# ---- commands (test tool) ------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import ONOFF, Arg

    def fullmap(ctx, state=None):
        scene = ctx.require_match()
        mm = scene.minimap
        mm.forced_fullmap = (not mm.forced_fullmap) if state is None else state == "on"
        return f"Full map overlay {'on' if mm.forced_fullmap else 'off'}."

    reg.add("fullmap", fullmap, args=[Arg("state", ONOFF, optional=True)],
            help="test tool: keep the Tab full-map overlay open (for screenshots / inspection)",
            example="fullmap on")
