"""Machines (doc 10 §1-§2, doc 11 §4.5, doc 12 B5). Pure module: no pygame.

Slice 21: the Upgrade Machine (Kitchen, map object `upgrade_machine`, needs power).
Slice 23: the Specialis Machine (Ballroom, `specialis_machine`, needs power; below). Rota Fortunae: systems/gamble.py.

Upgrade Machine rules (doc 10 §2, doc 05 §6):
- E at the machine opens its non-pausing side panel (systems/sidepanel.py, kind "upgrade"); without power it refuses
  "Needs power".
- The weapon list: your guns and your melee weapon with their keys (1 / 2 / 3 / Q) and how many upgrades they have.
  The panel starts on the weapon in your hands; 1 / 2 / 3 / Q or a click picks another, so any weapon you own can be
  upgraded, not only the held one.
- The track: U1 -> U2 -> U3, fixed order. Bought ones can still be selected to read them (`view`); the next one shows
  its description and price; the ones after it are locked; all 3 bought = MAX.
- E (key-down) / the Buy button buys the NEXT upgrade of the selected weapon: refusals "Needs power", not enough
  coins (red price, grayed button); at MAX nothing happens. Buying refills that weapon (weapons.set_level) and keeps
  the panel open on the next square. Prices: economy.upgrade_price (base x adjustment, rounded to 25).
- A U2 / U3 whose unique effect isn't built yet is still sold (its general damage step is what keeps hits per kill
  on track) but its text is the general-only line and the buy logs `stand-in upgrade` (plan §2.6).

Specialis Machine rules (doc 10 §3, doc 12 B5 / B7):
- E opens its side panel (kind "specialis"): two cards, 1 = Ammo refill, 2 = Dragon's Wrath; E / Buy buys the
  selected card. It works during the Round 10 fight too (the power must be on).
- Ammo refill (AMMO_REFILL_PRICE): every gun's magazine + reserve (a running reload ends), the Saber battery (Tech
  Charge charges when it exists); the Laser has no ammo. Grayed out when everything is full ("Ammo already full").
- Dragon's Wrath (DRAGONS_WRATH_PRICE): on purchase, every creature whose hitbox reaches within DRAGONS_WRATH_RADIUS
  of the player dies at once: walls don't block it, closets included, Energy Shields don't stop it (it kills, no
  damage), no coins and no Golden Bullets (no hit), bosses (and parts of a boss) are safe, the Round 10 brood dies.
  Kills count toward ending the round; a Volatile killed by it doesn't explode. DRAGONS_WRATH_PER_ROUND per round
  (the round number it was used in is kept; a new round frees it; `cooldowns reset` too). "Used this round" after
  that; "No creatures nearby" warns but still sells. A fire ring bursts out to the full radius.

Plain functions: machine_objs, upgrade_machine, distance, panel_slots, start_index, selected, tier_state, text_for,
buy_upgrade, panel_choices, panel_confirm, view, prompt_for; specialis_machine, ammo_full, wrath_targets, wrath_used,
card_state, buy_ammo, buy_wrath, dragons_wrath. Commands: `upgrades`, `upgrade prices`, `upgrade buy`,
`upgrade select <1-3|q>`, `upgrade view <1-3|next>`, `upgrade close`; `specialis`, `specialis select <1|2>`,
`specialis buy`, `wrath targets`, `wrath now`.
"""

from __future__ import annotations

import math

import balance
from mortui.weapons import upgrades

KIND_UPGRADE = "upgrade_machine"
KIND_SPECIALIS = "specialis_machine"
CARDS = ("ammo", "wrath")                 # the Specialis panel's cards (keys 1 / 2)
WRATH_CAUSE = "dragons_wrath"
QKEY = 3                                  # the side panel's 4th key (Q) = the melee slot


# ---- objects ---------------------------------------------------------------------------------------
def machine_objs(state, kind: str = KIND_UPGRADE) -> dict[int, object]:
    """Machine objects of one type by id (built once per match)."""
    return {o.id: o for o in sorted(state.data.objects, key=lambda o: o.id) if o.type == kind}


