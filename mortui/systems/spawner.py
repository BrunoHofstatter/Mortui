"""Spawning for the round director (doc 04 §3) on the real World. Pure module: no pygame.

`WorldEnv` is the director's window onto the match (systems/rounds.py lists what it needs): walking
distances from the ground flow field to every barricade's FRONT tiles (the smallest counts; a closed door
is a wall in the field, so a locked room's barricades are never reachable), closet space, spawning inside
a closet with the round's hidden scaling, creature states, the `spawn` rng stream.

`update(world, dt)` runs once per game step after the creatures: the `autokill` test tool, then the director.
`autokill on` (test tool, not a bot): every creature outside a barricade is killed at once through the real
damage path (combat.hit_creature, so the kill pays its coins like a Pistol would).
"""

from __future__ import annotations

import balance
from mortui.systems import barricades as bar
from mortui.systems import combat
from mortui.world import flowfield

AUTOKILL_SOURCE = "autokill"


class WorldEnv:
    def __init__(self, world):
        self.world = world
        self._dist_cache: tuple | None = None       # (field serial, list)

    # ---- the flow field ---------------------------------------------------------------------------
    def field_ready(self) -> bool:
        return field_ready(self.world)

    def barricade_dists(self) -> list[tuple[int, int]]:
        return barricade_dists(self.world)

    # ---- closets ------------------------------------------------------------------------------------
    def free_slots(self, bid: int) -> int:
        b = self.world.barricades.get(bid)
        return bar.free_slots(self.world, b) if b is not None else 0

    def need(self, key: str) -> int:
        return bar.need_of(key)

    def spawn(self, entry, bid: int, hp_mult: float, dmg_mult: float, origin: str) -> int | None:
        try:
            c = bar.spawn_in_closet(self.world, entry.key, bid, origin=origin, tier=(hp_mult, dmg_mult),
                                    shield=getattr(entry, "shield", False), max_ammo=getattr(entry, "carrier", False))
        except ValueError as e:
            self.world.emit("round", f"{entry.label} can't spawn at #{bid} yet: {e}", what="spawn_wait")
            return None
        return c.id

    # ---- creatures ----------------------------------------------------------------------------------
    def statuses(self) -> dict[int, str]:
        out = {}
        for c in self.world.creatures:
            if c.family == "dummy":
                continue
            out[c.id] = "dead" if c.dead else ("closet" if c.barricade is not None else "alive")
        return out

    def alive_count(self) -> int:
        return sum(1 for c in self.world.creatures if not c.dead and c.family != "dummy")

    def cap_count(self) -> int:
        """What the alive cap counts: not the boss, not her brood (doc 04 §9.1)."""
        return sum(1 for c in self.world.creatures if not c.dead and c.family != "dummy"
                   and not getattr(c, "boss", False) and not getattr(c, "brood", False)
                   and not getattr(c, "dropped", False))

    def barricade_room(self, bid: int) -> str | None:
        obj = self.world.map.barricades.get(bid)
        return self.world.map.data.object_room(obj) if obj is not None else None

    def kill_all(self) -> int:
        from mortui.creatures import registry
        return registry.killall(self.world, "endround", closets=True)

    def kill_coins(self) -> float:
        return self.world.wallet.totals.get("hit", 0.0)

    # ---- randomness and events ----------------------------------------------------------------------
    def draw(self, pool, weight):
        return self.world.rng.weighted("spawn", "extra barricade", pool, weight, key=lambda c: c[0])

    def shuffle(self, items):
        return self.world.rng.shuffle("spawn", "wave creatures", items, key=lambda e: e.id)

    def sample(self, items, k):
        return self.world.rng.sample("spawn", "shield owners", items, k, key=lambda e: e.id)

    def choice(self, items):
        return self.world.rng.choice("spawn", "max ammo carrier", items, key=lambda e: e.id)

    def emit(self, kind: str, text: str, **data):
        return self.world.emit(kind, text, **data)


def spawn_flow(world):
    """The plain walking-distance field for spawn eligibility (doc 04 §3.1): ignores Bob's wall cost."""
    bob_st = getattr(world, "bob", None)
    if bob_st is not None and bob_st.wall is not None:
        return world.flow_plain
    return world.flow


