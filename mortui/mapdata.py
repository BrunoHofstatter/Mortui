"""Map data shared by the map editor and the game.

A map is stored as two files with the same base name:

    <name>.txt   the tile grid, one character per tile (see TILE CHARACTERS)
    <name>.json  rooms and objects (doors, barricades, stations, ...)

TILE CHARACTERS
    .        empty (outside the mansion)
    #        wall
    O        obstacle that blocks bullets   (blocks walking too)
    +        obstacle that bullets pass over (blocks walking too)
    ,        floor that does not belong to any room yet
    a - z    floor of room a, b, c, ...
"""

from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Tiles
# --------------------------------------------------------------------------
EMPTY = "."
WALL = "#"
OBSTACLE_SOLID = "O"
OBSTACLE_LOW = "+"
FLOOR_NO_ROOM = ","
ROOM_LETTERS = "abcdefghijklmnopqrstuvwxyz"


def is_floor(ch: str) -> bool:
    return ch == FLOOR_NO_ROOM or ch in ROOM_LETTERS


def is_room_floor(ch: str) -> bool:
    return ch in ROOM_LETTERS


# --------------------------------------------------------------------------
# Objects
# --------------------------------------------------------------------------
# size = (width, height) in tiles at rotation 0.
# rotations = how many rotation steps the object has (1 = can't rotate).
# props = default properties a new object gets.
OBJECT_TYPES: dict[str, dict] = {
    "player_start":      {"label": "Player start",        "size": (2, 2), "rotations": 1, "props": {}},
    "door":              {"label": "Door",                "size": (5, 1), "rotations": 2, "props": {"tier": 1}},
    "gate":              {"label": "Ballroom gate",       "size": (7, 1), "rotations": 2, "props": {"opens": "round_10"}},
    "barricade":         {"label": "Barricade",           "size": (3, 3), "rotations": 4, "props": {"width": 3}},
    "perk_station":      {"label": "Perk station",        "size": (2, 2), "rotations": 1, "props": {"perk": ""}},
    "power_switch":      {"label": "Power switch option", "size": (2, 2), "rotations": 1, "props": {}},
    "armor_station":     {"label": "Armor station",       "size": (2, 2), "rotations": 1, "props": {"piece": "helmet", "tier": "weak"}},
    "upgrade_machine":   {"label": "Upgrade machine",     "size": (3, 3), "rotations": 1, "props": {}},
    "specialis_machine": {"label": "Specialis machine",   "size": (3, 3), "rotations": 1, "props": {}},
    "lucky_chest":       {"label": "Lucky chest",         "size": (3, 2), "rotations": 2, "props": {}},
    "clue":              {"label": "Clue note",           "size": (1, 1), "rotations": 1, "props": {}},
    "boss_spot":         {"label": "Boss spot (R20 blob)", "size": (3, 3), "rotations": 1, "props": {}},
    "rota_fortunae":     {"label": "Rota Fortunae",       "size": (3, 3), "rotations": 1, "props": {}},
}

# Doors store a price TIER; the real prices live in balance.py
# (DOOR_PRICE_TIER_0..3, 02-map-and-rooms.md §3).
DOOR_TIERS = [0, 1, 2, 3]
# Old maps stored a price instead of a tier.
_LEGACY_DOOR_PRICE_TIER = {500: 0, 675: 1, 750: 1, 875: 2, 1175: 3}

# When a Ballroom gate opens (04-rounds-and-difficulty.md §9.1):
#   round_10    opens at the start of round 10 (Music Room gate)
#   after_boss  opens once the round 10 boss is dead AND both rooms it
#               connects are unlocked (Library gate: no free room)
GATE_OPENS = ["round_10", "after_boss"]

ARMOR_PIECES = ["helmet", "chestplate", "leggings", "boots"]
ARMOR_TIERS = ["weak", "strong"]

# Barricade rotation = the direction the barricade faces (toward its room).
# The footprint is W x 3: one row of W planks sitting in the wall, and a
# W x 2 closet behind it where creatures spawn. W is props["width"].
BARRICADE_FACING = ["down", "left", "up", "right"]
BARRICADE_WIDTHS = [2, 3, 4]

# How many tiles the screen shows (camera zoom). Used by the editor's
# "screen size" helper and the starting-room check.
SCREEN_TILES = (64, 36)
PLAYER_SIZE_TILES = 2


