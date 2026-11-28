"""Ground flow field (plan §2.7, doc 00 §3, doc 03 §5). Pure module: no pygame.

One field from the player's tile, shared by every ground creature: each walkable tile knows its walking
distance (BFS steps) to the root, and its arrow points to the neighbor that gets closer.

- Flying field (slice 14): the same code on a Grid of MapState.FLYER_WALKABLE (`+` walkable too): Bats use it.
- Grid: which tiles ground creatures may walk (MapState.CREATURE_WALKABLE: floor, open doors, closets;
  closed doors are walls, so locked rooms are never reached) and a precomputed FLAT NEIGHBOR ARRAY (the
  4 walkable side neighbors of every tile, as tile indexes). A map change (a door opens) only rebuilds
  the neighbors of the tiles that changed (MapState.changes).
- BFS over the side neighbors with a deque: the distance is the plain walking distance in tiles (doc 04
  §3.2 uses it for wave selection). Arrows look at all 8 neighbors and never cut a corner (a diagonal
  step needs both side tiles walkable), so creatures walk diagonally across open floor.
- Budgeted and double-buffered: a rebuild is a resumable job that visits at most `budget` tiles per call
  (balance.FLOW_NODES_PER_FRAME per game step). Creatures use the last FINISHED field. A rebuild is never
  aborted; while one runs, at most ONE newer request waits (the latest one replaces it). Every finished
  field is tagged with its root tile and the map revision it was built for.
- The grid only changes BETWEEN jobs: `before_start` (the World sets it to `grid.sync(map)`) runs when a
  job starts, so a running job never sees a door change, and its tag is the revision it really used.
"""

from __future__ import annotations

import math
import time
from array import array
from collections import deque

UNREACHED = -1

# 8 neighbor steps: the 4 side steps first, so ties prefer a straight step.
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))


