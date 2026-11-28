"""Bob the Builder? perk & temporary plank wall (doc 09 §3.13, doc 04 §3.1, doc 12 B5, C3, plan §2.7 & §9 #5).
Pure module: no pygame.

Press B (when you own `bob_the_builder` and the 45 s cooldown is ready) to build a temporary 9 x 1 tile plank wall
centered 2 tiles in front of you, crosswise to your aim (snapped horizontal or vertical):
- Scans outward from the center on both sides and stops at the first hard blocker (walls, obstacles O / +, closed
  doors / gates, outside, barricade plank rows, closets, perk / armor stations, Upgrade / Specialis / Rota machines,
  lucky chests, active power switch). Open doors (`DOOR_OPEN`) are allowed.
- Tiles overlapping the player or any living creature are left as gaps (the scan continues past them).
- 2 planks per tile (`BOB_PLANKS_PER_TILE`). Solid against the player, ground creatures, Bats, shots both ways,
  explosions and melee. Flow fields treat intact wall tiles as walkable with `BOB_WALL_PATH_COST` (20 extra tiles),
  while `world.flow_plain` keeps plain walking distance for barricade spawn eligibility.
- Creatures whose flow path crosses the wall (or a 1-tile gap narrower than their `barricade_tiles`) walk up to
  either side and break planks using their `plank_time`: 1-tile creatures break 1 tile (2 planks), 2-tile creatures
  break 2 tiles (4 planks). Bosses smash the wall in one hit.
- No coins, not repairable. Lasts `BOB_WALL_TIME` (20 s), then crumbles. Cooldown `BOB_COOLDOWN` (45 s) starts
  when built (`cooldowns reset` clears it).

Plain functions: snap_line, plan_placement, preview, use, update, crumble, boss_smash, creature_step, stop_hitting,
register_commands.
"""

from __future__ import annotations

import math

import balance
from mortui.systems import barricades as bar
from mortui.world import flowfield
from mortui.world import mapstate as ms
from mortui.world import physics


# ==================================================================================================
# Pure placement geometry (tested on hand-made grids without a World)
# ==================================================================================================
def snap_line(px: float, py: float, facing: float, length: int | None = None,
              distance: float | None = None) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    """Center tile, wall axis (along the wall) and aim-snapped normal for a Bob wall.
    Aiming mostly East/West -> vertical wall (axis (0, 1)); mostly North/South -> horizontal wall (axis (1, 0))."""
    dist = balance.BOB_WALL_DISTANCE if distance is None else distance
    ax, ay = math.cos(facing), math.sin(facing)
    if abs(ax) >= abs(ay):
        axis = (0, 1)
        normal = (1 if ax >= 0 else -1, 0)
    else:
        axis = (1, 0)
        normal = (0, 1 if ay >= 0 else -1)
    cx = math.floor(px + ax * dist)
    cy = math.floor(py + ay * dist)
    return (cx, cy), axis, normal


def circle_hits_tile(x: float, y: float, r: float, tx: int, ty: int, slack: float = 1e-6) -> bool:
    """Does circle (x, y, r) overlap tile [tx, tx+1] x [ty, ty+1]? Matches physics.overlaps."""
    cx = min(max(x, tx), tx + 1)
    cy = min(max(y, ty), ty + 1)
    return (x - cx) ** 2 + (y - cy) ** 2 < (r - slack) ** 2


