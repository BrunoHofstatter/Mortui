"""Creature registry (plan §2.6): every key of balance.ENEMIES can spawn. Pure module: no pygame.

A key with its own class (CLASSES) behaves and looks like itself; every other key is the STAND-IN (the
basic melee chaser with its own stats and a labeled circle). Each creature slice adds its class here.

Plain functions (input, commands, scenarios and the round director of slice 7 all call these):
    spawn(world, key, x, y, origin)   one creature at the nearest free spot (on a closet tile: inside that
                                      barricade, its slots checked; barricades.spawn_in_closet picks the spot)
    spawn_points(world, how, n, ...)  where `spawn n at=...` puts them
    kill(world, creature, cause)      a dev kill: no coins
    killall(world, closets)           every creature outside (and inside barricades with closets=True)
    set_ai(world, on)                 `ai off`: creatures stand still (physics and hits still work)
"""

from __future__ import annotations

import math

import balance
from mortui.creatures.base import ANIM_STATES, Creature, carrier_ok, shield_ok
from mortui.creatures.bat import Bat, ZigzagBat
from mortui.creatures.bomber import BombSkeleton, VolatileBomber
from mortui.creatures.skeleton import Skeleton
from mortui.creatures.spider import Spider, TranslucentSpider, WebSpider
from mortui.creatures.splasher import Splasher
from mortui.creatures.standin import StandIn
from mortui.creatures.tank import Tank
from mortui.creatures.hound import Hound
from mortui.creatures.zombie import BabyZombie, CarrierZombie, PoisonZombie, Zombie
from mortui.systems import barricades
from mortui.world import physics

CLASSES: dict[str, type[Creature]] = {"zombie": Zombie, "poison_zombie": PoisonZombie, "spider": Spider,
                                      "web_spider": WebSpider, "translucent_spider": TranslucentSpider,
                                      "baby_zombie": BabyZombie, "carrier_zombie": CarrierZombie, "hound": Hound,
                                      "skeleton": Skeleton, "splasher": Splasher,
                                      "bomb_skeleton": BombSkeleton, "volatile_bomber": VolatileBomber, "bat": Bat,
                                      "zigzag_bat": ZigzagBat, "tank": Tank}
_GOLDEN = 2.399963                         # radians between spiral points (no randomness needed)


def behavior(key: str) -> str:
    return CLASSES[key].family if key in CLASSES else "stand-in"


def keys() -> list[str]:
    return list(balance.ENEMIES)


def alive(world) -> list:
    """Living creatures that aren't lane dummies, by id."""
    return [c for c in world.creatures if not c.dead and c.family != "dummy"]


def create(world, key: str, x: float, y: float, origin: str = "dev") -> Creature:
    cls = CLASSES.get(key, StandIn)
    return cls(world.next_id(), key, x, y, origin)


def spawn(world, key: str, x: float, y: float, origin: str = "dev", barricade: int | None = None,
          tier: tuple[float, float] | None = None, shield: bool = False, max_ammo: bool = False,
          dropped: bool = False) -> Creature:
    """One creature at (x, y) tiles or the nearest free spot. A spot on a closet tile (or `barricade` given:
    the caller picked the spot inside) puts it INSIDE that barricade, if its closet has room. `tier` = the
    round's hidden scaling (hp, dmg multipliers, doc 04 §4); None = round 1 Easy (x1). Raises ValueError
    (unknown key, no spot, cap, closet full)."""
    if key not in balance.ENEMIES:
        raise ValueError(f"unknown creature {key!r}")
    if not dropped and len(alive(world)) >= balance.CREATURE_MAX:
        raise ValueError(f"already {balance.CREATURE_MAX} creatures alive (CREATURE_MAX)")
    r = balance.ENEMIES[key]["hitbox"] / 2
    if barricade is None:
        spot = physics.nearest_free(world.map.blocks_creature, x, y, r, balance.CREATURE_SPAWN_SEARCH)
    else:
        spot = (x, y)
    if spot is None:
        raise ValueError(f"no free spot within {balance.CREATURE_SPAWN_SEARCH} tiles of {x:.1f},{y:.1f}")
    if barricade is None:
        barricade = world.map.barricade_at(math.floor(spot[0]), math.floor(spot[1]))
    b = world.barricades.get(barricade) if barricade is not None else None
    if b is not None and barricades.free_slots(world, b) < barricades.need_of(key):
        raise ValueError(f"closet #{b.id} is full ({barricades.slots_used(world, b)}/{b.slots()} slots)")
    if shield and not shield_ok(key):
        raise ValueError(f"{key} can't carry an Energy Shield (doc 03 §3: never {', '.join(balance.SHIELD_NEVER)})")
    if max_ammo and not carrier_ok(key):
        raise ValueError(f"{key} can't carry the Max Ammo (doc 04 §7: never {', '.join(balance.MAX_AMMO_NEVER)})")
    c = create(world, key, spot[0], spot[1], origin)
    if tier is not None:
        c.set_tier(*tier)
    if dropped:
        c.dropped = True
    c.shield = bool(shield)
    c.max_ammo = bool(max_ammo)
    p = world.player
    if p is not None:
        c.facing = math.atan2(p.y - c.y, p.x - c.x)
    world.creatures.append(c)
    inside = ""
    if b is not None:
        barricades.attach(world, b, c)
        c.facing = math.atan2(b.out[1], b.out[0])
        inside = f" inside barricade #{b.id} ({barricades.slots_used(world, b)}/{b.slots()} slots)"
    extras = "".join((", Energy Shield" if c.shield else "", ", carries Max Ammo" if c.max_ammo else ""))
    world.emit("spawn", f"{c.name} ({behavior(key)}) at {c.x:.2f},{c.y:.2f}{inside}, hp {c.max_hp:g}{extras}, "
                        f"from {origin}", target=c.id, look=c.look, key=key, barricade=c.barricade,
               shield=c.shield, max_ammo=c.max_ammo)
    return c


