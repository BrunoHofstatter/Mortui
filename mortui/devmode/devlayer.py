"""The dev layer (test mode only, doc 13): console, panels + event log tail, dev keys, overlays, watermark,
FPS, and short messages for dev-key results. F10 (`hideall`) hides every diagnostic (overlays, panels,
log tail, watermark, FPS, messages) to see exactly what the player sees; the console still opens.

Input: the console is the top input layer (modal while open); the dev keys come right after it, so
they work whenever the console is closed. Each dev key runs a COMMAND LINE from dev/scenarios.py ->
DEV_KEYS through the same registry as the console (doc 13 §4).
"""

from __future__ import annotations

import time

import pygame

import balance
from mortui.core import loader
from mortui.core.commands import ONOFF, Arg
from mortui.devmode.console import OK, Console
from mortui.devmode.inspector import Inspector
from mortui.devmode.lane import Lane
from mortui.devmode.overlays import Overlays
from mortui.devmode.panels import Panels
from mortui.devmode.perf import Perf

_MODS = {"shift": pygame.KMOD_SHIFT, "ctrl": pygame.KMOD_CTRL, "alt": pygame.KMOD_ALT}


def parse_key(name: str) -> tuple[int, frozenset[str]]:
    """'shift+F5' -> (K_F5, {'shift'}). Raises ValueError for an unknown key or modifier."""
    *mods, key = [p.strip() for p in name.split("+")] if name.strip() != "+" else ["+"]
    for mod in mods:
        if mod.lower() not in _MODS:
            raise ValueError(f"unknown modifier '{mod}' (use shift, ctrl, alt)")
    try:
        code = pygame.key.key_code(key)
    except ValueError:
        raise ValueError(f"unknown key '{key}'") from None
    return code, frozenset(m.lower() for m in mods)


def check_keys(keys, registry, ctx) -> tuple[dict, list[str]]:
    """DEV_KEYS -> (bindings, problems). Also used by dev/validate.py (with ctx=None)."""
    if not isinstance(keys, dict):
        return {}, ["dev/scenarios.py: DEV_KEYS must be a dict of key name -> command line"]
    bindings, problems = {}, []
    for name, line in keys.items():
        try:
            code, mods = parse_key(str(name))
        except ValueError as e:
            problems.append(f"DEV_KEYS[{name!r}]: {e}")
            continue
        if code in (pygame.K_F1,) or pygame.key.name(code) in ("`", "~"):
            problems.append(f"DEV_KEYS[{name!r}]: that key opens the console")
            continue
        err = registry.check(str(line), ctx) if isinstance(line, str) else "must be a command line (text)"
        if err:
            problems.append(f"DEV_KEYS[{name!r}] = {line!r}: {err}")
            continue
        if (code, mods) in bindings:
            problems.append(f"DEV_KEYS[{name!r}]: the same key is bound twice")
            continue
        bindings[(code, mods)] = (str(name), line)
    return bindings, problems


class DevKeys:
    """Input layer: dev keys -> command lines. Never open, always listening."""
    name = "devkeys"
    modal = False
    listens_closed = True

    def __init__(self, dev):
        self.dev = dev
        self.bindings: dict[tuple[int, frozenset], tuple[str, str]] = {}   # -> (key name, command line)

    def is_open(self) -> bool:
        return False

    def load(self, app, keys) -> list[str]:
        """Bind DEV_KEYS (from dev/scenarios.py). Returns problems; bad keys are skipped, the rest bind."""
        bindings, problems = check_keys(keys, app.commands, app)
        self.bindings = bindings
        return problems

    def handle_event(self, event) -> bool:
        if event.type != pygame.KEYDOWN:
            return False
        held = frozenset(m for m, flag in _MODS.items() if event.mod & flag)
        hit = self.bindings.get((event.key, held))
        if hit is None:
            return False
        name, line = hit
        self.dev.run_key(name, line)
        return True


