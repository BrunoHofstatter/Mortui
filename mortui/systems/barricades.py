"""Barricades (doc 00 §4, doc 02 §4, doc 03 §5). Pure module: no pygame.

Every barricade object of the map becomes a `Barricade` (built by the World from MapState): its plank row,
closet and front tiles, the creatures inside (occupants) and who is hitting which plank. The planks left
per tile live in the map state (world/mapstate.py), the one place every system asks.

Geometry: a barricade has an `out` direction (toward its room) and an `axis` along its plank row. A point is
described by `along` (tiles from the row's first end, 0..width) and `outer` (tiles past the plank row's
ROOM-side edge: > 0 in the room, -1..0 inside the plank row, -3..-1 in the 2-deep closet).

Creatures inside (doc 03 §5):
- A creature needs an opening of `barricade_tiles` tiles (1 or 2) with every plank broken.
- Where it breaks: an opening that is already open is used at once. Otherwise it starts at the tile closest
  to the player and commits to the fastest opening containing that tile (fewest planks left), finishing
  the tile it started before the next one. On a 4-wide barricade 2-tile openings are the two halves, so two
  creatures break side by side; openings another creature inside has chosen are avoided when possible.
- It breaks one plank at a time (`plank_time` s per plank, one creature per tile at a time), standing
  against the plank row. A knockback (the knife) or `ai off` loses the plank in progress.
- When its opening is open it walks out (map state `exit_blocker`: only this barricade's empty plank tiles
  let it through). Its whole circle past the plank row = OUT: it leaves the occupants and moves like every
  creature outside, so it can never come back in (one-way exit).
- Guns can't hit it while its center is behind the plank row (`in_closet`); melee reaches in.
Closet space (doc 04 §3.4): CLOSET_SLOTS_PER_TILE x width slots; a creature takes `barricade_tiles` slots.

Repair (doc 00 §4, doc 02 §4): hold E within INTERACT_RADIUS of a damaged barricade's plank row (the nearest
one) to lock onto it. After BARRICADE_REPAIR_WINDUP one plank comes back every BARRICADE_REPAIR_INTERVAL
(the most broken tile first, then the one closest to the player) for BARRICADE_REPAIR_COINS coins. The player
can move and shoot. Leaving range or letting go stops it (the planks already back stay). It is blocked while
any creature is inside that barricade (also one that spawns in mid-repair); once the closet is empty again
and E is still held, the wind-up starts over. Fully repaired = done.

Plain functions (input, commands, scenarios and the round director of slice 7 call these):
    build(world)                       the barricades of the map
    spawn_in_closet(world, key, bid)   a creature inside (slots checked)
    set_planks(world, bid, values)     planks per tile (`planks` command)
    break_plank(world, b, slot, by)    one plank falls (creatures call it)
    attach / detach / exit_creature    occupants
    update_repair(world, p, held)      the hold-E repair, every game step (systems/interact.py decides
                                       whether E is on this barricade; it also owns the prompt)
"""

from __future__ import annotations

import math

import balance
from mortui.mapdata import BARRICADE_FACING
from mortui.world import physics

_OUT = {"down": (0, 1), "up": (0, -1), "left": (-1, 0), "right": (1, 0)}


