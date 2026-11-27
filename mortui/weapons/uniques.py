"""The unique upgrades of slice 27 (doc 05 §6.3-§6.5): Shotgun, Sniper, Rifle, Rainbow Rifle. Pure module: no pygame.

A weapon's effective stats (weapons/upgrades.level_stats) carry `uniques`: the unique effects bought so far, in order.
Some are plain data in the U2 row (Shotgun `pellets` 10, Sniper `pierce` 3, Rifle `fire_interval`); the rest live here:
- Shotgun U3 GLANCING STUN: after a blast, a creature that is still alive after 1..SHOTGUN_STUN_MAX_PELLETS of its pellets
  LANDED (an Energy Shield's absorbed pellets don't count) is stunned SHOTGUN_STUN_TIME (systems/status.stun: bosses and
  dummies are immune).
- Sniper U3 HEADSHOT: a hit whose ray passes within SNIPER_CRIT_ZONE x the creature's radius of its center is a crit,
  x SNIPER_CRIT_MULT damage. Every pierced creature is checked on its own. An absorbed hit is no crit. Coins follow the
  HP removed like every hit (combat.hit_creature).
- Rifle U3 LONE TARGET: damage x (1 + max(0, RIFLE_LONE_BONUS - RIFLE_LONE_PER_NEIGHBOR x n)); n = the other living
  creatures (not inside a closet) whose center is within RIFLE_LONE_RADIUS of the target's center (plan §9 #32).
- Rainbow U2 / U3 TRAILS: every burst of the gun is counted (Gun.bursts). Burst n lays a SLOW trail when
  n % RAINBOW_TRAIL_EVERY == 0 (U2) and a SPEED trail when n % RAINBOW_TRAIL_EVERY == RAINBOW_SPEED_TRAIL_OFFSET (U3).
  The trail follows the burst's FIRST bullet: from the player's center to where that bullet stopped (first hit, wall or
  range), RAINBOW_TRAIL_WIDTH wide, RAINBOW_TRAIL_TIME long (plan §9 #33). Every step (`update`, before the player
  moves): a creature touching a slow trail (its circle reaches the strip) is slowed RAINBOW_SLOW (status slows: the
  strongest counts, held RAINBOW_SLOW_LINGER after it leaves; bosses immune); the player touching a speed trail gets
  RAINBOW_SPEED_BONUS for RAINBOW_SPEED_TIME, restarted while touching (`speed_bonuses`, added like every bonus).

Plain functions: has, ray_offset, is_crit, lone_mult, lone_neighbors, hit_mult, glancing, trail_kind, seg_dist,
touches, lay, update, speed_bonuses, clear_trails. Counters for the checks live in `world.unique_counts`.
"""

from __future__ import annotations

import math

import balance

MORE_PELLETS, GLANCING_STUN = "more_pellets", "glancing_stun"
PIERCE_MORE, HEADSHOT = "pierce_more", "headshot"
FASTER_FIRE, LONE_TARGET = "faster_fire", "lone_target"
SLOW_TRAIL, SPEED_TRAIL = "slow_trail", "speed_trail"
BUILT = frozenset({MORE_PELLETS, GLANCING_STUN, PIERCE_MORE, HEADSHOT, FASTER_FIRE, LONE_TARGET, SLOW_TRAIL,
                   SPEED_TRAIL})

SLOW_SOURCE = "slow trail"              # the status slow's source name (one per creature, strongest counts)
COUNTS = ("crits", "stuns", "trails_slow", "trails_speed", "boosts")


def new_counts() -> dict:
    return {k: 0 for k in COUNTS}


def has(stats: dict, name: str) -> bool:
    return name in stats.get("uniques", ())


# ---- Sniper U3: the headshot ------------------------------------------------------------------------------
def ray_offset(x0: float, y0: float, angle: float, cx: float, cy: float) -> float:
    """How far the point (cx, cy) is from the ray's line (tiles): the shot's distance to the creature's center."""
    dx, dy = math.cos(angle), math.sin(angle)
    return abs((cx - x0) * dy - (cy - y0) * dx)


def is_crit(offset: float, radius: float) -> bool:
    """A headshot: the ray passes within SNIPER_CRIT_ZONE x radius of the center."""
    return offset <= balance.SNIPER_CRIT_ZONE * radius + 1e-9


