"""Doors and Ballroom gates (doc 02 §3, doc 13 §13.2). Pure module: no pygame.

    set_open(world, id, open)    the one way a door or gate opens / closes (buying, commands, round 10 later)
    buy(world, p, id)            E on a closed door: pay its tier's price, it opens for good
    price(world, id)             balance.DOOR_PRICE_TIER_<tier> (the map stores only the tier)
    unlock(world, rooms)         rooms joined to the start through bought doors (world.unlocked)

A door opens from either side and stays open. Opening ANY door or gate joined to a locked room unlocks that
room: its barricades become reachable in the flow field (a closed door is a wall there), so they join the
spawn list on their own, and it lights up on the Tab map (slice 9). An open footprint is floor for walking,
shots, sight and flow fields (world/mapstate.py); every change bumps the map revision, so the flow field
rebuilds and the room visibility updates.

Gates are closed walls until their rules fire (slice 22, systems/boss.py): `round_10` opens when round 10 begins,
both slam at the boss lock-in, `round_10` opens again when the boss dies and `after_boss` once the boss is dead and
both its rooms are unlocked. The `gate` command opens / closes them for tests. E on a closed gate shows "Locked".
"""

from __future__ import annotations

import math

from mortui.systems import economy


def start_rooms(state) -> set[str]:
    """The room(s) of the player start: unlocked from the first second."""
    p = state.player_start()
    if p is None:
        return set()
    return set(state.rooms_at(p.x, p.y)) or {r for r in [state.data.object_room(p)] if r}


def price(world, door_id: int) -> int:
    obj = world.map.doors[door_id]
    return economy.door_price(obj.props.get("tier"))


def distance(obj, x: float, y: float) -> float:
    """From a point to the footprint (0 inside it)."""
    rx, ry, w, h = obj.rect
    dx = max(rx - x, 0.0, x - (rx + w))
    dy = max(ry - y, 0.0, y - (ry + h))
    return math.hypot(dx, dy)


def side_of(obj, x: float, y: float) -> int:
    """0 = the first of door_sides() (above / left), 1 = the second (below / right)."""
    cx, cy = obj.center
    return int((y if obj.rot % 2 == 0 else x) >= (cy if obj.rot % 2 == 0 else cx))


def unlock(world, rooms, source: str) -> list[str]:
    """Rooms become unlocked (never locked again). Returns the new ones."""
    new = sorted(r for r in rooms if r and r not in world.unlocked)
    for r in new:
        world.unlocked.add(r)
        world.emit("map", f"room unlocked: {world.map.data.room_name(r)} ({source})", what="unlock", room=r)
        from mortui.systems import clue
        clue.on_unlock(world, r, source)          # the clue branch: the first opened room keeps its note
    return new


def set_open(world, door_id: int, is_open: bool, source: str = "dev") -> bool:
    """Open / close one door or gate. Returns True if it changed. Closing is refused while something
    stands in it (test only)."""
    state = world.map
    if door_id not in state.doors:
        raise ValueError(f"no door or gate #{door_id}")
    if not is_open and state.door_open.get(door_id):
        tiles = set(state.doors[door_id].tiles())
        bodies = [world.player] + [c for c in world.creatures if not c.dead]
        for b in bodies:
            if b is not None and _touches(tiles, b.x, b.y, b.hitbox):
                raise ValueError(f"#{door_id} can't close: something stands in it")
    if not state.set_door_open(door_id, is_open):
        return False
    obj = state.doors[door_id]
    rooms = [r for r in state.data.door_rooms(obj) if r]
    names = " / ".join(state.data.room_name(r) for r in rooms) or "-"
    p = world.player
    side = side_of(obj, p.x, p.y) if p is not None else 0
    world.emit("map", f"{obj.type} #{door_id} ({names}) {'opened' if is_open else 'closed'} by {source}, "
                      f"map revision {state.revision}", what="door", door=door_id, open=is_open, side=side,
               type=obj.type, source=source)
    if is_open:
        unlock(world, rooms, f"{obj.type} #{door_id}")
    return True


def buy(world, p, door_id: int) -> bool:
    """E on a closed door in range: pay and open it. Refusal "Not enough coins" if short."""
    from mortui.systems import interact
    state = world.map
    obj = state.doors.get(door_id)
    if obj is None or obj.type != "door" or state.door_open[door_id]:
        return False
    cost = price(world, door_id)
    if not economy.spend(world, cost, f"door #{door_id}"):
        interact.refuse(world, "no_coins", price=cost)
        return False
    set_open(world, door_id, True, source="bought")
    world.emit("buy", f"door #{door_id} for {cost} coins", what="door", door=door_id, price=cost)
    return True


def _touches(tiles, x: float, y: float, r: float) -> bool:
    for tx, ty in tiles:
        cx, cy = min(max(x, tx), tx + 1), min(max(y, ty), ty + 1)
        if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
            return True
    return False