def plan_placement(hard_blocked, gap_at, px: float, py: float, facing: float, length: int | None = None,
                   distance: float | None = None) -> dict:
    """Plan every tile of a Bob wall from the center outward.
    - `hard_blocked(tx, ty)`: walls, obstacles, closed doors, closets, planks, stations, machines, chests -> STOP.
    - `gap_at(tx, ty)`: player or living creature overlaps the tile -> GAP (skip tile, keep scanning outward).
    Returns {"tiles", "built", "gaps", "stops", "axis", "normal", "center"} with `tiles` ordered along `axis`."""
    n = int(balance.BOB_WALL_LENGTH if length is None else length)
    center, axis, normal = snap_line(px, py, facing, n, distance)
    cx, cy = center
    if hard_blocked(cx, cy):
        return {"tiles": [], "built": [], "gaps": [], "stops": [center],
                "axis": axis, "normal": normal, "center": center}
    half_lo = n // 2
    half_hi = n - 1 - half_lo
    stops: list[tuple[int, int]] = []
    neg: list[tuple[tuple[int, int], bool]] = []
    for k in range(1, half_lo + 1):
        t = (cx - axis[0] * k, cy - axis[1] * k)
        if hard_blocked(t[0], t[1]):
            stops.append(t)
            break
        neg.append((t, bool(gap_at(t[0], t[1]))))
    neg.reverse()
    pos: list[tuple[tuple[int, int], bool]] = []
    for k in range(1, half_hi + 1):
        t = (cx + axis[0] * k, cy + axis[1] * k)
        if hard_blocked(t[0], t[1]):
            stops.append(t)
            break
        pos.append((t, bool(gap_at(t[0], t[1]))))
    ordered = neg + [(center, bool(gap_at(cx, cy)))] + pos
    tiles = [t for t, _g in ordered]
    built = [t for t, g in ordered if not g]
    gaps = [t for t, g in ordered if g]
    return {"tiles": tiles, "built": built, "gaps": gaps, "stops": stops,
            "axis": axis, "normal": normal, "center": center}


# ==================================================================================================
# World blockers & active wall state
# ==================================================================================================
def forbidden_object_tiles(world) -> set[tuple[int, int]]:
    """Tiles covered by perk / armor stations, machines, lucky chests and the active power switch (doc 09 §3.13)."""
    from mortui.systems import power
    out: set[tuple[int, int]] = set()
    groups = (world.perk_stations, world.armor_stations, world.upgrade_machines,
              world.specialis_machines, world.rota_machines, world.chests)
    for group in groups:
        for obj in group.values():
            out.update(obj.tiles())
    sw = power.switch_obj(world)
    if sw is not None:
        out.update(sw.tiles())
    return out