# ---- Rifle U3: the lone target ----------------------------------------------------------------------------
def lone_mult(neighbors: int) -> float:
    """1 + the lone-target bonus with `neighbors` other creatures near the target (never below 1)."""
    return 1.0 + max(0.0, balance.RIFLE_LONE_BONUS - balance.RIFLE_LONE_PER_NEIGHBOR * max(0, int(neighbors)))


def lone_list(candidates, target) -> list:
    """The other living creatures (not in a closet) whose center is within RIFLE_LONE_RADIUS of the target's center."""
    r2 = balance.RIFLE_LONE_RADIUS ** 2
    return [c for c in candidates if c is not target and not c.dead and not getattr(c, "in_closet", False)
            and (c.x - target.x) ** 2 + (c.y - target.y) ** 2 <= r2 + 1e-9]


def lone_neighbors(candidates, target) -> int:
    return len(lone_list(candidates, target))


def lone_near(world, target) -> list:
    """The neighbors that count against the lone-target bonus (spatial hash: never every creature)."""
    return lone_list(world.spatial.query(target.x, target.y, balance.RIFLE_LONE_RADIUS), target)


def lone_count(world, target) -> int:
    return len(lone_near(world, target))


# ---- the per-hit multiplier (hitscan.apply asks) ----------------------------------------------------------
def hit_mult(world, stats: dict, c, x0: float, y0: float, angle: float) -> tuple[float, str, bool]:
    """(damage multiplier, log note, crit) for one gun hit on creature `c` by a ray from (x0, y0) along `angle`."""
    mult, notes, crit = 1.0, [], False
    if has(stats, HEADSHOT):
        off = ray_offset(x0, y0, angle, c.x, c.y)
        if is_crit(off, c.hitbox):
            crit = True
            mult *= balance.SNIPER_CRIT_MULT
            notes.append(f"CRIT x{balance.SNIPER_CRIT_MULT:g} ({off / c.hitbox:.2f} r off center)")
    if has(stats, LONE_TARGET):
        n = lone_count(world, c)
        m = lone_mult(n)
        mult *= m
        notes.append(f"lone target +{(m - 1) * 100:.0f}% ({n} near)")
    return mult, ", ".join(notes), crit


# ---- Shotgun U3: the glancing stun ------------------------------------------------------------------------
def glancing(landed: list[dict]) -> dict[int, int]:
    """Creature id -> pellets of ONE blast that landed on it (absorbed ones don't count) for the ids that get the
    glancing stun: 1..SHOTGUN_STUN_MAX_PELLETS landed and the last one didn't kill it."""
    count: dict[int, int] = {}
    killed: set[int] = set()
    for h in landed:
        if h.get("absorbed"):
            continue
        count[h["target"]] = count.get(h["target"], 0) + 1
        if h.get("killed"):
            killed.add(h["target"])
    return {cid: n for cid, n in sorted(count.items())
            if 1 <= n <= balance.SHOTGUN_STUN_MAX_PELLETS and cid not in killed}


# ---- Rainbow U2 / U3: the trails --------------------------------------------------------------------------
def trail_kind(burst_no: int, stats: dict) -> str | None:
    """The trail burst number `burst_no` (1 = the gun's first) lays: "slow", "speed" or None."""
    every = balance.RAINBOW_TRAIL_EVERY
    if burst_no <= 0:
        return None
    if has(stats, SLOW_TRAIL) and burst_no % every == 0:
        return "slow"
    if has(stats, SPEED_TRAIL) and burst_no % every == balance.RAINBOW_SPEED_TRAIL_OFFSET % every:
        return "speed"
    return None


def next_trail(bursts: int, stats: dict) -> tuple[str, int] | None:
    """(kind, bursts until it) of the next trail after `bursts` bursts; None without trail upgrades."""
    for k in range(1, balance.RAINBOW_TRAIL_EVERY + 1):
        kind = trail_kind(bursts + k, stats)
        if kind:
            return kind, k
    return None


