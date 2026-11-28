"""The E key (doc 01 §8, doc 00 §4, doc 12b §4, §7). Pure module: no pygame.

One place decides what E does this step, so input, the `use` / `press` commands and automation all go
through it:
    update(world, p)   every game step, with E held or not (p.intent.use, `use on` = p.forced_use, `press`)
    prompt(world, p)   what the bottom-center prompt says: (texts key, "prompt" | "refusal", args) or None
    target(world, p)   what E would use now: ("door" | "gate" | "armor" | "barricade", id, distance) or None

Slice 6: hold E repairs the nearest damaged barricade (systems/barricades.py).
Slice 8: doors and armor stations; the CLOSEST interactable within INTERACT_RADIUS wins (ties: barricade,
door, gate, armor, then id). Doors and armor are press-only (E going down); a repair keeps its lock while
E is held. Refusals ("Not enough coins", "Already wearing better", "Can't repair now") show in red where the
prompt is for REFUSAL_TIME. Slice 17: the lucky chests. The active chest: E opens the menu (idle), takes the waiting weapon (waiting); F
disposes it (in range only, `press_f`); nothing while it rolls. A locked chest: "Press E – Where is the chest?",
E shows "The lucky chest is in the [Room]." Slice 18: the power switch (power off only): E opens the power menu.
Slice 19: a revealed clue note in range: E picks it up.
Slice 20: perk stations. E (press) opens the station's side panel (systems/sidepanel.py); without power it refuses
"Needs power". While a side panel is open E belongs to it: a press confirms (buys / replaces) instead of using the
closest target, the hold-E repair waits, and the prompt is the panel's station.
Slice 21: the Upgrade Machine (systems/machines.py): E opens its side panel; without power "Needs power".
Slice 23: the Specialis Machine (systems/machines.py) and Rota Fortunae (systems/gamble.py): E opens their side
panels; without power "Needs power"; Rota Fortunae while its wheel spins: "The wheel is still spinning."
"""

from __future__ import annotations

import balance
from mortui.systems import armor, barricades, chest, clue, doors, economy, gamble, machines, perks, power, sidepanel

_ORDER = {"barricade": 0, "door": 1, "gate": 2, "armor": 3, "chest": 4, "chest_locked": 5, "power": 6, "clue": 7,
          "perk": 8, "upgrade": 9, "specialis": 10, "rota": 11}


class State:
    """E's state: held last step (press = down now, up before), a queued `press`, the last refusal."""

    def __init__(self):
        self.held_before = False
        self.press_queued = False
        self.refusal: tuple[str, float, dict] | None = None   # (texts key, game time, format args)
        self.last: tuple | None = None                        # last target (for the player panel)


def held(p) -> bool:
    if p is None:
        return False
    if p.forced_use is not None:
        return p.forced_use
    return p.intent.use


def refuse(world, key: str, **args) -> None:
    """A short red refusal where the prompt is (doc 12b §7), plus its event (sound hook, log)."""
    world.interact.refusal = (key, world.time, args)
    world.emit("refusal", f"refused: {key}", what=key, **args)


