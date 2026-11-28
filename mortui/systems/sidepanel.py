"""Non-pausing side panels (doc 10 §1, doc 12 C1, C4). Pure module: no pygame.

The perk stations (slice 20: the station view + the replace screen), the Upgrade Machine (slice 21,
systems/machines.py), the Specialis Machine (slice 23, systems/machines.py) and Rota Fortunae (slice 23,
systems/gamble.py). The panel's state lives in the WORLD (`world.panel`), so the E key, commands, scenarios and the
UI layer (ui/panels.py) all go through these plain functions:
    open(world, kind, station)   E at the station (systems/interact.py)
    close(world, why)            Esc, walking away, bought, the player died, a command
    select(world, p, i)          1 / 2 / 3 / Q (i = 0..3) or a click on a row: what E then confirms
    confirm(world, p)            E (key-down only, systems/interact.py) or the Buy button
    adjust(world, p, steps)      -/+ or the mouse wheel (Rota Fortunae: the bet)
    update(world, p)             every step: leaving INTERACT_RADIUS + MENU_CLOSE_MARGIN closes it
Rules (doc 10 §1): the game keeps running; the player moves (WASD) but can't shoot or swing (weapons.update asks
`blocks_weapons`); the mouse belongs to the panel; E buys on key-down only, so holding E from opening never buys;
taking damage doesn't close it.
"""

from __future__ import annotations

import balance

KINDS = ("perk", "upgrade", "specialis", "rota")   # slice 20 perks, 21 the Upgrade Machine, 23 Specialis + Rota


class SidePanel:
    def __init__(self):
        self.kind: str | None = None             # None = closed
        self.station: int | None = None          # the map object it belongs to
        self.view = "station"                    # perk: "station" | "replace" | "sacrifice"
        self.selected = 0
        self.detail: int | None = None           # upgrade: the track square being read (None = the next one)
        self.pending_replace: str | None = None  # perk: chosen perk to give up while choosing a gun for Sacrifice
        self.opened_at = -1.0
        self.closed_at = -1.0
        self.last_close = ""                     # why the last one closed (panel / log)
        self.opened = 0                          # how many times a panel opened (panel)

    @property
    def open(self) -> bool:
        return self.kind is not None

    def debug_info(self, now: float) -> str:
        if not self.open:
            return f"closed" + (f" ({self.last_close} {now - self.closed_at:.1f} s ago)" if self.last_close else "")
        return (f"{self.kind} #{self.station} · {self.view} · selected {self.selected + 1} · open "
                f"{now - self.opened_at:.1f} s")


def _obj(world, kind: str, station: int):
    if kind == "perk":
        return world.perk_stations.get(station)
    if kind == "upgrade":
        return world.upgrade_machines.get(station)
    if kind == "specialis":
        return world.specialis_machines.get(station)
    if kind == "rota":
        return world.rota_machines.get(station)
    return None


def distance(world, p) -> float | None:
    """Distance from the player to the open panel's station (None when closed)."""
    sp = world.panel
    if not sp.open or p is None:
        return None
    from mortui.systems import perks
    obj = _obj(world, sp.kind, sp.station)
    return None if obj is None else perks.distance(obj, p.x, p.y)


def close_range() -> float:
    return balance.INTERACT_RADIUS + balance.MENU_CLOSE_MARGIN


def open(world, kind: str, station: int) -> None:
    if kind not in KINDS:
        raise ValueError(f"unknown side panel {kind!r}")
    sp = world.panel
    if sp.open and (sp.kind, sp.station) == (kind, station):
        return
    sp.kind, sp.station, sp.view, sp.selected, sp.detail = kind, station, "station", 0, None
    sp.pending_replace = None
    if kind == "upgrade" and world.player is not None:
        from mortui.systems import machines
        sp.selected = machines.start_index(world.player)       # starts on the weapon in your hands (doc 10 §2)
    sp.opened_at = world.time
    sp.opened += 1
    world.emit("panel", f"{kind} panel #{station} open", what="open", panel=kind, station=station)


def close(world, why: str) -> None:
    sp = world.panel
    if not sp.open:
        return
    kind, station = sp.kind, sp.station
    sp.kind, sp.station, sp.view, sp.selected, sp.detail = None, None, "station", 0, None
    sp.pending_replace = None
    sp.closed_at = world.time
    sp.last_close = why
    world.emit("panel", f"{kind} panel #{station} closed ({why})", what="close", panel=kind, station=station, why=why)


def set_view(world, view: str) -> None:
    sp = world.panel
    if sp.open and sp.view != view:
        sp.view, sp.selected = view, 0
        world.emit("panel", f"{sp.kind} panel #{sp.station}: {view} view", what="view", panel=sp.kind, view=view)


def choices(world, p) -> list[str]:
    sp = world.panel
    if sp.kind == "perk":
        from mortui.systems import perks
        return perks.panel_choices(world, p)
    if sp.kind == "upgrade":
        from mortui.systems import machines
        return machines.panel_choices(world, p)
    if sp.kind == "specialis":
        from mortui.systems import machines
        return machines.specialis_choices(world, p)
    if sp.kind == "rota":
        from mortui.systems import gamble
        return gamble.panel_choices(world, p)
    return []


def select(world, p, index: int) -> str | None:
    """1 / 2 / 3 / Q inside the panel (instead of switching weapons). Returns what is selected, None if nothing is
    there (the selection stays)."""
    sp = world.panel
    if not sp.open:
        return None
    if sp.kind == "rota":                         # 1 / 2 wheel, 3 color, Q Max: actions, not a highlighted row
        from mortui.systems import gamble
        return gamble.panel_select(world, p, index)
    got = choices(world, p)
    if not 0 <= index < len(got) or got[index] is None:
        return None
    if sp.selected != index:
        sp.selected = index
        sp.detail = None
        world.emit("panel", f"{sp.kind} panel: selected {index + 1} ({got[index]})", what="select", index=index,
                   choice=got[index])
    return got[index]


def confirm(world, p) -> bool:
    """E (key-down) or the Buy button: the panel's action. Returns True if something was bought."""
    sp = world.panel
    if not sp.open or p is None or p.dead:
        return False
    if sp.kind == "perk":
        from mortui.systems import perks
        return perks.panel_confirm(world, p)
    if sp.kind == "upgrade":
        from mortui.systems import machines
        return machines.panel_confirm(world, p)
    if sp.kind == "specialis":
        from mortui.systems import machines
        return machines.specialis_confirm(world, p)
    if sp.kind == "rota":
        from mortui.systems import gamble
        return gamble.panel_confirm(world, p)
    return False


def adjust(world, p, steps: int) -> bool:
    """-/+ and the mouse wheel inside the panel: the Rota Fortunae bet. False where it means nothing."""
    sp = world.panel
    if not sp.open or sp.kind != "rota" or not steps:
        return False
    from mortui.systems import gamble
    gamble.change_bet(world, steps)
    return True


def blocks_weapons(world) -> bool:
    """While a side panel is open the player can't shoot or swing (doc 10 §1)."""
    sp = getattr(world, "panel", None)
    return sp is not None and sp.open


def update(world, p) -> None:
    """Every game step: walking out of range (+ the margin) or dying closes it."""
    sp = world.panel
    if not sp.open:
        return
    if p is None or p.dead:
        close(world, "player dead")
        return
    d = distance(world, p)
    if d is None:
        close(world, "station gone")
    elif d > close_range() + balance.TIME_EPSILON:
        close(world, "walked away")
