"""Perks (doc 09 §1-§3, §5; doc 10 §1; doc 12 B5, B7, C3; doc 12b §3). Pure module: no pygame.

Slice 20: the 8 simple perks. The other 5 (+1 Weapon Slot, Energy Shield, Heaven's TP, Sacrifice of Arms, Bob the
Builder?) are not built yet: their stations show "Coming soon" and don't sell (plan §2.6).

Rules:
- 13 perk stations (map objects `perk_station`, prop `perk` = the perk key), one fixed perk each. They need power.
- One-time purchases: an owned perk shows "Owned" and can't be bought again.
- PERK_SLOTS slots. Buying with every slot full opens the replace screen (the station's side panel, view "replace"):
  choose the perk to give up; the payment, the removal and the new perk happen together. The replaced perk's effect
  ends at once (More HP: HP drops to the new maximum).
- +1 Perk Slot gives a slot and takes one (net zero). It can always be bought, even with every slot full (no replace
  screen), and it never shows on the replace screen: once bought it stays (doc 09 §3.7, plan §9 #1).
- The player's perks are `p.perks` in the order they were bought (the HUD shows them in that order).

Effects (the systems ask these plain functions, so commands and scenarios get the same numbers):
    fire_interval(p, base)   Quick Fire: base / QUICK_FIRE_RATE (bursts: burst to burst only; reloads, melee no)
    speed_bonuses(p)         Speed: (+SPEED_PERK_WALK, +SPEED_PERK_SPRINT), added like every bonus (doc 05 §2)
    hp_bonus(p)              More HP: +MORE_HP_BONUS max HP; buying it fills the new hearts
    on_kill(world, c, hit)   Golden Bullets: a shuffle bag of GOLDEN_BAG_SIZE kills holds GOLDEN_LUCKY_PER_BAG lucky
                             ones (`perks` stream); a lucky kill pays GOLDEN_BONUS x coin_mult on top. Every kill by
                             the player counts (any weapon, explosions, later bleed / burn); enemy blasts and dev kills
                             don't. The bag carries over between rounds; buying the perk starts a fresh bag.
    on_hit(world, c, hit)    Slow Bullets: every player hit that lands (not absorbed by a shield, not a damage-over-time
                             tick) slows the creature SLOW_BULLETS_AMOUNT for SLOW_BULLETS_TIME, restarted by each hit;
                             the strongest slow counts (systems/status.py). Bosses are immune.
    reload_time(p, base)     Fast Hands: base x FAST_HANDS_RELOAD_MULT
    switch_time(p)           Fast Hands: FAST_HANDS_SWITCH_TIME instead of WEAPON_SWITCH_TIME
    repair_windup / repair_interval / repair_coins (p)   Barricadman
    slots(p)                 +1 Perk Slot: PERK_SLOTS + 1

Plain functions: grant, remove, buy, station_state, prompt_for, panel_choices, panel_confirm. Commands: `perks`,
`perk <key> [replace=<key>]`, `perk remove <key|all>`, `perk buy`, `perk select <n>`, `perk close`, `golden`,
`golden next`, `cooldowns reset`.
"""

from __future__ import annotations

import math

import balance

# All 13 perks built (slice 20: 8 simple, slice 35: 4 hard, slice 36: Bob the Builder?).
BUILT = ("quick_fire", "speed", "more_hp", "weapon_slot", "golden_bullets", "slow_bullets", "perk_slot",
         "energy_shield", "heavens_tp", "fast_hands", "sacrifice_of_arms", "barricadman", "bob_the_builder")
NEVER_REPLACED = ("perk_slot",)          # doc 09 §3.7: it adds the slot it takes, so it can't be given up
SLOW_SOURCE = "slow_bullets"             # the creature slow's source name (systems/status.py)

# `cooldowns reset` (doc 13 §13.10): every perk / machine cooldown registers a reset here (shield recharge and
# Bob in slices 35-36, the Knife stab in 21, Dragon's Wrath in 23: systems/machines.py). Each hook: fn(world) -> str | None.
COOLDOWN_HOOKS: list = []


def built(key: str) -> bool:
    return key in BUILT


def price(key: str) -> int:
    """Real price in coins: PERK_PRICES x PERK_PRICE_UNIT (whole coins)."""
    return int(round(balance.PERK_PRICE_UNIT * balance.PERK_PRICES[key]))


# ---- what the player owns ------------------------------------------------------------------------
def owned(p) -> list[str]:
    return getattr(p, "perks", None) or []


def has(p, key: str) -> bool:
    return p is not None and key in owned(p)


def slots(p) -> int:
    """Perk slots: PERK_SLOTS, +1 with +1 Perk Slot (which takes one itself: net zero)."""
    return balance.PERK_SLOTS + (1 if has(p, "perk_slot") else 0)


def free_slots(p) -> int:
    return max(0, slots(p) - len(owned(p)))


def replaceable(p) -> list[str]:
    """The perks the replace screen offers, in bought order (never +1 Perk Slot)."""
    return [k for k in owned(p) if k not in NEVER_REPLACED]


def needs_replace(p, key: str) -> bool:
    """Buying `key` now needs the replace screen (every slot full; +1 Perk Slot never does)."""
    return key not in NEVER_REPLACED and free_slots(p) <= 0


# ---- effects -------------------------------------------------------------------------------------
def fire_interval(p, base: float) -> float:
    """Quick Fire: every gun's fire_interval / QUICK_FIRE_RATE (exactly 20% more shots per second)."""
    return base / balance.QUICK_FIRE_RATE if has(p, "quick_fire") else base