def candidates(world, p) -> list[tuple]:
    """Everything E could use from where the player stands: (distance, order, kind, id), sorted."""
    out = []
    reach = balance.INTERACT_RADIUS
    b = barricades.nearest_damaged(world, p)
    if b is not None:
        out.append((b.row_distance(p.x, p.y), _ORDER["barricade"], "barricade", b.id))
    for did, obj in world.map.doors.items():
        if world.map.door_open[did]:
            continue
        d = doors.distance(obj, p.x, p.y)
        if d <= reach:
            kind = "gate" if obj.type == "gate" else "door"
            out.append((d, _ORDER[kind], kind, did))
    for sid, obj in world.armor_stations.items():
        d = armor.distance(obj, p.x, p.y)
        if d <= reach:
            out.append((d, _ORDER["armor"], "armor", sid))
    cst = world.chest
    for cid, obj in world.chests.items():
        d = chest.distance(obj, p.x, p.y)
        if d > reach:
            continue
        if cid != cst.active:
            out.append((d, _ORDER["chest_locked"], "chest_locked", cid))
        elif cst.phase != "rolling":                 # nothing to do while the icons cycle
            out.append((d, _ORDER["chest"], "chest", cid))
    sw = power.switch_obj(world)
    if sw is not None and not world.power.on:
        d = power.distance(sw, p.x, p.y)
        if d <= reach:
            out.append((d, _ORDER["power"], "power", sw.id))
    for d, nid in clue.pickable(world, p):
        out.append((d, _ORDER["clue"], "clue", nid))
    for sid, obj in world.perk_stations.items():
        d = perks.distance(obj, p.x, p.y)
        if d <= reach:
            out.append((d, _ORDER["perk"], "perk", sid))
    for mid, obj in world.upgrade_machines.items():
        d = machines.distance(obj, p.x, p.y)
        if d <= reach:
            out.append((d, _ORDER["upgrade"], "upgrade", mid))
    for kind, objs in (("specialis", world.specialis_machines), ("rota", world.rota_machines)):
        for mid, obj in objs.items():
            d = machines.distance(obj, p.x, p.y)
            if d <= reach:
                out.append((d, _ORDER[kind], kind, mid))
    out.sort()
    return out


def target(world, p) -> tuple[str, int, float] | None:
    """What E uses now. A repair locked on keeps its barricade while E is held."""
    if p is None or p.dead:
        return None
    r = world.repair
    if r.bid is not None and r.bid in world.barricades:
        return "barricade", r.bid, world.barricades[r.bid].row_distance(p.x, p.y)
    got = candidates(world, p)
    if not got:
        return None
    d, _o, kind, oid = got[0]
    return kind, oid, d


def update(world, p) -> None:
    st = world.interact
    h = held(p) or st.press_queued
    pressed = h and not st.held_before
    st.held_before = h and not st.press_queued        # a queued press is released after its step
    st.press_queued = False
    t = target(world, p)
    st.last = t
    if world.panel.open:                              # E belongs to the side panel (doc 10 §1)
        barricades.update_repair(world, p, False)
        if pressed:
            sidepanel.confirm(world, p)
        return
    barricades.update_repair(world, p, h and t is not None and t[0] == "barricade")
    if t is None or not pressed:
        return
    kind, oid, _d = t
    if kind == "door":
        doors.buy(world, p, oid)
    elif kind == "armor":
        armor.buy(world, p, oid)
    elif kind == "gate":
        world.emit("map", f"gate #{oid} is locked (E does nothing)", what="gate_locked", door=oid)
    elif kind == "chest":
        if world.chest.phase == "waiting":
            chest.take(world, p)
        else:
            chest.open_menu(world, p)
    elif kind == "chest_locked":
        refuse(world, "chest_locked", room=chest.room_name(world, world.chest.active))
    elif kind == "power":
        power.open_menu(world, p)
    elif kind == "clue":
        clue.pick_up(world, oid)
    elif kind == "perk":
        if not world.power.on and perks.built(perks.station_perk(world, oid)):
            refuse(world, "needs_power")
        else:
            sidepanel.open(world, "perk", oid)
    elif kind in ("upgrade", "specialis"):
        if not world.power.on:
            refuse(world, "needs_power")
        else:
            sidepanel.open(world, kind, oid)
    elif kind == "rota":
        if not world.power.on:
            refuse(world, "needs_power")
        elif world.gamble.spinning():                # one spin at a time (doc 10 §4)
            refuse(world, "wheel_spinning")
        else:
            sidepanel.open(world, "rota", oid)


def press_f(world, p) -> bool:
    """F (press): dispose the weapon waiting on the chest in range (doc 06 §4). Returns True if it did."""
    t = target(world, p)
    if t is None or t[0] != "chest" or world.chest.phase != "waiting":
        return False
    return chest.dispose(world, p)


