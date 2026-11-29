"""The player (doc 01): movement, sprint, aim, HP, regen, armor, getting hit, knockback, death, teleport.
Pure module: no pygame. Systems change World state and emit events; drawing, sound and the HUD only read.

Every way in is one of the plain functions below (`set_intent`, `queue_hit`, `damage`, `set_hp`, `heal`,
`set_armor`, `teleport`): keyboard input (match scene), console commands, scenarios and later creatures
all call the same ones.

Units: positions in tiles (floats, the circle's center), speeds in tiles / s, times in game seconds.

Timing rules:
- Regen: the first pulse comes exactly REGEN_DELAY after the last damage, then one every REGEN_INTERVAL
  until full (10, 11.5, 13 ... s). Pulses never bank up while HP is full.
- One hit per frame: creature hits are queued during a game step and `resolve_hits` (end of the step)
  applies only the biggest after armor. A hit inside INVULN_TIME of the last one does nothing (no damage,
  no push); body blocking still works.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import balance
from mortui.core.commands import AMOUNT, CHOICE, FLOAT, ONOFF, REST, Arg, CommandError, did_you_mean
from mortui.systems import combat, perks, status
from mortui.systems.combat import Hit
from mortui.world import physics

STATES = ("idle", "walk", "sprint", "hurt", "dead")
TIERS = ("none", "weak", "strong")


@dataclass
class Intent:
    """What the player wants this step: a move direction (any length; opposite keys already cancelled),
    sprint held, the aim point in tiles (None = keep facing) and the fire button held (automatic guns;
    presses go through weapons.press_fire)."""
    move_x: float = 0.0
    move_y: float = 0.0
    sprint: bool = False
    aim: tuple[float, float] | None = None
    fire: bool = False
    use: bool = False                       # E held (hold-E repair; press-only E for doors etc. from slice 8)


class Player:
    def __init__(self, x: float, y: float):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0                 # walking velocity (tiles / s)
        self.kbx = self.kby = 0.0               # knockback velocity (tiles / s)
        self.facing = 0.0                       # radians, 0 = +x (right), screen y down
        self.hp = float(balance.PLAYER_MAX_HP)
        self.armor = {piece: "none" for piece in balance.ARMOR_PIECES}
        self.next_regen = 0.0                   # game time of the next regen pulse
        self.last_damage = None                 # game time of the last damage taken (None = never)
        self.invuln_until = -1.0
        self.state = "idle"
        self.state_time = 0.0
        self.sprinting = False                  # sprint held AND moving this step (no gun fires)
        self.weapons = None                     # weapons/base.Loadout, set by the World
        self.stride = 0.0                       # tiles walked (for the rig's sway)
        self.intent = Intent()
        self.pending: list[Hit] = []            # hits queued this step
        self.last_hit: dict | None = None       # for the panel: defense, pierce, final...
        self.last_push = (0.0, 0.0)             # direction of the last push (visual shove)
        self.dead = False
        self.death_cause = ""
        # dev flags (doc 13 §13.1)
        self.god = self.buddha = self.noclip = self.notarget = False
        self.forced_move: tuple[float, float, bool] | None = None   # `walk` (automation)
        self.forced_aim: tuple[float, float] | None = None          # `aim`
        self.forced_use: bool | None = None                          # `use on|off` (hold E)
        self.tour: dict | None = None           # `tour`: teleport through rooms (perf_fullmap)
        self.slows: dict[str, tuple[float, float]] = {}     # source -> (amount, until): systems/status.py
        self.on_web = False                     # standing on a cobweb this step (slice 13)
        self.poison = None                      # active PlayerPoison (systems/status.py, slice 29)
        self.poison_stats = {"applied": 0, "refreshes": 0, "ticks": 0, "dealt": 0.0}
        self.speed_trail_until = -1.0           # Rainbow U3 speed trail boost runs until this game time (slice 27)
        self.speed_trail_on = False             # ... and runs this step (weapons/uniques.update)
        self.perks: list[str] = []              # owned perks in bought order (systems/perks.py, slice 20)
        self.drink: tuple[str, float] | None = None   # (perk, game time): the tonic drink animation (look only)
        # Slice 35: Energy Shield perk & Heaven's TP invulnerability look
        self.shield_ready_at = math.inf         # game time when Energy Shield is up (inf = not owned)
        self.shield_broken_at = -1e9            # game time of last shield break (HUD ring / shatter)
        self.shield_recharged_at = -1e9         # game time shield last came back (fade-in / pulse)
        self.shield_was_up = False              # tracks recharge transition for sound / pulse event
        self.shield_blocks = 0                  # hits absorbed this match (dev / checks)
        self.heavens_invuln_until = -1.0        # Heaven's TP 1 s arrival invulnerability (look only)
        # Slice 36: Bob the Builder? perk cooldown
        self.bob_ready_at = math.inf            # game time when B can build again (inf = not owned)
        self.bob_built_at = -1e9                # game time of last Bob wall build
        self.bob_recharged_at = -1e9            # game time Bob cooldown finished (HUD pulse)
        self.bob_was_ready = False              # tracks cooldown-ready transition for sound / HUD pulse
        self.bob_walls_built = 0                # walls built this match (dev / checks)

    # ---- what other systems read -----------------------------------------------------------------
    @property
    def look(self) -> str:
        return balance.PLAYER_LOOK

    @property
    def position(self) -> tuple[float, float]:
        return self.x, self.y

    @property
    def hitbox(self) -> float:
        return balance.PLAYER_HITBOX_RADIUS

    @property
    def max_hp(self) -> float:
        return float(balance.PLAYER_MAX_HP) + perks.hp_bonus(self)     # More HP: +2 hearts

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def invulnerable(self, now: float) -> bool:
        return now < self.invuln_until - balance.TIME_EPSILON

    def debug_info(self) -> dict:
        return {"look": self.look, "state": self.state, "state_time": round(self.state_time, 3),
                "pos": (round(self.x, 3), round(self.y, 3)), "facing_deg": round(math.degrees(self.facing), 1),
                "hp": round(self.hp, 3), "max_hp": self.max_hp, "defense": defense(self), "armor": dict(self.armor),
                "velocity": (round(self.vx, 3), round(self.vy, 3)), "knockback": (round(self.kbx, 3), round(self.kby, 3)),
                "flags": flags(self) or "-", "perks": ", ".join(self.perks) or "-",
                "poison": bool(self.poison), "dead": self.dead}


# ---- small pure helpers (pytest) -----------------------------------------------------------------
def display_quarters(hp: float) -> int:
    """Heart pieces shown: HP rounded UP to the nearest quarter heart (1 HP = 1 piece). 0 when dead."""
    if hp < balance.DEATH_EPSILON:
        return 0
    return math.ceil(hp - 1e-9)


def display_hearts(hp: float) -> float:
    return display_quarters(hp) / 4


def regen_step(hp: float, max_hp: float, now: float, next_regen: float) -> tuple[float, float, int]:
    """Regen pulses due at `now`. Returns (hp, next_regen, pulses). Pulses never bank up: at full HP the
    schedule waits at `now`, so losing HP later (not by damage) pulses once, then every interval."""
    pulses = 0
    eps = balance.TIME_EPSILON
    while hp < max_hp and now >= next_regen - eps:
        hp = min(max_hp, hp + balance.REGEN_AMOUNT)
        next_regen += balance.REGEN_INTERVAL
        pulses += 1
    if hp >= max_hp and next_regen < now:
        next_regen = now
    return hp, next_regen, pulses


def approach(vx: float, vy: float, tx: float, ty: float, max_delta: float) -> tuple[float, float]:
    """Move a velocity toward a target velocity by at most `max_delta` (straight line)."""
    dx, dy = tx - vx, ty - vy
    d = math.hypot(dx, dy)
    if d <= max_delta or d == 0:
        return tx, ty
    return vx + dx / d * max_delta, vy + dy / d * max_delta


def speed_multipliers(p: Player) -> dict:
    """Walk / sprint multipliers with every bonus, capped (doc 05 §2). Each bonus is (source, walk, sprint): the
    Speed perk (slice 20); Knife U2 (slice 21), the Rainbow speed trail (slice 27); Laser U3 joins with its upgrade."""
    from mortui.weapons import base as weapons            # lazy: weapons imports systems that import this
    from mortui.weapons import uniques
    return combine_speed(perks.speed_bonuses(p) + weapons.speed_bonuses(p) + uniques.speed_bonuses(p))


def combine_speed(bonuses: list[tuple[str, float, float]]) -> dict:
    """Bonuses ADD to the base multipliers, then the caps (SPEED_CAP_WALK / SPEED_CAP_SPRINT) apply."""
    walk = balance.WALK_MULTIPLIER + sum(b[1] for b in bonuses)
    sprint = balance.SPRINT_MULTIPLIER + sum(b[2] for b in bonuses)
    return {"walk": min(walk, balance.SPEED_CAP_WALK), "sprint": min(sprint, balance.SPEED_CAP_SPRINT),
            "walk_raw": walk, "sprint_raw": sprint, "bonuses": bonuses}


def defense(p: Player) -> int:
    total = 0
    for piece, tier in p.armor.items():
        if tier == "weak":
            total += balance.ARMOR_WEAK.get(piece, 0)
        elif tier == "strong":
            total += balance.ARMOR_STRONG.get(piece, 0)
    return total


def flags(p: Player) -> str:
    return ", ".join(n for n in ("god", "buddha", "noclip", "notarget") if getattr(p, n))


def add_push(kbx: float, kby: float, dx: float, dy: float, speed: float) -> tuple[float, float]:
    """A new push (unit direction dx, dy at `speed`) added to a running one, capped at HIT_KNOCKBACK_MAX."""
    kbx, kby = kbx + dx * speed, kby + dy * speed
    s = math.hypot(kbx, kby)
    cap = balance.HIT_KNOCKBACK_MAX
    if s > cap:
        kbx, kby = kbx / s * cap, kby / s * cap
    return kbx, kby


# ---- creation ------------------------------------------------------------------------------------
def create(world) -> Player:
    """The player at the map's player start (doc 01 §1: full HP, no armor)."""
    start = world.map.player_start()
    if start is not None:
        x, y = start.center
    else:
        x, y = world.map.width / 2, world.map.height / 2
    p = Player(x, y)
    spot = physics.nearest_free(world.map.blocks_player, x, y, p.hitbox, balance.TELEPORT_SEARCH)
    if spot is not None:
        p.x, p.y = spot
    p.next_regen = 0.0                      # the match clock starts at 0 (it is reset after the world is built)
    return p