class DevLayer:
    def __init__(self, app):
        self.app = app
        self.messages: list[tuple[str, tuple, float]] = []   # (text, color, real time it ends)
        self.fps = 0.0
        self.work_ms = 0.0
        self.hidden = False                                  # F10: every diagnostic hidden
        app.assets.font("ui", balance.FONT_SIZE_DEV)        # load now, not on the first frame
        self.console = Console(app)
        self.panels = Panels(app)
        self.overlays = Overlays(app)
        self.lane = Lane()                                   # firing-lane numbers (doc 13 §13.5)
        self.inspector = Inspector(app)                      # middle click (doc 13 §6.2)
        self.perf = Perf(app)                                # F2 (doc 13 §10)
        app.events.subscribe(self.lane.on_event, kinds=("hit", "weapon"))
        app.events.subscribe(self.overlays.on_event, kinds=("hit", "weapon", "projectile"))
        self.keys = DevKeys(self)
        app.input.add_layer(self.console, 0)
        app.input.add_layer(self.keys, 1)
        self.console.print("Mortui test console. 'help' lists commands, Tab completes, Esc closes.", OK)
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        """F5: values copied at start."""
        if "DEV_CONSOLE_FREEZE" in changed:
            self.console.set_freeze(balance.DEV_CONSOLE_FREEZE)
        if "DEV_PANELS_DEFAULT" in changed:
            self.panels.on = {n for n in self.panels.funcs if n in balance.DEV_PANELS_DEFAULT}
        if any(n.startswith("OVERLAY_") or n in ("TILE_PX", "CHUNK_TILES") for n in changed):
            self.overlays.clear_caches()

    def on_match_start(self) -> None:
        """A fresh match: nothing of the old one's measurements survives."""
        self.lane.reset()
        self.overlays.clear_traces()
        self.overlays.clear_caches()
        self.inspector.target = None
        self.perf.reset_match()

    def load_keys(self, keys) -> list[str]:
        problems = self.keys.load(self.app, keys)
        for p in problems:
            self.problem(p)
        return problems

    def world_overlay_drawer(self, scene):
        """The renderer's `overlays` callable for this frame, or None (nothing on, or F10)."""
        if self.hidden or not self.overlays.on:
            return None
        return lambda target, cam: self.overlays.draw_world(target, cam, scene)

    def problem(self, text: str) -> None:
        """A startup / reload problem: console (red), event log, and a message on screen."""
        self.console.print(text, "error")
        self.app.events.emit("error", text)
        self.message(text, balance.COLOR_DEV_ERROR)

    def run_key(self, name: str, line: str) -> None:
        ok, out = self.app.run_command(line, source=f"key {name}")
        self.console.print(f"> {line}   [{name}]", "echo")
        for text in out:
            self.console.print(text, "out" if ok else "error")
            self.message(text, balance.COLOR_DEV_OK if ok else balance.COLOR_DEV_ERROR)

    def message(self, text: str, color) -> None:
        self.messages.append((text, tuple(color), time.perf_counter() + balance.DEV_MESSAGE_TIME))

    # ---- per frame -------------------------------------------------------------------------------
    def frame_stats(self, real_dt: float, work_s: float) -> None:
        a = balance.DEV_FPS_SMOOTHING
        if real_dt > 0:
            self.fps = (1 - a) * self.fps + a * (1.0 / real_dt) if self.fps else 1.0 / real_dt
        self.work_ms = (1 - a) * self.work_ms + a * work_s * 1000.0

    def draw(self, target: pygame.Surface) -> None:
        if self.hidden:
            self.console.draw(target)
            return
        self.overlays.draw_screen(target)
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        sw = target.get_width()

        scene = self.app.scene
        world = getattr(scene, "world", None)
        scenario = getattr(scene, "scenario", "-")
        seed = f" · seed {world.seed} · {world.difficulty}" if world is not None else ""
        mark = assets.text("ui", size, f"TEST{seed} · {scenario}", balance.COLOR_DEV_TEXT)
        target.blit(mark, mark.get_rect(midtop=(sw // 2, m // 2)))

        lines = [f"FPS {self.fps:4.0f}  ·  {self.work_ms:4.1f} ms"]
        if scene is not None:
            lines += [f"{k}: {v}" for k, v in scene.debug_info().items()]
        # Under the minimap + room name when a match is running (doc 13 §10)
        y = m
        if getattr(scene, "minimap", None) is not None:
            y = balance.HUD_MARGIN + balance.MINIMAP_SIZE + assets.font("ui", balance.FONT_SIZE_MINIMAP_ROOM).get_linesize() + 10
            below = getattr(scene, "right_column_bottom", None)    # under the clue panel when it shows (slice 19)
            if below:
                y = max(y, below + 6)
        for line in lines:
            surf = assets.text("ui", size, line, balance.COLOR_DEV_TEXT)
            target.blit(surf, surf.get_rect(topright=(sw - m, y)))
            y += surf.get_height()
        self.perf.draw(target, y + m)
        if scene is not None:
            self.inspector.draw(target, scene)

        top = m + mark.get_height() + m
        panel_top = top + assets.font("title", balance.FONT_SIZE_TITLE).get_linesize()
        if world is not None:
            panel_top = max(panel_top, balance.HUD_MARGIN + balance.FONT_SIZE_ROUND + balance.FONT_SIZE_COINS + 18)
        self.panels.draw(target, panel_top)

        now = time.perf_counter()
        self.messages = [msg for msg in self.messages if msg[2] > now]
        y = top
        for text, color, _end in self.messages:
            surf = assets.text("ui", size, text, color)
            box = surf.get_rect(midtop=(sw // 2, y)).inflate(m * 2, m)
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            panel.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
            target.blit(panel, box)
            target.blit(surf, surf.get_rect(center=box.center))
            y += box.height + m // 2

        self.console.draw(target)


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def hideall(ctx, state=None):
        dev = ctx.require_dev()
        dev.hidden = (not dev.hidden) if state is None else state == "on"
        if dev.hidden:
            return "Every diagnostic hidden: you see what the player sees (F10 again to show them)."
        return "Diagnostics shown."

    reg.add("hideall", hideall, args=[Arg("state", ONOFF, optional=True)],
            help="hide every overlay, panel, the watermark and the log tail (F10)", example="hideall")