def prompt(world, p) -> tuple[str, str, dict] | None:
    """(texts key, "prompt" | "refusal", format args) or None. A fresh refusal wins for REFUSAL_TIME."""
    st = world.interact
    if st.refusal is not None and world.time - st.refusal[1] < balance.REFUSAL_TIME:
        return st.refusal[0], "refusal", st.refusal[2]
    sp = world.panel
    if sp.open and sp.kind == "perk" and p is not None:
        return perks.prompt_for(world, p, sp.station)
    if sp.open and sp.kind == "upgrade" and p is not None:
        return machines.prompt_for(world, p, sp.station)
    if sp.open and sp.kind == "specialis" and p is not None:
        return machines.specialis_prompt(world, p, sp.station)
    if sp.open and sp.kind == "rota" and p is not None:
        return gamble.prompt_for(world, p, sp.station)
    t = target(world, p)
    if t is None:
        return None
    kind, oid, _d = t
    if kind == "barricade":
        b = world.barricades[oid]
        return ("cant_repair" if barricades.occupied(world, b) else "repair"), "prompt", {}
    if kind == "door":
        return "door", "prompt", {"price": doors.price(world, oid)}
    if kind == "gate":
        return "gate_locked", "prompt", {}
    if kind == "chest":
        if world.chest.phase == "waiting":
            return "chest_take", "prompt", {"weapon": world.chest.weapon}
        return "chest", "prompt", {}
    if kind == "chest_locked":
        return "chest_locked", "prompt", {}
    if kind == "power":
        return "power", "prompt", {}
    if kind == "clue":
        return "clue", "prompt", {}
    if kind == "perk":
        return perks.prompt_for(world, p, oid)
    if kind == "upgrade":
        return machines.prompt_for(world, p, oid)
    if kind == "specialis":
        return machines.specialis_prompt(world, p, oid)
    if kind == "rota":
        return gamble.prompt_for(world, p, oid)
    obj = world.armor_stations[oid]
    piece, tier = obj.props["piece"], obj.props["tier"]
    if armor.owns_better(p, piece, tier):
        return "armor_better", "prompt", {"piece": piece, "tier": tier}
    return "armor", "prompt", {"piece": piece, "tier": tier, "price": economy.armor_price(piece, tier)}


def describe(world, p) -> str:
    """The player panel's interact line."""
    got = prompt(world, p)
    t = target(world, p)
    what = "-" if got is None else f"{got[0]} ({got[1]})"
    aim = "-" if t is None else f"{t[0]} #{t[1]} at {t[2]:.2f}"
    return (f"{what} · target {aim} · E {'held' if held(p) else 'up'} · repair "
            f"{world.repair.debug_info(world.time)}")


# ---- commands --------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg

    def press(ctx, key="e"):
        world = ctx.require_world()
        t = target(world, world.player)
        what = "nothing in range" if t is None else f"{t[0]} #{t[1]}"
        if key == "f":
            done = press_f(world, world.player)
            return f"F pressed (target: {what}): " + ("disposed." if done else "nothing to dispose.")
        if key == "t":
            done = perks.use_heavens_tp(world, world.player, source="T")
            return "T pressed: teleported to the Music Room." if done else "T pressed: nothing happened (not owned or refused)."
        if key == "b":
            from mortui.systems import bob
            done = bob.use(world, world.player, source="B")
            return "B pressed: Bob wall built." if done else "B pressed: nothing happened (not owned, on cooldown or no space)."
        world.interact.press_queued = True
        return f"E pressed for one step (target now: {what})."

    reg.add("press", press, args=[Arg("key", CHOICE, optional=True, default="e", choices=["e", "f", "t", "b"])],
            help="test tool: press E once (doors, armor, chest, power switch, clue note, perk stations and the side "
                 "panel's Buy; hold-E repair needs 'use on'), F (dispose chest weapon), T (Heaven's TP), or B (Bob wall)",
            example="press b")
