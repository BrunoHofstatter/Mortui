"""The Round 10 boss fight (doc 04 §9, §9.1; doc 02 §3 gates; doc 13 §13.11). Pure module: no pygame.

The fight is a small state machine in `world.boss` (Fight), stepped once per game step after the creatures:
    off      before round 10 (gates closed: their rules haven't fired)
    waiting  round 10 has begun: the `round_10` gate(s) opened with "The gates have fallen. The Ballroom awaits."
             Nothing spawns (the director's boss waves wait) until the player's center is BOSS_LOCKIN_DEPTH tiles
             past every gate inside the arena (the room the gates share).
    fight    lock-in: every gate slams; the director spawns only from the arena's barricades (`allowed_rooms`);
             the Spider Queen drops in (phase 1's summon); each phase start = its brood (egg sacs at brood spots,
             bursting after egg_time) + that phase's share of the round's counts (director wave n) + at phase 3 a Max
             Ammo at her position. The queen's HP lock (bosses/queen.py) makes phases start in order.
    dead     she died: the `round_10` gate opens; an `after_boss` gate opens once both rooms it joins are unlocked
             (now or when the Library is bought later); waves of phases that never started are dropped; her brood
             stays (and eggs still hatch). The round ends when every creature is dead (the director). Spiders never
             spawn again (a round check: balance.NO_SPIDERS_AFTER).
The big-body field (world.flow_big, world/flowfield.BigBody) exists only while she is alive.

Plain functions (the same for normal play, commands and scenarios): begin, lock_in, start_phase, set_hp, enter,
kill_queen, heaven_closed (slice 35's Heaven's TP asks it), update, debug_info. Events: "boss" (gates, lock-in,
drop / land / phase / summon / eggs / burst / max ammo / death / lines), "announce".
"""

from __future__ import annotations

import math

import balance
from mortui.bosses import queen as queen_mod
from mortui.data import texts
from mortui.world import flowfield
from mortui.world.mapstate import FLOOR

STATES = ("off", "waiting", "fight", "dead")


class Egg:
    """A brood egg sac on the floor: it swells for egg_time, then a spider of `key` comes out (doc 04 §9.1)."""
    __slots__ = ("id", "key", "x", "y", "born", "hatch_at", "phase", "hatched", "tries")

    def __init__(self, eid: int, key: str, x: float, y: float, born: float, hatch_at: float, phase: int):
        self.id = eid
        self.key = key
        self.x, self.y = x, y
        self.born = born
        self.hatch_at = hatch_at
        self.phase = phase
        self.hatched: float | None = None      # when it burst (the look keeps the shards for a moment)
        self.tries = 0

    @property
    def look(self) -> str:
        return balance.BROOD_EGG_LOOK

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def state(self) -> str:
        return "burst" if self.hatched is not None else "swell"

    def grow(self, now: float) -> float:
        """0..1 from appearing to bursting."""
        span = max(1e-6, self.hatch_at - self.born)
        return max(0.0, min(1.0, (now - self.born) / span))

    def debug_info(self, now: float) -> dict:
        return {"id": self.id, "key": self.key, "pos": (round(self.x, 2), round(self.y, 2)), "phase": self.phase,
                "state": self.state, "hatches in": round(max(0.0, self.hatch_at - now), 2)}