class Grid:
    """Walkable tiles and their side-neighbor arrays. When `weighted` is True (ground & flying creature fields),
    BOB_WALL tiles stay walkable in the field with `extra_cost[i] = balance.BOB_WALL_PATH_COST` (Dial's queue)."""

    def __init__(self, width: int, height: int, walkable, kinds=None, weighted: bool = False):
        self.kinds = kinds                           # map tile kinds that are walkable (None: FLOW_GROUND_KINDS)
        self.weighted = weighted
        self.width = width
        self.height = height
        self.walkable = bytearray(walkable)          # 1 = field may step through this tile
        self.extra_cost: dict[int, int] = {}         # tile index -> extra step cost (BOB_WALL tiles only)
        self.nbrs: list[tuple[int, ...]] = [()] * (width * height)
        self.revision = 0
        for i in range(width * height):
            if self.walkable[i]:
                self.nbrs[i] = self._neighbors(i)

    @classmethod
    def from_rows(cls, rows: list[str], blocked: str = "#", weighted: bool = False) -> "Grid":
        """Tests: a grid from text rows (`blocked` characters are walls, anything else is walkable)."""
        w, h = len(rows[0]), len(rows)
        return cls(w, h, [0 if ch in blocked else 1 for row in rows for ch in row], weighted=weighted)

    @classmethod
    def from_map(cls, state, kinds=None, weighted: bool = False) -> "Grid":
        import balance
        from mortui.world.mapstate import BOB_WALL, FLOW_GROUND_KINDS
        ok = FLOW_GROUND_KINDS if kinds is None else kinds
        walk = bytes(1 if k in ok else 0 for k in state.kinds)
        grid = cls(state.width, state.height, walk, kinds, weighted=weighted)
        if weighted:
            cost = int(balance.BOB_WALL_PATH_COST)
            if cost > 0:
                for i, k in enumerate(state.kinds):
                    if k == BOB_WALL:
                        grid.extra_cost[i] = cost
        grid.revision = state.revision
        return grid

    def set_extra_cost(self, costs: dict[int, int]) -> None:
        """Set extra step cost on specific tiles (0 removes it). Used by tests and weighted sync."""
        for i, c in costs.items():
            if c > 0:
                self.extra_cost[i] = int(c)
            else:
                self.extra_cost.pop(i, None)

    def _neighbors(self, i: int) -> tuple[int, ...]:
        w, h = self.width, self.height
        x, y = i % w, i // w
        walk = self.walkable
        out = []
        if x + 1 < w and walk[i + 1]:
            out.append(i + 1)
        if x > 0 and walk[i - 1]:
            out.append(i - 1)
        if y + 1 < h and walk[i + w]:
            out.append(i + w)
        if y > 0 and walk[i - w]:
            out.append(i - w)
        return tuple(out)

    def set_walkable(self, changed: dict[int, bool]) -> None:
        """Change some tiles; only tiles whose walkability flipped and their side neighbors rebuild nbrs."""
        w = self.width
        touched = set()
        for i, ok in changed.items():
            v = 1 if ok else 0
            if self.walkable[i] == v:
                continue
            self.walkable[i] = v
            x = i % w
            touched.add(i)
            if x + 1 < w:
                touched.add(i + 1)
            if x > 0:
                touched.add(i - 1)
            touched.update((i + w, i - w))
        if not touched:
            return
        n = len(self.walkable)
        for j in touched:
            if 0 <= j < n:
                self.nbrs[j] = self._neighbors(j) if self.walkable[j] else ()

    def sync(self, state) -> bool:
        """Catch up with the map state (doors opened / closed, Bob walls placed / broken). Returns True if changed."""
        if state.revision == self.revision:
            return False
        import balance
        from mortui.world.mapstate import BOB_WALL, FLOW_GROUND_KINDS
        ok = FLOW_GROUND_KINDS if self.kinds is None else self.kinds
        pending = [c for c in state.changes if c[0] > self.revision]
        if not pending or pending[0][0] != self.revision + 1:
            # Too far behind the change log: rebuild everything (rare, never during normal play).
            fresh = Grid.from_map(state, self.kinds, weighted=self.weighted)
            self.walkable, self.nbrs, self.extra_cost, self.revision = (
                fresh.walkable, fresh.nbrs, fresh.extra_cost, state.revision)
            return True
        changed = {}
        cost = int(balance.BOB_WALL_PATH_COST) if self.weighted else 0
        for _rev, tiles in pending:
            for i in tiles:
                k = state.kinds[i]
                changed[i] = k in ok
                if self.weighted:
                    if k == BOB_WALL and cost > 0:
                        self.extra_cost[i] = cost
                    else:
                        self.extra_cost.pop(i, None)
        self.set_walkable(changed)
        self.revision = state.revision
        return True

    def index(self, tx: int, ty: int) -> int:
        return ty * self.width + tx

    def is_walkable(self, tx: int, ty: int) -> bool:
        return 0 <= tx < self.width and 0 <= ty < self.height and bool(self.walkable[ty * self.width + tx])

    def root_for(self, x: float, y: float) -> int | None:
        """The tile a field should grow from for a point: its own tile, or the nearest walkable one of
        its 8 neighbors (a point can sit in a non-walkable tile only with noclip). None if there is none."""
        tx, ty = math.floor(x), math.floor(y)
        if self.is_walkable(tx, ty):
            return self.index(tx, ty)
        best = None
        for dx, dy in _SIDES + _DIAGONALS:
            nx, ny = tx + dx, ty + dy
            if self.is_walkable(nx, ny):
                d = (nx + 0.5 - x) ** 2 + (ny + 0.5 - y) ** 2
                if best is None or d < best[0]:
                    best = (d, self.index(nx, ny))
        return best[1] if best else None


