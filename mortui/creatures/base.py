"""Creature base (doc 03 §4-§5): the basic melee chaser every creature starts from. Pure module: no pygame.

Stats come from balance.ENEMIES[key] and are read LIVE (F5 changes speed, range, wind-up... at once); the
HP a creature was made with is rescaled by `refresh` when ENEMIES changes.

State machine (`state`, `state_time`):
    walk     follows the ground flow field toward the player (close by with a clear walking line:
             straight at the player, FLOW_DIRECT_RADIUS); already within attack_range it holds its spot
             (so a crowd rings the player instead of piling in); `idle` when it has nowhere to go (no field
             yet, `ai off`, `notarget`, the player dead or unreachable)
    windup   started when the player is within attack_range (EDGE to edge) and the cooldown is over. It
             stands still and turns toward the player for `windup` s (white flash + orange glow tell)
    attack   the wind-up ended: the hit lands ONLY if the player is still within attack_range +
             MELEE_HIT_LENIENCY (edge to edge), else it misses (the dodge). The strike pose lasts
             ATTACK_STRIKE_TIME; the cooldown runs from the hit.
    dying    killed: collapses and fades for DEATH_FADE_TIME, then `gone` (the world removes it)
A knife hit (`interrupts`) cancels a wind-up. Knockback pushes with kb_resist (combat.knockback_speed);
no new wind-up starts while a push is still moving it (so a cancel isn't undone on the same step).

Movement: walking velocity (accelerates in CREATURE_ACCEL_TIME) + knockback + soft separation from the
creatures around it (spatial hash, never all pairs), then circle vs tiles (MapState.blocks_creature).
Creatures are solid against the player: a creature never stays inside the player's circle (it is moved
out; the player is never pushed by a creature walking into it, and can't walk into one either).

Inside a barricade (slice 6, systems/barricades.py): `barricade` is set while it is in the closet. It
walks to its opening, `break`s planks (state), walks out through the empty plank tiles only
(MapState.exit_blocker) and never attacks the player from inside. Fully out = a normal creature for good.
`in_closet` (center behind the plank row) keeps guns off it; melee reaches in.

Slice 13: the Energy Shield modifier (`shield`: the next hit is absorbed whole, systems/combat.py) and the Max
Ammo carrier (`max_ammo`: it drops Max Ammo where it dies, systems/pickups.py), both set at spawn (the round's
picks, or `spawn ... shield maxammo`). `ranged` creatures (creatures/skeleton.py) need a clear SHOT line instead of
a melee line and fire a projectile instead of striking.

Slice 21: STUN (systems/status.py): a stunned creature can't move (knockback still carries it) or attack; the stun
cancels its wind-up, fuse or plank hit (`on_stun` -> `interrupt`). Its state is `idle` while stunned (the look adds
the stars). Damage over time is ticked by systems/status.update_dots, not here.

Every creature has: id, key, name, look, state, state_time, facing, position, hitbox, hp, max_hp,
coin_mult, kb_resist, in_closet, barricade, dead, shield, max_ammo, on_hit, push, interrupt, die, update,
debug_info.
"""

from __future__ import annotations

import math

import balance
from mortui.systems import barricades as bar
from mortui.systems import bob
from mortui.systems import roundplan as rp
from mortui.systems import status
from mortui.systems import player as player_sys
from mortui.systems.combat import Hit
from mortui.world import flowfield, physics

STATES = ("idle", "walk", "windup", "attack", "break", "fuse", "dying")      # fuse: Bomb Skeletons (slice 14)
ANIM_STATES = ("idle", "walk", "windup", "attack", "break", "fuse", "hurt", "knocked", "dying",
               "drop", "summon")      # `anim` (art checks); drop / summon: the Spider Queen (slice 22)


def shield_ok(key: str) -> bool:
    """Can this creature carry an Energy Shield? (doc 03 §3: never 1-tile creatures, Babies, bosses)"""
    return key in balance.ENEMIES and key not in balance.SHIELD_NEVER


def carrier_ok(key: str) -> bool:
    """Can this creature carry the Max Ammo? (doc 04 §7: never Bats or Bombers; dropped Babies / bosses aren't
    planned round creatures)"""
    return key in balance.ENEMIES and key not in balance.MAX_AMMO_NEVER


