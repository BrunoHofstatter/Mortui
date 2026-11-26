"""Room visibility (doc 12 A7, doc 02 §8). Pure module: no pygame.

What you can see is room-based, never a line of sight:
    visible   the room(s) under the player's center (a doorway counts as both rooms) + every room joined to
              them by an OPEN door or gate: drawn normally, with their creatures
    tease     a room joined to yours by a CLOSED door or gate (and not visible): very dark, furniture
              faintly shows, no creatures
    dark      every other room and the empty space between rooms: no creatures
Rooms come from the tile -> rooms table (world/mapstate.py), never the raw letter, so walls, furniture and
closets are lit with their room and a closet's creatures hide with their barricade's room.

Every room has a light level that moves toward its target (ROOM_LIGHT_VISIBLE / _TEASE / _DARK) over
ROOM_FADE_TIME of game time; the renderer multiplies it over the world (render/lighting.py) and draws a
creature only while its tile's rooms are lit at least ROOM_LIGHT_CREATURE_MIN.

"Seen" map icons (doc 02 §8): an object of SEEN_TYPES counts as seen once it has been on the player's screen
while its room was visible (`mark_seen`, called by the match scene with the camera's view every frame; test
overlays never call it). The minimap / Tab map read `seen` from slice 9. Announced positions (the moving
chest, slice 17) are kept apart from this.

`reveal on` (test mode) turns the darkness off: every room is lit and every creature drawn. It never changes
what counts as seen.
"""

from __future__ import annotations

import math

import balance

# Map objects that get a minimap / Tab icon once seen (doc 02 §8). Power switch: only the chosen one (slice 18;
# the unchosen spots are empty floor).
SEEN_TYPES = ("lucky_chest", "perk_station", "armor_station", "upgrade_machine", "specialis_machine", "rota_fortunae",
              "power_switch")


def sight(state, door_rooms: dict, here) -> tuple[frozenset, frozenset]:
    """(visible, tease) rooms for a player in the rooms `here`."""
    visible = set(here)
    tease = set()
    for did, (a, b) in door_rooms.items():
        is_open = state.door_open.get(did, False)
        for mine, other in ((a, b), (b, a)):
            if mine in here and other:
                (visible if is_open else tease).add(other)
    return frozenset(visible), frozenset(tease - visible)


