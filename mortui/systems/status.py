"""Status effects (doc 05 §2 "Status effects", doc 03 §2 Web Spider). Pure module: no pygame.

Slice 13: the player's SLOW status and the Web Spider's cobwebs.
- Slows from different sources don't stack: the STRONGEST one counts (doc 05 §2). Each source is kept with
  its own amount and end time (`set_slow`); `slow_of(p, now)` gives the strongest live one. Player speed is
  multiplied by (1 - slow) in systems/player.py.
- Cobweb patches: a moving Web Spider (outside its closet) drops one every WEB_DROP_INTERVAL, WEB_DROP_BEHIND
  tiles behind it. A patch lives WEB_DURATION; while the player's center is inside one (WEB_RADIUS) the player
  is slowed by WEB_SLOW_FACTOR (source "web", held WEB_SLOW_LINGER after stepping off). Webs affect only the
  player, never creatures. At most WEB_MAX patches (the oldest goes first).
Slice 20: CREATURE slows (the Slow Bullets perk, systems/perks.py): the same set_slow / slow_of on the creature's own
`slows`; each step it moves at speed x (1 - strongest slow). Later slices add stun and damage over time (21), poison
and Hound drain (29-30), the Rainbow trail.

Slice 21: STUN and DAMAGE OVER TIME on creatures (doc 05 §2):
- Stun: the creature can't move or attack and its current wind-up (fuse, plank hit) is cancelled. A new stun RESTARTS
  the timer (it never adds up: the later end time counts). Bosses are immune. An Energy Shield absorbs the stunning
  hit like any hit (the source only calls `stun` for a hit that landed). Sources: Shotgun U3, Hammer U3 (slices
  27-28) and the `stun` test command.
- Damage over time (bleed, burn): ticks every DOT_TICK. A new one of the same kind and strength restarts its timer;
  of two that differ, the stronger counts (each is kept with its own end time, like slows). Every tick is a hit
  through combat.hit_creature (`dot`: no knockback, no interrupt, no Slow Bullets, reaches into closets) and pays
  coins like any hit (0.5 per HP removed); a kill by a tick counts as the player's (Golden Bullets). Bosses are
  immune. `until` None = until it dies (the Knife U3 bleed). Tracked in `world.dots` (creature id -> Dots).

Plain functions: set_slow, clear_slows, slow_of, drop_web, update (once per step, before the player moves),
clear_webs, stun, stunned, apply_dot, dot_dps, update_dots (once per step, after the creatures). Commands:
`webs [clear]`, `slow <amount> [s]` (test tool: a "dev" slow), `stun <target> [s]`, `bleed <target> [dps]`,
`dots [clear]`.
"""

from __future__ import annotations

import math

import balance

WEB_SOURCE = "web"


class Web:
    """One cobweb patch on the floor."""
    __slots__ = ("id", "x", "y", "born", "until", "owner")

    def __init__(self, wid: int, x: float, y: float, born: float, owner: int):
        self.id = wid
        self.x, self.y = x, y
        self.born = born
        self.until = born + balance.WEB_DURATION
        self.owner = owner                       # the Web Spider's id

    @property
    def look(self) -> str:
        return "cobweb"

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.WEB_RADIUS

    def debug_info(self, now: float) -> dict:
        return {"id": self.id, "pos": (round(self.x, 2), round(self.y, 2)), "left": round(self.until - now, 2),
                "owner": self.owner}


# ---- slows ---------------------------------------------------------------------------------------
def set_slow(p, source: str, amount: float, until: float) -> None:
    """A slow from `source` (amount 0..1 of speed removed) lasting until game time `until`. A new slow of the
    same source replaces the old one."""
    p.slows[source] = (max(0.0, min(1.0, float(amount))), float(until))


def clear_slows(p) -> None:
    p.slows.clear()


def slow_of(p, now: float) -> tuple[float, str]:
    """(amount, source) of the strongest slow still running; (0, "") without one. Strongest wins, no stacking."""
    best, src = 0.0, ""
    for source, (amount, until) in sorted(p.slows.items()):
        if now <= until + balance.TIME_EPSILON and amount > best:
            best, src = amount, source
    return best, src