class Fight:
    def __init__(self, state):
        self.state = "off"
        self.key: str | None = None
        self.round = 0                          # the director round it belongs to
        self.queen: int | None = None           # creature id
        self.phase = 0
        self.phase_times: dict[int, float] = {}
        self.eggs: list[Egg] = []
        self.egg_serial = 0
        self.last_spots: list[tuple[float, float]] = []
        self.last_ring = 0.0
        self.boss_dead = False                  # for the `after_boss` gate rule, all match long
        self.lockin_at: float | None = None
        self.died_at: float | None = None
        self.gate_blocked_log = -1e9
        self.autoenter = False                  # test tools (`boss autoenter`, `boss aim`)
        self.aim = False
        self.arena = arena_room(state)
        self.gates = {did: obj.props.get("opens") for did, obj in sorted(state.doors.items()) if obj.type == "gate"}
        self.history: list[str] = []

    def debug_info(self, world) -> dict:
        info = {"fight": f"{self.state}" + (f" · round {self.round}" if self.round else "")
                + (f" · {self.key}" if self.key else ""),
                "arena": world.map.data.room_name(self.arena) if self.arena else "-"}
        gates = []
        for did, rule in self.gates.items():
            gates.append(f"#{did} {rule} {'OPEN' if world.map.door_open.get(did) else 'closed'}")
        info["gates"] = " · ".join(gates) or "-"
        q = queen(world)
        if q is not None:
            now = world.time
            b = q.bstats
            info["queen"] = (f"#{q.id} {q.state} {q.state_time:.1f} s · hp {round(q.hp, 1):g}/{q.max_hp:g} "
                             f"({q.hp / q.max_hp * 100:.0f}%) · phase {q.phase}/{len(b['phases'])}")
            info["lock"] = (f"line {q.line():g} HP" + (" · due" if q.phase_due else "")
                            + (f" · invulnerable {max(0.0, q.invuln_until - now):.1f} s" if q.invulnerable(now) else ""))
            info["mode"] = f"{q.mode} · {q.brood_alive} brood · steer {q.steer}"
        if self.eggs:
            waiting = [e for e in self.eggs if e.hatched is None]
            info["eggs"] = f"{len(waiting)} swelling" + (f", next in {min(e.hatch_at for e in waiting) - world.time:.1f} s"
                                                          if waiting else "")
        if self.last_spots:
            info["brood spots"] = f"{len(self.last_spots)} (ring <= {self.last_ring:g} tiles)"
        big = world.flow_big
        if big is not None:
            info["big field"] = (f"{big.valid_count()} valid tiles · {big.rebuilds} rebuild(s), {big.rebuild_ms:.1f} ms"
                                 + " · " + big.builder.debug_info()["field"])
        if self.history:
            info["history"] = "; ".join(self.history[-3:])
        return info


# ---- reading --------------------------------------------------------------------------------------
def arena_room(state) -> str | None:
    """The boss arena: the room every Ballroom gate joins (doc 02 §3)."""
    sets = [set(r for r in state.data.door_rooms(obj) if r) for obj in state.doors.values() if obj.type == "gate"]
    if not sets:
        return None
    shared = set.intersection(*sets)
    return sorted(shared)[0] if shared else None


def queen(world):
    """The fight's living (or dying) queen creature, or None."""
    f = world.boss
    if f.queen is None:
        return None
    for c in world.creatures:
        if c.id == f.queen:
            return c
    return None


def active(world) -> bool:
    return world.boss.state == "fight"


def heaven_closed(world) -> bool:
    """Heaven's TP (slice 35) is refused while the player is locked in with the boss (doc 12b §7)."""
    return world.boss.state == "fight"


def boss_row(world) -> dict | None:
    row = world.rounds.row
    if row is None or row.get("boss") not in balance.BOSSES:
        return None
    return row


def lockin_depth(world, p) -> float | None:
    """How far the player's center is past the nearest gate inside the arena (None if not on pure arena floor)."""
    f = world.boss
    if p is None or f.arena is None:
        return None
    rooms = world.map.rooms_at(math.floor(p.x), math.floor(p.y))
    if rooms != (f.arena,):
        return None
    from mortui.systems import doors
    ds = [doors.distance(world.map.doors[did], p.x, p.y) for did in f.gates]
    return min(ds) if ds else None


# ---- the fight ------------------------------------------------------------------------------------
def _log(world, text: str, **data) -> None:
    world.boss.history.append(f"{world.time:.1f} {text}")
    world.emit("boss", text, **data)