def reload_time(p, base: float) -> float:
    return base * balance.FAST_HANDS_RELOAD_MULT if has(p, "fast_hands") else base


def switch_time(p) -> float:
    return balance.FAST_HANDS_SWITCH_TIME if has(p, "fast_hands") else balance.WEAPON_SWITCH_TIME


def speed_bonuses(p) -> list[tuple[str, float, float]]:
    """(source, walk, sprint) additions to the speed multipliers (doc 05 §2: bonuses add up, then the caps)."""
    out = []
    if has(p, "speed"):
        out.append(("speed perk", balance.SPEED_PERK_WALK, balance.SPEED_PERK_SPRINT))
    return out


def hp_bonus(p) -> float:
    return float(balance.MORE_HP_BONUS) if has(p, "more_hp") else 0.0


def repair_windup(p) -> float:
    return balance.BARRICADMAN_WINDUP if has(p, "barricadman") else balance.BARRICADE_REPAIR_WINDUP


def repair_interval(p) -> float:
    return balance.BARRICADMAN_INTERVAL if has(p, "barricadman") else balance.BARRICADE_REPAIR_INTERVAL


def repair_coins(p) -> float:
    base = balance.BARRICADE_REPAIR_COINS
    return base * balance.BARRICADMAN_COIN_MULT if has(p, "barricadman") else base


def weapon_slots(p, extra_add: str | None = None, extra_remove: str | None = None) -> int:
    """Gun slot count: WEAPON_SLOTS + 1 with +1 Weapon Slot - SACRIFICE_SLOTS_REMOVED with Sacrifice of Arms (min 1).
    Optional `extra_add` / `extra_remove` preview the slot count after a pending perk purchase/replacement."""
    have = set(owned(p))
    if extra_remove:
        have.discard(extra_remove)
    if extra_add:
        have.add(extra_add)
    n = balance.WEAPON_SLOTS
    if "weapon_slot" in have:
        n += 1
    if "sacrifice_of_arms" in have:
        n -= balance.SACRIFICE_SLOTS_REMOVED
    return max(1, n)


def damage_mult(p) -> float:
    """Sacrifice of Arms (doc 09 §3.11): all player damage to creatures x SACRIFICE_DAMAGE_MULT (1.5)."""
    return float(balance.SACRIFICE_DAMAGE_MULT) if has(p, "sacrifice_of_arms") else 1.0


# ---- Energy Shield perk (doc 09 §3.8, slice 35) ----------------------------------------------------
def shield_up(p, now: float) -> bool:
    """True when the player owns Energy Shield and the bubble is charged & ready to absorb the next hit."""
    return has(p, "energy_shield") and now >= getattr(p, "shield_ready_at", math.inf) - balance.TIME_EPSILON


def shield_recharge_left(p, now: float) -> float:
    """Seconds until Energy Shield comes back (0 when ready or not owned)."""
    if not has(p, "energy_shield"):
        return 0.0
    return max(0.0, getattr(p, "shield_ready_at", 0.0) - now)


def shield_recharge_progress(p, now: float) -> float | None:
    """0..1 recharge fraction for the HUD ring while recharging; None when ready or not owned."""
    if not has(p, "energy_shield"):
        return None
    left = shield_recharge_left(p, now)
    if left <= balance.TIME_EPSILON:
        return None
    dur = max(1e-6, balance.PLAYER_SHIELD_RECHARGE)
    return max(0.0, min(1.0, 1.0 - left / dur))


def break_shield(world, p, source: str, raw: float = 0.0, kind: str = "hit") -> None:
    """Break the player's Energy Shield: 0 damage, no knockback, no regen reset, normal 0.2 s invulnerability,
    and starts the PLAYER_SHIELD_RECHARGE (20 s) timer."""
    now = world.time
    p.shield_broken_at = now
    p.shield_ready_at = now + balance.PLAYER_SHIELD_RECHARGE
    p.shield_was_up = False
    p.shield_blocks += 1
    p.invuln_until = max(p.invuln_until, now + balance.INVULN_TIME)
    world.emit("perk", f"Energy Shield absorbed {source} ({raw:g} raw, {kind}) · recharges in "
                       f"{balance.PLAYER_SHIELD_RECHARGE:g} s",
               what="shield_break", source=source, hit_kind=kind, raw=raw, x=p.x, y=p.y)


def absorb_player_hit(world, p, hit) -> bool:
    """Called in player._apply before damage / regen reset / knockback / poison / slow. Returns True if absorbed."""
    if not shield_up(p, world.time):
        return False
    break_shield(world, p, hit.source, hit.raw, hit.kind)
    world.emit("hurt", f"{hit.source} -> player: Energy Shield absorbed {hit.raw:g} raw (0 dmg, no regen reset)",
               source=hit.source, blocked=True, shield=True)
    return True


def absorb_pounce(world, p, hound) -> bool:
    """Called in Hound._resolve_attack (doc 09 §3.8): Energy Shield blocks a Hound pounce, no damage, bounces the
    hound away like a knife detach (the hound's caller sets its re-latch cooldown)."""
    if p is None or p.dead or not shield_up(p, world.time):
        return False
    from mortui.systems import combat
    break_shield(world, p, hound.name, hound.stats["damage"], "pounce")
    dx, dy = hound.x - p.x, hound.y - p.y
    dist = math.hypot(dx, dy)
    direction = (dx / dist, dy / dist) if dist > 1e-9 else (math.cos(p.facing), math.sin(p.facing))
    hound.push(direction, combat.knockback_speed(balance.SHIELD_HOUND_BOUNCE, hound.kb_resist))
    world.emit("hurt", f"{hound.name} pounce -> player: Energy Shield bounced it off",
               source=hound.name, blocked=True, shield=True)
    return True


