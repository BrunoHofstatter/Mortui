"""App: window, main loop, clocks, input router, command registry, event bus, scene stack (plan §2.1-§2.2).

One frame:  events -> input router (console > dev keys > [menus later] > scene)
            -> clock.advance(real dt) -> scene.update(step) per game step (none while paused)
            -> scene.update_view(real dt) (camera, works while frozen) -> draw -> dev layer -> present.
The command registry is always present (scenarios, presentation and test mode use it); the console,
dev keys, panels and the log file only exist in test mode.
"""

from __future__ import annotations

import time
import traceback

import pygame

import balance
from mortui import audio
from mortui.core import clock as clock_mod
from mortui.core import loader, paths
from mortui.core import rng as rng_mod
from mortui.core.clock import Clocks
from mortui.core.commands import INT, Arg, CommandError, Registry
from mortui.core.events import EventBus, LogFile
from mortui.core.input import InputRouter
from mortui.data import texts
from mortui.render.assets import Assets
from mortui.render.screen import Screen


class SceneLayer:
    """Input layer for the top scene (the game). Lowest priority."""
    name = "game"
    modal = False
    listens_closed = True

    def __init__(self, app):
        self.app = app

    def is_open(self) -> bool:
        return False

    def handle_event(self, event) -> bool:
        scene = self.app.scene
        return bool(scene is not None and scene.handle_event(event))


class App:
    def __init__(self, test_mode: bool = False, seed: int | None = None, scenario: str = "sandbox"):
        pygame.init()
        self.test_mode = test_mode
        self.seed_override = seed
        self.screen = Screen(texts.GAME_TITLE)
        self.assets = Assets()
        self.frame_clock = pygame.time.Clock()
        self.clock = Clocks()
        self.events = EventBus(lambda: self.clock.game_time)
        self.input = InputRouter()
        self.commands = Registry()
        self.scenes: list = []
        self.running = True
        self.frame_count = 0
        self.log_file: LogFile | None = None
        self.dev = None
        pygame.key.stop_text_input()           # text input only while the console is open

        self._register_commands()
        self.input.add_layer(SceneLayer(self))
        if test_mode:
            self.log_file = LogFile(paths.LOG_DIR)
            self.events.subscribe(self.log_file.write)
            from mortui.devmode.devlayer import DevLayer
            self.dev = DevLayer(self)
            for problem in self.screen.problems:
                self.dev.problem(problem)
            self.dev.load_keys()

        from mortui.scenes.match import MatchScene
        self.push(MatchScene(self, scenario=scenario, seed=self.match_seed()))

    def match_seed(self) -> int:
        """--seed, else the test default, else a fresh one (normal play; no global random)."""
        if self.seed_override is not None:
            return self.seed_override
        if self.test_mode:
            return balance.DEV_DEFAULT_SEED
        return time.time_ns() % 1_000_000_000

    # ---- commands --------------------------------------------------------------------------------
    def _register_commands(self) -> None:
        from mortui.devmode import console, panels
        from mortui.scenes import match
        reg = self.commands
        clock_mod.register_commands(reg)
        rng_mod.register_commands(reg)
        console.register_commands(reg)
        panels.register_commands(reg)
        match.register_commands(reg)
        register_app_commands(reg)

    def run_command(self, line: str, source: str = "console") -> tuple[bool, list[str]]:
        """Check, then run a command line. Returns (ok, output lines). Never raises; logs a `cmd` event."""
        try:
            out = self.commands.run(line, self)
        except CommandError as e:
            self.events.emit("cmd", f"{source}: {line}  -> FAILED: {e}", source=source, line=line, ok=False)
            return False, [str(e)]
        except Exception as e:  # noqa: BLE001 - a broken command must not crash the game
            self.events.emit("error", f"command crashed: {line}\n{traceback.format_exc()}")
            return False, [f"Command crashed: {type(e).__name__}: {e} (details in the log file)"]
        summary = f"  -> {out[0]}" if out else ""
        self.events.emit("cmd", f"{source}: {line}{summary}", source=source, line=line, ok=True)
        return True, out

    # Command context helpers (commands get the App as ctx).
    def emit(self, kind: str, text: str, **data):
        return self.events.emit(kind, text, **data)

    def require_match(self):
        from mortui.scenes.match import MatchScene
        scene = self.scene
        if not isinstance(scene, MatchScene):
            raise CommandError("No match is running.")
        return scene

    def require_world(self):
        return self.require_match().world

    def require_dev(self):
        if self.dev is None:
            raise CommandError("Only in test mode (--test).")
        return self.dev

    # ---- scenes ----------------------------------------------------------------------------------
    @property
    def scene(self):
        return self.scenes[-1] if self.scenes else None

    def push(self, scene) -> None:
        self.scenes.append(scene)

    def pop(self):
        scene = self.scenes.pop() if self.scenes else None
        if scene is not None:
            scene.close()
        return scene

    def replace(self, scene) -> None:
        self.pop()
        self.push(scene)

    def start_log(self, scenario: str, seed: int) -> None:
        """A new match: a new log file (test mode) and both clocks back to 0."""
        self.clock.reset_times()
        if self.log_file is not None:
            path = self.log_file.open(scenario, header=[
                f"Mortui event log · scenario {scenario} · seed {seed} · "
                f"{time.strftime('%Y-%m-%d %H:%M:%S')}"])
            if path is None and self.dev is not None:
                self.dev.problem(self.log_file.error)
        self.events.emit("dev", f"match start: scenario {scenario}, seed {seed}")

    # ---- loop ------------------------------------------------------------------------------------
    def run(self) -> None:
        try:
            self.frame_clock.tick()            # don't count the loading time as the first frame
            while self.running:
                real_dt = self.frame_clock.tick(balance.FPS_CAP) / 1000.0
                self.frame(real_dt)
        finally:
            if self.log_file is not None:
                self.log_file.close()
            pygame.quit()                      # also on a crash, so the error box isn't hidden behind the window

    def frame(self, real_dt: float) -> None:
        """One frame: events, game steps (dt capped, paused time dropped), view, draw, present."""
        t0 = time.perf_counter()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            self.screen.handle_event(event)
            self.input.dispatch(event)
        scene = self.scene
        steps = self.clock.advance(real_dt)
        if scene is not None:
            for dt in steps:
                scene.update(dt)
            scene.update_view(self.clock.last_dt)
            scene.draw(self.screen.surface)
        work = time.perf_counter() - t0
        if self.dev is not None:
            self.dev.frame_stats(real_dt, work)
            self.dev.draw(self.screen.surface)
        self.screen.present()
        self.frame_count += 1