# ---- per step ------------------------------------------------------------------------------------
def set_intent(p: Player, intent: Intent) -> None:
    p.intent = intent


def update(world, p: Player, dt: float) -> None:
    """One game step: move, aim, regen, then the hits queued this step."""
    now = world.time
    if p.dead:
        p.pending.clear()
        p.sprinting = False
        _set_state(p, "dead", dt)
        return
    if p.tour is not None and now >= p.tour["next"] - balance.TIME_EPSILON:
        _tour_step(world, p)
    it = p.intent
    mx, my, sprint = it.move_x, it.move_y, it.sprint
    if p.forced_move is not None:
        mx, my, sprint = p.forced_move
    length = math.hypot(mx, my)
    moving = length > 1e-9
    sprinting = sprint and moving                       # sprint only counts while moving
    p.sprinting = sprinting
    mults = speed_multipliers(p)
    slow, _src = status.slow_of(p, now)                 # strongest slow only (doc 05 §2)
    top = balance.PLAYER_SPEED * (mults["sprint"] if sprinting else mults["walk"]) * (1.0 - slow)
    if moving:
        tx, ty = mx / length * top, my / length * top     # diagonals normalized
        rate = top / balance.PLAYER_ACCEL_TIME
    else:
        tx = ty = 0.0
        rate = balance.PLAYER_SPEED * mults["walk"] / balance.PLAYER_DECEL_TIME
    p.vx, p.vy = approach(p.vx, p.vy, tx, ty, rate * dt)

    # Knockback: decays, stops when slow.
    if p.kbx or p.kby:
        k = math.exp(-balance.KNOCKBACK_DECAY * dt)
        p.kbx, p.kby = p.kbx * k, p.kby * k
        if math.hypot(p.kbx, p.kby) < balance.KNOCKBACK_STOP:
            p.kbx = p.kby = 0.0

    dx, dy = (p.vx + p.kbx) * dt, (p.vy + p.kby) * dt
    if dx or dy:
        ox, oy = p.x, p.y
        if p.noclip:
            p.x = min(max(p.x + dx, 0.0), world.map.width - 1e-6)
            p.y = min(max(p.y + dy, 0.0), world.map.height - 1e-6)
        else:
            p.x, p.y = physics.move_circle(world.map.blocks_player, p.x, p.y, p.hitbox, dx, dy)
            block_by_creatures(world, p)
        p.stride += math.hypot(p.x - ox, p.y - oy)

    aim = p.forced_aim if p.forced_aim is not None else it.aim
    if aim is not None and (aim[0] != p.x or aim[1] != p.y):
        p.facing = math.atan2(aim[1] - p.y, aim[0] - p.x)

    hp, p.next_regen, pulses = regen_step(p.hp, p.max_hp, now, p.next_regen)
    if pulses:
        world.emit("player", f"regen +{hp - p.hp:g} hp {p.hp:g}->{hp:g}"
                             + (f" ({now - p.last_damage:.2f} s after the last damage)" if p.last_damage is not None else ""),
                   what="regen", hp=hp)
        p.hp = hp

    resolve_hits(world, p)
    if p.dead:
        return
    if p.invulnerable(now) and p.last_hit is not None and now - p.last_hit["time"] < balance.INVULN_TIME:
        state = "hurt"
    elif sprinting:
        state = "sprint"
    elif moving or p.speed > balance.KNOCKBACK_STOP:
        state = "walk"
    else:
        state = "idle"
    _set_state(p, state, dt)

    if not p.noclip and physics.overlaps(world.map.blocks_player, p.x, p.y, p.hitbox, slack=1e-3):
        world.emit("error", f"player inside a wall at {p.x:.3f},{p.y:.3f} (physics bug)")