def bob_ready(p, now: float) -> bool:
    """True when the player owns Bob the Builder? and the 45 s cooldown is ready."""
    return has(p, "bob_the_builder") and now >= getattr(p, "bob_ready_at", math.inf) - balance.TIME_EPSILON


def bob_cooldown_left(p, now: float) -> float:
    """Seconds until Bob the Builder? can build again (0 when ready or not owned)."""
    if not has(p, "bob_the_builder"):
        return 0.0
    return max(0.0, getattr(p, "bob_ready_at", 0.0) - now)


def bob_cooldown_progress(p, now: float) -> float | None:
    """0..1 cooldown progress for the HUD pale ring while cooling down; None when ready or not owned."""
    if not has(p, "bob_the_builder"):
        return None
    left = bob_cooldown_left(p, now)
    if left <= balance.TIME_EPSILON:
        return None
    dur = max(1e-6, balance.BOB_COOLDOWN)
    return max(0.0, min(1.0, 1.0 - left / dur))


def update(world, p) -> None:
    """Once per game step: detect when Energy Shield or Bob cooldown finishes so sound & HUD pulse fire once."""
    if p is None or p.dead:
        return
    up = shield_up(p, world.time)
    if up and not p.shield_was_up and has(p, "energy_shield"):
        p.shield_was_up = True
        p.shield_recharged_at = world.time
        world.emit("perk", "Energy Shield recharged", what="shield_ready", x=p.x, y=p.y)
    elif not up:
        p.shield_was_up = False
    ready = bob_ready(p, world.time)
    if ready and not p.bob_was_ready and has(p, "bob_the_builder"):
        p.bob_was_ready = True
        p.bob_recharged_at = world.time
        world.emit("perk", "Bob the Builder? ready", what="bob_ready", x=p.x, y=p.y)
    elif not ready:
        p.bob_was_ready = False


# ---- Heaven's TP (doc 09 §3.9, slice 35) -----------------------------------------------------------
def use_heavens_tp(world, p, source: str = "T") -> bool:
    """Press T: instant teleport to the Music Room start point, 1 s invulnerability, latched Hounds fall off,
    consumes the perk and frees its slot. Refused during the Round 10 boss fight without consuming it."""
    if p is None or p.dead or not has(p, "heavens_tp"):
        return False
    from mortui.systems import barricades, boss, interact, player as player_sys, sidepanel
    if boss.heaven_closed(world):
        interact.refuse(world, "heaven_closed")
        return False
    ox, oy = p.x, p.y
    for hound in list(world.latched_hounds.values()):
        hound.detach(world)
    barricades.stop_repair(world, "Heaven's TP")
    if world.panel.open:
        sidepanel.close(world, "Heaven's TP")
    start = world.map.player_start()
    sx, sy = start.center if start is not None else (world.map.width / 2, world.map.height / 2)
    player_sys.teleport(world, p, sx, sy)
    now = world.time
    p.invuln_until = max(p.invuln_until, now + balance.HEAVENS_TP_INVULN)
    p.heavens_invuln_until = now + balance.HEAVENS_TP_INVULN
    remove(world, p, "heavens_tp", source=f"used ({source})")
    world.emit("perk", f"Heaven's TP ({source}): {ox:.1f},{oy:.1f} -> {p.x:.1f},{p.y:.1f} "
                       f"({balance.HEAVENS_TP_INVULN:g} s invulnerable)",
               what="heavens_tp", source=source, x0=ox, y0=oy, x1=p.x, y1=p.y)
    return True


# ---- weapon-slot loss & Sacrifice of Arms helpers (doc 09 §1, §3.4, §3.11) ------------------------
def format_gun_label(gun) -> str:
    """'Ray Gun (U2)' or 'Pistol' when U0 (doc 09 §1 warning text)."""
    from mortui.data import texts
    name = texts.WEAPON_NAMES.get(gun.key, gun.key)
    return f"{name} (U{gun.level})" if gun.level else name


def replace_warning(p, new_key: str, give_up: str) -> str | None:
    """Warning on the perk replace screen when giving up `give_up` would drop the gun in the highest slot
    (doc 09 §1: 'You'll lose your Ray Gun (U2).'). None for Sacrifice of Arms (it has its own gun-choice screen)."""
    if p is None or getattr(p, "weapons", None) is None or new_key == "sacrifice_of_arms":
        return None
    if give_up != "weapon_slot":
        return None
    target = weapon_slots(p, extra_add=new_key, extra_remove=give_up)
    lo = p.weapons
    if target >= len(lo.slots):
        return None
    lost = [g for g in lo.slots[target:] if g is not None]
    if not lost:
        return None
    from mortui.data import texts
    return texts.PERK_LOSE_GUN_WARN.format(weapon=format_gun_label(lost[-1]))