def describe(p, now: float) -> str:
    """Panel text: every live slow with its source; the counting one first."""
    live = [(a, s, u) for s, (a, u) in p.slows.items() if now <= u + balance.TIME_EPSILON]
    if not live:
        return "-"
    _, src = slow_of(p, now)
    parts = []
    for amount, source, until in sorted(live, key=lambda entry: (-entry[0], entry[1])):
        duration = "attached" if until == math.inf else f"{max(0.0, until - now):.1f} s"
        mark = " <- counts" if source == src else ""
        parts.append(f"slow {amount * 100:.0f}% ({source}, {duration}){mark}")
    return " · ".join(parts)


# ---- stun (creatures) ---------------------------------------------------------------------------------
def is_boss(c) -> bool:
    return bool(getattr(c, "boss", False))


def stun(world, c, seconds: float, source: str) -> bool:
    """Stun a creature for `seconds` from now. A new stun RESTARTS the timer (doc 05 §2): the end becomes now +
    seconds, it never adds to the time left. Bosses and lane dummies are immune. Returns True if it is stunned."""
    if c.dead or is_boss(c) or getattr(c, "family", "") == "dummy":
        return False
    now = world.time
    was = stunned(c, now)
    c.stun_until = now + float(seconds)
    c.stun_source = source
    c.stuns = getattr(c, "stuns", 0) + 1
    if hasattr(c, "on_stun"):
        c.on_stun(world, source)
    world.emit("status", f"{c.name} stunned {seconds:g} s ({source})" + (" (restarted)" if was else ""),
               what="stun", target=c.id, x=c.x, y=c.y, seconds=seconds, source=source, restarted=was)
    return True


def stunned(c, now: float) -> bool:
    until = getattr(c, "stun_until", None)
    return until is not None and now < until - balance.TIME_EPSILON


def stun_left(c, now: float) -> float:
    until = getattr(c, "stun_until", None)
    return 0.0 if until is None else max(0.0, until - now)


# ---- damage over time ---------------------------------------------------------------------------------
class Dots:
    """The damage-over-time effects on one creature: kind -> {dps: until}; the next tick time per kind."""
    __slots__ = ("creature", "runs", "next_tick", "source", "ticks", "dealt", "primary_fire")

    def __init__(self, creature):
        self.primary_fire = {}  # strength -> (expiry, ids ignited by this application)
        self.creature = creature
        self.runs: dict[str, dict[float, float]] = {}      # kind -> {dps: until (inf = until it dies)}
        self.next_tick: dict[str, float] = {}
        self.source: dict[str, str] = {}
        self.ticks = 0
        self.dealt = 0.0


def apply_dot(world, c, kind: str, dps: float, seconds: float | None, source: str) -> bool:
    """Start (or restart) a damage over time on a creature: `dps` damage per second for `seconds` (None = until it
    dies). The first tick comes DOT_TICK after the first one of this kind starts; a restart keeps the tick rhythm.
    Bosses are immune. Returns True if it runs."""
    if c.dead or is_boss(c):
        return False
    now = world.time
    d = world.dots.get(c.id)
    if d is None:
        d = world.dots[c.id] = Dots(c)
    until = math.inf if seconds is None else now + float(seconds)
    runs = d.runs.setdefault(kind, {})
    restarted = float(dps) in runs
    runs[float(dps)] = until
    if kind not in d.next_tick:
        d.next_tick[kind] = now + balance.DOT_TICK
    d.source[kind] = source
    world.emit("status", f"{c.name} {kind} {dps:g}/s " + ("until it dies" if seconds is None else f"for {seconds:g} s")
               + f" ({source})" + (" (restarted)" if restarted else ""),
               what="dot", dot=kind, target=c.id, x=c.x, y=c.y, dps=dps, source=source, restarted=restarted)
    return True


def ignite(world, creature, dps, spread=False):
    if apply_dot(world, creature, "burn", dps, balance.SLIME_BURN_TIME, "slime_gun") and spread:
        world.dots[creature.id].primary_fire[dps] = (world.time + balance.SLIME_BURN_TIME, set())