class Visibility:
    def __init__(self, state, power_switch: int | None = None):
        self.state = state
        data = state.data
        self.letters = tuple(sorted(data.rooms))
        self.door_rooms = {did: data.door_rooms(obj) for did, obj in sorted(state.doors.items())}
        self.here: tuple[str, ...] = ()
        self.visible: frozenset = frozenset()
        self.tease: frozenset = frozenset()
        self.levels: dict[str, float] = {r: balance.ROOM_LIGHT_DARK for r in self.letters}
        self.reveal = False
        self.seen: set[int] = set()
        self.announced: set[int] = set()  # map icons announced in unseen rooms (moving chest, slice 17)
        self._key = None
        self._snap = True                 # the first update jumps to the targets (no fade-in at match start)
        self.power_switch = power_switch
        self.seen_objects = [o for o in data.objects if o.type in SEEN_TYPES
                             and (o.type != "power_switch" or o.id == power_switch)]
        self._object_by_id = {o.id: o for o in self.seen_objects}
        self._object_rooms = {o.id: data.object_room(o) for o in self.seen_objects}

    def set_power_switch(self, world, sid: int, old: int | None = None) -> None:
        """`power room`: the chosen switch moved. The old spot is empty floor again (no icon)."""
        data = self.state.data
        self.power_switch = sid
        self.seen_objects = [o for o in data.objects if o.type in SEEN_TYPES
                             and (o.type != "power_switch" or o.id == sid)]
        self._object_by_id = {o.id: o for o in self.seen_objects}
        self._object_rooms = {o.id: data.object_room(o) for o in self.seen_objects}
        if old is not None:
            self.seen.discard(old)
            self.announced.discard(old)

    # ---- rules ------------------------------------------------------------------------------------
    def target(self, room: str) -> float:
        if room in self.visible:
            return balance.ROOM_LIGHT_VISIBLE
        if room in self.tease:
            return balance.ROOM_LIGHT_TEASE
        return balance.ROOM_LIGHT_DARK

    def status(self, room: str) -> str:
        return "visible" if room in self.visible else ("tease" if room in self.tease else "dark")

    def update(self, world, dt: float) -> None:
        """Every game step: the rooms under the player, the sight sets (only when they or the doors
        changed), then every room's light moves toward its target."""
        p = world.player
        here = self.here
        if p is not None:
            got = self.state.rooms_at(math.floor(p.x), math.floor(p.y))
            if got:                                    # noclip over the empty space keeps the last room
                here = got
        key = (here, self.state.revision)
        if key != self._key:
            self._key = key
            before = self.visible
            self.here = here
            self.visible, self.tease = sight(self.state, self.door_rooms, here)
            if self.visible != before:
                name = self.state.data.room_name
                world.emit("map", f"in {' + '.join(name(r) for r in here) or '-'}: visible "
                                  f"{', '.join(name(r) for r in sorted(self.visible)) or '-'}; tease "
                                  f"{', '.join(name(r) for r in sorted(self.tease)) or '-'}",
                           what="sight", here=list(here), visible=sorted(self.visible), tease=sorted(self.tease))
        if self._snap:
            self._snap = False
            for r in self.letters:
                self.levels[r] = self.target(r)
            return
        step = dt / balance.ROOM_FADE_TIME if balance.ROOM_FADE_TIME > 0 else 1.0
        for r in self.letters:
            want, now = self.target(r), self.levels[r]
            if now < want:
                self.levels[r] = min(want, now + step)
            elif now > want:
                self.levels[r] = max(want, now - step)

    # ---- queries (renderer, overlays, tests) --------------------------------------------------------
    def level(self, room: str) -> float:
        if self.reveal:
            return balance.ROOM_LIGHT_VISIBLE
        return self.levels.get(room, balance.ROOM_LIGHT_DARK)

    def level_at(self, tx: int, ty: int) -> float:
        """A tile's light: its brightest room (a wall or doorway between two rooms takes the lit one)."""
        rooms = self.state.rooms_at(tx, ty)
        if self.reveal:
            return balance.ROOM_LIGHT_VISIBLE
        return max((self.levels.get(r, balance.ROOM_LIGHT_DARK) for r in rooms), default=balance.ROOM_LIGHT_DARK)

    def shows(self, x: float, y: float) -> bool:
        """Is a creature at (x, y) drawn? By its tile's rooms (a closet tile belongs to its barricade's room)."""
        return self.reveal or self.level_at(math.floor(x), math.floor(y)) >= balance.ROOM_LIGHT_CREATURE_MIN - 1e-9

    def object_visible(self, obj_id: int) -> bool:
        """Is a seen-type object's room visible right now (its target, not the fade)?"""
        return self._object_rooms.get(obj_id) in self.visible

    def mark_seen(self, world, x0: float, y0: float, x1: float, y1: float) -> int:
        """Objects of SEEN_TYPES overlapping the view (tiles) whose room is visible count as seen. Returns
        how many were new. Called with the real camera view by the match scene."""
        new = 0
        for obj in self.seen_objects:
            if obj.id in self.seen or self._object_rooms.get(obj.id) not in self.visible:
                continue
            x, y, w, h = obj.rect
            if x + w <= x0 or x >= x1 or y + h <= y0 or y >= y1:
                continue
            self.seen.add(obj.id)
            new += 1
            world.emit("map", f"seen #{obj.id} {obj.type} ({self.state.data.room_name(self._object_rooms[obj.id])})",
                       what="seen", obj=obj.id, type=obj.type)
        return new

    def set_seen(self, world, everything: bool) -> int:
        """`seen all|none` (test mode). Does not touch `announced` (they are separate)."""
        if everything:
            self.seen = {o.id for o in self.seen_objects}
        else:
            self.seen = set()
        world.emit("map", f"seen {'all' if everything else 'none'} ({len(self.seen)} icons)", what="seen_set")
        return len(self.seen)

    def announce(self, world, obj_id: int) -> bool:
        """Mark an object's map icon as announced (shows on minimap & Tab map even in an unseen / locked
        room, doc 06 §5). Kept separate from `seen`."""
        obj = self._object_by_id.get(obj_id)
        if obj is None:
            return False
        if obj_id in self.announced:
            return False
        self.announced.add(obj_id)
        world.emit("map", f"announced #{obj.id} {obj.type} ({self.state.data.room_name(self._object_rooms[obj.id])})",
                   what="announce", obj=obj.id, type=obj.type)
        return True

    def clear_announced(self, world, obj_id: int | None = None) -> int:
        """Remove one announced map icon, or all of them (obj_id=None). Returns how many were removed."""
        if obj_id is None:
            n = len(self.announced)
            self.announced.clear()
        elif obj_id in self.announced:
            self.announced.discard(obj_id)
            n = 1
        else:
            n = 0
        if n:
            world.emit("map", f"cleared {n} announced map icon(s)", what="announce_clear")
        return n

    def map_icon_ids(self) -> set[int]:
        """All map object ids the minimap and Tab full map should draw: seen OR announced."""
        return self.seen | self.announced

    def debug_info(self) -> dict:
        name = self.state.data.room_name
        return {"here": " + ".join(name(r) for r in self.here) or "-",
                "visible": ", ".join(name(r) for r in sorted(self.visible)) or "-",
                "tease": ", ".join(name(r) for r in sorted(self.tease)) or "-",
                "reveal": self.reveal,
                "seen": f"{len(self.seen)}/{len(self.seen_objects)}",
                "announced": len(self.announced)}