def sacrifice_mode(p, replace: str | None = None) -> str | None:
    """When buying Sacrifice of Arms (possibly replacing `replace`):
    - None: guns fit in the new slot count (no gun lost; buy immediately).
    - 'drop': player chooses 1 gun to give up (2 -> 1 with 2 guns, or 3 -> 2 with 3 guns, or 3 -> 1 with 2 guns).
    - 'keep': 3 -> 1 with 3 guns (replacing +1 Weapon Slot): player chooses the 1 gun to keep (doc 09 §3.11)."""
    if p is None or getattr(p, "weapons", None) is None:
        return None
    target = weapon_slots(p, extra_add="sacrifice_of_arms", extra_remove=replace)
    n_guns = len(p.weapons.guns())
    if n_guns <= target:
        return None
    if n_guns - target >= 2 and target == 1:
        return "keep"
    return "drop"


# ---- Golden Bullets: the shuffle bag ---------------------------------------------------------------
class GoldenBag:
    """GOLDEN_BAG_SIZE kills, GOLDEN_LUCKY_PER_BAG of them lucky. `draw(size, k)` gives the lucky positions (the
    `perks` stream in a match). Pure: pytest drives it with any draw function."""

    def __init__(self):
        self.bag: list[bool] = []                # what the next kills are (front = the next one)
        self.bags = 0                            # bags started
        self.kills = 0                           # kills counted (while the perk is owned)
        self.lucky = 0                           # lucky kills
        self.paid = 0.0                          # coins paid by lucky kills
        self.force_next = False                  # `golden next`: the next kill is lucky

    def reset(self) -> None:
        """A fresh bag (buying the perk)."""
        self.bag = []

    def refill(self, draw) -> None:
        n, k = balance.GOLDEN_BAG_SIZE, balance.GOLDEN_LUCKY_PER_BAG
        lucky = set(draw(n, k))
        self.bag = [i in lucky for i in range(n)]
        self.bags += 1

    def next_kill(self, draw) -> tuple[bool, bool]:
        """One kill: (lucky, forced). A forced kill takes the bag's next lucky spot (so the bag stays fair); with no
        lucky spot left in this bag it is an extra one (test tool)."""
        if not self.bag:
            self.refill(draw)
        forced = self.force_next
        self.force_next = False
        if forced and not self.bag[0] and True in self.bag:
            i = self.bag.index(True)
            self.bag[0], self.bag[i] = True, False
        lucky = self.bag.pop(0) or forced
        self.kills += 1
        if lucky:
            self.lucky += 1
        return lucky, forced

    def position(self) -> str:
        """Panel text: kill n of the bag, lucky one still to come or used."""
        n = balance.GOLDEN_BAG_SIZE
        if not self.bag:
            return f"new bag next (bag {self.bags + 1})"
        done = n - len(self.bag)
        left = "lucky still to come" if True in self.bag else "lucky used"
        return f"bag {self.bags}: {done}/{n} kills · {left}"


def golden_bonus(coin_mult: float) -> float:
    return balance.GOLDEN_BONUS * coin_mult


class PerkState:
    """The match's perk state that isn't the player's own list: the Golden Bullets bag, bought / lost counts."""

    def __init__(self):
        self.golden = GoldenBag()
        self.bought = 0

    def debug_info(self) -> dict:
        g = self.golden
        return {"golden": g.position(), "golden kills": f"{g.kills} counted, {g.lucky} lucky, +{g.paid:g} coins"}


def _draw_bag(world):
    return lambda n, k: world.rng.sample("perks", "golden_bag", list(range(n)), k)


def on_kill(world, creature, hit) -> float:
    """A creature killed by the player (combat.hit_creature): the Golden Bullets bag. Returns the bonus paid."""
    p = world.player
    if not has(p, "golden_bullets") or not getattr(hit, "pays", True):
        return 0.0
    from mortui.systems import economy
    lucky, forced = world.perks.golden.next_kill(_draw_bag(world))
    if not lucky:
        return 0.0
    bonus = golden_bonus(creature.coin_mult)
    world.perks.golden.paid += bonus
    world.emit("perk", f"Golden Bullets: lucky kill {creature.name} +{bonus:g} coins"
                       + (" (forced: golden next)" if forced else ""),
               what="golden", target=creature.id, bonus=bonus, x=creature.x, y=creature.y, forced=forced)
    economy.add(world, bonus, "golden", f"Golden Bullets {creature.name}")
    return bonus


def on_hit(world, creature, hit) -> bool:
    """A player hit that landed on a living creature: Slow Bullets. Returns True if it slowed it."""
    p = world.player
    if not has(p, "slow_bullets") or not getattr(hit, "pays", True) or getattr(hit, "dot", False):
        return False
    if creature.dead or getattr(creature, "boss", False):
        return False
    from mortui.systems import status
    was = status.slow_of(creature, world.time)[1] == SLOW_SOURCE
    status.set_slow(creature, SLOW_SOURCE, balance.SLOW_BULLETS_AMOUNT, world.time + balance.SLOW_BULLETS_TIME)
    if not was:
        world.emit("status", f"{creature.name} slowed {balance.SLOW_BULLETS_AMOUNT * 100:.0f}% for "
                             f"{balance.SLOW_BULLETS_TIME:g} s (Slow Bullets, {hit.source})",
                   what="creature_slow", target=creature.id, x=creature.x, y=creature.y)
    return True


# ---- stations ------------------------------------------------------------------------------------
def stations(state) -> dict[int, object]:
    """Perk station objects by id (built once per match)."""
    return {o.id: o for o in sorted(state.data.objects, key=lambda o: o.id) if o.type == "perk_station"}