class Trail:
    """One Rainbow trail on the floor: a strip from (x0, y0) to (x1, y1)."""
    __slots__ = ("id", "kind", "x0", "y0", "x1", "y1", "born", "until", "source")

    def __init__(self, tid: int, kind: str, x0: float, y0: float, x1: float, y1: float, born: float, source: str):
        self.id = tid
        self.kind = kind
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.born = born
        self.until = born + balance.RAINBOW_TRAIL_TIME
        self.source = source

    @property
    def look(self) -> str:
        return f"trail_{self.kind}"

    @property
    def state(self) -> str:
        return self.kind

    @property
    def position(self) -> tuple[float, float]:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    @property
    def hitbox(self) -> float:
        return balance.RAINBOW_TRAIL_WIDTH / 2

    @property
    def length(self) -> float:
        return math.hypot(self.x1 - self.x0, self.y1 - self.y0)

    def alive(self, now: float) -> bool:
        return now < self.until - balance.TIME_EPSILON

    def debug_info(self, now: float) -> dict:
        return {"id": self.id, "kind": self.kind, "from": (round(self.x0, 2), round(self.y0, 2)),
                "to": (round(self.x1, 2), round(self.y1, 2)), "length": round(self.length, 2),
                "left": round(max(0.0, self.until - now), 2), "source": self.source}


def seg_dist(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> float:
    """Distance from a point to a segment."""
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L2))
    return math.hypot(px - (x0 + dx * t), py - (y0 + dy * t))


def touches(t: Trail, x: float, y: float, r: float) -> bool:
    """Does a circle (x, y, r) reach the trail's strip?"""
    return seg_dist(x, y, t.x0, t.y0, t.x1, t.y1) <= balance.RAINBOW_TRAIL_WIDTH / 2 + r + 1e-9


def lay(world, kind: str, x0: float, y0: float, x1: float, y1: float, source: str) -> Trail:
    """A new trail (the Rainbow burst, or the `trail` test tool: the same function)."""
    t = Trail(world.next_id(), kind, x0, y0, x1, y1, world.time, source)
    world.trails.append(t)
    world.unique_counts[f"trails_{kind}"] += 1
    world.emit("weapon", f"{kind} trail #{t.id} laid ({source}): {t.length:.1f} tiles, {balance.RAINBOW_TRAIL_TIME:g} s",
               what="trail", trail_kind=kind, trail=t.id, x0=x0, y0=y0, x1=x1, y1=y1, source=source)
    return t


def clear_trails(world) -> int:
    n = len(world.trails)
    world.trails.clear()
    return n


def update(world, dt: float) -> None:
    """Once per step, before the player moves (the spatial hash is fresh): old trails go, creatures on a slow trail are
    slowed, the player on a speed trail gets (or keeps) the boost."""
    from mortui.systems import status
    now = world.time
    if world.trails and any(not t.alive(now) for t in world.trails):
        world.trails[:] = [t for t in world.trails if t.alive(now)]
    p = world.player
    for t in world.trails:
        if t.kind == "slow":
            pad = balance.RAINBOW_TRAIL_WIDTH / 2 + world.max_creature_radius
            for c in world.spatial.query_segment(t.x0, t.y0, t.x1, t.y1, pad):
                if c.dead or getattr(c, "in_closet", False) or status.is_boss(c):
                    continue
                if touches(t, c.x, c.y, c.hitbox):
                    status.set_slow(c, SLOW_SOURCE, balance.RAINBOW_SLOW, now + balance.RAINBOW_SLOW_LINGER)
        elif t.kind == "speed" and p is not None and not p.dead and touches(t, p.x, p.y, p.hitbox):
            if not boosted(p, now):
                world.unique_counts["boosts"] += 1
                walk, sprint = balance.RAINBOW_SPEED_BONUS
                world.emit("status", f"player touches speed trail #{t.id}: +{walk:g} walk / +{sprint:g} sprint for "
                                     f"{balance.RAINBOW_SPEED_TIME:g} s", what="speed_trail", trail=t.id, x=p.x, y=p.y)
            p.speed_trail_until = now + balance.RAINBOW_SPEED_TIME
    if p is not None:
        was = p.speed_trail_on
        p.speed_trail_on = boosted(p, now) and not p.dead
        if was and not p.speed_trail_on:
            world.emit("status", "speed trail boost over", what="speed_trail_end")


def boosted(p, now: float) -> bool:
    return now < getattr(p, "speed_trail_until", -1.0) - balance.TIME_EPSILON