def block_by_creatures(world, p: Player) -> None:
    """Body blocking (doc 03 §4): the player can't walk into a creature (lane dummies aren't solid).
    Pushed out of the creatures it overlaps, then out of the walls again (walls win)."""
    spatial = getattr(world, "spatial", None)
    if spatial is None:
        return
    reach = p.hitbox + world.max_creature_radius
    others = [(c.x, c.y, c.hitbox) for c in spatial.query(p.x, p.y, reach)
              if not c.dead and c.family != "dummy" and c.state != "latched"]
    if others:
        x, y = physics.push_from_circles(p.x, p.y, p.hitbox, others)
        if (x, y) != (p.x, p.y):
            p.x, p.y = physics.push_out(world.map.blocks_player, x, y, p.hitbox)


def _set_state(p: Player, state: str, dt: float) -> None:
    if state != p.state:
        p.state, p.state_time = state, 0.0
    else:
        p.state_time += dt


# ---- getting hit ---------------------------------------------------------------------------------
def queue_hit(p: Player, hit: Hit) -> None:
    """A creature attack landing this step. Only the biggest of the step counts (resolve_hits)."""
    p.pending.append(hit)


def resolve_hits(world, p: Player) -> None:
    if not p.pending:
        return
    hits, p.pending = p.pending, []
    from mortui.weapons import uniques
    kept = []
    for hit in hits:
        # Projectiles are decided once at swept collision (weapons/projectiles.py); only melee hits check Saber here.
        if hit.kind == "melee" and hit.origin is not None:
            dx, dy = hit.origin[0] - p.x, hit.origin[1] - p.y
            ang = math.atan2(dy, dx) if math.hypot(dx, dy) > 1e-9 else p.facing
            if uniques.try_block(world, p, ang, hit.kind, hit.sender, hit.source, sender_obj=hit.sender_ref):
                continue
        kept.append(hit)
    if not kept:
        return
    best = combat.pick_hit(kept, defense(p))
    for hit in kept:
        if hit is not best:
            world.emit("hurt", f"{hit.source} -> player: dropped, one hit per frame "
                               f"({combat.final_damage(hit, defense(p)):.2f} < "
                               f"{combat.final_damage(best, defense(p)):.2f})", source=hit.source, dropped=True)
    _apply(world, p, best)


