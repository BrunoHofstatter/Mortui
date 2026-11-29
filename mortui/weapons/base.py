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
Slice 15 / 16 (doc 05 §2-§4):
- Pellets (Shotgun): one trigger pull = one shot, one ammo, a fixed fan resolved pellet by pellet (hitscan).
- Bursts (Rainbow Rifle): a pull fires `burst` bullets `burst_interval` apart; fire_interval counts from burst
  start to burst start. Sprinting, an empty magazine or switching away stops the burst mid-way.
- Heat (Laser Pistol, weapons/laser.py): no magazine; each shot adds heat, the 7th in a row overheats and locks
  the gun. R does nothing, Max Ammo doesn't touch it, it cools while holstered.
- Battery (Red Light Saber): 1 kJ per swing, hit or miss. Empty = the hilt bash (hilt_damage, hilt_cooldown,
  the saber's knockback). Max Ammo (`fill_all`) recharges it.
Slice 21 (doc 05 §6): every weapon has an upgrade `level` (0..3, weapons/upgrades.py). Everything here reads the
weapon's EFFECTIVE stats (`wstats`), so damage, magazine, reserve, heat shots, knockback and battery follow the level.
`set_level` (the Upgrade Machine, `weapon <key> u2`) refills that weapon. Replacing a weapon loses its upgrades.
- Pistol U2 / U3 double barrel: every shot is a pair, the 2nd bullet PISTOL_DOUBLE_GAP later at "double" x damage
  (U2 half, U3 full), 2 ammo; with 1 bullet left only 1 fires. It rides on the burst timer (sprint / switching stop it).
- Knife U2 light feet: + KNIFE_SPEED_BONUS while the knife is in your hands (`speed_bonuses`).
- Knife U3 stab: right click (`press_alt`, click buffer too) while holding the knife: KNIFE_STAB_MULT x knife damage to
  the nearest creature in the swing's arc and reach, no knockback, its own KNIFE_STAB_COOLDOWN (hit or miss); the
  creature then bleeds KNIFE_BLEED_DPS until it dies (systems/status.py; never bosses).
Slice 27 (weapons/uniques.py): Shotgun U2 10 pellets / Sniper U2 pierce 3 / Rifle U2 fire_interval are data in the U2 row.
- Shotgun U3: after each blast the creatures 1-2 of whose pellets landed and that live are stunned (`uniques.glancing`).
- Sniper U3 headshot, Rifle U3 lone target: per hit, in hitscan.apply.
- Rainbow U2 / U3: every burst is counted (`Gun.bursts`); a trail burst lays its trail along its FIRST bullet's ray.
`Loadout.last` keeps the last shot's numbers (pellets, hits, the unique multiplier) for the checks.
"""

from __future__ import annotations

import math

import balance
from mortui.core.commands import CHOICE, INT, ONOFF, STR, Arg, CommandError
from mortui.systems import perks, sidepanel
from mortui.weapons.slime import SlimeBall
from mortui.weapons import boomerang as boomerang_mod, hitscan, laser, moving, melee as melee_mod, tech_charge as tech_charge_mod, uniques, upgrades

MELEE = "melee"                 # `held` value while the melee weapon is out


def stats(key: str) -> dict:
    """The BASE row (level 0). Weapons in hand use `wstats` (their upgrade level)."""
    return balance.WEAPONS[key]


def wstats(w) -> dict:
    """The effective stats of a weapon in hand (Gun / MeleeWeapon): its row at its upgrade level."""
    return upgrades.level_stats(w.key, w.level)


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
    def __init__(self, key: str, level: int = 0):
        self.key = key
        self.level = level                      # upgrades bought (0..3, weapons/upgrades.py)
        s = upgrades.level_stats(key, level)
        self.heat = laser.Heat() if laser.is_heat(s) else None     # heat guns have no magazine / reserve
        self.mag = s["magazine"] or 0
        self.reserve = s["reserve"] or 0
        self.next_fire = -1.0                   # game time it may fire again (< 0 = ready since before t=0)
        self.reload_end: float | None = None
        self.reload_start: float | None = None
        self.last_shot = -1.0
        self.shots = 0
        self.burst_left = 0                     # bullets still to come in the running burst
        self.burst_next = 0.0                   # game time the next one is due
        self.burst_gap = 0.0                    # s between its bullets (burst_interval, or the Pistol pair's gap)
        self.burst_mult = 1.0                   # damage share of the queued bullets (the Pistol pair's 2nd: 0.5 / 1)
        self.charge_start = None
        self.charge_stage = 0                   # Pulse Cannon U2/U3: highest charge stage reached on current hold
        self.bursts = 0                         # bursts fired (Rainbow U2 / U3: every 4th lays a trail)
        self.trail_next: str | None = None      # the running burst's first bullet lays this trail ("slow" / "speed")
        self.crits = 0                          # Sniper U3 headshots landed
        self.next_rear = -1.0                   # Ray Gun U2 / U3: rear shot's own fire_interval (independent of left)
        self.rear_shots = 0
        self.catch_ready = -1.0                 # Robotic Boomerang: BOOMERANG_CATCH_DELAY after catching

    @property
    def reloading(self) -> bool:
        return self.reload_end is not None

    def can_rear(self) -> bool:
        return bool(wstats(self).get("rear"))

    def debug_info(self, now: float) -> dict:
        s = wstats(self)
        mode = s.get("ammo", "mag")
        if self.heat is not None:
            h = self.heat
            info = {"key": self.key, "level": f"U{self.level}", "heat": f"{h.heat:.2f}/{s['heat_shots']} shots",
                    "fire in": round(max(0.0, self.next_fire - now), 3), "shots": self.shots}
            if h.locked(now):
                info["overheat left"] = round(h.locked_until - now, 3)
            return info
        if mode == "charges":
            return {"key": self.key, "level": f"U{self.level}", "charges": f"{self.reserve}/{s['reserve']}",
                    "fire in": round(max(0.0, self.next_fire - now), 3), "shots": self.shots}
        if mode == "none":
            return {"key": self.key, "level": f"U{self.level}", "ammo": "infinite",
                    "fire in": round(max(0.0, max(self.next_fire, self.catch_ready) - now), 3), "shots": self.shots}
        info = {"key": self.key, "level": f"U{self.level}", "mag": f"{self.mag}/{s['magazine']}",
                "reserve": self.reserve,
                "fire in": round(max(0.0, self.next_fire - now), 3), "shots": self.shots}
        if self.can_rear():
            info["rear in"] = round(max(0.0, self.next_rear - now), 3)
            if self.rear_shots:
                info["rear shots"] = self.rear_shots
        if self.reloading:
            info["reload left"] = round(self.reload_end - now, 3)
        if self.burst_left:
            info["burst left"] = self.burst_left
        if s.get("burst"):
            info["bursts"] = self.bursts
        if self.crits:
            info["crits"] = self.crits
        return info


class MeleeWeapon:
    def __init__(self, key: str, level: int = 0):
        self.key = key
        self.level = level                      # upgrades bought (0..3)
        s = upgrades.level_stats(key, level)
        self.next_swing = -1.0
        self.swing_at: float | None = None      # the pending swing lands at this game time
        self.swing_angle = 0.0
        self.swing_start = -1.0                 # for the rig's arm sweep
        self.swing_id = 0
        self.swings = 0
        self.battery: int | None = s.get("battery")      # kJ (Saber); None = no battery
        self.cooldown_len = s["cooldown"]       # the last swing's cooldown (the hilt bash has its own)
        self.swing_hilt = False                 # the pending / last swing is a hilt bash (empty battery)
        self.next_stab = -1.0                   # Knife U3: the stab's own cooldown (game time it may stab again)
        self.stab_at: float | None = None       # the pending stab lands at this game time
        self.stab_angle = 0.0
        self.stab_start = -1.0                  # for the rig's thrust
        self.stab_id = 0
        self.stabs = 0
        self.block_until = -1.0                 # Saber U2 / U3: front block window after each powered swing lands
        self.blocks = 0
        self.reflects = 0

    def hilt(self) -> bool:
        """An empty battery: the next swing is a hilt bash."""
        return self.battery is not None and self.battery <= 0

    def can_stab(self) -> bool:
        return bool(wstats(self).get("stab"))

    def debug_info(self, now: float) -> dict:
        info = {"key": self.key, "level": f"U{self.level}", "cooldown left": round(max(0.0, self.next_swing - now), 3),
                "swings": self.swings}
        if self.can_stab():
            info["stab"] = f"{max(0.0, self.next_stab - now):.2f} s" if now < self.next_stab else "ready"
        if uniques.has(wstats(self), uniques.SABER_BLOCK):
            left = self.block_until - now
            info["block"] = f"{left:.2f} s" if left > 0 else "idle"
        if self.battery is not None:
            info["battery"] = f"{self.battery} kJ" + (" (hilt)" if self.hilt() else "")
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
        self.alt_time: float | None = None       # a right click waiting (click buffer): the Knife U3 stab
        self.trigger = False                     # fire button held (from the input, every step)
        self.forced_trigger: str | None = None   # test tool `trigger on|spam`
        self.infammo = False
        self.shot_id = 0                         # shots and swings, numbered (lane, `shots` overlay)
        self.dry_logged = False                  # one "click, empty" per left press
        self.alt_dry_logged = False              # one "click, empty" per right press (Ray Gun rear shot)
        self.last: dict = {}                     # the last shot: pellets, hits, unique multiplier (checks, slice 27)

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
    """After F5 balance reload (doc 13 §9): clamp every gun's magazine to the new magazine size, heat to the new
    bar, the battery to the new maximum."""
    lo = getattr(p, "weapons", None)
    if lo is None:
        return
    for _i, gun in lo.guns():
        if gun.key not in balance.WEAPONS:
            continue
        gun.level = min(gun.level, upgrades.max_level(gun.key))
        s = wstats(gun)
        if laser.is_heat(s):
            if gun.heat is None:
                gun.heat = laser.Heat()
            gun.heat.heat = min(gun.heat.heat, float(s["heat_shots"]))
        elif s.get("ammo", "mag") == "charges":
            gun.heat = None
            gun.mag = 0
            gun.reserve = min(gun.reserve, s["reserve"])
        elif s.get("ammo", "mag") == "none":
            gun.heat = None
            gun.mag = 0
            gun.reserve = 0
        else:
            gun.heat = None
            gun.mag = min(gun.mag, s["magazine"])
    m = lo.melee
    if m.key in balance.WEAPONS:
        m.level = min(m.level, upgrades.max_level(m.key))
        top = wstats(m).get("battery")
        m.battery = None if top is None else (top if m.battery is None else min(m.battery, top))


def _emit(world, text: str, **data) -> None:
    world.emit("weapon", text, **data)


# ---- slots & switching ---------------------------------------------------------------------------
def give_gun(world, p, key: str, slot: int | None = None, level: int = 0) -> int:
    """A fresh gun (full ammo, upgrade `level`, 0 = none). Into `slot` (0-based), else the first empty slot, else the
    held gun's slot (the one in your hands is replaced, with its upgrades). Then it is in your hands. Returns the
    slot."""
    lo = p.weapons
    if key not in gun_keys():
        raise ValueError(f"not a gun: {key}")
    if slot is None:
        owned = [i for i, g in enumerate(lo.slots) if g is not None and g.key == key]
        empty = [i for i, g in enumerate(lo.slots) if g is None]
        if owned:
            slot = owned[0]                      # never two of one gun: a fresh copy replaces it in its own slot
        elif empty:
            slot = empty[0]
        else:
            slot = lo.held if lo.held != MELEE else lo.last_gun
    if not 0 <= slot < len(lo.slots):
        raise ValueError(f"no slot {slot + 1}")
    old = lo.slots[slot]
    if old is not None:
        moving.clear_for_gun(world, old)
    lo.slots[slot] = Gun(key, level)
    _emit(world, f"{key}{f' U{level}' if level else ''} into slot {slot + 1}"
                 + (f" (replaces {old.key}{f' U{old.level}' if old.level else ''})" if old else ""), what="give",
          weapon=key, slot=slot)
    if lo.held == slot:
        lo.held = -1                             # make `select` switch to the new gun
    select(world, p, slot)
    return slot


def sync_slots(world, p, target: int, drop_slot: int | None = None, keep_slot: int | None = None,
               compact: bool = False) -> list[Gun]:
    """Resize the player's gun slots (+1 Weapon Slot, Sacrifice of Arms; doc 09 §1, §3.4, §3.11).
    - Growing: adds empty slots at the end.
    - Shrinking:
      * `keep_slot`: keep ONLY that slot's gun (3 -> 1 Sacrifice replacing +1 Weapon Slot), placed in slot 1.
      * `drop_slot`: remove that slot's gun, compact survivors in order into 0..target-1.
      * Default (`compact=False`): remove the highest slot(s) >= target (losing +1 Weapon Slot).
      * `compact=True`: compact existing guns into 0..target-1 when no gun needs to be lost (1 gun + Sacrifice).
    Every lost gun has its upgrades, running reload and placed objects (Tech Charge, Boomerang) cleared immediately.
    If the held gun is lost, switches to slot 1 (or MELEE if no guns remain). Returns the lost guns."""
    lo = p.weapons
    target = max(1, int(target))
    cur = len(lo.slots)
    if target == cur:
        return []
    if target > cur:
        lo.slots.extend([None] * (target - cur))
        _emit(world, f"weapon slots {cur} -> {target}", what="slots", slots=target)
        return []
    held_gun = lo.held_weapon() if lo.held != MELEE else None
    lost: list[Gun] = []
    if keep_slot is not None:
        if not 0 <= keep_slot < cur or lo.slots[keep_slot] is None:
            raise ValueError(f"no gun in slot {keep_slot + 1}")
        kept = [lo.slots[keep_slot]]
        lost = [g for i, g in enumerate(lo.slots) if g is not None and i != keep_slot]
        new_slots: list[Gun | None] = kept + [None] * (target - len(kept))
    elif drop_slot is not None:
        if not 0 <= drop_slot < cur or lo.slots[drop_slot] is None:
            raise ValueError(f"no gun in slot {drop_slot + 1}")
        lost.append(lo.slots[drop_slot])
        kept = [g for i, g in enumerate(lo.slots) if g is not None and i != drop_slot]
        if len(kept) > target:
            lost.extend(kept[target:])
            kept = kept[:target]
        new_slots = kept + [None] * (target - len(kept))
    elif compact:
        kept = [g for g in lo.slots if g is not None]
        if len(kept) > target:
            lost = kept[target:]
            kept = kept[:target]
        new_slots = kept + [None] * (target - len(kept))
    else:
        lost = [g for g in lo.slots[target:] if g is not None]
        new_slots = list(lo.slots[:target])
    for g in lost:
        moving.clear_for_gun(world, g)
        g.reload_end = g.reload_start = None
        g.burst_left = 0
        g.charge_start = None
        g.charge_stage = 0
        _emit(world, f"lost {g.key}{f' U{g.level}' if g.level else ''} (slot removed)", what="lose_slot",
              weapon=g.key, level=g.level)
    lo.slots = new_slots
    if lo.held != MELEE:
        if held_gun is not None and held_gun in lo.slots:
            lo.held = lo.slots.index(held_gun)
            lo.last_gun = lo.held
        else:
            first = next((i for i, g in enumerate(lo.slots) if g is not None), None)
            lo.held = first if first is not None else MELEE
            lo.last_gun = first if first is not None else 0
            lo.switch_end = world.time + perks.switch_time(p)
            lo.press_time = lo.alt_time = None
            _emit(world, f"switched to {lo.held_key()} after losing gun slot", what="switch", weapon=lo.held_key())
    else:
        lo.last_gun = min(lo.last_gun, target - 1)
        if lo.slots[lo.last_gun] is None:
            first = next((i for i, g in enumerate(lo.slots) if g is not None), 0)
            lo.last_gun = first
    _emit(world, f"weapon slots {cur} -> {target}", what="slots", slots=target)
    return lost


def set_melee(world, p, key: str, level: int = 0) -> None:
    """The melee slot is never empty; a new melee weapon replaces the old one (and its upgrades)."""
    lo = p.weapons
    if key not in melee_keys():
        raise ValueError(f"not a melee weapon: {key}")
    old = lo.melee
    lo.melee = MeleeWeapon(key, level)
    _emit(world, f"melee slot: {key}{f' U{level}' if level else ''} (replaces {old.key}"
                 f"{f' U{old.level}' if old.level else ''})", what="give", weapon=key, slot=MELEE)


def weapon_at(p, which):
    """The weapon in gun slot `which` (0-based) or MELEE; None for an empty slot."""
    lo = p.weapons
    if which == MELEE:
        return lo.melee
    return lo.slots[which] if 0 <= which < len(lo.slots) else None


def refill(world, p, w, source: str) -> None:
    """One weapon full again (an upgrade, doc 10 §2): magazine + reserve (a running reload ends), the Laser's heat
    back to 0 (lock over), the Saber battery."""
    s = wstats(w)
    if isinstance(w, Gun):
        mode = s.get("ammo", "mag")
        if w.heat is not None:
            w.heat = laser.Heat()
        elif mode == "charges":
            w.reserve = s["reserve"]
        elif mode == "none":
            pass
        else:
            w.mag, w.reserve = s["magazine"], s["reserve"]
            w.reload_end = w.reload_start = None
    elif s.get("battery") is not None:
        w.battery = s["battery"]
    _emit(world, f"{w.key} refilled ({source})", what="refill", weapon=w.key, source=source)


def set_level(world, p, which, level: int, source: str = "dev"):
    """Set the upgrade level of the weapon in slot `which` (or MELEE) and refill it (doc 10 §2). Returns the weapon."""
    w = weapon_at(p, which)
    if w is None:
        raise ValueError("no weapon there")
    top = upgrades.max_level(w.key)
    if not 0 <= level <= top:
        raise ValueError(f"{w.key} has levels 0..{top}")
    before = w.level
    if isinstance(w, Gun):
        w.charge_start = None
        w.charge_stage = 0
    w.level = level
    refill(world, p, w, source)
    _emit(world, f"{w.key} upgrade level U{before} -> U{level} ({source})", what="level", weapon=w.key, level=level,
          before=before, source=source)
    return w


def speed_bonuses(p) -> list:
    """(source, walk, sprint) from the weapon in your hands (Knife U2 light feet; Laser U3 heat speed: only the bigger
    of the two counts, and you hold one at a time)."""
    lo = getattr(p, "weapons", None)
    if lo is None:
        return []
    if lo.held == MELEE:
        bonus = wstats(lo.melee).get("speed_bonus")
        return [("light feet", bonus[0], bonus[1])] if bonus else []
    w = lo.held_weapon()
    if isinstance(w, Gun) and w.heat is not None:
        s = wstats(w)
        if uniques.has(s, uniques.HEAT_SPEED):
            frac = laser.fraction(w.heat, s)
            if frac > 0.0:
                walk, sprint = uniques.heat_speed_bonus(frac)
                return [("heat speed", walk, sprint)]
    return []


def select(world, p, which: int | str) -> bool:
    """Switch to a gun slot (0-based) or MELEE. An empty slot or the weapon already held: nothing."""
    lo = p.weapons
    if p.dead or which == lo.held:
        return False
    if which != MELEE and not (0 <= which < len(lo.slots) and lo.slots[which] is not None):
        return False
    now = world.time
    before = lo.held_key()
    old = lo.held_weapon()
    if isinstance(old, Gun):
        old.charge_start = None
        old.charge_stage = 0
    if isinstance(old, Gun) and old.burst_left:
        _stop_burst(world, old, "switch")
    if lo.held == MELEE:
        lo.melee.block_until = -1.0              # switching off the Saber ends any active block window
    if lo.held != MELEE and 0 <= lo.held < len(lo.slots):
        lo.last_gun = lo.held
    lo.held = which
    switch = perks.switch_time(p)               # WEAPON_SWITCH_TIME, Fast Hands: FAST_HANDS_SWITCH_TIME
    lo.switch_end = now + switch
    lo.press_time = lo.alt_time = None          # a click meant for the old weapon is not carried over
    _emit(world, f"switch {before} -> {lo.held_key()} ({switch:g} s)", what="switch",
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
    s = wstats(gun)
    mode = s.get("ammo", "mag")
    if gun.heat is not None:
        return "it never reloads (heat)"
    if mode == "charges":
        return "it never reloads (charges)"
    if mode == "none":
        return "it has no ammo"
    if gun.reloading:
        return "already reloading"
    if gun.mag >= s["magazine"]:
        return "magazine full"
    if gun.reserve <= 0 and not lo.infammo:
        return "no reserve ammo"
    now = world.time
    took = perks.reload_time(p, reload_time(gun.key))     # Fast Hands: x FAST_HANDS_RELOAD_MULT
    gun.charge_start = None
    gun.charge_stage = 0
    gun.reload_start = now
    gun.reload_end = now + took
    _emit(world, f"{gun.key} reload {took:g} s (mag {gun.mag}, reserve {gun.reserve})", what="reload",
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
    s = wstats(gun)
    take = s["magazine"] - gun.mag if lo.infammo else min(s["magazine"] - gun.mag, gun.reserve)
    gun.mag += take
    if not lo.infammo:
        gun.reserve -= take
    gun.reload_end = gun.reload_start = None
    _emit(world, f"{gun.key} reloaded: mag {gun.mag}, reserve {gun.reserve}", what="reloaded", weapon=gun.key)


def fill_all(world, p, source: str) -> None:
    """Max Ammo / `ammo full`: every gun's magazine and reserve full; running reloads end (already full). The
    Laser's heat is untouched (doc 05 §3); the Saber's battery is recharged (doc 05 §4)."""
    for _i, gun in p.weapons.guns():
        s = wstats(gun)
        mode = s.get("ammo", "mag")
        if mode in ("heat", "none"):
            continue
        if mode == "charges":
            gun.reserve = s["reserve"]
            continue
        gun.mag, gun.reserve = s["magazine"], s["reserve"]
        gun.reload_end = gun.reload_start = None
    m = p.weapons.melee
    top = wstats(m).get("battery")
    extra = ""
    if top is not None:
        m.battery = top
        extra = f", {m.key} battery {top} kJ"
    _emit(world, f"every gun full ({source}){extra}", what="fill", source=source)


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


def press_alt(world, p) -> None:
    """Right click down (doc 01 §8): Knife U3 stab or Ray Gun U2 / U3 rear shot. Resolved in the next game step
    (with the click buffer); with nothing to do it is dropped."""
    if p.dead:
        return
    p.weapons.alt_time = world.time
    p.weapons.alt_dry_logged = False


def ready_time(lo: Loadout, w) -> float:
    if isinstance(w, Gun):
        lock = w.heat.locked_until if w.heat is not None and w.heat.locked_until is not None else -1.0
        return max(w.next_fire, w.catch_ready, lo.switch_end, w.reload_end if w.reloading else -1.0, lock)
    return max(w.next_swing, lo.switch_end)


def update(world, p, dt: float) -> None:
    """One game step: reloads finish, a pending swing lands, then the trigger."""
    lo = p.weapons
    now = world.time
    eps = balance.TIME_EPSILON
    for _i, gun in lo.guns():                    # every gun's own reload timer and heat, held or not
        if gun.reloading and now >= gun.reload_end - eps:
            _finish_reload(world, p, gun)
        if gun.heat is not None and laser.cool(gun.heat, wstats(gun), now, dt):
            _emit(world, f"{gun.key} cooled down: fires again", what="cooled", weapon=gun.key)
    m = lo.melee
    if m.swing_at is not None and now >= m.swing_at - eps:
        m.swing_at = None
        if not p.dead:
            _land_swing(world, p, m)
    if m.stab_at is not None and now >= m.stab_at - eps:
        m.stab_at = None
        if not p.dead:
            _land_stab(world, p, m)
    if p.dead:
        for _, gun in lo.guns():
            gun.charge_start = None
            gun.charge_stage = 0
        lo.press_time = lo.alt_time = None
        return
    if sidepanel.blocks_weapons(world):          # a side panel is open: no shooting or swinging (doc 10 §1)
        lo.press_time = lo.alt_time = None
        w = lo.held_weapon()
        if isinstance(w, Gun):
            w.charge_start = None
            w.charge_stage = 0
        if isinstance(w, Gun) and w.burst_left:
            _stop_burst(world, w, "side panel")
        return
    if lo.forced_trigger == "spam" and lo.press_time is None:
        lo.press_time = now
    held = lo.trigger or lo.forced_trigger is not None
    w = lo.held_weapon()
    if w is None:
        lo.press_time = None
        return
    if isinstance(w, Gun) and w.burst_left:
        _continue_burst(world, p, w, dt)
    if lo.alt_time is not None:
        _alt(world, p, w, dt)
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
    s = wstats(w)
    auto = s["fire_mode"] == "auto" and held
    charging = w.charge_start is not None
    if press is None and not auto and not charging:
        return
    if p.sprinting:
        w.charge_start = None
        w.charge_stage = 0
        lo.press_time = None                     # semi: needs a new click; auto: resumes after the sprint
        return
    if s["shot"] == "boomerang":
        bm = boomerang_mod.active_for(world, w)
        if bm is not None:
            if press is not None:
                if not lo.switching(now):
                    lo.press_time = None
                    if bm.state != "return":
                        bm.recall(world)
                elif lo.switch_end - press > balance.CLICK_BUFFER + eps:
                    lo.press_time = None
            return
    if s["shot"] == "tech_charge":
        if len(tech_charge_mod.active_for(world, w)) >= tech_charge_mod.max_placed(s):
            lo.press_time = None
            return
        if w.reserve <= 0 and not lo.infammo:
            if press is not None:
                lo.press_time = None
                if not lo.dry_logged:
                    lo.dry_logged = True
                    _emit(world, f"{w.key}: click, empty (no charges left)", what="dry", weapon=w.key)
            return
    if s.get("ammo", "mag") == "mag" and w.mag <= 0:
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
        if "charge" in s["uniques"] and held and lo.forced_trigger != "spam":
            if not charging:
                w.charge_start = now
                w.charge_stage = 0
            else:
                stage = charge_stage(now - w.charge_start)
                if stage > w.charge_stage:
                    w.charge_stage = stage
                    _emit(world, f"{w.key} charge stage {stage}", what="charge_stage", weapon=w.key,
                          stage=stage, x=p.x, y=p.y, angle=p.facing)
            return
        _fire(world, p, w, _anchor(ready, now, dt))
        w.charge_start = None
        w.charge_stage = 0
    elif press is not None and ready - press > balance.CLICK_BUFFER + eps:
        lo.press_time = None                     # too early: dropped (only the buffer window is kept)


def _anchor(ready: float, now: float, dt: float) -> float:
    """The moment the action counts from: when the weapon became ready, if that was inside this step."""
    return ready if ready > now - dt - balance.TIME_EPSILON else now


def _fire(world, p, gun: Gun, anchor: float) -> None:
    """A trigger pull: the schedule, then the first bullet (a burst gun queues the rest; the Pistol U2 / U3 pair
    queues its 2nd bullet when there are 2 in the magazine)."""
    s = wstats(gun)
    gun.next_fire = anchor + perks.fire_interval(p, s["fire_interval"])    # Quick Fire: / QUICK_FIRE_RATE
    if s.get("burst"):
        gun.burst_left = s["burst"] - 1
        gun.burst_next = anchor + s["burst_interval"]
        gun.burst_gap, gun.burst_mult = s["burst_interval"], 1.0
        gun.bursts += 1
        gun.trail_next = uniques.trail_kind(gun.bursts, s)      # Rainbow U2 / U3: this burst lays a trail
    elif s.get("double") and (gun.mag >= 2 or p.weapons.infammo):
        gun.burst_left = 1
        gun.burst_next = anchor + balance.PISTOL_DOUBLE_GAP
        gun.burst_gap, gun.burst_mult = balance.PISTOL_DOUBLE_GAP, s["double"]
    _shoot(world, p, gun, anchor)


def _continue_burst(world, p, gun: Gun, dt: float) -> None:
    """The rest of a running burst (Rainbow Rifle), on its own timer. Sprint / empty magazine stop it."""
    lo = p.weapons
    now = world.time
    eps = balance.TIME_EPSILON
    while gun.burst_left > 0:
        if p.sprinting:
            _stop_burst(world, gun, "sprint")
            return
        if gun.mag <= 0:
            _stop_burst(world, gun, "empty")
            return
        if now < gun.burst_next - eps or lo.switching(now):
            return
        at = _anchor(gun.burst_next, now, dt)
        gun.burst_left -= 1
        gun.burst_next = at + gun.burst_gap
        _shoot(world, p, gun, at, gun.burst_mult)


def _stop_burst(world, gun: Gun, why: str) -> None:
    left = gun.burst_left
    gun.burst_left = 0
    _emit(world, f"{gun.key} burst stopped ({why}, {left} not fired)", what="burst_stop", weapon=gun.key, why=why,
          left=left)


def _shot_range(world, s: dict) -> float:
    rng = hitscan.gun_range(s)
    if rng == math.inf:                          # Ray Gun: unlimited, stops at walls (the map is walled in)
        rng = math.hypot(world.map.width, world.map.height)
    return rng


def _trace(world, p, angle: float, rng: float, pierce) -> dict:
    near = world.spatial.query_segment(p.x, p.y, p.x + math.cos(angle) * rng, p.y + math.sin(angle) * rng,
                                       world.max_creature_radius)       # spatial hash: never every creature
    return hitscan.trace(world.map.blocks_shots, [c for c in near if not c.dead and not c.in_closet],
                         p.x, p.y, angle, rng, pierce)


def _shoot(world, p, gun: Gun, at: float, mult: float = 1.0, angle: float | None = None, rear: bool = False) -> None:
    """One bullet / blast / bolt leaves the gun: ammo or heat, the ray(s), the hits, the event. `mult`: this bullet's
    share of the damage (the Pistol pair's 2nd bullet, or the Ray Gun U2 rear shot). `angle`: overrides facing
    (Ray Gun rear shot fires straight behind)."""
    lo = p.weapons
    s = wstats(gun)
    heat_mult = 1.0
    notes = []
    if rear:
        notes.append(f"rear shot {mult * 100:.0f}%" if abs(mult - 1.0) > 1e-9 else "rear shot")
    if gun.heat is not None and uniques.has(s, uniques.HEAT_DAMAGE):
        heat_mult = uniques.heat_damage_mult(laser.fraction(gun.heat, s))      # read BEFORE this shot adds +1 heat
        if heat_mult > 1.0 + 1e-9:
            notes.append(f"heat +{(heat_mult - 1) * 100:.0f}%")
    base_mult = mult * heat_mult
    base_note = ", ".join(notes)
    mode = s.get("ammo", "mag")
    used = 0 if (lo.infammo or mode in ("heat", "none")) else 1
    if mode == "charges":
        gun.reserve -= used
    else:
        gun.mag -= used
    gun.shots += 1
    gun.last_shot = world.time
    lo.shot_id += 1
    sid = lo.shot_id
    overheat = laser.add_shot(gun.heat, s, at) if gun.heat is not None else False
    rng = _shot_range(world, s)
    shot_angle = p.facing if angle is None else angle
    if s["shot"] in ("pulse", "slime", "tech_charge", "boomerang"):
        if s["shot"] == "pulse":
            held = 0.0 if gun.charge_start is None else world.time - gun.charge_start
            projectile = moving.Pulse(world, gun, s, sid, held)
            stop = "launch"
        elif s["shot"] == "slime":
            projectile = SlimeBall(p, gun, s, sid)
            stop = "launch"
        elif s["shot"] == "tech_charge":
            active = tech_charge_mod.active_for(world, gun)
            mini = any(not c.mini for c in active)
            projectile = tech_charge_mod.TechCharge(world, p, gun, s, sid, mini=mini)
            stop = "throw"
        else:
            projectile = boomerang_mod.Boomerang(world, p, gun, s, sid)
            stop = "throw"
        world.moving_shots.append(projectile)
        lo.last = {"hits": 0, "damage": 0}
        _emit(world, projectile.describe(), what="shot", weapon=gun.key, shot=sid, x0=p.x, y0=p.y,
              x1=p.x, y1=p.y, angle=shot_angle, stop=stop, ammo=used, hits=0, n=gun.shots)
        return
    if s.get("pellets", 1) >= 2:
        # Pellets one at a time, left to right: each traced against the creatures still alive (pass-through).
        pellets = []
        hits = 0
        landed = []
        for a in hitscan.pellet_angles(shot_angle, s):
            r = _trace(world, p, a, rng, s["pierce"])
            hitscan.apply(world, p, gun.key, r, sid, blast=True, stats=s, base_mult=base_mult, base_note=base_note)
            hits += len(r["landed"])
            landed += r["landed"]
            ex, ey = r["end"]
            pellets.append((ex, ey, r["stop"], a))
        lo.last = {"pellets": len(pellets), "hits": hits, "mult": base_mult, "rear": rear,
                   "damage": sum(h["damage"] for h in landed if not h.get("absorbed"))}
        if uniques.has(s, uniques.GLANCING_STUN):
            _glancing_stun(world, landed)
        mid = pellets[len(pellets) // 2]
        on = sum(1 for pl in pellets if pl[2] == "creature")
        _emit(world, f"{gun.key} shot #{sid}: {len(pellets)} pellets, {on} on creatures, {hits} hit(s), "
                     f"mag {gun.mag}, reserve {gun.reserve}", what="shot", weapon=gun.key, shot=sid, x0=p.x, y0=p.y,
              x1=mid[0], y1=mid[1], angle=shot_angle, stop=mid[2], ammo=used, hits=hits, pellets=pellets, n=gun.shots,
              rear=rear)
    else:
        result = _trace(world, p, shot_angle, rng, s["pierce"])
        ex, ey = result["end"]
        extra = {"heat": round(gun.heat.heat, 3)} if gun.heat is not None else {}
        ammo_text = (f"heat {gun.heat.heat:g}/{s['heat_shots']}" if gun.heat is not None
                     else f"mag {gun.mag}, reserve {gun.reserve}")
        _emit(world, f"{gun.key}{' rear' if rear else ''} shot #{sid}: {result['stop']} at {result['length']:.2f} t, "
                     f"{len(result['hits'])} hit(s), {ammo_text}", what="shot", weapon=gun.key, shot=sid, x0=p.x,
              y0=p.y, x1=ex, y1=ey, angle=shot_angle, stop=result["stop"], ammo=used, hits=len(result["hits"]),
              n=gun.shots, level=gun.level, share=mult, rear=rear, **extra)
        hitscan.apply(world, p, gun.key, result, sid, stats=s, base_mult=base_mult, base_note=base_note)
        got = result["landed"]
        gun.crits += sum(1 for h in got if h.get("crit"))
        lo.last = {"pellets": 1, "hits": len(got), "mult": got[0]["mult"] if got else base_mult, "rear": rear,
                   "damage": got[0]["damage"] if got else 0.0}
        if gun.trail_next is not None:           # the trail burst's first bullet: its ray is the trail
            uniques.lay(world, gun.trail_next, p.x, p.y, ex, ey, f"{gun.key} burst {gun.bursts}")
            gun.trail_next = None
    if overheat:
        _emit(world, f"{gun.key} OVERHEAT: locked {s['overheat_lock']:g} s", what="overheat", weapon=gun.key,
              lock=s["overheat_lock"])


def _glancing_stun(world, landed: list[dict]) -> None:
    """Shotgun U3: the creatures that took 1-2 landed pellets of this blast and live are stunned (doc 05 §6.3)."""
    from mortui.systems import status
    if not landed:
        return
    by_id = {c.id: c for c in world.creatures}
    for cid, n in uniques.glancing(landed).items():
        c = by_id.get(cid)
        if c is not None and not c.dead and status.stun(world, c, balance.SHOTGUN_STUN_TIME,
                                                        f"shotgun glancing stun, {n} pellet{'s' if n > 1 else ''}"):
            world.unique_counts["stuns"] += 1


def unique_line(world, p, gun: Gun) -> str:
    """The unique-effect line of a gun for the panel / `uniques` ("" without one)."""
    s = wstats(gun)
    aimed, n = None, None
    if uniques.has(s, uniques.LONE_TARGET):
        r = _trace(world, p, p.facing, _shot_range(world, s), 0)
        if r["hits"]:
            aimed = r["hits"][0][1]
            n = uniques.lone_count(world, aimed)
    return uniques.gun_line(gun, s, world.time, aimed, n)


def _swing(world, p, m: MeleeWeapon, anchor: float) -> None:
    lo = p.weapons
    s = wstats(m)
    hilt = m.hilt()
    if m.battery is not None and not hilt:
        m.battery -= 1                           # 1 kJ per swing, hit or miss
    cooldown = s["hilt_cooldown"] if hilt else s["cooldown"]
    m.next_swing = anchor + cooldown
    m.cooldown_len = cooldown
    m.swing_hilt = hilt
    m.swing_at = world.time + s["hit_delay"]
    m.swing_angle = p.facing
    m.swing_start = world.time
    m.swings += 1
    lo.shot_id += 1
    m.swing_id = lo.shot_id
    kj = "" if m.battery is None else (", hilt bash (battery empty)" if hilt else f", battery {m.battery} kJ")
    _emit(world, f"{m.key} swing #{m.swing_id} (lands in {s['hit_delay']:g} s{kj})", what="swing", weapon=m.key,
          shot=m.swing_id, angle=p.facing, hilt=hilt)
    if m.battery == 0 and not hilt:
        _emit(world, f"{m.key} battery empty: hilt bash from now on ({s['hilt_damage']:g} dmg, "
                     f"{s['hilt_cooldown']:g} s)", what="battery_empty", weapon=m.key)


def swing_stats(m: MeleeWeapon) -> dict:
    """The stats of the pending / last swing: the hilt bash swaps in its damage (keeps the knockback)."""
    s = wstats(m)
    return dict(s, damage=s["hilt_damage"]) if m.swing_hilt else s


def _land_swing(world, p, m: MeleeWeapon) -> None:
    s = swing_stats(m)
    result = melee_mod.resolve(world, p, m.key, s, m.swing_angle, m.swing_id)
    p.weapons.last = {"pellets": 1, "hits": len(result["landed"]), "mult": 1.0, "rear": False}
    if uniques.has(s, uniques.HAMMER_STUN) and result["landed"]:
        _hammer_stun(world, result["landed"])
    if not m.swing_hilt and p.weapons.held == MELEE and uniques.has(s, uniques.SABER_BLOCK):
        m.block_until = world.time + balance.SABER_BLOCK_WINDOW
        _emit(world, f"{m.key} block window {balance.SABER_BLOCK_WINDOW:g} s (front {balance.SABER_BLOCK_ARC:g} deg)",
              what="block_window", weapon=m.key, until=m.block_until, duration=balance.SABER_BLOCK_WINDOW)
    _emit(world, f"{m.key} swing #{m.swing_id} lands: {len(result['landed'])} hit(s)", what="swing_hit",
          weapon=m.key, shot=m.swing_id, x=p.x, y=p.y, angle=m.swing_angle, arc=s["arc"], reach=s["reach"],
          radius=p.hitbox + s["reach"], hits=len(result["landed"]), hilt=m.swing_hilt)


def _hammer_stun(world, landed: list[dict]) -> None:
    """Hammer U3: every surviving unshielded creature hit is stunned HAMMER_STUN_TIME (bosses / dummies immune)."""
    from mortui.systems import status
    for h in landed:
        if h.get("absorbed") or h.get("killed"):
            continue
        c = h.get("creature")
        if c is not None and not c.dead and status.stun(world, c, balance.HAMMER_STUN_TIME, "hammer stun"):
            world.unique_counts["hammer_stuns"] += 1


# ---- Right click: Knife U3 stab & Ray Gun U2 / U3 rear shot (doc 05 §6.3) ----------------------------------
def _alt(world, p, w, dt: float) -> None:
    """A right click waiting: Ray Gun U2 / U3 rear shot, or Knife U3 stab."""
    lo = p.weapons
    now = world.time
    eps = balance.TIME_EPSILON
    press = lo.alt_time
    if isinstance(w, Gun) and "recall" in wstats(w)["uniques"]:
        lo.alt_time = None
        if not p.sprinting and not lo.switching(now):
            moving.recall(world, w)
        return
    if isinstance(w, Gun) and wstats(w)["shot"] == "tech_charge":
        if p.sprinting:
            lo.alt_time = None
            return
        nxt = tech_charge_mod.next_detonate_time(world, w)
        if nxt is None:
            lo.alt_time = None
            return
        ready = max(nxt, lo.switch_end)
        if now >= ready - eps:
            lo.alt_time = None
            tech_charge_mod.detonate_all(world, p, w, _anchor(ready, now, dt))
        elif ready - press > balance.CLICK_BUFFER + eps:
            lo.alt_time = None
        return
    if isinstance(w, Gun) and wstats(w)["shot"] == "boomerang":
        lo.alt_time = None
        if not p.sprinting and not lo.switching(now):
            bm = boomerang_mod.active_for(world, w)
            if bm is not None:
                bm.start_spin(world)
        return
    if isinstance(w, Gun) and w.can_rear():
        if p.sprinting:
            lo.alt_time = None
            return
        if w.mag <= 0 and not w.reloading:
            lo.alt_time = None
            why = start_reload(world, p, w)
            if why is not None and not lo.alt_dry_logged:
                lo.alt_dry_logged = True
                _emit(world, f"{w.key}: click, empty ({why})", what="dry", weapon=w.key)
            return
        ready = max(w.next_rear, lo.switch_end, w.reload_end if w.reloading else -1.0)
        if now >= ready - eps:
            lo.alt_time = None
            _fire_rear(world, p, w, _anchor(ready, now, dt))
        elif ready - press > balance.CLICK_BUFFER + eps:
            lo.alt_time = None
        return
    if not isinstance(w, MeleeWeapon) or not w.can_stab():
        lo.alt_time = None
        _emit(world, f"right click: nothing to do with the {lo.held_key()}", what="alt_none", weapon=lo.held_key())
        return
    ready = max(w.next_stab, lo.switch_end)
    if now >= ready - eps:
        lo.alt_time = None
        _stab(world, p, w, _anchor(ready, now, dt))
    elif ready - press > balance.CLICK_BUFFER + eps:
        lo.alt_time = None
        _emit(world, f"{w.key} stab not ready ({ready - now:.1f} s left)", what="stab_wait", weapon=w.key,
              left=ready - now)


def _fire_rear(world, p, gun: Gun, anchor: float) -> None:
    """Ray Gun U2 / U3 rear shot: independent RAY_REAR_INTERVAL timer, straight behind, uses 1 ammo."""
    s = wstats(gun)
    gun.next_rear = anchor + perks.fire_interval(p, balance.RAY_REAR_INTERVAL)
    gun.rear_shots += 1
    world.unique_counts["rear_shots"] += 1
    _shoot(world, p, gun, anchor, mult=s["rear"], angle=uniques.rear_angle(p.facing), rear=True)


def _stab(world, p, m: MeleeWeapon, anchor: float) -> None:
    s = wstats(m)
    lo = p.weapons
    m.next_stab = anchor + balance.KNIFE_STAB_COOLDOWN
    m.stab_at = world.time + s["hit_delay"]
    m.stab_angle = p.facing
    m.stab_start = world.time
    m.stabs += 1
    lo.shot_id += 1
    m.stab_id = lo.shot_id
    _emit(world, f"{m.key} stab #{m.stab_id} (lands in {s['hit_delay']:g} s, next in {balance.KNIFE_STAB_COOLDOWN:g} s)",
          what="stab", weapon=m.key, shot=m.stab_id, angle=p.facing)


def _land_stab(world, p, m: MeleeWeapon) -> None:
    """The stab lands: the nearest creature in the knife's arc and reach takes KNIFE_STAB_MULT x damage, no push;
    if it lives (and no Energy Shield took it, and it isn't a boss) it bleeds until it dies."""
    from mortui.systems import combat, status
    s = wstats(m)
    reach = p.hitbox + s["reach"] + world.max_creature_radius
    near = [c for c in world.spatial.query(p.x, p.y, reach) if not c.dead]
    hit_list = melee_mod.targets(world.map.blocks_melee, near, p.x, p.y, m.stab_angle, s["arc"], s["reach"], p.hitbox)
    target = hit_list[0] if hit_list else None
    bled = False
    if target is not None:
        hit = combat.CreatureHit(s["damage"] * balance.KNIFE_STAB_MULT, m.key, melee=True, knockback=0.0,
                                 interrupts=s["interrupts"], shot=m.stab_id)
        res = combat.hit_creature(world, target, hit)
        if res is not None and not res.absorbed and not res.killed:
            bled = status.apply_dot(world, target, "bleed", balance.KNIFE_BLEED_DPS, None, f"{m.key} stab")
    _emit(world, f"{m.key} stab #{m.stab_id} lands: " + ("nothing in reach" if target is None else
                                                          f"{target.name}" + (", bleeding" if bled else "")),
          what="stab_hit", weapon=m.key, shot=m.stab_id, x=p.x, y=p.y, angle=m.stab_angle,
          target=None if target is None else target.id, hits=0 if target is None else 1, bleed=bled)


def stab_progress(world, p):
    """0..1 while the Knife U3 stab recharges (HUD bar under the melee box); None without a stab or when ready."""
    m = p.weapons.melee
    if not m.can_stab():
        return None
    left = m.next_stab - world.time
    if left <= 0:
        return None
    return max(0.0, min(1.0, 1.0 - left / balance.KNIFE_STAB_COOLDOWN))


def charge_stage(held: float) -> int:
    """Pulse Cannon U2/U3 charge stage (0, 1, or 2) for a given hold time in seconds."""
    stage = 0
    for idx, (threshold, _dist, _cap) in enumerate(balance.PULSE_CHARGE_STAGES, 1):
        if held + balance.TIME_EPSILON >= threshold:
            stage = idx
    return stage


def pulse_charge_info(world, p) -> tuple[float, int, float] | None:
    """(held_s, stage 0..2, frac 0..1) while the held Pulse Cannon is charging; None otherwise."""
    if p is None or p.dead or getattr(p, "weapons", None) is None:
        return None
    w = p.weapons.held_weapon()
    if not isinstance(w, Gun) or w.charge_start is None:
        return None
    held = max(0.0, world.time - w.charge_start)
    max_t = balance.PULSE_CHARGE_STAGES[-1][0]
    frac = min(1.0, held / max_t) if max_t > 0 else 1.0
    return held, charge_stage(held), frac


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
    if isinstance(w, Gun) and w.heat is not None and w.heat.locked(now):
        lock = wstats(w)["overheat_lock"]
        return min(1.0, max(0.0, 1.0 - (w.heat.locked_until - now) / lock))
    if isinstance(w, MeleeWeapon) and now < w.next_swing:
        cd = w.cooldown_len
        return min(1.0, max(0.0, 1.0 - (w.next_swing - now) / cd)) if cd > 0 else None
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
        s = wstats(gun)
        lv = f" U{gun.level}" if gun.level else ""
        mode = s.get("ammo", "mag")
        if gun.heat is not None:
            parts = [f"{mark} {i + 1}: {gun.key}{lv}  heat {gun.heat.heat:.2f}/{s['heat_shots']} shots"]
            if gun.heat.locked(now):
                parts.append(f"OVERHEAT {gun.heat.locked_until - now:.2f} s")
        elif mode == "charges":
            placed = len(tech_charge_mod.active_for(world, gun))
            parts = [f"{mark} {i + 1}: {gun.key}{lv}  {gun.reserve}/{s['reserve']} charges"
                     + (f" ({placed} out)" if placed else "")]
        elif mode == "none":
            bm = boomerang_mod.active_for(world, gun)
            parts = [f"{mark} {i + 1}: {gun.key}{lv}  infinite" + (f" ({bm.state})" if bm else " (in hand)")]
        else:
            parts = [f"{mark} {i + 1}: {gun.key}{lv}  {gun.mag}/{s['magazine']} + {gun.reserve}"]
        if gun.charge_start is not None:
            parts.append(f"charging {now - gun.charge_start:.2f} s")
        if gun.burst_left:
            parts.append(f"burst {gun.burst_left} left")
        if gun.reloading:
            parts.append(f"reload {gun.reload_end - now:.2f} s")
        parts.append(f"{s['damage']:g} dmg" + (f" + {s['damage'] * s['double']:g} (pair)" if s.get("double") else ""))
        parts.append(f"every {perks.fire_interval(p, s['fire_interval']):.3f} s"
                     + (f", reload {perks.reload_time(p, reload_time(gun.key)):g} s" if mode == "mag" else ""))
        fire_in = max(gun.next_fire, gun.catch_ready) - now
        parts.append(f"fire in {fire_in:.2f} s" if fire_in > 0 else "ready")
        rows.append("  ·  ".join(parts))
        line = unique_line(world, p, gun)
        if line:
            rows.append(f"    {line}")
    rows.extend(shot.describe() for shot in world.moving_shots)
    m = lo.melee
    mark = ">" if lo.held == MELEE else " "
    cd = m.next_swing - now
    ms = wstats(m)
    parts = [f"{mark} Q: {m.key}" + (f" U{m.level}" if m.level else ""), f"{ms['damage']:g} dmg, push {ms['knockback']:g}",
             f"cooldown {cd:.2f} s" if cd > 0 else "ready"]
    if m.can_stab():
        left = m.next_stab - now
        parts.append(f"stab {left:.1f} s" if left > 0 else "stab ready")
    if ms.get("speed_bonus") and lo.held == MELEE:
        parts.append(f"light feet +{ms['speed_bonus'][0]:g} / +{ms['speed_bonus'][1]:g}")
    if m.battery is not None:
        parts.append(f"battery {m.battery} kJ" + (" (hilt)" if m.hilt() else ""))
    if m.swing_at is not None:
        parts.append(f"lands in {m.swing_at - now:.2f} s")
    rows.append("  ·  ".join(parts))
    mline = uniques.melee_line(m, ms, now, held=lo.held == MELEE)
    if mline:
        rows.append(f"    {mline}")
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
        top = balance.WEAPON_SLOTS + 1
        return None if 1 <= v <= top else f"must be 1 to {top}"

    def level_of(text) -> int:
        return 0 if text is None else int(text[1:])

    def weapon(ctx, key, level=None, slot=None):
        world, p = player_of(ctx)
        if p.dead:
            raise CommandError("The player is dead: restart first.")
        if slot is not None and slot > len(p.weapons.slots):
            raise CommandError(f"You only have {len(p.weapons.slots)} gun slot(s).")
        lv = level_of(level)
        got = give_gun(world, p, key, None if slot is None else slot - 1, lv)
        s = upgrades.level_stats(key, lv)
        up = f" U{lv}" if lv else ""
        if laser.is_heat(s):
            return f"{key}{up} in slot {got + 1}, in your hands: no ammo, {s['heat_shots']} shots per heat bar."
        if s.get("ammo") == "charges":
            return f"{key}{up} in slot {got + 1}, in your hands: {s['damage']:g} dmg, {s['reserve']} charges."
        if s.get("ammo") == "none":
            return f"{key}{up} in slot {got + 1}, in your hands: {s['damage']:g} dmg, infinite (throw & recall)."
        return f"{key}{up} in slot {got + 1}, in your hands: {s['damage']:g} dmg, {s['magazine']} + {s['reserve']} ammo."

    def weapons(ctx):
        world, p = player_of(ctx)
        return describe(world, p)

    def melee(ctx, key, level=None):
        world, p = player_of(ctx)
        lv = level_of(level)
        set_melee(world, p, key, lv)
        s = upgrades.level_stats(key, lv)
        return f"Melee slot: {key}" + (f" U{lv}" if lv else "") + f" ({s['damage']:g} dmg, push {s['knockback']:g})."

    def up(ctx, level=None):
        """The weapon in your hands one upgrade level up (or to a level / max), free, through set_level."""
        world, p = player_of(ctx)
        lo = p.weapons
        w = lo.held_weapon()
        if w is None:
            raise CommandError("Nothing in your hands.")
        top = upgrades.max_level(w.key)
        if level is None:
            if w.level >= top:
                return f"{w.key} is already U{w.level} (the top): 'up 0' takes it back to the base gun."
            target = w.level + 1
        elif level == "max":
            target = top
        else:
            target = level_of(level)
            if target > top:
                raise CommandError(f"{w.key} has levels 0..{top}.")
        set_level(world, p, lo.held, target, "up command")
        return f"{w.key} U{target} (refilled)" + (" = the top." if target == top else "; 'up' again for the next.")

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
        if gun.heat is not None:
            raise CommandError(f"The {gun.key} has no ammo (heat): use 'heat <shots>' or 'heat overheat'.")
        s = wstats(gun)
        mode = s.get("ammo", "mag")
        if mode == "none":
            raise CommandError(f"The {gun.key} has no ammo.")
        if mode == "charges":
            gun.reserve = 0 if what == "empty" else (int(what) if reserve is None else reserve)
            _emit(world, f"{gun.key} charges set: {gun.reserve}/{s['reserve']} (ammo command)", what="ammo",
                  weapon=gun.key)
            return f"{gun.key}: {gun.reserve}/{s['reserve']} charges."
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
            if n > len(p.weapons.slots):
                raise CommandError(f"You only have {len(p.weapons.slots)} gun slot(s).")
            done = select(world, p, n - 1)
        return f"In your hands: {p.weapons.held_key()}" + ("" if done else " (nothing changed)") + "."

    def click(ctx, button="left"):
        world, p = player_of(ctx)
        if button == "right":
            press_alt(world, p)
            return f"Right click ({p.weapons.held_key()})."
        press_fire(world, p)
        return f"Fire pressed ({p.weapons.held_key()})."

    def trigger(ctx, state):
        world, p = player_of(ctx)
        if state == "on" and p.weapons.held_key() == "pulse_cannon":
            press_fire(world, p)
        p.weapons.forced_trigger = None if state == "off" else state
        if state == "spam":
            return "Trigger spam: a fresh press every step (semi-auto and melee too) until 'trigger off'."
        return "Trigger held until 'trigger off'." if state == "on" else "Trigger released: the mouse fires again."

    def heat_ok(v):
        if v == "overheat":
            return None
        try:
            return None if float(v) >= 0 else "must be overheat or a number of shots >= 0"
        except ValueError:
            return "must be overheat or a number of shots"

    def heat(ctx, value=None):
        world, p = player_of(ctx)
        heat_guns = [g for _i, g in p.weapons.guns() if g.heat is not None]
        if not heat_guns:
            raise CommandError("No heat gun owned: 'weapon laser' first.")
        held = p.weapons.held_weapon()
        gun = held if held in heat_guns else heat_guns[0]
        s = wstats(gun)
        now = world.time
        if value is not None:
            shots = s["heat_shots"] if value == "overheat" else float(value)
            over = laser.set_heat(gun.heat, s, shots, now)
            _emit(world, f"{gun.key} heat set to {gun.heat.heat:g}/{s['heat_shots']} (heat command)", what="heat",
                  weapon=gun.key)
            if over:
                _emit(world, f"{gun.key} OVERHEAT: locked {s['overheat_lock']:g} s", what="overheat", weapon=gun.key,
                      lock=s["overheat_lock"])
        h = gun.heat
        state = f"OVERHEAT, {h.locked_until - now:.2f} s left" if h.locked(now) else "ok"
        return (f"{gun.key}: heat {h.heat:.2f}/{s['heat_shots']} shots ({state}); cools {s['cool_rate'] * 100:g}% of "
                f"the bar / s after {s['cool_delay']:g} s; {h.overheats} overheat(s).")

    def battery(ctx, kj=None):
        world, p = player_of(ctx)
        m = p.weapons.melee
        top = wstats(m).get("battery")
        if top is None:
            raise CommandError(f"The {m.key} has no battery: 'melee saber' first.")
        if kj is not None:
            m.battery = min(kj, top)
            _emit(world, f"{m.key} battery set to {m.battery} kJ (battery command)", what="battery", weapon=m.key)
        return f"{m.key}: {m.battery}/{top} kJ" + (" (empty: hilt bash)." if m.hilt() else ".")

    def select_ok(v):
        if v in ("q", "next", "prev"):
            return None
        return None if v.isdigit() and int(v) >= 1 else "must be a slot number, q, next or prev"

    levels = [f"u{i}" for i in range(upgrades.MAX_LEVEL + 1)]
    reg.add("weapon", weapon, args=[Arg("key", CHOICE, choices=lambda ctx: gun_keys(), what="gun"),
                                    Arg("level", CHOICE, optional=True, choices=levels, help="upgrade level u0-u3")],
            options=[Arg("slot", INT, check=slot_ok, help=f"1-{balance.WEAPON_SLOTS} (default: an empty slot, "
                                                          "else the one in your hands)")],
            help="give a fresh gun (full ammo, optional upgrade level) and hold it", example="weapon pistol u3 slot=2")
    reg.add("weapons", weapons, help="every owned weapon: ammo, reload, fire and cooldown timers")
    reg.add("up", up, args=[Arg("level", CHOICE, optional=True, choices=levels + ["max"],
                                help="u0-u3 or max (default: one level up)")],
            help="upgrade the weapon in your hands one level, free (the Upgrade Machine's refill too)",
            example="up")
    reg.add("melee", melee, args=[Arg("key", CHOICE, choices=lambda ctx: melee_keys(), what="melee weapon"),
                                  Arg("level", CHOICE, optional=True, choices=levels, help="upgrade level u0-u3")],
            help="set the melee weapon (optional upgrade level)", example="melee knife u3")
    reg.add("ammo", ammo, args=[Arg("what", STR, check=ammo_ok, help="full (every gun), empty or n (the gun in "
                                                                       "your hands' magazine)")],
            options=[Arg("reserve", INT, check=lambda v: None if v >= 0 else "must be >= 0", help="reserve ammo")],
            help="set ammo", example="ammo 3 reserve=0")
    reg.add("infammo", infammo, args=[Arg("state", ONOFF, optional=True)], help="shots use no ammo")
    reg.add("reload", reload, help="R: reload the gun in your hands")
    reg.add("heat", heat, args=[Arg("value", STR, optional=True, check=heat_ok,
                                    help="shots of heat (0..heat_shots) or overheat")],
            help="Laser heat: show it, set it in shots, or overheat now", example="heat 6")
    reg.add("battery", battery, args=[Arg("kj", INT, optional=True, check=lambda v: None if v >= 0 else "must be >= 0",
                                          help="kJ (1 per swing)")],
            help="Saber battery: show it or set it (0 = hilt bash)", example="battery 1")
    reg.add("select", select_, args=[Arg("which", STR, check=select_ok, help="1 / 2 / 3, q (melee), next / prev "
                                                                             "(mouse wheel)")],
            help="switch weapons like the keys do", example="select q")
    reg.add("click", click, args=[Arg("button", CHOICE, optional=True, default="left", choices=["left", "right"])],
            help="test tool: one left click (fire / swing) or right click (Knife U3 stab, Ray Gun U2/U3 rear shot)",
            example="click right")
    reg.add("trigger", trigger, args=[Arg("state", CHOICE, choices=["on", "off", "spam"])],
            help="test tool: hold the fire button (spam = press every step)", example="trigger on")


def held_angle_offset(p, now: float) -> float:
    """Degrees the rig turns the melee weapon during a swing (sweep across the arc). 0 otherwise."""
    m = p.weapons.melee
    t = now - m.swing_start
    if p.weapons.held != MELEE or not 0 <= t < balance.SWING_ANIM_TIME:
        return 0.0
    arc = wstats(m)["arc"]
    return arc / 2 - arc * (t / balance.SWING_ANIM_TIME)


def stab_thrust(p, now: float) -> float:
    """0..1..0 forward thrust of the knife during a stab (rig look), 0 otherwise."""
    m = p.weapons.melee
    t = now - m.stab_start
    if p.weapons.held != MELEE or not 0 <= t < balance.SWING_ANIM_TIME:
        return 0.0
    k = t / balance.SWING_ANIM_TIME
    return 1.0 - abs(2.0 * k - 1.0)


def _reset_stab(world) -> str | None:
    """`cooldowns reset` (doc 13 §13.10): the Knife U3 stab is ready again."""
    p = world.player
    if p is None or getattr(p, "weapons", None) is None or p.weapons.melee.next_stab <= world.time:
        return None
    p.weapons.melee.next_stab = world.time
    return "knife stab"


perks.COOLDOWN_HOOKS.append(_reset_stab)
