"""Presentation mode (slice 25, plan §6 slice 25: the design agreed with the user).

Main menu -> Presentation -> the part list -> a part's slide list -> a slide. A slide is a scenario
(core/presentation.py turns it into one) loaded through the SAME loader as test mode: checked, a fresh match,
its setup run (ALWAYS adds `buddha on`). There is no second copy of any rule.

While it runs (from the Presentation button until Back to the main page):
- the dev layer is on (§9 #8): created here outside test mode, every diagnostic hidden (F10 state), the console
  (~) available; dev/scenarios.py is read so base scenarios and dev keys work;
- the save is an in-memory copy (your settings kept), so nothing a slide does reaches save.json;
- leaving puts back the real save and, outside test mode, removes the dev layer again: normal Play never has it.

Inside a slide (the `SlideControls` input layer, under the console + dev keys, above every menu): PageDown /
PageUp or the ◀ ▶ buttons at the top go to the next / previous slide of the part (clamped, a click there never
fires), Backspace reloads it and Esc goes back to the slide list; both only when no menu or side panel is open
(their own Esc / Backspace come first). Arrow keys stay movement.

Waves (the rework of 2026-11-29): a slide with `waves` gets a runner for its match scene (`update`, at the start of
every frame): the first group at once, then one every `wave_every` GAME seconds (paused time doesn't count), in
turn; a wave due while PRESENT_WAVE_CAP creatures or more are alive is skipped. The lines run through the console
path (`run_command`), like a scenario's setup. A new scene (reload, next slide, the menu) drops the runner.
`waves off` / `waves on` / `waves now` (the next group at once, skipping the timer and the cap) in the console.
"""

from __future__ import annotations

import copy

import pygame

import balance
from mortui import audio
from mortui.core import loader, paths
from mortui.core import presentation as pres
from mortui.core import save as save_mod
from mortui.core import settings as settings_mod
from mortui.core.commands import CHOICE, INT, Arg, CommandError

_NEXT = (pygame.K_PAGEDOWN,)
_PREV = (pygame.K_PAGEUP,)


def read_file(scenario_ids=None) -> tuple[pres.Deck, list[str]]:
    """dev/presentation.py -> (deck, problems). Also used by dev/validate.py."""
    try:
        data = loader.load_data_file(paths.PRESENTATION_FILE, "dev/presentation.py")
    except loader.DataFileError as e:
        return pres.Deck([]), [f"dev/presentation.py not loaded: {e}"]
    return pres.parse(data, scenario_ids)


class SlideControls:
    """Input layer while a slide plays. Never open, always listening (only acts inside a slide)."""
    name = "present"
    modal = False
    listens_closed = True

    def __init__(self, ctrl: "Presentation"):
        self.ctrl = ctrl

    def is_open(self) -> bool:
        return False

    def handle_event(self, event) -> bool:
        ctrl = self.ctrl
        if not ctrl.in_slide():
            return False
        app = ctrl.app
        if event.type == pygame.KEYDOWN:
            if event.key in _NEXT or event.key in _PREV:
                app.input.eat_current()
                ctrl.go(1 if event.key in _NEXT else -1, source="key")
                return True
            if event.key in (pygame.K_BACKSPACE, pygame.K_ESCAPE) and ctrl.game_has_input():
                app.input.eat_current()
                if event.key == pygame.K_BACKSPACE:
                    ctrl.reset(source="key")
                else:
                    ctrl.to_menu(source="key")
                return True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = app.screen.to_internal(event.pos)
            for delta, rect in ctrl.arrow_rects():
                if rect.collidepoint(pos):
                    app.input.eat_current()              # the click never reaches the gun
                    ctrl.go(delta, source="click")
                    return True
        return False


