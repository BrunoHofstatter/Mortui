"""Machines (doc 10 §1-§2, doc 11 §4.5, doc 12 B5). Pure module: no pygame.

Slice 21: the Upgrade Machine (Kitchen, map object `upgrade_machine`, needs power). The Specialis Machine and Rota
Fortunae join in slice 23.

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

Plain functions: machine_objs, upgrade_machine, distance, panel_slots, start_index, selected, tier_state, text_for,
buy_upgrade, panel_choices, panel_confirm, view, prompt_for. Commands: `upgrades`, `upgrade prices`, `upgrade buy`,
`upgrade select <1-3|q>`, `upgrade view <1-3|next>`, `upgrade close`.
"""

from __future__ import annotations

import balance
from mortui.weapons import upgrades

KIND_UPGRADE = "upgrade_machine"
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


# ---- commands ------------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import STR, Arg, CommandError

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