def upgrade_machine(world):
    """The Upgrade Machine object (the first one on the map), or None."""
    for _mid, obj in sorted(world.upgrade_machines.items()):
        return obj
    return None


def distance(obj, x: float, y: float) -> float:
    from mortui.systems import perks
    return perks.distance(obj, x, y)


# ---- the weapon list ---------------------------------------------------------------------------------
def panel_slots(p) -> list:
    """What keys 1 / 2 / 3 / Q select: gun slot indexes 0..2 (None for an empty / missing slot), MELEE for Q."""
    from mortui.weapons import base as wb
    lo = p.weapons
    out = []
    for i in range(QKEY):
        out.append(i if i < len(lo.slots) and lo.slots[i] is not None else None)
    out.append(wb.MELEE)
    return out


def start_index(p) -> int:
    """The panel starts on the weapon in your hands (doc 10 §2)."""
    from mortui.weapons import base as wb
    held = p.weapons.held
    return QKEY if held == wb.MELEE else int(held) if isinstance(held, int) and 0 <= held < QKEY else QKEY


def selected(world, p):
    """(which, weapon) the panel shows: which = slot index or MELEE. Falls back to the held weapon if the selected
    slot emptied meanwhile."""
    from mortui.weapons import base as wb
    slots = panel_slots(p)
    i = world.panel.selected
    which = slots[i] if 0 <= i < len(slots) else None
    if which is None:
        which = slots[start_index(p)]
        if which is None:
            which = wb.MELEE
    return which, wb.weapon_at(p, which)


def next_tier(w) -> int | None:
    """The upgrade the weapon can buy next (1..3), None at MAX."""
    return w.level + 1 if w.level < upgrades.max_level(w.key) else None


def tier_state(w, tier: int) -> str:
    """One square of the track: "bought", "next" or "locked"."""
    if tier <= w.level:
        return "bought"
    return "next" if tier == w.level + 1 else "locked"


def price(w, tier: int) -> int:
    from mortui.systems import economy
    return economy.upgrade_price(w.key, tier)


def buy_state(world, p, w) -> str:
    """"max", "no_power", "poor" (red price) or "buy"."""
    from mortui.systems import economy
    t = next_tier(w)
    if t is None:
        return "max"
    if not world.power.on:
        return "no_power"
    return "buy" if economy.can_afford(world, price(w, t)) else "poor"


def text_for(key: str, tier: int) -> tuple[str, str, bool]:
    """(header name, description, general_only) of upgrade `tier`. An unbuilt unique: the general-only line."""
    from mortui.data import texts
    names = texts.UPGRADE_NAMES.get(key, (None, None, None))
    name = names[tier - 1] if tier - 1 < len(names) else None
    header = name or texts.UPGRADE_TIER.format(r=texts.roman(tier))
    if upgrades.built_unique(key, tier):
        lines = texts.UPGRADE_TEXTS.get(key)
        return header, (lines[tier - 1] if lines else ""), False
    group = key if key in texts.UPGRADE_GENERAL_ONLY else "gun"
    return texts.UPGRADE_TIER.format(r=texts.roman(tier)), texts.UPGRADE_GENERAL_ONLY[group][tier - 1], True


def viewed_tier(world, w) -> int:
    """The square the panel describes: the one picked with `view` (bought or next), else the next one (MAX: U3)."""
    v = getattr(world.panel, "detail", None)
    top = upgrades.max_level(w.key)
    if v is not None and 1 <= v <= min(top, w.level + 1):
        return v
    return min(top, w.level + 1)


def view(world, p, tier: int | None) -> bool:
    """Pick a square to read (a click on it; `upgrade view`): bought ones and the next one, never a locked one."""
    sp = world.panel
    if not sp.open or sp.kind != "upgrade":
        return False
    _which, w = selected(world, p)
    if tier is not None and (w is None or tier_state(w, tier) == "locked"):
        return False
    sp.detail = tier
    return True


