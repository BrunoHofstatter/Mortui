"""Weapon handling (doc 01 §6-§7, doc 05 §2): gun slots, the melee slot, switching, firing, reloading,
the click buffer. Pure module: no pygame.

Every way in is one plain function: `press_fire` (left click), `set_trigger` (button held), `press_reload`
(R), `select` (1 / 2 / 3), `toggle_melee` (Q), `cycle` (mouse wheel), `give_gun`, `set_melee`, `fill_all`
(Max Ammo, `ammo full`). Input, commands and scenarios all call these. `update` runs once per game step,
after the player moved and aimed.

Timing rules:
- Every timer is a game time, so it keeps counting while the weapon is holstered: `next_fire` (start-to-
  start fire_interval), each gun's own `reload_end`, the knife's `next_swing`.
- A shot fired on time keeps the schedule exact: the next one is due `fire_interval` after the moment the
  gun became READY (if that was inside this step), not after the step that noticed it.
- Click buffer: a press up to CLICK_BUFFER before the weapon is ready (fire interval, switch time, reload
  end, melee cooldown) is remembered and acts the moment it is ready. An earlier press is dropped.
- Automatic guns fire while the button is held; semi-automatic guns and melee act once per press.
- No gun fires while sprinting (a held automatic gun resumes when the sprint ends; a semi press is
  dropped). Melee swings are allowed.
- Reloads start only by R or by pressing fire with an empty magazine, on the gun in your hands. Once
  started a reload never stops (switching, sprinting...); it ends early only when something fills the
  magazine (`fill_all`) or the gun leaves your hands (replaced).
"""

from __future__ import annotations

import math

import balance
from mortui.core.commands import CHOICE, INT, ONOFF, STR, Arg, CommandError
from mortui.weapons import hitscan, melee as melee_mod

MELEE = "melee"                 # `held` value while the melee weapon is out


def stats(key: str) -> dict:
    return balance.WEAPONS[key]


def gun_keys() -> list[str]:
    return [k for k, w in balance.WEAPONS.items() if w["type"] == "gun"]


def melee_keys() -> list[str]:
    return [k for k, w in balance.WEAPONS.items() if w["type"] == "melee"]


def reload_time(key: str) -> float:
    t = stats(key).get("reload_time")
    return balance.RELOAD_TIME_DEFAULT if t is None else t


def interval(key: str) -> float:
    """Seconds between two shots / swings (fire_interval or melee cooldown). The lane uses it too."""
    s = stats(key)
    return s["fire_interval"] if s["type"] == "gun" else s["cooldown"]


class Gun:
    def __init__(self, key: str):
        self.key = key
        s = stats(key)
        self.mag = s["magazine"]
        self.reserve = s["reserve"]
        self.next_fire = -1.0                   # game time it may fire again (< 0 = ready since before t=0)
        self.reload_end: float | None = None
        self.reload_start: float | None = None
        self.last_shot = -1.0
        self.shots = 0

    @property
    def reloading(self) -> bool:
        return self.reload_end is not None

    def debug_info(self, now: float) -> dict:
        s = stats(self.key)
        info = {"key": self.key, "mag": f"{self.mag}/{s['magazine']}", "reserve": self.reserve,
                "fire in": round(max(0.0, self.next_fire - now), 3), "shots": self.shots}
        if self.reloading:
            info["reload left"] = round(self.reload_end - now, 3)
        return info


class MeleeWeapon:
    def __init__(self, key: str):
        self.key = key
        self.next_swing = -1.0
        self.swing_at: float | None = None      # the pending swing lands at this game time
        self.swing_angle = 0.0
        self.swing_start = -1.0                 # for the rig's arm sweep
        self.swing_id = 0
        self.swings = 0

    def debug_info(self, now: float) -> dict:
        info = {"key": self.key, "cooldown left": round(max(0.0, self.next_swing - now), 3), "swings": self.swings}
        if self.swing_at is not None:
            info["lands in"] = round(self.swing_at - now, 3)
        return info