def spawn_points(world, how: str, n: int, key: str, x: float = 0.0, y: float = 0.0,
                 radius: float = 0.0) -> list[tuple[float, float]]:
    """`cursor` / `xy`: a spiral of n spots around (x, y), CREATURE_SPAWN_SPREAD diameters apart.
    `ring`: n spots evenly on a circle of `radius` tiles around the player (the first one east)."""
    if how == "ring":
        p = world.player
        return [(p.x + math.cos(2 * math.pi * i / n) * radius, p.y + math.sin(2 * math.pi * i / n) * radius)
                for i in range(n)]
    step = balance.ENEMIES[key]["hitbox"] * balance.CREATURE_SPAWN_SPREAD
    return [(x + math.cos(i * _GOLDEN) * step * math.sqrt(i), y + math.sin(i * _GOLDEN) * step * math.sqrt(i))
            for i in range(n)]


def kill(world, c, cause: str = "dev") -> bool:
    """Kill now, no coins (dev / round cleanup). The same death as a fatal hit otherwise."""
    if c.dead:
        return False
    c.hp = 0.0
    c.dev_killed = True                    # dev deaths never set off a Volatile's blast
    c.die(world, cause)
    world.emit("kill", f"{c.name} killed by {cause}", target=c.id, weapon=cause, look=c.look, x=c.x, y=c.y)
    return True


def killall(world, cause: str = "killall", closets: bool = False) -> int:
    """Every creature outside; with closets=True also the ones inside barricades."""
    return sum(kill(world, c, cause) for c in world.creatures if not c.dead and c.family != "dummy"
               and (closets or c.barricade is None))


def set_ai(world, on: bool) -> None:
    world.ai_on = on
    world.emit("dev", f"ai {'on' if on else 'off'}" + ("" if on else ": creatures stand still"))


# ---- commands (doc 13 §13.4) ---------------------------------------------------------------------
def parse_spawn_extra(text: str) -> tuple[int, bool, bool]:
    """`spawn <key> [n] [shield] [maxammo]` words after the key -> (n, shield, max_ammo). Raises ValueError."""
    n, shield, max_ammo, seen_n = 1, False, False, False
    for word in text.lower().split():
        if word.isdigit() and not seen_n:
            n, seen_n = int(word), True
        elif word == "shield":
            shield = True
        elif word in ("maxammo", "max_ammo"):
            max_ammo = True
        else:
            raise ValueError(f"unknown word {word!r}: expected a count, 'shield' or 'maxammo'")
    return n, shield, max_ammo


def parse_at(text: str) -> tuple:
    """`at=` value -> ("cursor",) | ("ring", r) | ("xy", x, y). Raises ValueError with the reason."""
    t = text.strip().lower()
    if t in ("cursor", "mouse"):
        return ("cursor",)
    if t.startswith("ring:"):
        try:
            r = float(t[5:])
        except ValueError:
            raise ValueError("ring:<r> needs a radius in tiles, like ring:8") from None
        if not (0 < r < 1000):
            raise ValueError("ring radius must be more than 0 tiles")
        return ("ring", r)
    if t.startswith(("closet", "front")):
        head, _, rest = t.partition(":")
        rest = rest.lstrip("#")
        if head not in ("closet", "front") or not rest.isdigit():
            raise ValueError("expected closet:#<id> or front:#<id> (a barricade id: 'objects' overlay, 'barricades')")
        return (head, int(rest))
    parts = t.split(",")
    if len(parts) == 2:
        try:
            return ("xy", float(parts[0]), float(parts[1]))
        except ValueError:
            pass
    raise ValueError("expected cursor, ring:<r>, closet:#<id>, front:#<id> or x,y (tiles)")


