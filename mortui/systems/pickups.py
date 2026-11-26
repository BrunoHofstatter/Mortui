"""Pickups on the floor (doc 04 §7, doc 01 §7 "Max Ammo pickup"). Pure module: no pygame.

Slice 13: Max Ammo. One creature per `max_ammo` round carries it (picked at round start, systems/rounds.py);
it DROPS where the carrier dies:
- inside a barricade -> on the room-side floor in front of it (the front tile closest to the carrier);
- on a tile the player can't walk on -> the nearest walkable spot (MAX_AMMO_DROP_SEARCH tiles).
On the floor it lives MAX_AMMO_DURATION (blinking the last MAX_AMMO_BLINK_TIME; the timer keeps running
through the break). Walking over it (center within MAX_AMMO_PICKUP_RADIUS) fills the magazine AND reserve of
every gun (weapons.fill_all: running reloads end). A "Max Ammo!" announcement when it drops, a minimap icon
while it lies there.

Plain functions: drop_max_ammo (the carrier's death, `drop maxammo`), update (once per step), collect,
clear. Events ("pickup"): drop, collect, expire.
"""

from __future__ import annotations

import math

import balance
from mortui.world import physics

KINDS = ("max_ammo",)


class Pickup:
    __slots__ = ("id", "kind", "x", "y", "born", "until", "source", "taken")

    def __init__(self, pid: int, kind: str, x: float, y: float, born: float, source: str):
        self.id = pid
        self.kind = kind
        self.x, self.y = x, y
        self.born = born
        self.until = born + balance.MAX_AMMO_DURATION
        self.source = source                     # who dropped it ("skeleton#41", "drop command")
        self.taken = False

    @property
    def look(self) -> str:
        return balance.MAX_AMMO_LOOK

    @property
    def state(self) -> str:
        return "taken" if self.taken else "floor"

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.MAX_AMMO_PICKUP_RADIUS

    @property
    def facing(self) -> float:
        return 0.0

    def left(self, now: float) -> float:
        return max(0.0, self.until - now)

    def blinking(self, now: float) -> bool:
        return self.left(now) <= balance.MAX_AMMO_BLINK_TIME

    def debug_info(self, now: float) -> dict:
        return {"id": self.id, "kind": self.kind, "pos": (round(self.x, 2), round(self.y, 2)),
                "left": f"{self.left(now):.1f} s" + (" (blinking)" if self.blinking(now) else ""), "from": self.source}


def drop_point(world, x: float, y: float, barricade: int | None) -> tuple[float, float]:
    """Where a drop lands (doc 04 §7): in front of its barricade (room side), else on walkable floor."""
    if barricade is not None:
        b = world.barricades.get(barricade)
        if b is not None and b.front:
            tx, ty = min(b.front, key=lambda t: ((t[0] + 0.5 - x) ** 2 + (t[1] + 0.5 - y) ** 2, t))
            x, y = tx + 0.5, ty + 0.5
    r = balance.PLAYER_HITBOX_RADIUS
    spot = physics.nearest_free(world.map.blocks_player, x, y, r, balance.MAX_AMMO_DROP_SEARCH)
    return spot if spot is not None else (x, y)


def drop_max_ammo(world, x: float, y: float, source: str, barricade: int | None = None) -> Pickup:
    px, py = drop_point(world, x, y, barricade)
    pk = Pickup(world.next_id(), "max_ammo", px, py, world.time, source)
    world.pickups.append(pk)
    moved = math.hypot(px - x, py - y)
    world.emit("pickup", f"Max Ammo #{pk.id} dropped by {source} at {px:.2f},{py:.2f}"
                         + (f" (moved {moved:.1f} tiles onto the floor)" if moved > 0.05 else "")
                         + f", {balance.MAX_AMMO_DURATION:g} s", what="drop", item="max_ammo", id=pk.id, x=px, y=py)
    world.emit("announce", "Max Ammo!", key="max_ammo")
    return pk


def collect(world, pk: Pickup) -> None:
    from mortui.weapons import base as weapons
    pk.taken = True
    p = world.player
    weapons.fill_all(world, p, "max ammo")
    world.emit("pickup", f"Max Ammo #{pk.id} picked up: every gun full ({pk.left(world.time):.1f} s were left)",
               what="collect", item=pk.kind, id=pk.id, x=pk.x, y=pk.y)


def update(world, dt: float) -> None:
    if not world.pickups:
        return
    now = world.time
    p = world.player
    r2 = balance.MAX_AMMO_PICKUP_RADIUS ** 2
    for pk in world.pickups:
        if pk.taken:
            continue
        if p is not None and not p.dead and (p.x - pk.x) ** 2 + (p.y - pk.y) ** 2 <= r2:
            collect(world, pk)
        elif now >= pk.until - balance.TIME_EPSILON:
            pk.taken = True
            world.emit("pickup", f"Max Ammo #{pk.id} expired after {balance.MAX_AMMO_DURATION:g} s untouched",
                       what="expire", item=pk.kind, id=pk.id, x=pk.x, y=pk.y)
    world.pickups[:] = [pk for pk in world.pickups if not pk.taken]


def clear(world) -> int:
    n = len(world.pickups)
    world.pickups.clear()
    return n


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg, CommandError
    from mortui.creatures.registry import parse_at

    def drop(ctx, kind, at="cursor"):
        world = ctx.require_world()
        p = world.player
        how = parse_at(at)
        if how[0] == "cursor":
            aim = p.intent.aim if p is not None else None
            if aim is None:
                raise CommandError("No mouse position yet: use at=x,y.")
            x, y = aim
            bid = None
        elif how[0] in ("closet", "front"):
            b = world.barricades.get(how[1])
            if b is None:
                raise CommandError(f"No barricade #{how[1]}.")
            x, y = b.center
            bid = b.id if how[0] == "closet" else None
            if how[0] == "front":
                from mortui.systems import barricades
                x, y = barricades.front_point(b, "zombie")
        elif how[0] == "ring":
            x, y = p.x + how[1], p.y
            bid = None
        else:
            x, y, bid = how[1], how[2], None
        pk = drop_max_ammo(world, x, y, "drop command", bid)
        return f"Max Ammo #{pk.id} at {pk.x:.2f},{pk.y:.2f} for {balance.MAX_AMMO_DURATION:g} s."

    def pickups_(ctx, what=None):
        world = ctx.require_world()
        if what == "clear":
            return f"{clear(world)} pickup(s) removed."
        now = world.time
        if not world.pickups:
            return "No pickups on the floor."
        return [f"#{pk.id} {pk.kind} at {pk.x:.1f},{pk.y:.1f} · {pk.left(now):.1f} s left · from {pk.source}"
                for pk in world.pickups]

    def at_ok(v):
        try:
            parse_at(v)
        except ValueError as e:
            return str(e)
        return None

    reg.add("drop", drop, args=[Arg("kind", CHOICE, choices=["maxammo"], what="pickup")],
            options=[Arg("at", "str", default="cursor", check=at_ok,
                         help="cursor (default), closet:#id (lands in front of it), front:#id, ring:<r>, or x,y")],
            help="drop a pickup through the real drop rule (closet -> room side, wall -> nearest floor)",
            example="drop maxammo at=closet:#15")
    reg.add("pickups", pickups_, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="list the pickups on the floor (clear: remove them)")