def begin(world) -> None:
    """Round 10 has begun: the `round_10` gates open with the message; the round waits for the player."""
    from mortui.systems import doors
    f = world.boss
    d = world.rounds
    f.state = "waiting"
    f.round = d.round
    f.key = (d.row or {}).get("boss")
    for did, rule in f.gates.items():
        if rule == "round_10":
            doors.set_open(world, did, True, source=f"round {d.round}")
    world.emit("announce", texts.ANNOUNCEMENTS["gates_open"], key="gates_open")
    _log(world, f"round {d.round}: the gates open; waiting for the player to step {balance.BOSS_LOCKIN_DEPTH:g} tiles "
                f"into the {world.map.data.room_name(f.arena)}", what="gates")


def _close_gates(world) -> bool:
    from mortui.systems import doors
    f = world.boss
    ok = True
    for did in f.gates:
        if not world.map.door_open.get(did):
            continue
        try:
            doors.set_open(world, did, False, source="lock-in")
        except ValueError as e:
            ok = False
            if world.time - f.gate_blocked_log >= balance.BOSS_GATE_RETRY_LOG:
                f.gate_blocked_log = world.time
                _log(world, f"lock-in waits: {e}", what="gate_blocked", gate=did)
    return ok


def lock_in(world) -> bool:
    """Both gates slam, the queen drops in (phase 1), the arena's barricades join. Returns False if a gate couldn't
    close yet (something stands in it: tried again next step)."""
    f = world.boss
    if not _close_gates(world):
        return False
    d = world.rounds
    f.state = "fight"
    f.lockin_at = world.time
    if f.key is None:
        f.key = queen_mod.KEY
    world.flow_big = flowfield.BigBody(world.map, balance.BOSS_FIELD_CLEARANCE)
    p = world.player
    x, y = drop_point(world, p.x, p.y)
    q = spawn_queen(world, x, y)
    d.allowed_rooms = {f.arena} if f.arena else None
    world.emit("announce", texts.ANNOUNCEMENTS["boss_queen"], key="boss_queen")
    _log(world, f"lock-in at {p.x:.1f},{p.y:.1f}: the gates slam, {q.name} drops at {q.x:.1f},{q.y:.1f}; spawns only "
                f"from the {world.map.data.room_name(f.arena)}", what="lockin", x=q.x, y=q.y)
    _phase_start(world, q, 1)
    return True


def drop_point(world, px: float, py: float) -> tuple[float, float]:
    """Her entrance spot: BOSS_DROP_DISTANCE from the player toward the arena's middle (never past it), on the nearest
    big-body-valid tile."""
    f = world.boss
    mid = world.map.data.room_label_points().get(f.arena, (px, py)) if f.arena else (px, py)
    dx, dy = mid[0] - px, mid[1] - py
    dist = math.hypot(dx, dy)
    step = min(dist, balance.BOSS_DROP_DISTANCE)
    x, y = (px + dx / dist * step, py + dy / dist * step) if dist > 1e-9 else (px, py)
    big = world.flow_big
    if big is not None:
        i = flowfield.nearest_valid(big.grid, x, y, balance.BOSS_FIELD_ROOT_SEARCH * 2)
        if i is not None:
            return i % big.grid.width + 0.5, i // big.grid.width + 0.5
    return x, y


def spawn_queen(world, x: float, y: float):
    """The boss creature (not through registry.spawn: no closet, no alive cap, no hidden scaling)."""
    f = world.boss
    q = queen_mod.Queen(world.next_id(), f.key or queen_mod.KEY, x, y, origin=f"round {f.round} boss",
                        difficulty=world.difficulty)
    p = world.player
    if p is not None:
        q.facing = math.atan2(p.y - q.y, p.x - q.x)
    q.state = "drop"
    q.invuln_until = world.time + balance.BOSS_PHASE_INVULN
    world.creatures.append(q)
    f.queen = q.id
    world.emit("spawn", f"{q.name} (boss) at {q.x:.2f},{q.y:.2f}, hp {q.max_hp:g}, from {q.origin}", target=q.id,
               look=q.look, key=q.key, barricade=None, shield=False, max_ammo=False)
    return q