def damage(world, p: Player, hit: Hit) -> None:
    """A hit applied now, through the real path (armor, invulnerability, regen reset, push). `damage` command."""
    queue_hit(p, hit)
    resolve_hits(world, p)


def _apply(world, p: Player, hit: Hit) -> None:
    now = world.time
    d = defense(p)
    if p.dead:
        return
    if p.invulnerable(now):
        world.emit("hurt", combat.hit_line(hit, d, p.hp, p.hp, f"blocked: invulnerable for "
                                                              f"{p.invuln_until - now:.2f} s more"),
                   source=hit.source, blocked=True)
        return
    if perks.absorb_player_hit(world, p, hit):
        return
    before = p.hp
    final = combat.final_damage(hit, d)
    note = ""
    if p.god:
        note = "god: no damage"
    else:
        hp = before - final
        if p.buddha:
            hp = max(hp, min(1.0, before))
            if hp != before - final:
                note = "buddha: kept at 1"
        if hp < balance.DEATH_EPSILON:
            hp = 0.0
        p.hp = hp
        p.last_damage = now
        p.next_regen = now + balance.REGEN_DELAY
    p.invuln_until = now + balance.INVULN_TIME
    p.last_hit = {"source": hit.source, "raw": hit.raw, "pierce": hit.pierce, "defense": d,
                  "reduction": combat.reduction(d, hit.pierce), "final": final, "time": now}
    if hit.origin is not None:
        ox, oy = p.x - hit.origin[0], p.y - hit.origin[1]
        dist = math.hypot(ox, oy)
        if dist > 1e-9:
            speed = balance.HIT_KNOCKBACK if hit.knockback is None else hit.knockback
            p.kbx, p.kby = add_push(p.kbx, p.kby, ox / dist, oy / dist, speed)
            p.last_push = (ox / dist, oy / dist)
    world.emit("hurt", combat.hit_line(hit, d, before, p.hp, note), source=hit.source, final=final, hp=p.hp)
    if p.hp <= 0:
        die(world, p, hit.source)
        return
    if hit.poison:
        status.apply_poison(world, p, source=hit.source, tier=hit.tier_mult, pierce=hit.pierce)
    if hit.slow is not None:
        amount, secs, source = hit.slow
        status.set_slow(p, source, amount, now + secs)
        world.emit("status", f"player slowed {amount * 100:.0f}% for {secs:g} s by {hit.source}",
                   what="slow", source=source, amount=amount, x=p.x, y=p.y)