class Field:
    """A finished field: walking distance per tile (UNREACHED = -1), tagged with its root and revision."""

    def __init__(self, root: int, revision: int, dist: array, serial: int, weighted: bool = False):
        self.root = root
        self.revision = revision
        self.dist = dist
        self.serial = serial                  # counts finished builds (caches compare it)
        self.weighted = weighted              # True when Dial's queue ran with BOB_WALL_PATH_COST
        self.reached = 0
        self.steps = 0                        # calls it took to build (1 = one shot)
        self.build_ms = 0.0                   # wall-clock time spent building (diagnostics only)


def bfs(grid: Grid, root: int) -> array:
    """One-shot BFS (or Dial's bucket queue when `grid.extra_cost` is non-empty). Matches the budgeted build."""
    dist = array("i", [UNREACHED]) * (grid.width * grid.height)
    if root is None or not grid.walkable[root]:
        return dist
    extra = grid.extra_cost
    nbrs = grid.nbrs
    if not extra:
        dist[root] = 0
        q = deque((root,))
        popleft, append = q.popleft, q.append
        while q:
            i = popleft()
            d = dist[i] + 1
            for j in nbrs[i]:
                if dist[j] < 0:
                    dist[j] = d
                    append(j)
        return dist
    max_w = 1 + max(extra.values())
    mod = max_w + 1
    buckets = [deque() for _ in range(mod)]
    dist[root] = 0
    buckets[0].append(root)
    cur_d = 0
    queued = 1
    get = extra.get
    while queued > 0:
        b = buckets[cur_d % mod]
        while not b:
            cur_d += 1
            b = buckets[cur_d % mod]
        i = b.popleft()
        queued -= 1
        d_i = dist[i]
        if d_i < cur_d:
            continue
        for j in nbrs[i]:
            nd = d_i + 1 + get(j, 0)
            if dist[j] < 0 or nd < dist[j]:
                dist[j] = nd
                buckets[nd % mod].append(j)
                queued += 1
    return dist


