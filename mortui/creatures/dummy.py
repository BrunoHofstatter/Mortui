"""The firing-lane dummy (doc 13 §13.5): a target that doesn't move or attack. Pure module: no pygame.

It takes hits through the shared "shot hits creature" function like every creature, so its HP, coins and
knockback are the real ones. Knockback pushes it (it slides along walls), unless it is `pinned`.
A killed dummy stands up again at its home spot with full HP after DUMMY_RESPAWN_TIME (respawn off: it
stays dead until `dummy clear`). HP can be infinite (`dummy hp=inf`) to measure burst damage.

Every creature (slice 5's base class) has the same surface: id, name, look, state, state_time, facing,
position, hitbox, hp, max_hp, coin_mult, kb_resist, in_closet, dead, on_hit, push, interrupt, die,
update, debug_info.
"""

from __future__ import annotations

import math

import balance
from mortui.world import physics

INF = float("inf")
STATES = ("idle", "hurt", "dying")


class Dummy:
    family = "dummy"
    key = "dummy"

    def __init__(self, cid: int, x: float, y: float, hp: float | None = None, coin_mult: float = 1.0,
                 kb_resist: float = 0.0, respawn: bool = True, pinned: bool = False):
        self.id = cid
        self.x, self.y = x, y
        self.home = (x, y)
        self.max_hp = float(balance.DUMMY_HP if hp is None else hp)
        self.hp = self.max_hp
        self.coin_mult = coin_mult
        self.kb_resist = kb_resist
        self.respawn = respawn
        self.pinned = pinned
        self.in_closet = False                  # barricades arrive in slice 6
        self.slows: dict = {}                   # Slow Bullets lands on dummies too (they never move: lane checks)
        self.slow_now = 0.0
        self.kbx = self.kby = 0.0
        self.facing = 0.0
        self.state = "idle"
        self.state_time = 0.0
        self.dead = False
        self.died_at: float | None = None
        self.last_hit_time = -1.0
        self.last_hit_by = ""
        self.lives = 1                          # stood up this many times (lane: which life a hit belongs to)

    # ---- what other systems read -----------------------------------------------------------------
    @property
    def name(self) -> str:
        return f"dummy#{self.id}"

    @property
    def look(self) -> str:
        return balance.DUMMY_LOOK

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.DUMMY_HITBOX_RADIUS

    def debug_info(self) -> dict:
        hp = "inf" if self.max_hp == INF else f"{self.hp:g} / {self.max_hp:g}"
        return {"id": self.id, "look": self.look, "state": self.state, "state_time": round(self.state_time, 3),
                "pos": (round(self.x, 3), round(self.y, 3)), "hp": hp, "coin_mult": self.coin_mult,
                "kb_resist": self.kb_resist, "knockback": (round(self.kbx, 3), round(self.kby, 3)),
                "respawn": self.respawn, "pinned": self.pinned, "life": self.lives, "dead": self.dead}

    # ---- hits (called by systems/combat.hit_creature) --------------------------------------------
    def on_hit(self, world, hit, removed: float) -> None:
        self.last_hit_time = world.time
        self.last_hit_by = hit.source
        if not self.dead:
            self._set_state("hurt")

    def push(self, direction: tuple[float, float], speed: float) -> None:
        if self.pinned or speed <= 0:
            return
        self.kbx += direction[0] * speed
        self.kby += direction[1] * speed

    def interrupt(self, world, source: str) -> None:
        """A dummy has no wind-up to cancel."""

    def die(self, world, cause: str) -> None:
        self.dead = True
        self.hp = 0.0
        self.died_at = world.time
        self.kbx = self.kby = 0.0
        self._set_state("dying")

    # ---- per step --------------------------------------------------------------------------------
    def update(self, world, dt: float) -> None:
        now = world.time
        if self.dead:
            self.state_time += dt
            if self.respawn and now >= self.died_at + balance.DUMMY_RESPAWN_TIME - balance.TIME_EPSILON:
                self.stand_up(world)
            return
        if self.kbx or self.kby:
            k = math.exp(-balance.CREATURE_KNOCKBACK_DECAY * dt)
            dx, dy = self.kbx * dt, self.kby * dt
            self.kbx, self.kby = self.kbx * k, self.kby * k
            if math.hypot(self.kbx, self.kby) < balance.CREATURE_KNOCKBACK_STOP:
                self.kbx = self.kby = 0.0
            # Creature walkability (closets, one-way plank exits) arrives with slices 5-6.
            self.x, self.y = physics.move_circle(world.map.blocks_player, self.x, self.y, self.hitbox, dx, dy)
        if self.state == "hurt" and now - self.last_hit_time >= balance.CREATURE_HIT_FLASH:
            self._set_state("idle")
        else:
            self.state_time += dt

    def stand_up(self, world) -> None:
        """Respawn at home with full HP (the lane counts it as a new life)."""
        self.dead = False
        self.hp = self.max_hp
        self.x, self.y = self.home
        self.kbx = self.kby = 0.0
        self.died_at = None
        self.lives += 1
        self._set_state("idle")
        world.emit("spawn", f"{self.name} stands up again (life {self.lives})", target=self.id, look=self.look)

    def _set_state(self, state: str) -> None:
        if state != self.state:
            self.state, self.state_time = state, 0.0