def station_perk(world, sid: int) -> str:
    obj = world.perk_stations.get(sid)
    return obj.props.get("perk", "") if obj is not None else ""


def station_of(world, key: str) -> int | None:
    for sid, obj in world.perk_stations.items():
        if obj.props.get("perk") == key:
            return sid
    return None


def distance(obj, x: float, y: float) -> float:
    rx, ry, w, h = obj.rect
    return math.hypot(max(rx - x, 0.0, x - (rx + w)), max(ry - y, 0.0, y - (ry + h)))


def station_state(world, p, sid: int) -> str:
    """What the station shows: "soon" (not built), "no_power", "owned", "poor" (red price) or "buy"."""
    key = station_perk(world, sid)
    if not built(key):
        return "soon"
    if not world.power.on:
        return "no_power"
    if has(p, key):
        return "owned"
    from mortui.systems import economy
    return "buy" if economy.can_afford(world, price(key)) else "poor"


# ---- gaining / losing ------------------------------------------------------------------------------
def grant(world, p, key: str, source: str = "dev", drop_slot: int | None = None,
          keep_slot: int | None = None) -> None:
    """Add a perk now (buying, `perk <key>`). Its effect starts at once."""
    if key in owned(p):
        return
    p.perks.append(key)
    if key == "more_hp":                        # buying it fills the new hearts (doc 09 §3.3)
        p.hp = min(p.max_hp, p.hp + balance.MORE_HP_BONUS)
    elif key == "golden_bullets":
        world.perks.golden.reset()              # a fresh bag
    elif key == "energy_shield":
        p.shield_ready_at = world.time          # starts full on purchase (doc 09 §3.8)
        p.shield_recharged_at = world.time
        p.shield_was_up = True
    elif key == "bob_the_builder":
        p.bob_ready_at = world.time             # starts ready on purchase (doc 09 §3.13)
        p.bob_recharged_at = world.time
        p.bob_was_ready = True
    elif key in ("weapon_slot", "sacrifice_of_arms") and getattr(p, "weapons", None) is not None:
        from mortui.weapons import base as wb
        wb.sync_slots(world, p, weapon_slots(p), drop_slot=drop_slot, keep_slot=keep_slot,
                      compact=(key == "sacrifice_of_arms" and drop_slot is None and keep_slot is None))
    p.drink = (key, world.time)                 # the tonic drink (look only, doc 12 B7)
    world.emit("perk", f"perk {key} gained ({source}) · {len(owned(p))}/{slots(p)} slots: {', '.join(owned(p))}",
               what="gain", perk=key, source=source, x=p.x, y=p.y)


def remove(world, p, key: str, source: str = "dev", sync_weapons: bool = True) -> bool:
    """Take a perk away (replaced, `perk remove`). Its effect ends at once."""
    if key not in owned(p):
        return False
    p.perks.remove(key)
    if p.hp > p.max_hp:                         # More HP lost: down to the new maximum (doc 01 §3)
        p.hp = p.max_hp
    if key == "energy_shield":
        p.shield_ready_at = math.inf
        p.shield_was_up = False
    if key == "bob_the_builder":
        p.bob_ready_at = math.inf
        p.bob_was_ready = False
        if getattr(world, "bob", None) is not None and world.bob.wall is not None:
            from mortui.systems import bob
            bob.crumble(world, reason="perk lost")
    if sync_weapons and key in ("weapon_slot", "sacrifice_of_arms") and getattr(p, "weapons", None) is not None:
        from mortui.weapons import base as wb
        wb.sync_slots(world, p, weapon_slots(p))
    world.emit("perk", f"perk {key} lost ({source}) · {len(owned(p))}/{slots(p)} slots", what="lose", perk=key,
               source=source)
    return True


def buy(world, p, sid: int, replace: str | None = None, gun_choice: int | None = None) -> bool:
    """E at a station (inside its side panel). Refusals: not built, no power, owned, not enough coins.
    With every slot full it opens the replace screen (`replace` = the perk given up there).
    For Sacrifice of Arms when owned guns exceed the new slot count, opens the gun-choice screen (`sacrifice` view,
    `gun_choice` = 0-based slot index to give up in 'drop' mode, or to keep in 3->1 'keep' mode). Returns True if bought."""
    from mortui.systems import economy, interact, sidepanel
    if p is None or p.dead:
        return False
    key = station_perk(world, sid)
    st = station_state(world, p, sid)
    if st == "soon":
        interact.refuse(world, "perk_soon", perk=key)
        return False
    if st == "no_power":
        interact.refuse(world, "needs_power")
        return False
    if st == "owned":
        interact.refuse(world, "perk_owned", perk=key)
        return False
    cost = price(key)
    if st == "poor":
        interact.refuse(world, "no_coins", price=cost)
        return False
    replacing = needs_replace(p, key)
    if replacing:
        if replace is None:
            sidepanel.set_view(world, "replace")
            world.emit("perk", f"{key}: every perk slot is full ({len(owned(p))}/{slots(p)}): choose one to give up",
                       what="replace_screen", perk=key)
            return False
        if replace not in replaceable(p):
            raise ValueError(f"{replace} can't be given up")
    sac_mode = sacrifice_mode(p, replace if replacing else None) if key == "sacrifice_of_arms" else None
    if sac_mode is not None:
        if gun_choice is None:
            world.panel.pending_replace = replace if replacing else None
            sidepanel.set_view(world, "sacrifice")
            world.emit("perk", f"Sacrifice of Arms: choose the gun to {'keep' if sac_mode == 'keep' else 'give up'}",
                       what="sacrifice_screen", mode=sac_mode)
            return False
        gun_slots = [i for i, _g in p.weapons.guns()]
        if gun_choice not in gun_slots:
            raise ValueError(f"no gun in slot {gun_choice + 1}")
    if not economy.spend(world, cost, f"perk {key} at #{sid}"):
        interact.refuse(world, "no_coins", price=cost)
        return False
    drop_slot = gun_choice if sac_mode == "drop" else None
    keep_slot = gun_choice if sac_mode == "keep" else None
    if replace is not None and replacing:
        # Defer slot sync when replacing +1 Weapon Slot with Sacrifice of Arms so the chosen gun is preserved cleanly.
        defer = (key == "sacrifice_of_arms" and replace == "weapon_slot")
        remove(world, p, replace, f"replaced by {key}", sync_weapons=not defer)
    grant(world, p, key, f"bought at #{sid}", drop_slot=drop_slot, keep_slot=keep_slot)
    if key == "sacrifice_of_arms":
        world.emit("perk", f"Sacrifice of Arms: damage x{balance.SACRIFICE_DAMAGE_MULT:g}, {weapon_slots(p)} slot(s)",
                   what="sacrifice", slots=weapon_slots(p))
    world.perks.bought += 1
    world.emit("buy", f"perk {key} for {cost} coins at #{sid}" + (f" (gives up {replace})" if replace else ""),
               what="perk", station=sid, perk=key, price=cost, replaced=replace)
    sidepanel.close(world, "bought")
    return True