class Builder:
    """The resumable, budgeted, double-buffered field build."""

    def __init__(self, grid: Grid):
        self.grid = grid
        self.field: Field | None = None              # last finished field (creatures use this)
        self.pending: tuple[int, int] | None = None  # (root, revision) waiting for the running job
        self._job = None                             # [root, revision, dist, deque, visited, steps, ms]
        self._spare: array | None = None             # the other buffer
        self.serial = 0
        self.before_start = None                     # called right before a job starts (grid sync)
        # diagnostics (the F2 overlay and `bench flow` read them; gameplay never does)
        self.nodes_last = 0
        self.ms_last = 0.0
        self.builds = 0

    # ---- asking ----------------------------------------------------------------------------------
    def wanted(self, root: int, revision: int) -> bool:
        """Is a field for (root, revision) finished, running or waiting?"""
        tag = (root, revision)
        if self._job is not None and (self._job[0], self._job[1]) == tag:
            self.pending = None                       # back to the running root: the waiting one is obsolete
            return True
        if self.pending == tag:
            return True
        return self._job is None and self.pending is None and self.current(root, revision)

    def current(self, root: int, revision: int) -> bool:
        """Is the finished field exactly for this root and map revision? (wave starts wait for this)"""
        f = self.field
        return f is not None and f.root == root and f.revision == revision

    def request(self, root: int | None, revision: int) -> None:
        """Ask for a field from `root` (a tile index). Starts now if idle; else it waits (only the latest)."""
        if root is None or self.wanted(root, revision):
            return
        if self._job is None:
            self._start(root, revision)
        else:
            self.pending = (root, revision)

    def running(self) -> bool:
        return self._job is not None

    def _start(self, root: int, revision: int) -> None:
        if self.before_start is not None:
            self.before_start()                       # the grid catches up with the map now, never mid-job
            revision = self.grid.revision
        n = self.grid.width * self.grid.height
        dist = self._spare
        if dist is None or len(dist) != n:
            dist = array("i", [UNREACHED]) * n
        else:
            dist[:] = _filled(n)
        self._spare = None
        extra = self.grid.extra_cost
        if extra:
            max_w = 1 + max(extra.values())
            mod = max_w + 1
            buckets = [deque() for _ in range(mod)]
            queued = 0
            if self.grid.walkable[root]:
                dist[root] = 0
                buckets[0].append(root)
                queued = 1
            # [root, revision, dist, buckets, visited, steps, ms, weighted, mod, cur_d, queued]
            self._job = [root, revision, dist, buckets, 0, 0, 0.0, True, mod, 0, queued]
        else:
            q = deque()
            if self.grid.walkable[root]:
                dist[root] = 0
                q.append(root)
            self._job = [root, revision, dist, q, 0, 0, 0.0, False, 0, 0, 0]

    # ---- working ---------------------------------------------------------------------------------
    def step(self, budget: int) -> int:
        """Visit at most `budget` tiles of the running job. Finishes it (and starts the waiting request) if
        it runs out of tiles. Returns the tiles visited."""
        job = self._job
        if job is None:
            self.nodes_last, self.ms_last = 0, 0.0
            return 0
        t0 = time.perf_counter()
        dist = job[2]
        nbrs = self.grid.nbrs
        n = 0
        if job[7]:
            buckets, mod, cur_d, queued = job[3], job[8], job[9], job[10]
            get = self.grid.extra_cost.get
            while queued > 0 and n < budget:
                b = buckets[cur_d % mod]
                while not b:
                    cur_d += 1
                    b = buckets[cur_d % mod]
                i = b.popleft()
                queued -= 1
                d_i = dist[i]
                if d_i < cur_d:
                    continue
                for j in nbrs[i]:
                    nd = d_i + 1 + get(j, 0)
                    if dist[j] < 0 or nd < dist[j]:
                        dist[j] = nd
                        buckets[nd % mod].append(j)
                        queued += 1
                n += 1
            job[9], job[10] = cur_d, queued
            done = queued == 0
        else:
            q = job[3]
            popleft, append = q.popleft, q.append
            while q and n < budget:
                i = popleft()
                d = dist[i] + 1
                for j in nbrs[i]:
                    if dist[j] < 0:
                        dist[j] = d
                        append(j)
                n += 1
            done = not q
        job[4] += n
        job[5] += 1
        ms = (time.perf_counter() - t0) * 1000.0
        job[6] += ms
        self.nodes_last, self.ms_last = n, ms
        if done:
            self._finish()
        return n

    def _finish(self) -> None:
        root, revision, dist, _q, visited, steps, ms, weighted, _mod, _cur, _qd = self._job
        self._job = None
        old = self.field
        self.serial += 1
        f = Field(root, revision, dist, self.serial, weighted=weighted)
        f.reached, f.steps, f.build_ms = visited, steps, ms
        self.field = f
        self.builds += 1
        if old is not None:
            self._spare = old.dist                    # double buffer: the old field's array is reused
        if self.pending is not None:
            root, revision = self.pending
            self.pending = None
            if not self.current(root, revision):
                self._start(root, revision)

    def build_now(self, root: int, revision: int) -> Field:
        """Finish any running job, then build (root, revision) to the end at once (tests, `bench flow`)."""
        while self._job is not None:
            self.step(1 << 30)
        if not self.current(root, revision):
            self._start(root, revision)
            while self._job is not None:
                self.step(1 << 30)
        return self.field

    def debug_info(self) -> dict:
        f = self.field
        w = self.grid.width
        info = {"field": "none yet" if f is None else
                f"root {f.root % w},{f.root // w} · rev {f.revision} · {f.reached} tiles · "
                f"{f.steps} step(s), {f.build_ms:.1f} ms"}
        job = self._job
        if job is not None:
            info["building"] = f"root {job[0] % w},{job[0] // w} · {job[4]} tiles so far · {job[5]} step(s)"
        if self.pending is not None:
            info["waiting"] = f"root {self.pending[0] % w},{self.pending[0] // w} · rev {self.pending[1]}"
        info["builds"] = self.builds
        return info