def damage_status(world, p: Player, hit: Hit, status_kind: str = "poison") -> float:
    """Periodic status / drain tick on the player (doc 03 §4: Poison, Latching Hound drain).
    Applies armor / armor_pierce normally, resets the 10 s regen timer, respects god / buddha / DEATH_EPSILON,
    does NOT check or grant the 0.2 s invulnerability window, never participates in one-hit-per-frame, and applies
    no knockback or screen shake. Returns the HP removed."""
    now = world.time
    if p.dead:
        return 0.0
    d = defense(p)
    before = p.hp
    final = combat.final_damage(hit, d)
    note = ""
    if p.god:
        note = "god: no damage"
    else:
        hp = before - final
        if p.buddha:
            hp = max(hp, min(1.0, before))
            if hp != before - final:
                note = "buddha: kept at 1"
        if hp < balance.DEATH_EPSILON:
            hp = 0.0
        p.hp = hp
        p.last_damage = now
        p.next_regen = now + balance.REGEN_DELAY
    world.emit("hurt", combat.hit_line(hit, d, before, p.hp, note), source=hit.source, final=final, hp=p.hp,
               status=True, status_kind=status_kind)
    removed = max(0.0, before - p.hp)
    if p.hp <= 0:
        die(world, p, hit.source)
    return removed


def die(world, p: Player, cause: str) -> None:
    if p.dead:
        return
    p.dead = True
    p.hp = 0.0
    p.death_cause = cause
    p.vx = p.vy = p.kbx = p.kby = 0.0
    p.pending.clear()
    p.poison = None
    _set_state(p, "dead", 0.0)
    world.emit("player", f"player died ({cause})", what="death", cause=cause)


# ---- dev / shop changes --------------------------------------------------------------------------
def set_hp(world, p: Player, value: float) -> None:
    """Set HP (not damage: no regen reset). 0 or less kills."""
    if p.dead:
        raise CommandError("The player is dead: restart first.")
    before = p.hp
    p.hp = min(max(value, 0.0), p.max_hp)
    if p.hp < balance.DEATH_EPSILON:
        die(world, p, "hp command")
        return
    world.emit("player", f"hp {before:g}->{p.hp:g}", what="hp", hp=p.hp)


def heal(world, p: Player) -> None:
    set_hp(world, p, p.max_hp)


def set_armor(world, p: Player, piece: str, tier: str) -> None:
    """One piece ('all' = every piece) to a tier ('none', 'weak', 'strong'). Armor stations (slice 8) call it."""
    pieces = list(p.armor) if piece == "all" else [piece]
    if any(pc not in p.armor for pc in pieces) or tier not in TIERS:
        raise ValueError(f"bad armor {piece} {tier}")
    before = defense(p)
    for pc in pieces:
        p.armor[pc] = tier
    world.emit("player", f"armor {piece} {tier}: defense {before}->{defense(p)}", what="armor")


def teleport(world, p: Player, x: float, y: float) -> tuple[float, float]:
    """To (x, y) tiles, or the nearest free spot. Stops walking and pushes. Returns where it landed."""
    if p.noclip:
        spot = (min(max(x, 0.0), world.map.width - 1e-6), min(max(y, 0.0), world.map.height - 1e-6))
    else:
        spot = physics.nearest_free(world.map.blocks_player, x, y, p.hitbox, balance.TELEPORT_SEARCH)
        if spot is None:
            raise CommandError(f"No free spot within {balance.TELEPORT_SEARCH} tiles of {x:g},{y:g}.")
    before = (p.x, p.y)
    p.x, p.y = spot
    p.vx = p.vy = p.kbx = p.kby = 0.0
    world.emit("player", f"teleport {before[0]:.2f},{before[1]:.2f} -> {p.x:.2f},{p.y:.2f}", what="teleport")
    return spot


def set_noclip(world, p: Player, on: bool) -> None:
    """Noclip on / off. Turning it off inside a wall moves the player to the nearest free spot."""
    p.noclip = on
    if not on and physics.overlaps(world.map.blocks_player, p.x, p.y, p.hitbox):
        teleport(world, p, p.x, p.y)


