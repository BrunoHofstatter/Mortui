"""App: window, main loop, clocks, input router, command registry, event bus, scene stack (plan §2.1-§2.2).

One frame:  events -> input router (console > dev keys > [menus later] > scene)
            -> clock.advance(real dt) -> scene.update(step) per game step (none while paused)
            -> scene.update_view(real dt) (camera, works while frozen) -> draw -> dev layer
            -> screenshots asked for this frame -> present.
The command registry and the scenario loader are always present (scenarios, presentation and test mode
use them); the console, dev keys, overlays, panels and the log file only exist in test mode.

Slice 2: every match starts through `start_match(scenario)`; test mode loads scenarios
(`load_scenario`: checked, fresh match, setup run, overlays on); startup checks; automation
(`--run --shots --quit --hidden --smoke`, fixed step, tick budgets, exit codes); screenshots; the bug
record on a crash.
Slice 24: the main menu (`open_main_menu`) and the settings (`apply_settings` / `change_setting`: one way in for
the Settings page, `settings set` and `save set`), the FPS counter setting.
Slice 25: `self.presentation` (scenes/presentation.py): its slides are scenarios `load_scenario` finds by id, its
◀ ▶ buttons are drawn after the scene, `--smoke` loads every slide too, `--presentation` opens the part list.
"""

from __future__ import annotations

import os
import time
import traceback
from dataclasses import dataclass, field

import pygame

import balance
from mortui import audio
from mortui.core import clock as clock_mod
from mortui.core import loader, paths
from mortui.core import rng as rng_mod
from mortui.core import save as save_mod
from mortui.core import settings as settings_mod
from mortui.core import scenarios as sc_mod
from mortui.core.clock import Clocks
from mortui.core.commands import Arg, CommandError, INT, REST, Registry, did_you_mean
from mortui.core.events import EventBus, LogFile
from mortui.core.input import InputRouter
from mortui.core.scenarios import Scenario
from mortui.data import texts
from mortui.devmode import automation, bugrecord, checks
from mortui.render.assets import Assets
from mortui.render.screen import Screen


@dataclass
class AutoOptions:
    """Automation flags (doc 13 §11). Present = the app runs fixed steps instead of real time."""
    run: float = 0.0
    shots: list[float] = field(default_factory=list)
    quit: bool = False
    smoke: bool = False
    cmd: str = ""                 # --cmd: a command line run after the scenario loaded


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
        used = bool(scene is not None and scene.handle_event(event))
        if self.app.scene is not scene:
            self.app.input.eat_current()               # click / key that changed scene never leaks into gameplay
        return used


def build_registry() -> Registry:
    """Every command of the game, with no window needed (the App and dev/validate.py both use this)."""
    from mortui.devmode import console, devlayer, inspector, overlays, panels, perf
    from mortui.creatures import dummy, registry as creatures
    from mortui.scenes import main_menu, match, presentation
    from mortui.systems import (barricades, bob, boss, chest, clue, doors, economy, gamble, interact, machines, perks,
                                pickups,
                                player, power, spawner, status)
    from mortui.ui import messages, minimap
    from mortui.ui.menus import chest as chest_menu
    from mortui.world import visibility
    from mortui.weapons import base as weapons
    from mortui.weapons import projectiles, uniques
    reg = Registry()
    clock_mod.register_commands(reg)
    rng_mod.register_commands(reg)
    sc_mod.register_commands(reg)
    save_mod.register_commands(reg)
    settings_mod.register_commands(reg)
    console.register_commands(reg)
    panels.register_commands(reg)
    overlays.register_commands(reg)
    devlayer.register_commands(reg)
    bugrecord.register_commands(reg)
    match.register_commands(reg)
    main_menu.register_commands(reg)
    presentation.register_commands(reg)
    player.register_commands(reg)
    economy.register_commands(reg)
    weapons.register_commands(reg)
    uniques.register_commands(reg)
    dummy.register_commands(reg)
    creatures.register_commands(reg)
    doors.register_commands(reg)
    boss.register_commands(reg)
    chest.register_commands(reg)
    chest_menu.register_commands(reg)
    power.register_commands(reg)
    clue.register_commands(reg)
    perks.register_commands(reg)
    bob.register_commands(reg)
    machines.register_commands(reg)
    gamble.register_commands(reg)
    visibility.register_commands(reg)
    interact.register_commands(reg)
    barricades.register_commands(reg)
    spawner.register_commands(reg)
    status.register_commands(reg)
    projectiles.register_commands(reg)
    pickups.register_commands(reg)
    messages.register_commands(reg)
    minimap.register_commands(reg)
    inspector.register_commands(reg)
    perf.register_commands(reg)
    audio.register_commands(reg)
    register_app_commands(reg)
    return reg