def spread_fire(world):
    """Only a direct U3 bank can start a spreading burn. Secondary burns have no outgoing contacts."""
    from mortui.systems.explosions import sees
    for dot in list(world.dots.values()):
        c = dot.creature
        if c.dead or not dot.primary_fire:
            continue
        for dps, (until, ignited) in list(dot.primary_fire.items()):
            if world.time >= until:
                del dot.primary_fire[dps]
                continue
            reach = c.hitbox + balance.SLIME_SPREAD_RADIUS
            for other in world.spatial.query(c.x, c.y, reach + world.max_creature_radius):
                if other is c or other.id in ignited or other.dead or other.in_closet or is_boss(other):
                    continue
                if math.hypot(c.x - other.x, c.y - other.y) > reach + other.hitbox:
                    continue
                if not sees(world, c.x, c.y, other.x, other.y, other.hitbox):
                    continue
                ignited.add(other.id)
                # An energy shield takes the first damaging tick through the shared hit path.
                ignite(world, other, dps)


def dot_dps(world, c, kind: str) -> float:
    """The strongest live damage over time of `kind` on the creature (0 = none)."""
    d = world.dots.get(c.id)
    if d is None:
        return 0.0
    now = world.time
    live = [dps for dps, until in d.runs.get(kind, {}).items() if now < until - balance.TIME_EPSILON]
    return max(live, default=0.0)


def update_dots(world) -> None:
    """Once per step: every due tick deals strongest-dps x DOT_TICK through combat.hit_creature (coins like any hit).
    A dead creature's effects go."""
    if not world.dots:
        return
    from mortui.systems import combat
    now = world.time
    eps = balance.TIME_EPSILON
    for cid in sorted(world.dots):
        d = world.dots[cid]
        c = d.creature
        if c.dead or getattr(c, "gone", False):
            del world.dots[cid]
            continue
        for kind in sorted(d.runs):
            while d.next_tick.get(kind, math.inf) <= now + eps and not c.dead:
                at = d.next_tick[kind]
                live = {dps: until for dps, until in d.runs[kind].items() if (at <= until + eps if kind == "burn" else at < until - eps)}
                d.runs[kind] = live
                if not live:
                    break
                # At a handover the still-running burn supplies the tick. If all burns
                # end exactly here, deliver the final half-second of damage before expiry.
                dps = max((strength for strength, until in live.items() if at < until - eps), default=max(live))
                d.next_tick[kind] = at + balance.DOT_TICK
                hit = combat.CreatureHit(dps * balance.DOT_TICK, kind, dot=True, shot=0)
                res = combat.hit_creature(world, c, hit)
                d.ticks += 1
                if res is not None:
                    d.dealt += res.removed
            if kind == "burn":
                d.runs[kind] = {dps: until for dps, until in d.runs[kind].items() if now < until - eps}
            if not d.runs.get(kind):
                d.runs.pop(kind, None)
                d.next_tick.pop(kind, None)
        if c.dead or not d.runs:
            del world.dots[cid]


def describe_dots(world, c) -> str:
    d = world.dots.get(c.id)
    if d is None or not d.runs:
        return "-"
    now = world.time
    parts = []
    for kind in sorted(d.runs):
        dps = dot_dps(world, c, kind)
        until = d.runs[kind].get(dps, math.inf)
        left = "until it dies" if until == math.inf else f"{max(0.0, until - now):.1f} s"
        parts.append(f"{kind} {dps:g}/s {left} (next tick {max(0.0, d.next_tick.get(kind, now) - now):.2f} s)")
    return " · ".join(parts) + f" · {d.ticks} ticks, {d.dealt:g} dealt"


# ---- player poison (doc 03 §2 Poison Zombie, §4 Status & drain ticks; doc 04 §4; slice 29) ---------------
class PlayerPoison:
    """Active poison on the player: ticks every POISON_TICK_INTERVAL for POISON_TICK_DAMAGE x tier until `until`.
    Repeat hits refresh `until` without stacking tick damage and keep the existing tick rhythm."""
    __slots__ = ("until", "next_tick", "tier", "pierce", "source", "ticks", "dealt", "refreshes",
                 "applied_at", "refreshed_at", "last_tick_at", "custom_duration")

    def __init__(self, until: float, next_tick: float, tier: float, pierce: float, source: str, now: float,
                 custom_duration: float | None = None):
        self.until = until
        self.next_tick = next_tick
        self.tier = tier
        self.pierce = pierce
        self.source = source
        self.ticks = 0
        self.dealt = 0.0
        self.refreshes = 0
        self.applied_at = now
        self.refreshed_at = now
        self.last_tick_at = now
        self.custom_duration = custom_duration