# ---- buying ------------------------------------------------------------------------------------------
def buy_upgrade(world, p, which) -> bool:
    """Buy the next upgrade of the weapon in slot `which` (or MELEE). Returns True if it bought."""
    from mortui.systems import economy, interact
    from mortui.weapons import base as wb
    if p is None or p.dead:
        return False
    w = wb.weapon_at(p, which)
    if w is None:
        return False
    st = buy_state(world, p, w)
    if st == "max":
        world.emit("machine", f"{w.key} is fully upgraded (MAX): nothing to buy", what="upgrade_max", weapon=w.key)
        return False
    if st == "no_power":
        interact.refuse(world, "needs_power")
        return False
    tier = next_tier(w)
    cost = price(w, tier)
    if st == "poor" or not economy.spend(world, cost, f"{w.key} upgrade U{tier}"):
        interact.refuse(world, "no_coins", price=cost)
        return False
    changes = upgrades.general_changes(w.key, tier)
    wb.set_level(world, p, which, tier, f"Upgrade Machine U{tier}")
    unique = upgrades.unique_at(w.key, tier)
    obj = upgrade_machine(world)
    cx, cy = obj.center if obj is not None else (p.x, p.y)
    general = ", ".join(f"{f} {a:g}->{b:g}" for f, (a, b) in changes.items() if a is not None and b is not None)
    world.emit("buy", f"{w.key} upgrade U{tier} for {cost} coins ({general})" + (f" + {unique}" if unique else ""),
               what="upgrade", weapon=w.key, tier=tier, price=cost, unique=unique)
    world.emit("machine", f"Upgrade Machine: {w.key} U{tier}", what="upgrade", weapon=w.key, tier=tier, x=cx, y=cy,
               machine=None if obj is None else obj.id)
    if not upgrades.built_unique(w.key, tier):
        world.emit("machine", f"stand-in upgrade: {w.key} U{tier} '{unique}' isn't built yet (general part only: "
                              f"{general})", what="standin_upgrade", weapon=w.key, tier=tier, unique=unique)
    world.panel.detail = None                    # the panel moves on to the next square
    return True


# ---- the side panel's content (systems/sidepanel.py asks these) -----------------------------------------
def panel_choices(world, p) -> list:
    """1 / 2 / 3 / Q: a weapon key for each owned slot, None where nothing is (that key does nothing)."""
    from mortui.weapons import base as wb
    out = []
    for which in panel_slots(p):
        w = None if which is None else wb.weapon_at(p, which)
        out.append(None if w is None else w.key)
    return out


def panel_confirm(world, p) -> bool:
    which, w = selected(world, p)
    if w is None:
        return False
    return buy_upgrade(world, p, which)


def prompt_for(world, p, mid: int) -> tuple[str, str, dict]:
    if not world.power.on:
        return "machine_no_power", "prompt", {}
    return "upgrade", "prompt", {}


def describe_weapon(world, p, which) -> str:
    """One weapon's upgrade line (the `upgrades` command, the weapons panel)."""
    from mortui.weapons import base as wb
    w = wb.weapon_at(p, which)
    if w is None:
        return "empty"
    top = upgrades.max_level(w.key)
    t = next_tier(w)
    if t is None:
        nxt = "MAX"
    else:
        name, _desc, general = text_for(w.key, t)
        nxt = f"next U{t} {name} {price(w, t):,}" + (" (stand-in: general only)" if general else "")
    s = wb.wstats(w)
    return f"{w.key} U{w.level}/{top} · {s['damage']:g} dmg · {nxt}"


# ---- the Specialis Machine (doc 10 §3) ------------------------------------------------------------------
class SpecialisState:
    """Dragon's Wrath uses per round, and what was bought this match (panel / log)."""

    def __init__(self):
        self.wrath_round: int | None = None        # the round number Wrath was last used in
        self.wrath_uses = 0                        # uses in that round
        self.refills = 0
        self.wraths = 0
        self.wrath_kills = 0

    def debug_info(self) -> dict:
        return {"specialis": f"{self.refills} refills, {self.wraths} Wraths ({self.wrath_kills} kills)"
                            + (f", last Wrath in round {self.wrath_round} x{self.wrath_uses}"
                               if self.wrath_round is not None else "")}