def start_tour(world, p: Player, points: list[tuple[str, float, float]], every: float) -> None:
    """Test tool (`tour`): teleport to each point in turn, `every` game seconds, looping. The first jump is now."""
    p.tour = {"points": points, "every": every, "next": world.time, "i": 0}


def _tour_step(world, p: Player) -> None:
    t = p.tour
    name, x, y = t["points"][t["i"] % len(t["points"])]
    t["i"] += 1
    t["next"] += t["every"]
    teleport(world, p, x, y)
    world.emit("player", f"tour stop {t['i']}: {name}", what="tour")


def room_names_at(world, x: float, y: float) -> list[str]:
    """Room names of the tile under (x, y), from the tile -> rooms table (never the raw letter)."""
    letters = world.map.rooms_at(int(math.floor(x)), int(math.floor(y)))
    return [world.map.data.room_name(r) for r in letters]


# ---- commands (doc 13 §13.1) ---------------------------------------------------------------------
_SIDES = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}
_map_rooms_cache: dict[str, dict[str, str]] = {}


def _room_names(ctx) -> dict[str, str]:
    """Room name -> letter. From the running match, else read from the map file (scenario checks)."""
    scene = getattr(ctx, "scene", None)
    world = getattr(scene, "world", None)
    data = world.map.data if world is not None else None
    if data is None:
        name = balance.MAP_NAME
        if name not in _map_rooms_cache:
            from mortui.core import paths
            from mortui.mapdata import MapData
            try:
                loaded = MapData.load(paths.map_base(name))
                _map_rooms_cache[name] = {r.name: k for k, r in loaded.rooms.items()}
            except (OSError, ValueError, KeyError):
                _map_rooms_cache[name] = {}
        return _map_rooms_cache[name]
    return {r.name: k for k, r in data.rooms.items()}


def _match_room(names, word: str) -> str:
    """Room name from a word: exact or a unique start, any case ("lib" -> "Library")."""
    w = word.lower()
    exact = [n for n in names if n.lower() == w]
    if exact:
        return exact[0]
    starts = sorted(n for n in names if n.lower().startswith(w) or
                    any(part.lower().startswith(w) for part in n.split()))
    if len(starts) == 1:
        return starts[0]
    if len(starts) > 1:
        raise CommandError(f"'{word}' could be {', '.join(starts)}: type more of it.")
    raise CommandError(did_you_mean(word, names, "room"))


def parse_tp(ctx, text: str) -> tuple:
    """`tp` target -> ("room", name) | ("object", id) | ("switch",) | ("xy", x, y). Raises CommandError."""
    words = text.split()
    if len(words) == 1 and words[0].lower() == "switch":
        return ("switch",)
    if len(words) == 2:
        try:
            return ("xy", float(words[0]), float(words[1]))
        except ValueError:
            pass
    if len(words) == 1 and words[0].startswith("#"):
        try:
            return ("object", int(words[0][1:]))
        except ValueError:
            raise CommandError(f"Bad object id '{words[0]}': expected #<number>, like #49.") from None
    return ("room", _match_room(list(_room_names(ctx)), text.strip().strip('"')))


def _tp_problem(text: str) -> str | None:
    try:
        parse_tp(None, text)
    except CommandError as e:
        return str(e)
    return None