class Barricade:
    def __init__(self, obj, room: str | None, parts: tuple[list, list, list]):
        self.id = obj.id
        self.obj = obj
        self.room = room                           # room letter (its front tiles' room)
        self.tiles, self.closet, self.front = parts    # plank tiles in order along the row
        self.width = len(self.tiles)
        self.facing = BARRICADE_FACING[obj.rot % 4]
        self.out = _OUT[self.facing]
        self.axis = (abs(self.out[1]), abs(self.out[0]))
        x0, y0 = self.tiles[0]
        self.origin = (x0 + (1 if self.out[0] > 0 else 0), y0 + (1 if self.out[1] > 0 else 0))
        self.occupants: list[int] = []             # creature ids inside, in the order they came in
        self.breaking: dict[int, tuple[int, float, float]] = {}   # slot -> (creature id, start, plank_time)
        self.broken = self.repaired = self.exits = 0   # stats for the inspector

    # ---- geometry --------------------------------------------------------------------------------
    def along(self, x: float, y: float) -> float:
        return (x - self.origin[0]) * self.axis[0] + (y - self.origin[1]) * self.axis[1]

    def outer(self, x: float, y: float) -> float:
        return (x - self.origin[0]) * self.out[0] + (y - self.origin[1]) * self.out[1]

    def point(self, along: float, outer: float) -> tuple[float, float]:
        return (self.origin[0] + self.axis[0] * along + self.out[0] * outer,
                self.origin[1] + self.axis[1] * along + self.out[1] * outer)

    def row_distance(self, x: float, y: float) -> float:
        """Distance from a point to the plank row's rectangle (0 inside it)."""
        a, o = self.along(x, y), self.outer(x, y)
        da = max(0.0, -a, a - self.width)
        do = max(0.0, -1.0 - o, o)
        return math.hypot(da, do)

    @property
    def center(self) -> tuple[float, float]:
        return self.point(self.width / 2, -0.5)

    # ---- planks ----------------------------------------------------------------------------------
    def planks(self, state) -> list[int]:
        return [state.planks_at(tx, ty) or 0 for tx, ty in self.tiles]

    def planks_left(self, state) -> int:
        return sum(self.planks(state))

    def full(self) -> int:
        return self.width * balance.BARRICADE_PLANKS_PER_TILE

    def damaged(self, state) -> bool:
        return self.planks_left(state) < self.full()

    def slots(self) -> int:
        return self.width * balance.CLOSET_SLOTS_PER_TILE

    def debug_info(self, world) -> dict:
        state = world.map
        planks = self.planks(state)
        used = slots_used(world, self)
        now = world.time
        hitting = ", ".join(f"tile {s + 1} by #{cid} {min(1.0, (now - t0) / d) * 100:.0f}%"
                            for s, (cid, t0, d) in sorted(self.breaking.items())) or "-"
        r = world.repair
        lock = "-"
        if r.bid == self.id:
            lock = f"{r.state} {r.progress(now) * 100:.0f}%"
        return {"barricade": f"{self.width} wide, facing {self.facing}, room {state.data.room_name(self.room)}",
                "planks per tile": " ".join(str(n) for n in planks) + f"  ({sum(planks)}/{self.full()})",
                "closet slots": f"{used}/{self.slots()} used",
                "occupants": ", ".join(f"#{cid}" for cid in self.occupants) or "-",
                "breaking": hitting,
                "repair lock": lock,
                "round queue": _round_queue(world, self.id),
                "totals": f"{self.broken} broken, {self.repaired} repaired, {self.exits} out"}


def _round_queue(world, bid: int) -> str:
    """The round director's creatures waiting for this closet (slice 7)."""
    d = getattr(world, "rounds", None)
    q = d.queues.get(bid) if d is not None else None
    if not q:
        return "-"
    why = f" (next: {q[0].why})" if q[0].why else ""
    return f"{len(q)}: " + ", ".join(e.label for e in list(q)[:4]) + (" ..." if len(q) > 4 else "") + why


def build(world) -> dict[int, Barricade]:
    state = world.map
    out = {}
    for bid in sorted(state.barricades):
        obj = state.barricades[bid]
        out[bid] = Barricade(obj, state.data.object_room(obj), state.parts[bid])
    return out


def _emit(world, b: Barricade, what: str, text: str, **data) -> None:
    world.emit("barricade", f"barricade #{b.id} {text}", what=what, barricade=b.id, **data)


# ==================================================================================================
# Choosing where to break (pure: plain lists, tested without a world)
# ==================================================================================================
def windows(width: int, need: int) -> list[tuple[int, ...]]:
    """The openings a creature needing `need` tiles can use. A row that splits into whole halves (4 wide,
    2-tile creatures) only offers those halves, so two creatures break side by side."""
    need = max(1, min(need, width))
    if need > 1 and width % need == 0 and width >= 2 * need:
        starts = range(0, width - need + 1, need)
    else:
        starts = range(0, width - need + 1)
    return [tuple(range(s, s + need)) for s in starts]