def spawn(world, x: float, y: float, hp: float = None, **kw) -> Dummy:
    """A dummy at (x, y) tiles, or the nearest free spot. Raises ValueError if there is none / too many."""
    alive = [c for c in world.creatures if c.family == "dummy"]
    if len(alive) >= balance.DUMMY_MAX:
        raise ValueError(f"already {len(alive)} dummies (DUMMY_MAX)")
    spot = physics.nearest_free(world.map.blocks_player, x, y, balance.DUMMY_HITBOX_RADIUS, balance.DUMMY_SEARCH)
    if spot is None:
        raise ValueError(f"no free spot within {balance.DUMMY_SEARCH} tiles of {x:.1f},{y:.1f}")
    d = Dummy(world.next_id(), spot[0], spot[1], hp, **kw)
    world.creatures.append(d)
    hp_text = "inf" if d.max_hp == INF else f"{d.max_hp:g}"
    world.emit("spawn", f"{d.name} at {d.x:.2f},{d.y:.2f} (hp {hp_text}, coin x{d.coin_mult:g}, "
                        f"kb_resist {d.kb_resist:g}{', pinned' if d.pinned else ''})", target=d.id, look=d.look)
    return d


def clear(world) -> int:
    """Remove every dummy. Returns how many."""
    before = len(world.creatures)
    world.creatures[:] = [c for c in world.creatures if c.family != "dummy"]
    n = before - len(world.creatures)
    if n:
        world.emit("dev", f"{n} dumm{'y' if n == 1 else 'ies'} removed")
    return n


