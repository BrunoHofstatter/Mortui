"""The Round 10 boss: the Spider Queen, "Brood Mother" (doc 04 §9.1, doc 12 B4). Pure module: no pygame.

The fight around her (gates, lock-in, phase starts, brood eggs, Max Ammo, her death) is systems/boss.py; this file
is the creature and the pure rules the fight and the tests use:

    lock_line(max_hp, phases, phase)      the HP she can't drop below during `phase` (the next phase's line; 0 last)
    allowed_damage(hp, damage, line)      how much of a hit gets through the HP lock
    brood_spots(n, boss, player, cands, ...)   where a phase's egg sacs go (doc 04 §9.1 "Brood spawn spots")

The creature (Queen) is the basic creature of creatures/base.py with its own stats (balance.BOSSES, fixed per
difficulty: no hidden scaling), body (2.5 tiles across) and brain:
    drop     the entrance (phase 1's summon): she comes down on her thread and lands at `land_at` (a small shake);
             invulnerable, never pushed
    summon   a phase start: rooted, invulnerable BOSS_PHASE_INVULN s (rears up, the sac pulses; eggs on the floor)
    walk / idle   moves on the BIG-BODY field (world.flow_big: tiles with clearance >= 2, so she never wedges between
             the pillars); close with a clear walking line: straight at the player
    windup   `attack_kind` "web" (ranged, aimed where the player is at the release) or "bite" (quick melee, dodge rule)
    attack   the strike pose; dying: legs curl, the sac deflates, BOSS_DEATH_TIME
Modes (the same in every phase): RANGED while >= ranged_brood of her brood live (keeps `keep` tiles away, strafes,
shoots webs every web cooldown); MELEE with fewer (chases and bites). No safe hugging: within `hug` tiles she bites
in ranged mode too. Only her brood counts (creatures with `brood` set by the fight).
HP lock: a hit never takes her below the next phase line until that phase has started (`allowed_damage`); reaching
the line sets `phase_due`, the fight starts the phase. Hits stopped by the lock or the summon's invulnerability show
the gray shimmer (`locked_at`) instead of the white flash. Immune to stuns, slows and damage over time (`boss`), no
melee weapon cancels her wind-ups (`interrupt` does nothing), knockback is mostly resisted (kb_resist).
"""

from __future__ import annotations

import math

import balance
from mortui.creatures.base import Creature
from mortui.creatures.skeleton import shot_clear
from mortui.systems import bob
from mortui.systems import player as player_sys
from mortui.systems.combat import Hit
from mortui.world import flowfield, physics

KEY = "spider_queen"
ATTACKS = ("web", "bite")
WEB_SLOW_SOURCE = "queen web"


# ==================================================================================================
# Pure rules
# ==================================================================================================
def lock_line(max_hp: float, phases: tuple, phase: int) -> float:
    """The HP she can't drop below while `phase` (1-based) is the latest started one: the next phase's line, or 0 in
    the last phase."""
    if phase >= len(phases):
        return 0.0
    return max_hp * phases[phase]


def allowed_damage(hp: float, damage: float, line: float) -> float:
    """The part of a hit that gets through: never below the line (0 if she is already on it)."""
    return max(0.0, min(damage, hp - line))


def phase_of(hp: float, max_hp: float, phases: tuple) -> int:
    """The phase an HP value belongs to (1..len(phases)): the last line at or above it."""
    n = 1
    for i, frac in enumerate(phases):
        if hp <= max_hp * frac + 1e-9:
            n = i + 1
    return n


def brood_spots(n: int, boss: tuple[float, float], player: tuple[float, float] | None, cands: list,
                ring: tuple[float, float], ring_max: float, min_player: float, spacing: float, draw) -> tuple[list, float]:
    """Where `n` egg sacs go (doc 04 §9.1): candidate spots `cands` = [(stable id, x, y)] (walkable arena floor, no
    walls / obstacles / closets), ring[0]..ring[1] tiles from the boss and at least min_player from the player, at least
    `spacing` apart. If they don't fit (the boss is cornered), the outer ring grows a tile at a time up to ring_max.
    `draw(pool)` picks one (an rng stream; the pool is sorted by id). -> (spots, outer ring used); fewer than n spots
    if even ring_max is too small (the caller doubles up)."""
    if n <= 0:
        return [], ring[1]
    near = ring[0]
    best: list = []
    r = ring[1]
    rings = []
    while r < ring_max - 1e-9:
        rings.append(r)
        r += 1.0
    rings.append(ring_max)
    for outer in rings:
        pool = sorted((c for c in cands
                       if near <= math.hypot(c[1] - boss[0], c[2] - boss[1]) <= outer
                       and (player is None or math.hypot(c[1] - player[0], c[2] - player[1]) >= min_player)),
                      key=lambda c: c[0])
        picks = []
        while pool and len(picks) < n:
            c = draw(pool)
            picks.append(c)
            pool = [d for d in pool if math.hypot(d[1] - c[1], d[2] - c[2]) >= spacing]
        if len(picks) >= n:
            return picks, outer
        if len(picks) > len(best):
            best = picks
    return best, ring_max