def choose_window(planks: list[int], need: int, player_along: float, taken=(), me: float | None = None,
                  rivals=()) -> tuple[int, ...]:
    """Doc 03 §5 smart plank targeting. `planks` = planks left per tile, `player_along` = where the player is
    along the row (tiles), `taken` = tiles of openings other creatures inside already chose.
    1. An opening already open: the one closest to the player.
    2. Else the tile closest to the player (that still has planks), then the opening containing it with the
       fewest planks left (ties: closer to the player, then the first).
    Openings overlapping `taken` are used only if there is no other. `me` / `rivals`: where this creature and
    the other creatures inside that haven't chosen yet stand (along the row). An opening a rival stands
    closer to is left to it, so two creatures never have to squeeze past each other in a 2-deep closet."""
    taken = set(taken)
    pick = _choose(planks, need, player_along, taken)
    if me is not None:
        for _ in range(len(planks)):
            mid = pick[0] + len(pick) / 2
            if not any(abs(r - mid) < abs(me - mid) for r in rivals) or taken >= set(pick):
                break
            nxt = _choose(planks, need, player_along, taken | set(pick))
            if set(nxt) & set(pick) or nxt == pick:
                break
            taken |= set(pick)
            pick = nxt
    return pick


def _choose(planks: list[int], need: int, player_along: float, taken) -> tuple[int, ...]:
    cands = windows(len(planks), need)
    free = [w for w in cands if not set(w) & set(taken)] or cands

    def mid(w):
        return abs(w[0] + len(w) / 2 - player_along)

    open_ = [w for w in free if sum(planks[i] for i in w) == 0]
    if open_:
        return min(open_, key=lambda w: (mid(w), w[0]))
    tiles = sorted({i for w in free for i in w if planks[i] > 0}, key=lambda i: (abs(i + 0.5 - player_along), i))
    first = tiles[0]
    return min((w for w in free if first in w), key=lambda w: (sum(planks[i] for i in w), mid(w), w[0]))


def next_slot(planks: list[int], window: tuple[int, ...], player_along: float, busy=()) -> int | None:
    """Which tile of the opening to hit next: one already started first, then the closest to the player.
    Tiles another creature is hitting (`busy`) are skipped. None: nothing left to hit (or all busy)."""
    full = balance.BARRICADE_PLANKS_PER_TILE
    cands = [i for i in window if planks[i] > 0 and i not in busy]
    if not cands:
        return None
    return min(cands, key=lambda i: (planks[i] >= full, abs(i + 0.5 - player_along), i))


def repair_slot(planks: list[int], player_along: float) -> int | None:
    """Which tile gets the next repaired plank: the most broken first, then the closest to the player."""
    full = balance.BARRICADE_PLANKS_PER_TILE
    cands = [i for i, n in enumerate(planks) if n < full]
    if not cands:
        return None
    return min(cands, key=lambda i: (planks[i], abs(i + 0.5 - player_along), i))


def need_of(key: str) -> int:
    return int(balance.ENEMIES[key]["barricade_tiles"])


# ==================================================================================================
# Occupants and closet space
# ==================================================================================================
def _creature(world, cid: int):
    return next((c for c in world.creatures if c.id == cid), None)


def slots_used(world, b: Barricade) -> int:
    used = 0
    for cid in b.occupants:
        c = _creature(world, cid)
        if c is not None:
            used += need_of(c.key)
    return used


def free_slots(world, b: Barricade) -> int:
    return b.slots() - slots_used(world, b)


def occupied(world, b: Barricade) -> bool:
    return bool(b.occupants)


def attach(world, b: Barricade, c) -> None:
    """The creature is inside this barricade from now on (it spawned there)."""
    c.barricade = b.id
    c.window = None
    c.in_closet = True
    if c.id not in b.occupants:
        b.occupants.append(c.id)