# ---- the side panel's content (systems/sidepanel.py asks these) -----------------------------------------
def panel_choices(world, p) -> list:
    """What 1 / 2 / 3 / Q select: replace perks, Sacrifice guns, or the station's perk."""
    sp = world.panel
    if sp.view == "replace":
        return replaceable(p)
    if sp.view == "sacrifice":
        return [g.key for _i, g in p.weapons.guns()] if p is not None and p.weapons is not None else []
    return [station_perk(world, sp.station)]


def panel_confirm(world, p) -> bool:
    """E (key-down) / the Buy button inside the station panel."""
    sp = world.panel
    if sp.view == "replace":
        choices = replaceable(p)
        if not choices:
            return False
        give_up = choices[min(sp.selected, len(choices) - 1)]
        return buy(world, p, sp.station, replace=give_up)
    if sp.view == "sacrifice":
        guns = p.weapons.guns() if p is not None and p.weapons is not None else []
        if not guns:
            return False
        slot_idx = guns[min(sp.selected, len(guns) - 1)][0]
        return buy(world, p, sp.station, replace=sp.pending_replace, gun_choice=slot_idx)
    return buy(world, p, sp.station)


def prompt_for(world, p, sid: int) -> tuple[str, str, dict]:
    """The bottom-center prompt at a station (texts key, "prompt", args)."""
    key = station_perk(world, sid)
    st = station_state(world, p, sid)
    if st == "no_power":
        return "perk_no_power", "prompt", {}
    if st == "soon":
        return "perk_soon", "prompt", {"perk": key}
    if st == "owned":
        return "perk_owned", "prompt", {"perk": key}
    return "perk", "prompt", {"perk": key, "price": price(key)}


def describe(world, p) -> str:
    """The player panel's perks line."""
    own = owned(p)
    return f"{', '.join(own) or 'none'} · {len(own)}/{slots(p)} slots"


def effects_line(p) -> str:
    """The weapons panel's perk effects line."""
    parts = []
    if has(p, "sacrifice_of_arms"):
        parts.append(f"Sacrifice of Arms: all damage x{balance.SACRIFICE_DAMAGE_MULT:g}")
    if has(p, "weapon_slot"):
        parts.append(f"+1 Weapon Slot ({weapon_slots(p)} gun slots)")
    if has(p, "quick_fire"):
        parts.append(f"Quick Fire: intervals / {balance.QUICK_FIRE_RATE:g}")
    if has(p, "fast_hands"):
        parts.append(f"Fast Hands: reload x{balance.FAST_HANDS_RELOAD_MULT:g}, switch {switch_time(p):g} s")
    else:
        parts.append(f"switch {switch_time(p):g} s")
    if has(p, "slow_bullets"):
        parts.append(f"Slow Bullets: hits slow {balance.SLOW_BULLETS_AMOUNT * 100:.0f}% for "
                     f"{balance.SLOW_BULLETS_TIME:g} s")
    if has(p, "golden_bullets"):
        parts.append("Golden Bullets on")
    return "  ·  ".join(parts)


def shield_line(world, p) -> str:
    """The player panel's Energy Shield line ('' when not owned)."""
    if not has(p, "energy_shield"):
        return ""
    now = world.time
    if shield_up(p, now):
        return f"ready ({p.shield_blocks} absorbed)"
    return f"recharging {shield_recharge_left(p, now):.1f} / {balance.PLAYER_SHIELD_RECHARGE:g} s ({p.shield_blocks} absorbed)"