class BobWall:
    """One active temporary Bob wall on the map."""

    def __init__(self, wid: int, plan: dict, now: float):
        self.id = wid
        self.tiles: list[tuple[int, int]] = list(plan["tiles"])
        self.tile_index: dict[tuple[int, int], int] = {t: i for i, t in enumerate(self.tiles)}
        self.axis: tuple[int, int] = plan["axis"]
        self.normal: tuple[int, int] = plan["normal"]
        self.perp: tuple[int, int] = (abs(self.axis[1]), abs(self.axis[0]))
        self.origin: tuple[int, int] = self.tiles[0]
        self.width = len(self.tiles)
        built_set = set(plan["built"])
        self.built_slots: list[bool] = [t in built_set for t in self.tiles]
        per = int(balance.BOB_PLANKS_PER_TILE)
        self.planks: list[int] = [per if ok else 0 for ok in self.built_slots]
        self.born = now
        self.expires_at = now + balance.BOB_WALL_TIME
        self.breaking: dict[int, tuple[int, float, float]] = {}   # slot -> (creature id, start, plank_time)
        self.broken = 0
        self.state = "active"
        self.state_time = 0.0

    # ---- standard object interface ---------------------------------------------------------------
    @property
    def look(self) -> str:
        return "bob_wall"

    @property
    def facing(self) -> float:
        return math.atan2(self.normal[1], self.normal[0])

    @property
    def position(self) -> tuple[float, float]:
        return self.point(self.width / 2, 0.5)

    @property
    def hitbox(self) -> float:
        return self.width / 2

    # ---- geometry --------------------------------------------------------------------------------
    def along(self, x: float, y: float) -> float:
        return (x - self.origin[0]) * self.axis[0] + (y - self.origin[1]) * self.axis[1]

    def across(self, x: float, y: float) -> float:
        return (x - self.origin[0]) * self.perp[0] + (y - self.origin[1]) * self.perp[1]

    def point(self, along: float, across: float) -> tuple[float, float]:
        return (self.origin[0] + self.axis[0] * along + self.perp[0] * across,
                self.origin[1] + self.axis[1] * along + self.perp[1] * across)

    def side_of(self, x: float, y: float) -> int:
        """-1 on the negative-perp side, +1 on the positive-perp side."""
        return -1 if self.across(x, y) < 0.5 else 1

    def slot_of(self, tx: int, ty: int) -> int | None:
        return self.tile_index.get((tx, ty))

    def tile_distance(self, slot: int, x: float, y: float) -> float:
        tx, ty = self.tiles[slot]
        dx = max(tx - x, 0.0, x - (tx + 1))
        dy = max(ty - y, 0.0, y - (ty + 1))
        return math.hypot(dx, dy)

    def intact_slots(self) -> list[int]:
        return [i for i, n in enumerate(self.planks) if n > 0]

    def built_count(self) -> int:
        return sum(1 for ok in self.built_slots if ok)

    def gap_count(self) -> int:
        return sum(1 for ok in self.built_slots if not ok)

    def planks_left(self) -> int:
        return sum(self.planks)

    def full_planks(self) -> int:
        return self.built_count() * int(balance.BOB_PLANKS_PER_TILE)

    def time_left(self, now: float) -> float:
        return max(0.0, self.expires_at - now)

    def segments(self) -> list[tuple[int, int]]:
        """Contiguous runs [start, end) of slots that were built (for drawing wooden end-posts)."""
        out = []
        start = None
        for i, ok in enumerate(self.built_slots):
            if ok and start is None:
                start = i
            elif not ok and start is not None:
                out.append((start, i))
                start = None
        if start is not None:
            out.append((start, self.width))
        return out

    def debug_info(self, world=None) -> dict:
        now = world.time if world is not None else self.born
        orient = "horizontal" if self.axis[0] else "vertical"
        hitting = ", ".join(f"tile {s + 1} by #{cid} {min(1.0, (now - t0) / d) * 100:.0f}%"
                            for s, (cid, t0, d) in sorted(self.breaking.items())) or "-"
        return {
            "wall": f"#{self.id} {orient} · {self.built_count()} tile(s), {self.gap_count()} gap(s)",
            "planks": " ".join(str(n) if ok else "·" for n, ok in zip(self.planks, self.built_slots))
                      + f"  ({self.planks_left()}/{self.full_planks()})",
            "time left": f"{self.time_left(now):.1f} / {balance.BOB_WALL_TIME:g} s",
            "breaking": hitting,
            "broken": self.broken,
        }


class BobState:
    """Match-level Bob wall state."""

    def __init__(self):
        self.wall: BobWall | None = None
        self.built_total = 0
        self.broken_total = 0
        self.boss_smashes = 0
        self._forbidden: set[tuple[int, int]] | None = None

    def forbidden(self, world) -> set[tuple[int, int]]:
        if self._forbidden is None:
            self._forbidden = forbidden_object_tiles(world)
        return self._forbidden


def _make_checkers(world, ignore_active_bob: bool = False):
    state = world.map
    forbid = world.bob.forbidden(world)

    def hard_blocked(tx: int, ty: int) -> bool:
        if not state.in_bounds(tx, ty):
            return True
        k = state.kind(tx, ty)
        if ignore_active_bob and k == ms.BOB_WALL:
            k = state.bob_prev.get(ty * state.width + tx, ms.FLOOR)
        if k not in (ms.FLOOR, ms.DOOR_OPEN):
            return True
        return (tx, ty) in forbid

    def gap_at(tx: int, ty: int) -> bool:
        p = world.player
        if p is not None and not p.dead and circle_hits_tile(p.x, p.y, p.hitbox, tx, ty):
            return True
        for c in world.spatial.query(tx + 0.5, ty + 0.5, 0.75 + world.max_creature_radius):
            if c.dead or getattr(c, "in_closet", False):
                continue
            if circle_hits_tile(c.x, c.y, c.hitbox, tx, ty):
                return True
        return False

    return hard_blocked, gap_at


def preview(world, p) -> dict | None:
    """Where pressing B right now would build (used by the `bob` overlay and `use`)."""
    if p is None or p.dead:
        return None
    hard, gap = _make_checkers(world, ignore_active_bob=True)
    return plan_placement(hard, gap, p.x, p.y, p.facing)