class App:
    def __init__(self, test_mode: bool = False, seed: int | None = None, scenario: str | None = None,
                 difficulty: str | None = None, auto: AutoOptions | None = None, presentation: bool = False):
        pygame.init()
        audio.init()
        loader.add_refresh_hook(audio.refresh)
        self.test_mode = test_mode
        self.seed_override = seed
        self.difficulty_override = difficulty
        self.auto = auto
        self.screen = Screen(texts.GAME_TITLE)
        self.assets = Assets()
        self.fx_shake = True
        self.fx_particles = True
        self.fx_lights = True                  # slice 12: ambient, pools, halos, circuits (off = room darkness only)
        self.fx_vignette = True
        self.fx_mood = True                    # dust motes, fireflies, flicker, circuit pulse
        self.show_labels = False
        self.show_fps = False                  # the FPS counter setting (slice 24)
        self.hints_on = True                   # the Hints setting (first-time hints, doc 12 C6)
        self.fps = 0.0                         # smoothed, for the FPS counter
        self.frame_clock = pygame.time.Clock()
        self.clock = Clocks()
        self.events = EventBus(lambda: self.clock.now)
        self.input = InputRouter()
        self.save = save_mod.Save() if test_mode else save_mod.Save.for_play()
        self.scenes: list = []
        self.running = True
        self.frame_count = 0
        self.exit_code = 0
        self.log_file: LogFile | None = None
        self.dev = None
        self.scenarios: dict[str, Scenario] = {}
        self.current_load: tuple = (sc_mod.DEFAULT_ID, None, None)   # (id, seed=, difficulty=) for F9
        self.loading = False
        self.commands_since_load: list[str] = []
        self.errors: list[str] = []            # every `error` event: automation fails on any
        self.startup_errors: list[str] = []
        self.shot_requests: list[tuple[str, bool]] = []               # (path, announce) at the end of this frame
        self.auto_run: automation.Run | None = None
        self.bug_path: str | None = None
        self._crash_next = False
        self.later: list[tuple[int, int, str]] = []    # `later`: (frame, order, line), kept across scene changes
        pygame.key.stop_text_input()           # text input only while the console is open
        self.events.subscribe(self._on_error, kinds=("error",))
        self.events.subscribe(self._on_cmd, kinds=("cmd",))

        self.apply_settings()                  # volumes, fullscreen, shake, FPS, hints from the save (slice 24)
        self.commands = build_registry()
        self.input.add_layer(SceneLayer(self))
        from mortui.scenes.presentation import Presentation
        self.presentation = Presentation(self)     # slice 25: on from the main menu (or --presentation)
        if test_mode:
            self.log_file = LogFile(paths.LOG_DIR)
            self.events.subscribe(self.log_file.write)
            from mortui.devmode.devlayer import DevLayer
            self.dev = DevLayer(self)
            for problem in self.screen.problems:
                self.dev.problem(problem)
            self.reload_dev_file()
            self.presentation.reload()         # its slides are scenarios too (F9, --smoke, `present slide`)
            self.startup_checks()
            if presentation and scenario is None:
                self.open_presentation("--presentation")
            else:
                self._first_load(scenario or sc_mod.DEFAULT_ID)
        elif presentation:
            self.open_presentation("--presentation")
        elif difficulty is not None:
            self.start_play(difficulty)
        else:
            self.open_main_menu()

    def match_seed(self) -> int:
        """--seed, else a fresh one (normal play; no global random)."""
        if self.seed_override is not None:
            return self.seed_override
        return time.time_ns() % 1_000_000_000

    # ---- events ----------------------------------------------------------------------------------
    def _on_error(self, ev) -> None:
        self.errors.append(ev.text)

    def _on_cmd(self, ev) -> None:
        mark = "" if ev.data.get("ok", True) else "   (failed)"
        self.commands_since_load.append(f"[{ev.time:8.3f}] {ev.data.get('source', '?')}: {ev.data.get('line', ev.text)}{mark}")

    # ---- commands --------------------------------------------------------------------------------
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

    # ---- settings (doc 12 D4, slice 24) ------------------------------------------------------------
    def apply_settings(self, keys=None) -> None:
        """Make the saved settings true now: the Settings page, `settings set`, `save set` and startup all end
        here. `keys` = only those (None = all)."""
        vals = settings_mod.values(self.save)
        todo = set(vals) if keys is None else set(keys)
        if todo & {"volume_master", "volume_music", "volume_sfx"}:
            audio.set_volumes(master=vals["volume_master"], sfx=vals["volume_sfx"], music=vals["volume_music"])
        if "fullscreen" in todo and not self.screen.set_fullscreen(vals["fullscreen"]):
            if self.dev is not None and self.screen.problems:
                self.dev.problem(self.screen.problems[-1])
        if "shake" in todo:
            self.fx_shake = vals["shake"]
        if "fps" in todo:
            self.show_fps = vals["fps"]
        if "hints" in todo:
            self.hints_on = vals["hints"]
        scene = self.scene
        if scene is not None and hasattr(scene, "sync_fx"):
            scene.sync_fx()

    def change_setting(self, key: str, value, source: str = "menu"):
        """THE way a setting changes (menus, commands): clamp, save, apply, log. Returns the stored value."""
        old = settings_mod.get(self.save, key)
        new, changed = settings_mod.set(self.save, key, value)
        if changed:
            self.apply_settings((key,))
            self.events.emit("settings", f"setting {key}: {settings_mod.show(key, old)} -> "
                                         f"{settings_mod.show(key, new)} ({source})", key=key, value=new,
                             source=source)
        if self.save.error:
            self.events.emit("error" if self.test_mode else "dev", f"settings not saved: {self.save.error}")
        return new

    def reset_settings(self, source: str = "menu") -> list[str]:
        changed = settings_mod.reset(self.save)
        self.apply_settings()
        self.events.emit("settings", f"settings reset ({source}): {', '.join(changed) or 'nothing changed'}",
                         key="*", source=source)
        return changed

    def _draw_fps(self, target: pygame.Surface) -> None:
        """The FPS counter setting: small, top, left of the minimap (doc 12 C1 keeps the corners for the HUD)."""
        text = texts.FPS_COUNTER.format(n=round(self.fps))
        surf = self.assets.text("ui", balance.FPS_COUNTER_FONT_SIZE, text, balance.COLOR_FPS_TEXT)
        x = balance.SCREEN_W - balance.HUD_MARGIN - balance.MINIMAP_SIZE - balance.FPS_COUNTER_GAP
        target.blit(surf, surf.get_rect(topright=(x, balance.HUD_MARGIN)))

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

    # ---- matches & scenarios ---------------------------------------------------------------------
    def start_match(self, sc: Scenario, view: tuple | None = None) -> None:
        """THE way a match starts (the Play button will call it too, slice 9). A fresh match from
        `difficulty` + `seed`: nothing of the previous one survives (doc 13 §5.2)."""
        from mortui.scenes.match import MatchScene
        if view is None:
            self.show_labels = False
        try:
            scene = MatchScene(self, sc, view=view)
        except (OSError, ValueError, KeyError) as e:
            raise CommandError(f"Match not started, the old one stays. Map files: {type(e).__name__}: {e}") from None
        while self.scenes:
            self.pop()
        self.push(scene)
        self.clock.reset_match()
        self.commands_since_load = []
        self.shot_requests.clear()
        if self.dev is not None and view is None:      # `reload map` (keeps the view) keeps the overlays too
            self.dev.overlays.on.clear()
        if self.dev is not None:
            self.dev.on_match_start()
        self.start_log(sc)
        audio.set_music_mode("match")

    def open_main_menu(self, page: str = "main") -> None:
        """The main menu (doc 12 D1): Play -> Easy / Hard, Settings, Controls, Quit over the dim Music Room."""
        from mortui.scenes.main_menu import MainMenuScene
        while self.scenes:
            self.pop()
        self.clock.reset_match()
        self.push(MainMenuScene(self, page=page))
        self.events.emit("dev", f"opened main menu ({page})")
        audio.set_music_mode("menu")

    def open_presentation(self, source: str = "menu") -> None:
        """The Presentation button / --presentation: the presentation starts and its part list opens."""
        self.presentation.start(source)
        self.open_main_menu(page="present")

    def open_stats(self, summary, timers=None) -> None:
        """End-of-match stats screen (after Death or Victory, or `screen stats`)."""
        from mortui.scenes.stats import StatsScene
        while self.scenes:
            self.pop()
        self.clock.resume("menu")
        self.clock.resume("pause")
        self.push(StatsScene(self, summary, timers=timers))
        audio.set_music_mode("none")
        self.events.emit("dev", f"stats screen ({summary.outcome}): round {summary.round_reached}, "
                                f"kills {summary.kills}, earned {summary.coins_earned}, spent {summary.coins_spent}")

    def restart_match(self, difficulty: str | None = None, from_play: bool = False) -> list[str]:
        """Play again / `restart`: scenario-started test matches reset the scenario (F9); normal play and
        menu-started matches start a fresh play match at the same difficulty with a new seed."""
        if self.test_mode and not from_play:
            try:
                return self.reset_scenario()
            except CommandError as e:
                if self.dev is not None:
                    self.dev.problem(str(e))
                raise
        if difficulty is None:
            world = getattr(self.scene, "world", None)
            summary = getattr(self.scene, "summary", None)
            if world is not None:
                difficulty = world.difficulty
            elif summary is not None:
                difficulty = summary.difficulty
            else:
                difficulty = self.difficulty_override or sc_mod.DIFFICULTIES[0]
        self.start_play(difficulty)
        return ["New match."]

    def start_play(self, difficulty: str) -> None:
        """Normal play: a fresh match, then the round director starts Round 1 after the grace (doc 04 §1)."""
        self.start_match(Scenario("play", "Play", "Normal play.", difficulty, self.match_seed()))
        audio.play("match_start")
        world = self.scene.world
        world.rounds.start_game(world.spawn_env)

    def add_menu_layer(self, layer) -> None:
        """An input layer above the game (and below the console and dev keys)."""
        for i, existing in enumerate(self.input.layers):
            if isinstance(existing, SceneLayer):
                self.input.add_layer(layer, i)
                return
        self.input.add_layer(layer)

    def start_log(self, sc: Scenario) -> None:
        """A new match: a new log file (test mode). The clocks were just reset."""
        if self.log_file is not None:
            path = self.log_file.open(sc.id, header=[
                f"Mortui event log · scenario {sc.id} · seed {sc.seed} · {sc.difficulty} · "
                f"{time.strftime('%Y-%m-%d %H:%M:%S')}"])
            if path is None and self.dev is not None:
                self.dev.problem(self.log_file.error)
        self.events.emit("dev", f"match start: scenario {sc.id}, seed {sc.seed}, {sc.difficulty}")

    def load_scenario(self, sid: str, seed: int | None = None, difficulty: str | None = None,
                      view: tuple | None = None) -> list[str]:
        """Check every setup line, build a fresh match, run the setup, turn the overlays on.
        A bad line runs nothing and keeps the old match (raises CommandError)."""
        if self.loading:
            raise CommandError("A scenario is loading already (a setup can't load a scenario).")
        base = self.scenarios.get(sid)
        if base is None:
            base = self.presentation.lookup(sid)       # a slide (present_<part>_<slide>, slice 25)
        if base is None and sid == sc_mod.DEFAULT_ID:
            base = sc_mod.with_overrides(sc_mod.FALLBACK_SANDBOX, seed=balance.DEV_DEFAULT_SEED)
        if base is None:
            raise CommandError(did_you_mean(sid, list(self.scenarios) + self.presentation.scenario_ids(), "scenario"))
        sc = sc_mod.with_overrides(base, seed if seed is not None else self.seed_override,
                                   difficulty or self.difficulty_override)
        names = list(self._overlay_names())
        self.loading = True
        try:
            result = sc_mod.load(sc, self.commands, self, overlay_names=names,
                                 start_match=lambda s: self.start_match(s, view),
                                 run_line=lambda line: self.run_command(line, source="scenario"),
                                 overlays_on=self._overlays_on)
        except sc_mod.ScenarioError as e:
            self.events.emit("error", str(e))
            raise CommandError(str(e)) from None
        finally:
            self.loading = False
        self.current_load = (sid, seed, difficulty)
        n = sum(1 for line in sc.setup if line.strip())
        out = [f"Scenario '{sc.id}' loaded: {sc.name} ({sc.difficulty}, seed {sc.seed}), "
               f"{result.ran}/{n} setup line(s) ran."]
        if result.failed:
            msg = f"Scenario '{sc.id}': setup stopped at {result.failed}"
            self.events.emit("error", msg)
            out.append(msg)
        self.events.emit("dev", out[0])
        return out

    def reset_scenario(self, view: tuple | None = None) -> list[str]:
        sid, seed, difficulty = self.current_load
        return self.load_scenario(sid, seed=seed, difficulty=difficulty, view=view)

    def _first_load(self, sid: str) -> None:
        """Launch: the asked scenario, else `sandbox`, else the built-in empty sandbox. Test mode always starts."""
        out: list[str] = []
        for try_id in dict.fromkeys((sid, sc_mod.DEFAULT_ID)):
            try:
                out = self.load_scenario(try_id)
                break
            except CommandError as e:
                self.dev.problem(str(e))
        if not self.scenes:
            self.start_match(sc_mod.with_overrides(sc_mod.FALLBACK_SANDBOX, seed=self.seed_override
                                                   if self.seed_override is not None else balance.DEV_DEFAULT_SEED))
        for line in out:
            self.dev.console.print(line)

    def _overlay_names(self):
        from mortui.devmode.overlays import OVERLAYS
        return OVERLAYS

    def _overlays_on(self, names) -> None:
        if self.dev is not None:
            for name in names:
                self.dev.overlays.set(name, True)

    def reload_dev_file(self) -> list[str]:
        """dev/scenarios.py: SCENARIOS + DEV_KEYS. Problems are shown; what is valid still loads."""
        data, problems = checks.read_dev_file()
        if data is not None:
            self.scenarios, scenario_problems = sc_mod.parse_scenarios(data.get("SCENARIOS", {}))
            problems += scenario_problems
            for p in problems:
                self.dev.problem(p)
            problems += self.dev.load_keys(data.get("DEV_KEYS", {}))
        else:
            for p in problems:
                self.dev.problem(p)
        return problems

    def startup_checks(self) -> list[str]:
        """Doc 13 §2: map, balance.py, scenarios. Printed to the console; errors shown, the game still starts."""
        report = checks.run_all(self.commands, self, scenarios=self.scenarios)
        con = self.dev.console
        con.print("Startup checks:", "ok")
        for line in report.ok:
            con.print("  " + line)
        for line in report.warnings:
            con.print("  warning: " + line)
            self.events.emit("dev", f"startup check warning: {line}")
        for line in report.errors:
            self.dev.problem(f"startup check: {line}")
        self.startup_errors = list(report.errors)
        return report.errors

    # ---- loop ------------------------------------------------------------------------------------
    def run(self) -> int:
        """Run until the window closes (or automation ends). Returns the exit code."""
        try:
            if self.auto is not None:
                self._run_automation()
            self.frame_clock.tick()            # don't count the loading time as the first frame
            while self.running:
                real_dt = self.frame_clock.tick(balance.FPS_CAP) / 1000.0
                self.frame(real_dt)
        except Exception:
            if self.test_mode:
                self.bug_path = bugrecord.write(self, "crash", traceback.format_exc())
            raise
        finally:
            if self.dev is not None and self.dev.perf.profiler is not None:
                self.dev.perf.stop_profile()           # a `profile` still running is saved on exit
            if self.log_file is not None:
                self.log_file.close()
            audio.stop_music(fade=False)
            pygame.quit()                      # also on a crash, so the error box isn't hidden behind the window
        return self.exit_code

    def frame(self, real_dt: float) -> None:
        """One frame: events, game steps (dt capped, paused time dropped), view, draw, shots, present."""
        if self._crash_next:
            self._crash_next = False
            raise RuntimeError("Forced crash (the 'crash' command): testing the bug record.")
        t0 = time.perf_counter()
        self._run_later()
        self.presentation.update()                  # a slide's creature waves (game time)
        audio.update_music(real_dt)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            self.screen.handle_event(event)
            self.input.dispatch(event)
        scene = self.scene
        steps = self.clock.advance(real_dt)
        update_s = draw_s = 0.0
        if scene is not None:
            t1 = time.perf_counter()
            self.clock.run_steps(steps, scene.update)
            scene.update_view(self.clock.last_dt)
            t2 = time.perf_counter()
            scene.draw(self.screen.surface)
            self.presentation.draw(self.screen.surface)     # the slide's ◀ ▶ buttons (only inside a slide)
            update_s, draw_s = t2 - t1, time.perf_counter() - t2
        if real_dt > 0:
            a = balance.FPS_SMOOTHING
            self.fps = (1 - a) * self.fps + a / real_dt if self.fps else 1.0 / real_dt
        if self.show_fps and scene is not None:
            self._draw_fps(self.screen.surface)
        work = time.perf_counter() - t0
        if self.auto_run is not None:
            for t in self.auto_run.due_shots(self.clock.game_time):
                path = os.path.join(paths.SCREENS_DIR, automation.shot_name(self.current_scenario_id(), t))
                self.shot_requests.append((path, False))
        if self.dev is not None:
            self.dev.frame_stats(real_dt, work)
            self.dev.perf.frame(real_dt, update_s, draw_s, work)
            self.dev.draw(self.screen.surface)
        self._take_shots()
        self.screen.present()
        self.frame_count += 1

    def _run_later(self) -> None:
        """`later` lines due this frame, at the frame's start (outside any scene update, so they may switch scenes:
        menus, slides)."""
        while self.later and self.frame_count >= self.later[0][0]:
            _due, _n, line = self.later.pop(0)
            ok, out = self.run_command(line, source="later")
            if self.dev is not None and not ok:
                for text in out:
                    self.dev.message(text, balance.COLOR_DEV_ERROR)

    def current_scenario_id(self) -> str:
        return getattr(self.scene, "scenario", None) or "match"

    # ---- screenshots (F12, --shots) --------------------------------------------------------------
    def request_shot(self, name: str | None = None) -> str:
        """Saved at the end of this frame (everything drawn, before present). Returns the path."""
        if name:
            fname = name if name.lower().endswith(".png") else name + ".png"
            path = os.path.join(paths.SCREENS_DIR, fname)
        else:
            path = os.path.join(paths.SCREENS_DIR, automation.shot_name(self.current_scenario_id(), self.clock.game_time))
            stem, n = path[:-4], 2
            while os.path.exists(path) or any(p == path for p, _ in self.shot_requests):
                path, n = f"{stem}-{n}.png", n + 1
        self.shot_requests.append((path, True))
        return path

    def _take_shots(self) -> None:
        if not self.shot_requests:
            return
        requests, self.shot_requests = self.shot_requests, []
        if paths.ensure_dir(paths.SCREENS_DIR) is None:
            self.events.emit("error", f"can't write screenshots: {paths.SCREENS_DIR}")
            return
        for path, announce in requests:
            try:
                pygame.image.save(self.screen.surface, path)
            except (pygame.error, OSError) as e:
                self.events.emit("error", f"screenshot not saved ({path}): {e}")
                continue
            rel = os.path.relpath(path, paths.ROOT)
            self.events.emit("dev", f"screenshot {rel}")
            if announce and self.dev is not None:
                self.dev.message(f"Screenshot saved: {rel}", balance.COLOR_DEV_OK)

    # ---- automation (doc 13 §11) -----------------------------------------------------------------
    def _drive(self, run: automation.Run) -> bool:
        """Fixed-step frames until the run's game time (and its shots) are done. False = budget ran out."""
        self.auto_run = run
        try:
            while self.running:
                self.frame(balance.DEV_AUTOMATION_STEP)
                gt = self.clock.game_time
                if not run.tick(gt, self.clock.owner_list(), self.clock.timescale):
                    self.events.emit("error", run.failure)
                    return False
                if run.finished(gt):
                    return True
            return False
        finally:
            self.auto_run = None

    def _drive_frames(self, n: int) -> None:
        """Fixed-step frames, a set number of them (game time may stand still under a pausing menu)."""
        for _ in range(max(0, n)):
            if not self.running:
                return
            self.frame(balance.DEV_AUTOMATION_STEP)

    def _report(self, line: str, kind: str = "dev") -> None:
        print(line, flush=True)
        self.events.emit(kind, line)

    def _run_automation(self) -> None:
        opts = self.auto
        if opts.smoke:
            self._run_smoke()
            return
        if opts.cmd:
            ok, out = self.run_command(opts.cmd, source="--cmd")
            for line in out:
                self._report(f"--cmd: {line}", "dev" if ok else "error")
        sid = self.current_scenario_id()
        run = automation.Run(sid, opts.run, opts.shots, timescale=self.clock.timescale)
        ok = self._drive(run)
        shots = [os.path.relpath(os.path.join(paths.SCREENS_DIR, automation.shot_name(sid, t)), paths.ROOT)
                 for t in run.taken]
        good = ok and not self.errors
        self._report(f"AUTOMATION {'OK' if good else 'FAILED'}: scenario {sid}, game time "
                     f"{self.clock.game_time:.2f} s, {run.frames} frames, {len(self.errors)} error(s)"
                     + (f", shots: {', '.join(shots)}" if shots else ""))
        for err in self.errors[:balance.DEV_LOG_TAIL]:
            print("  error: " + err.splitlines()[0], flush=True)
        if self.log_file is not None and self.log_file.path:
            print(f"  log: {os.path.relpath(self.log_file.path, paths.ROOT)}", flush=True)
        if opts.quit:
            self.exit_code = 0 if good else 1
            self.running = False

    def _run_smoke(self) -> None:
        results = []
        slides = set(self.presentation.scenario_ids())
        for sid in list(self.scenarios) + self.presentation.scenario_ids():     # every presentation slide too
            before = len(self.errors)
            ok, note = True, ""
            self.later.clear()                          # one scenario's `later` lines never reach the next
            try:
                self.load_scenario(sid)
                self.clock.set_timescale(balance.DEV_SMOKE_TIMESCALE)
                if sid in slides:                       # a slide may open a menu that pauses (a task): count frames
                    self._drive_frames(round(balance.DEV_SMOKE_TIME
                                             / (balance.DEV_AUTOMATION_STEP * self.clock.timescale)))
                else:
                    ok = self._drive(automation.Run(sid, balance.DEV_SMOKE_TIME, timescale=self.clock.timescale))
            except CommandError as e:
                ok, note = False, str(e)
            except Exception as e:  # noqa: BLE001 - one broken scenario must not stop the smoke test
                path = bugrecord.write(self, f"smoke crash in {sid}", traceback.format_exc())
                rel = os.path.relpath(path, paths.ROOT) if path else "not written"
                ok, note = False, f"crashed: {type(e).__name__}: {e} (bug record {rel})"
                self.events.emit("error", f"smoke: {sid} {note}")
            new = self.errors[before:]
            if new:
                ok = False
                note = note or new[0].splitlines()[0]
            results.append(automation.SmokeResult(sid, ok, note))
            if not self.running:
                break
        self.later.clear()
        if self.presentation.active:
            self.presentation.stop("smoke")
        ok, lines = automation.smoke_report(results, self.startup_errors)
        for line in lines:
            self._report(line)
        self.exit_code = 0 if ok else 1
        self.running = False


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
        if ctx.dev is not None:
            ctx.dev.overlays.clear_caches()
        audio_errs = audio.reload()
        problems = list(ctx.assets.errors) + audio_errs
        return ["Art, fonts and sounds reloaded; rotation and text caches cleared."] + [f"problem: {p}" for p in problems]

    def reload_scenarios(ctx):
        dev = ctx.require_dev()
        problems = ctx.reload_dev_file()
        bad = 0
        for sc in ctx.scenarios.values():
            errors = sc_mod.check(sc, ctx.commands, ctx, ctx._overlay_names())
            bad += bool(errors)
            for err in errors:
                dev.problem(f"scenario '{sc.id}': {err}")
        out = [f"dev/scenarios.py reloaded: {len(ctx.scenarios)} scenario(s), {len(dev.keys.bindings)} dev keys bound."]
        if problems or bad:
            out.append(f"{len(problems) + bad} problem(s), see above. F9 / 'scenario reset' uses the new setup.")
        return out

    def checks_(ctx):
        ctx.require_dev()
        errors = ctx.startup_checks()
        return f"Checks done: {len(errors)} error(s) (see above)." if errors else "Checks done: no errors."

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

    def shot(ctx, name=None):
        path = ctx.request_shot(name)
        return f"Screenshot at the end of this frame: {os.path.relpath(path, paths.ROOT)}"

    def crash(ctx):
        ctx.require_dev()
        ctx._crash_next = True
        return "The next frame crashes on purpose (bug record in dev/logs, exit code 1)."

    def min_w(v):
        return None if v >= balance.WINDOW_MIN_W else f"must be at least {balance.WINDOW_MIN_W}"

    def min_h(v):
        return None if v >= balance.WINDOW_MIN_H else f"must be at least {balance.WINDOW_MIN_H}"

    def audio_show(ctx):
        info = audio.debug_info()
        return [f"{k}: {v}" for k, v in info.items()]

    def art_cmd(ctx, step=None):
        if step is None:
            cur = ctx.assets.force_step or "auto"
            return f"Art fallback step: {cur} (choices: auto, png, svg, circle)."
        ctx.assets.set_force_step(step)
        ctx.assets.clear()
        scene = ctx.scene
        if scene is not None and hasattr(scene, "reload_assets"):
            scene.reload_assets()
        if ctx.dev is not None:
            ctx.dev.overlays.clear_caches()
        return f"Art mode set to {step} (assets reloaded)."

    def assets_missing(ctx):
        from mortui.creatures import registry as creg
        lines = []
        fb = ctx.assets.fallbacks()
        if fb:
            lines.append(f"Looks using fallback ({len(fb)}): {', '.join(fb)}")
        else:
            lines.append("Looks using fallback: none.")
        standins = sorted(k for k in balance.ENEMIES if k not in balance.CREATURE_RIGS and creg.behavior(k) == "stand-in")
        if standins:
            lines.append(f"Stand-in creatures without rigs ({len(standins)}): {', '.join(standins)}")
        ms = audio.missing()
        if ms:
            lines.append(f"Sounds asked for but missing ({len(ms)}): {', '.join(ms)}")
        else:
            lines.append("Sounds asked for but missing: none.")
        mk = audio.missing_known()
        if mk:
            lines.append(f"Registered sounds with no file ({len(mk)}): {', '.join(mk)}")
        return lines

    def labels_cmd(ctx, state=None):
        on = (not ctx.show_labels) if state is None else state == "on"
        ctx.show_labels = on
        scene = ctx.scene
        if scene is not None and hasattr(scene, "sync_fx"):
            scene.sync_fx()
        return f"Creature labels {'on' if on else 'off'}."

    _FX = {"shake": "fx_shake", "particles": "fx_particles", "lights": "fx_lights", "vignette": "fx_vignette",
           "mood": "fx_mood"}

    def fx_cmd(ctx, what=None, state=None):
        if what is None:
            return "FX: " + ", ".join(f"{k} {'on' if getattr(ctx, a) else 'off'}" for k, a in _FX.items()) + "."
        attr = _FX[what]
        val = (not getattr(ctx, attr)) if state is None else state == "on"
        setattr(ctx, attr, val)
        scene = ctx.scene
        if scene is not None and hasattr(scene, "sync_fx"):
            scene.sync_fx()
        return f"FX {what} {'on' if val else 'off'}."

    reg.add("reload balance", reload_balance, help="reload balance.py; on an error the old values stay (F5)")
    reg.add("reload assets", reload_assets, help="art and fonts again; clears the rotation and text caches")
    reg.add("reload scenarios", reload_scenarios, help="dev/scenarios.py again (scenarios and dev keys)")
    reg.add("checks", checks_, help="run the startup checks again (map, balance.py, scenarios, dev keys)")
    reg.add("window", window, args=[Arg("w", INT, optional=True, check=min_w), Arg("h", INT, optional=True, check=min_h)],
            help="show or resize the window (black-bar tests)", example="window 1000 700")
    reg.add("shot", shot, args=[Arg("name", REST, optional=True, help="file name in dev/screens (default: scenario + game time)")],
            help="save a screenshot of the 1280x720 picture (F12)", example="shot")
    reg.add("crash", crash, help="crash the game on purpose next frame (tests the bug record)")
    def restart(ctx):
        return ctx.restart_match()

    def later(ctx, n, line):
        ctx.later.append((ctx.frame_count + n, len(ctx.later) + ctx.frame_count * 1000, line.strip()))
        ctx.later.sort()
        return f"'{line.strip()}' runs in {n} frame(s), whatever scene is up then."

    def later_frames_ok(v):
        return None if v >= 1 else "must be 1 or more"

    def later_line_ok(v):
        return None if v.strip() else "needs a command line"

    reg.add("later", later, args=[Arg("n", INT, check=later_frames_ok), Arg("line", REST, check=later_line_ok)],
            help="test tool: run a command n frames later, kept across scene changes (menu / slide automation)",
            example="later 30 present slide 2 1")

    def screen_(ctx, which):
        from mortui.scenes.stats import StatsScene
        if which == "menu":
            ctx.open_main_menu()
            return "Opened the main menu."
        if which == "stats":
            if isinstance(ctx.scene, StatsScene):
                return "Already on the stats screen."
            scene = ctx.require_match()
            summary = scene.open_stats_screen()
            return f"Opened stats screen ({summary.outcome})."
        scene = ctx.require_match()
        scene.begin_ending(which, instant=True)
        return f"Showing {which} screen (click or press Enter / Space for Stats)."

    from mortui.core.commands import CHOICE, ONOFF
    reg.add("quit", quit_, help="close the game")
    reg.add("restart", restart, help="restart the match (test mode: the scenario again, like F9)")
    reg.add("screen", screen_, args=[Arg("which", CHOICE, choices=["death", "victory", "stats", "menu"],
                                         what="screen")],
            help="show the death, victory, stats screen (with the current match's stats) or the main menu",
            example="screen victory")
    reg.add("audio", audio_show, help="sound system state (device, loaded files, channels, volumes, missing)")
    reg.add("art", art_cmd, args=[Arg("step", CHOICE, optional=True, choices=["auto", "png", "svg", "circle"],
                                      what="art step")],
            help="force one step of the art fallback chain (auto / png / svg / circle)", example="art circle")
    reg.add("assets missing", assets_missing,
            help="list looks drawn with a fallback and sounds asked for that don't exist")
    reg.add("labels", labels_cmd, args=[Arg("state", ONOFF, optional=True)],
            help="show / hide creature names above creatures", example="labels on")
    reg.add("fx", fx_cmd, args=[Arg("what", CHOICE, optional=True, choices=list(_FX), what="effect"),
                                Arg("state", ONOFF, optional=True)],
            help="turn effects on or off: shake, particles, lights (ambient, pools, halos), vignette, mood "
                 "(dust, fireflies, flicker)", example="fx vignette off")