@dataclass
class MapObject:
    id: int
    type: str
    x: int
    y: int
    rot: int = 0
    props: dict = field(default_factory=dict)

    @property
    def size(self) -> tuple[int, int]:
        w, h = OBJECT_TYPES[self.type]["size"]
        if self.type == "barricade":
            w = self.barricade_width
        return (h, w) if self.rot % 2 == 1 else (w, h)

    @property
    def barricade_width(self) -> int:
        try:
            return max(1, int(self.props.get("width", 3)))
        except (TypeError, ValueError):
            return 3

    @property
    def rect(self) -> tuple[int, int, int, int]:
        w, h = self.size
        return self.x, self.y, w, h

    def tiles(self):
        x, y, w, h = self.rect
        for ty in range(y, y + h):
            for tx in range(x, x + w):
                yield tx, ty

    def contains(self, tx: int, ty: int) -> bool:
        x, y, w, h = self.rect
        return x <= tx < x + w and y <= ty < y + h

    @property
    def center(self) -> tuple[float, float]:
        x, y, w, h = self.rect
        return x + w / 2, y + h / 2

    # ---- barricade parts -------------------------------------------------
    def barricade_parts(self):
        """Return (plank_tiles, closet_tiles, front_tiles) for a barricade.

        front_tiles are the room tiles right in front of the planks.
        """
        x, y, w, h = self.rect
        n = self.barricade_width
        facing = BARRICADE_FACING[self.rot % 4]
        planks, closet, front = [], [], []
        if facing == "down":
            planks = [(x + i, y + 2) for i in range(n)]
            closet = [(x + i, y + j) for i in range(n) for j in range(2)]
            front = [(x + i, y + 3) for i in range(n)]
        elif facing == "up":
            planks = [(x + i, y) for i in range(n)]
            closet = [(x + i, y + 1 + j) for i in range(n) for j in range(2)]
            front = [(x + i, y - 1) for i in range(n)]
        elif facing == "left":
            planks = [(x, y + i) for i in range(n)]
            closet = [(x + 1 + j, y + i) for i in range(n) for j in range(2)]
            front = [(x - 1, y + i) for i in range(n)]
        else:  # right
            planks = [(x + 2, y + i) for i in range(n)]
            closet = [(x + j, y + i) for i in range(n) for j in range(2)]
            front = [(x + 3, y + i) for i in range(n)]
        return planks, closet, front

    # ---- door sides ------------------------------------------------------
    def door_sides(self):
        """Return the two rows of tiles on each side of a door/gate."""
        x, y, w, h = self.rect
        if self.rot % 2 == 0:  # horizontal door, rooms above and below
            return ([(x + i, y - 1) for i in range(w)],
                    [(x + i, y + h) for i in range(w)])
        return ([(x - 1, y + i) for i in range(h)],
                [(x + w, y + i) for i in range(h)])

    def to_json(self) -> dict:
        return {"id": self.id, "type": self.type, "x": self.x, "y": self.y,
                "rot": self.rot, "props": dict(self.props)}

    @staticmethod
    def from_json(d: dict) -> "MapObject":
        t = d["type"]
        props = dict(OBJECT_TYPES.get(t, {}).get("props", {}))
        saved = dict(d.get("props", {}))
        # Upgrade old maps: door price -> tier, gate open_round -> opens.
        if t == "door" and "price" in saved:
            price = saved.pop("price")
            saved.setdefault("tier", _LEGACY_DOOR_PRICE_TIER.get(price, 1))
        if t == "gate":
            saved.pop("open_round", None)
        props.update(saved)
        return MapObject(int(d["id"]), t, int(d["x"]), int(d["y"]), int(d.get("rot", 0)), props)


@dataclass
class Room:
    letter: str
    name: str
    color: tuple[int, int, int]


# 26 distinct, readable room colors.
ROOM_COLORS = [
    (178, 64, 64), (64, 120, 178), (88, 160, 80), (190, 140, 50), (140, 80, 170),
    (60, 160, 160), (200, 100, 140), (120, 120, 60), (90, 90, 190), (170, 110, 80),
    (70, 140, 110), (160, 70, 110), (110, 160, 200), (200, 170, 90), (100, 70, 140),
    (150, 190, 110), (210, 120, 90), (80, 110, 80), (180, 150, 200), (120, 90, 60),
    (60, 100, 140), (190, 90, 190), (140, 140, 140), (100, 180, 150), (170, 60, 60),
    (90, 150, 220),
]