# ==================================================================================================
# Building, crumbling & boss smash
# ==================================================================================================
def _clear_creature_bob(c) -> None:
    c.bob_window = None
    c.bob_break_slot = None
    c.bob_break_start = None
    c.bob_side = 0


def stop_hitting(wall: BobWall | None, c) -> None:
    """Cancel this creature's plank in progress on `wall` (knockback, stun, death, detour)."""
    if wall is not None and getattr(c, "bob_break_slot", None) is not None:
        if wall.breaking.get(c.bob_break_slot, (None,))[0] == c.id:
            del wall.breaking[c.bob_break_slot]
    c.bob_break_slot = None
    c.bob_break_start = None


def _release_all_creatures(world, wall: BobWall) -> None:
    wall.breaking.clear()
    for c in world.creatures:
        if getattr(c, "bob_window", None) is not None or getattr(c, "bob_break_slot", None) is not None:
            _clear_creature_bob(c)
            if c.state == "break" and c.barricade is None and not c.dead:
                c._set_state("walk")


def use(world, p, source: str = "B") -> bool:
    """Press B: build Bob's temporary plank wall in front of the player (doc 09 §3.13)."""
    from mortui.systems import perks
    if p is None or p.dead or not perks.has(p, "bob_the_builder"):
        return False
    now = world.time
    if not perks.bob_ready(p, now):
        left = perks.bob_cooldown_left(p, now)
        world.emit("bob", f"Bob wall on cooldown ({left:.1f} s left)", what="cooldown", left=left)
        return False
    if world.bob.wall is not None:
        crumble(world, reason="replaced")
    plan = preview(world, p)
    if plan is None or not plan["built"]:
        world.emit("bob", f"Bob wall ({source}): no walkable tiles in front of player (cooldown kept)",
                   what="no_space", source=source)
        return False
    wall = BobWall(world.next_id(), plan, now)
    world.map.set_bob_tiles(plan["built"])
    world.bob.wall = wall
    world.bob.built_total += 1
    p.bob_built_at = now
    p.bob_ready_at = now + balance.BOB_COOLDOWN
    p.bob_was_ready = False
    p.bob_walls_built += 1
    world.emit("bob", f"Bob wall #{wall.id} built ({source}): {wall.built_count()} tile(s), "
                      f"{wall.gap_count()} gap(s), {wall.planks_left()} planks · lasts {balance.BOB_WALL_TIME:g} s, "
                      f"cd {balance.BOB_COOLDOWN:g} s",
               what="build", wall=wall.id, tiles=list(plan["built"]), gaps=list(plan["gaps"]),
               axis=wall.axis, normal=wall.normal, x=wall.position[0], y=wall.position[1])
    return True


def crumble(world, reason: str = "expired", by=None) -> bool:
    """Remove the active Bob wall and restore every remaining BOB_WALL tile."""
    wall = world.bob.wall
    if wall is None:
        return False
    rem = [(wall.tiles[i][0], wall.tiles[i][1], n, i) for i, n in enumerate(wall.planks) if n > 0]
    world.map.clear_bob_tiles()
    _release_all_creatures(world, wall)
    wall.state = "crumbled"
    world.bob.wall = None
    what = "boss_smash" if reason == "boss" else "crumble"
    by_text = f" by {by.name}" if by is not None else ""
    world.emit("bob", f"Bob wall #{wall.id} crumbled ({reason}{by_text}, {sum(r[2] for r in rem)} planks fell)",
               what=what, reason=reason, wall=wall.id, planks=rem, axis=wall.axis, normal=wall.normal,
               x=wall.position[0], y=wall.position[1], target=by.id if by is not None else None)
    return True


def boss_smash(world, boss_creature) -> bool:
    """Bosses break Bob's wall in one hit (doc 09 §3.13)."""
    wall = world.bob.wall
    if wall is None:
        return False
    world.bob.boss_smashes += 1
    world.bob.broken_total += wall.planks_left()
    ok = crumble(world, reason="boss", by=boss_creature)
    if ok:
        world.emit("boss_slam", f"{boss_creature.name} smashes Bob's wall", x=boss_creature.x, y=boss_creature.y)
    return ok