def detach(world, c) -> None:
    """The creature leaves the occupants (it got out, or died inside). Any plank it was hitting is free."""
    b = world.barricades.get(c.barricade) if c.barricade is not None else None
    if b is not None:
        if c.id in b.occupants:
            b.occupants.remove(c.id)
        for slot in [s for s, v in b.breaking.items() if v[0] == c.id]:
            del b.breaking[slot]
    c.barricade = None
    c.window = None
    c.break_slot = None
    c.break_start = None
    c.in_closet = False


def exit_creature(world, b: Barricade, c) -> None:
    """Its whole circle is past the plank row: out for good."""
    detach(world, c)
    b.exits += 1
    _emit(world, b, "exit", f"{c.name} is out (it can't go back in)", target=c.id, key=c.key, x=c.x, y=c.y)


def spawn_point(world, b: Barricade, key: str) -> tuple[float, float]:
    """Where a new creature stands inside: the middle of the closet's depth, at the first free slots along
    the row (by the slot space the occupants already use). If creatures inside already chose their openings, it
    appears in front of the opening IT will go for (slice 22 fix: a 2-tile creature spawned where the first one was
    heading, and the two could never pass each other in the 2-deep closet)."""
    used = slots_used(world, b)
    need = need_of(key)
    taken = set()
    for cid in b.occupants:
        o = _creature(world, cid)
        if o is not None and o.window is not None:
            taken.update(o.window)
    if taken:
        p = world.player
        planks = b.planks(world.map)
        player_along = b.along(p.x, p.y) if p is not None else b.width / 2
        window = choose_window(planks, need, player_along, taken)
        if not set(window) & taken:
            return b.point(window[0] + len(window) / 2, -2.0)
    per_tile = balance.CLOSET_SLOTS_PER_TILE
    start = min(used, max(0, b.slots() - need)) / per_tile
    along = start + need / per_tile / 2
    return b.point(min(along, b.width - 0.5), -2.0)


def spawn_in_closet(world, key: str, bid: int, origin: str = "dev", tier: tuple[float, float] | None = None,
                    shield: bool = False, max_ammo: bool = False):
    """A creature inside barricade `bid` (`tier` = the round's hidden (hp, dmg) scaling). Raises ValueError
    (unknown barricade, closet full)."""
    from mortui.creatures import registry
    b = world.barricades.get(bid)
    if b is None:
        raise ValueError(f"no barricade #{bid}")
    if key not in balance.ENEMIES:
        raise ValueError(f"unknown creature {key!r}")
    need = need_of(key)
    if free_slots(world, b) < need:
        raise ValueError(f"closet #{bid} is full ({slots_used(world, b)}/{b.slots()} slots, a {key} needs {need})")
    x, y = spawn_point(world, b, key)
    r = balance.ENEMIES[key]["hitbox"] / 2
    spot = physics.nearest_free(world.map.exit_blocker(bid), x, y, r, 2) or (x, y)
    return registry.spawn(world, key, spot[0], spot[1], origin=origin, barricade=bid, tier=tier, shield=shield,
                          max_ammo=max_ammo)


def front_point(b: Barricade, key: str) -> tuple[float, float]:
    """In the room just in front of the plank row (its middle)."""
    r = balance.ENEMIES[key]["hitbox"] / 2 if key in balance.ENEMIES else 0.5
    return b.point(b.width / 2, r + balance.BARRICADE_EXIT_STEP)


# ==================================================================================================
# Planks
# ==================================================================================================
def break_plank(world, b: Barricade, slot: int, by) -> bool:
    """One plank of tile `slot` falls (a creature inside broke it)."""
    tx, ty = b.tiles[slot]
    n = world.map.planks_at(tx, ty) or 0
    if n <= 0:
        return False
    world.map.set_planks(tx, ty, n - 1)
    b.broken += 1
    left = b.planks_left(world.map)
    _emit(world, b, "plank_break", f"tile {slot + 1}: plank broken by {by.name} ({n - 1} left on the tile, "
                                   f"{left}/{b.full()} in all)", slot=slot, plank=n - 1, left=n - 1, target=by.id,
          key=by.key, x=tx + 0.5, y=ty + 0.5, out=b.out)
    return True


