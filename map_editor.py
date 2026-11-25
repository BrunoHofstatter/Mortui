"""Mortui map editor.

Run from the project folder:
    py map_editor.py               opens (or creates) maps/mansion
    py map_editor.py maps/other    opens (or creates) another map

Controls are listed in the left panel of the editor. Several maps can be
open at once (tabs); copy / paste works between them.

Prop tags (slice 11): the "Prop tag" tool (O) puts a tag on one tile of an
obstacle group (4-connected O / + tiles); the whole group is that prop. Pick its
kind in the properties panel (or [ ] on a selected tag). Groups are outlined with
their kind, untagged ones in orange (F4 toggles). Move a tag by dragging it.

Lights (slice 12): the "Light" tool (I) puts a chandelier, lamp or candle on any tile of a
room (floor or furniture; lights never block anything). Pick its kind in the properties
panel (or [ ]). A selected light shows its light radius (balance.LIGHT_KINDS). Lights are
proposed per room by tools/propose_lights.py.
"""

from __future__ import annotations

import glob
import math
import os
import shutil
import sys
import time
from collections import deque
from datetime import datetime

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_cos, _sin = math.cos, math.sin


def light_radius(kind) -> float | None:
    """A light kind's pool radius in tiles from balance.LIGHT_KINDS (None if balance can't be read)."""
    try:
        import balance
        return float(balance.LIGHT_KINDS[kind]["radius"])
    except Exception:  # noqa: BLE001 - the editor works without balance.py
        return None

from mortui.mapdata import (  # noqa: E402
    ARMOR_PIECES, ARMOR_TIERS, BARRICADE_FACING, BARRICADE_WIDTHS, DOOR_TIERS, EMPTY, FLOOR_NO_ROOM,
    GATE_OPENS, OBJECT_TYPES,
    LIGHT_KINDS, OBSTACLE_LOW, OBSTACLE_SOLID, PLAYER_SIZE_TILES, PROP_KINDS, ROOM_LETTERS, SCREEN_TILES, WALL,
    MapData, MapObject, Room, check_map, is_floor, is_obstacle,
)

# --------------------------------------------------------------------------
# Look
# --------------------------------------------------------------------------
LEFT_W = 240
RIGHT_W = 330
STATUS_H = 26
TAB_H = 28
ROOM_ROWS = 9
ZOOMS = [2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 20, 24, 32, 40, 48]
MAX_UNDO = 300
MAX_BACKUPS = 30

BG = (12, 11, 14)
PANEL = (30, 27, 33)
PANEL_2 = (42, 38, 47)
BORDER = (64, 58, 70)
TEXT = (228, 222, 232)
MUTED = (150, 143, 160)
ACCENT = (150, 36, 44)        # red carpet
GOLD = (232, 196, 100)
ERROR = (240, 96, 96)
WARN = (240, 175, 80)
OK = (115, 205, 125)
SELECT_COLOR = (255, 230, 80)

TILE_COLORS = {
    EMPTY: (22, 21, 25),
    WALL: (176, 170, 158),
    OBSTACLE_SOLID: (52, 42, 40),
    OBSTACLE_LOW: (206, 150, 70),
    FLOOR_NO_ROOM: (108, 108, 114),
}
TILE_NAMES = {
    EMPTY: "Empty",
    WALL: "Wall",
    OBSTACLE_SOLID: "Obstacle (blocks bullets)",
    OBSTACLE_LOW: "Obstacle (bullets pass)",
    FLOOR_NO_ROOM: "Floor (no room!)",
}

OBJECT_COLORS = {
    "player_start": (80, 220, 120),
    "door": (214, 172, 62),
    "gate": (172, 112, 232),
    "barricade": (164, 108, 56),
    "perk_station": (232, 92, 164),
    "power_switch": (250, 232, 80),
    "armor_station": (120, 172, 224),
    "upgrade_machine": (90, 204, 232),
    "specialis_machine": (242, 132, 62),
    "lucky_chest": (204, 152, 40),
    "clue": (242, 242, 242),
    "boss_spot": (210, 52, 52),
    "rota_fortunae": (176, 220, 70),
    "prop": (120, 230, 150),
    "light": (255, 214, 120),
}
LIGHT_MARK = {"chandelier": 0.48, "lamp": 0.36, "candle": 0.26}   # marker radius (x zoom) per light kind
PROP_OK = (120, 230, 150)         # tagged prop group outline + kind
PROP_UNTAGGED = WARN              # untagged group (or 2+ tags)

# --------------------------------------------------------------------------
# Tools
# --------------------------------------------------------------------------
PAINT_TOOLS = ("floor", "wall", "obstacle_solid", "obstacle_low", "erase")
TILE_TOOLS = [
    ("floor", "Floor (room)", pygame.K_1, "1"),
    ("wall", "Wall", pygame.K_2, "2"),
    ("obstacle_solid", "Obstacle: blocks bullets", pygame.K_3, "3"),
    ("obstacle_low", "Obstacle: bullets pass", pygame.K_4, "4"),
    ("bucket", "Bucket fill (room)", pygame.K_5, "5"),
    ("erase", "Erase", pygame.K_6, "6"),
]
SELECT_TOOL = ("select", "Select / move", pygame.K_v, "V")
OBJECT_TOOLS = [
    ("player_start", pygame.K_s, "S"),
    ("door", pygame.K_d, "D"),
    ("gate", pygame.K_t, "T"),
    ("barricade", pygame.K_b, "B"),
    ("perk_station", pygame.K_p, "P"),
    ("power_switch", pygame.K_w, "W"),
    ("armor_station", pygame.K_a, "A"),
    ("upgrade_machine", pygame.K_u, "U"),
    ("specialis_machine", pygame.K_m, "M"),
    ("lucky_chest", pygame.K_c, "C"),
    ("clue", pygame.K_n, "N"),
    ("boss_spot", pygame.K_x, "X"),
    ("rota_fortunae", pygame.K_f, "F"),
    ("prop", pygame.K_o, "O"),
    ("light", pygame.K_i, "I"),
]
TOOL_KEYS = {key: tid for tid, _, key, _ in TILE_TOOLS}
TOOL_KEYS[SELECT_TOOL[2]] = SELECT_TOOL[0]
TOOL_KEYS.update({key: tid for tid, key, _ in OBJECT_TOOLS})

ARMOR_SHORT = {"helmet": "Helm", "chestplate": "Chest", "leggings": "Legs", "boots": "Boots"}

HELP_LINES = [
    "Left drag: paint    Right: erase",
    "Shift + drag: rectangle",
    "R: rotate    Del: delete",
    "[ ]: barricade width (2-4) / prop or light kind",
    "Wheel: zoom    Middle / Space drag: pan",
    "Arrows: pan    Ctrl+Z / Ctrl+Y: undo / redo",
    "Ctrl+C / X / V: copy, cut, paste",
    "Pasting: R rotate, H / J flip, Esc cancel",
    "Ctrl+O: open map in a new tab",
    "Ctrl+Tab: next tab    Ctrl+W: close tab",
    "Home: fit map    L: link view of all tabs",
]


def floor_color(c):
    return tuple(int(v * 0.55 + 18) for v in c)


def bresenham(x0, y0, x1, y1):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        yield x0, y0
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def norm_rect(a, b):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return x0, y0, x1 - x0 + 1, y1 - y0 + 1


class Doc:
    """One open map = one tab. Its fields are reached through Editor
    properties (self.map, self.zoom, ...) that point at the current tab."""


# Everything that belongs to one map. Editor.<name> reads/writes the
# current tab's value (properties are added after the Editor class).
DOC_FIELDS = ("map", "path", "tile_surface", "labels", "selected", "region", "undo_stack", "redo_stack",
              "pending", "stroke_changed", "dirty", "issues", "issues_scroll", "rooms_scroll",
              "active_room", "zoom", "cam_x", "cam_y", "flash")