def update(world, dt: float) -> None:
    """Once per game step: advance wall timer, sync overwritten tiles (slammed gates), crumble at BOB_WALL_TIME."""
    wall = world.bob.wall
    if wall is None:
        return
    wall.state_time += dt
    # If a slammed Ballroom gate overwrote a Bob wall tile, drop its planks cleanly.
    for i, (tx, ty) in enumerate(wall.tiles):
        if wall.planks[i] > 0 and world.map.kind(tx, ty) != ms.BOB_WALL:
            wall.planks[i] = 0
            wall.breaking.pop(i, None)
    if wall.planks_left() <= 0:
        _release_all_creatures(world, wall)
        wall.state = "crumbled"
        world.bob.wall = None
        world.emit("bob", f"Bob wall #{wall.id} completely broken", what="broken_all", wall=wall.id)
        return
    if world.time >= wall.expires_at - balance.TIME_EPSILON:
        crumble(world, reason="expired")


# ==================================================================================================
# Creatures breaking Bob's wall (same opening rule as barricades, plan §9 #5)
# ==================================================================================================
def opening_width_at(wall: BobWall, state, blocker, slot: int) -> int:
    """How many contiguous passable tiles cross the wall line at `slot` (including open tiles past the wall ends)."""
    if wall.planks[slot] > 0:
        return 0
    tx, ty = wall.tiles[slot]
    if blocker(tx, ty):
        return 0
    ax, ay = wall.axis
    width = 1
    for sign in (-1, 1):
        k = 1
        while k <= 3:
            nx, ny = tx + ax * sign * k, ty + ay * sign * k
            if not state.in_bounds(nx, ny) or blocker(nx, ny):
                break
            width += 1
            k += 1
    return width


def _flow_target_slot(world, wall: BobWall, c) -> int | None:
    """Does `c`'s flow field route into an intact tile of `wall`, or a 1-tile gap too narrow for `c`?"""
    flow = c.flow_of(world)
    field = flow.field
    if field is None:
        return None
    need = bar.need_of(c.key)
    blocker = c.move_blocker(world)
    tx, ty = math.floor(c.x), math.floor(c.y)
    # Check up to 2 tiles ahead (big hitboxes like Tanks sit ~1 tile back from the wall face).
    cur = (tx, ty)
    for _step in range(2):
        nxt = flowfield.next_tile(field, flow.grid, cur[0], cur[1])
        if nxt is None:
            return None
        slot = wall.slot_of(nxt[0], nxt[1])
        if slot is not None:
            if wall.planks[slot] > 0:
                return slot
            if need > 1 and opening_width_at(wall, world.map, blocker, slot) < need:
                # Only break if there is an intact Bob plank adjacent to widen this gap.
                for adj in (slot - 1, slot + 1):
                    if 0 <= adj < wall.width and wall.planks[adj] > 0:
                        return slot
        cur = nxt
    return None


def _choose_bob_window(world, wall: BobWall, c, target_slot: int) -> tuple[int, ...] | None:
    """Choose a `need`-tile opening on `wall` containing `target_slot` that has planks to break."""
    need = bar.need_of(c.key)
    p = world.player
    player_along = wall.along(p.x, p.y) if p is not None else wall.width / 2
    if wall.width <= need:
        w = tuple(range(wall.width))
        return w if any(wall.planks[i] > 0 for i in w) else None
    cands = [tuple(range(s, s + need)) for s in range(wall.width - need + 1)
             if target_slot in range(s, s + need) and any(wall.planks[i] > 0 for i in range(s, s + need))]
    if not cands:
        # Fallback: nearest intact slot window
        intact = wall.intact_slots()
        if not intact:
            return None
        s0 = min(intact, key=lambda i: abs(i + 0.5 - wall.along(c.x, c.y)))
        cands = [tuple(range(s, s + need)) for s in range(wall.width - need + 1) if s0 in range(s, s + need)]
    side = wall.side_of(c.x, c.y)
    taken = set()
    for o in world.creatures:
        if o is c or o.dead:
            continue
        ow = getattr(o, "bob_window", None)
        if ow is not None and getattr(o, "bob_side", 0) == side:
            taken.update(ow)
    free = [w for w in cands if not set(w) & taken] or cands
    return min(free, key=lambda w: (sum(wall.planks[i] for i in w),
                                    abs(w[0] + len(w) / 2 - player_along), w[0]))