def bob_line(world, p) -> str:
    """The player / match panel's Bob the Builder? line ('' when not owned and no wall)."""
    w = getattr(getattr(world, "bob", None), "wall", None)
    if not has(p, "bob_the_builder") and w is None:
        return ""
    now = world.time
    cd = ("ready" if bob_ready(p, now)
          else f"cd {bob_cooldown_left(p, now):.1f} / {balance.BOB_COOLDOWN:g} s") if has(p, "bob_the_builder") else "not owned"
    if w is not None:
        return f"{cd} · wall {w.built_count()}t {w.planks_left()}/{w.full_planks()} planks ({w.time_left(now):.1f} s)"
    return f"{cd} ({getattr(p, 'bob_walls_built', 0)} built)"


def _reset_shield(world) -> str | None:
    """`cooldowns reset`: Energy Shield is full again."""
    p = world.player
    if p is None or not has(p, "energy_shield") or shield_up(p, world.time):
        return None
    p.shield_ready_at = world.time
    p.shield_recharged_at = world.time
    p.shield_was_up = True
    world.emit("perk", "Energy Shield recharged (cooldowns reset)", what="shield_ready", x=p.x, y=p.y)
    return "Energy Shield"


def _reset_bob(world) -> str | None:
    """`cooldowns reset`: Bob the Builder? cooldown is ready again."""
    p = world.player
    if p is None or not has(p, "bob_the_builder") or bob_ready(p, world.time):
        return None
    p.bob_ready_at = world.time
    p.bob_recharged_at = world.time
    p.bob_was_ready = True
    world.emit("perk", "Bob the Builder? ready (cooldowns reset)", what="bob_ready", x=p.x, y=p.y)
    return "Bob the Builder?"


COOLDOWN_HOOKS.append(_reset_shield)
COOLDOWN_HOOKS.append(_reset_bob)


def repair_line(p) -> str:
    return (f"wind-up {repair_windup(p):g} s, {repair_interval(p):g} s / plank, {repair_coins(p):g} coins"
            + (" (Barricadman)" if has(p, "barricadman") else ""))