def set_planks(world, bid: int, values: list[int], source: str = "dev") -> list[int]:
    """Planks per tile (one value for every tile, or one per tile). Returns the new list."""
    b = world.barricades.get(bid)
    if b is None:
        raise ValueError(f"no barricade #{bid}")
    if len(values) == 1:
        values = values * b.width
    if len(values) != b.width:
        raise ValueError(f"#{bid} is {b.width} wide: give 1 or {b.width} values")
    full = balance.BARRICADE_PLANKS_PER_TILE
    for v in values:
        if not 0 <= v <= full:
            raise ValueError(f"planks per tile must be 0 to {full}")
    for (tx, ty), v in zip(b.tiles, values):
        world.map.set_planks(tx, ty, v)
    b.breaking.clear()
    now = b.planks(world.map)
    _emit(world, b, "set", f"planks set to {' '.join(map(str, now))} by {source}", planks=now)
    return now


# ==================================================================================================
# The creature side (called by creatures/base.py for a creature with `barricade` set)
# ==================================================================================================
def plan(world, b: Barricade, c) -> tuple[str, tuple[float, float] | None]:
    """What a creature inside does this step: ("exit", point) walks out, ("break", point) walks to its
    place at the planks (or stands there and hits them). Commits to its opening (c.window)."""
    state = world.map
    planks = b.planks(state)
    need = need_of(c.key)
    p = world.player
    player_along = b.along(p.x, p.y) if p is not None else b.width / 2
    window = c.window
    wins = windows(b.width, need)
    stale = window is None or window not in wins
    if stale or (sum(planks[i] for i in window) > 0 and any(sum(planks[i] for i in w) == 0 for w in wins)):
        taken, rivals = set(), []                  # openings the other creatures inside chose / who hasn't yet
        for cid in b.occupants:
            o = _creature(world, cid) if cid != c.id else None
            if o is not None and o.window is not None:
                taken.update(o.window)
            elif o is not None:
                rivals.append(b.along(o.x, o.y))
        window = choose_window(planks, need, player_along, taken, b.along(c.x, c.y), rivals)
        if window != c.window:
            stop_hitting(b, c)
            c.window = window
            _emit(world, b, "target", f"{c.name} goes for tile(s) {', '.join(str(i + 1) for i in window)}",
                  target=c.id, window=window)
    mid = window[0] + len(window) / 2
    if sum(planks[i] for i in window) == 0:
        return "exit", b.point(mid, c.hitbox + balance.BARRICADE_EXIT_STEP)
    return "break", b.point(mid, -1.0 - c.hitbox - balance.BARRICADE_STAND_GAP)


def at_planks(b: Barricade, c) -> bool:
    """Close enough to the plank row to hit it, and lined up with its opening."""
    if c.window is None:
        return False
    gap = -1.0 - (b.outer(c.x, c.y) + c.hitbox)
    mid = c.window[0] + len(c.window) / 2
    return gap <= balance.BARRICADE_BREAK_REACH and abs(b.along(c.x, c.y) - mid) <= balance.BARRICADE_BREAK_ALIGN