def specialis_machine(world):
    for _mid, obj in sorted(world.specialis_machines.items()):
        return obj
    return None


def ammo_full(p) -> bool:
    """Every gun's magazine and reserve full (Tech Charge charges included) and the Saber battery charged
    (the Laser and Boomerang have no ammo)."""
    from mortui.weapons import base as wb
    for _i, gun in p.weapons.guns():
        s = wb.wstats(gun)
        mode = s.get("ammo", "mag")
        if mode in ("heat", "none"):
            continue
        if mode == "charges":
            if gun.reserve < s["reserve"]:
                return False
            continue
        if gun.mag < s["magazine"] or gun.reserve < s["reserve"]:
            return False
    m = p.weapons.melee
    top = wb.wstats(m).get("battery") if m is not None else None
    return top is None or m.battery >= top


def in_wrath(px: float, py: float, cx: float, cy: float, hitbox: float, radius: float | None = None) -> bool:
    """A creature counts if any part of its hitbox is inside the radius (doc 10 §3)."""
    r = balance.DRAGONS_WRATH_RADIUS if radius is None else radius
    return math.hypot(cx - px, cy - py) - hitbox <= r + balance.TIME_EPSILON


def wrath_immune(c) -> bool:
    """Bosses and parts of a boss (the Round 20 mini-blobs) are safe; lane dummies aren't creatures."""
    return bool(getattr(c, "boss", False) or getattr(c, "boss_part", False) or c.family == "dummy")


def wrath_targets(world, p) -> list:
    """Every creature Dragon's Wrath kills from where the player stands, by id (closets included, walls ignored)."""
    if p is None:
        return []
    return sorted((c for c in world.creatures if not c.dead and not wrath_immune(c)
                   and in_wrath(p.x, p.y, c.x, c.y, c.hitbox)), key=lambda c: c.id)


def wrath_used(world) -> bool:
    st = world.specialis
    return st.wrath_round == world.rounds.round and st.wrath_uses >= balance.DRAGONS_WRATH_PER_ROUND


def card_price(card: str) -> int:
    return balance.AMMO_REFILL_PRICE if card == "ammo" else balance.DRAGONS_WRATH_PRICE


def card_state(world, p, card: str) -> str:
    """"no_power", "full" (ammo), "used" (Wrath this round), "poor" (red price, grayed Buy) or "buy"."""
    from mortui.systems import economy
    if not world.power.on:
        return "no_power"
    if card == "ammo" and ammo_full(p):
        return "full"
    if card == "wrath" and wrath_used(world):
        return "used"
    return "buy" if economy.can_afford(world, card_price(card)) else "poor"


def selected_card(world) -> str:
    i = world.panel.selected
    return CARDS[i] if 0 <= i < len(CARDS) else CARDS[0]


def _pay(world, p, card: str, label: str) -> bool:
    from mortui.systems import economy, interact
    if p is None or p.dead:
        return False
    st = card_state(world, p, card)
    if st == "no_power":
        interact.refuse(world, "needs_power")
        return False
    if st == "full":
        interact.refuse(world, "ammo_full")
        return False
    if st == "used":
        interact.refuse(world, "wrath_used")
        return False
    cost = card_price(card)
    if st == "poor" or not economy.spend(world, cost, label):
        interact.refuse(world, "no_coins", price=cost)
        return False
    return True


def buy_ammo(world, p) -> bool:
    """Ammo refill: like a Max Ammo drop, but bought. True if it sold."""
    from mortui.weapons import base as wb
    if not _pay(world, p, "ammo", "Specialis ammo refill"):
        return False
    wb.fill_all(world, p, "Specialis ammo refill")
    world.specialis.refills += 1
    obj = specialis_machine(world)
    world.emit("buy", f"ammo refill for {balance.AMMO_REFILL_PRICE} coins", what="ammo_refill",
               price=balance.AMMO_REFILL_PRICE)
    world.emit("machine", "Specialis: ammo refill", what="ammo_refill", machine=None if obj is None else obj.id)
    return True


