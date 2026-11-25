"""Light sources and the power look (doc 12 A6, B6, B7; plan §9 #9; slice 12). Pure module: no pygame.

Lights are `light` map objects (mortui/mapdata.py: a kind + one tile, placed in map_editor.py, proposed by
tools/propose_lights.py). Each belongs to the room of its tile through the tile -> rooms table (a floor tile, or
the furniture it stands on), never the raw letter. The renderer (render/lighting.py) reads them:
    pool    soft light around it, part of the room's light image (clipped to its room)
    halo    an additive glow on the light itself, with a steady flicker (candles most)
    dust    motes drifting in its light (power on)

The power look of a room (0 = off, 1 = on) comes from systems/power.py's state: when the power comes on the
lights flicker on room by room, spreading from the switch room through the door graph (`wave_delays`,
`room_level`). Outdoor rooms (balance.LIGHT_OUTDOOR_ROOMS: the Garden's moonlight) ignore the power.

The Alchemy Lab's carved circuits (`circuits`) are geometry too: channels linking its copper columns and its
workbench, baked dark into the floor (render/floors.py) and lit amber with power (render/lighting.py).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import balance
from mortui.world import mapstate as ms


@dataclass
class Light:
    id: int
    kind: str
    tx: int
    ty: int
    room: str | None            # room letter from the tile -> rooms table (None = not in exactly one room)

    # Objects describe themselves (CLAUDE.md): a light never moves, its look depends on the power (renderer).
    state = "fixed"
    state_time = 0.0
    facing = 0.0
    hitbox = 0.0

    @property
    def look(self) -> str:
        return f"light_{self.kind}"

    @property
    def x(self) -> float:
        return self.tx + 0.5

    @property
    def y(self) -> float:
        return self.ty + 0.5

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    def stats(self) -> dict:
        return balance.LIGHT_KINDS.get(self.kind) or balance.LIGHT_KINDS["candle"]

    def debug_info(self) -> dict:
        return {"id": self.id, "kind": self.kind, "tile": f"{self.tx},{self.ty}", "room": self.room or "-",
                "look": self.look}


def light_room(state, tx: int, ty: int) -> str | None:
    """The room of a light's tile from the tile -> rooms table: a floor or furniture tile of exactly one room (walls,
    doorways and the outside: None, like check_map)."""
    if state.kind(tx, ty) not in (ms.FLOOR, ms.TALL, ms.LOW):
        return None
    rooms = state.rooms_at(tx, ty)
    return rooms[0] if len(rooms) == 1 else None


def build(state) -> list[Light]:
    """Every `light` object of the map, sorted by id."""
    out = []
    for obj in sorted(state.data.objects, key=lambda o: o.id):
        if obj.type != "light" or not state.in_bounds(obj.x, obj.y):
            continue
        out.append(Light(obj.id, obj.props.get("kind") or "", obj.x, obj.y, light_room(state, obj.x, obj.y)))
    return out


def lit(li: Light, room_power: float) -> float:
    """How lit a light is, 0..1, for its room's power look: its kind's `off` level with the power off, 1 on."""
    off = li.stats()["off"]
    return off + (1 - off) * room_power


def by_room(lights: list[Light]) -> dict[str, list[Light]]:
    out: dict[str, list[Light]] = {}
    for li in lights:
        if li.room:
            out.setdefault(li.room, []).append(li)
    return out


# ---- flicker (deterministic: a sum of sines, no random) --------------------------------------------------
def _phase(n: int, k: int) -> float:
    """A fixed pseudo-random phase 0..2pi for light n, wave k."""
    h = (n * 2654435761 + k * 40503) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 2246822519) & 0xFFFFFFFF
    h ^= h >> 13
    return (h / 0xFFFFFFFF) * math.tau


def flicker(n: int, now: float, depth: float) -> float:
    """A steady flicker in [1 - depth, 1] for light n at game time `now`."""
    if depth <= 0:
        return 1.0
    w = balance.LIGHT_FLICKER_SPEED
    v = (0.5 * math.sin(w * now + _phase(n, 1)) + 0.3 * math.sin(w * 1.73 * now + _phase(n, 2))
         + 0.2 * math.sin(w * 2.91 * now + _phase(n, 3)))          # -1..1
    return 1.0 - depth * (0.5 + 0.5 * v)


def hashed(n: int, k: int) -> float:
    """A fixed pseudo-random number 0..1 (mote / firefly placement)."""
    return _phase(n, k) / math.tau


# ---- the power-on wave -----------------------------------------------------------------------------------
def room_hops(data, origin: str | None) -> dict[str, int]:
    """Rooms -> doors away from `origin` through the door / gate graph (closed doors too: it's the wiring).
    Rooms the graph can't reach get one more than the farthest."""
    letters = sorted(data.rooms)
    if origin not in data.rooms:
        return {r: 0 for r in letters}
    graph = data.room_graph()
    hops = {origin: 0}
    q = deque([origin])
    while q:
        r = q.popleft()
        for n in sorted(graph.get(r, ())):
            if n not in hops:
                hops[n] = hops[r] + 1
                q.append(n)
    far = max(hops.values()) + 1
    return {r: hops.get(r, far) for r in letters}


def wave_delays(hops: dict[str, int]) -> dict[str, float]:
    """When each room's flicker starts (s after the power came on): the farthest room starts so that it ends
    at POWER_ON_FLICKER_TIME."""
    top = max(hops.values(), default=0)
    spread = max(0.0, balance.POWER_ON_FLICKER_TIME - balance.POWER_ON_ROOM_FLICKER)
    return {r: (spread * h / top if top else 0.0) for r, h in hops.items()}


def flicker_level(t: float) -> float:
    """The power look of a room `t` s after its own flicker started: 0 before, the POWER_ON_FLICKER_STEPS
    blips during POWER_ON_ROOM_FLICKER, 1 after."""
    if t < 0:
        return 0.0
    d = balance.POWER_ON_ROOM_FLICKER
    if d <= 0 or t >= d:
        return 1.0
    f = t / d
    level = 0.0
    for frac, lv in balance.POWER_ON_FLICKER_STEPS:
        if f >= frac:
            level = lv
    return level


def outdoor(data, room: str | None) -> bool:
    return bool(room) and data.room_name(room) in balance.LIGHT_OUTDOOR_ROOMS


# ---- Alchemy Lab circuits ---------------------------------------------------------------------------------
def circuits(state) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Channel segments (tile coordinates of tile centers, axis-aligned) for every room whose FLOOR_MATERIALS
    entry lists `circuits` prop kinds: every pair of those props is linked by an L-shaped channel (the elbow
    on the side with more room tiles), plus short side stubs every CIRCUIT_STUB_EVERY tiles."""
    data = state.data
    segs: list = []
    by_name = {data.room_name(r): r for r in data.rooms}
    for name, spec in sorted(balance.FLOOR_MATERIALS.items()):
        kinds = spec.get("circuits") or []
        room = by_name.get(name)
        if not kinds or room is None:
            continue
        groups = sorted((g for g in state.prop_groups if g.room == room and g.kind in kinds),
                        key=lambda g: g.index)
        pts = [(math.floor(g.center[0]), math.floor(g.center[1])) for g in groups]

        def inside(x: int, y: int) -> bool:
            return state.in_bounds(x, y) and room in state.rooms_at(x, y) and state.kind(x, y) != ms.WALL_KIND

        def run(a, b):
            """Tiles from a to b along one axis (inclusive)."""
            (x0, y0), (x1, y1) = a, b
            n = max(abs(x1 - x0), abs(y1 - y0))
            return [(x0 + (x1 - x0) * i // max(1, n), y0 + (y1 - y0) * i // max(1, n)) for i in range(n + 1)]

        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                a, b = pts[i], pts[j]
                best = None
                for elbow in ((b[0], a[1]), (a[0], b[1])):
                    tiles = run(a, elbow) + run(elbow, b)
                    score = sum(1 for t in tiles if inside(*t))
                    if best is None or score > best[0]:
                        best = (score, elbow)
                elbow = best[1]
                for p, q in ((a, elbow), (elbow, b)):
                    if p == q:
                        continue
                    segs.append(((p[0] + 0.5, p[1] + 0.5), (q[0] + 0.5, q[1] + 0.5)))
                    _stubs(segs, p, q, inside)
    return segs


def _stubs(segs, p, q, inside) -> None:
    every, length = balance.CIRCUIT_STUB_EVERY, balance.CIRCUIT_STUB_LENGTH
    dx = (q[0] > p[0]) - (q[0] < p[0])
    dy = (q[1] > p[1]) - (q[1] < p[1])
    n = max(abs(q[0] - p[0]), abs(q[1] - p[1]))
    side = 1
    for k in range(every, n - every // 2, every):
        x, y = p[0] + dx * k, p[1] + dy * k
        ex, ey = x + (-dy) * side * length, y + dx * side * length
        if all(inside(x + (-dy) * side * s, y + dx * side * s) for s in range(1, length + 1)):
            segs.append(((x + 0.5, y + 0.5), (ex + 0.5, ey + 0.5)))
        side = -side