def poisoned(p, now: float) -> bool:
    """Is the player currently poisoned?"""
    ps = getattr(p, "poison", None)
    return ps is not None and not p.dead and now <= ps.until + balance.TIME_EPSILON


def poison_left(p, now: float) -> float:
    ps = getattr(p, "poison", None)
    return 0.0 if (ps is None or p.dead) else max(0.0, ps.until - now)


def apply_poison(world, p, source: str = "poison", duration: float | None = None, tier: float = 1.0,
                 pierce: float = 0.0) -> PlayerPoison | None:
    """Apply or refresh poison on the player. Repeat hits refresh duration without stacking tick damage,
    keeping the tick rhythm and the stronger tier / pierce."""
    if p is None or p.dead:
        return None
    now = world.time
    custom = None if duration is None else float(duration)
    dur = balance.POISON_DURATION if custom is None else custom
    tier = float(tier)
    pierce = float(pierce)
    ps = getattr(p, "poison", None)
    if ps is not None and poisoned(p, now):
        new_until = now + dur
        if new_until >= ps.until:
            ps.until = new_until
            ps.refreshed_at = now
            ps.custom_duration = custom
        ps.tier = max(ps.tier, tier)
        ps.pierce = max(ps.pierce, pierce)
        ps.source = source
        ps.refreshes += 1
        p.poison_stats["refreshes"] += 1
        world.emit("status", f"player poison refreshed to {ps.until - now:.1f} s ({source}, x{ps.tier:g} tier)",
                   what="poison_refresh", source=source, x=p.x, y=p.y, duration=dur, until=ps.until, tier=ps.tier)
        return ps
    ps = PlayerPoison(now + dur, now + balance.POISON_TICK_INTERVAL, tier, pierce, source, now, custom_duration=custom)
    p.poison = ps
    p.poison_stats["applied"] += 1
    world.emit("status", f"player poisoned for {dur:g} s ({source}, {balance.POISON_TICK_DAMAGE * tier:g}/tick every "
                         f"{balance.POISON_TICK_INTERVAL:g} s)",
               what="poison_start", source=source, x=p.x, y=p.y, duration=dur, until=ps.until, tier=tier)
    return ps


def clear_poison(world, p, emit: bool = True) -> bool:
    if p is None or getattr(p, "poison", None) is None:
        return False
    p.poison = None
    if emit:
        world.emit("status", "player poison cleared", what="poison_end", x=p.x, y=p.y)
    return True


def refresh(world, changed: list[str]) -> None:
    """F5 balance reload: update active player poison expiry / next-tick schedule while preserving explicit overrides."""
    if not any(n in changed for n in ("POISON_DURATION", "POISON_TICK_INTERVAL")):
        return
    p = getattr(world, "player", None)
    ps = getattr(p, "poison", None) if p is not None else None
    if ps is None or p.dead:
        return
    if "POISON_DURATION" in changed and ps.custom_duration is None:
        ps.until = ps.refreshed_at + balance.POISON_DURATION
    if "POISON_TICK_INTERVAL" in changed:
        interval = max(balance.POISON_TICK_INTERVAL, balance.TIME_EPSILON * 10.0)
        ps.next_tick = ps.last_tick_at + interval