def hit_planks(world, b: Barricade, c, now: float) -> bool:
    """Standing at the planks: start or keep hitting one. A plank falls every plank_time s (anchored, so the
    timing doesn't depend on the frame rate). Returns True while it is hitting a plank."""
    state = world.map
    planks = b.planks(state)
    p = world.player
    player_along = b.along(p.x, p.y) if p is not None else b.width / 2
    plank_time = c.stats["plank_time"]
    while True:
        if c.break_slot is None or planks[c.break_slot] <= 0 or c.break_slot not in c.window:
            busy = {s for s, v in b.breaking.items() if v[0] != c.id}
            if c.break_slot is not None and b.breaking.get(c.break_slot, (None,))[0] == c.id:
                del b.breaking[c.break_slot]
            slot = next_slot(planks, c.window, player_along, busy)
            if slot is None:
                c.break_slot = c.break_start = None
                return False
            start = c.break_start if c.break_start is not None else now
            c.break_slot, c.break_start = slot, start
            b.breaking[slot] = (c.id, start, plank_time)
        if now < c.break_start + plank_time - balance.TIME_EPSILON:
            return True
        done = c.break_start + plank_time
        break_plank(world, b, c.break_slot, c)
        c.planks_broken += 1
        planks = b.planks(state)
        del b.breaking[c.break_slot]
        if planks[c.break_slot] > 0:
            c.break_start = done
            b.breaking[c.break_slot] = (c.id, done, plank_time)
        else:
            c.break_slot = None
            c.break_start = done if any(planks[i] > 0 for i in c.window) else None
            if c.break_start is None:
                return False


def stop_hitting(b: Barricade | None, c) -> None:
    """Lose the plank in progress (pushed away, ai off, the opening is open)."""
    if b is not None and c.break_slot is not None and b.breaking.get(c.break_slot, (None,))[0] == c.id:
        del b.breaking[c.break_slot]
    c.break_slot = None
    c.break_start = None


# ==================================================================================================
# Repair (the player side)
# ==================================================================================================
class RepairState:
    """The player's hold-E repair: lock, state and timers. `state`: idle · windup · repairing · blocked."""

    def __init__(self):
        self.bid: int | None = None
        self.state = "idle"
        self.since = 0.0                   # when the current wind-up started
        self.next = 0.0                    # when the next plank comes back
        self.held_before = False           # E held last step (press = not held before)
        self.planks = 0                    # planks repaired since the lock
        self.coins = 0.0
        self.windup = balance.BARRICADE_REPAIR_WINDUP      # this lock's timings (Barricadman: shorter, slice 20),
        self.interval = balance.BARRICADE_REPAIR_INTERVAL  # read from systems/perks.py every step

    def progress(self, now: float) -> float:
        """0..1 of the wind-up, or of the current plank once repairing."""
        if self.state == "windup":
            return min(1.0, max(0.0, (now - self.since) / self.windup)) if self.windup > 0 else 1.0
        if self.state == "repairing":
            return min(1.0, max(0.0, 1 - (self.next - now) / self.interval)) if self.interval > 0 else 1.0
        return 0.0

    def debug_info(self, now: float) -> str:
        if self.bid is None:
            return "-"
        return f"#{self.bid} {self.state} {self.progress(now) * 100:.0f}% · {self.planks} planks, +{self.coins:g}"


def in_range(b: Barricade, p) -> bool:
    return b.row_distance(p.x, p.y) <= balance.INTERACT_RADIUS


def nearest_damaged(world, p) -> Barricade | None:
    """The closest damaged barricade within INTERACT_RADIUS of the player (ties by id)."""
    best = None
    for b in world.barricades.values():
        d = b.row_distance(p.x, p.y)
        if d <= balance.INTERACT_RADIUS and b.damaged(world.map) and (best is None or (d, b.id) < best[:2]):
            best = (d, b.id, b)
    return best[2] if best else None


def refuse(world, key: str) -> None:
    from mortui.systems import interact          # the prompt's refusal lives with the E key
    interact.refuse(world, key)


def stop_repair(world, why: str = "stopped") -> bool:
    """Cancel an active repair (e.g. Heaven's TP teleporting out of range)."""
    r = world.repair
    if r.bid is None:
        return False
    _stop(world, r, why)
    return True


def _stop(world, r: RepairState, why: str) -> None:
    b = world.barricades.get(r.bid)
    if b is not None:
        _emit(world, b, "repair_stop", f"repair stopped: {why} ({r.planks} plank(s), +{r.coins:g} coins)",
              reason=why, planks=r.planks)
    r.bid, r.state, r.planks, r.coins = None, "idle", 0, 0.0