def _break_plank(world, wall: BobWall, slot: int, by) -> bool:
    if wall.planks[slot] <= 0:
        return False
    wall.planks[slot] -= 1
    wall.broken += 1
    world.bob.broken_total += 1
    tx, ty = wall.tiles[slot]
    n = wall.planks[slot]
    side = getattr(by, "bob_side", wall.side_of(by.x, by.y))
    # Debris flies away from the attacking creature (toward the far side of the wall).
    out = (-side * wall.perp[0], -side * wall.perp[1])
    if n <= 0:
        world.map.clear_bob_tiles([(tx, ty)])
    world.emit("bob", f"Bob wall #{wall.id} tile {slot + 1}: plank broken by {by.name} ({n} left, "
                      f"{wall.planks_left()}/{wall.full_planks()} total)",
               what="plank_break", wall=wall.id, slot=slot, plank=n, left=n, target=by.id, key=by.key,
               x=tx + 0.5, y=ty + 0.5, out=out, axis=wall.axis)
    return True


def _hit_planks(world, wall: BobWall, c, now: float) -> bool:
    """Break planks in `c.bob_window` at `c.stats['plank_time']` per plank (anchored)."""
    p = world.player
    player_along = wall.along(p.x, p.y) if p is not None else wall.width / 2
    plank_time = c.stats["plank_time"]
    while True:
        if c.bob_break_slot is None or wall.planks[c.bob_break_slot] <= 0 or c.bob_break_slot not in c.bob_window:
            busy = {s for s, v in wall.breaking.items() if v[0] != c.id}
            if c.bob_break_slot is not None and wall.breaking.get(c.bob_break_slot, (None,))[0] == c.id:
                del wall.breaking[c.bob_break_slot]
            slot = bar.next_slot(wall.planks, c.bob_window, player_along, busy)
            if slot is None:
                c.bob_break_slot = c.bob_break_start = None
                return False
            start = c.bob_break_start if c.bob_break_start is not None else now
            c.bob_break_slot, c.bob_break_start = slot, start
            wall.breaking[slot] = (c.id, start, plank_time)
        if now < c.bob_break_start + plank_time - balance.TIME_EPSILON:
            return True
        done = c.bob_break_start + plank_time
        _break_plank(world, wall, c.bob_break_slot, c)
        c.planks_broken += 1
        wall.breaking.pop(c.bob_break_slot, None)
        if wall.planks[c.bob_break_slot] > 0:
            c.bob_break_start = done
            wall.breaking[c.bob_break_slot] = (c.id, done, plank_time)
        else:
            c.bob_break_slot = None
            c.bob_break_start = done if any(wall.planks[i] > 0 for i in c.bob_window) else None
            if c.bob_break_start is None:
                return False


def _at_bob_planks(wall: BobWall, c) -> bool:
    if c.bob_window is None:
        return False
    side = c.bob_side or wall.side_of(c.x, c.y)
    ac = wall.across(c.x, c.y)
    gap = (0.0 - (ac + c.hitbox)) if side < 0 else ((ac - c.hitbox) - 1.0)
    a = wall.along(c.x, c.y)
    lo, hi = c.bob_window[0], c.bob_window[-1] + 1
    along_gap = max(0.0, lo - a, a - hi)
    return gap <= balance.BOB_BREAK_REACH and along_gap <= balance.BOB_BREAK_ALIGN