def _at_problem(text: str) -> str | None:
    try:
        parse_at(text)
    except ValueError as e:
        return str(e)
    return None


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, INT, ONOFF, REST, Arg, CommandError, did_you_mean

    def spawn_(ctx, key, w1=None, w2=None, w3=None, at="cursor", tier=None):
        world = ctx.require_world()
        n, shield, max_ammo = parse_spawn_extra(" ".join(w for w in (w1, w2, w3) if w))
        scale = None
        if tier is not None:                     # a round tier's hidden scaling (doc 04 §4) on this difficulty
            row = balance.SCALING_TIERS[tier][world.difficulty]
            scale = (row["hp"], row["dmg"])
        if shield and not shield_ok(key):
            raise CommandError(f"{key} can't carry an Energy Shield (never: {', '.join(balance.SHIELD_NEVER)}).")
        if max_ammo and not carrier_ok(key):
            raise CommandError(f"{key} can't carry the Max Ammo (never: {', '.join(balance.MAX_AMMO_NEVER)}).")
        flags = {"shield": shield, "max_ammo": max_ammo}
        how = parse_at(at)
        p = world.player
        if how[0] == "cursor":
            aim = p.intent.aim if p is not None else None
            if aim is None:
                raise CommandError("No mouse position yet: use at=ring:<r> or at=x,y.")
            spots = spawn_points(world, "cursor", n, key, aim[0], aim[1])
        elif how[0] in ("closet", "front"):
            b = world.barricades.get(how[1])
            if b is None:
                raise CommandError(f"No barricade #{how[1]}: 'barricades' lists them, the 'objects' overlay shows them.")
            if how[0] == "closet":
                made, problems = [], []
                for _ in range(n):
                    try:
                        c = barricades.spawn_in_closet(world, key, b.id, origin="spawn command", **flags)
                        if scale is not None:
                            c.set_tier(*scale)
                        made.append(c)
                    except ValueError as e:
                        problems.append(str(e))
                if not made:
                    raise CommandError(f"Nothing spawned: {problems[0]}.")
                out = [f"{len(made)} {key} inside barricade #{b.id}: " + ", ".join(f"#{c.id}" for c in made) + "."]
                if problems:
                    out.append(f"{len(problems)} not placed: {problems[0]}.")
                return out
            fx, fy = barricades.front_point(b, key)
            spots = spawn_points(world, "xy", n, key, fx, fy)
        elif how[0] == "ring":
            spots = spawn_points(world, "ring", n, key, radius=how[1])
        else:
            spots = spawn_points(world, "xy", n, key, how[1], how[2])
        made, problems = [], []
        for sx, sy in spots:
            try:
                made.append(spawn(world, key, sx, sy, origin="spawn command", tier=scale, **flags))
            except ValueError as e:
                problems.append(str(e))
        if not made:
            raise CommandError(f"Nothing spawned: {problems[0]}.")
        out = [f"{len(made)} {key} ({behavior(key)}): " + ", ".join(f"#{c.id}" for c in made[:8])
               + (" ..." if len(made) > 8 else "") + "."]
        if problems:
            out.append(f"{len(problems)} not placed: {problems[0]}.")
        return out

    def kill_(ctx, what):
        world = ctx.require_world()
        word = what.strip().lstrip("#")
        if word.isdigit():
            c = next((c for c in world.creatures if c.id == int(word) and c.family != "dummy"), None)
            if c is None or c.dead:
                raise CommandError(f"No living creature #{word}.")
            kill(world, c)
            return f"{c.name} killed."
        if word not in balance.ENEMIES:
            raise CommandError(did_you_mean(word, list(balance.ENEMIES), "creature"))
        n = sum(kill(world, c) for c in alive(world) if c.key == word)
        return f"{n} {word} killed."

    def killall_(ctx, closets=None):
        n = killall(ctx.require_world(), closets=closets == "closets")
        where = " (inside barricades too)" if closets else " outside barricades ('killall closets': inside too)"
        return f"{n} creature(s) killed{where}; lane dummies stay ('dummy clear')."

    def ai(ctx, state=None):
        world = ctx.require_world()
        on = (not world.ai_on) if state is None else state == "on"
        set_ai(world, on)
        return f"AI {'on' if on else 'off: creatures stand still (hits, knockback and physics still work)'}."

    def anim(ctx, state, scope=None):
        world = ctx.require_world()
        if scope == "all":
            targets = alive(world)
        else:
            dev = ctx.require_dev()
            c = dev.inspector.creature(world)
            if c is None:
                raise CommandError("No creature inspected: middle click one, or add 'all'.")
            targets = [c]
        value = None if state == "off" else state
        for c in targets:
            c.anim = value
        return f"Animation {'back to normal' if value is None else value} on {len(targets)} creature(s)."

    def creatures_(ctx):
        world = ctx.require_world()
        living = alive(world)
        if not living:
            return "No creatures (lane dummies not listed)."
        now = world.time
        lines = [f"{len(living)} alive (AI {'on' if world.ai_on else 'off'}):"]
        for c in living[:balance.DEV_LOG_TAIL * 3]:
            lines.append(f"  #{c.id} {c.key} ({behavior(c.key)}) {c.state} · hp {round(c.hp, 2):g}/{c.max_hp:g} · "
                         f"{c.x:.1f},{c.y:.1f} · {c.steer} · windup {c.windup_left(now):.2f}")
        if len(living) > balance.DEV_LOG_TAIL * 3:
            lines.append(f"  ... {len(living) - balance.DEV_LOG_TAIL * 3} more")
        return lines

    def expect_creatures(ctx, key, what):
        world = ctx.require_world()
        matches = [c for c in alive(world) if c.key == key]
        if what == "full_hp":
            if not matches or any(abs(c.hp - c.max_hp) > 1e-6 for c in matches):
                detail = "none alive" if not matches else ", ".join(f"#{c.id} {c.hp:g}/{c.max_hp:g}" for c in matches)
                msg = f"creatures expect {key} full_hp FAILED ({detail})"
                world.emit("error", msg)
                raise CommandError(msg)
            return f"creatures expect {key} full_hp: OK ({len(matches)} alive at full HP)."
        raise CommandError(f"unknown check {what!r}")

    def count_ok(v):
        return None if 1 <= v <= balance.CREATURE_MAX else f"must be 1 to {balance.CREATURE_MAX}"

    def extra_ok(v):
        try:
            n, _s, _m = parse_spawn_extra(v)
        except ValueError as e:
            return str(e)
        return count_ok(n)

    words = [Arg(f"w{i}", "str", optional=True, check=extra_ok, what="word",
                 help="n (a count), shield, maxammo: in any order") for i in (1, 2, 3)]
    reg.add("spawn", spawn_, args=[Arg("key", CHOICE, choices=lambda ctx: keys(), what="creature")] + words,
            options=[Arg("at", "str", default="cursor", check=_at_problem,
                         help="cursor (default), ring:<r> around the player, closet:#id (inside a barricade), "
                              "front:#id (in front of it), or x,y in tiles"),
                     Arg("tier", INT, check=lambda v: None if v in balance.SCALING_TIERS else
                         f"must be one of {', '.join(str(t) for t in balance.SCALING_TIERS)}",
                         help="round tier: its hidden HP / damage scaling on this difficulty")],
            help="spawn creatures, optionally with an Energy Shield / carrying the Max Ammo (stand-ins: unbuilt keys)",
            example="spawn zombie 3 shield at=ring:8")
    def what_ok(v):
        w = v.strip().lstrip("#")
        if w.isdigit() or w in balance.ENEMIES:
            return None
        return did_you_mean(w, list(balance.ENEMIES), "creature").rstrip(".") + " (or a #id)"

    reg.add("kill", kill_, args=[Arg("what", REST, check=what_ok, choices=lambda ctx: keys(),
                                     help="#id or a creature type")],
            help="kill one creature (#id) or every one of a type (no coins)", example="kill zombie")
    reg.add("killall", killall_, args=[Arg("closets", CHOICE, optional=True, choices=["closets"])],
            help="kill every creature outside barricades (closets: inside too; no coins; lane dummies stay)")
    reg.add("ai", ai, args=[Arg("state", ONOFF, optional=True)], help="ai off: creatures stand still")
    reg.add("anim", anim, args=[Arg("state", CHOICE, choices=list(ANIM_STATES) + ["off"], what="animation state"),
                                Arg("scope", CHOICE, optional=True, choices=["all"])],
            help="force a look state on the inspected creature (or all) for art checks; off = normal",
            example="anim windup all")
    reg.add("creatures", creatures_, help="list the living creatures")
    reg.add("creatures expect", expect_creatures,
            args=[Arg("key", CHOICE, choices=lambda ctx: keys(), what="creature"),
                  Arg("what", CHOICE, choices=["full_hp"])],
            help="automation check: assert every living creature of a type matches a condition (e.g. full_hp)")