# ---- commands (doc 13 §13.10) ----------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import INT, STR, Arg, CommandError

    def player_of(ctx):
        world = ctx.require_world()
        if world.player is None:
            raise CommandError("No player.")
        return world, world.player

    def perks_cmd(ctx):
        world, p = player_of(ctx)
        lines = [f"Perks: {describe(world, p)}"]
        for key in balance.PERK_ORDER:
            sid = station_of(world, key)
            state = station_state(world, p, sid) if sid is not None else "no station"
            lines.append(f"  {key:<18} {price(key):>5}  #{sid}  {state}" + ("  (owned)" if has(p, key) else ""))
        lines.append(f"Golden Bullets: {world.perks.golden.position()}")
        return lines

    def perk_add(ctx, key, replace=None, drop=None, keep=None):
        world, p = player_of(ctx)
        if not built(key):
            raise CommandError(f"{key} isn't built yet (its station says Coming soon).")
        if has(p, key):
            return f"{key} is already owned."
        if drop is not None and keep is not None:
            raise CommandError("Use either drop=<slot> or keep=<slot>, not both.")
        drop_slot = None if drop is None else drop - 1
        keep_slot = None if keep is None else keep - 1
        if replace is not None:
            if replace not in replaceable(p):
                raise CommandError(f"replace= must be one of your replaceable perks: {', '.join(replaceable(p)) or '-'}.")
            defer = (key == "sacrifice_of_arms" and replace == "weapon_slot")
            remove(world, p, replace, f"replaced by {key} (perk command)", sync_weapons=not defer)
        elif needs_replace(p, key):
            raise CommandError(f"Every perk slot is full ({describe(world, p)}): add replace=<key> or 'perk remove'.")
        try:
            grant(world, p, key, "perk command", drop_slot=drop_slot, keep_slot=keep_slot)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return f"{key} added: {describe(world, p)}."

    def perk_use(ctx, key):
        world, p = player_of(ctx)
        if key == "heavens_tp":
            if not has(p, "heavens_tp"):
                raise CommandError("You don't own Heaven's TP.")
            ok = use_heavens_tp(world, p, source="command")
            return "Teleported to the Music Room (Heaven's TP consumed)." if ok else "Heaven's TP refused (boss fight active)."
        if key == "bob_the_builder":
            if not has(p, "bob_the_builder"):
                raise CommandError("You don't own Bob the Builder?.")
            from mortui.systems import bob
            ok = bob.use(world, p, source="command")
            return "Bob wall built." if ok else "Bob wall not built (cooldown or no walkable space)."
        raise CommandError("Only 'heavens_tp' and 'bob_the_builder' are active perks.")

    def perk_expect(ctx, what):
        """Automation assertion: shield up|recharging, slots <n>, has <key>, lacks <key>, view <name>|closed."""
        world, p = player_of(ctx)
        words = what.lower().split()
        if len(words) != 2:
            raise CommandError("Expected: shield up|recharging · slots <n> · has <key> · lacks <key> · view <name>|closed.")
        kind, val = words
        if kind == "shield" and val in ("up", "recharging"):
            now = "up" if shield_up(p, world.time) else "recharging"
            ok = now == val
        elif kind == "slots" and val.isdigit():
            now = len(p.weapons.slots)
            ok = now == int(val)
        elif kind == "guns" and val.isdigit():
            now = len(p.weapons.guns())
            ok = now == int(val)
        elif kind == "has":
            now = "owned" if has(p, val) else "not owned"
            ok = has(p, val)
        elif kind == "lacks":
            now = "not owned" if not has(p, val) else "owned"
            ok = not has(p, val)
        elif kind == "view":
            now = world.panel.view if world.panel.open else "closed"
            ok = now == val
        else:
            raise CommandError("Expected: shield up|recharging · slots <n> · has <key> · lacks <key> · view <name>|closed.")
        if not ok:
            msg = f"perk expect {what}: FAILED (got {now})"
            world.emit("error", msg)
            raise CommandError(msg)
        return f"perk expect {what}: OK ({now})."

    def perk_remove(ctx, key):
        world, p = player_of(ctx)
        if key == "all":
            gone = list(owned(p))
            for k in gone:
                remove(world, p, k, "perk remove all")
            return f"Removed {', '.join(gone) or 'nothing'}."
        if not remove(world, p, key, "perk remove"):
            raise CommandError(f"{key} isn't owned ({describe(world, p)}).")
        return f"{key} removed: {describe(world, p)}."

    def perk_buy(ctx):
        world, p = player_of(ctx)
        if not world.panel.open:
            raise CommandError("No side panel open (E at a perk station opens it).")
        from mortui.systems import sidepanel
        ok = sidepanel.confirm(world, p)
        return f"Buy pressed: {'bought' if ok else 'not bought'} · {describe(world, p)} · panel " \
               f"{world.panel.view if world.panel.open else 'closed'}."

    def perk_select(ctx, n):
        world, p = player_of(ctx)
        from mortui.systems import sidepanel
        if not world.panel.open:
            raise CommandError("No side panel open.")
        got = sidepanel.select(world, p, n - 1)
        return f"Selected {n}: {got or 'nothing there'}."

    def perk_close(ctx):
        world, _p = player_of(ctx)
        from mortui.systems import sidepanel
        if not world.panel.open:
            return "No side panel open."
        sidepanel.close(world, "command")
        return "Side panel closed."

    def golden(ctx):
        world, p = player_of(ctx)
        g = world.perks.golden
        return [f"Golden Bullets {'owned' if has(p, 'golden_bullets') else 'not owned'}: {g.position()}",
                f"  {g.kills} kills counted, {g.lucky} lucky, +{g.paid:g} coins"
                + (" · next kill forced lucky" if g.force_next else "")]

    def golden_next(ctx):
        world, p = player_of(ctx)
        world.perks.golden.force_next = True
        world.emit("rng", "forced perks/golden next = lucky (golden next)")
        return ("The next kill is lucky." if has(p, "golden_bullets")
                else "The next kill is lucky (once you own Golden Bullets).")

    def cooldowns_reset(ctx):
        world = ctx.require_world()
        done = [r for r in (hook(world) for hook in COOLDOWN_HOOKS) if r]
        world.emit("perk", f"cooldowns reset: {', '.join(done) or 'nothing running'}", what="cooldowns_reset")
        return ("Cooldowns reset: " + ", ".join(done)) if done else "Cooldowns reset: nothing running."

    def key_ok(v):
        return None if v in balance.PERK_ORDER else f"unknown perk (perks: {', '.join(balance.PERK_ORDER)})"

    def remove_ok(v):
        return None if v == "all" or v in balance.PERK_ORDER else "a perk key or 'all'"

    def n_ok(v):
        return None if 1 <= v <= 4 else "1-4 (4 = Q)"

    from mortui.core.commands import REST

    def slot_arg_ok(v):
        return None if 1 <= v <= balance.WEAPON_SLOTS + 1 else f"1-{balance.WEAPON_SLOTS + 1}"

    reg.add("perks", perks_cmd, help="owned perks, slots, every station's state and price, the Golden Bullets bag")
    reg.add("perk", perk_add, args=[Arg("key", STR, check=key_ok, help="perk key")],
            options=[Arg("replace", STR, optional=True, check=key_ok, help="perk to give up"),
                     Arg("drop", INT, optional=True, check=slot_arg_ok, help="Sacrifice: gun slot to drop"),
                     Arg("keep", INT, optional=True, check=slot_arg_ok, help="Sacrifice 3->1: gun slot to keep")],
            help="test tool: add a perk now (free); with every slot full give replace=<key>",
            example="perk energy_shield")
    reg.add("perk use", perk_use, args=[Arg("key", STR, check=key_ok, help="active perk key (heavens_tp, bob_the_builder)")],
            help="use an active perk (Heaven's TP = T key, Bob the Builder? = B key)", example="perk use heavens_tp")
    reg.add("perk expect", perk_expect,
            args=[Arg("what", REST, help="shield up|recharging · slots <n> · has|lacks <key> · view <name>|closed")],
            help="automation check: assert perk / slot / shield / panel state (emits error on failure)",
            example="perk expect slots 3")
    reg.add("perk remove", perk_remove, args=[Arg("key", STR, check=remove_ok)],
            help="test tool: remove a perk (also +1 Perk Slot) or all", example="perk remove all")
    reg.add("perk buy", perk_buy, help="E inside the open station panel (buys, or confirms the replace screen)")
    reg.add("perk select", perk_select, args=[Arg("n", INT, check=n_ok)],
            help="1 / 2 / 3 / Q inside the side panel (the replace screen's perks)", example="perk select 2")
    reg.add("perk close", perk_close, help="close the side panel (what Esc does)")
    reg.add("golden", golden, help="the Golden Bullets shuffle bag")
    reg.add("golden next", golden_next, help="test tool: the next kill is lucky (Golden Bullets)")
    reg.add("cooldowns reset", cooldowns_reset, help="test tool: reset the perk / machine cooldowns")