class Loadout:
    def __init__(self):
        self.slots: list[Gun | None] = [None] * balance.WEAPON_SLOTS
        for i, key in enumerate(balance.STARTING_GUNS):
            self.slots[i] = Gun(key)
        self.melee = MeleeWeapon(balance.STARTING_MELEE)
        self.held: int | str = 0
        self.last_gun = 0
        self.switch_end = -1.0
        self.press_time: float | None = None     # a fire press waiting (click buffer)
        self.trigger = False                     # fire button held (from the input, every step)
        self.forced_trigger: str | None = None   # test tool `trigger on|spam`
        self.infammo = False
        self.shot_id = 0                         # shots and swings, numbered (lane, `shots` overlay)
        self.dry_logged = False                  # one "click, empty" per press

    def held_weapon(self) -> Gun | MeleeWeapon | None:
        if self.held == MELEE:
            return self.melee
        return self.slots[self.held] if 0 <= self.held < len(self.slots) else None

    def held_key(self) -> str:
        w = self.held_weapon()
        return w.key if w is not None else "-"

    def guns(self) -> list[tuple[int, Gun]]:
        return [(i, g) for i, g in enumerate(self.slots) if g is not None]

    def switching(self, now: float) -> bool:
        return now < self.switch_end - balance.TIME_EPSILON


def create() -> Loadout:
    """The starting loadout (doc 01 §1): the Pistol in slot 1, the Knife in the melee slot."""
    return Loadout()


def refresh(p) -> None:
    """After F5 balance reload (doc 13 §9): clamp every gun's magazine to the new magazine size."""
    lo = getattr(p, "weapons", None)
    if lo is None:
        return
    for _i, gun in lo.guns():
        if gun.key in balance.WEAPONS:
            gun.mag = min(gun.mag, stats(gun.key)["magazine"])


def _emit(world, text: str, **data) -> None:
    world.emit("weapon", text, **data)


# ---- slots & switching ---------------------------------------------------------------------------
def give_gun(world, p, key: str, slot: int | None = None) -> int:
    """A fresh gun (full ammo). Into `slot` (0-based), else the first empty slot, else the held gun's slot
    (the one in your hands is replaced). Then it is in your hands. Returns the slot."""
    lo = p.weapons
    if key not in gun_keys():
        raise ValueError(f"not a gun: {key}")
    if slot is None:
        empty = [i for i, g in enumerate(lo.slots) if g is None]
        if empty:
            slot = empty[0]
        else:
            slot = lo.held if lo.held != MELEE else lo.last_gun
    if not 0 <= slot < len(lo.slots):
        raise ValueError(f"no slot {slot + 1}")
    old = lo.slots[slot]
    lo.slots[slot] = Gun(key)
    _emit(world, f"{key} into slot {slot + 1}" + (f" (replaces {old.key})" if old else ""), what="give",
          weapon=key, slot=slot)
    if lo.held == slot:
        lo.held = -1                             # make `select` switch to the new gun
    select(world, p, slot)
    return slot


def set_melee(world, p, key: str) -> None:
    """The melee slot is never empty; a new melee weapon replaces the old one (and its upgrades)."""
    lo = p.weapons
    if key not in melee_keys():
        raise ValueError(f"not a melee weapon: {key}")
    old = lo.melee.key
    lo.melee = MeleeWeapon(key)
    _emit(world, f"melee slot: {key} (replaces {old})", what="give", weapon=key, slot=MELEE)


def select(world, p, which: int | str) -> bool:
    """Switch to a gun slot (0-based) or MELEE. An empty slot or the weapon already held: nothing."""
    lo = p.weapons
    if p.dead or which == lo.held:
        return False
    if which != MELEE and not (0 <= which < len(lo.slots) and lo.slots[which] is not None):
        return False
    now = world.time
    before = lo.held_key()
    if lo.held != MELEE and 0 <= lo.held < len(lo.slots):
        lo.last_gun = lo.held
    lo.held = which
    lo.switch_end = now + balance.WEAPON_SWITCH_TIME
    lo.press_time = None                         # a click meant for the old weapon is not carried over
    _emit(world, f"switch {before} -> {lo.held_key()} ({balance.WEAPON_SWITCH_TIME:g} s)", what="switch",
          weapon=lo.held_key())
    return True