# ---- commands (doc 13 §13.2) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, ONOFF, STR, Arg, CommandError

    def reveal(ctx, state=None):
        world = ctx.require_world()
        vis = world.visibility
        vis.reveal = (not vis.reveal) if state is None else state == "on"
        world.emit("dev", f"reveal {'on' if vis.reveal else 'off'}")
        return (f"Room darkness {'off: every room lit, every creature drawn' if vis.reveal else 'on'} "
                "(what counts as seen doesn't change).")

    def seen(ctx, which=None):
        world = ctx.require_world()
        vis = world.visibility
        if which is None:
            data = world.map.data
            by_type: dict[str, list[str]] = {}
            for o in vis.seen_objects:
                if o.id in vis.seen:
                    by_type.setdefault(o.type, []).append(f"#{o.id} {data.room_name(data.object_room(o))}")
            lines = [f"Seen map icons: {len(vis.seen)}/{len(vis.seen_objects)} (announced: {len(vis.announced)})."]
            lines += [f"  {t}: {', '.join(v)}" for t, v in sorted(by_type.items())]
            if vis.announced:
                ann = [f"#{oid} {vis._object_by_id[oid].type} ({data.room_name(vis._object_rooms[oid])})"
                       for oid in sorted(vis.announced) if oid in vis._object_by_id]
                lines.append(f"  announced: {', '.join(ann)}")
            return lines
        n = vis.set_seen(world, which == "all")
        return f"Seen map icons: {n}/{len(vis.seen_objects)}."

    def seen_announce(ctx, target):
        world = ctx.require_world()
        vis = world.visibility
        if target == "none":
            n = vis.clear_announced(world)
            return f"Cleared {n} announced map icon(s)."
        oid = int(target.lstrip("#"))
        if oid not in vis._object_by_id:
            raise CommandError(f"Object #{oid} is not a map-icon station (seen types: {', '.join(SEEN_TYPES)}).")
        vis.announce(world, oid)
        obj = vis._object_by_id[oid]
        return f"Announced #{oid} {obj.type} ({world.map.data.room_name(vis._object_rooms[oid])}) on the map."

    def ann_ok(v):
        if v == "none":
            return None
        s = v.lstrip("#")
        return None if s.isdigit() and int(s) > 0 else "expected #<object id> or none"

    reg.add("reveal", reveal, args=[Arg("state", ONOFF, optional=True)],
            help="no room darkness (every room lit, every creature drawn); no state = toggle", example="reveal on")
    reg.add("seen", seen, args=[Arg("which", CHOICE, optional=True, choices=["all", "none"])],
            help="list the seen map icons, or mark all / none seen", example="seen all")
    reg.add("seen announce", seen_announce, args=[Arg("target", STR, check=ann_ok, help="#<id> or none")],
            help="test tool: announce a station's map icon even in an unseen room (moving chest)",
            example="seen announce #49")