_FILLED: dict[int, array] = {}


def _filled(n: int) -> array:
    """An all-UNREACHED array of length n (kept, so refilling a buffer is one C-level copy)."""
    a = _FILLED.get(n)
    if a is None:
        a = array("i", [UNREACHED]) * n
        _FILLED.clear()
        _FILLED[n] = a
    return a


# ---- reading a field -----------------------------------------------------------------------------
def distance(field: Field | None, grid: Grid, tx: int, ty: int) -> int:
    """Walking distance of a tile (UNREACHED if not reached / outside / no field)."""
    if field is None or not (0 <= tx < grid.width and 0 <= ty < grid.height):
        return UNREACHED
    return field.dist[ty * grid.width + tx]


def next_tile(field: Field | None, grid: Grid, tx: int, ty: int) -> tuple[int, int] | None:
    """The tile's arrow: the 8-neighbor with the smallest distance that is closer than this tile, never
    cutting a corner (ties: side steps first, then the fixed order). None at the root or if unreached."""
    if field is None or not (0 <= tx < grid.width and 0 <= ty < grid.height):
        return None
    w = grid.width
    dist, walk = field.dist, grid.walkable
    here = dist[ty * w + tx]
    if here <= 0:
        return None
    best, best_d = None, here
    for dx, dy in _SIDES:
        nx, ny = tx + dx, ty + dy
        if 0 <= nx < w and 0 <= ny < grid.height and walk[ny * w + nx]:
            d = dist[ny * w + nx]
            if 0 <= d < best_d:
                best, best_d = (nx, ny), d
    extra = grid.extra_cost
    for dx, dy in _DIAGONALS:
        nx, ny = tx + dx, ty + dy
        if not (0 <= nx < w and 0 <= ny < grid.height):
            continue
        i1, i2 = ty * w + nx, ny * w + tx
        if not (walk[i1] and walk[i2]):
            continue                                   # would cut a corner
        if extra and (i1 in extra or i2 in extra):
            continue                                   # never cut a corner across a solid Bob wall tile
        d = dist[ny * w + nx]
        if 0 <= d < best_d:
            best, best_d = (nx, ny), d
    return best


def direction(field: Field | None, grid: Grid, x: float, y: float) -> tuple[float, float] | None:
    """Unit direction from (x, y) toward the center of its tile's arrow target. None if there is none."""
    nxt = next_tile(field, grid, math.floor(x), math.floor(y))
    if nxt is None:
        return None
    dx, dy = nxt[0] + 0.5 - x, nxt[1] + 0.5 - y
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return None
    return dx / d, dy / d


# ==================================================================================================
# Big-body field (plan §2.7, slice 22): bosses walk only on tiles with CLEARANCE >= BOSS_FIELD_CLEARANCE, the
# Chebyshev distance to the nearest blocked tile (2 = a free 3 x 3 box, which still joins all 11 rooms and the
# 3-wide Alchemy tunnel), so a ~2.5-tile body never wedges between pillars. Built from the map state's tile kinds
# (floor and open doors; closets, `+`, `O`, walls and closed doors are blocked) with bit-row erosion: fast enough to
# redo on every door change. The field is rooted at the nearest clearance-valid tile to the player (it never goes
# empty when the player hugs a wall or a pillar) and runs only while a boss is alive.
# ==================================================================================================
_BITS01 = bytes.maketrans(b"01", b"\x00\x01")


def walkable_bytes(kinds, ok) -> bytes:
    """Map tile kinds -> 1 / 0 per tile (1 = one of `ok`)."""
    table = bytes(1 if i in ok else 0 for i in range(256))
    return bytes(kinds).translate(table)