def update_repair(world, p, held: bool) -> None:
    """Every game step: E held or not (the input, `use on`, automation). See the module doc. The wind-up and the
    plank interval come from systems/perks.py (Barricadman), read live."""
    from mortui.systems import perks
    r = world.repair
    now = world.time
    if p is not None:
        r.windup, r.interval = perks.repair_windup(p), perks.repair_interval(p)
    pressed = held and not r.held_before
    r.held_before = held
    if p is None or p.dead:
        if r.bid is not None:
            _stop(world, r, "player dead")
        return
    if not held:
        if r.bid is not None:
            _stop(world, r, "E released")
        return
    if r.bid is None:
        b = nearest_damaged(world, p)
        if b is None:
            return
        if occupied(world, b):
            if pressed:
                refuse(world, "cant_repair")
            return
        r.bid, r.state, r.since, r.planks, r.coins = b.id, "windup", now, 0, 0.0
        _emit(world, b, "repair_start", f"repair locked on, wind-up {r.windup:g} s, {r.interval:g} s per plank")
        return
    b = world.barricades.get(r.bid)
    if b is None:
        r.bid, r.state = None, "idle"
        return
    if not in_range(b, p):
        _stop(world, r, "out of range")
        return
    if not b.damaged(world.map):
        _emit(world, b, "repair_done", f"fully repaired ({r.planks} plank(s), +{r.coins:g} coins)")
        r.bid, r.state, r.planks, r.coins = None, "idle", 0, 0.0
        return
    if occupied(world, b):
        if r.state != "blocked":
            r.state = "blocked"
            _emit(world, b, "repair_blocked", f"repair blocked: a creature is inside "
                                              f"({', '.join(f'#{i}' for i in b.occupants)})")
            refuse(world, "cant_repair")
        return
    if r.state == "blocked":
        r.state, r.since = "windup", now
        _emit(world, b, "repair_start", "closet empty again: wind-up starts over")
        return
    if r.state == "windup":
        if now < r.since + r.windup - balance.TIME_EPSILON:
            return
        r.state = "repairing"
        r.next = r.since + r.windup + r.interval
    while r.state == "repairing" and now >= r.next - balance.TIME_EPSILON:
        repair_one(world, b, p, r)
        r.next += r.interval
        if not b.damaged(world.map):
            _emit(world, b, "repair_done", f"fully repaired ({r.planks} plank(s), +{r.coins:g} coins)")
            r.bid, r.state, r.planks, r.coins = None, "idle", 0, 0.0
            return


def repair_one(world, b: Barricade, p, r: RepairState | None = None) -> bool:
    """One plank comes back (the most broken tile first) and pays BARRICADE_REPAIR_COINS (Barricadman: x
    BARRICADMAN_COIN_MULT)."""
    from mortui.systems import economy, perks
    state = world.map
    planks = b.planks(state)
    slot = repair_slot(planks, b.along(p.x, p.y) if p is not None else b.width / 2)
    if slot is None:
        return False
    tx, ty = b.tiles[slot]
    state.set_planks(tx, ty, planks[slot] + 1)
    b.repaired += 1
    coins = perks.repair_coins(p) if p is not None else balance.BARRICADE_REPAIR_COINS
    economy.add(world, coins, "repair", f"barricade #{b.id}")
    if r is not None:
        r.planks += 1
        r.coins += coins
    _emit(world, b, "repair_plank", f"tile {slot + 1}: plank repaired (+{coins:g} coins, "
                                    f"{b.planks_left(state)}/{b.full()})", slot=slot, plank=planks[slot],
          coins=coins, x=tx + 0.5, y=ty + 0.5, out=b.out)
    return True


