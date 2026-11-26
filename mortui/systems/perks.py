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

# The perks built so far (slice 20). Stations of the others say "Coming soon" (plan §2.6).
BUILT = ("quick_fire", "speed", "more_hp", "golden_bullets", "slow_bullets", "perk_slot", "fast_hands",
         "barricadman")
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
def grant(world, p, key: str, source: str = "dev") -> None:
    """Add a perk now (buying, `perk <key>`). Its effect starts at once."""
    if key in owned(p):
        return
    p.perks.append(key)
    if key == "more_hp":                        # buying it fills the new hearts (doc 09 §3.3)
        p.hp = min(p.max_hp, p.hp + balance.MORE_HP_BONUS)
    if key == "golden_bullets":
        world.perks.golden.reset()               # a fresh bag
    p.drink = (key, world.time)                  # the tonic drink (look only, doc 12 B7)
    world.emit("perk", f"perk {key} gained ({source}) · {len(owned(p))}/{slots(p)} slots: {', '.join(owned(p))}",
               what="gain", perk=key, source=source, x=p.x, y=p.y)


def remove(world, p, key: str, source: str = "dev") -> bool:
    """Take a perk away (replaced, `perk remove`). Its effect ends at once."""
    if key not in owned(p):
        return False
    p.perks.remove(key)
    if p.hp > p.max_hp:                          # More HP lost: down to the new maximum (doc 01 §3)
        p.hp = p.max_hp
    world.emit("perk", f"perk {key} lost ({source}) · {len(owned(p))}/{slots(p)} slots", what="lose", perk=key,
               source=source)
    return True


def buy(world, p, sid: int, replace: str | None = None) -> bool:
    """E at a station (inside its side panel). Refusals: not built, no power, owned, not enough coins. With every
    slot full it opens the replace screen (`replace` = the perk given up there). Returns True if it bought."""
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
    if needs_replace(p, key):
        if replace is None:
            sidepanel.set_view(world, "replace")
            world.emit("perk", f"{key}: every perk slot is full ({len(owned(p))}/{slots(p)}): choose one to give up",
                       what="replace_screen", perk=key)
            return False
        if replace not in replaceable(p):
            raise ValueError(f"{replace} can't be given up")
    if not economy.spend(world, cost, f"perk {key} at #{sid}"):
        interact.refuse(world, "no_coins", price=cost)
        return False
    if replace is not None and needs_replace(p, key):
        remove(world, p, replace, f"replaced by {key}")
    grant(world, p, key, f"bought at #{sid}")
    world.perks.bought += 1
    world.emit("buy", f"perk {key} for {cost} coins at #{sid}" + (f" (gives up {replace})" if replace else ""),
               what="perk", station=sid, perk=key, price=cost, replaced=replace)
    sidepanel.close(world, "bought")
    return True


# ---- the side panel's content (systems/sidepanel.py asks these) -----------------------------------------
def panel_choices(world, p) -> list[str]:
    """What 1 / 2 / 3 / Q select: the replace screen's perks (the station view has one thing: its perk)."""
    sp = world.panel
    if sp.view == "replace":
        return replaceable(p)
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

    def perk_add(ctx, key, replace=None):
        world, p = player_of(ctx)
        if not built(key):
            raise CommandError(f"{key} isn't built yet (its station says Coming soon).")
        if has(p, key):
            return f"{key} is already owned."
        if replace is not None:
            if replace not in replaceable(p):
                raise CommandError(f"replace= must be one of your replaceable perks: {', '.join(replaceable(p)) or '-'}.")
            remove(world, p, replace, f"replaced by {key} (perk command)")
        elif needs_replace(p, key):
            raise CommandError(f"Every perk slot is full ({describe(world, p)}): add replace=<key> or 'perk remove'.")
        grant(world, p, key, "perk command")
        return f"{key} added: {describe(world, p)}."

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
        return ("Cooldowns reset: " + ", ".join(done)) if done else \
            "Cooldowns reset: nothing running (shield recharge and Bob come with their slices)."

    def key_ok(v):
        return None if v in balance.PERK_ORDER else f"unknown perk (perks: {', '.join(balance.PERK_ORDER)})"

    def remove_ok(v):
        return None if v == "all" or v in balance.PERK_ORDER else "a perk key or 'all'"

    def n_ok(v):
        return None if 1 <= v <= 4 else "1-4 (4 = Q)"

    reg.add("perks", perks_cmd, help="owned perks, slots, every station's state and price, the Golden Bullets bag")
    reg.add("perk", perk_add, args=[Arg("key", STR, check=key_ok, help="perk key")],
            options=[Arg("replace", STR, optional=True, check=key_ok, help="perk to give up")],
            help="test tool: add a perk now (free); with every slot full give replace=<key>",
            example="perk quick_fire")
    reg.add("perk remove", perk_remove, args=[Arg("key", STR, check=remove_ok)],
            help="test tool: remove a perk (also +1 Perk Slot) or all", example="perk remove all")
    reg.add("perk buy", perk_buy, help="E inside the open station panel (buys, or confirms the replace screen)")
    reg.add("perk select", perk_select, args=[Arg("n", INT, check=n_ok)],
            help="1 / 2 / 3 / Q inside the side panel (the replace screen's perks)", example="perk select 2")
    reg.add("perk close", perk_close, help="close the side panel (what Esc does)")
    reg.add("golden", golden, help="the Golden Bullets shuffle bag")
    reg.add("golden next", golden_next, help="test tool: the next kill is lucky (Golden Bullets)")
    reg.add("cooldowns reset", cooldowns_reset, help="test tool: reset the perk / machine cooldowns")