def dragons_wrath(world, p, source: str) -> list:
    """The Wrath itself (bought, or `wrath now`): kill every target at once, the fire ring. Returns the dead."""
    if p is None:
        return []
    dead = wrath_targets(world, p)
    for c in dead:
        c.hp = 0.0
        c.dev_killed = True                      # it kills, it doesn't hit: no Volatile blast, no coins
        inside = c.barricade is not None
        c.die(world, "Dragon's Wrath")
        world.emit("kill", f"{c.name} killed by Dragon's Wrath" + (" (inside its barricade)" if inside else ""),
                   target=c.id, weapon=WRATH_CAUSE, look=c.look, x=c.x, y=c.y, wrath=True)
    world.specialis.wrath_kills += len(dead)
    names = ", ".join(c.name for c in dead[:8]) + (" ..." if len(dead) > 8 else "")
    world.emit("machine", f"Dragon's Wrath ({source}): {len(dead)} creature(s) within "
                          f"{balance.DRAGONS_WRATH_RADIUS:g} tiles die" + (f" ({names})" if dead else ""),
               what="wrath", x=p.x, y=p.y, radius=balance.DRAGONS_WRATH_RADIUS, kills=len(dead), source=source)
    return dead


def buy_wrath(world, p) -> bool:
    """Dragon's Wrath, bought: one per round. True if it sold (even with nothing in range)."""
    if not _pay(world, p, "wrath", "Specialis Dragon's Wrath"):
        return False
    st = world.specialis
    r = world.rounds.round
    if st.wrath_round != r:
        st.wrath_round, st.wrath_uses = r, 0
    st.wrath_uses += 1
    st.wraths += 1
    world.emit("buy", f"Dragon's Wrath for {balance.DRAGONS_WRATH_PRICE} coins (round {r})", what="wrath",
               price=balance.DRAGONS_WRATH_PRICE)
    dragons_wrath(world, p, "bought")
    return True


def specialis_choices(world, p) -> list:
    return list(CARDS) + [None, None]


def specialis_confirm(world, p) -> bool:
    card = selected_card(world)
    return buy_ammo(world, p) if card == "ammo" else buy_wrath(world, p)


def specialis_prompt(world, p, mid: int) -> tuple[str, str, dict]:
    if not world.power.on:
        return "machine_no_power", "prompt", {}
    return "specialis", "prompt", {}


def _reset_wrath(world) -> str | None:
    st = world.specialis
    if st.wrath_round is None or st.wrath_uses == 0:
        return None
    st.wrath_uses = 0
    return "Dragon's Wrath (usable again this round)"


def describe_specialis(world, p) -> list[str]:
    obj = specialis_machine(world)
    targets = wrath_targets(world, p)
    return [f"Specialis Machine #{obj.id if obj else '-'} ({'power on' if world.power.on else 'needs power'}):",
            f"  1 Ammo refill {balance.AMMO_REFILL_PRICE:,}: {card_state(world, p, 'ammo')}"
            + (" (all full)" if ammo_full(p) else ""),
            f"  2 Dragon's Wrath {balance.DRAGONS_WRATH_PRICE:,}: {card_state(world, p, 'wrath')} · "
            f"{len(targets)} in range now · round {world.rounds.round}",
            "  " + world.specialis.debug_info()["specialis"]]


