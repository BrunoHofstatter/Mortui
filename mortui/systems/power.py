"""Power (doc 07, doc 12 A6). Slice 12: the LOOK only. Pure module: no pygame.

Matches start with the power off (doc 02 §9). `power_on` starts the light wave: every room's lights flicker on in
turn, spreading from the switch room through the door graph (world/lights.py), over POWER_ON_FLICKER_TIME. The
renderer reads `room_level` (0 off .. 1 on) for each room's ambient light, its light pools and halos, and the
Alchemy Lab's amber circuits. Outdoor rooms (the Garden's moonlight) ignore it.

Until the real power switch arrives (slice 18: tasks, the chosen switch spot, machines and perks needing power),
the wave starts from the player's room, or a room you name. Slice 18 calls this same `power_on` with the
switch's room. `power_off` is a test tool (doc 13 §13.8: lights off; nothing else exists yet).
"""

from __future__ import annotations

import balance
from mortui.world import lights as lights_mod


class PowerState:
    def __init__(self):
        self.on = False
        self.since: float | None = None          # game time the last wave started (None = no wave: instant)
        self.origin: str | None = None           # room letter the wave started from
        self.hops: dict[str, int] = {}
        self.delays: dict[str, float] = {}       # room -> s after `since` its flicker starts
        self.waves = 0                           # how many power-on waves ran (panel)

    def debug_info(self) -> dict:
        return {"on": self.on, "since": self.since, "origin": self.origin, "waves": self.waves}


def room_level(ps: PowerState, room: str | None, now: float) -> float:
    """The power look of a room's lights and ambient light, 0 (off) .. 1 (on), flickering during the wave."""
    if not ps.on:
        return 0.0
    if ps.since is None or room is None:
        return 1.0
    return lights_mod.flicker_level(now - ps.since - ps.delays.get(room, 0.0))


def wave_done(ps: PowerState, now: float) -> bool:
    if not ps.on or ps.since is None:
        return True
    return now - ps.since >= max(ps.delays.values(), default=0.0) + balance.POWER_ON_ROOM_FLICKER


def _origin(world, room: str | None) -> str | None:
    if room is not None:
        return room
    p = world.player
    if p is not None:
        here = world.visibility.here or world.map.rooms_at(int(p.x), int(p.y))
        if here:
            return sorted(here)[0]
    return None


def power_on(world, room: str | None = None, wave: bool = True) -> None:
    """Turn the power on (look only in slice 12). The lights flicker on from `room` (default: the player's room)
    unless wave=False (instant, e.g. a scenario that starts powered). Turning it on again replays the wave."""
    ps = world.power
    data = world.map.data
    ps.origin = _origin(world, room)
    ps.hops = lights_mod.room_hops(data, ps.origin)
    ps.delays = lights_mod.wave_delays(ps.hops)
    ps.on = True
    ps.since = world.time if wave else None
    if wave:
        ps.waves += 1
    order = sorted(ps.hops, key=lambda r: (ps.hops[r], r))
    world.emit("power", f"power on (look only): lights {'flicker on from ' + data.room_name(ps.origin) if wave else 'on'}"
                        f"{', then ' + ', '.join(data.room_name(r) for r in order[1:]) if wave and len(order) > 1 else ''}",
               what="on", origin=ps.origin, wave=wave, look_only=True)


def power_off(world) -> None:
    """Test tool: the lights go off at once (doc 13 §13.8)."""
    ps = world.power
    ps.on = False
    ps.since = None
    world.emit("power", "power off (test): lights off", what="off", look_only=True)


# ---- commands (doc 13 §13.8) ----------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import STR, Arg, CommandError

    def _room(world, name):
        if name is None:
            return None
        data = world.map.data
        want = name.strip().strip('"').lower()
        hits = [r for r in sorted(data.rooms) if data.room_name(r).lower().startswith(want) or r == want]
        if not hits:
            raise CommandError(f"No room called {name!r}.")
        return hits[0]

    def power_show(ctx):
        world = ctx.require_world()
        ps = world.power
        data = world.map.data
        lines = [f"Power {'on' if ps.on else 'off'} (look only until slice 18)"
                 + (f", last wave from {data.room_name(ps.origin)} at {ps.since:.2f} s" if ps.since is not None else "")
                 + "."]
        if ps.on:
            now = world.time
            lines.append("  rooms: " + ", ".join(f"{data.room_name(r)} {room_level(ps, r, now):.2f}"
                                                 for r in sorted(data.rooms)))
        return lines

    def power(ctx, state, room=None):
        world = ctx.require_world()
        if state == "on":
            power_on(world, _room(world, room))
            ps = world.power
            return (f"Power on (look only): the lights flicker on from {world.map.data.room_name(ps.origin)} over "
                    f"{balance.POWER_ON_FLICKER_TIME:g} s.")
        if room is not None:
            raise CommandError("'power off' takes no room.")
        power_off(world)
        return "Power off (test): lights off."

    def power_flicker(ctx):
        world = ctx.require_world()
        ps = world.power
        power_on(world, ps.origin if ps.on else None)
        return f"Replaying the power-on light wave from {world.map.data.room_name(world.power.origin)}."

    reg.add("power", power_show, help="power state and each room's light level")
    reg.add("power on", lambda ctx, room=None: power(ctx, "on", room),
            args=[Arg("room", STR, optional=True, help="the room the wave starts from (default: yours; slice 18: the switch)")],
            help="power on (slice 12: the lights only): the lights flicker on room by room", example="power on")
    reg.add("power off", lambda ctx: power(ctx, "off"), help="test only: the lights go off (doc 13 §13.8)")
    reg.add("power flicker", power_flicker, help="replay the power-on light wave")