# ==================================================================================================
# Commands (doc 13 §13.3)
# ==================================================================================================
def resolve(world, which: str) -> list[Barricade]:
    """`#id`, a room name (or a unique start of one) or `all` -> barricades. Raises ValueError."""
    from mortui.systems import player as player_sys
    w = which.strip()
    if w.lower() == "all":
        return list(world.barricades.values())
    if w.startswith("#") or w.isdigit():
        try:
            bid = int(w.lstrip("#"))
        except ValueError:
            raise ValueError(f"bad barricade id {w!r}: expected #<number>") from None
        if bid not in world.barricades:
            raise ValueError(f"no barricade #{bid} ('barricades' lists them, the 'objects' overlay shows them)")
        return [world.barricades[bid]]
    data = world.map.data
    names = {data.room_name(k): k for k in data.rooms}
    name = player_sys._match_room(list(names), w)
    return [b for b in world.barricades.values() if b.room == names[name]]


def parse_values(text: str) -> list[int]:
    """`break` -> [0], `full` -> [PLANKS_PER_TILE], `1` -> [1], `2,0,1` -> per tile. Raises ValueError."""
    t = text.strip().lower()
    full = balance.BARRICADE_PLANKS_PER_TILE
    if t == "break":
        return [0]
    if t == "full":
        return [full]
    try:
        values = [int(v) for v in t.split(",")]
    except ValueError:
        raise ValueError(f"expected break, full, 0..{full}, or one value per tile like 2,0,1") from None
    if any(not 0 <= v <= full for v in values):
        raise ValueError(f"planks per tile must be 0 to {full}")
    return values


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, ONOFF, Arg, CommandError

    def values_ok(v):
        try:
            parse_values(v)
        except ValueError as e:
            return str(e)
        return None

    def planks(ctx, which, value):
        world = ctx.require_world()
        try:
            targets = resolve(world, which)
            values = parse_values(value)
            out = []
            for b in targets:
                now = set_planks(world, b.id, values if len(values) in (1, b.width) else values[:1])
                out.append(f"#{b.id}: {' '.join(map(str, now))}")
        except ValueError as e:
            raise CommandError(f"{e}.") from None
        if not out:
            raise CommandError("No barricade there.")
        return f"Planks per tile set on {len(out)} barricade(s): " + " · ".join(out[:8]) + (" ..." if len(out) > 8 else "")

    def list_(ctx, which=None):
        world = ctx.require_world()
        try:
            targets = resolve(world, which or "all")
        except ValueError as e:
            raise CommandError(f"{e}.") from None
        state = world.map
        lines = [f"{len(targets)} barricade(s) (planks per tile · slots · occupants):"]
        for b in targets:
            planks_ = b.planks(state)
            lock = " · REPAIRING" if world.repair.bid == b.id else ""
            lines.append(f"  #{b.id} {state.data.room_name(b.room)}, {b.width} wide: {' '.join(map(str, planks_))} "
                         f"({sum(planks_)}/{b.full()}) · {slots_used(world, b)}/{b.slots()} · "
                         f"{', '.join(f'#{i}' for i in b.occupants) or '-'}{lock}")
        return lines

    def use(ctx, state=None):
        world = ctx.require_world()
        p = world.player
        if state is None:
            return f"E is {'held (use on)' if p.forced_use else 'up'}: {interact_line(world)}"
        p.forced_use = True if state == "on" else None
        return ("Holding E until 'use off' (hold-E repair locks on the nearest damaged barricade in range)."
                if state == "on" else "E released: the keyboard drives it again.")

    def interact_line(world):
        from mortui.systems import interact
        return interact.describe(world, world.player)

    reg.add("planks", planks, args=[Arg("which", "str", help="#id, a room name or all"),
                                    Arg("value", "str", check=values_ok,
                                        help=f"break, full, 0..{balance.BARRICADE_PLANKS_PER_TILE} per tile, "
                                             "or one value per tile (2,0,1)")],
            help="set barricade planks (per tile)", example="planks #15 break")
    reg.add("barricades", list_, args=[Arg("which", "str", optional=True, help="#id, a room name or all")],
            help="list barricades: planks per tile, closet slots, occupants, repair lock", example="barricades music")
    reg.add("use", use, args=[Arg("state", ONOFF, optional=True)],
            help="test tool: hold E (hold-E repair) until 'use off'", example="use on")