def toggle_melee(world, p) -> bool:
    """Q: to the melee weapon; Q again: back to the last gun."""
    lo = p.weapons
    if lo.held != MELEE:
        return select(world, p, MELEE)
    guns = lo.guns()
    if not guns:
        return False
    target = lo.last_gun if lo.slots[lo.last_gun] is not None else guns[0][0]
    return select(world, p, target)


def cycle(world, p, step: int) -> bool:
    """Mouse wheel: guns only, empty slots skipped. While holding melee: back to the last gun."""
    lo = p.weapons
    if lo.held == MELEE:
        return toggle_melee(world, p)
    guns = [i for i, _g in lo.guns()]
    if len(guns) < 2:
        return False
    pos = guns.index(lo.held) if lo.held in guns else 0
    return select(world, p, guns[(pos + (1 if step > 0 else -1)) % len(guns)])


# ---- ammo ----------------------------------------------------------------------------------------
def start_reload(world, p, gun: Gun) -> str | None:
    """Start a reload. Returns why it can't (None = started)."""
    lo = p.weapons
    s = stats(gun.key)
    if gun.reloading:
        return "already reloading"
    if gun.mag >= s["magazine"]:
        return "magazine full"
    if gun.reserve <= 0 and not lo.infammo:
        return "no reserve ammo"
    now = world.time
    gun.reload_start = now
    gun.reload_end = now + reload_time(gun.key)
    _emit(world, f"{gun.key} reload {reload_time(gun.key):g} s (mag {gun.mag}, reserve {gun.reserve})", what="reload",
          weapon=gun.key)
    return None


def press_reload(world, p) -> str | None:
    """R: reload the gun in your hands. Returns why not (None = started)."""
    lo = p.weapons
    if p.dead:
        return "dead"
    w = lo.held_weapon()
    if not isinstance(w, Gun):
        return "no gun in your hands"
    return start_reload(world, p, w)


def _finish_reload(world, p, gun: Gun) -> None:
    lo = p.weapons
    s = stats(gun.key)
    take = s["magazine"] - gun.mag if lo.infammo else min(s["magazine"] - gun.mag, gun.reserve)
    gun.mag += take
    if not lo.infammo:
        gun.reserve -= take
    gun.reload_end = gun.reload_start = None
    _emit(world, f"{gun.key} reloaded: mag {gun.mag}, reserve {gun.reserve}", what="reloaded", weapon=gun.key)


def fill_all(world, p, source: str) -> None:
    """Max Ammo / `ammo full`: every gun's magazine and reserve full; running reloads end (already full)."""
    for _i, gun in p.weapons.guns():
        s = stats(gun.key)
        gun.mag, gun.reserve = s["magazine"], s["reserve"]
        gun.reload_end = gun.reload_start = None
    _emit(world, f"every gun full ({source})", what="fill", source=source)


# ---- trigger -------------------------------------------------------------------------------------
def press_fire(world, p) -> None:
    """Left click down. Resolved in the next game step (with the click buffer)."""
    lo = p.weapons
    if p.dead:
        return
    lo.press_time = world.time
    lo.dry_logged = False


def set_trigger(p, held: bool) -> None:
    """Left button held this step (automatic guns)."""
    p.weapons.trigger = held


def ready_time(lo: Loadout, w) -> float:
    if isinstance(w, Gun):
        return max(w.next_fire, lo.switch_end, w.reload_end if w.reloading else -1.0)
    return max(w.next_swing, lo.switch_end)