class Creature:
    family = "standin"                       # zombie, spider... (a stand-in until its slice)
    ranged = False                           # shoots (Skeleton) instead of striking
    flies = False                            # Bats: the flying field and flyer physics (over `+`)

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        self.id = cid
        self.key = key
        self.x, self.y = x, y
        self.origin = origin                 # where it came from: "spawn command", "wave 2 #12" (slice 7)
        self.tier_hp = 1.0                   # hidden round scaling (slice 7, set_tier)
        self.tier_dmg = 1.0
        self.max_hp = rp.scaled_hp(self.stats["hp"], self.tier_hp)
        self.hp = self.max_hp
        self.vx = self.vy = 0.0              # walking velocity (tiles / s)
        self.kbx = self.kby = 0.0            # knockback velocity
        self.sepx = self.sepy = 0.0          # separation push this step (diagnostics)
        self.facing = 0.0
        self.state = "idle"
        self.state_time = 0.0
        self.in_closet = False               # center behind a plank row: guns can't hit it (slice 6)
        self.barricade: int | None = None    # the barricade it is inside (None once it is out)
        self.window: tuple[int, ...] | None = None    # the opening (plank tiles) it committed to
        self.break_slot: int | None = None   # the plank tile it is hitting
        self.break_start: float | None = None
        self.planks_broken = 0
        self.bob_window: tuple[int, ...] | None = None   # Bob wall opening it committed to (slice 36)
        self.bob_break_slot: int | None = None
        self.bob_break_start: float | None = None
        self.bob_side = 0                                # which side of Bob's wall (-1 / +1) it breaks from
        self._exit_goal: tuple[float, float] | None = None    # its opening is open: where it walks out to
        self.dead = False
        self.dev_killed = False              # killed by `kill` / `killall` / `endround` (no Volatile blast)
        self.gone = False                    # faded out: the world removes it
        self.died_at: float | None = None
        self.death_cause = ""
        self.last_hit_time = -1.0
        self.last_hit_by = ""
        self.last_push = (0.0, 0.0)
        self.windup_start: float | None = None
        self.cooldown_until = 0.0
        self.attack_time = -1.0              # when the last attack resolved
        self.steer = "idle"                  # how it moved this step: idle / field / direct / wait / none
        self.goal: tuple[float, float] | None = None   # the point it walked toward (ai overlay)
        self.stride = 0.0                    # tiles walked (rig step cycle)
        self.attacks = self.landed = self.missed = 0
        self.anim: str | None = None         # `anim <state>`: forced look (art checks); logic unaffected
        self.shield = False                  # Energy Shield: absorbs the next hit whole (slice 13)
        self.shield_broken_at: float | None = None
        self.shield_blast: tuple | None = None    # (weapon, shot) of the Shotgun blast that broke it
        self.max_ammo = False                # carries the round's Max Ammo (drops it where it dies)
        self.slows: dict[str, tuple[float, float]] = {}    # source -> (amount, until): systems/status.py (slice 20)
        self.slow_now = 0.0                  # the strongest slow this step (its speed x (1 - slow_now))
        self.stun_until: float | None = None # stunned until this game time (systems/status.py, slice 21)
        self.stun_source = ""
        self.stuns = 0
        self._fresh = False                  # the state was set during this step
        self._dt = 0.0

    # ---- what other systems read -----------------------------------------------------------------
    @property
    def stats(self) -> dict:
        return balance.ENEMIES[self.key]

    @property
    def name(self) -> str:
        return f"{self.key}#{self.id}"

    @property
    def look(self) -> str:
        return self.key

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return self.stats["hitbox"] / 2

    @property
    def coin_mult(self) -> float:
        return self.stats["coin_mult"]

    @property
    def kb_resist(self) -> float:
        return self.stats["kb_resist"]

    @property
    def speed(self) -> float:
        """Top walking speed (tiles / s), slowed by the strongest slow on it (doc 05 §2: slows don't stack)."""
        return self.stats["speed"] * balance.PLAYER_SPEED * (1.0 - self.slow_now)

    @property
    def reach(self) -> float:
        """Melee attack range, edge to edge (doc 03 §7 attack_range)."""
        return self.stats["attack_range"]

    @property
    def hold_reach(self) -> float:
        """Closer than this (edge to edge, clear line) it stops walking and stands (crowds ring the player).
        Bombers press on (0)."""
        return self.reach

    @property
    def cooldown(self) -> float:
        cd = self.stats["cooldown"]
        return balance.STANDIN_COOLDOWN if cd is None else cd

    def can_reach(self, world, other) -> bool:
        """Within reach AND nothing between them that stops melee (walls, closed doors, `O`)."""
        return self.edge_distance(other) <= self.reach and self.melee_clear(world, other)

    def melee_clear(self, world, other) -> bool:
        dx, dy = other.x - self.x, other.y - self.y
        dist = math.hypot(dx, dy)
        edge = dist - other.hitbox
        if dist < 1e-9 or edge <= 0:
            return True
        return physics.ray_tiles(world.map.blocks_melee, self.x, self.y, dx / dist, dy / dist, edge) >= edge - 1e-9

    def edge_distance(self, other) -> float:
        """Edge to edge (between hitbox circles), doc 03 §4. Negative when they overlap."""
        return math.hypot(other.x - self.x, other.y - self.y) - self.hitbox - other.hitbox

    def windup_left(self, now: float) -> float:
        if self.state != "windup" or self.windup_start is None:
            return 0.0
        return max(0.0, self.windup_start + self.stats["windup"] - now)

    def debug_info(self, now: float | None = None) -> dict:
        s = self.stats
        info = {"id": self.id, "type": self.key, "behavior": self.family, "look": self.look,
                "hp": f"{round(self.hp, 3):g} / {self.max_hp:g}", "tier": f"hp x{self.tier_hp:g}, dmg x{self.tier_dmg:g}",
                "state": f"{self.state} {self.state_time:.2f} s" + (f" (anim {self.anim})" if self.anim else ""),
                "steer": self.steer, "pos": (round(self.x, 2), round(self.y, 2)),
                "facing": round(math.degrees(self.facing), 1),
                "speed": f"{math.hypot(self.vx, self.vy):.2f} / {self.speed:g} t/s",
                "knockback": f"{math.hypot(self.kbx, self.kby):.2f} t/s (kb_resist {self.kb_resist:g})",
                "attack": f"range {self.reach:g} (+{balance.MELEE_HIT_LENIENCY:g}) · windup {s['windup']:g} s "
                          f"· cooldown {self.cooldown:g} s",
                "attacks": f"{self.attacks} ({self.landed} landed, {self.missed} missed)",
                "coin_mult": self.coin_mult, "origin": self.origin,
                "barricade": ("-" if self.barricade is None else
                              f"#{self.barricade} in closet {self.in_closet}, opening "
                              f"{'-' if self.window is None else ','.join(str(i + 1) for i in self.window)}, "
                              f"hitting {'-' if self.break_slot is None else self.break_slot + 1}, "
                              f"{self.planks_broken} broken"),
                "statuses · shield": f"{status.describe(self, now) if now is not None else '-'} · "
                                     f"{self.stun_text(now)} · {self.shield_text(now)}",
                "carrier": "Max Ammo" if self.max_ammo else "-"}
        if now is not None:
            info["windup left"] = f"{self.windup_left(now):.2f} s"
            info["cooldown left"] = f"{max(0.0, self.cooldown_until - now):.2f} s"
        if self.dead:
            info["dead"] = f"by {self.death_cause}"
        return info

    def stun_text(self, now: float | None = None) -> str:
        if now is None or not status.stunned(self, now):
            return f"stuns {self.stuns}" if self.stuns else "not stunned"
        return f"STUNNED {status.stun_left(self, now):.2f} s ({self.stun_source})"

    def shield_text(self, now: float | None = None) -> str:
        if self.shield:
            return "Energy Shield"
        if self.shield_broken_at is not None:
            ago = "" if now is None else f" {now - self.shield_broken_at:.1f} s ago"
            return f"broken{ago}"
        return "-"

    def set_tier(self, hp_mult: float, dmg_mult: float) -> None:
        """The round's hidden scaling (doc 04 §4): max HP = round(base x hp), every hit x dmg. Keeps the HP
        fraction (a fresh creature: full HP)."""
        frac = self.hp / self.max_hp if self.max_hp else 1.0
        self.tier_hp, self.tier_dmg = float(hp_mult), float(dmg_mult)
        self.max_hp = rp.scaled_hp(self.stats["hp"], self.tier_hp)
        self.hp = self.max_hp * frac

    # ---- hits (systems/combat.hit_creature calls these) ------------------------------------------
    def on_hit(self, world, hit, removed: float) -> None:
        self.last_hit_time = world.time
        self.last_hit_by = hit.source

    def push(self, direction: tuple[float, float], speed: float) -> None:
        if self.dead or speed <= 0:
            return
        self.kbx += direction[0] * speed
        self.kby += direction[1] * speed
        self.last_push = direction

    def on_stun(self, world, source: str) -> None:
        """A stun starts (systems/status.stun): the wind-up / fuse / plank hit is cancelled."""
        self.interrupt(world, f"stun ({source})")

    def interrupt(self, world, source: str) -> None:
        """A knife / hammer hit cancels the wind-up (doc 03 §4), or the plank it is hitting (barricade or Bob wall)."""
        if self.state == "break" and not self.dead:
            if self.barricade is not None:
                bar.stop_hitting(world.barricades.get(self.barricade), self)
            else:
                bob.stop_hitting(getattr(getattr(world, "bob", None), "wall", None), self)
            self._set_state("walk")
            return
        if self.state == "windup" and not self.dead:
            world.emit("creature", f"{self.name} wind-up cancelled by {source}", what="interrupt", target=self.id,
                       key=self.key)
            self.windup_start = None
            self._set_state("walk")

    def die(self, world, cause: str) -> None:
        if self.dead:
            return
        self.dead = True
        self.hp = 0.0
        self.died_at = world.time
        self.death_cause = cause
        self.vx = self.vy = 0.0
        self.windup_start = None
        if self.max_ammo:                    # doc 04 §7: where it dies (inside a barricade: room side)
            from mortui.systems import pickups
            self.max_ammo = False
            pickups.drop_max_ammo(world, self.x, self.y, self.name, self.barricade)
        if self.barricade is not None:
            bar.detach(world, self)
        bob.stop_hitting(getattr(getattr(world, "bob", None), "wall", None), self)
        self.bob_window = None
        self._set_state("dying")

    # ---- per step --------------------------------------------------------------------------------
    def update(self, world, dt: float) -> None:
        now = world.time
        if self.dead:
            self.state_time += dt
            if self.state_time >= balance.DEATH_FADE_TIME - balance.TIME_EPSILON:
                self.gone = True
            return
        self._knockback_decay(dt)
        self._dt = dt
        self.slow_now = status.slow_of(self, now)[0] if self.slows else 0.0
        if self.slows and self.slow_now <= 0.0:
            self.slows.clear()                   # every slow ran out
        if self.stun_until is not None:
            if status.stunned(self, now):
                self._stunned_step(world, dt)
                return
            self.stun_until = None
            world.emit("status", f"{self.name} stun over", what="stun_end", target=self.id)
        self._exit_goal = None
        b = None
        if self.barricade is not None:
            b = world.barricades.get(self.barricade)
            if b is None:
                bar.detach(world, self)
            elif self.state not in ("windup", "attack") and self._closet_update(world, b, dt):
                return              # walking to / hitting its planks: no attacks from behind planks
        elif getattr(getattr(world, "bob", None), "wall", None) is not None and bob.creature_step(world, self, dt):
            return                  # walking to / breaking Bob's temporary plank wall (slice 36)
        elif self.state == "break":
            self._set_state("walk")
        p = world.player
        active = (world.ai_on and p is not None and not p.dead and not p.notarget)
        if self.state == "windup":
            if not active:
                self.windup_start = None
                self._set_state("idle")
            else:
                self._turn_to(math.atan2(p.y - self.y, p.x - self.x), dt)
                if now >= self.windup_start + self.stats["windup"] - balance.TIME_EPSILON:
                    self._resolve_attack(world, p, now)
        elif self.state == "attack" and self.state_time >= balance.ATTACK_STRIKE_TIME - balance.TIME_EPSILON:
            self._set_state("walk" if active else "idle")

        rooted = self.state in ("windup", "attack")
        if active and not rooted:
            want = self._steer(world, p)
        else:
            want = None
            self.steer = "none" if not world.ai_on else ("rooted" if rooted else "idle")
            self.goal = None
        self._walk(world, want, dt)

        pushed = math.hypot(self.kbx, self.kby) > balance.CREATURE_KNOCKBACK_STOP
        if (active and not pushed and self.state in ("idle", "walk")
                and now >= self.cooldown_until - balance.TIME_EPSILON):
            if self.can_reach(world, p):
                self._start_windup(world, p, now)
        if self.state in ("idle", "walk"):
            moving = math.hypot(self.vx, self.vy) > balance.CREATURE_KNOCKBACK_STOP
            self._set_state("walk" if moving else "idle", dt)
        elif not self._fresh:
            self.state_time += dt                             # a state set this step starts at 0
        self._fresh = False
        if b is not None and self.barricade is not None:
            self._check_exit(world, b)

    def _stunned_step(self, world, dt: float) -> None:
        """Stunned: no walking, no attacks; knockback and separation still move it."""
        self.vx = self.vy = 0.0
        self.windup_start = None
        self.steer, self.goal = "stunned", None
        b = world.barricades.get(self.barricade) if self.barricade is not None else None
        if b is not None:
            bar.stop_hitting(b, self)
        bob.stop_hitting(getattr(getattr(world, "bob", None), "wall", None), self)
        self._walk(world, None, dt)
        self._set_state("idle", dt)
        self._fresh = False
        if b is not None and self.barricade is not None:
            self._check_exit(world, b)

    def _knockback_decay(self, dt: float) -> None:
        if self.kbx or self.kby:
            k = math.exp(-balance.CREATURE_KNOCKBACK_DECAY * dt)
            self.kbx, self.kby = self.kbx * k, self.kby * k
            if math.hypot(self.kbx, self.kby) < balance.CREATURE_KNOCKBACK_STOP:
                self.kbx = self.kby = 0.0

    def _steer(self, world, p) -> tuple[float, float] | None:
        """Unit direction to walk this step, or None (stand). Close with a clear line: straight at the
        player; else the flow field's arrow."""
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if dist < 1e-9:
            self.steer, self.goal = "direct", (p.x, p.y)
            return None
        edge = dist - self.hitbox - p.hitbox
        if edge <= self.hold_reach and self.melee_clear(world, p):
            self.steer, self.goal = "hold", (p.x, p.y)     # in reach: stand and attack (crowds ring, not stack)
            self._turn_to(math.atan2(dy, dx), self._dt)
            return None
        if self._exit_goal is not None:                      # in its open opening: walk out first
            gx, gy = self._exit_goal
            self.steer, self.goal = "exit", (gx, gy)
            d = math.hypot(gx - self.x, gy - self.y)
            return ((gx - self.x) / d, (gy - self.y) / d) if d > 1e-9 else None
        if edge <= balance.FLOW_DIRECT_RADIUS and physics.walk_clear(self.move_blocker(world), self.x, self.y,
                                                                     p.x, p.y, self.hitbox):
            self.steer, self.goal = "direct", (p.x, p.y)
            return dx / dist, dy / dist
        flow = self.flow_of(world)
        field = flow.field
        if field is None:
            self.steer, self.goal = "wait", None             # the first field is still being built
            return None
        nxt = flowfield.next_tile(field, flow.grid, math.floor(self.x), math.floor(self.y))
        if nxt is None:
            self.steer, self.goal = "unreached", None        # not reachable from the player (locked room)
            return None
        gx, gy = nxt[0] + 0.5, nxt[1] + 0.5
        self.steer, self.goal = "field", (gx, gy)
        d = math.hypot(gx - self.x, gy - self.y)
        return ((gx - self.x) / d, (gy - self.y) / d) if d > 1e-9 else None

    def _closet_update(self, world, b, dt: float) -> bool:
        """Inside a barricade (systems/barricades.py): walk to the opening and break planks. Returns True when
        this step is done here; False once its opening is open (`_exit_goal` set): then it moves like a
        creature outside (walks out, and fights the player standing in the doorway)."""
        now = world.time
        p = world.player
        active = world.ai_on and p is not None and not p.dead
        want = None
        hitting = False
        pushed = math.hypot(self.kbx, self.kby) > balance.CREATURE_KNOCKBACK_STOP
        if active:
            what, goal = bar.plan(world, b, self)
            if what == "exit":
                bar.stop_hitting(b, self)
                self._exit_goal = goal
                return False
            self.goal = goal
            if not pushed and bar.at_planks(b, self):
                hitting = bar.hit_planks(world, b, self, now)
                self.steer = "break" if hitting else "wait"
                self._turn_to(math.atan2(b.out[1], b.out[0]), dt)
            else:
                bar.stop_hitting(b, self)
                self.steer = "closet"
                dx, dy = goal[0] - self.x, goal[1] - self.y
                d = math.hypot(dx, dy)
                if d > balance.BARRICADE_STAND_GAP:
                    want = (dx / d * min(1.0, d), dy / d * min(1.0, d))    # slows down onto its spot
                else:
                    self._turn_to(math.atan2(b.out[1], b.out[0]), dt)
        else:
            bar.stop_hitting(b, self)
            self.steer = "none" if not world.ai_on else "idle"
            self.goal = None
        self._walk(world, want, dt)
        if hitting:
            self._set_state("break", dt)
        else:
            moving = math.hypot(self.vx, self.vy) > balance.CREATURE_KNOCKBACK_STOP
            self._set_state("walk" if moving else "idle", dt)
        self._fresh = False
        self._check_exit(world, b)
        return True

    def _check_exit(self, world, b) -> None:
        """Center behind the plank row = in the closet (guns can't hit it). Whole circle past it = out."""
        outer = b.outer(self.x, self.y)
        self.in_closet = outer < 0
        if outer >= self.hitbox - balance.BARRICADE_EXIT_SLACK:
            bar.exit_creature(world, b, self)

    def blocker(self, world):
        """What stops this creature: map tiles (move_blocker), plus its own way out while inside."""
        return world.map.exit_blocker(self.barricade) if self.barricade is not None else self.move_blocker(world)

    def move_blocker(self, world):
        """Tiles it can't move through outside a barricade (Bats: blocks_flyer)."""
        return world.map.blocks_creature

    def flow_of(self, world):
        """The flow field builder it follows (Bats: world.flow_fly)."""
        return world.flow

    def _walk(self, world, want: tuple[float, float] | None, dt: float, blocked=None) -> None:
        speed = self.speed
        tx, ty = (want[0] * speed, want[1] * speed) if want is not None else (0.0, 0.0)
        self.vx, self.vy = player_sys.approach(self.vx, self.vy, tx, ty,
                                               speed / balance.CREATURE_ACCEL_TIME * dt)
        if want is not None:
            self._turn_to(math.atan2(want[1], want[0]), dt)
        dx = (self.vx + self.kbx + self.sepx) * dt
        dy = (self.vy + self.kby + self.sepy) * dt
        if blocked is None:
            blocked = self.blocker(world)
        if dx or dy:
            ox, oy = self.x, self.y
            self.x, self.y = physics.move_circle(blocked, self.x, self.y, self.hitbox, dx, dy)
            self.stride += math.hypot(self.x - ox, self.y - oy)
        p = world.player
        if p is not None and not p.dead:                     # solid against the player
            nx, ny = physics.push_from_circles(self.x, self.y, self.hitbox, ((p.x, p.y, p.hitbox),))
            if (nx, ny) != (self.x, self.y):
                self.x, self.y = physics.push_out(blocked, nx, ny, self.hitbox)

    def separate(self, world) -> None:
        """Soft push apart from overlapping creatures (doc 03 §4): they surround instead of stacking.
        The world calls it for every creature BEFORE any of them moves (one snapshot, hash in sync)."""
        sx = sy = 0.0
        r = self.hitbox
        reach = r + world.max_creature_radius
        for o in world.spatial.query(self.x, self.y, reach):
            if o is self or o.dead or getattr(o, "family", "") == "dummy":
                continue
            if getattr(o, "in_closet", False) != self.in_closet or (
                    self.in_closet and getattr(o, "barricade", None) != self.barricade):   # never through a plank row
                continue
            dx, dy = self.x - o.x, self.y - o.y
            need = r + o.hitbox
            d2 = dx * dx + dy * dy
            if d2 >= need * need:
                continue
            d = math.sqrt(d2)
            if d < 1e-9:                                      # exactly stacked: split by id, no randomness
                a = (self.id * 2.399963) % (2 * math.pi)
                dx, dy, d = math.cos(a), math.sin(a), 1.0
            push = (need - d) * balance.SEPARATION_STRENGTH
            sx += dx / d * push
            sy += dy / d * push
        s = math.hypot(sx, sy)
        if s > balance.SEPARATION_MAX:
            sx, sy = sx / s * balance.SEPARATION_MAX, sy / s * balance.SEPARATION_MAX
        self.sepx, self.sepy = sx, sy

    def _turn_to(self, angle: float, dt: float) -> None:
        diff = (angle - self.facing + math.pi) % (2 * math.pi) - math.pi
        turn = balance.CREATURE_TURN_RATE * dt
        self.facing = angle if abs(diff) <= turn else self.facing + math.copysign(turn, diff)
        self.facing = (self.facing + math.pi) % (2 * math.pi) - math.pi

    def _start_windup(self, world, p, now: float) -> None:
        self.windup_start = now
        self.vx = self.vy = 0.0
        self._set_state("windup")
        self.attacks += 1
        world.emit("creature", f"{self.name} wind-up {self.stats['windup']:g} s (player {self.edge_distance(p):.2f} "
                               f"tiles, edge to edge)", what="windup", target=self.id, key=self.key)

    def _melee_hit(self, s: dict) -> Hit:
        return Hit(s["damage"], self.name, s["armor_pierce"], (self.x, self.y), self.tier_dmg,
                   kind="melee", sender=self.id, sender_ref=self)

    def _resolve_attack(self, world, p, now: float) -> None:
        """End of the wind-up: the dodge rule (doc 03 §4)."""
        s = self.stats
        edge = self.edge_distance(p)
        reach = self.reach + balance.MELEE_HIT_LENIENCY
        self.windup_start = None
        self.attack_time = now
        self.cooldown_until = now + self.cooldown
        self._set_state("attack")
        blocked = not self.melee_clear(world, p)
        if edge <= reach and not blocked:
            self.landed += 1
            player_sys.queue_hit(p, self._melee_hit(s))
            world.emit("creature", f"{self.name} attack lands (player {edge:.2f} <= {reach:g} tiles)", what="attack",
                       target=self.id, key=self.key, landed=True, x=self.x, y=self.y, angle=self.facing)
        else:
            self.missed += 1
            why = "a wall in between" if blocked else f"dodged (player {edge:.2f} > {reach:g} tiles)"
            world.emit("creature", f"{self.name} attack missed: {why}",
                       what="attack", target=self.id, key=self.key, landed=False, x=self.x, y=self.y, angle=self.facing)

    def _set_state(self, state: str, dt: float = 0.0) -> None:
        if state != self.state:
            self.state, self.state_time = state, 0.0
            self._fresh = True
        else:
            self.state_time += dt


def refresh(world, changed: list[str]) -> None:
    """F5 changed ENEMIES: living creatures keep their HP fraction of the new max HP (copied at creation)."""
    if "ENEMIES" not in changed:
        return
    for c in world.creatures:
        if getattr(c, "family", "") == "dummy" or c.dead or c.key not in balance.ENEMIES:
            continue
        new_max = rp.scaled_hp(balance.ENEMIES[c.key]["hp"], c.tier_hp)
        if new_max != c.max_hp:
            c.hp = c.hp / c.max_hp * new_max if c.max_hp else new_max
            c.max_hp = new_max
    world.max_creature_radius = max_radius()


def max_radius() -> float:
    """The biggest creature radius (lane dummies and bosses included): spatial hash queries pad by it."""
    return max([row["hitbox"] / 2 for row in balance.ENEMIES.values()] + [balance.DUMMY_HITBOX_RADIUS]
               + [row["hitbox"] / 2 for row in balance.BOSSES.values()])