# ---- commands (doc 13 §13.5) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, FLOAT, INT, ONOFF, STR, Arg, CommandError  # noqa: I001

    def hp_ok(v):
        if v.lower() == "inf":
            return None
        try:
            return None if float(v) > 0 else "must be more than 0, or inf"
        except ValueError:
            return "must be a number or inf"

    def at_ok(v):
        if v == "mouse":
            return None
        parts = v.split(",")
        try:
            if len(parts) == 2:
                float(parts[0]), float(parts[1])
                return None
        except ValueError:
            pass
        return "must be x,y (tiles) or mouse"

    def place(ctx, n=1, hp=None, dist=None, angle=None, gap=None, coin=1.0, kb=0.0, pin=None, respawn=None, at=None,
              origin="edge"):
        world = ctx.require_world()
        p = world.player
        r = balance.DUMMY_HITBOX_RADIUS
        if at is not None:
            if dist is not None or angle is not None:
                raise CommandError("Use at= OR dist= / angle=, not both.")
            if at == "mouse":
                aim = p.intent.aim
                if aim is None:
                    raise CommandError("No mouse position yet.")
                x, y = aim
            else:
                x, y = (float(v) for v in at.split(","))
            a = p.facing
        else:
            a = p.facing if angle is None else math.radians(angle)
            d = balance.DUMMY_SPAWN_DISTANCE if dist is None else dist
            # dist: from the player's edge (default) or from its center = the shot origin (doc 05 §2), which is how
            # doc 05 §5.2 measures the Shotgun's distance table (plan §9 #19).
            start = p.hitbox if origin == "edge" else 0.0
            x = p.x + math.cos(a) * (start + d + r)
            y = p.y + math.sin(a) * (start + d + r)
        step = 2 * r + (balance.DUMMY_LINE_GAP if gap is None else gap)
        made = []
        hp_value = None if hp is None else (INF if hp.lower() == "inf" else float(hp))
        try:
            for i in range(n):
                made.append(spawn(world, x + math.cos(a) * step * i, y + math.sin(a) * step * i, hp_value,
                                  coin_mult=coin, kb_resist=kb, pinned=pin == "on", respawn=respawn != "off"))
        except ValueError as e:
            raise CommandError(f"Dummy not placed: {e}.") from None
        where = ", ".join(f"#{d.id} {d.x:.1f},{d.y:.1f}" for d in made[:4]) + (" ..." if len(made) > 4 else "")
        return f"{len(made)} dumm{'y' if len(made) == 1 else 'ies'}: {where}."

    def clear_(ctx):
        n = clear(ctx.require_world())
        return f"{n} dumm{'y' if n == 1 else 'ies'} removed."

    def reset(ctx):
        world = ctx.require_world()
        n = 0
        for c in world.creatures:
            if c.family == "dummy":
                if c.dead:
                    c.stand_up(world)
                c.hp = c.max_hp
                c.x, c.y = c.home
                c.kbx = c.kby = 0.0
                n += 1
        lane = getattr(getattr(ctx, "dev", None), "lane", None)
        if lane is not None:
            lane.reset()
        return f"{n} dumm{'y' if n == 1 else 'ies'} back to full HP at home; lane numbers reset."

    def zero_one(v):
        return None if 0 <= v <= 1 else "must be 0 to 1"

    def count_ok(v):
        return None if 1 <= v <= balance.DUMMY_MAX else f"must be 1 to {balance.DUMMY_MAX}"

    reg.add("dummy", place,
            args=[Arg("n", INT, optional=True, default=1, check=count_ok, help="how many, in a line along the angle")],
            options=[Arg("hp", STR, check=hp_ok, help=f"HP (default {balance.DUMMY_HP:g}) or inf"),
                     Arg("dist", FLOAT, check=lambda v: None if v >= 0 else "must be >= 0",
                         help="tiles from the player, edge to edge"),
                     Arg("angle", FLOAT, help="degrees: 0 east, 90 south, 180 west, 270 north (default: the aim)"),
                     Arg("gap", FLOAT, check=lambda v: None if v >= 0 else "must be >= 0",
                         help="tiles between dummies in a line, edge to edge"),
                     Arg("coin", FLOAT, default=1.0, check=lambda v: None if v >= 0 else "must be >= 0", help="coin_mult"),
                     Arg("kb", FLOAT, default=0.0, check=zero_one, help="kb_resist 0..1"),
                     Arg("pin", ONOFF, help="on: knockback doesn't move it"),
                     Arg("respawn", ONOFF, help="off: stays dead"),
                     Arg("at", STR, check=at_ok, help="x,y in tiles, or mouse"),
                     Arg("origin", CHOICE, default="edge", choices=["edge", "center"],
                         help="dist= from the player's edge (default) or center (the shot origin)")],
            help="firing-lane targets that don't move or attack", example="dummy 5 dist=2 angle=90 hp=inf")
    reg.add("dummy clear", clear_, help="remove every dummy")
    reg.add("dummy reset", reset, help="every dummy back to full HP at home; the lane numbers start over")