def update(world, p, dt: float) -> None:
    """One game step: reloads finish, a pending swing lands, then the trigger."""
    lo = p.weapons
    now = world.time
    eps = balance.TIME_EPSILON
    for _i, gun in lo.guns():                    # every gun's own reload timer, held or not
        if gun.reloading and now >= gun.reload_end - eps:
            _finish_reload(world, p, gun)
    m = lo.melee
    if m.swing_at is not None and now >= m.swing_at - eps:
        m.swing_at = None
        if not p.dead:
            _land_swing(world, p, m)
    if p.dead:
        lo.press_time = None
        return
    if lo.forced_trigger == "spam" and lo.press_time is None:
        lo.press_time = now
    held = lo.trigger or lo.forced_trigger is not None
    w = lo.held_weapon()
    if w is None:
        lo.press_time = None
        return
    press = lo.press_time
    if isinstance(w, MeleeWeapon):
        if press is None:
            return
        ready = ready_time(lo, w)
        if now >= ready - eps:
            lo.press_time = None
            _swing(world, p, w, _anchor(ready, now, dt))
        elif ready - press > balance.CLICK_BUFFER + eps:
            lo.press_time = None
        return
    s = stats(w.key)
    auto = s["fire_mode"] == "auto" and held
    if press is None and not auto:
        return
    if p.sprinting:
        lo.press_time = None                     # semi: needs a new click; auto: resumes after the sprint
        return
    if w.mag <= 0:
        if press is not None:
            lo.press_time = None
            if not w.reloading:
                why = start_reload(world, p, w)
                if why is not None and not lo.dry_logged:
                    lo.dry_logged = True
                    _emit(world, f"{w.key}: click, empty ({why})", what="dry", weapon=w.key)
        return
    ready = ready_time(lo, w)
    if now >= ready - eps:
        lo.press_time = None
        _fire(world, p, w, _anchor(ready, now, dt))
    elif press is not None and ready - press > balance.CLICK_BUFFER + eps:
        lo.press_time = None                     # too early: dropped (only the buffer window is kept)


def _anchor(ready: float, now: float, dt: float) -> float:
    """The moment the action counts from: when the weapon became ready, if that was inside this step."""
    return ready if ready > now - dt - balance.TIME_EPSILON else now


def _fire(world, p, gun: Gun, anchor: float) -> None:
    lo = p.weapons
    s = stats(gun.key)
    gun.next_fire = anchor + s["fire_interval"]
    used = 0 if lo.infammo else 1
    gun.mag -= used
    gun.shots += 1
    gun.last_shot = world.time
    lo.shot_id += 1
    sid = lo.shot_id
    rng = hitscan.gun_range(s)
    near = world.spatial.query_segment(p.x, p.y, p.x + math.cos(p.facing) * rng, p.y + math.sin(p.facing) * rng,
                                       world.max_creature_radius)       # spatial hash: never every creature
    result = hitscan.trace(world.map.blocks_shots, [c for c in near if not c.dead and not c.in_closet],
                           p.x, p.y, p.facing, rng, s["pierce"])
    ex, ey = result["end"]
    _emit(world, f"{gun.key} shot #{sid}: {result['stop']} at {result['length']:.2f} t, mag {gun.mag}, "
                 f"reserve {gun.reserve}", what="shot", weapon=gun.key, shot=sid, x0=p.x, y0=p.y, x1=ex, y1=ey,
          angle=p.facing, stop=result["stop"], ammo=used, hits=len(result["hits"]))
    hitscan.apply(world, p, gun.key, result, sid)


def _swing(world, p, m: MeleeWeapon, anchor: float) -> None:
    lo = p.weapons
    s = stats(m.key)
    m.next_swing = anchor + s["cooldown"]
    m.swing_at = world.time + s["hit_delay"]
    m.swing_angle = p.facing
    m.swing_start = world.time
    m.swings += 1
    lo.shot_id += 1
    m.swing_id = lo.shot_id
    _emit(world, f"{m.key} swing #{m.swing_id} (lands in {s['hit_delay']:g} s)", what="swing", weapon=m.key,
          shot=m.swing_id, angle=p.facing)


def _land_swing(world, p, m: MeleeWeapon) -> None:
    s = stats(m.key)
    result = melee_mod.resolve(world, p, m.key, s, m.swing_angle, m.swing_id)
    _emit(world, f"{m.key} swing #{m.swing_id} lands: {len(result['landed'])} hit(s)", what="swing_hit",
          weapon=m.key, shot=m.swing_id, x=p.x, y=p.y, angle=m.swing_angle, arc=s["arc"], reach=s["reach"],
          radius=p.hitbox + s["reach"], hits=len(result["landed"]))


