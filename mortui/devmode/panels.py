"""Dev panels (doc 13 §6.3) and the on-screen event log tail (doc 13 §6.4). Test mode only. Read only.

Panels are text blocks on the LEFT side. F4 shows / hides them all; `panel <name> [on|off]` one of them.
Each panel is a function app -> dict (label -> value) or list of lines. Slices add their own panels
(`player`, `weapons`, `round`...) to PANELS (static names, so scenarios can be checked without a game).
The log tail shows the last DEV_LOG_TAIL events under the panels: `log on|off`, `log filter <kinds>`.
"""

from __future__ import annotations

from collections import deque

import pygame

import balance
from mortui.core.commands import ONOFF, REST, Arg, CommandError
from mortui.core.events import KINDS, Event


class Panels:
    def __init__(self, app):
        self.app = app
        self.funcs: dict[str, callable] = {}
        self.on: set[str] = set()
        for name, fn in PANELS.items():
            self.add(name, fn)
        self.all_on = True
        self.log_on = True
        self.log_kinds: set[str] | None = None            # None = every kind
        self.tail: deque[Event] = deque(maxlen=balance.DEV_LOG_TAIL)
        app.events.subscribe(self._on_event)

    def add(self, name: str, fn) -> None:
        self.funcs[name] = fn
        if name in balance.DEV_PANELS_DEFAULT:
            self.on.add(name)

    def _on_event(self, ev: Event) -> None:
        if self.tail.maxlen != balance.DEV_LOG_TAIL:
            self.tail = deque(self.tail, maxlen=balance.DEV_LOG_TAIL)
        if self.log_kinds is None or ev.kind in self.log_kinds:
            self.tail.append(ev)

    # ---- drawing ---------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface, top: int) -> None:
        m = balance.DEV_TEXT_MARGIN
        x, y = m, top
        width = balance.DEV_PANEL_WIDTH
        if self.all_on:
            for name in self.funcs:
                if name not in self.on:
                    continue
                try:
                    content = self.funcs[name](self.app)
                except Exception as e:  # noqa: BLE001 - a broken panel must not crash the game
                    content = [f"panel error: {e}"]
                lines = [f"{k}: {v}" for k, v in content.items()] if isinstance(content, dict) else list(content)
                y = self._box(target, x, y, width, name, lines) + m
        if self.log_on and self.tail:
            lines = [ev.short() for ev in self.tail]
            self._box(target, x, y, width * 2, "log", lines, errors=[ev.kind == "error" for ev in self.tail])

    def _box(self, target, x, y, width, title, lines, errors=None) -> int:
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        font = assets.font("ui", size)
        lh = font.get_linesize()
        h = lh * (len(lines) + 1) + m
        panel = pygame.Surface((width, h), pygame.SRCALPHA)
        panel.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(panel, (x, y))
        blits = [(assets.text("ui", size, title, balance.COLOR_DEV_PANEL_TITLE), (x + m, y + m // 2))]
        yy = y + m // 2 + lh
        for i, line in enumerate(lines):
            color = balance.COLOR_DEV_ERROR if errors and errors[i] else balance.COLOR_DEV_LOG
            text = _fit(font, line, width - 2 * m)
            if text:
                blits.append((assets.text("ui", size, text, color), (x + m, yy)))
            yy += lh
        target.fblits(blits)
        return y + h


def _fit(font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def _clock_panel(app) -> dict:
    info = dict(app.clock.debug_info())
    dev = app.dev
    if dev is not None:
        info["frame work"] = f"{dev.work_ms:.1f} ms"
    info["input to"] = app.input.owner_name()
    info["inputs eaten"] = app.input.eaten
    return info


def _match_panel(app) -> dict:
    scene = app.scene
    world = getattr(scene, "world", None)
    if world is None:
        return {"match": "none"}
    sc = getattr(scene, "scenario_info", None)
    info = {"scenario": sc.id if sc else "-", "seed": world.seed, "difficulty": world.difficulty,
            "commands since load": len(app.commands_since_load)}
    forced = world.rng.forced_list()
    info["forced results"] = "; ".join(forced) if forced else "-"
    info["save"] = "in memory" if app.save.in_memory else "save.json"
    return info


# name -> fn(app). The order here is the order on screen.
PANELS = {"clock": _clock_panel, "match": _match_panel}


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def panel_names(ctx):
        dev = getattr(ctx, "dev", None)
        return list(dev.panels.funcs) if dev is not None else list(PANELS)

    def panel(ctx, name, state=None):
        p = ctx.require_dev().panels
        on = (name not in p.on) if state is None else state == "on"
        (p.on.add if on else p.on.discard)(name)
        extra = "" if p.all_on else " (all panels are hidden: F4 / 'panels on')"
        return f"Panel {name} {'on' if on else 'off'}.{extra}"

    def panel_list(ctx):
        p = ctx.require_dev().panels
        return [f"{n}: {'on' if n in p.on else 'off'}" for n in p.funcs]

    def panels(ctx, state=None):
        p = ctx.require_dev().panels
        p.all_on = (not p.all_on) if state is None else state == "on"
        return f"Panels {'shown' if p.all_on else 'hidden'}."

    def log(ctx, state=None):
        p = ctx.require_dev().panels
        p.log_on = (not p.log_on) if state is None else state == "on"
        return f"Event log on screen {'on' if p.log_on else 'off'} (the log file always gets everything)."

    def log_filter(ctx, kinds):
        p = ctx.require_dev().panels
        words = kinds.replace(",", " ").split()
        if words == ["all"]:
            p.log_kinds = None
            return "Event log shows every kind."
        bad = [w for w in words if w not in KINDS]
        if bad:
            from mortui.core.commands import did_you_mean
            raise CommandError(did_you_mean(bad[0], list(KINDS) + ["all"], "event kind"))
        p.log_kinds = set(words)
        p.tail = deque((ev for ev in ctx.events.recent if ev.kind in p.log_kinds), maxlen=balance.DEV_LOG_TAIL)
        return f"Event log shows: {', '.join(sorted(p.log_kinds))}."

    reg.add("panel", panel, args=[Arg("name", "choice", choices=panel_names, what="panel"),
                                  Arg("state", ONOFF, optional=True)],
            help="show / hide one panel (no state = toggle)", example="panel clock off")
    reg.add("panel list", panel_list, help="every panel and whether it's on")
    reg.add("panels", panels, args=[Arg("state", ONOFF, optional=True)],
            help="show / hide all panels (F4)")
    reg.add("log", log, args=[Arg("state", ONOFF, optional=True)],
            help="event log tail on screen on / off")
    reg.add("log filter", log_filter,
            args=[Arg("kinds", REST, choices=lambda ctx: list(KINDS) + ["all"],
                      help=f"one or more of: {', '.join(KINDS)}, or all")],
            help="which event kinds the on-screen log shows", example="log filter cmd error")