def _phase_start(world, q, n: int) -> None:
    """Phase n begins: (the summon), its brood as egg sacs, the director's wave n, Max Ammo at max_ammo_phase."""
    f = world.boss
    d = world.rounds
    b = q.bstats
    now = world.time
    q.phase = n
    q.phase_due = False
    f.phase = n
    f.phase_times[n] = now
    if n > 1:
        q.state, q.state_time = "summon", 0.0
        q.windup_start, q.attack_kind = None, None
        q.vx = q.vy = 0.0
    q.invuln_until = now + balance.BOSS_PHASE_INVULN
    row = boss_row(world) or {}
    tables = (row.get("boss_waves") or {}).get(world.difficulty) or []
    brood = dict(tables[n - 1]) if n - 1 < len(tables) else {}
    lay_eggs(world, q, brood, n)
    d.boss_release(world.spawn_env, n)
    _log(world, f"phase {n}/{len(b['phases'])} at {q.hp:g} HP: summon {balance.BOSS_PHASE_INVULN:g} s, brood "
                f"{', '.join(f'{c} {k}' for k, c in brood.items()) or '-'}, barricade wave {n}", what="phase", phase=n,
         x=q.x, y=q.y)
    if n == b["max_ammo_phase"]:
        from mortui.systems import pickups
        pickups.drop_max_ammo(world, q.x, q.y, q.name)
        _log(world, f"phase {n}: {q.name} drops a Max Ammo", what="max_ammo", x=q.x, y=q.y)