def creature_step(world, c, dt: float) -> bool:
    """Called by `Creature.update` for non-boss, non-closet, active creatures when `world.bob.wall` exists.
    Returns True if this creature is actively walking to or breaking Bob's wall this step."""
    wall = world.bob.wall
    if wall is None or getattr(c, "boss", False) or c.barricade is not None or c.state in ("windup", "attack", "latched"):
        return False
    p = world.player
    if not (world.ai_on and p is not None and not p.dead and not p.notarget):
        stop_hitting(wall, c)
        c.bob_window = None
        return False
    # If the creature can already strike / shoot the player directly, don't break the wall.
    if c.can_reach(world, p):
        stop_hitting(wall, c)
        c.bob_window = None
        return False
    # If the player is on the same side with a clear walking line, no need for the wall.
    if (wall.side_of(c.x, c.y) == wall.side_of(p.x, p.y)
            and physics.walk_clear(c.move_blocker(world), c.x, c.y, p.x, p.y, c.hitbox)):
        stop_hitting(wall, c)
        c.bob_window = None
        return False
    target_slot = _flow_target_slot(world, wall, c)
    if target_slot is None:
        # Detour is shorter (or a wide opening already exists): abandon Bob wall breaking.
        stop_hitting(wall, c)
        c.bob_window = None
        return False
    # Keep existing committed window if it still contains target_slot and has planks left.
    win = c.bob_window
    if win is None or sum(wall.planks[i] for i in win) == 0 or (
            target_slot not in win and wall.planks[target_slot] > 0):
        stop_hitting(wall, c)
        c.bob_window = _choose_bob_window(world, wall, c, target_slot)
        c.bob_side = wall.side_of(c.x, c.y)
    if c.bob_window is None:
        return False
    side = c.bob_side or wall.side_of(c.x, c.y)
    c.bob_side = side
    # Target the specific intact slot in our window so 2-tile creatures stand right in front of the remaining plank.
    intact_in_win = [s for s in c.bob_window if wall.planks[s] > 0]
    if not intact_in_win:
        stop_hitting(wall, c)
        c.bob_window = None
        return False
    stand_slot = min(intact_in_win, key=lambda s: abs(s + 0.5 - wall.along(c.x, c.y)))
    across_goal = (-c.hitbox - balance.BARRICADE_STAND_GAP) if side < 0 else (1.0 + c.hitbox + balance.BARRICADE_STAND_GAP)
    gx, gy = wall.point(stand_slot + 0.5, across_goal)
    c.goal = (gx, gy)
    now = world.time
    pushed = math.hypot(c.kbx, c.kby) > balance.CREATURE_KNOCKBACK_STOP
    want = None
    hitting = False
    face_ang = math.atan2(-side * wall.perp[1], -side * wall.perp[0])
    if not pushed and _at_bob_planks(wall, c):
        hitting = _hit_planks(world, wall, c, now)
        c.steer = "bob break" if hitting else "wait"
        c._turn_to(face_ang, dt)
    else:
        stop_hitting(wall, c)
        c.steer = "bob wall"
        dx, dy = gx - c.x, gy - c.y
        d = math.hypot(dx, dy)
        if d > balance.BARRICADE_STAND_GAP:
            want = (dx / d * min(1.0, d), dy / d * min(1.0, d))
        else:
            c._turn_to(face_ang, dt)
    c._walk(world, want, dt)
    if hitting:
        c._set_state("break", dt)
    else:
        moving = math.hypot(c.vx, c.vy) > balance.CREATURE_KNOCKBACK_STOP
        c._set_state("walk" if moving else "idle", dt)
    c._fresh = False
    return True


def boss_near_wall(world, boss_creature) -> tuple[float, float] | None:
    """Nearest intact Bob wall tile center if `boss_creature` is within BOB_BOSS_SMASH_RANGE of it, else None."""
    wall = world.bob.wall
    if wall is None:
        return None
    best = None
    for s in wall.intact_slots():
        d = wall.tile_distance(s, boss_creature.x, boss_creature.y) - boss_creature.hitbox
        if d <= balance.BOB_BOSS_SMASH_RANGE and (best is None or d < best[0]):
            tx, ty = wall.tiles[s]
            best = (d, tx + 0.5, ty + 0.5)
    return (best[1], best[2]) if best is not None else None