# ==================================================================================================
# The creature
# ==================================================================================================
class Queen(Creature):
    family = "queen"
    boss = True

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev", difficulty: str = "easy"):
        self.difficulty = difficulty
        super().__init__(cid, key, x, y, origin)
        self.tier_dmg = float(self.bstats["damage_mult"][difficulty])
        self.phase = 1
        self.phase_due = False
        self.invuln_until = 0.0
        self.landed = False
        self.attack_kind: str | None = None
        self.forced_attack: str | None = None
        self.web_ready_at = 0.0
        self.webs_shot = self.bites = 0
        self.mode = "ranged"
        self.brood_alive = 0
        self.strafe_dir = 1
        self.strafe_until = 0.0
        self.locked_at = -1e9                # last hit stopped by the HP lock / invulnerability (gray shimmer)
        self.locked_hits = 0
        self.locked_damage = 0.0
        self.big_steer = ""
        self.bob_target: tuple[float, float] | None = None

    # ---- stats -----------------------------------------------------------------------------------
    @property
    def bstats(self) -> dict:
        return balance.BOSSES[self.key]

    @property
    def stats(self) -> dict:
        """The creature-shaped row the base class reads: the bite is her melee attack (doc 04 §9.1)."""
        b = balance.BOSSES[self.key]
        bite = b["bite"]
        return {"hp": b["hp"][self.difficulty], "speed": b["speed"], "damage": bite["damage"],
                "armor_pierce": b["armor_pierce"], "attack_range": bite["range"], "windup": bite["windup"],
                "cooldown": bite["cooldown"], "kb_resist": b["kb_resist"], "barricade_tiles": 2,
                "hitbox": b["hitbox"], "plank_time": 1.0, "coin_mult": b["coin_mult"]}

    @property
    def look(self) -> str:
        return self.key

    def set_tier(self, hp_mult: float, dmg_mult: float) -> None:
        """Bosses don't use the hidden scaling (doc 04 §9.1: fixed per difficulty)."""

    def windup_time(self, kind: str | None = None) -> float:
        kind = kind or self.attack_kind or "bite"
        if kind == "bob_smash":
            return self.bstats["bite"]["windup"]
        return self.bstats[kind]["windup"]

    def windup_left(self, now: float) -> float:
        if self.state != "windup" or self.windup_start is None:
            return 0.0
        return max(0.0, self.windup_start + self.windup_time() - now)

    def invulnerable(self, now: float) -> bool:
        return self.state in ("drop", "summon") or now < self.invuln_until - balance.TIME_EPSILON

    def line(self) -> float:
        return lock_line(self.max_hp, self.bstats["phases"], self.phase)

    # ---- hits ------------------------------------------------------------------------------------
    def clamp_damage(self, world, damage: float) -> float:
        """combat.hit_creature asks before it takes HP: the summon's invulnerability and the HP lock (doc 04 §9.1)."""
        now = world.time
        if self.invulnerable(now):
            self._locked(now, damage)
            return 0.0
        line = self.line()
        ok = allowed_damage(self.hp, damage, line)
        if line > 0 and self.hp - ok <= line + 1e-9:
            if not self.phase_due:
                world.emit("boss", f"{self.name} reaches the phase {self.phase + 1} line ({line:g} HP)", what="line",
                           phase=self.phase + 1, hp=line)
            self.phase_due = True
        if ok < damage:
            self._locked(now, damage - ok)
        return ok

    def _locked(self, now: float, lost: float) -> None:
        self.locked_at = now
        self.locked_hits += 1
        if lost != float("inf"):
            self.locked_damage += lost

    def push(self, direction: tuple[float, float], speed: float) -> None:
        if self.state == "drop":
            return                                   # still in the air
        super().push(direction, speed)

    def interrupt(self, world, source: str) -> None:
        """No melee weapon can cancel her attacks (doc 04 §9.1)."""

    def on_stun(self, world, source: str) -> None:
        """Immune (status.stun refuses bosses before this)."""

    def die(self, world, cause: str) -> None:
        if self.dead:
            return
        self.attack_kind = None
        super().die(world, cause)
        world.emit("boss", f"{self.name} dies ({cause})", what="death", x=self.x, y=self.y, key=self.key)

    def separate(self, world) -> None:
        super().separate(world)
        self.sepx *= balance.BOSS_SEPARATION_SCALE
        self.sepy *= balance.BOSS_SEPARATION_SCALE

    # ---- per step --------------------------------------------------------------------------------
    def update(self, world, dt: float) -> None:
        now = world.time
        if self.dead:
            self.state_time += dt
            if self.state_time >= balance.BOSS_DEATH_TIME - balance.TIME_EPSILON:
                self.gone = True
            return
        self._knockback_decay(dt)
        self._dt = dt
        self.slow_now = 0.0
        self.brood_alive = sum(1 for c in world.creatures if not c.dead and getattr(c, "brood", False))
        self.mode = "ranged" if self.brood_alive >= self.bstats["ranged_brood"] else "melee"
        if self.state == "drop":
            self.state_time += dt
            if not self.landed and self.state_time >= self.bstats["land_at"] - balance.TIME_EPSILON:
                self.landed = True
                world.emit("boss_slam", f"{self.name} lands", x=self.x, y=self.y)
                world.emit("boss", f"{self.name} lands at {self.x:.1f},{self.y:.1f}", what="land", x=self.x, y=self.y)
            if self.state_time >= balance.BOSS_PHASE_INVULN - balance.TIME_EPSILON:
                self._set_state("walk")
            self.steer, self.goal = "drop", None
            return
        if self.state == "summon":
            self.vx = self.vy = 0.0
            self.steer, self.goal = "summon", None
            self._walk(world, None, dt)
            self._set_state("summon", dt)
            if now >= self.invuln_until - balance.TIME_EPSILON:
                self._set_state("walk")
            self._fresh = False
            return
        p = world.player
        active = world.ai_on and p is not None and not p.dead and not p.notarget
        if self.state == "windup":
            if not active:
                self.windup_start, self.attack_kind, self.bob_target = None, None, None
                self._set_state("idle")
            else:
                tx, ty = self.bob_target if (self.attack_kind == "bob_smash" and self.bob_target is not None) else (p.x, p.y)
                self._turn_to(math.atan2(ty - self.y, tx - self.x), dt)
                if now >= self.windup_start + self.windup_time() - balance.TIME_EPSILON:
                    self._release(world, p, now)
        elif self.state == "attack" and self.state_time >= balance.ATTACK_STRIKE_TIME - balance.TIME_EPSILON:
            self._set_state("walk" if active else "idle")
        rooted = self.state in ("windup", "attack")
        if active and not rooted:
            want = self._think(world, p, now)
        else:
            want = None
            self.steer = "none" if not world.ai_on else ("rooted" if rooted else "idle")
            self.goal = None
        self._walk(world, want, dt)
        pushed = math.hypot(self.kbx, self.kby) > balance.CREATURE_KNOCKBACK_STOP
        if active and not pushed and self.state in ("idle", "walk"):
            self._choose_attack(world, p, now)
        if self.state in ("idle", "walk"):
            moving = math.hypot(self.vx, self.vy) > balance.CREATURE_KNOCKBACK_STOP
            self._set_state("walk" if moving else "idle", dt)
        elif not self._fresh:
            self.state_time += dt
        self._fresh = False

    # ---- moving ----------------------------------------------------------------------------------
    def melee_mode(self, p) -> bool:
        """Melee mode, or the no-hug rule (doc 04 §9.1)."""
        return self.mode == "melee" or self.edge_distance(p) <= self.bstats["hug"]

    def _think(self, world, p, now: float):
        """The unit direction she walks this step (None: stand). Melee: chase to bite range. Ranged: keep `keep`
        tiles from the player (edge to edge) with a clear shot line: closer -> back off, further / no line -> come
        closer, in the band -> strafe."""
        b = self.bstats
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if dist < 1e-9:
            self.steer, self.goal = "hold", (p.x, p.y)
            return None
        edge = dist - self.hitbox - p.hitbox
        ux, uy = dx / dist, dy / dist
        if self.melee_mode(p):
            if edge <= b["bite"]["range"] and self.melee_clear(world, p):
                self.steer, self.goal = "hold", (p.x, p.y)
                self._turn_to(math.atan2(dy, dx), self._dt)
                return None
            return self._chase(world, p, edge)
        near, far = b["keep"]
        if edge > far or not shot_clear(world, self, p):
            return self._chase(world, p, edge)
        blocked = self.move_blocker(world)
        look = self.hitbox + balance.QUEEN_LOOKAHEAD
        if edge < near:
            if physics.walk_clear(blocked, self.x, self.y, self.x - ux * look, self.y - uy * look, self.hitbox):
                self.steer, self.goal = "back off", (self.x - ux * look, self.y - uy * look)
                self._turn_to(math.atan2(dy, dx), self._dt)
                return -ux, -uy
        if now >= self.strafe_until - balance.TIME_EPSILON:
            self.strafe_dir = -self.strafe_dir
            self.strafe_until = now + b["strafe_flip"]
        for _ in range(2):
            sx, sy = -uy * self.strafe_dir, ux * self.strafe_dir
            gx, gy = self.x + sx * look, self.y + sy * look
            if physics.walk_clear(blocked, self.x, self.y, gx, gy, self.hitbox):
                self.steer, self.goal = "strafe", (gx, gy)
                self._turn_to(math.atan2(dy, dx), self._dt)
                return sx, sy
            self.strafe_dir = -self.strafe_dir        # a wall: the other way
            self.strafe_until = now + b["strafe_flip"]
        self.steer, self.goal = "hold", (p.x, p.y)
        return None

    def _chase(self, world, p, edge: float):
        """Straight at the player when close with a clear walking line, else the big-body field's arrow; off the
        field's valid tiles (pushed against a wall), back onto the nearest valid one first."""
        blocked = self.move_blocker(world)
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if edge <= balance.FLOW_DIRECT_RADIUS and physics.walk_clear(blocked, self.x, self.y, p.x, p.y, self.hitbox):
            self.steer, self.goal = "direct", (p.x, p.y)
            return dx / dist, dy / dist
        big = getattr(world, "flow_big", None)
        field = big.builder.field if big is not None else None
        if field is None:
            self.steer, self.goal = "wait", None
            return None
        grid = big.builder.grid
        tx, ty = math.floor(self.x), math.floor(self.y)
        nxt = flowfield.next_tile(field, grid, tx, ty) if grid.is_walkable(tx, ty) else None
        if nxt is None and not (grid.is_walkable(tx, ty) and flowfield.distance(field, grid, tx, ty) == 0):
            i = flowfield.nearest_valid(grid, self.x, self.y, balance.BOSS_FIELD_ROOT_SEARCH)
            if i is None:
                self.steer, self.goal = "unreached", None
                return None
            nxt = (i % grid.width, i // grid.width)
            self.big_steer = "to valid"
        else:
            self.big_steer = "field"
        if nxt is None:                               # on the root tile: the player is right there
            self.steer, self.goal = "direct", (p.x, p.y)
            return dx / dist, dy / dist
        gx, gy = nxt[0] + 0.5, nxt[1] + 0.5
        self.steer, self.goal = "big field", (gx, gy)
        d = math.hypot(gx - self.x, gy - self.y)
        return ((gx - self.x) / d, (gy - self.y) / d) if d > 1e-9 else None

    # ---- attacks ---------------------------------------------------------------------------------
    def _choose_attack(self, world, p, now: float) -> None:
        b = self.bstats
        edge = self.edge_distance(p)
        forced = self.forced_attack
        bite_ok = edge <= b["bite"]["range"] and self.melee_clear(world, p)
        web_ok = edge <= b["web"]["range"] and shot_clear(world, self, p)
        if forced == "bite":
            if bite_ok:
                self._start(world, p, now, "bite", forced=True)
            return
        if forced == "web":
            if web_ok:
                self._start(world, p, now, "web", forced=True)
            return
        if getattr(getattr(world, "bob", None), "wall", None) is not None and now >= self.cooldown_until - balance.TIME_EPSILON:
            spot = bob.boss_near_wall(world, self)
            if spot is not None and (not self.melee_clear(world, p) or not shot_clear(world, self, p)):
                self.bob_target = spot
                self._start(world, p, now, "bob_smash")
                return
        if self.melee_mode(p):
            if bite_ok and now >= self.cooldown_until - balance.TIME_EPSILON:
                self._start(world, p, now, "bite")
        elif web_ok and now >= self.web_ready_at - balance.TIME_EPSILON:
            self._start(world, p, now, "web")

    def _start(self, world, p, now: float, kind: str, forced: bool = False) -> None:
        self.forced_attack = None
        self.attack_kind = kind
        self.windup_start = now
        self.vx = self.vy = 0.0
        self._set_state("windup")
        self.attacks += 1
        world.emit("creature", f"{self.name} {kind} wind-up {self.windup_time(kind):g} s ({self.mode} mode, player "
                               f"{self.edge_distance(p):.2f} tiles edge to edge)" + (" (forced)" if forced else ""),
                   what="windup", target=self.id, key=self.key, attack=kind)

    def _release(self, world, p, now: float) -> None:
        kind = self.attack_kind or "bite"
        self.windup_start = None
        self.attack_time = now
        self.bob_target = None
        self._set_state("attack")
        if kind == "bob_smash":
            self.cooldown_until = now + self.bstats["bite"]["cooldown"]
            bob.boss_smash(world, self)
            return
        if kind == "web":
            from mortui.weapons import projectiles
            w = self.bstats["web"]
            self.web_ready_at = now + w["cooldown"]
            self.webs_shot += 1
            self.facing = math.atan2(p.y - self.y, p.x - self.x)
            shot = projectiles.fire(world, self, "web", p.x, p.y, speed=w["speed"], damage=w["damage"],
                                    max_dist=w["max_dist"], slow=(w["slow"], w["slow_time"], WEB_SLOW_SOURCE),
                                    patch=True)
            world.emit("creature", f"{self.name} shoots a web (player {self.edge_distance(p):.2f} tiles away)",
                       what="attack", target=self.id, key=self.key, landed=None, attack="web",
                       shot=shot.id if shot else None)
            return
        bite = self.bstats["bite"]
        self.cooldown_until = now + bite["cooldown"]
        self.bites += 1
        edge = self.edge_distance(p)
        reach = bite["range"] + balance.MELEE_HIT_LENIENCY
        blocked = not self.melee_clear(world, p)
        if edge <= reach and not blocked:
            self.landed += 1
            player_sys.queue_hit(p, Hit(bite["damage"], self.name, self.bstats["armor_pierce"], (self.x, self.y),
                                        self.tier_dmg, kind="melee", sender=self.id, sender_ref=self))
            world.emit("creature", f"{self.name} bite lands (player {edge:.2f} <= {reach:g} tiles)", what="attack",
                       target=self.id, key=self.key, landed=True, attack="bite")
        else:
            self.missed += 1
            why = "a wall in between" if blocked else f"dodged (player {edge:.2f} > {reach:g} tiles)"
            world.emit("creature", f"{self.name} bite missed: {why}", what="attack", target=self.id, key=self.key,
                       landed=False, attack="bite")

    # ---- inspection ------------------------------------------------------------------------------
    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        b = self.bstats
        info["boss"] = (f"phase {self.phase}/{len(b['phases'])} · lock line {self.line():g} HP"
                        + (" · NEXT PHASE DUE" if self.phase_due else ""))
        info["mode"] = f"{self.mode} ({self.brood_alive} brood alive, ranged at >= {b['ranged_brood']})"
        if now is not None:
            info["invulnerable"] = (f"{max(0.0, self.invuln_until - now):.2f} s" if self.invulnerable(now) else "no")
            info["web"] = f"ready in {max(0.0, self.web_ready_at - now):.2f} s · {self.webs_shot} shot"
        info["attacks"] = (f"{self.attack_kind or '-'} now · {self.bites} bites ({self.landed} landed, "
                           f"{self.missed} missed)" + (f" · forced {self.forced_attack}" if self.forced_attack else ""))
        info["locked hits"] = f"{self.locked_hits} ({self.locked_damage:g} dmg stopped)"
        return info