# ---- app commands --------------------------------------------------------------------------------
def _reload_balance(app) -> list[str]:
    result = loader.reload_balance()
    n = balance.DEV_RELOAD_SHOW_NAMES

    def names(items):
        return ", ".join(items[:n]) + (" ..." if len(items) > n else "")

    app.events.emit("dev", f"reload balance: ok={result.ok} changed={result.changed} "
                           f"restart={result.restart} needs_map={result.needs_map} {result.error}".rstrip())
    if not result.ok:
        raise CommandError(f"balance.py refused, old values kept. {result.error}")
    out = []
    applied = [k for k in result.changed if k not in result.restart]
    if applied:
        out.append(f"balance reloaded: {len(applied)} changed ({names(applied)})")
    elif not result.restart:
        out.append("balance reloaded: nothing changed")
    if result.needs_map:
        out.append(f"baked into the map, shows after 'reload map': {names(result.needs_map)}")
    if result.restart:
        out.append(f"needs a restart, old value kept: {names(result.restart)}")
    if result.error:
        out.append(result.error)
    return out


def register_app_commands(reg) -> None:
    def reload_balance(ctx):
        return _reload_balance(ctx)

    def reload_assets(ctx):
        ctx.assets.clear()
        scene = ctx.scene
        if scene is not None and hasattr(scene, "reload_assets"):
            scene.reload_assets()
        problems = ctx.assets.errors
        return ["Art and fonts reloaded; rotation and text caches cleared."] + [f"problem: {p}" for p in problems]

    def reload_scenarios(ctx):
        dev = ctx.require_dev()
        problems = dev.load_keys()
        n = len(dev.keys.bindings)
        out = [f"dev/scenarios.py reloaded: {n} dev keys bound."]
        if problems:
            out.append(f"{len(problems)} problem(s), see above.")
        return out

    def window(ctx, w=None, h=None):
        scr = ctx.screen
        if w is None:
            ww, wh = scr.window_size()
            return f"Window is {ww} × {wh} (game picture {balance.SCREEN_W} × {balance.SCREEN_H}, {scr.mode} scaling)."
        if h is None:
            raise CommandError("'window' needs both <w> and <h>. Usage: window <w> <h>")
        scr.set_window_size(w, h)
        return f"Window resized to {w} × {h}."

    def quit_(ctx):
        ctx.running = False
        return "Quitting."

    def min_w(v):
        return None if v >= balance.WINDOW_MIN_W else f"must be at least {balance.WINDOW_MIN_W}"

    def min_h(v):
        return None if v >= balance.WINDOW_MIN_H else f"must be at least {balance.WINDOW_MIN_H}"

    def audio_show(ctx):
        info = audio.debug_info()
        return [f"{k}: {v}" for k, v in info.items()]

    reg.add("reload balance", reload_balance, help="reload balance.py; on an error the old values stay (F5)")
    reg.add("reload assets", reload_assets, help="art and fonts again; clears the rotation and text caches")
    reg.add("reload scenarios", reload_scenarios, help="dev/scenarios.py again (dev keys)")
    reg.add("window", window, args=[Arg("w", INT, optional=True, check=min_w), Arg("h", INT, optional=True, check=min_h)],
            help="show or resize the window (black-bar tests)", example="window 1000 700")
    reg.add("quit", quit_, help="close the game")
    reg.add("audio", audio_show, help="sound system state (a silent stub until slice 10)")