def field_ready(world) -> bool:
    """A finished field of the current map whose root is within SPAWN_FIELD_ROOT_SLACK tiles of the player."""
    flow = spawn_flow(world)
    f = flow.field
    p = world.player
    if f is None or p is None or f.revision != world.map.revision:
        return False
    w = flow.grid.width
    root = flow.grid.root_for(p.x, p.y)
    if root is None:
        return False
    return max(abs(f.root % w - root % w), abs(f.root // w - root // w)) <= balance.SPAWN_FIELD_ROOT_SLACK


def barricade_dists(world) -> list[tuple[int, int]]:
    """(id, walking distance) of every barricade whose front tiles the finished plain field reaches."""
    flow = spawn_flow(world)
    f = flow.field
    if f is None:
        return []
    grid = flow.grid
    out = []
    for bid in sorted(world.barricades):
        b = world.barricades[bid]
        best = -1
        for tx, ty in b.front:
            d = flowfield.distance(f, grid, tx, ty)
            if d >= 0 and (best < 0 or d < best):
                best = d
        if best >= 0:
            out.append((bid, best))
    return out


def autokill(world) -> int:
    """Every living creature outside a barricade dies through the real damage path (it pays its coins). A boss takes
    the same hit (its HP lock holds it at each phase line, so it takes a few steps); `autokill noboss` spares it."""
    n = 0
    for c in list(world.creatures):
        if c.dead or c.family == "dummy" or c.barricade is not None:
            continue
        if world.autokill == "noboss" and getattr(c, "boss", False):
            continue
        combat.hit_creature(world, c, combat.CreatureHit(c.hp, AUTOKILL_SOURCE))
        n += 1
    return n


def update(world, dt: float) -> None:
    if world.autokill:
        autokill(world)
    world.rounds.update(world.spawn_env, dt)


# ---- commands (doc 13 §13.3) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, INT, ONOFF, REST, Arg, CommandError
    from mortui.systems import rounds

    def director(ctx):
        world = ctx.require_world()
        return world, world.rounds

    def round_numbers():
        return list(balance.ROUNDS) if isinstance(balance.ROUNDS, dict) else []

    def round_ok(v):
        nums = round_numbers()
        return None if v in nums else f"must be a round {min(nums)}-{max(nums)}"

    def round_(ctx, n=None):
        world, d = director(ctx)
        if n is None:
            if d.phase == "off":
                return "No round running ('round <n>' starts one; normal play starts round 1 by itself)."
            return [f"{k}: {v}" for k, v in d.debug_info().items()]
        try:
            d.start_round(world.spawn_env, n)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return (f"Round {n} ({world.difficulty}): {len(d.entries)} creatures in {len(d.waves)} waves, "
                f"{d.phase} {d.time_left():g} s first ('skipbreak' starts it now).")

    def pause(ctx):
        _world, d = director(ctx)
        d.set_paused(True)
        ctx.emit("round", "round director paused", what="pause")
        return "Round director paused: no timers, no spawns ('rounds resume')."

    def resume(ctx):
        _world, d = director(ctx)
        d.set_paused(False)
        ctx.emit("round", "round director resumed", what="resume")
        return "Round director running."

    def nextwave(ctx):
        _world, d = director(ctx)
        phase = d.phase
        if not d.request_next_wave():
            raise CommandError(f"No wave left to start (phase {d.phase}, wave {d.next_wave}/{len(d.waves)}).")
        if phase in ("grace", "break"):
            return f"The {phase} is over: round {d.round} starts now."
        return f"Wave {d.next_wave + 1}/{len(d.waves)} starts now (once the flow field is current)."

    def skipbreak(ctx):
        _world, d = director(ctx)
        if not d.skip_break():
            raise CommandError(f"No grace / break running (phase {d.phase}).")
        return f"Round {d.round} starts now."

    def endround(ctx):
        world, d = director(ctx)
        killed = d.end_round(world.spawn_env)
        if killed < 0:
            raise CommandError(f"No round is being played (phase {d.phase}).")
        return f"Round {d.round} ended: {killed} creature(s) killed (no coins), queues cleared."

    def maxalive(ctx, value):
        _world, d = director(ctx)
        if value == "off":
            d.max_alive_override = None
            return f"Alive cap back to the round's: {d.cap()}."
        d.max_alive_override = int(value)
        return f"Alive cap {d.cap()} (test override; 'maxalive off' for the round's)."

    def maxalive_ok(v):
        return None if v == "off" or (v.isdigit() and int(v) >= 1) else "needs a whole number >= 1, or off"

    def plan(ctx, which=None, difficulty="both"):
        if which is None:
            _world, d = director(ctx)
            if not d.entries:
                raise CommandError("No round planned: 'plan <n>' shows any round, 'round <n>' starts one.")
            return [f"round {d.round} ({d.difficulty}), live:"] + rounds.live_lines(d, len(d.entries))
        diffs = ("easy", "hard") if difficulty == "both" else (difficulty,)
        out = []
        for n in parse_rounds(which):
            for diff in diffs:
                out += rounds.plan_lines(n, diff)
        return out

    def which_ok(v):
        try:
            parse_rounds(v)
        except ValueError as e:
            return str(e)
        return None

    def autokill_(ctx, state=None):
        world = ctx.require_world()
        if state == "noboss":
            world.autokill = "noboss"
        else:
            world.autokill = (not world.autokill) if state is None else state == "on"
        spared = " (bosses spared)" if world.autokill == "noboss" else ""
        ctx.emit("dev", f"autokill {'on' if world.autokill else 'off'}{spared}")
        return (f"Autokill on{spared}: every creature that leaves its closet is killed (real damage path, coins paid)."
                if world.autokill else "Autokill off.")

    def expect(ctx, what):
        """Test tool: a failed expectation is an `error` event, so an automated run fails (exit code 1).
        Evaluates against the live director or the frozen DirectorSnapshot on StatsScene (pure: no pygame)."""
        words = what.split()
        scene = getattr(ctx, "scene", None)
        world = getattr(scene, "world", None)
        if world is not None:
            d = world.rounds
            phase, rnd, cleared = d.phase, d.round, [int(h["round"]) for h in d.history]
        else:
            summary = getattr(scene, "summary", None)
            snap = getattr(summary, "director", None)
            if snap is None:
                ctx.emit("error", f"rounds expect {what}: FAILED (no match or stats summary)")
                raise CommandError("No match is running.")
            phase, rnd, cleared = snap.phase, snap.round, list(snap.cleared)
        if words == ["won"]:
            ok, text = phase == "won", f"phase {phase}, round {rnd}"
        elif words[0] == "cleared":
            ok, text = int(words[1]) in cleared, f"cleared {cleared or 'none'}"
        else:
            ok, text = rnd == int(words[1]), f"round {rnd} ({phase})"
        if not ok:
            ctx.emit("error", f"rounds expect {what}: FAILED ({text})")
            raise CommandError(f"Expected {what}, but {text}.")
        return f"As expected: {what}."

    def expect_ok(v):
        w = v.split()
        if w == ["won"] or (len(w) == 2 and w[0] in ("round", "cleared") and w[1].isdigit()):
            return None
        return "expected won, round <n> or cleared <n>"

    reg.add("round", round_, args=[Arg("n", INT, optional=True, check=round_ok, help="round number")],
            help="show the round director, or start round n through the real round start (grace or break first)",
            example="round 1")
    reg.add("rounds pause", pause, help="stop the round director (timers, spawns)")
    reg.add("rounds resume", resume, help="run the round director again")
    reg.add("rounds expect", expect, args=[Arg("what", REST, check=expect_ok, help="won · round <n> · cleared <n>")],
            help="test tool: an error (automation fails) unless the director got there", example="rounds expect won")
    reg.add("nextwave", nextwave, help="start the next wave now (in a grace / break: start the round)")
    reg.add("skipbreak", skipbreak, help="end the grace / break before a round now")
    reg.add("endround", endround, help="kill everything (closets too, no coins), clear the queues, end the round")
    reg.add("maxalive", maxalive, args=[Arg("value", "str", check=maxalive_ok, help="a whole number, or off")],
            help="override the alive cap (test)", example="maxalive 10")
    reg.add("plan", plan, args=[Arg("which", "str", optional=True, check=which_ok, help="n, a..b or all"),
                                Arg("difficulty", CHOICE, optional=True, default="both",
                                    choices=["easy", "hard", "both"])],
            help="a round's expanded wave plan without playing it (no round given: the live plan)",
            example="plan 1..20")
    reg.add("autokill", autokill_, args=[Arg("state", CHOICE, optional=True, choices=["on", "off", "noboss"])],
            help="test tool: creatures that leave their closet die at once through the real damage path")


def parse_rounds(text: str) -> list[int]:
    """`7`, `3..5`, `all` -> round numbers. Raises ValueError."""
    nums = sorted(balance.ROUNDS) if isinstance(balance.ROUNDS, dict) else []
    t = text.strip().lower()
    if t == "all":
        return nums
    if ".." in t:
        a, _, b = t.partition("..")
        if a.isdigit() and b.isdigit() and int(a) in nums and int(b) in nums and int(a) <= int(b):
            return [n for n in nums if int(a) <= n <= int(b)]
        raise ValueError(f"expected a..b with rounds {nums[0]}-{nums[-1]}")
    if t.isdigit() and int(t) in nums:
        return [int(t)]
    raise ValueError(f"expected a round {nums[0]}-{nums[-1]}, a..b or all")


def refresh(world, changed: list[str]) -> None:
    """F5 (balance reload). The round row was copied at round start: ROUNDS changes play from the next round.
    New SCALING_TIERS re-scale this round's living creatures at once (they keep their HP fraction)."""
    from mortui.systems import roundplan as rp
    d = world.rounds
    if "ROUNDS" in changed and d.phase != "off":
        world.emit("dev", f"ROUNDS changed: the new values play from the next round start (round {d.round} keeps its plan)")
    if "SCALING_TIERS" in changed and d.tier:
        d.hp_mult, d.dmg_mult = rp.tier_mults(balance.SCALING_TIERS, d.tier, d.difficulty)
        ids = {e.creature for e in d.entries if e.creature is not None}
        n = 0
        for c in world.creatures:
            if c.id in ids and not c.dead:
                c.set_tier(d.hp_mult, d.dmg_mult)
                n += 1
        world.emit("dev", f"SCALING_TIERS changed: round {d.round} now hp x{d.hp_mult:g}, dmg x{d.dmg_mult:g} "
                          f"({n} living creature(s) re-scaled)")