def brood_candidates(world) -> list[tuple[int, float, float]]:
    """Walkable arena floor tiles (no walls, obstacles, closets; doors aren't arena floor): (index, center x, y)."""
    st = world.map
    f = world.boss
    w = st.width
    out = []
    for i, k in enumerate(st.kinds):
        if k == FLOOR and st.rooms[i] == (f.arena,):
            out.append((i, i % w + 0.5, i // w + 0.5))
    return out


def lay_eggs(world, q, brood: dict, phase: int) -> list[Egg]:
    f = world.boss
    keys = [k for k, c in brood.items() for _ in range(int(c))]
    if not keys:
        return []
    br = q.bstats["brood"]
    p = world.player
    cands = getattr(f, "_cands", None)
    if cands is None:
        cands = f._cands = brood_candidates(world)
    spots, ring = queen_mod.brood_spots(
        len(keys), (q.x, q.y), (p.x, p.y) if p is not None else None, cands, br["ring"], br["ring_max"],
        br["min_player"], br["spacing"], lambda pool: world.rng.choice("spawn", "brood spot", pool, key=lambda c: c[0]))
    if not spots:
        spots = [(-1, q.x, q.y)]
        _log(world, f"phase {phase}: no brood spot fits around {q.name}: the eggs go under her", what="spots_none")
    elif len(spots) < len(keys):
        _log(world, f"phase {phase}: only {len(spots)} brood spots fit within {ring:g} tiles for {len(keys)} spiders: "
                    "some share a spot", what="spots_short")
    f.last_spots = [(s[1], s[2]) for s in spots]
    f.last_ring = ring
    now = world.time
    made = []
    for i, key in enumerate(keys):
        s = spots[i % len(spots)]
        f.egg_serial += 1
        egg = Egg(f.egg_serial, key, s[1], s[2], now, now + br["egg_time"] + br["egg_stagger"] * i, phase)
        f.eggs.append(egg)
        made.append(egg)
    _log(world, f"phase {phase}: {len(made)} egg sac(s) around {q.name} (ring <= {ring:g} tiles)", what="eggs",
         phase=phase, n=len(made))
    return made


def _hatch(world) -> None:
    from mortui.creatures import registry
    f = world.boss
    if not f.eggs:
        return
    now = world.time
    d = world.rounds
    for egg in f.eggs:
        if egg.hatched is not None or now < egg.hatch_at - balance.TIME_EPSILON:
            continue
        try:
            c = registry.spawn(world, egg.key, egg.x, egg.y, origin=f"brood phase {egg.phase}",
                               tier=(d.hp_mult, d.dmg_mult))
        except ValueError as e:
            egg.tries += 1
            if egg.tries == 1:
                _log(world, f"egg #{egg.id} can't hatch yet: {e}", what="egg_wait", egg=egg.id)
            continue
        c.brood = True
        egg.hatched = now
        world.emit("boss", f"egg #{egg.id} bursts: {c.name}", what="burst", egg=egg.id, x=egg.x, y=egg.y,
                   creature=c.id)
    keep = now - balance.BROOD_BURST_TIME
    f.eggs[:] = [e for e in f.eggs if e.hatched is None or e.hatched > keep]


def _on_death(world, q) -> None:
    from mortui.systems import doors
    f = world.boss
    f.state = "dead"
    f.boss_dead = True
    f.died_at = world.time
    world.flow_big = None
    for did, rule in f.gates.items():
        if rule == "round_10":
            doors.set_open(world, did, True, source="boss dead")
    dropped = world.rounds.boss_dead(world.spawn_env)
    _log(world, f"{q.name if q is not None else 'the boss'} is dead: the gates open"
                + (f"; {dropped} creature(s) of phases that never started dropped" if dropped else ""), what="dead")
    gate_rules(world)


def gate_rules(world) -> None:
    """`after_boss` gates: open once the boss is dead AND both rooms the gate joins are unlocked (doc 02 §3)."""
    from mortui.systems import doors
    f = world.boss
    if not f.boss_dead:
        return
    for did, rule in f.gates.items():
        if rule != "after_boss" or world.map.door_open.get(did):
            continue
        rooms = [r for r in world.map.data.door_rooms(world.map.doors[did]) if r]
        if rooms and all(r in world.unlocked for r in rooms):
            doors.set_open(world, did, True, source="after boss")
            _log(world, f"gate #{did} opens: the boss is dead and its rooms are unlocked", what="gate_after", gate=did)


def update(world, dt: float) -> None:
    """Once per step, after the creatures."""
    f = world.boss
    d = world.rounds
    p = world.player
    if f.state == "off" and d.phase == "waves" and boss_row(world) is not None and f.round != d.round:
        begin(world)
    if f.state == "waiting":
        if f.autoenter and p is not None:
            depth = lockin_depth(world, p)
            if depth is None or depth < balance.BOSS_LOCKIN_DEPTH:
                enter(world)
        depth = lockin_depth(world, p)
        if depth is not None and depth >= balance.BOSS_LOCKIN_DEPTH:
            lock_in(world)
    elif f.state == "fight":
        q = queen(world)
        if q is None or q.dead:
            _on_death(world, q)
        else:
            if q.phase_due and q.state != "summon":
                _phase_start(world, q, q.phase + 1)
            if f.aim and p is not None:
                p.forced_aim = (q.x, q.y)
            if world.flow_big is not None and p is not None:
                world.flow_big.request(p.x, p.y, balance.BOSS_FIELD_ROOT_SEARCH)
    _hatch(world)
    if f.boss_dead:
        gate_rules(world)


# ---- test tools (doc 13 §13.11) -------------------------------------------------------------------
def enter(world) -> tuple[float, float]:
    """`boss enter`: put the player BOSS_ENTER_DEPTH tiles past an open gate (or any gate) inside the arena."""
    from mortui.systems import player as player_sys
    f = world.boss
    st = world.map
    gates = [did for did in f.gates if st.door_open.get(did)] or list(f.gates)
    if not gates or f.arena is None:
        raise ValueError("no Ballroom gate on this map")
    obj = st.doors[gates[0]]
    cx, cy = obj.center
    mid = st.data.room_label_points().get(f.arena, (cx, cy))
    dx, dy = mid[0] - cx, mid[1] - cy
    dist = math.hypot(dx, dy) or 1.0
    x, y = cx + dx / dist * balance.BOSS_ENTER_DEPTH, cy + dy / dist * balance.BOSS_ENTER_DEPTH
    return player_sys.teleport(world, world.player, x, y)


def start_now(world) -> None:
    """`boss start`: round 10's gates rule fires now if needed, the player is put inside, the lock-in happens."""
    d = world.rounds
    if boss_row(world) is None:
        raise ValueError("no built boss in this round ('round 10' first)")
    f = world.boss
    if f.state == "off":
        if d.phase in ("grace", "break"):
            d.skip_break()                           # the director begins the round on its next step
        begin(world)
    if f.state != "waiting":
        raise ValueError(f"the fight is already {f.state}")
    depth = lockin_depth(world, world.player)
    if depth is None or depth < balance.BOSS_LOCKIN_DEPTH:
        enter(world)
    if not lock_in(world):
        raise ValueError("a gate can't close yet (something stands in it)")


def set_phase(world, n: int) -> None:
    """`boss phase <n>`: jump to phase n through its real start; earlier phases that never started are skipped (their
    brood and barricade share too)."""
    q = queen(world)
    if q is None or q.dead:
        raise ValueError("no queen alive ('boss start' first)")
    phases = q.bstats["phases"]
    if not 1 <= n <= len(phases):
        raise ValueError(f"phase must be 1-{len(phases)}")
    if n <= q.phase:
        raise ValueError(f"she is already in phase {q.phase} (phases only go forward)")
    world.rounds.boss_release(world.spawn_env, n - 1, skip_before=True)
    q.hp = q.max_hp * phases[n - 1]
    q.phase = n - 1
    _phase_start(world, q, n)


def set_hp(world, percent: float) -> float:
    """`boss hp <percent>`: set her HP, never below the HP lock line (reaching it starts the next phase)."""
    q = queen(world)
    if q is None or q.dead:
        raise ValueError("no queen alive")
    want = max(0.0, min(q.max_hp, q.max_hp * percent / 100.0))
    line = q.line()
    q.hp = max(want, line)
    if line > 0 and q.hp <= line + 1e-9:
        q.phase_due = True
    if q.hp <= 0:
        from mortui.creatures import registry
        registry.kill(world, q, "boss hp")
    return q.hp


def force_attack(world, kind: str) -> None:
    q = queen(world)
    if q is None or q.dead:
        raise ValueError("no queen alive")
    q.forced_attack = kind


def kill_queen(world) -> bool:
    from mortui.creatures import registry
    q = queen(world)
    if q is None or q.dead:
        return False
    return registry.kill(world, q, "boss kill")


def refresh(world, changed: list[str]) -> None:
    """F5: BOSSES changed: her max HP follows (keeping the HP fraction)."""
    if "BOSSES" not in changed:
        return
    q = queen(world)
    if q is None or q.dead or q.key not in balance.BOSSES:
        return
    new_max = float(balance.BOSSES[q.key]["hp"][q.difficulty])
    if new_max != q.max_hp:
        q.hp = q.hp / q.max_hp * new_max
        q.max_hp = new_max
        world.emit("dev", f"BOSSES changed: {q.name} max HP {new_max:g}")


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, FLOAT, INT, ONOFF, REST, Arg, CommandError

    def world_of(ctx):
        return ctx.require_world()

    def boss_(ctx):
        world = world_of(ctx)
        return [f"{k}: {v}" for k, v in world.boss.debug_info(world).items()]

    def run(fn, *a):
        try:
            return fn(*a)
        except ValueError as e:
            raise CommandError(f"{str(e)[:1].upper()}{str(e)[1:]}.") from None

    def phase(ctx, n):
        world = world_of(ctx)
        run(set_phase, world, n)
        q = queen(world)
        return f"Phase {n} started: {q.name} at {q.hp:g} HP, summoning ({balance.BOSS_PHASE_INVULN:g} s invulnerable)."

    def hp(ctx, percent):
        world = world_of(ctx)
        v = run(set_hp, world, percent)
        q = queen(world)
        note = " (held at the HP lock line: the next phase starts)" if q is not None and q.phase_due else ""
        return f"Boss HP {v:g}{note}."

    def attack(ctx, kind):
        if kind not in queen_mod.ATTACKS:
            raise CommandError(f"{kind} is a Round 20 blob attack (slice 41): the Spider Queen has web and bite.")
        world = world_of(ctx)
        run(force_attack, world, kind)
        return f"Her next attack is the {kind} (as soon as it can reach you)."

    def start(ctx):
        world = world_of(ctx)
        run(start_now, world)
        return "Locked in: the gates slam, the Spider Queen drops."

    def enter_(ctx):
        world = world_of(ctx)
        x, y = run(enter, world)
        return f"Teleported into the arena: {x:.1f},{y:.1f}."

    def toggle(name, about):
        def fn(ctx, state=None):
            world = world_of(ctx)
            f = world.boss
            value = (not getattr(f, name)) if state is None else state == "on"
            setattr(f, name, value)
            if name == "aim" and not value and world.player is not None:
                world.player.forced_aim = None
            ctx.emit("dev", f"boss {name} {'on' if value else 'off'}")
            return f"boss {name} {'on' if value else 'off'}: {about}."
        return fn

    def kill_(ctx):
        world = world_of(ctx)
        if not kill_queen(world):
            raise CommandError("No queen alive.")
        return "The Spider Queen is dead (dev kill, no coins)."

    def expect(ctx, what):
        """Test tool (automation): an `error` event unless the fight is there (state, phase, a gate open / closed)."""
        from mortui.systems import doors
        world = world_of(ctx)
        f = world.boss
        words = what.lower().split()
        q = queen(world)
        if len(words) == 1 and words[0] in STATES:
            ok, now = f.state == words[0], f"fight {f.state}"
        elif len(words) == 2 and words[0] == "phase" and words[1].isdigit():
            ok, now = q is not None and q.phase == int(words[1]), f"phase {q.phase if q is not None else '-'}"
        elif len(words) == 3 and words[0] == "gate" and words[2] in ("open", "closed"):
            try:
                ids = doors.find(world, words[1], "gate")
            except ValueError as e:
                raise CommandError(f"{e}.") from None
            is_open = world.map.door_open.get(ids[0])
            ok, now = is_open == (words[2] == "open"), f"gate {words[1]} {'open' if is_open else 'closed'}"
        else:
            raise CommandError("Expected a state (off / waiting / fight / dead), phase <n> or gate <room> open|closed.")
        if not ok:
            ctx.emit("error", f"boss expect {what}: FAILED ({now})")
            raise CommandError(f"Expected {what}, but {now}.")
        return f"As expected: {what}."

    reg.add("boss expect", expect, args=[Arg("what", REST, help="off|waiting|fight|dead · phase <n> · gate <room> "
                                                                "open|closed")],
            help="test tool: an error (automation fails) unless the fight is there", example="boss expect gate library closed")
    reg.add("boss", boss_, help="the boss fight: state, gates, the queen's phase / HP lock / mode, eggs, big field")
    reg.add("boss phase", phase, args=[Arg("n", INT, help="1-4")],
            help="jump to phase n through its real start (summon, brood, its barricade wave, Max Ammo at 3)",
            example="boss phase 3")
    reg.add("boss hp", hp, args=[Arg("percent", FLOAT, check=lambda v: None if 0 <= v <= 100 else "must be 0-100")],
            help="set the boss's HP in percent (the HP lock holds it at the next phase line)", example="boss hp 60")
    reg.add("boss attack", attack, args=[Arg("kind", CHOICE, choices=["web", "bite", "line", "explosion", "pull"])],
            help="force the boss's next attack (Queen: web | bite)", example="boss attack web")
    reg.add("boss start", start, help="round 10's fight now: gates open, you're put inside, lock-in, the queen drops")
    reg.add("boss enter", enter_, help="test tool: teleport into the arena past the gate")
    reg.add("boss autoenter", toggle("autoenter", "the player is put into the arena when the gates open (rounds_sim)"),
            args=[Arg("state", ONOFF, optional=True)], help="test tool: walk into the arena by itself when it opens")
    reg.add("boss aim", toggle("aim", "your aim follows the boss"), args=[Arg("state", ONOFF, optional=True)],
            help="test tool: aim at the boss every step (automation)")
    reg.add("boss kill", kill_, help="kill the boss (dev, no coins)")