def speed_bonuses(p) -> list[tuple[str, float, float]]:
    """(source, walk, sprint) while the speed trail boost runs (adds up with the other bonuses, doc 05 §2)."""
    if getattr(p, "speed_trail_on", False):
        walk, sprint = balance.RAINBOW_SPEED_BONUS
        return [("speed trail", walk, sprint)]
    return []


def describe_player(p, now: float) -> str:
    left = getattr(p, "speed_trail_until", -1.0) - now
    return f"speed trail boost {left:.1f} s" if left > 0 else ""


def gun_line(gun, stats: dict, aimed=None, aimed_n: int | None = None) -> str:
    """The weapons panel's unique-effect line for one gun ("" without built uniques). `aimed`: the creature the aim
    ray reaches first (Rifle U3 shows its lone bonus)."""
    parts = []
    u = stats.get("uniques", ())
    if MORE_PELLETS in u:
        parts.append(f"{stats.get('pellets', 1)} pellets")
    if GLANCING_STUN in u:
        parts.append(f"glancing stun 1-{balance.SHOTGUN_STUN_MAX_PELLETS} pellets -> {balance.SHOTGUN_STUN_TIME:g} s")
    if PIERCE_MORE in u:
        parts.append(f"pierce {stats['pierce']:g} (hits {stats['pierce'] + 1:g})")
    if HEADSHOT in u:
        parts.append(f"crits {gun.crits} (zone {balance.SNIPER_CRIT_ZONE:g} r, x{balance.SNIPER_CRIT_MULT:g})")
    if FASTER_FIRE in u:
        parts.append(f"fire_interval {stats['fire_interval']:g} s")
    if LONE_TARGET in u:
        if aimed is None:
            parts.append("lone target: nothing aimed")
        else:
            parts.append(f"lone target {aimed.name} +{(lone_mult(aimed_n) - 1) * 100:.0f}% ({aimed_n} near)")
    if SLOW_TRAIL in u or SPEED_TRAIL in u:
        nxt = next_trail(gun.bursts, stats)
        parts.append(f"bursts {gun.bursts}" + (f", next {nxt[0]} trail in {nxt[1]}" if nxt else ""))
    return "  ·  ".join(parts)