def update_poison(world, p) -> None:
    """Once per step, before player regen: fire due poison ticks via player.damage_status and expire when done."""
    if p is None or getattr(p, "poison", None) is None:
        return
    if p.dead:
        p.poison = None
        return
    from mortui.systems import combat
    from mortui.systems import player as player_sys
    now = world.time
    eps = balance.TIME_EPSILON
    interval = max(balance.POISON_TICK_INTERVAL, eps * 10.0)
    ps = p.poison
    while ps.next_tick <= now + eps and ps.next_tick <= ps.until + eps and not p.dead:
        at = ps.next_tick
        nxt = at + interval
        if nxt <= at:
            break
        ps.last_tick_at = at
        ps.next_tick = nxt
        raw = balance.POISON_TICK_DAMAGE
        hit = combat.Hit(raw, f"poison ({ps.source})", ps.pierce, origin=None, tier_mult=ps.tier, kind="status")
        dealt = player_sys.damage_status(world, p, hit, status_kind="poison")
        ps.ticks += 1
        ps.dealt += dealt
        p.poison_stats["ticks"] += 1
        p.poison_stats["dealt"] += dealt
        world.emit("status", f"poison tick #{ps.ticks} ({raw * ps.tier:g} raw, {dealt:.2f} hp)",
                   what="poison_tick", tick=ps.ticks, raw=raw, tier=ps.tier, dealt=dealt, x=p.x, y=p.y)
    if p.dead:
        p.poison = None
    elif now >= ps.until - eps:
        ticks = ps.ticks
        p.poison = None
        world.emit("status", f"player poison ended ({ticks} tick(s))", what="poison_end", ticks=ticks, x=p.x, y=p.y)


def describe_poison(p, now: float) -> str:
    """Panel text for active player poison ('' when not poisoned)."""
    if not poisoned(p, now):
        return ""
    ps = p.poison
    raw = balance.POISON_TICK_DAMAGE * ps.tier
    return (f"poison {max(0.0, ps.until - now):.1f} s (next {max(0.0, ps.next_tick - now):.2f} s · "
            f"{raw:g}/tick · {ps.ticks} ticks)")


# ---- webs ----------------------------------------------------------------------------------------
def drop_web(world, x: float, y: float, owner: int) -> Web:
    w = Web(world.next_id(), x, y, world.time, owner)
    world.webs.append(w)
    if len(world.webs) > balance.WEB_MAX:
        del world.webs[0:len(world.webs) - balance.WEB_MAX]
    return w


def on_web(webs, x: float, y: float) -> Web | None:
    """The first live patch whose circle holds the point (x, y)."""
    r2 = balance.WEB_RADIUS * balance.WEB_RADIUS
    for w in webs:
        dx, dy = x - w.x, y - w.y
        if dx * dx + dy * dy <= r2:
            return w
    return None


def clear_webs(world) -> int:
    n = len(world.webs)
    world.webs.clear()
    return n


def update(world, dt: float) -> None:
    """Once per step, before the player moves: decayed webs go, a player standing on one is slowed,
    and active player poison ticks (resetting regen before player_sys.update checks regen)."""
    now = world.time
    if world.webs:
        if any(now >= w.until - balance.TIME_EPSILON for w in world.webs):
            world.webs[:] = [w for w in world.webs if now < w.until - balance.TIME_EPSILON]
    p = world.player
    if p is None or p.dead:
        if p is not None and p.poison is not None:
            p.poison = None
        return
    update_poison(world, p)
    if p.dead:
        return
    web = on_web(world.webs, p.x, p.y) if world.webs else None
    was = p.on_web
    p.on_web = web is not None
    if web is not None:
        set_slow(p, WEB_SOURCE, balance.WEB_SLOW_FACTOR, now + balance.WEB_SLOW_LINGER)
    if p.on_web != was:
        world.emit("status", f"player {'steps on' if p.on_web else 'leaves'} a cobweb"
                             + (f" #{web.id}: slowed {balance.WEB_SLOW_FACTOR * 100:.0f}%" if web else ""),
                   what="web_on" if p.on_web else "web_off", x=p.x, y=p.y)


def web_alpha(w: Web, now: float) -> float:
    """0..1 opacity (look): full, then fading out over the last WEB_FADE_TIME."""
    left = w.until - now
    if left >= balance.WEB_FADE_TIME:
        return 1.0
    return max(0.0, left / balance.WEB_FADE_TIME)