def register_commands(reg) -> None:
    def player_of(ctx) -> tuple:
        world = ctx.require_world()
        if world.player is None:
            raise CommandError("No player in this match.")
        return world, world.player

    def toggle(name, about):
        def fn(ctx, state=None):
            world, p = player_of(ctx)
            on = (not getattr(p, name)) if state is None else state == "on"
            if name == "noclip":
                set_noclip(world, p, on)
            else:
                setattr(p, name, on)
            return f"{name} {'on' if on else 'off'}: {about}."
        return fn

    def hp(ctx, value=None):
        world, p = player_of(ctx)
        if value is None:
            return f"HP {p.hp:g} / {p.max_hp:g} ({display_hearts(p.hp):g} hearts)."
        set_hp(world, p, value.apply(p.hp))
        return f"HP {p.hp:g} / {p.max_hp:g} ({display_hearts(p.hp):g} hearts)."

    def heal_(ctx):
        world, p = player_of(ctx)
        heal(world, p)
        return f"HP full: {p.hp:g}."

    def damage_(ctx, n, pierce=0.0, **opts):
        world, p = player_of(ctx)
        if p.dead:
            raise CommandError("The player is dead: restart first.")
        side = opts.get("from")
        origin = None
        if side:
            if side == "mouse":
                aim = p.intent.aim
                if aim is None:
                    raise CommandError("No mouse position yet.")
                origin = aim
            else:
                sx, sy = _SIDES[side]
                origin = (p.x + sx * balance.DEV_HIT_DISTANCE, p.y + sy * balance.DEV_HIT_DISTANCE)
        before = p.hp
        damage(world, p, Hit(n, "dev", pierce, origin))
        hurt = next((ev.text for ev in reversed(world.events.recent) if ev.kind == "hurt"), "")
        out = [f"HP {before:g} -> {round(p.hp, 3):g} ({display_hearts(p.hp):g} hearts)."
               + (" The player died." if p.dead else ""), hurt]
        return out

    def armor(ctx, what=None, tier=None):
        world, p = player_of(ctx)
        if what is None:
            parts = ", ".join(f"{k} {v}" for k, v in p.armor.items())
            return f"Armor: {parts}. Defense {defense(p)} ({combat.reduction(defense(p)) * 100:.0f}%)."
        if what in TIERS:
            if tier is not None:
                raise CommandError(f"'armor {what}' sets every piece; no tier after it.")
            set_armor(world, p, "all", what)
        else:
            if tier is None:
                raise CommandError(f"'armor {what}' needs a tier: none, weak or strong.")
            set_armor(world, p, what, tier)
        return f"Armor set. Defense {defense(p)} ({combat.reduction(defense(p)) * 100:.0f}%)."

    def tp(ctx, target):
        world, p = player_of(ctx)
        kind, *val = parse_tp(ctx, target)
        if kind == "xy":
            x, y = val
            where = f"{x:g},{y:g}"
        elif kind == "switch":
            sid = world.power.switch
            obj = world.power.switches.get(sid) if sid is not None else None
            if obj is None:
                raise CommandError("This map has no power switch.")
            x, y = obj.center
            where = f"the power switch #{obj.id}"
        elif kind == "object":
            obj = next((o for o in world.map.data.objects if o.id == val[0]), None)
            if obj is None:
                raise CommandError(f"No map object #{val[0]}.")
            x, y = obj.center
            where = f"#{obj.id} {obj.type}"
        else:
            letter = _room_names(ctx)[val[0]]
            points = world.map.data.room_label_points()
            if letter not in points:
                raise CommandError(f"Room {val[0]} has no floor.")
            x, y = points[letter]
            where = val[0]
        sx, sy = teleport(world, p, x, y)
        rooms = ", ".join(room_names_at(world, sx, sy)) or "-"
        return f"Teleported to {where}: {sx:.2f},{sy:.2f} ({rooms})."

    def room(ctx):
        world, p = player_of(ctx)
        names = room_names_at(world, p.x, p.y)
        tile = f"{math.floor(p.x)},{math.floor(p.y)}"
        return f"Room under the player (tile {tile}): {', '.join(names) or 'none'}."

    def walk(ctx, dx, dy, mode=None):
        _w, p = player_of(ctx)
        p.forced_move = (dx, dy, mode == "sprint")
        return f"Walking {dx:g},{dy:g}{' (sprint)' if mode == 'sprint' else ''} until 'walk stop'. Keys ignored."

    def walk_stop(ctx):
        _w, p = player_of(ctx)
        p.forced_move = None
        return "Walk stopped: the keys move the player again."

    def aim(ctx, x, y):
        _w, p = player_of(ctx)
        p.forced_aim = (x, y)
        return f"Aiming at {x:g},{y:g} until 'aim mouse'."

    def aim_mouse(ctx):
        _w, p = player_of(ctx)
        p.forced_aim = None
        return "Aiming at the mouse."

    def aim_angle(ctx, deg):
        _w, p = player_of(ctx)
        a = math.radians(deg)
        p.forced_aim = (p.x + math.cos(a) * balance.AIM_ANGLE_POINT, p.y + math.sin(a) * balance.AIM_ANGLE_POINT)
        return f"Aiming at {deg:g} degrees (a point {balance.AIM_ANGLE_POINT:g} tiles away) until 'aim mouse'."

    def pierce_ok(v):
        return None if 0 <= v <= 1 else "must be 0 to 1"

    def positive(v):
        return None if v > 0 else "must be more than 0"

    reg.add("god", toggle("god", "you take no damage (hits are still logged)"), args=[Arg("state", ONOFF, optional=True)],
            help="take no damage (hits still logged)")
    reg.add("buddha", toggle("buddha", "HP can't go below 1"), args=[Arg("state", ONOFF, optional=True)],
            help="HP can't go below 1 (low-HP effects, regen)")
    reg.add("noclip", toggle("noclip", "walk through walls and obstacles"), args=[Arg("state", ONOFF, optional=True)],
            help="walk through walls and obstacles")
    reg.add("notarget", toggle("notarget", "creatures ignore you"),
            args=[Arg("state", ONOFF, optional=True)], help="creatures ignore you")
    reg.add("hp", hp, args=[Arg("value", AMOUNT, optional=True, help="set, or +n / -n to add (not damage: no armor)")],
            help="show / set HP", example="hp 5")
    reg.add("heal", heal_, help="fill HP")
    reg.add("damage", damage_, args=[Arg("n", FLOAT, check=positive, help="raw damage")],
            options=[Arg("pierce", FLOAT, default=0.0, check=pierce_ok, help="armor pierce 0..1"),
                     Arg("from", CHOICE, choices=["n", "e", "s", "w", "mouse"],
                         help="where the fake attacker stands (pushes you away from it); default: no push")],
            help="a fake hit through the real damage path (armor, invulnerability, regen reset)",
            example="damage 6 pierce=0.3 from=e")
    reg.add("armor", armor, args=[Arg("what", CHOICE, optional=True, choices=list(TIERS) + list(balance.ARMOR_PIECES),
                                      what="armor tier or piece", help="none|weak|strong (all pieces) or a piece"),
                                  Arg("tier", CHOICE, optional=True, choices=list(TIERS), what="armor tier")],
            help="show / set armor", example="armor helmet strong")
    reg.add("tp", tp, args=[Arg("target", REST, check=_tp_problem, help="a room name, #id, switch (this match's power switch) or x y (tiles)")],
            help="teleport to the nearest free spot (Shift + middle click: to the mouse)", example="tp lib")
    reg.add("room", room, help="the room(s) under the player")
    reg.add("walk", walk, args=[Arg("dx", FLOAT), Arg("dy", FLOAT),
                                Arg("mode", CHOICE, optional=True, choices=["sprint"])],
            help="test tool: hold a move direction (automation; keys ignored)", example="walk 1 1 sprint")
    reg.add("walk stop", walk_stop, help="stop 'walk'; the keys move the player again")
    reg.add("aim", aim, args=[Arg("x", FLOAT), Arg("y", FLOAT)], help="test tool: face a tile point instead of the mouse",
            example="aim 280 110")
    reg.add("aim mouse", aim_mouse, help="face the mouse again")
    reg.add("aim angle", aim_angle, args=[Arg("deg", FLOAT, help="0 east, 90 south, 180 west, 270 north")],
            help="test tool: face a direction from where you stand (lane dummies use the same angles)",
            example="aim angle 330")

    def tour(ctx, rooms, every=None):
        world, p = player_of(ctx)
        data = world.map.data
        if rooms.strip().lower() == "props":
            # Slice 11: every obstacle group (prop), room by room; teleport finds the free spot next to it.
            groups = sorted(world.map.prop_groups, key=lambda g: (data.room_name(g.room), g.index))
            stops = [(f"{g.kind or 'untagged'} ({data.room_name(g.room)})", *g.center) for g in groups]
            if not stops:
                raise CommandError("This map has no obstacle groups.")
            start_tour(world, p, stops, balance.DEV_TOUR_EVERY if every is None else every)
            return f"Touring {len(stops)} prop(s), one every {p.tour['every']:g} s, looping, until 'tour stop'."
        points = data.room_label_points()
        names = {world.map.data.room_name(k): k for k in points}
        if rooms.strip().lower() == "all":
            chosen = [world.map.data.room_name(k) for k in sorted(points)]
        else:
            chosen = [_match_room(list(names), w.strip().strip('"')) for w in rooms.split(",") if w.strip()]
        stops = [(n, *points[names[n]]) for n in chosen]
        if not stops:
            raise CommandError("tour needs 'all' or at least one room name.")
        start_tour(world, p, stops, balance.DEV_TOUR_EVERY if every is None else every)
        return f"Touring {len(stops)} room(s), one every {p.tour['every']:g} s, looping, until 'tour stop'."

    def tour_stop(ctx):
        _w, p = player_of(ctx)
        p.tour = None
        return "Tour stopped."

    def rooms_ok(v):
        if v.strip().lower() in ("all", "props"):
            return None
        names = list(_room_names(None))
        words = [w.strip().strip('"') for w in v.split(",") if w.strip()]
        if not words:
            return "needs 'all' or room names"
        for w in words:
            try:
                _match_room(names, w)
            except CommandError as e:
                return str(e)
        return None

    reg.add("tour", tour, args=[Arg("rooms", "str", check=rooms_ok,
                                    help='all, props (every prop group), or room names separated by commas '
                                         '("lib,master bedroom")')],
            options=[Arg("every", FLOAT, check=positive, help=f"game seconds per room (default {balance.DEV_TOUR_EVERY:g})")],
            help="test tool: teleport the player through rooms (or every prop) in turn (perf_fullmap, tour)",
            example="tour all every=1")
    reg.add("tour stop", tour_stop, help="stop 'tour'")
