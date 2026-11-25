"""Map state: what every tile IS right now (plan §2.3). Pure module, no pygame.

Doors, gates and plank rows are `#` in the map file, so never trust the raw letter: ask this module.

Tile kinds (dynamic, one per tile):
    OUTSIDE        `.` outside the mansion
    WALL           `#`
    FLOOR          room floor (a-z) or `,`
    TALL           `O` obstacle: blocks walking and shots
    LOW            `+` obstacle: blocks walking, shots pass over
    DOOR_CLOSED    door / gate footprint, closed = solid wall for everything
    DOOR_OPEN      door / gate footprint, open = floor (walk, shots, sight, flow fields)
    PLANK          barricade plank row: always blocks the player and every shot
    CLOSET         barricade closet: creature-only space

Tile -> rooms table (built at load, never from the raw letter at runtime):
    floor -> its room · `O`/`+` -> the room they sit in (flood from the floor) · walls -> every room
    they touch (8 neighbors, doors / planks / closets included) · door / gate -> both rooms · plank and closet -> their barricade's room.

Every change bumps `revision` (flow fields and caches compare it) and is written to `changes`
(revision -> the tile indexes that changed), so the flow field's neighbor arrays update only those tiles.
"""

from __future__ import annotations

from collections import deque

import balance

from mortui.mapdata import (EMPTY, OBSTACLE_LOW, OBSTACLE_SOLID, WALL, MapData, MapObject, is_floor,
                            is_room_floor)

OUTSIDE, WALL_KIND, FLOOR, TALL, LOW, DOOR_CLOSED, DOOR_OPEN, PLANK, CLOSET = range(9)
KIND_NAMES = ("outside", "wall", "floor", "tall", "low", "door_closed", "door_open", "plank", "closet")

CREATURE_WALKABLE = (FLOOR, DOOR_OPEN, CLOSET)   # ground creatures (flow field + physics)

_LETTER_KIND = {EMPTY: OUTSIDE, WALL: WALL_KIND, OBSTACLE_SOLID: TALL, OBSTACLE_LOW: LOW}
_NO_ROOMS: tuple[str, ...] = ()


class MapState:
    def __init__(self, data: MapData):
        self.data = data
        self.width = data.width
        self.height = data.height
        self.revision = 0
        n = self.width * self.height
        self.kinds = bytearray(n)
        self.rooms: list[tuple[str, ...]] = [_NO_ROOMS] * n
        self.doors: dict[int, MapObject] = {}        # door + gate objects by id
        self.door_open: dict[int, bool] = {}
        self.barricades: dict[int, MapObject] = {}
        self.changes: list[tuple[int, tuple[int, ...]]] = []    # (revision, changed tile indexes), newest last
        self._build()

    # ---- building --------------------------------------------------------------------------------
    def _build(self):
        d, w = self.data, self.width
        kinds, rooms = self.kinds, self.rooms
        for y, row in enumerate(d.grid):
            base = y * w
            for x, ch in enumerate(row):
                if is_floor(ch):
                    kinds[base + x] = FLOOR
                    if is_room_floor(ch):
                        rooms[base + x] = (ch,)
                else:
                    kinds[base + x] = _LETTER_KIND.get(ch, OUTSIDE)

        # Obstacles: flood from the room floor through O / + tiles.
        queue = deque(i for i in range(len(kinds)) if kinds[i] == FLOOR and rooms[i])
        while queue:
            i = queue.popleft()
            x, y = i % w, i // w
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < self.height:
                    j = ny * w + nx
                    if kinds[j] in (TALL, LOW) and not rooms[j]:
                        rooms[j] = rooms[i]
                        queue.append(j)

        # Barricades: plank row + closet belong to the barricade's room.
        for obj in d.objects:
            if obj.type != "barricade":
                continue
            self.barricades[obj.id] = obj
            room = d.object_room(obj)
            owner = (room,) if room else _NO_ROOMS
            planks, closet, _front = obj.barricade_parts()
            for tiles, kind in ((closet, CLOSET), (planks, PLANK)):
                for tx, ty in tiles:
                    if self.in_bounds(tx, ty):
                        kinds[ty * w + tx] = kind
                        rooms[ty * w + tx] = owner

        # Doors and gates: closed at the start, count as both rooms.
        for obj in d.objects:
            if obj.type not in ("door", "gate"):
                continue
            self.doors[obj.id] = obj
            self.door_open[obj.id] = False
            both = tuple(sorted(r for r in d.door_rooms(obj) if r))
            for tx, ty in obj.tiles():
                if self.in_bounds(tx, ty):
                    kinds[ty * w + tx] = DOOR_CLOSED
                    rooms[ty * w + tx] = both

        # Walls: every room they touch (8 neighbors): floor, obstacles, doors, planks and closets
        # (so a wall beside a door counts as both of the door's rooms). Never from other walls.
        for i, k in enumerate(kinds):
            if k != WALL_KIND:
                continue
            x, y = i % w, i // w
            touched = set()
            for dy in (-1, 0, 1):
                ny = y + dy
                if not 0 <= ny < self.height:
                    continue
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if 0 <= nx < w and (dx or dy):
                        j = ny * w + nx
                        if kinds[j] not in (WALL_KIND, OUTSIDE):
                            touched.update(rooms[j])
            if touched:
                rooms[i] = tuple(sorted(touched))


    # ---- queries ---------------------------------------------------------------------------------
    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def kind(self, x: int, y: int) -> int:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.kinds[y * self.width + x]
        return OUTSIDE

    def kind_name(self, x: int, y: int) -> str:
        return KIND_NAMES[self.kind(x, y)]

    def rooms_at(self, x: int, y: int) -> tuple[str, ...]:
        """Rooms this tile belongs to (from the tile -> rooms table)."""
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.rooms[y * self.width + x]
        return _NO_ROOMS

    def blocks_player(self, x: int, y: int) -> bool:
        return self.kind(x, y) not in (FLOOR, DOOR_OPEN)

    def blocks_creature(self, x: int, y: int) -> bool:
        """Ground creatures walk on floor, open doors and closet tiles (creature-only space). Plank rows
        block until slice 6 (broken planks: a one-way exit)."""
        return self.kind(x, y) not in CREATURE_WALKABLE

    def blocks_shots(self, x: int, y: int) -> bool:
        return self.kind(x, y) not in (FLOOR, DOOR_OPEN, LOW)

    def blocks_melee(self, x: int, y: int) -> bool:
        """Melee swings stop at walls, closed doors and tall obstacles, but reach over `+` and through the
        plank row into the closet (doc 01 §6: melee reaches into barricades)."""
        return self.kind(x, y) in (OUTSIDE, WALL_KIND, TALL, DOOR_CLOSED)

    # ---- changes ---------------------------------------------------------------------------------
    def set_door_open(self, door_id: int, is_open: bool) -> bool:
        """Open / close a door or gate footprint. Returns True if anything changed."""
        obj = self.doors.get(door_id)
        if obj is None or self.door_open[door_id] == is_open:
            return False
        self.door_open[door_id] = is_open
        kind = DOOR_OPEN if is_open else DOOR_CLOSED
        changed = []
        for tx, ty in obj.tiles():
            if self.in_bounds(tx, ty):
                self.kinds[ty * self.width + tx] = kind
                changed.append(ty * self.width + tx)
        self.revision += 1
        self.changes.append((self.revision, tuple(changed)))
        del self.changes[:-balance.MAP_CHANGES_KEPT]
        return True

    def player_start(self) -> MapObject | None:
        for obj in self.data.objects:
            if obj.type == "player_start":
                return obj
        return None
