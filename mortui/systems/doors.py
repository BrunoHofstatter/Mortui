"""Doors and gates (doc 02, doc 13 §13.2). Pure module: no pygame.

Slice 5: the map-state side only, so the full mansion can be opened for the flow field's performance test
(`perf_fullmap`): `set_open` (the plain function everything calls) and the `door` command. Buying doors,
prices, prompts and the gates' round rules arrive in slice 8 and call the same `set_open`.
An open door / gate footprint is floor for walking, shots, sight and flow fields (world/mapstate.py); every
change bumps the map revision, so the flow field rebuilds.
"""

from __future__ import annotations


def set_open(world, door_id: int, is_open: bool, source: str = "dev") -> bool:
    """Open / close one door or gate. Returns True if it changed."""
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
    rooms = " / ".join(state.data.room_name(r) for r in state.data.door_rooms(obj) if r) or "-"
    world.emit("map", f"{obj.type} #{door_id} ({rooms}) {'opened' if is_open else 'closed'} by {source}, "
                      f"map revision {state.revision}", what="door", door=door_id, open=is_open)
    return True


def _touches(tiles, x: float, y: float, r: float) -> bool:
    for tx, ty in tiles:
        cx, cy = min(max(x, tx), tx + 1), min(max(y, ty), ty + 1)
        if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
            return True
    return False


def set_all(world, is_open: bool, source: str = "dev") -> int:
    """Every door and gate. Returns how many changed."""
    n = 0
    for did in sorted(world.map.doors):
        try:
            n += set_open(world, did, is_open, source)
        except ValueError as e:                      # occupied: that one stays open
            world.emit("map", str(e), what="door", door=did)
    return n


# ---- commands (doc 13 §13.2) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg, CommandError

    def door_ok(v):
        if v == "all":
            return None
        try:
            int(v.lstrip("#"))
            return None
        except ValueError:
            return "expected #id or all"

    def door(ctx, which, state="open"):
        world = ctx.require_world()
        is_open = state == "open"
        if which == "all":
            n = set_all(world, is_open)
            return f"{n} door(s) / gate(s) {'opened' if is_open else 'closed'} (map revision {world.map.revision})."
        did = int(which.lstrip("#"))
        try:
            changed = set_open(world, did, is_open)
        except ValueError as e:
            raise CommandError(f"{e}. 'objects' overlay shows the ids.") from None
        return f"#{did} {'opened' if is_open else 'closed'}." if changed else f"#{did} was already {state}."

    reg.add("door", door, args=[Arg("which", "str", check=door_ok, help="#id (objects overlay) or all"),
                                Arg("state", CHOICE, optional=True, default="open", choices=["open", "close"])],
            help="open / close doors and gates in the map state (closing is test only; buying: slice 8)",
            example="door all open")