# ---- commands --------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, FLOAT, STR, Arg, CommandError

    def webs(ctx, what=None):
        world = ctx.require_world()
        if what == "clear":
            return f"{clear_webs(world)} cobweb patch(es) removed."
        now = world.time
        if not world.webs:
            return "No cobwebs."
        lines = [f"{len(world.webs)} cobweb patch(es) (max {balance.WEB_MAX}):"]
        for w in world.webs[-balance.DEV_LOG_TAIL:]:
            lines.append(f"  #{w.id} at {w.x:.1f},{w.y:.1f} · {max(0.0, w.until - now):.1f} s left · by #{w.owner}")
        return lines

    def slow(ctx, amount, seconds=None):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player.")
        if amount <= 0:
            p.slows.pop("dev", None)
            return "Dev slow removed."
        secs = 5.0 if seconds is None else seconds
        set_slow(p, "dev", amount, world.time + secs)
        a, src = slow_of(p, world.time)
        return f"Dev slow {amount * 100:.0f}% for {secs:g} s (strongest now: {a * 100:.0f}% from {src})."

    def amount_ok(v):
        return None if 0 <= v < 1 else "must be 0 to 0.99 (0 removes it)"

    def secs_ok(v):
        return None if v > 0 else "must be more than 0 s"

    def targets(world, what: str) -> list:
        word = what.strip().lstrip("#")
        living = [c for c in world.creatures if not c.dead and getattr(c, "family", "") != "dummy"]
        if word == "all":
            return living
        if word == "nearest":
            p = world.player
            if p is None or not living:
                return []
            return [min(living, key=lambda c: (math.hypot(c.x - p.x, c.y - p.y), c.id))]
        if word.isdigit():
            return [c for c in world.creatures if c.id == int(word) and not c.dead]
        raise CommandError("target: #id, nearest or all")

    def stun_cmd(ctx, what, seconds=None):
        world = ctx.require_world()
        secs = 1.0 if seconds is None else seconds
        got = [c for c in targets(world, what) if stun(world, c, secs, "stun command")]
        if not got:
            return "Nothing stunned (no living creature there, or bosses / dummies: immune)."
        return f"Stunned {secs:g} s: {', '.join(c.name for c in got)}."

    def bleed_cmd(ctx, what, dps=None):
        world = ctx.require_world()
        rate = balance.KNIFE_BLEED_DPS if dps is None else dps
        got = [c for c in targets(world, what) if apply_dot(world, c, "bleed", rate, None, "bleed command")]
        if not got:
            return "Nothing bleeds (no living creature there, or a boss: immune)."
        return f"Bleeding {rate:g}/s until they die: {', '.join(c.name for c in got)}."

    def dots_cmd(ctx, what=None):
        world = ctx.require_world()
        if what == "clear":
            n = len(world.dots)
            world.dots.clear()
            return f"Damage over time removed from {n} creature(s)."
        if not world.dots:
            return "No damage over time running."
        return [f"{d.creature.name}: {describe_dots(world, d.creature)}" for _cid, d in sorted(world.dots.items())]

    def pos_ok(v):
        return None if v > 0 else "must be more than 0"

    reg.add("stun", stun_cmd, args=[Arg("what", STR, help="#id, nearest or all"),
                                    Arg("seconds", FLOAT, optional=True, check=pos_ok)],
            help="test tool: stun creatures (no moving / attacking, wind-up cancelled; a new stun restarts the timer)",
            example="stun nearest 2")
    reg.add("bleed", bleed_cmd, args=[Arg("what", STR, help="#id, nearest or all"),
                                      Arg("dps", FLOAT, optional=True, check=pos_ok)],
            help="test tool: make creatures bleed until they die (Knife U3 bleed; ticks pay coins)",
            example="bleed nearest")
    reg.add("dots", dots_cmd, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="damage over time running on creatures (clear: remove it all)")
    reg.add("webs", webs, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="list the cobweb patches on the floor (clear: remove them all)")
    reg.add("slow", slow, args=[Arg("amount", FLOAT, check=amount_ok), Arg("seconds", FLOAT, optional=True, check=secs_ok)],
            help="test tool: slow the player (0.35 = 35% slower) for some seconds; strongest slow wins",
            example="slow 0.5 3")

    def poison_cmd(ctx, what=None, tier=None):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player.")
        if what is None:
            st = p.poison_stats
            cur = describe_poison(p, world.time) or "not poisoned"
            return f"Poison: {cur} · match: {st['applied']} applied, {st['refreshes']} refreshed, {st['ticks']} ticks, {st['dealt']:.2f} hp."
        if what in ("clear", "off"):
            return "Poison cleared." if clear_poison(world, p) else "Player is not poisoned."
        if what == "on":
            secs = balance.POISON_DURATION
        else:
            try:
                secs = float(what)
            except ValueError:
                raise CommandError("expected seconds (> 0), 'on' or 'clear'") from None
            if secs <= 0:
                raise CommandError("seconds must be more than 0")
        dmg_mult = 1.0
        if tier is not None:
            dmg_mult = balance.SCALING_TIERS[tier][world.difficulty]["dmg"]
        ps = apply_poison(world, p, source="poison command", duration=secs, tier=dmg_mult)
        if ps is None:
            raise CommandError("Player is dead.")
        return f"Poisoned player: {describe_poison(p, world.time)}."

    def poison_expect(ctx, what, value=None):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player.")
        now = world.time
        st = p.poison_stats
        if what == "active":
            ok = poisoned(p, now)
            actual = describe_poison(p, now) or "none"
        elif what == "none":
            ok = not poisoned(p, now)
            actual = describe_poison(p, now) or "none"
        elif what in ("applied", "refreshes", "ticks"):
            if value is None:
                raise CommandError(f"'poison expect {what}' needs a minimum count")
            ok = st[what] >= int(value)
            actual = st[what]
        elif what == "hp_below":
            if value is None:
                raise CommandError("'poison expect hp_below' needs an HP ceiling")
            ok = p.hp < value
            actual = round(p.hp, 3)
        elif what == "hp_eq":
            if value is None:
                raise CommandError("'poison expect hp_eq' needs an HP value")
            ok = abs(p.hp - value) <= 0.05
            actual = round(p.hp, 3)
        elif what == "not_invuln":
            ok = not p.invulnerable(now)
            actual = f"invuln_left={max(0.0, p.invuln_until - now):.2f}"
        elif what == "regen_reset":
            ok = p.last_damage is not None and (p.next_regen - now) > balance.REGEN_DELAY - 2.0
            actual = f"next_regen_in={max(0.0, p.next_regen - now):.2f}s"
        else:
            raise CommandError(f"unknown check {what!r}")
        if not ok:
            msg = f"poison expect {what} {'' if value is None else f'{value:g} '}FAILED (got {actual})"
            world.emit("error", msg)
            raise CommandError(msg)
        return f"poison expect {what}: OK ({actual})."

    def poison_arg_ok(v):
        if v in ("on", "off", "clear"):
            return None
        try:
            return None if float(v) > 0 else "seconds must be more than 0"
        except ValueError:
            return "expected seconds (> 0), 'on' or 'clear'"

    from mortui.core.commands import INT
    reg.add("poison", poison_cmd, args=[Arg("what", STR, optional=True, check=poison_arg_ok,
                                            help="seconds, on, or clear")],
            options=[Arg("tier", INT, check=lambda v: None if v in balance.SCALING_TIERS else
                         f"must be one of {', '.join(str(t) for t in balance.SCALING_TIERS)}",
                         help="round tier damage multiplier")],
            help="show / apply / clear player poison (uses status.apply_poison / clear_poison)",
            example="poison 4 tier=3")
    reg.add("poison expect", poison_expect,
            args=[Arg("what", CHOICE, choices=["active", "none", "applied", "refreshes", "ticks",
                                               "hp_below", "hp_eq", "not_invuln", "regen_reset"]),
                  Arg("value", FLOAT, optional=True)],
            help="automation check: assert player poison state or counts (emits an error on failure)")


def web_drop_point(c) -> tuple[float, float]:
    """Where a Web Spider drops its patch: WEB_DROP_BEHIND tiles behind its center."""
    return (c.x - math.cos(c.facing) * balance.WEB_DROP_BEHIND, c.y - math.sin(c.facing) * balance.WEB_DROP_BEHIND)