# ---- commands --------------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, FLOAT, REST, Arg, CommandError

    def world_of(ctx):
        world = ctx.require_world()
        if world.player is None or getattr(world.player, "weapons", None) is None:
            raise CommandError("No player with weapons in this match.")
        return world, world.player

    def slowed(world) -> int:
        now = world.time
        return sum(1 for c in world.creatures if not c.dead and SLOW_SOURCE in c.slows
                   and now <= c.slows[SLOW_SOURCE][1] + balance.TIME_EPSILON)

    def uniques_cmd(ctx):
        from mortui.weapons import base as wb, upgrades
        world, p = world_of(ctx)
        now = world.time
        lines = []
        for key, row in balance.WEAPONS.items():
            names = [f"U{t} {upgrades.unique_at(key, t)}" + ("" if upgrades.built_unique(key, t) else " (stand-in)")
                     for t in (2, 3) if upgrades.unique_at(key, t)]
            if names:
                lines.append(f"{key}: " + ", ".join(names))
        w = p.weapons.held_weapon()
        if isinstance(w, wb.Gun):
            line = wb.unique_line(world, p, w)
            lines.append(f"in your hands: {w.key} U{w.level}" + (f"  ·  {line}" if line else "  ·  no unique effect"))
        cnt = world.unique_counts
        lines.append(f"this match: {cnt['crits']} crit(s), {cnt['stuns']} glancing stun(s), {cnt['trails_slow']} slow / "
                     f"{cnt['trails_speed']} speed trail(s) laid, {cnt['boosts']} boost(s)")
        lines.append(f"trails now: {len(world.trails)}  ·  creatures on a slow trail: {slowed(world)}"
                     + (f"  ·  {describe_player(p, now)}" if describe_player(p, now) else ""))
        return lines

    def trails_cmd(ctx, what=None):
        world, _p = world_of(ctx)
        if what == "clear":
            return f"{clear_trails(world)} trail(s) removed."
        if not world.trails:
            return "No trails."
        now = world.time
        return [f"#{t.id} {t.kind}: {t.x0:.1f},{t.y0:.1f} -> {t.x1:.1f},{t.y1:.1f} ({t.length:.1f} t), "
                f"{max(0.0, t.until - now):.1f} s left ({t.source})" for t in world.trails]

    def trail_cmd(ctx, kind, length=None):
        world, p = world_of(ctx)
        L = balance.GUN_MAX_RANGE if length is None else length
        t = lay(world, kind, p.x, p.y, p.x + math.cos(p.facing) * L, p.y + math.sin(p.facing) * L, "trail command")
        return f"{kind.capitalize()} trail #{t.id} along your aim: {t.length:.1f} tiles, {balance.RAINBOW_TRAIL_TIME:g} s."

    def expect(ctx, what):
        """Test tool (automation): an `error` event unless it is so."""
        from mortui.weapons import base as wb
        world, p = world_of(ctx)
        words = what.lower().split()
        usage = ("Expected crits <n> · stuns <n> · trails <n> · trails slow|speed <n> · boost on|off · slowed <n> · "
                 "pellets <n> · hits <n> · mult <x> · bursts <n> · interval <s>.")
        last = p.weapons.last
        held = p.weapons.held_weapon()
        cnt = world.unique_counts
        try:
            if words[0] in ("crits", "stuns") and len(words) == 2:
                now, ok = cnt[words[0]], cnt[words[0]] == int(words[1])
            elif words[0] == "trails" and len(words) == 2:
                now = len(world.trails)
                ok = now == int(words[1])
            elif words[0] == "trails" and len(words) == 3 and words[1] in ("slow", "speed"):
                now = sum(1 for t in world.trails if t.kind == words[1])
                ok = now == int(words[2])
            elif words[0] == "boost" and len(words) == 2 and words[1] in ("on", "off"):
                now = "on" if p.speed_trail_on else "off"
                ok = now == words[1]
            elif words[0] == "slowed" and len(words) == 2:
                now = slowed(world)
                ok = now == int(words[1])
            elif words[0] in ("pellets", "hits") and len(words) == 2:
                now = last.get(words[0], 0)
                ok = now == int(words[1])
            elif words[0] == "mult" and len(words) == 2:
                now = round(last.get("mult", 1.0), 4)
                ok = abs(now - float(words[1])) < 1e-6
            elif words[0] == "bursts" and len(words) == 2:
                now = held.bursts if isinstance(held, wb.Gun) else "-"
                ok = now == int(words[1])
            elif words[0] == "interval" and len(words) == 2:
                if not isinstance(held, wb.Gun):
                    raise CommandError("Hold a gun first.")
                from mortui.systems import perks
                now = round(perks.fire_interval(p, wb.wstats(held)["fire_interval"]), 4)
                ok = abs(now - float(words[1])) < 1e-6
            else:
                raise CommandError(usage)
        except (ValueError, IndexError):
            raise CommandError(usage) from None
        if not ok:
            ctx.emit("error", f"uniques expect {what}: FAILED ({words[0]} {now})")
            raise CommandError(f"Expected {what}, but {words[0]} is {now}.")
        return f"As expected: {what}."

    def len_ok(v):
        return None if v > 0 else "must be more than 0 tiles"

    reg.add("uniques", uniques_cmd, help="unique upgrade effects: which are built, the gun in your hands (bursts / next "
                                         "trail, crits, lone bonus on what you aim at), this match's counts")
    reg.add("uniques expect", expect, args=[Arg("what", REST, help="crits <n> · stuns <n> · trails [slow|speed] <n> · "
                                                                    "boost on|off · slowed <n> · pellets <n> · hits <n> · "
                                                                    "mult <x> · bursts <n> · interval <s>")],
            help="test tool: an error (automation fails) unless it is so", example="uniques expect crits 1")
    reg.add("trails", trails_cmd, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="the Rainbow trails on the floor (clear: remove them)")
    reg.add("trail", trail_cmd, args=[Arg("kind", CHOICE, choices=["slow", "speed"]),
                                      Arg("length", FLOAT, optional=True, check=len_ok)],
            help="test tool: lay a Rainbow trail from you along your aim (same function as the gun)",
            example="trail speed 6")