# ---- what the HUD, rig and panels read -----------------------------------------------------------
def ring_progress(world, p) -> float | None:
    """The crosshair ring (doc 12 C2): reload progress of the gun in your hands, or the melee cooldown.
    0..1 while it fills, None when there is nothing to show."""
    lo = p.weapons
    now = world.time
    w = lo.held_weapon()
    if isinstance(w, Gun) and w.reloading:
        total = w.reload_end - w.reload_start
        return min(1.0, max(0.0, (now - w.reload_start) / total)) if total > 0 else 1.0
    if isinstance(w, MeleeWeapon) and now < w.next_swing:
        cd = stats(w.key)["cooldown"]
        return min(1.0, max(0.0, 1.0 - (w.next_swing - now) / cd))
    return None


def describe(world, p) -> list[str]:
    """Every owned weapon, held or not (the `weapons` panel and command)."""
    lo = p.weapons
    now = world.time
    rows = []
    for i, gun in enumerate(lo.slots):
        mark = ">" if lo.held == i else " "
        if gun is None:
            rows.append(f"{mark} {i + 1}: empty")
            continue
        s = stats(gun.key)
        parts = [f"{mark} {i + 1}: {gun.key}  {gun.mag}/{s['magazine']} + {gun.reserve}"]
        if gun.reloading:
            parts.append(f"reload {gun.reload_end - now:.2f} s")
        fire_in = gun.next_fire - now
        parts.append(f"fire in {fire_in:.2f} s" if fire_in > 0 else "ready")
        rows.append("  ·  ".join(parts))
    m = lo.melee
    mark = ">" if lo.held == MELEE else " "
    cd = m.next_swing - now
    parts = [f"{mark} Q: {m.key}", f"cooldown {cd:.2f} s" if cd > 0 else "ready"]
    if m.swing_at is not None:
        parts.append(f"lands in {m.swing_at - now:.2f} s")
    rows.append("  ·  ".join(parts))
    return rows


