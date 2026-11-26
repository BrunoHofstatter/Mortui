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

Plain functions: set_slow, clear_slows, slow_of, drop_web, update (once per step, before the player moves),
clear_webs. Commands: `webs [clear]`, `slow <amount> [s]` (test tool: a "dev" slow).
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
    amount, src = slow_of(p, now)
    parts = [f"slow {a * 100:.0f}% ({s}, {max(0.0, u - now):.1f} s)" + (" <- counts" if s == src else "")
             for a, s, u in sorted(live, key=lambda t: (-t[0], t[1]))]
    return " · ".join(parts)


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
    """Once per step, before the player moves: decayed webs go, a player standing on one is slowed."""
    now = world.time
    if world.webs:
        if any(now >= w.until - balance.TIME_EPSILON for w in world.webs):
            world.webs[:] = [w for w in world.webs if now < w.until - balance.TIME_EPSILON]
    p = world.player
    if p is None or p.dead:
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
    from mortui.core.commands import CHOICE, FLOAT, Arg, CommandError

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

    reg.add("webs", webs, args=[Arg("what", CHOICE, optional=True, choices=["clear"])],
            help="list the cobweb patches on the floor (clear: remove them all)")
    reg.add("slow", slow, args=[Arg("amount", FLOAT, check=amount_ok), Arg("seconds", FLOAT, optional=True, check=secs_ok)],
            help="test tool: slow the player (0.35 = 35% slower) for some seconds; strongest slow wins",
            example="slow 0.5 3")


def web_drop_point(c) -> tuple[float, float]:
    """Where a Web Spider drops its patch: WEB_DROP_BEHIND tiles behind its center."""
    return (c.x - math.cos(c.facing) * balance.WEB_DROP_BEHIND, c.y - math.sin(c.facing) * balance.WEB_DROP_BEHIND)