class MapData:
    def __init__(self, width: int = 200, height: int = 150):
        self.width = width
        self.height = height
        self.grid: list[list[str]] = [[EMPTY] * width for _ in range(height)]
        self.rooms: dict[str, Room] = {}
        self.objects: list[MapObject] = []
        self.next_id = 1

    # ---- tiles -----------------------------------------------------------
    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def get(self, x: int, y: int) -> str:
        if self.in_bounds(x, y):
            return self.grid[y][x]
        return EMPTY

    def set(self, x: int, y: int, ch: str) -> bool:
        if self.in_bounds(x, y) and self.grid[y][x] != ch:
            self.grid[y][x] = ch
            return True
        return False

    def resize(self, width: int, height: int):
        """Resize keeping the top-left corner. Objects outside are removed."""
        new = [[EMPTY] * width for _ in range(height)]
        for y in range(min(height, self.height)):
            for x in range(min(width, self.width)):
                new[y][x] = self.grid[y][x]
        self.grid, self.width, self.height = new, width, height
        self.objects = [o for o in self.objects
                        if o.x >= 0 and o.y >= 0 and o.x + o.size[0] <= width and o.y + o.size[1] <= height]

    # ---- rooms -----------------------------------------------------------
    def free_room_letter(self) -> str | None:
        for ch in ROOM_LETTERS:
            if ch not in self.rooms:
                return ch
        return None

    def add_room(self, name: str = "") -> Room | None:
        letter = self.free_room_letter()
        if letter is None:
            return None
        idx = ROOM_LETTERS.index(letter)
        room = Room(letter, name or f"Room {letter.upper()}", ROOM_COLORS[idx % len(ROOM_COLORS)])
        self.rooms[letter] = room
        return room

    def delete_room(self, letter: str):
        """Delete a room. Its floor becomes floor without a room."""
        self.rooms.pop(letter, None)
        for row in self.grid:
            for x, ch in enumerate(row):
                if ch == letter:
                    row[x] = FLOOR_NO_ROOM

    def room_at(self, x: float, y: float) -> str | None:
        ch = self.get(int(x), int(y))
        return ch if is_room_floor(ch) else None

    def rooms_at(self, x: float, y: float) -> set[str]:
        """Rooms of the tile at (x, y). Door and gate tiles are wall tiles, so
        a tile inside a door/gate counts as BOTH rooms it connects (the game
        decides separately whether that door is open)."""
        letter = self.room_at(x, y)
        if letter:
            return {letter}
        tx, ty = int(x), int(y)
        for obj in self.objects:
            if obj.type in ("door", "gate") and obj.contains(tx, ty):
                return set(self.door_rooms(obj)) - {None}
        return set()

    def room_name(self, letter: str | None) -> str:
        if letter is None:
            return "-"
        room = self.rooms.get(letter)
        return room.name if room else f"(undefined room '{letter}')"

    def room_tiles(self) -> dict[str, list[tuple[int, int]]]:
        out: dict[str, list[tuple[int, int]]] = {}
        for y, row in enumerate(self.grid):
            for x, ch in enumerate(row):
                if ch in ROOM_LETTERS:
                    out.setdefault(ch, []).append((x, y))
        return out

    def room_label_points(self) -> dict[str, tuple[float, float]]:
        """A point inside each room to draw its name (tile nearest the centroid)."""
        points = {}
        for letter, tiles in self.room_tiles().items():
            cx = sum(t[0] for t in tiles) / len(tiles)
            cy = sum(t[1] for t in tiles) / len(tiles)
            best = min(tiles, key=lambda t: (t[0] - cx) ** 2 + (t[1] - cy) ** 2)
            points[letter] = (best[0] + 0.5, best[1] + 0.5)
        return points

    # ---- objects ---------------------------------------------------------
    def add_object(self, type_: str, x: int, y: int, rot: int = 0, props: dict | None = None) -> MapObject:
        obj = MapObject(self.next_id, type_, x, y, rot, dict(OBJECT_TYPES[type_]["props"]))
        if props:
            obj.props.update(props)
        self.next_id += 1
        self.objects.append(obj)
        return obj

    def object_at(self, x: int, y: int) -> MapObject | None:
        # Last drawn = on top = picked first.
        for obj in reversed(self.objects):
            if obj.contains(x, y):
                return obj
        return None

    def object_room(self, obj: MapObject) -> str | None:
        """The room an object belongs to."""
        if obj.type == "barricade":
            _, _, front = obj.barricade_parts()
            rooms = {self.room_at(*t) for t in front} - {None}
            return rooms.pop() if len(rooms) == 1 else None
        if obj.type in ("door", "gate"):
            return None
        rooms = [self.room_at(*t) for t in obj.tiles()]
        rooms = [r for r in rooms if r]
        return max(set(rooms), key=rooms.count) if rooms else None

    def door_rooms(self, obj: MapObject) -> tuple[str | None, str | None]:
        """The two rooms a door/gate connects (None if a side is not one room)."""
        result = []
        for side in obj.door_sides():
            rooms = {self.room_at(*t) for t in side}
            result.append(rooms.pop() if len(rooms) == 1 and None not in rooms else None)
        return result[0], result[1]

    # ---- save / load -----------------------------------------------------
    def save(self, base_path: str):
        """Save to <base_path>.txt and <base_path>.json."""
        os.makedirs(os.path.dirname(os.path.abspath(base_path)), exist_ok=True)
        with open(base_path + ".txt", "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join("".join(row) for row in self.grid) + "\n")
        data = {
            "version": 1,
            "width": self.width,
            "height": self.height,
            "next_id": self.next_id,
            "rooms": {r.letter: {"name": r.name, "color": list(r.color)}
                      for r in sorted(self.rooms.values(), key=lambda r: r.letter)},
            "objects": [o.to_json() for o in self.objects],
        }
        with open(base_path + ".json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")

    @staticmethod
    def load(base_path: str) -> "MapData":
        with open(base_path + ".json", encoding="utf-8") as f:
            data = json.load(f)
        with open(base_path + ".txt", encoding="utf-8") as f:
            lines = [line.rstrip("\n\r") for line in f]
        m = MapData(int(data["width"]), int(data["height"]))
        for y in range(m.height):
            line = lines[y] if y < len(lines) else ""
            for x in range(m.width):
                m.grid[y][x] = line[x] if x < len(line) else EMPTY
        for letter, r in data.get("rooms", {}).items():
            m.rooms[letter] = Room(letter, r.get("name", ""), tuple(r.get("color", (128, 128, 128))))
        m.objects = [MapObject.from_json(o) for o in data.get("objects", []) if o.get("type") in OBJECT_TYPES]
        m.next_id = max([int(data.get("next_id", 1))] + [o.id + 1 for o in m.objects])
        return m

    # ---- room graph ------------------------------------------------------
    def room_graph(self) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {letter: set() for letter in self.rooms}
        for obj in self.objects:
            if obj.type in ("door", "gate"):
                a, b = self.door_rooms(obj)
                if a and b and a != b:
                    graph.setdefault(a, set()).add(b)
                    graph.setdefault(b, set()).add(a)
        return graph


# --------------------------------------------------------------------------
# Map check
# --------------------------------------------------------------------------
@dataclass
class Issue:
    severity: str          # "error" or "warning"
    message: str
    pos: tuple[int, int] | None = None


STATION_TYPES = {"player_start", "perk_station", "power_switch", "armor_station",
                 "upgrade_machine", "specialis_machine", "lucky_chest", "clue",
                 "boss_spot", "rota_fortunae"}


def check_map(m: MapData) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda msg, pos=None: issues.append(Issue("error", msg, pos))
    warn = lambda msg, pos=None: issues.append(Issue("warning", msg, pos))

    tiles_by_room = m.room_tiles()

    # --- floor without a room / floor leaking outside -------------------
    no_room = None
    no_room_count = 0
    leaks = []
    for y, row in enumerate(m.grid):
        for x, ch in enumerate(row):
            if ch == FLOOR_NO_ROOM:
                no_room_count += 1
                no_room = no_room or (x, y)
            if is_floor(ch):
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if not m.in_bounds(nx, ny) or m.grid[ny][nx] == EMPTY:
                        leaks.append((x, y))
                        break
    if no_room_count:
        err(f"{no_room_count} floor tiles don't belong to a room", no_room)
    if leaks:
        err(f"{len(leaks)} floor tiles touch the outside (missing wall)", leaks[0])

    # --- rooms ------------------------------------------------------------
    for letter, tiles in tiles_by_room.items():
        if letter not in m.rooms:
            err(f"Floor uses room '{letter}', which is not in the room list", tiles[0])
    for letter, room in m.rooms.items():
        if not room.name.strip():
            err(f"Room '{letter}' has no name")
        tiles = tiles_by_room.get(letter)
        if not tiles:
            warn(f"Room '{room.name}' has no floor")
            continue
        parts = _count_parts(m, letter, tiles)
        if parts > 1:
            warn(f"Room '{room.name}' floor is split into {parts} separate parts", tiles[0])
    names = [r.name.strip().lower() for r in m.rooms.values() if r.name.strip()]
    for name in sorted({n for n in names if names.count(n) > 1}):
        err(f"Two rooms are named '{name}'")

    # --- objects ----------------------------------------------------------
    starts = [o for o in m.objects if o.type == "player_start"]
    if not starts:
        err("No player start")
    elif len(starts) > 1:
        err(f"{len(starts)} player starts (only one allowed)", (starts[1].x, starts[1].y))

    for obj in m.objects:
        label = OBJECT_TYPES[obj.type]["label"]
        pos = (obj.x, obj.y)
        if any(not m.in_bounds(*t) for t in obj.tiles()):
            err(f"{label} is outside the map", pos)
            continue
        if obj.type in ("door", "gate"):
            if any(m.get(*t) != WALL for t in obj.tiles()):
                err(f"{label} is not fully inside a wall", pos)
            a, b = m.door_rooms(obj)
            if not a or not b:
                err(f"{label} doesn't have one room on each side", pos)
            elif a == b:
                err(f"{label} has the same room ({m.room_name(a)}) on both sides", pos)
            if obj.type == "door" and obj.props.get("tier") not in DOOR_TIERS:
                err(f"Door has an invalid price tier ({obj.props.get('tier')!r}, must be 0-3)", pos)
            if obj.type == "gate" and obj.props.get("opens") not in GATE_OPENS:
                err(f"Gate has an invalid 'opens' rule ({obj.props.get('opens')!r})", pos)
        elif obj.type == "barricade":
            planks, closet, front = obj.barricade_parts()
            if any(m.get(*t) != WALL for t in planks):
                err("Barricade planks are not inside a wall (press R to turn it)", pos)
            if any(is_floor(m.get(*t)) for t in closet):
                err("Barricade closet overlaps floor (the closet must be behind the wall)", pos)
            if not m.object_room(obj):
                err("Barricade doesn't face exactly one room (press R to turn it)", pos)
        elif obj.type in STATION_TYPES:
            if any(not is_floor(m.get(*t)) for t in obj.tiles()):
                err(f"{label} is not fully on floor", pos)
            elif not m.object_room(obj):
                err(f"{label} is not in a room", pos)

    # overlapping objects
    owner: dict[tuple[int, int], MapObject] = {}
    reported = set()
    for obj in m.objects:
        for t in obj.tiles():
            other = owner.get(t)
            if other and (other.id, obj.id) not in reported:
                reported.add((other.id, obj.id))
                err(f"{OBJECT_TYPES[obj.type]['label']} overlaps {OBJECT_TYPES[other.type]['label']}", t)
            owner[t] = obj

    # --- reachability & starting room -------------------------------------
    if len(starts) == 1:
        start_room = m.object_room(starts[0])
        if start_room:
            graph = m.room_graph()
            seen = {start_room}
            queue = deque([start_room])
            while queue:
                r = queue.popleft()
                for n in graph.get(r, ()):
                    if n not in seen:
                        seen.add(n)
                        queue.append(n)
            for letter, room in m.rooms.items():
                if letter not in seen and tiles_by_room.get(letter):
                    err(f"Room '{room.name}' can't be reached from the start", tiles_by_room[letter][0])
            tiles = tiles_by_room.get(start_room, [])
            if tiles:
                w = max(t[0] for t in tiles) - min(t[0] for t in tiles) + 1
                h = max(t[1] for t in tiles) - min(t[1] for t in tiles) + 1
                sw, sh = SCREEN_TILES
                if w > sw - 2 or h > sh - 2:
                    warn(f"Starting room is {w}x{h} tiles, bigger than one screen ({sw - 2}x{sh - 2} max)",
                         (starts[0].x, starts[0].y))

    return issues


def _count_parts(m: MapData, letter: str, tiles: list[tuple[int, int]]) -> int:
    """How many separate pieces a room's floor is made of.

    Obstacles count as part of the room here (a table in the middle of a
    room doesn't split it); walls do split it.
    """
    passable = {letter, OBSTACLE_SOLID, OBSTACLE_LOW}
    left = set(tiles)
    parts = 0
    while left:
        parts += 1
        start = left.pop()
        seen = {start}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in seen and m.get(*n) in passable:
                    seen.add(n)
                    left.discard(n)
                    queue.append(n)
    return parts