def clearance(walkable, width: int, height: int, cap: int) -> bytearray:
    """Per tile: the Chebyshev distance to the nearest non-walkable tile or the map edge (1 = walkable next to a
    blocked tile, 0 = blocked), capped at `cap`. Erosion on whole rows as Python ints (one bit per tile)."""
    w = width
    rows = []
    for y in range(height):
        row = bytes(walkable[y * w:(y + 1) * w])
        rows.append(int(row[::-1].translate(bytes.maketrans(b"\x00\x01", b"01")).decode() or "0", 2))
    total = [0] * height
    level = rows
    for _k in range(max(1, cap)):
        for y in range(height):
            bits = level[y]
            if bits:
                digits = format(bits, f"0{w}b")[::-1].encode().translate(_BITS01)
                total[y] += int.from_bytes(digits, "big")
        if _k == cap - 1:
            break
        h = [r & (r << 1) & (r >> 1) for r in level]
        level = [h[y] & (h[y - 1] if y > 0 else 0) & (h[y + 1] if y + 1 < height else 0) for y in range(height)]
        if not any(level):
            break
    out = bytearray()
    for y in range(height):
        out += total[y].to_bytes(w, "big")
    return out


def big_grid(state, min_clearance: int) -> tuple[Grid, bytearray]:
    """The big-body grid of the map state now (tiles with clearance >= min_clearance) and the clearance map.
    BOB_WALL tiles stay walkable here so bosses walk straight up to a Bob wall and smash it in one hit."""
    from mortui.world.mapstate import BOB_WALL, DOOR_OPEN, FLOOR
    walk = walkable_bytes(state.kinds, (FLOOR, DOOR_OPEN, BOB_WALL))
    clear = clearance(walk, state.width, state.height, min_clearance + 1)
    valid = bytes(clear).translate(bytes(1 if i >= min_clearance else 0 for i in range(256)))
    grid = Grid(state.width, state.height, valid)
    grid.revision = state.revision
    return grid, clear


def nearest_valid(grid: Grid, x: float, y: float, search: int) -> int | None:
    """The walkable tile of `grid` nearest to the point (x, y) within `search` tiles (Chebyshev), or None. Ties: the
    lower tile index (stable)."""
    tx, ty = math.floor(x), math.floor(y)
    if grid.is_walkable(tx, ty):
        return grid.index(tx, ty)
    best = None
    for r in range(1, search + 1):
        for ny in range(ty - r, ty + r + 1):
            for nx in range(tx - r, tx + r + 1):
                if max(abs(nx - tx), abs(ny - ty)) != r or not grid.is_walkable(nx, ny):
                    continue
                d = (nx + 0.5 - x) ** 2 + (ny + 0.5 - y) ** 2
                key = (d, grid.index(nx, ny))
                if best is None or key < best:
                    best = key
        if best is not None and math.sqrt(best[0]) <= r:      # nothing further out can be closer
            break
    return best[1] if best else None


class BigBody:
    """The big-body field's builder + its grid, rebuilt from the map whenever the map revision changes (between
    jobs, like Grid.sync)."""

    def __init__(self, state, min_clearance: int):
        self.state = state
        self.min_clearance = min_clearance
        grid, self.clear = big_grid(state, min_clearance)
        self.builder = Builder(grid)
        self.builder.before_start = self.sync
        self.rebuilds = 0
        self.rebuild_ms = 0.0

    @property
    def grid(self) -> Grid:
        return self.builder.grid

    def sync(self) -> None:
        if self.builder.grid.revision == self.state.revision:
            return
        t0 = time.perf_counter()
        self.builder.grid, self.clear = big_grid(self.state, self.min_clearance)
        self.rebuilds += 1
        self.rebuild_ms = (time.perf_counter() - t0) * 1000.0

    def root_for(self, x: float, y: float, search: int) -> int | None:
        if not self.builder.running():
            self.sync()
        return nearest_valid(self.builder.grid, x, y, search)

    def request(self, x: float, y: float, search: int) -> int | None:
        root = self.root_for(x, y, search)
        self.builder.request(root, self.state.revision)
        return root

    def valid_count(self) -> int:
        return sum(self.builder.grid.walkable)