def same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class Editor:
    def __init__(self, path: str):
        pygame.init()
        info = pygame.display.Info()
        w = min(1600, max(1100, info.current_w - 80))
        h = min(920, max(700, info.current_h - 100))
        self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        pygame.key.start_text_input()
        self.clock = pygame.time.Clock()

        def font(size, bold=False):
            return pygame.font.SysFont("segoeui,arial", size, bold=bold)
        self.f_title = font(22, True)
        self.f_head = font(13, True)
        self.f = font(14)
        self.f_bold = font(14, True)
        self.f_small = font(12)
        self.f_label = font(15, True)
        self.f_obj = font(11, True)
        self.text_cache: dict = {}

        self.tool = "wall"
        self.place_rot = 0
        self.barricade_width = 3                # width for new barricades ([ and ])
        self.drag = None
        self.space = False
        self.mouse = (0, 0)
        self.show_grid = True
        self.show_screen = False
        self.show_player = False
        self.show_props = True                  # F4: prop groups outlined with their kind
        self.tile_version = 0                   # bumped on every tile change (prop group cache)
        self._groups = None                     # (map id, tile_version, groups, index, rects)
        self.focus = None                       # focused text field id
        self.buffer = ""
        self.focus_commit = None
        self.focus_numeric = False
        self.widgets = []
        self.quit_dialog = False
        self.close_dialog = None                # tab waiting for "save before closing?"
        self.maps_dialog = False                # Ctrl+O: open / save as
        self.save_as_name = ""
        self.running = True
        self.msg, self.msg_time = "", 0.0
        self.docs: list[Doc] = []               # open maps (tabs)
        self.doc: Doc | None = None             # current tab
        self.linked = False                     # L: all tabs share one camera
        self.clipboard = None                   # shared by all tabs
        self.paste = None                       # paste in progress (follows the mouse)

        if os.path.exists(path + ".json") and os.path.exists(path + ".txt"):
            self.add_doc(path, MapData.load(path))
            self.say(f"Loaded {os.path.relpath(path, HERE)}")
        else:
            self.add_doc(path, MapData(200, 150))
            self.say("New map (200 x 150). Save with Ctrl+S")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def say(self, msg):
        self.msg = msg
        self.msg_time = time.time()

    def text(self, s, pos, font=None, color=TEXT, anchor="topleft"):
        font = font or self.f
        key = (s, id(font), color)
        surf = self.text_cache.get(key)
        if surf is None:
            if len(self.text_cache) > 3000:
                self.text_cache.clear()
            surf = font.render(s, True, color)
            self.text_cache[key] = surf
        r = surf.get_rect(**{anchor: pos})
        self.screen.blit(surf, r)
        return r

    def fit(self, s, font, width):
        if font.size(s)[0] <= width:
            return s
        while s and font.size(s + "…")[0] > width:
            s = s[:-1]
        return s + "…"

    def wrap(self, s, font, width):
        lines, line = [], ""
        for word in s.split(" "):
            test = (line + " " + word).strip()
            if font.size(test)[0] <= width or not line:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
        return lines

    def canvas_rect(self):
        w, h = self.screen.get_size()
        return pygame.Rect(LEFT_W, TAB_H, max(50, w - LEFT_W - RIGHT_W), max(50, h - STATUS_H - TAB_H))

    def tile_to_screen(self, tx, ty):
        cr = self.canvas_rect()
        return (cr.x + round((tx - self.cam_x) * self.zoom),
                cr.y + round((ty - self.cam_y) * self.zoom))

    def screen_to_tile(self, px, py):
        cr = self.canvas_rect()
        fx = self.cam_x + (px - cr.x) / self.zoom
        fy = self.cam_y + (py - cr.y) / self.zoom
        return int(fx // 1), int(fy // 1)

    def center_on(self, tx, ty):
        cr = self.canvas_rect()
        self.cam_x = tx - cr.w / self.zoom / 2
        self.cam_y = ty - cr.h / self.zoom / 2

    def set_zoom(self, new_zoom, anchor):
        cr = self.canvas_rect()
        fx = self.cam_x + (anchor[0] - cr.x) / self.zoom
        fy = self.cam_y + (anchor[1] - cr.y) / self.zoom
        self.zoom = new_zoom
        self.cam_x = fx - (anchor[0] - cr.x) / self.zoom
        self.cam_y = fy - (anchor[1] - cr.y) / self.zoom

    # ------------------------------------------------------------------
    # Tile surface (1 pixel per tile, scaled up when drawn)
    # ------------------------------------------------------------------
    def tile_color(self, ch):
        if ch in TILE_COLORS:
            return TILE_COLORS[ch]
        room = self.map.rooms.get(ch)
        return floor_color(room.color) if room else (220, 0, 220)

    def rebuild_surface(self):
        m = self.map
        self.tile_surface = pygame.Surface((m.width, m.height))
        for y, row in enumerate(m.grid):
            for x, ch in enumerate(row):
                self.tile_surface.set_at((x, y), self.tile_color(ch))
        self.labels = m.room_label_points()
        self.tile_version += 1

    def set_tile(self, x, y, ch):
        if self.map.set(x, y, ch):
            self.tile_surface.set_at((x, y), self.tile_color(ch))
            self.stroke_changed = True
            self.tile_version += 1

    def prop_index(self):
        """(groups, tile -> group index, group rects) of the current map, cached until a tile changes."""
        key = (id(self.map), self.tile_version)
        if self._groups is None or self._groups[0] != key:
            groups, index = self.map.obstacle_groups()
            rects = []
            for tiles in groups:
                xs = [t[0] for t in tiles]
                ys = [t[1] for t in tiles]
                rects.append((min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
            self._groups = (key, groups, index, rects)
        return self._groups[1], self._groups[2], self._groups[3]

    def group_tags(self):
        """group index -> prop tags on it (sorted by id)."""
        _groups, index, _rects = self.prop_index()
        out = {}
        for o in sorted(self.map.objects, key=lambda o: o.id):
            if o.type == "prop":
                gi = index.get((o.x, o.y))
                if gi is not None:
                    out.setdefault(gi, []).append(o)
        return out

    def group_of(self, obj):
        """The group index a prop tag sits on, or None."""
        return self.prop_index()[1].get((obj.x, obj.y))

    def paint_char(self, tool):
        return {
            "floor": self.active_room or FLOOR_NO_ROOM,
            "wall": WALL,
            "obstacle_solid": OBSTACLE_SOLID,
            "obstacle_low": OBSTACLE_LOW,
            "erase": EMPTY,
        }[tool]

    # ------------------------------------------------------------------
    # Undo / redo
    # ------------------------------------------------------------------
    def snapshot(self):
        m = self.map
        return ("".join("".join(r) + "\n" for r in m.grid), m.width, m.height,
                {k: (r.name, r.color) for k, r in m.rooms.items()},
                [o.to_json() for o in m.objects], m.next_id)

    def restore(self, snap):
        grid, w, h, rooms, objects, next_id = snap
        m = self.map
        m.width, m.height = w, h
        m.grid = [list(line) for line in grid.split("\n")[:h]]
        m.rooms = {k: Room(k, n, c) for k, (n, c) in rooms.items()}
        m.objects = [MapObject.from_json(o) for o in objects]
        m.next_id = next_id
        ids = {o.id for o in m.objects}
        self.selected &= ids
        self.region = None
        if self.active_room not in m.rooms:
            self.active_room = None
        self.rebuild_surface()

    def push_undo(self, snap):
        self.undo_stack.append(snap)
        if len(self.undo_stack) > MAX_UNDO:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True

    def checkpoint(self):
        """Call right before a single change."""
        self.push_undo(self.snapshot())

    def begin_stroke(self):
        self.pending = self.snapshot()
        self.stroke_changed = False

    def end_stroke(self):
        if self.stroke_changed and self.pending:
            self.push_undo(self.pending)
            self.labels = self.map.room_label_points()
        self.pending = None
        self.stroke_changed = False

    def undo(self):
        if not self.undo_stack:
            self.say("Nothing to undo")
            return
        self.redo_stack.append(self.snapshot())
        self.restore(self.undo_stack.pop())
        self.dirty = True
        self.say("Undo")

    def redo(self):
        if not self.redo_stack:
            self.say("Nothing to redo")
            return
        self.undo_stack.append(self.snapshot())
        self.restore(self.redo_stack.pop())
        self.dirty = True
        self.say("Redo")

    # ------------------------------------------------------------------
    # Map files (open / save as)
    # ------------------------------------------------------------------
    @property
    def modal(self):
        return self.quit_dialog or self.maps_dialog or self.close_dialog is not None

    def maps_dir(self):
        return os.path.dirname(self.path)

    def list_maps(self):
        """Map names (no extension) in the maps folder that have both files."""
        d = self.maps_dir()
        names = []
        for f in sorted(glob.glob(os.path.join(d, "*.json"))):
            base = f[:-5]
            if os.path.exists(base + ".txt"):
                names.append(os.path.basename(base))
        return names

    def open_maps_dialog(self):
        self.commit_focus()
        if self.drag:
            self.cancel_drag()
        self.maps_dialog = True
        self.save_as_name = ""

    def close_maps_dialog(self):
        self.commit_focus()
        self.maps_dialog = False

    # ---- tabs --------------------------------------------------------
    def add_doc(self, path, m):
        """Open map m (saved at path) in a new tab and switch to it."""
        d = Doc()
        d.map, d.path = m, path
        d.selected, d.region = set(), None
        d.undo_stack, d.redo_stack = [], []
        d.pending, d.stroke_changed, d.dirty = None, False, False
        d.issues, d.issues_scroll, d.rooms_scroll = None, 0, 0
        d.active_room = min(m.rooms) if m.rooms else None
        d.zoom, d.cam_x, d.cam_y, d.flash = 6, 0.0, 0.0, None
        d.labels, d.tile_surface = {}, None
        prev = self.doc
        if self.drag:
            self.cancel_drag()
        self.commit_focus()
        self.docs.append(d)
        self.doc = d
        self.rebuild_surface()
        if self.linked and prev is not None:
            d.zoom, d.cam_x, d.cam_y = prev.zoom, prev.cam_x, prev.cam_y
        else:
            self.fit_view()
        return d

    def switch_to(self, doc):
        if doc is self.doc or doc not in self.docs:
            return
        self.commit_focus()
        if self.drag:
            self.cancel_drag()
        prev = self.doc
        self.doc = doc
        if self.linked and prev is not None:
            doc.zoom, doc.cam_x, doc.cam_y = prev.zoom, prev.cam_x, prev.cam_y

    def next_tab(self, step):
        if len(self.docs) > 1:
            i = self.docs.index(self.doc)
            self.switch_to(self.docs[(i + step) % len(self.docs)])

    def close_tab(self, doc=None):
        doc = doc or self.doc
        if len(self.docs) == 1:
            self.say("This is the only open map. Open another one first (Ctrl+O).")
            return
        if doc.dirty:
            self.commit_focus()
            self.close_dialog = doc
            return
        self.remove_doc(doc)

    def remove_doc(self, doc):
        self.close_dialog = None
        i = self.docs.index(doc)
        if doc is self.doc:
            self.switch_to(self.docs[i + 1] if i + 1 < len(self.docs) else self.docs[i - 1])
        self.docs.remove(doc)

    def save_doc(self, doc):
        cur = self.doc
        self.doc = doc
        try:
            self.save()
        finally:
            self.doc = cur

    def request_open(self, name):
        """Open a map from the maps folder in a new tab (or switch to its tab)."""
        base = os.path.join(self.maps_dir(), name)
        for d in self.docs:
            if same_path(d.path, base):
                self.switch_to(d)
                self.close_maps_dialog()
                return
        try:
            m = MapData.load(base)
        except Exception as ex:  # bad file: keep everything as it is
            self.say(f"Could not open {name}: {ex}")
            return
        self.add_doc(base, m)
        self.close_maps_dialog()
        self.say(f"Opened {name} in a new tab")

    def save_as(self, name):
        name = "".join(c for c in name.strip().replace(" ", "-") if c.isalnum() or c in "-_")
        if not name:
            self.say("Type a name first (letters, numbers, - and _)")
            return
        base = os.path.join(self.maps_dir(), name)
        if os.path.exists(base + ".txt") or os.path.exists(base + ".json"):
            self.say(f"A map called '{name}' already exists. Pick another name.")
            return
        self.path = base
        self.save()
        self.close_maps_dialog()

    # ---- view --------------------------------------------------------
    def fit_view(self):
        """Zoom and center so everything drawn on the map is visible."""
        m = self.map
        x0 = y0 = None
        x1 = y1 = 0
        for y, row in enumerate(m.grid):
            line = "".join(row)
            core = line.strip(EMPTY)
            if not core:
                continue
            lx = len(line) - len(line.lstrip(EMPTY))
            rx = lx + len(core) - 1
            x0 = lx if x0 is None else min(x0, lx)
            x1 = max(x1, rx)
            y0 = y if y0 is None else y0
            y1 = y
        for o in m.objects:
            x, y, w, h = o.rect
            x0 = x if x0 is None else min(x0, x)
            y0 = y if y0 is None else min(y0, y)
            x1, y1 = max(x1, x + w - 1), max(y1, y + h - 1)
        if x0 is None:
            x0, y0, x1, y1 = 0, 0, m.width - 1, m.height - 1
        bw, bh = x1 - x0 + 3, y1 - y0 + 3
        cr = self.canvas_rect()
        fits = [z for z in ZOOMS if bw * z <= cr.w - 10 and bh * z <= cr.h - 10]
        self.zoom = max(fits) if fits else ZOOMS[0]
        self.center_on((x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2)

    def toggle_link(self):
        self.linked = not self.linked
        self.say("Linked view ON: every tab shows the same spot and zoom" if self.linked
                 else "Linked view OFF: each tab keeps its own view")

    # ------------------------------------------------------------------
    # Copy / paste (the clipboard is shared by all tabs)
    # ------------------------------------------------------------------
    def make_clip(self, x, y, w, h, tiles, objs):
        m = self.map
        used = {ch for row in tiles for ch in row if ch is not None and ch in m.rooms}
        return {
            "w": w, "h": h, "tiles": tiles,
            "rooms": {L: (m.rooms[L].name, tuple(m.rooms[L].color)) for L in used},
            "objects": [{"type": o.type, "x": o.x - x, "y": o.y - y, "rot": o.rot, "props": dict(o.props)}
                        for o in objs],
        }

    def copy(self, cut=False):
        m = self.map
        if self.region:
            x, y, w, h = self.region
            tiles = [[None if m.get(x + i, y + j) == EMPTY else m.get(x + i, y + j) for i in range(w)]
                     for j in range(h)]
            objs = self.objects_in(self.region)
        elif self.selected:
            objs = self.selected_objects()
            x = min(o.x for o in objs)
            y = min(o.y for o in objs)
            w = max(o.x + o.size[0] for o in objs) - x
            h = max(o.y + o.size[1] for o in objs) - y
            tiles = [[None] * w for _ in range(h)]
        else:
            self.say("Nothing selected. Use Select (V) and drag a box, or click objects, then Ctrl+C.")
            return
        self.clipboard = self.make_clip(x, y, w, h, tiles, objs)
        what = f"{w} x {h} area" if self.region else f"{len(objs)} object{'s' if len(objs) != 1 else ''}"
        if cut:
            self.delete_selection()
            self.say(f"Cut {what}. Ctrl+V to paste (in any tab)")
        else:
            self.say(f"Copied {what}. Ctrl+V to paste (in any tab)")

    def copy_room(self, letter):
        """Copy one room: its floor, the walls around it, obstacles in it, and its objects."""
        m = self.map
        cells = {(x, y) for y in range(m.height) for x in range(m.width) if m.grid[y][x] == letter}
        if not cells:
            self.say("That room has no floor to copy")
            return
        solid = (WALL, OBSTACLE_SOLID, OBSTACLE_LOW)
        extra = set()
        for x, y in cells:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    if n not in cells and m.get(*n) in solid:
                        extra.add(n)
        # obstacles bigger than 1 tile: take the whole connected block
        queue = deque(t for t in extra if m.get(*t) != WALL)
        while queue:
            x, y = queue.popleft()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in extra and n not in cells and m.get(*n) in (OBSTACLE_SOLID, OBSTACLE_LOW):
                    extra.add(n)
                    queue.append(n)
        cells |= extra
        objs = [o for o in m.objects
                if m.object_room(o) == letter or (o.type in ("door", "gate") and letter in m.door_rooms(o))]
        pts = list(cells) + [t for o in objs for t in o.tiles()]
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
        w, h = x1 - x0 + 1, y1 - y0 + 1
        tiles = [[None] * w for _ in range(h)]
        for x, y in cells:
            tiles[y - y0][x - x0] = m.grid[y][x]
        self.clipboard = self.make_clip(x0, y0, w, h, tiles, objs)
        self.say(f"Copied room '{m.room_name(letter)}' ({w} x {h}, {len(objs)} objects). Ctrl+V to paste")

    def start_paste(self):
        if not self.clipboard:
            self.say("Clipboard is empty. Copy something first (Ctrl+C)")
            return
        c = self.clipboard
        self.paste = {"clip": {"w": c["w"], "h": c["h"], "tiles": [row[:] for row in c["tiles"]],
                               "rooms": dict(c["rooms"]),
                               "objects": [dict(o, props=dict(o["props"])) for o in c["objects"]]},
                      "surf": None}
        if self.drag:
            self.cancel_drag()
        self.say("Pasting: click to place.  R rotate,  H / J flip,  Esc or right click cancels")

    @staticmethod
    def _obj_size(od):
        return MapObject(0, od["type"], 0, 0, od["rot"], od["props"]).size

    def transform_paste(self, how):
        c = self.paste["clip"]
        w, h, t = c["w"], c["h"], c["tiles"]
        for od in c["objects"]:
            ow, oh = self._obj_size(od)
            rots = OBJECT_TYPES[od["type"]]["rotations"]
            if how == "rotate":            # 90 degrees clockwise
                od["x"], od["y"] = h - (od["y"] + oh), od["x"]
                if rots > 1:
                    od["rot"] = (od["rot"] + 1) % rots
            elif how == "flip_h":
                od["x"] = w - (od["x"] + ow)
                if od["type"] == "barricade":
                    od["rot"] = {1: 3, 3: 1}.get(od["rot"], od["rot"])
            else:                          # flip_v
                od["y"] = h - (od["y"] + oh)
                if od["type"] == "barricade":
                    od["rot"] = {0: 2, 2: 0}.get(od["rot"], od["rot"])
        if how == "rotate":
            c["tiles"] = [[t[h - 1 - nx][ny] for nx in range(h)] for ny in range(w)]
            c["w"], c["h"] = h, w
        elif how == "flip_h":
            c["tiles"] = [row[::-1] for row in t]
        else:
            c["tiles"] = t[::-1]
        self.paste["surf"] = None

    def paste_origin(self):
        c = self.paste["clip"]
        mx, my = self.screen_to_tile(*self.mouse)
        return mx - c["w"] // 2, my - c["h"] // 2

    def place_paste(self):
        c = self.paste["clip"]
        m = self.map
        ox, oy = self.paste_origin()
        self.checkpoint()
        # rooms are matched by NAME, so "Garden" stays "Garden" whatever its letter
        by_name = {r.name.strip().lower(): L for L, r in m.rooms.items()}
        mapping, created = {}, []
        for L, (name, color) in c["rooms"].items():
            key = name.strip().lower()
            if key in by_name:
                mapping[L] = by_name[key]
                continue
            nl = L if L not in m.rooms else m.free_room_letter()
            if nl is None:
                mapping[L] = FLOOR_NO_ROOM
                continue
            m.rooms[nl] = Room(nl, name, tuple(color))
            by_name[key] = nl
            mapping[L] = nl
            created.append(name)
        for j, row in enumerate(c["tiles"]):
            for i, ch in enumerate(row):
                if ch is not None:        # empty tiles never overwrite
                    m.set(ox + i, oy + j, mapping.get(ch, ch))
        has_start = any(o.type == "player_start" for o in m.objects)
        new_ids, skipped = [], 0
        for od in c["objects"]:
            if od["type"] == "player_start":
                if has_start:
                    skipped += 1
                    continue
                has_start = True
            o = m.add_object(od["type"], od["x"] + ox, od["y"] + oy, od["rot"], dict(od["props"]))
            new_ids.append(o.id)
        self.rebuild_surface()
        self.paste = None
        self.tool = "select"
        self.region = self.clamp_rect((ox, oy, c["w"], c["h"]))
        self.selected = set(new_ids)
        msg = f"Pasted {c['w']} x {c['h']}"
        if created:
            msg += f"; new room{'s' if len(created) > 1 else ''}: {', '.join(created)}"
        if skipped:
            msg += "; skipped the player start (this map already has one)"
        self.say(msg + ". Drag the yellow box to move it")

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def save(self):
        base = self.path
        name = os.path.basename(base)
        if os.path.exists(base + ".txt") or os.path.exists(base + ".json"):
            bdir = os.path.join(os.path.dirname(base), "backups")
            os.makedirs(bdir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            for ext in (".txt", ".json"):
                if os.path.exists(base + ext):
                    shutil.copy2(base + ext, os.path.join(bdir, f"{name}-{stamp}{ext}"))
            old = sorted(glob.glob(os.path.join(bdir, f"{name}-*.json")))
            for f in old[:-MAX_BACKUPS]:
                for ext in (".json", ".txt"):
                    p = f[:-5] + ext
                    if os.path.exists(p):
                        os.remove(p)
        self.map.save(base)
        self.dirty = False
        self.run_check(quiet=True)
        n = len(self.issues)
        self.say(f"Saved {os.path.relpath(base, HERE)}" + (f"  ({n} problems in map check)" if n else "  (map check: OK)"))

    def run_check(self, quiet=False):
        self.issues = check_map(self.map)
        self.issues_scroll = 0
        if not quiet:
            n = len(self.issues)
            self.say(f"Map check: {n} problem{'s' if n != 1 else ''}" if n else "Map check: no problems")

    # ------------------------------------------------------------------
    # Rooms
    # ------------------------------------------------------------------
    def new_room(self):
        if self.map.free_room_letter() is None:
            self.say("Maximum 26 rooms")
            return
        self.checkpoint()
        room = self.map.add_room()
        self.set_active_room(room.letter)
        self.focus = "room_name"
        self.buffer = ""
        self.focus_commit = lambda v, letter=room.letter: self.rename_room(letter, v)
        self.focus_numeric = False
        letters = sorted(self.map.rooms)
        idx = letters.index(room.letter)
        if idx >= self.rooms_scroll + ROOM_ROWS:
            self.rooms_scroll = idx - ROOM_ROWS + 1
        self.say("New room: type its name and press Enter")

    def rename_room(self, letter, name):
        room = self.map.rooms.get(letter)
        name = name.strip()
        if room and name and name != room.name:
            self.checkpoint()
            room.name = name

    def delete_room(self, letter):
        self.checkpoint()
        name = self.map.room_name(letter)
        self.map.delete_room(letter)
        self.active_room = None
        self.rebuild_surface()
        self.say(f"Deleted room '{name}' (its floor now has no room)")

    def set_active_room(self, letter):
        self.active_room = letter
        if self.tool not in ("floor", "bucket"):
            self.tool = "floor"

    # ------------------------------------------------------------------
    # Objects
    # ------------------------------------------------------------------
    def ghost_object(self):
        """The object that would be placed at the mouse, auto-rotated if needed."""
        if self.tool not in OBJECT_TYPES or not self.canvas_rect().collidepoint(self.mouse):
            return None
        mx, my = self.screen_to_tile(*self.mouse)
        rotations = OBJECT_TYPES[self.tool]["rotations"]
        candidates = [(self.place_rot + i) % rotations for i in range(rotations)]
        first = None
        for rot in candidates:
            obj = self.make_ghost(self.tool, mx, my, rot)
            first = first or obj
            if self.tool in ("barricade", "door", "gate") and self.placement_ok(obj):
                return obj
        return first

    def make_ghost(self, type_, mx, my, rot):
        obj = MapObject(0, type_, 0, 0, rot, dict(OBJECT_TYPES[type_]["props"]))
        if type_ == "barricade":
            obj.props["width"] = self.barricade_width
        w, h = obj.size
        if type_ == "barricade":
            facing = BARRICADE_FACING[rot % 4]
            c = (self.barricade_width - 1) // 2
            obj.x, obj.y = {"down": (mx - c, my - 2), "up": (mx - c, my),
                            "left": (mx, my - c), "right": (mx - 2, my - c)}[facing]
        else:
            obj.x, obj.y = mx - (w - 1) // 2, my - (h - 1) // 2
        return obj

    def placement_ok(self, obj):
        m = self.map
        if obj.type in ("door", "gate"):
            if any(m.get(*t) != WALL for t in obj.tiles()):
                return False
            return all(all(is_floor(m.get(*t)) for t in side) for side in obj.door_sides())
        if obj.type == "barricade":
            planks, closet, front = obj.barricade_parts()
            return (all(m.get(*t) == WALL for t in planks)
                    and not any(is_floor(m.get(*t)) for t in closet)
                    and all(is_floor(m.get(*t)) for t in front))
        if obj.type == "prop":
            return is_obstacle(m.get(obj.x, obj.y))
        if obj.type == "light":
            return m.tile_room(obj.x, obj.y) is not None
        return all(is_floor(m.get(*t)) for t in obj.tiles())

    def place_object(self):
        g = self.ghost_object()
        if not g:
            return
        self.checkpoint()
        obj = self.map.add_object(g.type, g.x, g.y, g.rot, g.props)
        self.selected = {obj.id}
        self.region = None
        self.place_rot = g.rot
        if obj.type == "prop" and self.placement_ok(obj):
            others = [t for t in self.group_tags().get(self.group_of(obj), []) if t.id != obj.id]
            if others:
                self.say(f"This group already has a tag (#{others[0].id}); only the first one counts")
            else:
                self.say("Prop tag placed: pick its kind on the right (or [ ])")
        elif obj.type == "prop":
            self.say("Prop tag placed, but not on an obstacle (O / +) tile")
        elif obj.type == "light":
            self.say(f"Light placed ({obj.props.get('kind')}): pick its kind on the right (or [ ])"
                     if self.placement_ok(obj) else "Light placed, but not inside a room")
        elif not self.placement_ok(obj):
            self.say(f"{OBJECT_TYPES[obj.type]['label']} placed, but it is not in a valid spot")

    def selected_objects(self):
        return [o for o in self.map.objects if o.id in self.selected]

    def rotate(self):
        if self.tool in OBJECT_TYPES:
            self.place_rot = (self.place_rot + 1) % OBJECT_TYPES[self.tool]["rotations"]
            return
        objs = [o for o in self.selected_objects() if OBJECT_TYPES[o.type]["rotations"] > 1]
        if not objs:
            return
        self.checkpoint()
        for o in objs:
            cx, cy = o.center
            o.rot = (o.rot + 1) % OBJECT_TYPES[o.type]["rotations"]
            w, h = o.size
            o.x, o.y = int(cx - w / 2), int(cy - h / 2)

    def delete_selection(self):
        if self.region:
            self.checkpoint()
            x, y, w, h = self.region
            for ty in range(y, y + h):
                for tx in range(x, x + w):
                    self.map.set(tx, ty, EMPTY)
            inside = {o.id for o in self.objects_in(self.region)}
            self.map.objects = [o for o in self.map.objects if o.id not in inside]
            self.region = None
            self.selected.clear()
            self.rebuild_surface()
            self.say("Area cleared")
        elif self.selected:
            self.checkpoint()
            self.map.objects = [o for o in self.map.objects if o.id not in self.selected]
            self.selected.clear()

    def objects_in(self, region):
        x, y, w, h = region
        return [o for o in self.map.objects
                if o.x >= x and o.y >= y and o.x + o.size[0] <= x + w and o.y + o.size[1] <= y + h]

    def set_prop(self, obj, key, value):
        if obj.props.get(key) != value:
            self.checkpoint()
            obj.props[key] = value

    def cycle_prop(self, obj, key, options):
        cur = obj.props.get(key, options[0])
        nxt = options[(options.index(cur) + 1) % len(options)] if cur in options else options[0]
        self.set_prop(obj, key, nxt)

    # ------------------------------------------------------------------
    # Tile editing
    # ------------------------------------------------------------------
    def bucket_fill(self, x, y):
        m = self.map
        if not m.in_bounds(x, y):
            return
        target = self.paint_char("floor")
        src = m.get(x, y)
        if src == target:
            return
        self.begin_stroke()
        queue = deque([(x, y)])
        self.set_tile(x, y, target)
        while queue:
            cx, cy = queue.popleft()
            for n in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if m.in_bounds(*n) and m.get(*n) == src:
                    self.set_tile(n[0], n[1], target)
                    queue.append(n)
        self.end_stroke()

    def fill_rect(self, rect, ch):
        x, y, w, h = rect
        self.begin_stroke()
        for ty in range(y, y + h):
            for tx in range(x, x + w):
                self.set_tile(tx, ty, ch)
        self.end_stroke()

    def apply_region_move(self, dx, dy):
        if not self.region or (dx == 0 and dy == 0):
            return
        self.checkpoint()
        m = self.map
        x, y, w, h = self.region
        moving = self.objects_in(self.region)
        copy = [[m.get(x + i, y + j) for i in range(w)] for j in range(h)]
        for j in range(h):
            for i in range(w):
                m.set(x + i, y + j, EMPTY)
        for j in range(h):
            for i in range(w):
                m.set(x + i + dx, y + j + dy, copy[j][i])
        for o in moving:
            o.x += dx
            o.y += dy
        self.region = self.clamp_rect((x + dx, y + dy, w, h))
        self.selected = {o.id for o in moving}
        self.rebuild_surface()

    def clamp_rect(self, rect):
        x, y, w, h = rect
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.map.width, x + w), min(self.map.height, y + h)
        if x1 <= x0 or y1 <= y0:
            return None
        return x0, y0, x1 - x0, y1 - y0

    def resize_map(self, w=None, h=None):
        w = max(20, min(1000, w or self.map.width))
        h = max(20, min(1000, h or self.map.height))
        if (w, h) == (self.map.width, self.map.height):
            return
        self.checkpoint()
        self.map.resize(w, h)
        self.region = None
        self.rebuild_surface()
        self.say(f"Map resized to {w} x {h}")

    # ------------------------------------------------------------------
    # Text fields
    # ------------------------------------------------------------------
    def focus_field(self, data):
        fid, value, on_commit, numeric = data
        if self.focus == fid:
            return
        self.commit_focus()
        self.focus = fid
        self.buffer = str(value)
        self.focus_commit = on_commit
        self.focus_numeric = numeric

    def commit_focus(self):
        if not self.focus:
            return
        text = self.buffer.strip()
        commit = self.focus_commit
        numeric = self.focus_numeric
        self.focus = None
        self.focus_commit = None
        if numeric:
            try:
                value = int(text)
            except ValueError:
                self.say("Please type a whole number")
                return
            commit(value)
        else:
            commit(text)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def dirty_docs(self):
        return [d for d in self.docs if d.dirty]

    def save_all_and_quit(self):
        for d in self.dirty_docs():
            self.save_doc(d)
        self.running = False

    def request_quit(self):
        if self.dirty_docs():
            self.commit_focus()
            self.maps_dialog = False
            self.close_dialog = None
            self.quit_dialog = True
        else:
            self.running = False

    def handle(self, e):
        if e.type == pygame.QUIT:
            self.request_quit()
        elif e.type == pygame.KEYDOWN:
            self.on_key(e)
        elif e.type == pygame.KEYUP and e.key == pygame.K_SPACE:
            self.space = False
        elif e.type == pygame.TEXTINPUT:
            if self.focus:
                self.buffer += e.text
        elif e.type == pygame.MOUSEWHEEL:
            self.on_wheel(e)
        elif e.type == pygame.MOUSEBUTTONDOWN:
            self.on_down(e)
        elif e.type == pygame.MOUSEMOTION:
            self.on_motion(e)
        elif e.type == pygame.MOUSEBUTTONUP:
            self.on_up(e)

    def on_key(self, e):
        if self.quit_dialog:
            if e.key == pygame.K_y:
                self.save_all_and_quit()
            elif e.key == pygame.K_n:
                self.running = False
            elif e.key == pygame.K_ESCAPE:
                self.quit_dialog = False
            return
        if self.close_dialog is not None:
            d = self.close_dialog
            if e.key == pygame.K_y:
                self.save_doc(d)
                self.remove_doc(d)
            elif e.key == pygame.K_n:
                self.remove_doc(d)
            elif e.key == pygame.K_ESCAPE:
                self.close_dialog = None
            return
        if self.focus:
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                was = self.focus
                self.commit_focus()
                if was == "save_as" and e.key != pygame.K_TAB:
                    self.save_as(self.save_as_name)
            elif e.key == pygame.K_ESCAPE:
                self.focus = None
            elif e.key == pygame.K_BACKSPACE:
                self.buffer = self.buffer[:-1]
            return
        if self.maps_dialog:
            if e.key == pygame.K_ESCAPE or (e.key == pygame.K_o and e.mod & pygame.KMOD_CTRL):
                self.close_maps_dialog()
            return
        ctrl = e.mod & pygame.KMOD_CTRL
        if ctrl:
            shift = e.mod & pygame.KMOD_SHIFT
            if e.key == pygame.K_o:
                self.open_maps_dialog()
            elif e.key == pygame.K_c:
                self.copy()
            elif e.key == pygame.K_x:
                self.copy(cut=True)
            elif e.key == pygame.K_v:
                self.start_paste()
            elif e.key == pygame.K_w:
                self.close_tab()
            elif e.key == pygame.K_TAB:
                self.next_tab(-1 if shift else 1)
            elif pygame.K_1 <= e.key <= pygame.K_9:
                i = e.key - pygame.K_1
                if i < len(self.docs):
                    self.switch_to(self.docs[i])
            elif e.key == pygame.K_s:
                self.save()
            elif e.key == pygame.K_z:
                self.redo() if e.mod & pygame.KMOD_SHIFT else self.undo()
            elif e.key == pygame.K_y:
                self.redo()
            return
        if self.paste:
            if e.key == pygame.K_ESCAPE:
                self.paste = None
                self.say("Paste cancelled")
                return
            if e.key in (pygame.K_r, pygame.K_h, pygame.K_j):
                self.transform_paste({pygame.K_r: "rotate", pygame.K_h: "flip_h", pygame.K_j: "flip_v"}[e.key])
                return
        if e.key == pygame.K_SPACE:
            self.space = True
        elif e.key == pygame.K_HOME:
            self.fit_view()
        elif e.key == pygame.K_l:
            self.toggle_link()
        elif e.key == pygame.K_ESCAPE:
            if self.drag:
                self.cancel_drag()
            else:
                self.selected.clear()
                self.region = None
        elif e.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
            self.delete_selection()
        elif e.key == pygame.K_r:
            self.rotate()
        elif e.key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
            self.change_barricade_width(1 if e.key == pygame.K_RIGHTBRACKET else -1)
        elif e.key == pygame.K_g:
            self.show_grid = not self.show_grid
        elif e.key == pygame.K_F2:
            self.show_screen = not self.show_screen
        elif e.key == pygame.K_F3:
            self.show_player = not self.show_player
        elif e.key == pygame.K_F4:
            self.show_props = not self.show_props
        elif e.key == pygame.K_F5:
            self.run_check()
        elif e.key in TOOL_KEYS:
            self.set_tool(TOOL_KEYS[e.key])

    def cycle_kind(self, objs, step):
        """[ / ]: the next / previous prop kind for the selected prop tags."""
        kinds = list(PROP_KINDS)
        self.checkpoint()
        for o in objs:
            cur = o.props.get("kind")
            i = kinds.index(cur) if cur in kinds else (-1 if step > 0 else 0)
            o.props["kind"] = kinds[(i + step) % len(kinds)]
        self.say(f"Prop kind: {objs[0].props['kind']} ({PROP_KINDS[objs[0].props['kind']][0]})")

    def cycle_light_kind(self, objs, step):
        """[ / ]: the next / previous light kind for the selected lights."""
        kinds = list(LIGHT_KINDS)
        self.checkpoint()
        for o in objs:
            cur = o.props.get("kind")
            i = kinds.index(cur) if cur in kinds else (-1 if step > 0 else 0)
            o.props["kind"] = kinds[(i + step) % len(kinds)]
        self.say(f"Light kind: {objs[0].props['kind']} ({LIGHT_KINDS[objs[0].props['kind']]})")

    def change_barricade_width(self, step):
        """[ / ]: width of new barricades, or of the selected barricades (or the kind of selected prop tags / lights)."""
        props = [o for o in self.selected_objects() if o.type == "prop"]
        if props and self.tool != "barricade":
            self.cycle_kind(props, step)
            return
        lights = [o for o in self.selected_objects() if o.type == "light"]
        if lights and self.tool != "barricade":
            self.cycle_light_kind(lights, step)
            return
        objs = [o for o in self.selected_objects() if o.type == "barricade"]
        if self.tool != "barricade" and objs:
            self.checkpoint()
            for o in objs:
                i = BARRICADE_WIDTHS.index(o.barricade_width) if o.barricade_width in BARRICADE_WIDTHS else 1
                o.props["width"] = BARRICADE_WIDTHS[max(0, min(len(BARRICADE_WIDTHS) - 1, i + step))]
            self.say(f"Barricade width {objs[0].barricade_width}")
            return
        i = BARRICADE_WIDTHS.index(self.barricade_width)
        self.barricade_width = BARRICADE_WIDTHS[max(0, min(len(BARRICADE_WIDTHS) - 1, i + step))]
        self.say(f"New barricades: {self.barricade_width} wide")

    def set_tool(self, tool):
        self.tool = tool
        self.paste = None
        if tool in OBJECT_TYPES:
            self.place_rot = 0
        if tool != "select":
            self.region = None

    def on_wheel(self, e):
        pos = pygame.mouse.get_pos()
        if self.canvas_rect().collidepoint(pos):
            i = ZOOMS.index(self.zoom) if self.zoom in ZOOMS else 4
            i = max(0, min(len(ZOOMS) - 1, i + (1 if e.y > 0 else -1)))
            self.set_zoom(ZOOMS[i], pos)
        elif getattr(self, "rooms_rect", None) and self.rooms_rect.collidepoint(pos):
            max_scroll = max(0, len(self.map.rooms) - ROOM_ROWS)
            self.rooms_scroll = max(0, min(max_scroll, self.rooms_scroll - e.y))
        elif getattr(self, "issues_rect", None) and self.issues_rect.collidepoint(pos):
            self.issues_scroll = max(0, self.issues_scroll - e.y)

    def on_down(self, e):
        pos = e.pos
        self.mouse = pos
        if e.button in (4, 5):
            return
        if self.modal:
            if e.button == 1:
                for rect, kind, data in reversed(self.widgets):
                    if kind in ("dialog", "dialog_field") and rect.collidepoint(pos):
                        if kind == "dialog_field":
                            self.focus_field(data)
                        else:
                            self.commit_focus()
                            data()
                        return
                self.commit_focus()
            return
        if e.button == 1:
            for rect, kind, data in reversed(self.widgets):
                if rect.collidepoint(pos):
                    if kind == "field":
                        self.focus_field(data)
                    else:
                        self.commit_focus()
                        data()
                    return
        self.commit_focus()
        if not self.canvas_rect().collidepoint(pos) or self.drag:
            return
        tile = self.screen_to_tile(*pos)
        shift = pygame.key.get_mods() & pygame.KMOD_SHIFT

        if e.button == 2 or (e.button == 1 and self.space):
            self.drag = {"mode": "pan", "button": e.button}
            return

        if self.paste:
            if e.button == 1:
                self.place_paste()
            elif e.button == 3:
                self.paste = None
                self.say("Paste cancelled")
            return

        if e.button == 3:
            obj = self.map.object_at(*tile)
            if obj:
                self.checkpoint()
                self.map.objects.remove(obj)
                self.selected.discard(obj.id)
                return
            if shift:
                self.drag = {"mode": "rect", "button": 3, "start": tile, "cur": tile, "char": EMPTY}
            else:
                self.begin_stroke()
                self.set_tile(*tile, EMPTY)
                self.drag = {"mode": "paint", "button": 3, "last": tile, "char": EMPTY}
            return

        if e.button != 1:
            return
        if self.tool in PAINT_TOOLS:
            ch = self.paint_char(self.tool)
            if self.tool == "floor" and not self.active_room:
                self.say("Tip: create a room (+ New room) so the floor belongs to it")
            if shift:
                self.drag = {"mode": "rect", "button": 1, "start": tile, "cur": tile, "char": ch}
            else:
                self.begin_stroke()
                self.set_tile(*tile, ch)
                self.drag = {"mode": "paint", "button": 1, "last": tile, "char": ch}
        elif self.tool == "bucket":
            if not self.active_room:
                self.say("Select a room first (right panel), then bucket fill")
                return
            self.bucket_fill(*tile)
        elif self.tool == "select":
            if self.region and pygame.Rect(self.region).collidepoint(tile):
                self.drag = {"mode": "move_region", "button": 1, "start": tile, "cur": tile}
                return
            obj = self.map.object_at(*tile)
            if obj:
                if obj.id not in self.selected:
                    self.selected = {obj.id}
                    self.region = None
                self.drag = {"mode": "move_objects", "button": 1, "start": tile, "snap": self.snapshot(),
                             "orig": {o.id: (o.x, o.y) for o in self.selected_objects()}, "moved": False}
            else:
                self.selected.clear()
                self.region = None
                self.drag = {"mode": "box", "button": 1, "start": tile, "cur": tile}
        elif self.tool in OBJECT_TYPES:
            self.place_object()

    def on_motion(self, e):
        self.mouse = e.pos
        d = self.drag
        if not d:
            return
        tile = self.screen_to_tile(*e.pos)
        mode = d["mode"]
        if mode == "pan":
            self.cam_x -= e.rel[0] / self.zoom
            self.cam_y -= e.rel[1] / self.zoom
        elif mode == "paint":
            for tx, ty in bresenham(*d["last"], *tile):
                self.set_tile(tx, ty, d["char"])
            d["last"] = tile
        elif mode in ("rect", "box", "move_region"):
            d["cur"] = tile
        elif mode == "move_objects":
            dx, dy = tile[0] - d["start"][0], tile[1] - d["start"][1]
            for o in self.selected_objects():
                ox, oy = d["orig"][o.id]
                o.x, o.y = ox + dx, oy + dy
            d["moved"] = d["moved"] or dx != 0 or dy != 0

    def on_up(self, e):
        d = self.drag
        if not d or e.button != d["button"]:
            return
        self.drag = None
        mode = d["mode"]
        if mode == "paint":
            self.end_stroke()
        elif mode == "rect":
            rect = self.clamp_rect(norm_rect(d["start"], d["cur"]))
            if rect:
                self.fill_rect(rect, d["char"])
        elif mode == "box":
            if d["start"] == d["cur"]:
                return
            rect = self.clamp_rect(norm_rect(d["start"], d["cur"]))
            self.region = rect
            self.selected = {o.id for o in self.objects_in(rect)} if rect else set()
        elif mode == "move_region":
            self.apply_region_move(d["cur"][0] - d["start"][0], d["cur"][1] - d["start"][1])
        elif mode == "move_objects":
            if d["moved"]:
                self.push_undo(d["snap"])

    def cancel_drag(self):
        d = self.drag
        self.drag = None
        if d and d["mode"] == "paint":
            self.end_stroke()
        elif d and d["mode"] == "move_objects":
            for o in self.selected_objects():
                o.x, o.y = d["orig"][o.id]

    def update(self, dt):
        if self.focus or self.modal:
            return
        keys = pygame.key.get_pressed()
        speed = 900 * dt / self.zoom
        if keys[pygame.K_LEFT]:
            self.cam_x -= speed
        if keys[pygame.K_RIGHT]:
            self.cam_x += speed
        if keys[pygame.K_UP]:
            self.cam_y -= speed
        if keys[pygame.K_DOWN]:
            self.cam_y += speed

    # ------------------------------------------------------------------
    # Drawing: widgets
    # ------------------------------------------------------------------
    def button(self, rect, label, callback, active=False, hotkey=None, swatch=None, color=None, font=None,
               kind="button"):
        rect = pygame.Rect(rect)
        hover = rect.collidepoint(self.mouse) and (kind == "dialog" or not self.modal)
        bg = ACCENT if active else (PANEL_2 if not hover else (58, 52, 64))
        pygame.draw.rect(self.screen, bg, rect, border_radius=4)
        if active:
            pygame.draw.rect(self.screen, GOLD, rect, 1, border_radius=4)
        x = rect.x + 8
        if swatch:
            pygame.draw.rect(self.screen, swatch, (x, rect.centery - 6, 12, 12), border_radius=2)
            x += 18
        font = font or self.f
        avail = rect.right - x - (26 if hotkey else 6)
        self.text(self.fit(label, font, avail), (x, rect.centery), font, color or TEXT, "midleft")
        if hotkey:
            self.text(hotkey, (rect.right - 8, rect.centery), self.f_small, GOLD if active else MUTED, "midright")
        self.widgets.append((rect, kind, callback))

    def field(self, fid, rect, value, on_commit, numeric=False, placeholder=""):
        rect = pygame.Rect(rect)
        focused = self.focus == fid
        pygame.draw.rect(self.screen, (20, 18, 23), rect, border_radius=4)
        pygame.draw.rect(self.screen, GOLD if focused else BORDER, rect, 1, border_radius=4)
        s = self.buffer if focused else str(value)
        if focused and int(time.time() * 2) % 2 == 0:
            s += "|"
        if not s and placeholder:
            self.text(placeholder, (rect.x + 7, rect.centery), self.f, MUTED, "midleft")
        else:
            shown = s
            while shown and self.f.size(shown)[0] > rect.w - 14:
                shown = shown[1:]
            self.text(shown, (rect.x + 7, rect.centery), self.f, TEXT, "midleft")
        self.widgets.append((rect, "field", (fid, value, on_commit, numeric)))

    def section(self, x, y, w, title):
        self.text(title, (x, y), self.f_head, GOLD)
        pygame.draw.line(self.screen, BORDER, (x + self.f_head.size(title)[0] + 8, y + 9), (x + w, y + 9))

    # ------------------------------------------------------------------
    # Drawing: panels
    # ------------------------------------------------------------------
    def draw_left(self):
        sh = self.screen.get_height() - STATUS_H
        pygame.draw.rect(self.screen, PANEL, (0, 0, LEFT_W, sh))
        pygame.draw.line(self.screen, BORDER, (LEFT_W - 1, 0), (LEFT_W - 1, sh))
        x, w = 10, LEFT_W - 20
        title = self.text("MORTUI", (x, 8), self.f_title, GOLD)
        self.text("map editor", (title.right + 8, title.bottom - 4), self.f_small, MUTED, "bottomleft")
        y = 46

        def tool_btn(tid, label, hk, swatch=None):
            nonlocal y
            self.button((x, y, w, 19), label, lambda: self.set_tool(tid), self.tool == tid, hk, swatch)
            y += 21

        self.section(x, y, w, "TILES")
        y += 18
        for tid, label, _, hk in TILE_TOOLS:
            if tid in ("floor", "bucket"):
                sw = self.tile_color(self.paint_char("floor"))
            else:
                sw = self.tile_color(self.paint_char(tid))
            if tid == "floor" and self.active_room in self.map.rooms:
                label = f"Floor: {self.map.rooms[self.active_room].name}"
            tool_btn(tid, label, hk, sw)
        y += 4
        self.section(x, y, w, "SELECT")
        y += 18
        tool_btn(SELECT_TOOL[0], SELECT_TOOL[1], SELECT_TOOL[3])
        y += 4
        self.section(x, y, w, "OBJECTS")
        y += 18
        for tid, _, hk in OBJECT_TOOLS:
            label = OBJECT_TYPES[tid]["label"]
            if tid == "barricade":
                label = f"Barricade ({self.barricade_width} wide)"
            tool_btn(tid, label, hk, OBJECT_COLORS[tid])
        y += 4
        self.section(x, y, w, "VIEW")
        y += 18
        hw = (w - 4) // 3
        self.button((x, y, hw, 23), "Grid", lambda: setattr(self, "show_grid", not self.show_grid),
                    self.show_grid, None, font=self.f_small)
        self.button((x + hw + 2, y, hw, 23), "Screen F2", lambda: setattr(self, "show_screen", not self.show_screen),
                    self.show_screen, None, font=self.f_small)
        self.button((x + 2 * (hw + 2), y, hw, 23), "Player F3", lambda: setattr(self, "show_player", not self.show_player),
                    self.show_player, None, font=self.f_small)
        y += 27
        self.button((x, y, hw, 23), "Fit  Home", self.fit_view, font=self.f_small)
        self.button((x + hw + 2, y, hw, 23), "Link tabs  L", self.toggle_link, self.linked, font=self.f_small)
        self.button((x + 2 * (hw + 2), y, hw, 23), "Props  F4", lambda: setattr(self, "show_props", not self.show_props),
                    self.show_props, None, font=self.f_small)
        y += 27
        self.button((x, y, hw, 23), "Save", self.save, font=self.f_small, color=GOLD if self.dirty else TEXT)
        self.button((x + hw + 2, y, hw, 23), "Undo", self.undo, font=self.f_small)
        self.button((x + 2 * (hw + 2), y, hw, 23), "Redo", self.redo, font=self.f_small)
        y += 27
        self.button((x, y, w, 23), "Open map / Save as...", self.open_maps_dialog,
                    hotkey="Ctrl+O", font=self.f_small)
        y += 31
        for line in HELP_LINES:
            if y > sh - 14:
                break
            self.text(line, (x, y), self.f_small, MUTED)
            y += 16

    def draw_right(self):
        sw, sh = self.screen.get_width(), self.screen.get_height() - STATUS_H
        x0 = sw - RIGHT_W
        pygame.draw.rect(self.screen, PANEL, (x0, 0, RIGHT_W, sh))
        pygame.draw.line(self.screen, BORDER, (x0, 0), (x0, sh))
        x, w = x0 + 12, RIGHT_W - 24
        y = 12

        # ---- rooms ----
        self.section(x, y, w - 110, "ROOMS")
        self.button((x + w - 100, y - 3, 100, 22), "+ New room", self.new_room, font=self.f_small)
        y += 26
        letters = sorted(self.map.rooms)
        self.rooms_rect = pygame.Rect(x, y, w, ROOM_ROWS * 23)
        if not letters:
            self.text("No rooms yet. Click + New room.", (x, y + 4), self.f_small, MUTED)
        for i, letter in enumerate(letters[self.rooms_scroll:self.rooms_scroll + ROOM_ROWS]):
            room = self.map.rooms[letter]
            self.button((x, y + i * 23, w, 21), f"{letter.upper()}   {room.name}",
                        lambda l=letter: self.set_active_room(l), self.active_room == letter,
                        swatch=floor_color(room.color))
        if len(letters) > ROOM_ROWS:
            self.text(f"scroll for more ({len(letters)} rooms)", (x + w, y + ROOM_ROWS * 23), self.f_small, MUTED, "topright")
        y += ROOM_ROWS * 23 + 16
        room = self.map.rooms.get(self.active_room)
        if room:
            self.text("Name", (x, y + 11), self.f_small, MUTED, "midleft")
            self.field("room_name", (x + 44, y, w - 44 - 134, 22), room.name,
                       lambda v, l=room.letter: self.rename_room(l, v), placeholder="type a name")
            self.button((x + w - 128, y, 60, 22), "Copy", lambda l=room.letter: self.copy_room(l),
                        font=self.f_small)
            self.button((x + w - 62, y, 62, 22), "Delete", lambda l=room.letter: self.delete_room(l),
                        font=self.f_small, color=ERROR)
        else:
            self.text("Select a room to paint its floor or rename it.", (x, y + 4), self.f_small, MUTED)
        y += 34

        # ---- properties ----
        self.section(x, y, w, "PROPERTIES")
        y += 22
        y = self.draw_properties(x, y, w)
        y += 10

        # ---- map check ----
        self.section(x, y, w - 86, "MAP CHECK")
        self.button((x + w - 80, y - 3, 80, 22), "Run  F5", self.run_check, font=self.f_small)
        y += 26
        self.issues_rect = pygame.Rect(x, y, w, max(0, sh - y - 6))
        if self.issues is None:
            self.text("Press F5 to look for problems.", (x, y), self.f_small, MUTED)
        elif not self.issues:
            self.text("No problems found.", (x, y), self.f_bold, OK)
        else:
            self.issues_scroll = min(self.issues_scroll, len(self.issues) - 1)
            yy = y
            for issue in self.issues[self.issues_scroll:]:
                lines = self.wrap(issue.message, self.f_small, w - 16)
                hgt = 6 + 15 * len(lines)
                if yy + hgt > sh - 4:
                    break
                rect = pygame.Rect(x, yy, w, hgt)
                if rect.collidepoint(self.mouse):
                    pygame.draw.rect(self.screen, PANEL_2, rect, border_radius=3)
                color = ERROR if issue.severity == "error" else WARN
                pygame.draw.rect(self.screen, color, (x, yy + 3, 3, hgt - 6))
                for i, line in enumerate(lines):
                    self.text(line, (x + 9, yy + 3 + 15 * i), self.f_small, TEXT)
                if issue.pos:
                    self.widgets.append((rect, "button", lambda p=issue.pos: self.jump_to(p)))
                yy += hgt + 2

    def draw_properties(self, x, y, w):
        m = self.map

        def row(label, value, color=TEXT):
            nonlocal y
            self.text(label, (x, y), self.f_small, MUTED)
            self.text(self.fit(str(value), self.f, w - 92), (x + 92, y - 1), self.f, color)
            y += 20

        if self.paste:
            c = self.paste["clip"]
            self.text("Pasting", (x, y), self.f_bold, GOLD)
            y += 22
            row("Size", f"{c['w']} x {c['h']} tiles")
            row("Objects", len(c["objects"]))
            names = ", ".join(sorted(n for n, _ in c["rooms"].values())) or "none"
            row("Rooms", names)
            for line in ("Click to place it.  Empty tiles don't overwrite.",
                         "R rotate,  H flip left-right,  J flip up-down.",
                         "Esc or right click cancels.",
                         "You can switch tabs before placing it."):
                self.text(line, (x, y), self.f_small, MUTED)
                y += 16
            return y + 4
        objs = self.selected_objects()
        if self.region:
            rx, ry, rw, rh = self.region
            row("Area", f"{rw} x {rh} tiles")
            row("Objects", f"{len(objs)} inside")
            self.text("Drag inside the area to move it.", (x, y), self.f_small, MUTED)
            y += 16
            self.text("Ctrl+C copy, Ctrl+X cut, Del clears it.", (x, y), self.f_small, MUTED)
            y += 16
            self.text("Esc deselects.", (x, y), self.f_small, MUTED)
            return y + 18
        if len(objs) == 1:
            o = objs[0]
            info = OBJECT_TYPES[o.type]
            self.text(info["label"], (x, y), self.f_bold, OBJECT_COLORS[o.type])
            y += 22
            row("Position", f"{o.x}, {o.y}   ({o.size[0]} x {o.size[1]})")
            ok = self.placement_ok(o)
            if o.type in ("door", "gate"):
                a, b = m.door_rooms(o)
                row("Connects", f"{m.room_name(a)}  <->  {m.room_name(b)}", TEXT if a and b else ERROR)
                if o.type == "door":
                    self.text("Price tier", (x, y + 11), self.f_small, MUTED, "midleft")
                    self.button((x + 92, y, 110, 22), f"Tier {o.props.get('tier', 1)}  [ ]",
                                lambda o=o: self.cycle_prop(o, "tier", DOOR_TIERS), font=self.f_small)
                else:
                    self.text("Opens", (x, y + 11), self.f_small, MUTED, "midleft")
                    self.button((x + 92, y, 110, 22), o.props.get("opens", "round_10"),
                                lambda o=o: self.cycle_prop(o, "opens", GATE_OPENS), font=self.f_small)
                y += 28
            elif o.type == "barricade":
                row("Faces", BARRICADE_FACING[o.rot % 4])
                self.text("Width", (x, y + 11), self.f_small, MUTED, "midleft")
                self.button((x + 92, y, 110, 22), f"{o.barricade_width} tiles  [ ]",
                            lambda o=o: self.cycle_prop(o, "width", BARRICADE_WIDTHS), font=self.f_small)
                y += 26
                row("Room", m.room_name(m.object_room(o)), TEXT if m.object_room(o) else ERROR)
            else:
                row("Room", m.room_name(m.object_room(o)), TEXT if m.object_room(o) else ERROR)
            if o.type == "armor_station":
                self.text("Piece", (x, y + 11), self.f_small, MUTED, "midleft")
                self.button((x + 92, y, 110, 22), o.props.get("piece", "helmet"),
                            lambda o=o: self.cycle_prop(o, "piece", ARMOR_PIECES), font=self.f_small)
                y += 26
                self.text("Tier", (x, y + 11), self.f_small, MUTED, "midleft")
                self.button((x + 92, y, 110, 22), o.props.get("tier", "weak"),
                            lambda o=o: self.cycle_prop(o, "tier", ARMOR_TIERS), font=self.f_small)
                y += 28
            elif o.type == "prop":
                y = self.draw_prop_properties(o, x, y, w)
            elif o.type == "light":
                kind = o.props.get("kind") or ""
                self.text("Kind", (x, y + 11), self.f_small, MUTED, "midleft")
                self.button((x + 92, y, w - 92, 22), kind if kind in LIGHT_KINDS else f"? {kind}",
                            lambda o=o: self.cycle_light_kind([o], 1), font=self.f_small,
                            color=TEXT if kind in LIGHT_KINDS else WARN)
                y += 24
                bw = (w - 8) // 3
                for i, k in enumerate(LIGHT_KINDS):
                    self.button((x + i * (bw + 4), y, bw, 20), k, lambda o=o, k=k: self.set_prop(o, "kind", k),
                                kind == k, font=self.f_small)
                y += 24
            elif o.type == "perk_station":
                self.text("Perk", (x, y + 11), self.f_small, MUTED, "midleft")
                self.field(f"perk{o.id}", (x + 92, y, w - 92, 22), o.props.get("perk", ""),
                           lambda v, o=o: self.set_prop(o, "perk", v), placeholder="decide later")
                y += 28
            if not ok:
                self.text("Not in a valid spot", (x, y), self.f_small, ERROR)
                y += 18
            bx = x
            if info["rotations"] > 1:
                self.button((bx, y + 2, 100, 22), "Rotate  R", self.rotate, font=self.f_small)
                bx += 106
            self.button((bx, y + 2, 100, 22), "Delete  Del", self.delete_selection, font=self.f_small, color=ERROR)
            return y + 30
        # nothing selected: map info
        self.text("Width", (x, y + 11), self.f_small, MUTED, "midleft")
        self.field("map_w", (x + 50, y, 70, 22), m.width, lambda v: self.resize_map(w=v), numeric=True)
        self.text("Height", (x + 132, y + 11), self.f_small, MUTED, "midleft")
        self.field("map_h", (x + 182, y, 70, 22), m.height, lambda v: self.resize_map(h=v), numeric=True)
        y += 26
        self.text("Resizing keeps the top-left corner.", (x, y), self.f_small, MUTED)
        y += 20
        counts = {}
        for o in m.objects:
            counts[o.type] = counts.get(o.type, 0) + 1
        parts = [f"{counts.get(t, 0)} {lbl}" for t, lbl in (
            ("door", "doors"), ("barricade", "barricades"), ("lucky_chest", "chests"),
            ("perk_station", "perks"), ("armor_station", "armor"), ("power_switch", "power"),
            ("clue", "clues"), ("gate", "gates"), ("boss_spot", "boss spots"), ("rota_fortunae", "rota"),
            ("prop", "prop tags"), ("light", "lights"))]
        line = ""
        for p in parts:
            test = (line + "  ·  " + p) if line else p
            if self.f_small.size(test)[0] > w:
                self.text(line, (x, y), self.f_small, TEXT)
                y += 16
                line = p
            else:
                line = test
        if line:
            self.text(line, (x, y), self.f_small, TEXT)
            y += 16
        return y + 4

    def draw_prop_properties(self, o, x, y, w):
        """Kind (cycle), the group it tags, and buttons for the kinds doc 02 §7 puts in that room."""
        m = self.map
        kind = o.props.get("kind") or ""
        self.text("Kind", (x, y + 11), self.f_small, MUTED, "midleft")
        label = kind if kind in PROP_KINDS else (f"? {kind}" if kind else "(none)  [ ]")
        self.button((x + 92, y, w - 92, 22), label, lambda o=o: self.cycle_kind([o], 1), font=self.f_small,
                    color=TEXT if kind in PROP_KINDS else WARN)
        y += 24
        if kind in PROP_KINDS:
            self.text(self.fit(PROP_KINDS[kind][0], self.f_small, w - 92), (x + 92, y), self.f_small, MUTED)
            y += 18
        gi = self.group_of(o)
        if gi is None:
            self.text("Not on an obstacle (O / +) tile", (x, y), self.f_small, ERROR)
            return y + 18
        groups, _index, rects = self.prop_index()
        tiles = groups[gi]
        tall = sum(1 for t in tiles if m.get(*t) == OBSTACLE_SOLID)
        gx, gy, gw, gh = rects[gi]
        self.text("Group", (x, y), self.f_small, MUTED)
        self.text(f"{gw} x {gh}  ({tall} O, {len(tiles) - tall} +)", (x + 92, y - 1), self.f, TEXT)
        y += 20
        others = [t for t in self.group_tags().get(gi, []) if t.id != o.id]
        if others:
            self.text(f"Group has another tag: #{others[0].id} ({others[0].props.get('kind') or 'no kind'})",
                      (x, y), self.f_small, WARN)
            y += 18
        room = m.group_room(tiles)
        room_name = m.room_name(room) if room else ""
        suggested = [k for k, (_lbl, rn) in PROP_KINDS.items() if rn == room_name]
        if suggested:
            self.text(f"Kinds for {room_name}:", (x, y), self.f_small, MUTED)
            y += 17
            bw = (w - 4) // 2
            for i, k in enumerate(suggested):
                bx = x + (i % 2) * (bw + 4)
                self.button((bx, y, bw, 20), k, lambda o=o, k=k: self.set_prop(o, "kind", k), kind == k,
                            font=self.f_small)
                if i % 2 == 1 or i == len(suggested) - 1:
                    y += 22
        return y + 2

    def jump_to(self, pos):
        self.center_on(pos[0] + 0.5, pos[1] + 0.5)
        self.flash = (pos, time.time() + 1.6)
        obj = self.map.object_at(*pos)
        if obj:
            self.tool = "select"
            self.selected = {obj.id}
            self.region = None

    def draw_status(self):
        sw, sh = self.screen.get_size()
        r = pygame.Rect(0, sh - STATUS_H, sw, STATUS_H)
        pygame.draw.rect(self.screen, (22, 20, 25), r)
        pygame.draw.line(self.screen, BORDER, r.topleft, r.topright)
        parts = []
        if self.canvas_rect().collidepoint(self.mouse):
            tx, ty = self.screen_to_tile(*self.mouse)
            if self.map.in_bounds(tx, ty):
                ch = self.map.get(tx, ty)
                parts.append(f"Tile {tx}, {ty}")
                parts.append(TILE_NAMES.get(ch, "Floor"))
                if is_obstacle(ch):
                    gi = self.prop_index()[1].get((tx, ty))
                    tags = self.group_tags().get(gi, [])
                    parts.append(f"Prop: {tags[0].props.get('kind') or 'no kind'} (#{tags[0].id})" if tags
                                 else "Prop: untagged")
                if is_floor(ch) and ch != FLOOR_NO_ROOM:
                    parts.append(f"Room: {self.map.room_name(ch)}")
            else:
                parts.append(f"Tile {tx}, {ty} (outside map)")
        parts.append(f"Zoom {self.zoom}px")
        if self.linked:
            parts.append("LINKED VIEW")
        parts.append(f"Map {self.map.width} x {self.map.height}")
        if self.dirty:
            parts.append("UNSAVED")
        self.text("     ".join(parts), (10, r.centery), self.f_small, MUTED, "midleft")
        if time.time() - self.msg_time < 5:
            self.text(self.msg, (sw - 12, r.centery), self.f_small, GOLD, "midright")

    # ------------------------------------------------------------------
    # Drawing: canvas
    # ------------------------------------------------------------------
    def obj_label(self, o):
        p = o.props
        return {
            "player_start": ["START", "S"],
            "door": [f"T{p.get('tier', '?')}", "D"],
            "gate": ["R10" if p.get("opens") == "round_10" else "BOSS", "G"],
            "barricade": [""],
            "perk_station": [p.get("perk") or "PERK", "PERK", "P"],
            "power_switch": ["POWER", "PWR", "P"],
            "armor_station": [f"{ARMOR_SHORT.get(p.get('piece'), '?')} {str(p.get('tier', '?'))[:1].upper()}",
                              f"{ARMOR_SHORT.get(p.get('piece'), '?')[:1]}{str(p.get('tier', '?'))[:1].upper()}"],
            "upgrade_machine": ["UPGRADE", "UPG", "U"],
            "specialis_machine": ["SPECIALIS", "SPEC", "S"],
            "lucky_chest": ["CHEST", "C"],
            "clue": ["?"],
            "boss_spot": ["BOSS", "B"],
            "rota_fortunae": ["ROTA", "R"],
            "prop": ["P"],
            "light": ["L"],
        }[o.type]

    def draw_object(self, surf, o, ox, oy, z):
        """Draw object o with its top-left tile at pixel (ox, oy)."""
        w, h = o.size
        r = pygame.Rect(ox, oy, w * z, h * z)
        color = OBJECT_COLORS[o.type]
        if o.type == "barricade":
            planks, closet, _ = o.barricade_parts()
            for tx, ty in closet:
                pygame.draw.rect(surf, (74, 26, 30), (ox + (tx - o.x) * z, oy + (ty - o.y) * z, z, z))
            px0 = min(t[0] for t in planks)
            py0 = min(t[1] for t in planks)
            pr = pygame.Rect(ox + (px0 - o.x) * z, oy + (py0 - o.y) * z,
                             (max(t[0] for t in planks) - px0 + 1) * z, (max(t[1] for t in planks) - py0 + 1) * z)
            pygame.draw.rect(surf, (40, 28, 20), pr)
            horizontal = BARRICADE_FACING[o.rot % 4] in ("up", "down")
            for f in (0.12, 0.58):
                if horizontal:
                    pygame.draw.rect(surf, color, (pr.x, pr.y + int(pr.h * f), pr.w, max(1, int(pr.h * 0.3))))
                else:
                    pygame.draw.rect(surf, color, (pr.x + int(pr.w * f), pr.y, max(1, int(pr.w * 0.3)), pr.h))
            pygame.draw.rect(surf, (120, 50, 50), r, 1)
            return r
        if o.type == "prop":
            # a round marker, so the O / + tile under it stays readable
            rad = max(2, z * 2 // 5)
            pygame.draw.circle(surf, color, r.center, rad)
            pygame.draw.circle(surf, (20, 16, 18), r.center, rad, max(1, z // 10))
            return r
        if o.type == "light":
            # a sun-like marker, bigger for bigger lights; the tile under it stays readable
            rad = max(2, round(z * LIGHT_MARK.get(o.props.get("kind"), 0.3)))
            cx, cy = r.center
            if rad >= 4:
                for k in range(8):
                    a = k * 0.785398
                    pygame.draw.line(surf, color, (cx, cy), (cx + round(rad * 1.35 * _cos(a)), cy + round(rad * 1.35 * _sin(a))))
            pygame.draw.circle(surf, color, r.center, rad)
            pygame.draw.circle(surf, (20, 16, 18), r.center, rad, max(1, z // 12))
            return r
        pygame.draw.rect(surf, color, r)
        dark = tuple(int(c * 0.55) for c in color)
        pygame.draw.rect(surf, dark, r, max(1, z // 6))
        if z >= 6:
            for s in self.obj_label(o):
                img = self.f_obj.render(s, True, (20, 16, 18))
                if img.get_width() <= r.w - 2 and img.get_height() <= r.h + 4:
                    surf.blit(img, img.get_rect(center=r.center))
                    break
        return r

    def draw_ghost(self, o, alpha, outline=None):
        z = self.zoom
        w, h = o.size
        tmp = pygame.Surface((w * z, h * z), pygame.SRCALPHA)
        self.draw_object(tmp, o, 0, 0, z)
        tmp.set_alpha(alpha)
        pos = self.tile_to_screen(o.x, o.y)
        self.screen.blit(tmp, pos)
        if outline:
            pygame.draw.rect(self.screen, outline, (pos[0], pos[1], w * z, h * z), 2)

    def draw_paste_ghost(self):
        c = self.paste["clip"]
        if self.paste["surf"] is None:
            surf = pygame.Surface((c["w"], c["h"]), pygame.SRCALPHA)
            surf.fill((0, 0, 0, 0))
            for j, row in enumerate(c["tiles"]):
                for i, ch in enumerate(row):
                    if ch is None:
                        continue
                    if ch in TILE_COLORS:
                        col = TILE_COLORS[ch]
                    elif ch in c["rooms"]:
                        col = floor_color(c["rooms"][ch][1])
                    else:
                        col = (220, 0, 220)
                    surf.set_at((i, j), (*col, 255))
            self.paste["surf"] = surf
        ox, oy = self.paste_origin()
        z = self.zoom
        cr = self.canvas_rect()
        # only scale the part that is on screen
        i0 = max(0, int(self.cam_x) - ox)
        j0 = max(0, int(self.cam_y) - oy)
        i1 = min(c["w"], int(self.cam_x + cr.w / z) + 2 - ox)
        j1 = min(c["h"], int(self.cam_y + cr.h / z) + 2 - oy)
        if i1 > i0 and j1 > j0:
            sub = self.paste["surf"].subsurface((i0, j0, i1 - i0, j1 - j0))
            img = pygame.transform.scale(sub, ((i1 - i0) * z, (j1 - j0) * z))
            img.set_alpha(165)
            self.screen.blit(img, self.tile_to_screen(ox + i0, oy + j0))
        for od in c["objects"]:
            self.draw_ghost(MapObject(0, od["type"], od["x"] + ox, od["y"] + oy, od["rot"], od["props"]), 165)
        rect = self.tile_rect(ox, oy, c["w"], c["h"])
        self.dashed_rect(rect, GOLD)
        self.size_label(rect, c["w"], c["h"])

    def tile_rect(self, x, y, w=1, h=1):
        sx, sy = self.tile_to_screen(x, y)
        return pygame.Rect(sx, sy, w * self.zoom, h * self.zoom)

    def dashed_rect(self, rect, color, dash=6):
        for x0 in range(rect.left, rect.right, dash * 2):
            x1 = min(x0 + dash, rect.right)
            pygame.draw.line(self.screen, color, (x0, rect.top), (x1, rect.top), 2)
            pygame.draw.line(self.screen, color, (x0, rect.bottom - 1), (x1, rect.bottom - 1), 2)
        for y0 in range(rect.top, rect.bottom, dash * 2):
            y1 = min(y0 + dash, rect.bottom)
            pygame.draw.line(self.screen, color, (rect.left, y0), (rect.left, y1), 2)
            pygame.draw.line(self.screen, color, (rect.right - 1, y0), (rect.right - 1, y1), 2)

    def size_label(self, rect, w, h):
        self.text(f"{w} x {h}", (rect.right + 6, rect.bottom + 4), self.f_bold, GOLD)

    def draw_canvas(self):
        cr = self.canvas_rect()
        s = self.screen
        s.set_clip(cr)
        s.fill(BG, cr)
        m, z = self.map, self.zoom

        tx0, ty0 = max(0, int(self.cam_x)), max(0, int(self.cam_y))
        tx1 = min(m.width, int(self.cam_x + cr.w / z) + 2)
        ty1 = min(m.height, int(self.cam_y + cr.h / z) + 2)
        if tx1 > tx0 and ty1 > ty0:
            sub = self.tile_surface.subsurface((tx0, ty0, tx1 - tx0, ty1 - ty0))
            s.blit(pygame.transform.scale(sub, ((tx1 - tx0) * z, (ty1 - ty0) * z)), self.tile_to_screen(tx0, ty0))

            # obstacle markings so they stand out on any floor color:
            # X = blocks bullets, single diagonal = bullets pass over
            if z >= 6:
                for ty in range(ty0, ty1):
                    row = m.grid[ty]
                    for tx in range(tx0, tx1):
                        ch = row[tx]
                        if ch == OBSTACLE_SOLID or ch == OBSTACLE_LOW:
                            r = self.tile_rect(tx, ty).inflate(-max(2, z // 4), -max(2, z // 4))
                            if ch == OBSTACLE_SOLID:
                                pygame.draw.line(s, (150, 120, 110), r.topleft, r.bottomright, 1)
                                pygame.draw.line(s, (150, 120, 110), r.topright, r.bottomleft, 1)
                            else:
                                pygame.draw.line(s, (120, 80, 30), r.bottomleft, r.topright, 1)

            if self.show_grid and z >= 6:
                top = self.tile_to_screen(0, ty0)[1]
                bottom = self.tile_to_screen(0, ty1)[1]
                left = self.tile_to_screen(tx0, 0)[0]
                right = self.tile_to_screen(tx1, 0)[0]
                for tx in range(tx0, tx1 + 1):
                    px = self.tile_to_screen(tx, 0)[0]
                    pygame.draw.line(s, (78, 74, 86) if tx % 10 == 0 else (36, 34, 40), (px, top), (px, bottom))
                for ty in range(ty0, ty1 + 1):
                    py = self.tile_to_screen(0, ty)[1]
                    pygame.draw.line(s, (78, 74, 86) if ty % 10 == 0 else (36, 34, 40), (left, py), (right, py))

        pygame.draw.rect(s, (110, 100, 120), self.tile_rect(0, 0, m.width, m.height).inflate(2, 2), 1)

        # prop groups: outlined with their kind (F4); untagged ones in orange; the selected tag's group in yellow
        sel_groups = {self.group_of(o) for o in self.selected_objects() if o.type == "prop"} - {None}
        if self.show_props or sel_groups:
            _groups, _index, rects = self.prop_index()
            tags = self.group_tags()
            vis = pygame.Rect(tx0 - 1, ty0 - 1, tx1 - tx0 + 2, ty1 - ty0 + 2)
            for gi, gr in enumerate(rects):
                selected = gi in sel_groups
                if not (self.show_props or selected) or not vis.colliderect(pygame.Rect(gr)):
                    continue
                gt = tags.get(gi, [])
                ok = len(gt) == 1 and gt[0].props.get("kind") in PROP_KINDS
                color = SELECT_COLOR if selected else (PROP_OK if ok else PROP_UNTAGGED)
                rect = self.tile_rect(*gr)
                pygame.draw.rect(s, color, rect, 2 if selected or not ok else 1)
                if z >= 4:
                    text = (gt[0].props.get("kind") or "no kind") if gt else "untagged"
                    if len(gt) > 1:
                        text += f" ({len(gt)} tags)"
                    tw, th = self.f_obj.size(text)
                    if tw <= rect.w + 40:
                        bg = pygame.Rect(0, 0, tw + 4, th)
                        bg.midbottom = (rect.centerx, rect.top - 1)
                        pygame.draw.rect(s, (12, 11, 14), bg)
                        self.text(text, bg.center, self.f_obj, color, "center")

        # objects
        view = pygame.Rect(tx0 - 3, ty0 - 3, tx1 - tx0 + 6, ty1 - ty0 + 6)
        drag = self.drag
        moving_region = drag and drag["mode"] == "move_region"
        for o in m.objects:
            if not view.colliderect(pygame.Rect(o.rect)):
                continue
            r = self.draw_object(s, o, *self.tile_to_screen(o.x, o.y), z)
            if o.id in self.selected and o.type == "light":
                rad = light_radius(o.props.get("kind"))
                if rad:
                    pygame.draw.circle(s, OBJECT_COLORS["light"], r.center, round(rad * z), 1)
            if o.id in self.selected:
                pygame.draw.rect(s, SELECT_COLOR, r.inflate(4, 4), 2)

        # room names
        for letter, (lx, ly) in self.labels.items():
            name = self.map.room_name(letter) if letter in self.map.rooms else f"? {letter}"
            pos = self.tile_to_screen(lx, ly)
            self.text(name, (pos[0] + 1, pos[1] + 1), self.f_label, (0, 0, 0), "center")
            self.text(name, pos, self.f_label, TEXT, "center")

        # area selection
        if self.region:
            rx, ry, rw, rh = self.region
            rect = self.tile_rect(rx, ry, rw, rh)
            if moving_region:
                dx, dy = drag["cur"][0] - drag["start"][0], drag["cur"][1] - drag["start"][1]
                sub = self.tile_surface.subsurface(pygame.Rect(self.region))
                ghost = pygame.transform.scale(sub, (rw * z, rh * z))
                ghost.set_alpha(170)
                s.blit(ghost, self.tile_to_screen(rx + dx, ry + dy))
                for o in self.objects_in(self.region):
                    g = MapObject(0, o.type, o.x + dx, o.y + dy, o.rot, o.props)
                    self.draw_ghost(g, 170)
                rect = self.tile_rect(rx + dx, ry + dy, rw, rh)
            self.dashed_rect(rect, SELECT_COLOR)
            self.size_label(rect, rw, rh)

        mouse_in = cr.collidepoint(self.mouse)
        mt = self.screen_to_tile(*self.mouse)

        # drag previews
        if drag and drag["mode"] in ("rect", "box"):
            x, y, w, h = norm_rect(drag["start"], drag["cur"])
            rect = self.tile_rect(x, y, w, h)
            if drag["mode"] == "rect":
                ch = drag["char"]
                tmp = pygame.Surface(rect.size, pygame.SRCALPHA)
                c = self.tile_color(ch) if ch != EMPTY else (240, 80, 80)
                tmp.fill((*c, 120))
                s.blit(tmp, rect)
                pygame.draw.rect(s, TEXT, rect, 1)
            else:
                self.dashed_rect(rect, SELECT_COLOR)
            self.size_label(rect, w, h)
        elif mouse_in and not drag and self.paste:
            self.draw_paste_ghost()
        elif mouse_in and not drag:
            g = self.ghost_object()
            if g:
                self.draw_ghost(g, 160, OK if self.placement_ok(g) else ERROR)
            elif self.tool in PAINT_TOOLS or self.tool == "bucket":
                pygame.draw.rect(s, TEXT, self.tile_rect(*mt), 1)

        # helpers
        if mouse_in and self.show_screen:
            sw_t, sh_t = SCREEN_TILES
            rect = self.tile_rect(mt[0] + 0.5 - sw_t / 2, mt[1] + 0.5 - sh_t / 2, sw_t, sh_t)
            pygame.draw.rect(s, (90, 200, 255), rect, 2)
            self.text(f"screen {sw_t} x {sh_t}", (rect.x + 6, rect.y + 4), self.f_small, (90, 200, 255))
        if mouse_in and self.show_player:
            c = self.tile_to_screen(mt[0] + 0.5, mt[1] + 0.5)
            rad = max(2, PLAYER_SIZE_TILES * z // 2)
            tmp = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(tmp, (90, 200, 255, 110), (rad + 1, rad + 1), rad)
            pygame.draw.circle(tmp, (90, 200, 255, 255), (rad + 1, rad + 1), rad, 2)
            s.blit(tmp, (c[0] - rad - 1, c[1] - rad - 1))

        if self.flash and time.time() < self.flash[1]:
            c = self.tile_to_screen(self.flash[0][0] + 0.5, self.flash[0][1] + 0.5)
            rad = 10 + int((time.time() * 30) % 18)
            pygame.draw.circle(s, ERROR, c, rad, 3)

        s.set_clip(None)

    def draw_confirm(self, title, subtitle, buttons):
        sw, sh = self.screen.get_size()
        shade = pygame.Surface((sw, sh), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 160))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(0, 0, 480, 150)
        box.center = (sw // 2, sh // 2)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=8)
        pygame.draw.rect(self.screen, GOLD, box, 1, border_radius=8)
        self.text(self.fit(title, self.f_bold, box.w - 30), (box.centerx, box.y + 30), self.f_bold, TEXT, "center")
        self.text(subtitle, (box.centerx, box.y + 54), self.f, MUTED, "center")
        bw = 144
        for i, (label, cb) in enumerate(buttons):
            r = pygame.Rect(box.x + 14 + i * (bw + 8), box.bottom - 46, bw, 30)
            pygame.draw.rect(self.screen, ACCENT if i == 0 else PANEL_2, r, border_radius=4)
            self.text(label, r.center, self.f_small, TEXT, "center")
            self.widgets.append((r, "dialog", cb))

    def draw_dialog(self):
        names = ", ".join(os.path.basename(d.path) for d in self.dirty_docs())
        self.draw_confirm(f"Unsaved changes in: {names}", "Save before quitting?",
                          [("Save all & quit  Y", self.save_all_and_quit),
                           ("Don't save  N", lambda: setattr(self, "running", False)),
                           ("Cancel  Esc", lambda: setattr(self, "quit_dialog", False))])

    def draw_close_dialog(self):
        d = self.close_dialog
        self.draw_confirm(f"'{os.path.basename(d.path)}' has unsaved changes.", "Save before closing the tab?",
                          [("Save & close  Y", lambda: (self.save_doc(d), self.remove_doc(d))),
                           ("Don't save  N", lambda: self.remove_doc(d)),
                           ("Cancel  Esc", lambda: setattr(self, "close_dialog", None))])

    def draw_tabs(self):
        cr = self.canvas_rect()
        bar = pygame.Rect(cr.x, 0, cr.w, TAB_H)
        pygame.draw.rect(self.screen, (20, 18, 23), bar)
        pygame.draw.line(self.screen, BORDER, (bar.x, TAB_H - 1), (bar.right, TAB_H - 1))
        n = len(self.docs)
        tw = max(70, min(200, (bar.w - 40) // n))
        x = bar.x + 4
        self.screen.set_clip(bar)
        for d in self.docs:
            active = d is self.doc
            r = pygame.Rect(x, 4, tw - 4, TAB_H - 4)
            hover = r.collidepoint(self.mouse) and not self.modal
            bg = PANEL if active else ((48, 43, 53) if hover else (32, 29, 35))
            pygame.draw.rect(self.screen, bg, r, border_top_left_radius=5, border_top_right_radius=5)
            if active:
                pygame.draw.line(self.screen, GOLD, (r.x + 3, r.y), (r.right - 4, r.y), 2)
            label = os.path.basename(d.path) + ("  •" if d.dirty else "")
            close_w = 20 if n > 1 else 0
            self.text(self.fit(label, self.f_small, r.w - 14 - close_w), (r.x + 8, r.centery),
                      self.f_small, TEXT if active else MUTED, "midleft")
            self.widgets.append((r, "button", lambda d=d: self.switch_to(d)))
            if n > 1:
                xr = pygame.Rect(r.right - 20, r.centery - 8, 16, 16)
                if xr.collidepoint(self.mouse) and not self.modal:
                    pygame.draw.rect(self.screen, ACCENT, xr, border_radius=3)
                self.text("×", xr.center, self.f, TEXT if active else MUTED, "center")
                self.widgets.append((xr, "button", lambda d=d: self.close_tab(d)))
            x += tw
        plus = pygame.Rect(x, 6, 26, TAB_H - 10)
        if plus.collidepoint(self.mouse) and not self.modal:
            pygame.draw.rect(self.screen, (48, 43, 53), plus, border_radius=4)
        self.text("+", plus.center, self.f_bold, GOLD, "center")
        self.widgets.append((plus, "button", self.open_maps_dialog))
        self.screen.set_clip(None)

    def draw_maps_dialog(self):
        sw, sh = self.screen.get_size()
        shade = pygame.Surface((sw, sh), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 160))
        self.screen.blit(shade, (0, 0))
        names = self.list_maps()
        rows = min(len(names), 14)
        box = pygame.Rect(0, 0, 480, 190 + rows * 28)
        box.center = (sw // 2, sh // 2)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=8)
        pygame.draw.rect(self.screen, GOLD, box, 1, border_radius=8)
        x, w = box.x + 18, box.w - 36
        y = box.y + 14
        t = self.text("OPEN A MAP IN A NEW TAB", (x, y), self.f_head, GOLD)
        folder = self.fit(os.path.relpath(self.maps_dir(), HERE) + os.sep, self.f_small, box.right - 18 - t.right - 16)
        self.text(folder, (box.right - 18, y + 1), self.f_small, MUTED, "topright")
        y += 26
        open_paths = [d.path for d in self.docs]
        for name in names[:rows]:
            base = os.path.join(self.maps_dir(), name)
            current = same_path(base, self.path)
            is_open = any(same_path(base, p) for p in open_paths)
            label = name + ("   (this tab)" if current else "   (open in a tab)" if is_open else "")
            self.button((x, y, w, 24), label, lambda n=name: self.request_open(n), active=current,
                        font=self.f_small, kind="dialog")
            y += 28
        if len(names) > rows:
            self.text(f"... and {len(names) - rows} more", (x, y), self.f_small, MUTED)
        y += 10
        self.text("Save this tab as a new map (the tab then edits the copy):", (x, y), self.f_small, MUTED)
        y += 20
        fr = pygame.Rect(x, y, w - 120, 26)
        self.field("save_as", fr, self.save_as_name,
                   lambda v: setattr(self, "save_as_name", v), placeholder="new map name")
        self.widgets[-1] = (self.widgets[-1][0], "dialog_field", self.widgets[-1][2])
        self.button((fr.right + 8, y, 112, 26), "Save as",
                    lambda: self.save_as(self.save_as_name),
                    font=self.f_small, kind="dialog")
        y += 40
        self.button((box.right - 18 - 110, box.bottom - 38, 110, 26), "Close  Esc", self.close_maps_dialog,
                    font=self.f_small, kind="dialog")

    def draw(self):
        self.widgets = []
        self.screen.fill(BG)
        self.draw_canvas()
        self.draw_tabs()
        self.draw_left()
        self.draw_right()
        self.draw_status()
        if self.maps_dialog:
            self.draw_maps_dialog()
        if self.close_dialog is not None:
            self.draw_close_dialog()
        if self.quit_dialog:
            self.draw_dialog()
        name = os.path.basename(self.path)
        pygame.display.set_caption(f"Mortui Map Editor - {name}{' *' if self.dirty else ''}")

    def run(self):
        while self.running:
            dt = self.clock.tick(60) / 1000
            for e in pygame.event.get():
                self.handle(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


def _doc_property(name):
    return property(lambda self: getattr(self.doc, name),
                    lambda self, value: setattr(self.doc, name, value))


for _name in DOC_FIELDS:
    setattr(Editor, _name, _doc_property(_name))


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else os.path.join("maps", "mansion")
    base = os.path.splitext(arg)[0]
    if not os.path.isabs(base):
        base = os.path.join(HERE, base)
    Editor(base).run()


if __name__ == "__main__":
    main()