def set_all(world, is_open: bool, source: str = "dev", kind: str | None = None) -> int:
    """Every door and gate (or only `kind`). Returns how many changed."""
    n = 0
    for did in sorted(world.map.doors):
        if kind is not None and world.map.doors[did].type != kind:
            continue
        try:
            n += set_open(world, did, is_open, source)
        except ValueError as e:                      # occupied: that one stays open
            world.emit("map", str(e), what="door", door=did)
    return n


# ---- names (commands) ------------------------------------------------------------------------------
def gate_labels(state) -> dict[int, str]:
    """Gate id -> the room it leads to from the Ballroom side: the room NOT shared by every gate."""
    gates = {did: obj for did, obj in sorted(state.doors.items()) if obj.type == "gate"}
    rooms = {did: [r for r in state.data.door_rooms(obj) if r] for did, obj in gates.items()}
    shared = set.intersection(*(set(r) for r in rooms.values())) if rooms else set()
    out = {}
    for did, rs in rooms.items():
        own = [r for r in rs if r not in shared] or rs
        out[did] = " / ".join(state.data.room_name(r) for r in own)
    return out


def find(world, which: str, kind: str = "door") -> list[int]:
    """`#id`, `"a-b"` (two room names or starts, any order) or `all` -> door ids. Gates: `#id`, the room it
    leads to (`music`, `library`) or `all`. Raises ValueError."""
    from mortui.systems import player as player_sys
    state = world.map
    w = which.strip().strip('"').strip()
    ids = sorted(did for did, obj in state.doors.items() if obj.type == kind)
    if w.lower() == "all":
        return ids
    if w.startswith("#") or w.isdigit():
        try:
            did = int(w.lstrip("#"))
        except ValueError:
            raise ValueError(f"bad id {w!r}: expected #<number>") from None
        if did not in state.doors:
            raise ValueError(f"no door or gate #{did} (the 'objects' overlay shows the ids)")
        return [did]
    data = state.data
    names = {data.room_name(k): k for k in data.rooms}
    if kind == "gate":
        labels = gate_labels(state)
        hits = [did for did, label in labels.items() if label.lower().startswith(w.lower())]
        if len(hits) != 1:
            raise ValueError(f"no single gate {w!r}: {', '.join(labels.values()) or 'none'} or all")
        return hits
    parts = [x.strip() for x in w.split("-")]
    if len(parts) != 2 or not all(parts):
        raise ValueError(f"expected #id, \"room-room\" or all (got {w!r})")
    try:
        a, b = (names[player_sys._match_room(list(names), x)] for x in parts)
    except Exception as e:                           # CommandError from the room matcher
        raise ValueError(str(e).rstrip(".")) from None
    hits = [did for did in ids if set(data.door_rooms(state.doors[did])) == {a, b}]
    if not hits:
        raise ValueError(f"no door between {data.room_name(a)} and {data.room_name(b)}")
    return hits


# ---- commands (doc 13 §13.2) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg, CommandError

    def run(ctx, which, state, kind):
        world = ctx.require_world()
        is_open = state == "open"
        try:
            ids = find(world, which, kind)
        except ValueError as e:
            raise CommandError(f"{e}.") from None
        changed, out = 0, []
        for did in ids:
            try:
                changed += set_open(world, did, is_open)
            except ValueError as e:
                out.append(f"{e}.")
        noun = "gate(s)" if kind == "gate" else "door(s)"
        unlocked = ", ".join(world.map.data.room_name(r) for r in sorted(world.unlocked))
        return out + [f"{changed} {noun} {'opened' if is_open else 'closed'} (map revision {world.map.revision}). "
                      f"Unlocked: {unlocked or '-'}."]

    def door(ctx, which, state="open"):
        return run(ctx, which, state, "door")

    def gate(ctx, which, state="open"):
        return run(ctx, which, state, "gate")

    def doors_list(ctx):
        world = ctx.require_world()
        state = world.map
        lines = []
        for did, obj in sorted(state.doors.items()):
            names = " - ".join(state.data.room_name(r) for r in state.data.door_rooms(obj) if r)
            what = (f"tier {obj.props.get('tier')}, {price(world, did)} coins" if obj.type == "door"
                    else f"opens {obj.props.get('opens')}")
            lines.append(f"  #{did} {obj.type} {names}: {what} · {'OPEN' if state.door_open[did] else 'closed'}")
        unlocked = ", ".join(state.data.room_name(r) for r in sorted(world.unlocked))
        return [f"{len(lines)} doors / gates (unlocked rooms: {unlocked or '-'}):"] + lines

    reg.add("door", door, args=[Arg("which", "str", help='#id, "room-room" (e.g. "music-dining") or all'),
                                Arg("state", CHOICE, optional=True, default="open", choices=["open", "close"])],
            help="open / close doors for free (closing is test only; buying = E in the game)",
            example='door "music-dining" open')
    reg.add("gate", gate, args=[Arg("which", "str", help="music, library (the room it leads to), #id or all"),
                                Arg("state", CHOICE, optional=True, default="open", choices=["open", "close"])],
            help="open / close the Ballroom gates for free (test; their rules: systems/boss.py)", example="gate music open")
    reg.add("doors", doors_list, help="every door and gate: rooms, tier, price, open or closed; unlocked rooms")