# ---- commands ------------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import REST, STR, Arg, CommandError

    def player_of(ctx):
        world = ctx.require_world()
        if world.player is None:
            raise CommandError("No player.")
        return world, world.player

    def keyname(i: int) -> str:
        return "Q" if i == QKEY else str(i + 1)

    def upgrades_cmd(ctx):
        world, p = player_of(ctx)
        obj = upgrade_machine(world)
        lines = [f"Upgrade Machine #{obj.id if obj else '-'} ({'power on' if world.power.on else 'needs power'}):"]
        for i, which in enumerate(panel_slots(p)):
            if which is None:
                continue
            lines.append(f"  {keyname(i)}: {describe_weapon(world, p, which)}")
        return lines

    def prices_cmd(ctx):
        from mortui.systems import economy
        lines = ["Upgrade prices (doc 11 §4.5): U1 / U2 / U3 = total"]
        for key in sorted(balance.UPGRADE_PRICE_ADJUST, key=lambda k: (balance.UPGRADE_PRICE_ADJUST[k], k)):
            ps = [economy.upgrade_price(key, t) for t in (1, 2, 3)]
            built = "" if key in balance.WEAPONS else "  (not built)"
            lines.append(f"  {key:<13} {balance.UPGRADE_PRICE_ADJUST[key]:+.0%}  "
                         + " / ".join(f"{v:,}" for v in ps) + f" = {sum(ps):,}{built}")
        return lines

    def need_panel(world):
        if not (world.panel.open and world.panel.kind == "upgrade"):
            raise CommandError("The Upgrade Machine panel isn't open (E at the machine opens it).")

    def buy_cmd(ctx):
        world, p = player_of(ctx)
        need_panel(world)
        from mortui.systems import sidepanel
        ok = sidepanel.confirm(world, p)
        which, _w = selected(world, p)
        return f"Buy pressed: {'bought' if ok else 'not bought'} · {describe_weapon(world, p, which)}."

    def select_cmd(ctx, key):
        world, p = player_of(ctx)
        need_panel(world)
        from mortui.systems import sidepanel
        i = QKEY if key == "q" else int(key) - 1
        got = sidepanel.select(world, p, i)
        return f"Selected {keyname(i)}: {got or 'nothing there (selection kept)'}."

    def view_cmd(ctx, tier):
        world, p = player_of(ctx)
        need_panel(world)
        t = None if tier == "next" else int(tier)
        if not view(world, p, t):
            raise CommandError("That square is locked (buy the one before first).")
        _which, w = selected(world, p)
        name, desc, general = text_for(w.key, viewed_tier(world, w))
        return f"Viewing U{viewed_tier(world, w)} {name}: {desc}" + (" [general only]" if general else "")

    def close_cmd(ctx):
        world, _p = player_of(ctx)
        from mortui.systems import sidepanel
        if not world.panel.open:
            return "No side panel open."
        sidepanel.close(world, "command")
        return "Side panel closed."

    def key_ok(v):
        return None if v in ("1", "2", "3", "q") else "1, 2, 3 or q"

    def tier_ok(v):
        return None if v in ("1", "2", "3", "next") else "1, 2, 3 or next"

    reg.add("upgrades", upgrades_cmd, help="every owned weapon's upgrade level, next upgrade and its price")
    reg.add("upgrade prices", prices_cmd, help="the upgrade price table (doc 11 §4.5), every weapon")
    reg.add("upgrade buy", buy_cmd, help="E inside the open Upgrade Machine panel (buys the selected weapon's next one)")
    reg.add("upgrade select", select_cmd, args=[Arg("key", STR, check=key_ok, help="1 / 2 / 3 / q")],
            help="1 / 2 / 3 / Q inside the Upgrade Machine panel (pick the weapon)", example="upgrade select q")
    reg.add("upgrade view", view_cmd, args=[Arg("tier", STR, check=tier_ok, help="1-3 or next")],
            help="read a bought (or the next) square of the track, like clicking it", example="upgrade view 1")
    reg.add("upgrade close", close_cmd, help="close the side panel (what Esc does)")

    # ---- the Specialis Machine ----
    def need_specialis(world):
        if not (world.panel.open and world.panel.kind == "specialis"):
            raise CommandError("The Specialis panel isn't open (E at the dragon in the Ballroom opens it).")

    def specialis_cmd(ctx):
        world, p = player_of(ctx)
        return describe_specialis(world, p)

    def specialis_select(ctx, n):
        world, p = player_of(ctx)
        need_specialis(world)
        from mortui.systems import sidepanel
        got = sidepanel.select(world, p, int(n) - 1)
        return f"Selected {n}: {got}."

    def specialis_buy(ctx):
        world, p = player_of(ctx)
        need_specialis(world)
        from mortui.systems import sidepanel
        card = selected_card(world)
        ok = sidepanel.confirm(world, p)
        return f"Buy pressed ({card}): {'bought' if ok else 'not bought'} · coins {world.wallet.coins:g}."

    def targets_cmd(ctx):
        world, p = player_of(ctx)
        got = wrath_targets(world, p)
        immune = [c for c in world.creatures if not c.dead and wrath_immune(c) and c.family != "dummy"
                  and in_wrath(p.x, p.y, c.x, c.y, c.hitbox)]
        lines = [f"Dragon's Wrath from ({p.x:.1f}, {p.y:.1f}), radius {balance.DRAGONS_WRATH_RADIUS:g}: "
                 f"{len(got)} target(s)" + (f", {len(immune)} boss(es) safe" if immune else "")]
        for c in got:
            d = math.hypot(c.x - p.x, c.y - p.y) - c.hitbox
            lines.append(f"  #{c.id} {c.name} edge {d:.2f}" + (" (in its barricade)" if c.barricade is not None
                                                                else ""))
        return lines

    def wrath_now(ctx):
        world, p = player_of(ctx)
        dead = dragons_wrath(world, p, "wrath now")
        return f"Dragon's Wrath (free, test tool): {len(dead)} killed."

    def n_ok(v):
        return None if v in ("1", "2") else "1 or 2"

    def expect(ctx, what):
        """Test tool (automation): an `error` event unless it is so: coins <n> · alive <n> · wrath used|free ·
        spin won|lost|spinning|none · panel <kind>|closed."""
        from mortui.creatures import registry as creatures
        from mortui.systems import economy
        world, _p = player_of(ctx)
        words = what.lower().split()
        if len(words) != 2:
            raise CommandError("Expected coins <n>, alive <n>, wrath used|free, spin won|lost|spinning|none or "
                               "panel <kind>|closed.")
        key, val = words
        if key == "coins" and val.isdigit():
            now = economy.shown(world.wallet.coins)
            ok = now == int(val)
        elif key == "alive" and val.isdigit():
            now = len([c for c in creatures.alive(world) if c.family != "dummy"])
            ok = now == int(val)
        elif key == "wrath" and val in ("used", "free"):
            now = "used" if wrath_used(world) else "free"
            ok = now == val
        elif key == "spin" and val in ("won", "lost", "spinning", "none"):
            sp = world.gamble.spin
            now = "none" if sp is None else "spinning" if not sp.settled else "won" if sp.won else "lost"
            ok = now == val
        elif key == "panel":
            now = world.panel.kind or "closed"
            ok = now == val
        else:
            raise CommandError("Expected coins <n>, alive <n>, wrath used|free, spin won|lost|spinning|none or "
                               "panel <kind>|closed.")
        if not ok:
            ctx.emit("error", f"machines expect {what}: FAILED ({key} {now})")
            raise CommandError(f"Expected {what}, but {key} is {now}.")
        return f"As expected: {what}."

    reg.add("machines expect", expect, args=[Arg("what", REST, help="coins <n> · alive <n> · wrath used|free · spin "
                                                                    "won|lost|spinning|none · panel <kind>|closed")],
            help="test tool: an error (automation fails) unless it is so", example="machines expect spin won")
    reg.add("specialis", specialis_cmd, help="the Specialis Machine: both cards' state, Wrath targets now")
    reg.add("specialis select", specialis_select, args=[Arg("n", STR, check=n_ok, help="1 = ammo, 2 = Wrath")],
            help="1 / 2 inside the Specialis panel", example="specialis select 2")
    reg.add("specialis buy", specialis_buy, help="E inside the open Specialis panel (buys the selected card)")
    reg.add("wrath targets", targets_cmd, help="what Dragon's Wrath would kill from here (hitbox touching the radius)")
    reg.add("wrath now", wrath_now, help="test tool: Dragon's Wrath here, free, without using the round's one")


def _register_hooks() -> None:
    from mortui.systems import perks
    if _reset_wrath not in perks.COOLDOWN_HOOKS:
        perks.COOLDOWN_HOOKS.append(_reset_wrath)


_register_hooks()