# ==================================================================================================
# Commands (doc 13 §13.10)
# ==================================================================================================
def register_commands(reg) -> None:
    from mortui.core.commands import REST, Arg, CommandError
    from mortui.systems import perks

    def status_cmd(ctx):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player.")
        owned = perks.has(p, "bob_the_builder")
        cd = ("ready" if perks.bob_ready(p, world.time)
              else f"cooling {perks.bob_cooldown_left(p, world.time):.1f}/{balance.BOB_COOLDOWN:g} s") if owned else "not owned"
        lines = [f"Bob the Builder?: {cd} · built {world.bob.built_total}, planks broken {world.bob.broken_total}, "
                 f"boss smashes {world.bob.boss_smashes}"]
        w = world.bob.wall
        if w is not None:
            for k, v in w.debug_info(world).items():
                lines.append(f"  {k}: {v}")
        else:
            lines.append("  wall: none")
        return lines

    def build_cmd(ctx):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player.")
        if not perks.has(p, "bob_the_builder"):
            raise CommandError("You don't own Bob the Builder? ('perk bob_the_builder').")
        ok = use(world, p, source="command")
        if not ok:
            if not perks.bob_ready(p, world.time):
                raise CommandError(f"Bob cooldown: {perks.bob_cooldown_left(p, world.time):.1f} s left ('cooldowns reset').")
            raise CommandError("No walkable tiles in front of player for Bob's wall.")
        w = world.bob.wall
        return f"Bob wall #{w.id} built: {w.built_count()} tile(s), {w.gap_count()} gap(s), {w.planks_left()} planks."

    def crumble_cmd(ctx):
        world = ctx.require_world()
        if not crumble(world, reason="command"):
            return "No active Bob wall."
        return "Bob wall crumbled."

    def expect_cmd(ctx, what):
        """Automation assertions: wall up|down, tiles <n>, planks <n>, gaps <n>, cd ready|cooling, broken <n>, smashes <n>."""
        world = ctx.require_world()
        p = world.player
        w = world.bob.wall
        words = what.lower().split()
        if len(words) != 2:
            raise CommandError("Expected: wall up|down · tiles <n> · planks <n> · gaps <n> · cd ready|cooling · "
                               "broken <n> · smashes <n>.")
        kind, val = words
        if kind == "wall" and val in ("up", "down"):
            now = "up" if w is not None else "down"
            ok = now == val
        elif kind == "tiles" and val.isdigit():
            now = w.built_count() if w is not None else 0
            ok = now == int(val)
        elif kind == "planks" and val.isdigit():
            now = w.planks_left() if w is not None else 0
            ok = now == int(val)
        elif kind == "gaps" and val.isdigit():
            now = w.gap_count() if w is not None else 0
            ok = now == int(val)
        elif kind == "cd" and val in ("ready", "cooling"):
            now = "ready" if (p is not None and perks.bob_ready(p, world.time)) else "cooling"
            ok = now == val
        elif kind == "broken" and val.isdigit():
            now = world.bob.broken_total
            ok = now >= int(val)
        elif kind == "smashes" and val.isdigit():
            now = world.bob.boss_smashes
            ok = now >= int(val)
        else:
            raise CommandError("Expected: wall up|down · tiles <n> · planks <n> · gaps <n> · cd ready|cooling · "
                               "broken <n> · smashes <n>.")
        if not ok:
            msg = f"bob expect {what}: FAILED (got {now})"
            world.emit("error", msg)
            raise CommandError(msg)
        return f"bob expect {what}: OK ({now})."

    reg.add("bob", status_cmd, help="show Bob the Builder? cooldown and active plank wall")
    reg.add("bob build", build_cmd, help="build Bob's plank wall in front of the player (same as B)")
    reg.add("bob crumble", crumble_cmd, help="crumble the active Bob wall now")
    reg.add("bob expect", expect_cmd, args=[Arg("what", REST, help="wall up|down · tiles/planks/gaps/broken/smashes <n> · cd ready|cooling")],
            help="test tool: automation assertion on Bob's wall state", example="bob expect wall up")