# ---- commands (doc 13 §13.5) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    def player_of(ctx):
        world = ctx.require_world()
        p = world.player
        if p is None or getattr(p, "weapons", None) is None:
            raise CommandError("No player with weapons in this match.")
        return world, p

    def slot_ok(v):
        return None if 1 <= v <= balance.WEAPON_SLOTS else f"must be 1 to {balance.WEAPON_SLOTS}"

    def weapon(ctx, key, slot=None):
        world, p = player_of(ctx)
        if p.dead:
            raise CommandError("The player is dead: restart first.")
        got = give_gun(world, p, key, None if slot is None else slot - 1)
        s = stats(key)
        return f"{key} in slot {got + 1}, in your hands: {s['magazine']} + {s['reserve']} ammo."

    def weapons(ctx):
        world, p = player_of(ctx)
        return describe(world, p)

    def melee(ctx, key):
        world, p = player_of(ctx)
        set_melee(world, p, key)
        return f"Melee slot: {key}."

    def ammo_ok(v):
        if v in ("full", "empty"):
            return None
        try:
            return None if int(v) >= 0 else "must be full, empty or a number >= 0"
        except ValueError:
            return "must be full, empty or a number"

    def ammo(ctx, what, reserve=None):
        world, p = player_of(ctx)
        lo = p.weapons
        if what == "full":
            if reserve is not None:
                raise CommandError("'ammo full' fills everything; no reserve= with it.")
            fill_all(world, p, "ammo command")
            return "Every gun full (magazine and reserve); running reloads ended."
        gun = lo.held_weapon()
        if not isinstance(gun, Gun):
            raise CommandError("Hold a gun first (1 / 2): 'ammo empty' and 'ammo <n>' change the gun in your hands.")
        s = stats(gun.key)
        gun.mag = 0 if what == "empty" else min(int(what), s["magazine"])
        if reserve is not None:
            gun.reserve = reserve
        _emit(world, f"{gun.key} ammo set: mag {gun.mag}, reserve {gun.reserve} (ammo command)", what="ammo",
              weapon=gun.key)
        return f"{gun.key}: magazine {gun.mag}/{s['magazine']}, reserve {gun.reserve}."

    def infammo(ctx, state=None):
        _world, p = player_of(ctx)
        lo = p.weapons
        lo.infammo = (not lo.infammo) if state is None else state == "on"
        return f"Infinite ammo {'on: shots use no ammo' if lo.infammo else 'off'}."

    def reload(ctx):
        world, p = player_of(ctx)
        why = press_reload(world, p)
        return "Reload started." if why is None else f"No reload: {why}."

    def select_(ctx, which):
        world, p = player_of(ctx)
        if which == "q":
            done = toggle_melee(world, p)
        elif which in ("next", "prev"):
            done = cycle(world, p, 1 if which == "next" else -1)
        else:
            n = int(which)
            if n > balance.WEAPON_SLOTS:
                raise CommandError(f"There are only {balance.WEAPON_SLOTS} gun slots.")
            done = select(world, p, n - 1)
        return f"In your hands: {p.weapons.held_key()}" + ("" if done else " (nothing changed)") + "."

    def click(ctx):
        world, p = player_of(ctx)
        press_fire(world, p)
        return f"Fire pressed ({p.weapons.held_key()})."

    def trigger(ctx, state):
        _world, p = player_of(ctx)
        p.weapons.forced_trigger = None if state == "off" else state
        if state == "spam":
            return "Trigger spam: a fresh press every step (semi-auto and melee too) until 'trigger off'."
        return "Trigger held until 'trigger off'." if state == "on" else "Trigger released: the mouse fires again."

    def select_ok(v):
        if v in ("q", "next", "prev"):
            return None
        return None if v.isdigit() and int(v) >= 1 else "must be a slot number, q, next or prev"

    reg.add("weapon", weapon, args=[Arg("key", CHOICE, choices=lambda ctx: gun_keys(), what="gun")],
            options=[Arg("slot", INT, check=slot_ok, help=f"1-{balance.WEAPON_SLOTS} (default: an empty slot, "
                                                          "else the one in your hands)")],
            help="give a fresh gun (full ammo) and hold it", example="weapon pistol slot=2")
    reg.add("weapons", weapons, help="every owned weapon: ammo, reload, fire and cooldown timers")
    reg.add("melee", melee, args=[Arg("key", CHOICE, choices=lambda ctx: melee_keys(), what="melee weapon")],
            help="set the melee weapon", example="melee knife")
    reg.add("ammo", ammo, args=[Arg("what", STR, check=ammo_ok, help="full (every gun), empty or n (the gun in "
                                                                       "your hands' magazine)")],
            options=[Arg("reserve", INT, check=lambda v: None if v >= 0 else "must be >= 0", help="reserve ammo")],
            help="set ammo", example="ammo 3 reserve=0")
    reg.add("infammo", infammo, args=[Arg("state", ONOFF, optional=True)], help="shots use no ammo")
    reg.add("reload", reload, help="R: reload the gun in your hands")
    reg.add("select", select_, args=[Arg("which", STR, check=select_ok, help="1 / 2 / 3, q (melee), next / prev "
                                                                             "(mouse wheel)")],
            help="switch weapons like the keys do", example="select q")
    reg.add("click", click, help="test tool: one left click (fire / swing) through the real input path")
    reg.add("trigger", trigger, args=[Arg("state", CHOICE, choices=["on", "off", "spam"])],
            help="test tool: hold the fire button (spam = press every step)", example="trigger on")


def held_angle_offset(p, now: float) -> float:
    """Degrees the rig turns the melee weapon during a swing (sweep across the arc). 0 otherwise."""
    m = p.weapons.melee
    t = now - m.swing_start
    if p.weapons.held != MELEE or not 0 <= t < balance.SWING_ANIM_TIME:
        return 0.0
    arc = stats(m.key)["arc"]
    return arc / 2 - arc * (t / balance.SWING_ANIM_TIME)