class Presentation:
    def __init__(self, app):
        self.app = app
        self.deck = pres.Deck([])
        self.problems: list[str] = []
        self.active = False
        self.part: int | None = None              # 0-based, the part whose slides the menu shows / plays
        self.slide: int | None = None             # 0-based, the slide playing (None: in the menus)
        self.last_error = ""                      # the last slide that didn't load (shown on the slide list)
        self.owns_dev = False
        self._real_save = None
        self._prev_hidden: bool | None = None
        self.layer = SlideControls(self)
        self.loads = 0                            # slides loaded since start (panel)
        self.waves: pres.Waves | None = None      # the waves of the slide playing (None: no waves)
        self._wave_scene = None                   # the match scene `waves` belongs to

    # ---- the file ------------------------------------------------------------------------------------
    def reload(self) -> list[str]:
        """Read dev/presentation.py (base scenarios checked against the loaded dev/scenarios.py)."""
        self.deck, self.problems = read_file(set(self.app.scenarios) if self.app.scenarios else None)
        self.app.events.emit("present", f"dev/presentation.py: {len(self.deck.parts)} part(s), "
                                        f"{self.deck.slide_count()} slide(s), {len(self.problems)} problem(s)",
                             what="reload")
        dev = self.app.dev
        if dev is not None:
            for p in self.problems:
                dev.console.print(p, "error")
                self.app.events.emit("error" if self.app.test_mode else "present", p)
        return self.problems

    def lookup(self, sid: str):
        """The Scenario of a slide id (`present_<part>_<slide>`), or None (App.load_scenario asks this). A "random"
        slide gets a fresh match seed every time (the same one Play uses)."""
        where = pres.find(self.deck, sid)
        if where is None:
            return None
        try:
            return pres.slide_scenario(self.deck, *where, self.app.scenarios, fresh_seed=self.app.match_seed())
        except KeyError:
            return None

    # ---- waves ---------------------------------------------------------------------------------------
    def update(self) -> None:
        """Every frame (App.frame, before the steps): start the runner for a new slide scene, fire what's due."""
        app = self.app
        scene = app.scene
        world = getattr(scene, "world", None)
        if world is None or getattr(scene, "ending", None) is not None:
            return
        if scene is not self._wave_scene:
            self._wave_scene = scene
            self.waves = None
            where = pres.find(self.deck, getattr(scene, "scenario", None) or "")
            if where is not None:
                slide = self.deck.parts[where[0]].slides[where[1]]
                if slide.waves:
                    every = slide.wave_every if slide.wave_every is not None else balance.PRESENT_WAVE_EVERY
                    self.waves = pres.Waves(slide.waves, every, next_at=world.time)
                    app.events.emit("present", f"waves: {len(slide.waves)} group(s), every {every:g} s, cap "
                                               f"{balance.PRESENT_WAVE_CAP}", what="waves")
        if self.waves is None:
            return
        from mortui.creatures.registry import alive
        n = len(alive(world))
        group, what = pres.next_wave(self.waves, world.time, n, balance.PRESENT_WAVE_CAP)
        if what == "skip":
            app.events.emit("present", f"wave skipped: {n} alive (cap {balance.PRESENT_WAVE_CAP})", what="wave_skip")
        if group is None:
            return
        app.events.emit("present", f"wave {self.waves.fired}: group {group + 1}", what="wave", group=group + 1)
        for line in self.waves.groups[group]:
            ok, out = app.run_command(line, source="waves")
            if not ok and app.dev is not None:
                for text in out:
                    app.dev.message(text, balance.COLOR_DEV_ERROR)

    def waves_here(self) -> pres.Waves:
        if self.waves is None or self._wave_scene is not self.app.scene:
            raise CommandError("This slide has no waves.")
        return self.waves

    def scenario_ids(self) -> list[str]:
        return [pres.slide_id(pi, si) for pi, si, _s in self.deck.all_slides()]

    # ---- start / stop --------------------------------------------------------------------------------
    def start(self, source: str = "menu") -> None:
        """The Presentation button: dev layer on (hidden), in-memory save, the file read."""
        app = self.app
        if self.active:
            return
        if app.dev is None:
            from mortui.devmode.devlayer import DevLayer
            app.dev = DevLayer(app)
            self.owns_dev = True
            app.reload_dev_file()                 # base scenarios + dev keys
        self._prev_hidden = app.dev.hidden
        app.dev.hidden = True
        self._real_save = app.save
        mem = save_mod.Save()
        for key in settings_mod.keys():           # your settings stay; nothing reaches save.json
            mem.data[key] = copy.deepcopy(self._real_save.get(key))
        app.save = mem
        if self.layer not in app.input.layers:
            app.input.add_layer(self.layer, self._layer_index())
        self.active = True
        self.part = self.slide = None
        self.loads = 0
        self.last_error = ""
        self.reload()
        app.events.emit("present", f"presentation started ({source}): dev layer "
                                   f"{'created' if self.owns_dev else 'kept'}, in-memory save", what="start")

    def _layer_index(self) -> int:
        """Right under the console and the dev keys (above every menu and side panel)."""
        from mortui.devmode.devlayer import DevKeys
        layers = self.app.input.layers
        for i, layer in enumerate(layers):
            if isinstance(layer, DevKeys):
                return i + 1
        return 0

    def stop(self, source: str = "menu") -> None:
        """Back to the main page: the real save back; outside test mode the dev layer goes again."""
        app = self.app
        if not self.active:
            return
        self.active = False
        self.part = self.slide = None
        app.input.remove_layer(self.layer)
        if self._real_save is not None:
            app.save = self._real_save
            self._real_save = None
        dev = app.dev
        if self.owns_dev and dev is not None:
            app.input.remove_layer(dev.console)
            app.input.remove_layer(dev.keys)
            app.events.unsubscribe(dev.lane.on_event)
            app.events.unsubscribe(dev.overlays.on_event)
            app.events.unsubscribe(dev.panels._on_event)
            loader.remove_refresh_hook(dev._on_reload)
            app.clock.resume("console")
            pygame.key.stop_text_input()
            app.dev = None
            app.scenarios = {}
            self.owns_dev = False
        elif dev is not None and self._prev_hidden is not None:
            dev.hidden = self._prev_hidden
        self._prev_hidden = None
        app.events.emit("present", f"presentation stopped ({source})", what="stop")

    # ---- slides --------------------------------------------------------------------------------------
    def open_part(self, pi: int, source: str = "menu") -> None:
        if not 0 <= pi < len(self.deck.parts):
            raise CommandError(f"No part {pi + 1} (1-{len(self.deck.parts)}).")
        self.part = pi
        self.app.events.emit("present", f"part {pi + 1} {self.deck.parts[pi].name} ({source})", what="part",
                             part=pi + 1)

    def load_slide(self, pi: int, si: int, source: str = "menu") -> list[str]:
        """THE way a slide starts (menu buttons, PageDown / PageUp, ◀ ▶, commands): a fresh match from its scenario."""
        if not self.active:
            self.start(source)
        parts = self.deck.parts
        if not 0 <= pi < len(parts):
            raise CommandError(f"No part {pi + 1} (1-{len(parts)}).")
        if not 0 <= si < len(parts[pi].slides):
            raise CommandError(f"Part {pi + 1} ({parts[pi].name}) has slides 1-{len(parts[pi].slides)}.")
        try:
            out = self.app.load_scenario(pres.slide_id(pi, si))
        except CommandError as e:
            self.last_error = str(e)
            self.app.events.emit("present", f"slide {pi + 1}.{si + 1} not loaded: {e}", what="failed")
            raise
        self.part, self.slide = pi, si
        self.loads += 1
        self.last_error = ""
        self.app.events.emit("present", f"slide {pi + 1}.{si + 1} {parts[pi].name}: {parts[pi].slides[si].name} "
                                        f"({source})", what="slide", part=pi + 1, slide=si + 1, source=source)
        return out

    def in_slide(self) -> bool:
        """A slide's match is the scene (not a menu, the stats screen, or another scenario)."""
        if not self.active or self.part is None or self.slide is None:
            return False
        scene = self.app.scene
        return getattr(scene, "scenario", None) == pres.slide_id(self.part, self.slide) and hasattr(scene, "world")

    def game_has_input(self) -> bool:
        """No menu, task, side panel, pause menu or ending in the way (their own Esc / Backspace come first)."""
        scene = self.app.scene
        world = getattr(scene, "world", None)
        if world is None or getattr(scene, "ending", None) is not None:
            return False
        if self.app.input.modal_open() is not None:
            return False
        return not (world.panel.open or world.power.menu_open)

    def go(self, delta: int, source: str = "key") -> bool:
        """Next / previous slide of the part (clamped: nothing happens at either end). True if one loaded."""
        if self.part is None:
            return False
        count = len(self.deck.parts[self.part].slides)
        cur = self.slide if self.slide is not None else 0
        new = pres.step(cur, count, delta)
        if new == cur and self.slide is not None:
            audio.play("ui_hover")
            return False
        audio.play("ui_click")
        try:
            self.load_slide(self.part, new, source)
        except CommandError:
            self.to_menu(source)
            return False
        return True

    def reset(self, source: str = "key") -> None:
        if self.part is not None and self.slide is not None:
            audio.play("ui_click")
            self.load_slide(self.part, self.slide, source + " reset")

    def to_menu(self, source: str = "key") -> None:
        """Esc in a slide: the part's slide list."""
        audio.play("ui_click")
        self.slide = None
        self.app.open_main_menu(page="slides" if self.part is not None else "present")
        self.app.events.emit("present", f"slide list ({source})", what="menu")

    # ---- the ◀ ▶ buttons -----------------------------------------------------------------------------
    def arrow_rects(self) -> list[tuple[int, pygame.Rect]]:
        w, h = balance.PRESENT_ARROW_SIZE
        gap = balance.PRESENT_ARROW_GAP
        cx = balance.SCREEN_W // 2
        top = balance.PRESENT_ARROW_TOP
        return [(-1, pygame.Rect(cx - gap // 2 - w, top, w, h)), (1, pygame.Rect(cx + gap - gap // 2, top, w, h))]

    def draw(self, target: pygame.Surface) -> None:
        """Over the slide (after the scene): two small buttons, dimmed at the part's ends."""
        if not self.in_slide():
            return
        count = len(self.deck.parts[self.part].slides)
        _w, mouse = self.app.screen.mouse()
        for delta, rect in self.arrow_rects():
            usable = 0 <= self.slide + delta < count
            hover = usable and rect.collidepoint(mouse)
            panel = pygame.Surface(rect.size, pygame.SRCALPHA)
            fill = balance.COLOR_BUTTON_HOVER if hover else balance.COLOR_BUTTON
            panel.fill((*fill, 255 if hover else balance.PRESENT_ARROW_ALPHA))
            target.blit(panel, rect)
            border = balance.COLOR_MENU_GLOW if hover else (
                balance.COLOR_BUTTON_BORDER if usable else balance.COLOR_MENU_DISABLED)
            pygame.draw.rect(target, border, rect, balance.MENU_BORDER_PX if hover else 1)
            color = balance.COLOR_BUTTON_TEXT if usable else balance.COLOR_MENU_DISABLED
            r = rect.h * balance.PRESENT_ARROW_GLYPH
            cx, cy = rect.center
            if delta < 0:
                pts = [(cx - r, cy), (cx + r * 0.8, cy - r), (cx + r * 0.8, cy + r)]
            else:
                pts = [(cx + r, cy), (cx - r * 0.8, cy - r), (cx - r * 0.8, cy + r)]
            pygame.draw.polygon(target, color, pts)

    def debug_info(self) -> dict:
        info = {"active": self.active, "dev layer": ("created" if self.owns_dev else "kept") if self.active else "-",
                "parts": len(self.deck.parts), "slides": self.deck.slide_count(), "problems": len(self.problems),
                "loads": self.loads}
        if self.waves is not None and self._wave_scene is self.app.scene:
            w = self.waves
            info["waves"] = (f"{'on' if w.on else 'off'}, next group {w.index + 1}/{len(w.groups)}, every {w.every:g} s,"
                             f" fired {w.fired}, skipped {w.skipped}")
        if self.part is not None:
            part = self.deck.parts[self.part]
            info["part"] = f"{self.part + 1} {part.name}"
            if self.slide is not None:
                info["slide"] = f"{self.slide + 1}/{len(part.slides)} {part.slides[self.slide].name}"
        info["in slide"] = self.in_slide()
        info["save"] = "in memory" if self.app.save.in_memory else "save.json"
        if self.last_error:
            info["last error"] = self.last_error
        return info


# ---- commands --------------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def ctrl_of(ctx) -> Presentation:
        return ctx.presentation

    def show(ctx):
        return [f"{k}: {v}" for k, v in ctrl_of(ctx).debug_info().items()]

    def start(ctx):
        c = ctrl_of(ctx)
        c.start("command")
        ctx.open_main_menu(page="present")
        return f"Presentation: {len(c.deck.parts)} part(s), {c.deck.slide_count()} slide(s) (the part list is open)."

    def stop(ctx):
        c = ctrl_of(ctx)
        if not c.active:
            return "The presentation isn't running."
        c.stop("command")
        ctx.open_main_menu()
        return "Presentation stopped: the main menu."

    def list_(ctx):
        c = ctrl_of(ctx)
        if not c.active and not c.deck.parts:
            c.deck, c.problems = read_file(set(ctx.scenarios) if ctx.scenarios else None)
        lines = []
        for pi, part in enumerate(c.deck.parts):
            lines.append(f"{pi + 1}. {part.name} ({len(part.slides)} slides)")
            for si, slide in enumerate(part.slides):
                base = f" [scenario {slide.scenario}]" if slide.scenario else ""
                lines.append(f"   {si + 1}. {slide.name}{base} -> {pres.slide_id(pi, si)}")
        lines += [f"problem: {p}" for p in c.problems]
        return lines or ["No parts in dev/presentation.py."]

    def part(ctx, n):
        c = ctrl_of(ctx)
        if not c.active:
            c.start("command")
        c.open_part(n - 1, "command")
        ctx.open_main_menu(page="slides")
        return f"Part {n}: {c.deck.parts[n - 1].name} (its slide list is open)."

    def slide(ctx, part_n, slide_n):
        c = ctrl_of(ctx)
        out = c.load_slide(part_n - 1, slide_n - 1, "command")
        return [f"Slide {part_n}.{slide_n}: {c.deck.parts[part_n - 1].slides[slide_n - 1].name}"] + out[:1]

    def need_slide(ctx) -> Presentation:
        c = ctrl_of(ctx)
        if not c.in_slide():
            raise CommandError("No slide is playing ('present slide <part> <n>').")
        return c

    def next_(ctx):
        c = need_slide(ctx)
        return f"Slide {c.slide + 1}." if c.go(1, "command") else "Already the last slide of this part."

    def prev(ctx):
        c = need_slide(ctx)
        return f"Slide {c.slide + 1}." if c.go(-1, "command") else "Already the first slide of this part."

    def reset(ctx):
        c = need_slide(ctx)
        c.reset("command")
        return f"Slide {c.part + 1}.{c.slide + 1} loaded again."

    def menu(ctx):
        c = need_slide(ctx)
        c.to_menu("command")
        return "The part's slide list."

    def reload_(ctx):
        c = ctrl_of(ctx)
        problems = c.reload()
        return [f"dev/presentation.py reloaded: {len(c.deck.parts)} part(s), {c.deck.slide_count()} slide(s)."] + \
               [f"problem: {p}" for p in problems]

    def expect(ctx, what, value):
        c = ctrl_of(ctx)
        got = {"active": "on" if c.active else "off",
               "part": str(c.part + 1) if c.part is not None else "-",
               "slide": str(c.slide + 1) if c.slide is not None and c.in_slide() else "-",
               "dev": "on" if ctx.dev is not None else "off",
               "hidden": "on" if ctx.dev is not None and ctx.dev.hidden else "off",
               "save": "memory" if ctx.save.in_memory else "file",
               "scene": type(ctx.scene).__name__ if ctx.scene is not None else "-",
               "waves": (f"{c.waves.fired}{'' if c.waves.on else '-off'}"
                         if c.waves is not None and c._wave_scene is ctx.scene else "-")}[what]
        if got != value:
            ctx.emit("error", f"present expect {what} {value}: got {got}")
            raise CommandError(f"present expect {what}: wanted {value}, got {got}")
        return f"present {what} = {got}: ok"

    def pos(v):
        return None if v >= 1 else "must be 1 or more"

    def waves(ctx, state=None):
        c = ctrl_of(ctx)
        w = c.waves_here()
        world = ctx.require_world()
        if state == "now":
            w.force = True                       # fired at the start of the next frame (even over the cap / off)
            ctx.emit("present", "waves now (command)", what="waves")
            return (f"Wave group {w.index + 1} comes now (skips the timer); "
                    + (f"then every {w.every:g} s." if w.on else "waves stay off after it."))
        if state is not None:
            w.on = state == "on"
            if w.on:
                w.next_at = min(w.next_at, world.time + w.every)
            ctx.emit("present", f"waves {state} (command)", what="waves")
        left = max(0.0, w.next_at - world.time)
        return (f"Waves {'on' if w.on else 'off'}: next group {w.index + 1}/{len(w.groups)} "
                + (f"in {left:.1f} s" if w.on else "when they're back on")
                + f", every {w.every:g} s, skipped when {balance.PRESENT_WAVE_CAP}+ are alive; "
                  f"fired {w.fired}, skipped {w.skipped}.")

    reg.add("present", show, help="presentation state: part, slide, dev layer, save, problems")
    reg.add("present start", start, help="start the presentation (dev layer hidden, in-memory save): the part list")
    reg.add("present stop", stop, help="end the presentation: the real save back, the main menu")
    reg.add("present list", list_, help="every part and slide of dev/presentation.py (with their scenario ids)")
    reg.add("present part", part, args=[Arg("n", INT, check=pos)], help="open a part's slide list (1-based)",
            example="present part 2")
    reg.add("present slide", slide, args=[Arg("part_n", INT, check=pos), Arg("slide_n", INT, check=pos)],
            help="load a slide from scratch (part, slide; 1-based)", example="present slide 2 3")
    reg.add("present next", next_, help="next slide of the part (PageDown, the right button)")
    reg.add("present prev", prev, help="previous slide of the part (PageUp, the left button)")
    reg.add("present reset", reset, help="load the slide again (Backspace)")
    reg.add("present menu", menu, help="back to the part's slide list (Esc)")
    reg.add("reload presentation", reload_, help="read dev/presentation.py again")
    reg.add("waves", waves, args=[Arg("state", CHOICE, optional=True, choices=["on", "off", "now"])],
            help="the slide's creature waves: show, stop (off), go on (on), or the next group right away, skipping the "
                 "timer and the cap (now)",
            example="waves off")
    reg.add("present expect", expect,
            args=[Arg("what", CHOICE, choices=["active", "part", "slide", "dev", "hidden", "save", "scene", "waves"],
                      what="value"),
                  Arg("value", "str")],
            help="automation: fail the run unless the presentation value matches", example="present expect slide 2")
