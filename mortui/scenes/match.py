"""Match scene: the World (pure state), its renderer, camera, HUD, minimap, messages, pause menu and ending flow.

Slice 0-8: map chunks, free/follow camera, player, weapons, creatures & flow field, barricades & repair,
round director, doors / gates / armor / room visibility & seen tracking.
Slice 9: full HUD (round numeral, coins + merged gains, broken-chunk hearts, shields, weapon boxes + holstered
reload bar, crosshair ring), corner minimap & Hold-Tab full map, upper-middle message queue (round banners,
announcements, rumors, hints), Esc pause menu (Resume / Quit match + confirm), match fade-in, death slow-mo +
fade + "Mortuus es" -> Stats screen, victory fade + gold "Vicisti" -> Stats screen, match stats tracking.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui import audio
from mortui.core import loader, paths
from mortui.core.commands import AMOUNT, FLOAT, REST, Arg, CommandError
from mortui.core.scenarios import Scenario
from mortui.creatures import base as creature_base
from mortui.data import texts
from mortui.mapdata import MapData
from mortui.render.camera import Camera
from mortui.render.renderer import Renderer
from mortui.scenes.base import Scene
from mortui.systems import player as player_sys
from mortui.systems import spawner
from mortui.systems import stats as stats_mod
from mortui.ui import widgets
from mortui.ui.hud import Hud
from mortui.ui.menus.pause import PauseMenu
from mortui.ui.messages import Messages
from mortui.ui.minimap import Minimap
from mortui.ui.prompts import Prompts
from mortui.weapons import base as weapons
from mortui.world.mapstate import MapState
from mortui.world.spatial import SpatialHash
from mortui.world.world import World

_LEFT = (pygame.K_a, pygame.K_LEFT)
_RIGHT = (pygame.K_d, pygame.K_RIGHT)
_UP = (pygame.K_w, pygame.K_UP)
_DOWN = (pygame.K_s, pygame.K_DOWN)
_FAST = (pygame.K_LSHIFT, pygame.K_RSHIFT)

# Sounds (placeholders arrive in slice 10). Played from events, never by the systems.
SOUNDS = ("player_hurt", "player_death", "player_regen", "weapon_switch", "gun_empty", "hit_creature",
          "kill_creature") + tuple(f"{k}_{s}" for k, w in balance.WEAPONS.items()
                                   for s in (("shot", "reload", "reloaded") if w["type"] == "gun" else ("swing", "hit")))
SOUNDS += tuple(f"{k}_{s}" for k in balance.ENEMIES for s in ("windup", "attack", "death"))
SOUNDS += ("plank_break", "creature_out", "repair_start", "plank_repair", "repair_done", "refusal")
SOUNDS += ("round_start", "wave_start", "round_end", "victory", "match_start")
SOUNDS += ("door_open", "gate_open", "gate_slam", "armor_buy", "room_unlock")
_ROUND_SOUNDS = {"round_begin": "round_start", "wave": "wave_start", "round_end": "round_end", "victory": "victory"}
audio.register(*SOUNDS)

_SLOT_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}
_END_SKIP_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE)


class MatchScene(Scene):
    def __init__(self, app, scenario: Scenario, view: tuple | None = None):
        super().__init__(app)
        self.scenario_info = scenario
        self.scenario = scenario.id
        self.map_data = MapData.load(paths.map_base(balance.MAP_NAME))
        self.world = World(MapState(self.map_data), scenario.seed, app.clock, app.events, scenario.id,
                           scenario.difficulty)
        self.state = self.world.map
        self.renderer = Renderer(self.world, app.assets)
        px = balance.TILE_PX
        self.camera = Camera(self.state.width * px, self.state.height * px)
        p = self.world.player
        if view is not None:                         # `reload map` keeps the view
            (cx, cy), zoom = view
            self.camera.zoom = zoom
            self.camera.center_on(cx, cy)
        else:
            self.camera.center_on(p.x * px, p.y * px)
        self.camera.mode = "follow"
        app.assets.font("title", balance.FONT_SIZE_TITLE)
        app.assets.font("title", balance.FONT_SIZE_DEATH)
        self.stats = stats_mod.MatchStats()
        self.hud = Hud(app)
        self.minimap = Minimap(app, self.world)
        self.messages = Messages(app)
        self.prompts = Prompts(app)
        self.pause_menu = PauseMenu(app, self)
        app.add_menu_layer(self.pause_menu)
        self.fade_in = 0.0 if (app.test_mode or view is not None) else float(balance.MATCH_FADE_IN_TIME)
        self.ending: dict | None = None              # death / victory transition -> StatsScene
        self._recorded_best = False
        self.timers: list[tuple[float, int, str]] = []    # `after`: (game time, order, command line)
        loader.add_refresh_hook(self._on_reload)
        app.events.subscribe(self._on_event, kinds=("hurt", "player", "weapon", "hit", "kill", "creature", "barricade",
                                                    "refusal", "round", "map", "buy"))
        app.events.subscribe(self.stats.on_event, kinds=("kill",))
        app.events.subscribe(self.renderer.effects.on_event, kinds=("weapon",))
        app.events.subscribe(self.renderer.barricades.on_event, kinds=("barricade",))
        app.events.subscribe(self.renderer.objects.on_event, kinds=("map",))

    def _on_reload(self, changed: list[str]) -> None:
        """F5: values this scene copied at creation."""
        self.renderer.refresh(changed)
        self.hud.refresh(changed)
        self.minimap.refresh(changed)
        self.pause_menu.refresh(changed)
        if "WEAPONS" in changed and self.world.player is not None:
            weapons.refresh(self.world.player)
        if any(n in changed for n in ("CAMERA_ZOOM_MIN", "CAMERA_ZOOM_MAX")):
            self.camera.set_zoom(self.camera.zoom)
        creature_base.refresh(self.world, changed)
        spawner.refresh(self.world, changed)
        if "DUMMY_HITBOX_RADIUS" in changed:
            self.world.max_creature_radius = creature_base.max_radius()
        if "SPATIAL_CELL" in changed:
            self.world.spatial = SpatialHash(balance.SPATIAL_CELL)

    def _on_event(self, ev) -> None:
        """Sound hooks (doc 13 §1: every feature has audio.play hooks). Events are one-way."""
        if ev.kind == "hurt" and "final" in ev.data and not ev.data.get("blocked"):
            audio.play("player_hurt")
        elif ev.kind == "player" and ev.data.get("what") == "death":
            audio.play("player_death")
        elif ev.kind == "player" and ev.data.get("what") == "regen":
            audio.play("player_regen")
        elif ev.kind == "weapon":
            what, key = ev.data.get("what"), ev.data.get("weapon", "")
            if what in ("shot", "reload", "reloaded", "swing"):
                audio.play(f"{key}_{what}")
            elif what == "switch":
                audio.play("weapon_switch")
            elif what == "dry":
                audio.play("gun_empty")
        elif ev.kind == "hit":
            audio.play(f"{ev.data['weapon']}_hit" if ev.data.get("melee") else "hit_creature")
        elif ev.kind == "kill":
            audio.play("kill_creature")
            if ev.data.get("look") in balance.ENEMIES:
                audio.play(f"{ev.data['look']}_death")
        elif ev.kind == "creature" and ev.data.get("what") in ("windup", "attack"):
            audio.play(f"{ev.data['key']}_{ev.data['what']}")
        elif ev.kind == "barricade":
            sound = {"plank_break": "plank_break", "exit": "creature_out", "repair_start": "repair_start",
                     "repair_plank": "plank_repair", "repair_done": "repair_done"}.get(ev.data.get("what"))
            if sound:
                audio.play(sound)
        elif ev.kind == "refusal":
            audio.play("refusal")
        elif ev.kind == "map" and ev.data.get("what") == "door" and "open" in ev.data:
            if ev.data.get("type") == "gate":
                audio.play("gate_open" if ev.data["open"] else "gate_slam")
            elif ev.data["open"]:
                audio.play("door_open")
        elif ev.kind == "map" and ev.data.get("what") == "unlock":
            audio.play("room_unlock")
        elif ev.kind == "buy" and ev.data.get("what") == "armor":
            audio.play("armor_buy")
        elif ev.kind == "round":
            sound = _ROUND_SOUNDS.get(ev.data.get("what"))
            if sound and not (sound == "wave_start" and ev.data.get("wave") == 1):   # wave 1 = the round start
                audio.play(sound)

    def reload_assets(self) -> None:
        self.renderer.refresh(list(self.renderer._ASSET_NAMES))
        self.hud.load()
        self.minimap.bake()
        self.app.assets.font("title", balance.FONT_SIZE_TITLE)
        self.app.assets.font("title", balance.FONT_SIZE_DEATH)

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)
        self.app.events.unsubscribe(self._on_event)
        self.app.events.unsubscribe(self.stats.on_event)
        self.app.events.unsubscribe(self.renderer.effects.on_event)
        self.app.events.unsubscribe(self.renderer.barricades.on_event)
        self.app.events.unsubscribe(self.renderer.objects.on_event)
        self.app.clock.set_slowmo(1.0)
        if self.ending is not None and self.ending.get("manual"):
            self.app.clock.resume("menu")
        self.pause_menu.close()
        self.messages.close()
        self.hud.close()

    # ---- ending transitions (doc 12 D2 steps 4-5) ------------------------------------------------
    def build_summary(self, outcome: str, record_save: bool = False) -> stats_mod.MatchSummary:
        r = stats_mod.round_reached(self.world)
        if record_save and not self._recorded_best:
            self._recorded_best = True
            new_best = self.app.save.record_round(self.world.difficulty, r)
        else:
            prev = int(self.app.save.get(f"best_round_{self.world.difficulty}") or 0)
            new_best = r > 0 and r > prev
        return self.stats.build_summary(self.world, outcome, new_best=new_best)

    def begin_ending(self, outcome: str, instant: bool = False) -> None:
        """Start death ('Mortuus es') or victory ('Vicisti') sequence. `instant=True` for `screen death|victory`."""
        if self.ending is not None and not instant:
            return
        if self.pause_menu.is_open():
            self.pause_menu.hide()
        summary = self.build_summary(outcome, record_save=not instant)
        self.ending = {
            "outcome": outcome,
            "summary": summary,
            "elapsed": float(balance.DEATH_FADE_TO_BLACK) if instant else 0.0,
            "manual": instant,
        }
        if instant:
            self.app.clock.set_slowmo(1.0)
            self.app.clock.pause("menu")
        elif outcome == "death":
            self.app.clock.set_slowmo(balance.DEATH_SLOWMO_SCALE)

    def open_stats_screen(self) -> stats_mod.MatchSummary:
        """Shared transition into StatsScene (used by both the ending sequence and `screen stats`).
        Reuses an active ending summary and transfers pending timers once."""
        if self.ending is not None:
            summary = self.ending["summary"]
            if self.ending.get("manual"):
                self.app.clock.resume("menu")
        else:
            outcome = "victory" if self.world.rounds.phase == "won" else "death"
            summary = self.build_summary(outcome, record_save=False)
        self.app.clock.set_slowmo(1.0)
        timers, self.timers = self.timers, []
        self.app.open_stats(summary, timers=timers)
        return summary

    def _finish_ending(self) -> None:
        if self.ending is not None:
            self.open_stats_screen()

    # ---- input -----------------------------------------------------------------------------------
    def handle_event(self, event) -> bool:
        if self.ending is not None:
            can_skip = self.ending["manual"] or self.ending["elapsed"] >= balance.DEATH_FADE_TO_BLACK * 0.5
            if can_skip and (
                (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
                or (event.type == pygame.KEYDOWN and event.key in _END_SKIP_KEYS)
            ):
                self._finish_ending()
            return True
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 2 and self.app.dev is not None
                and pygame.key.get_mods() & pygame.KMOD_SHIFT):
            x, y = self.mouse_tile()
            ok, out = self.app.run_command(f"tp {x:.2f} {y:.2f}", source="shift+middle click")
            for line in out:
                self.app.dev.message(line, balance.COLOR_DEV_OK if ok else balance.COLOR_DEV_ERROR)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 2 and self.app.dev is not None:
            x, y = self.mouse_tile()
            ok, out = self.app.run_command(f"inspect at {x:.2f} {y:.2f}", source="middle click")
            for line in out:
                self.app.dev.message(line, balance.COLOR_DEV_OK if ok else balance.COLOR_DEV_ERROR)
            return True
        return self._weapon_input(event)

    def _weapon_input(self, event) -> bool:
        """Left click, R, 1 / 2 / 3, Q, the mouse wheel -> the weapons' plain functions (doc 01 §8)."""
        world = self.world
        p = world.player
        if p.dead or self.app.clock.paused or self.camera.mode == "free":
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            weapons.press_fire(world, p)
            return True
        if event.type == pygame.MOUSEWHEEL and event.y:
            weapons.cycle(world, p, -event.y)
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r:
                weapons.press_reload(world, p)
                return True
            if event.key == pygame.K_q:
                weapons.toggle_melee(world, p)
                return True
            slot = _SLOT_KEYS.get(event.key)
            if slot is not None and slot < balance.WEAPON_SLOTS:
                weapons.select(world, p, slot)
                return True
        return False

    def mouse_tile(self) -> tuple[float, float]:
        """The mouse in world tiles (window -> internal surface -> world)."""
        _window, (ix, iy) = self.app.screen.mouse()
        wx, wy = self.camera.screen_to_world(ix, iy)
        return wx / balance.TILE_PX, wy / balance.TILE_PX

    def read_intent(self) -> player_sys.Intent:
        """WASD (opposite keys cancel), Shift, the mouse. Free camera: the keys fly the camera instead."""
        if self.ending is not None:
            return player_sys.Intent()
        inp = self.app.input
        aim = self.mouse_tile()
        if self.camera.mode == "free":
            return player_sys.Intent(aim=aim)
        mx = inp.key_held(pygame.K_d) - inp.key_held(pygame.K_a)
        my = inp.key_held(pygame.K_s) - inp.key_held(pygame.K_w)
        return player_sys.Intent(mx, my, inp.any_key_held(_FAST), aim, fire=inp.mouse_held(1),
                                 use=inp.key_held(pygame.K_e))

    # ---- per frame -------------------------------------------------------------------------------
    def update(self, dt: float) -> None:
        """One game step (only while the game clock runs)."""
        if self.ending is not None:
            # Slow-mo is applied in Clocks.advance(), so world.time, movement, and effects stay in sync.
            if self.ending["outcome"] == "death" and self.ending["elapsed"] < balance.DEATH_SLOWMO_TIME:
                self.world.update(dt)
            self._run_timers()
            return
        player_sys.set_intent(self.world.player, self.read_intent())
        self.world.update(dt)
        if self.camera.mode == "follow":
            px = balance.TILE_PX
            cam = self.camera
            self.world.visibility.mark_seen(self.world, cam.x / px, cam.y / px, (cam.x + cam.w) / px,
                                            (cam.y + cam.h) / px)
        self._run_timers()
        if self.world.player.dead:
            self.begin_ending("death")
        elif self.world.rounds.phase == "won":
            self.begin_ending("victory")

    def _run_timers(self) -> None:
        while self.timers and self.world.time >= self.timers[0][0] - balance.TIME_EPSILON:
            _due, _n, line = self.timers.pop(0)          # `after`: a command at a game time (scenarios)
            ok, out = self.app.run_command(line, source="after")
            if self.app.dev is not None:
                for text in out:
                    self.app.dev.message(text, balance.COLOR_DEV_OK if ok else balance.COLOR_DEV_ERROR)

    def update_view(self, dt: float) -> None:
        """Every frame on real (capped) time, also while frozen: camera, menus, fades, flow budget."""
        self.world.begin_frame()
        if self.fade_in > 0:
            self.fade_in = max(0.0, self.fade_in - dt)
        self.pause_menu.update(dt)
        if self.ending is not None and not self.ending["manual"]:
            self.ending["elapsed"] += dt
            if self.ending["outcome"] == "death" and self.ending["elapsed"] >= balance.DEATH_SLOWMO_TIME:
                self.app.clock.set_slowmo(1.0)
            if self.ending["elapsed"] >= balance.DEATH_FADE_TO_BLACK + balance.END_TITLE_HOLD:
                self._finish_ending()
                return
        inp = self.app.input
        if self.camera.mode == "follow":
            p = self.world.player
            _window, (mx, my) = self.app.screen.mouse()
            lean = (0.0, 0.0) if (p.dead or self.ending is not None) else self.camera.lean(mx, my)
            px = balance.TILE_PX
            self.camera.follow(p.x * px, p.y * px, lean, dt)
            return
        dx = inp.any_key_held(_RIGHT) - inp.any_key_held(_LEFT)
        dy = inp.any_key_held(_DOWN) - inp.any_key_held(_UP)
        if dx or dy:
            speed = balance.CAMERA_FREE_SPEED * balance.TILE_PX / self.camera.zoom
            if inp.any_key_held(_FAST):
                speed *= balance.CAMERA_FREE_FAST_MULT
            if dx and dy:
                speed *= math.sqrt(0.5)       # same speed on diagonals
            self.camera.move(dx * speed * dt, dy * speed * dt)

    def draw(self, target: pygame.Surface) -> None:
        dev = self.app.dev
        overlays = dev.world_overlay_drawer(self) if dev is not None else None
        self.renderer.draw(target, self.camera, overlays)

        if self.ending is not None:
            self.hud.set_cursor(True)
            self._draw_ending(target)
            return

        menu_open = self.pause_menu.is_open() or self.app.input.modal_open() is not None
        full_open = not menu_open and self.minimap.fullmap_open()
        if not menu_open:
            self.prompts.draw(target, self.world)
        self.hud.draw(target, self.world, menu_open)
        if not full_open:
            self.minimap.draw_corner(target)
        self.messages.draw(target, self.world.time)
        if full_open:
            self.minimap.draw_full(target)
        if self.fade_in > 0 and balance.MATCH_FADE_IN_TIME > 0:
            widgets.draw_dim(target, round(255 * (self.fade_in / balance.MATCH_FADE_IN_TIME)))
        self.pause_menu.draw(target)

    def _draw_ending(self, target: pygame.Surface) -> None:
        end = self.ending
        k = min(1.0, end["elapsed"] / balance.DEATH_FADE_TO_BLACK) if balance.DEATH_FADE_TO_BLACK > 0 else 1.0
        widgets.draw_dim(target, round(balance.DEATH_OVERLAY_ALPHA * k))
        if k <= 0.1:
            return
        title_alpha = round(255 * min(1.0, (k - 0.1) / 0.9))
        sw, sh = target.get_size()
        assets = self.app.assets
        won = end["outcome"] == "victory"
        text = texts.VICTORY_TITLE if won else texts.DEATH_TITLE
        color = balance.COLOR_VICTORY_TEXT if won else balance.COLOR_DEATH_TEXT
        shadow = assets.text("title", balance.FONT_SIZE_DEATH, text, balance.COLOR_OUTLINE)
        surf = assets.text("title", balance.FONT_SIZE_DEATH, text, color)
        if title_alpha < 255:
            shadow = shadow.copy()
            shadow.set_alpha(title_alpha)
            surf = surf.copy()
            surf.set_alpha(title_alpha)
        rect = surf.get_rect(center=(sw // 2, sh // 2))
        target.blit(shadow, rect.move(3, 3))
        target.blit(surf, rect)
        if end["manual"] or k >= 0.85:
            hint = assets.text("ui", balance.FONT_SIZE_UI, texts.END_CONTINUE, balance.COLOR_MENU_MUTED)
            target.blit(hint, hint.get_rect(center=(sw // 2, sh // 2 + surf.get_height() // 2 + 28)))

    def debug_info(self) -> dict:
        cx, cy = self.camera.center
        px = balance.TILE_PX
        tx, ty = int(cx // px), int(cy // px)
        rooms = self.state.rooms_at(tx, ty)
        info = {
            "scenario": self.scenario,
            "camera": f"{self.camera.mode} · tile {tx},{ty}",
            "tile": self.state.kind_name(tx, ty),
            "room": ",".join(self.map_data.room_name(r) for r in rooms) or "-",
            "chunks": f"{self.renderer.chunks_drawn}/{len(self.renderer.chunks.chunks)}",
        }
        if self.camera.zoom != 1:
            info["zoom"] = f"{self.camera.zoom:g}"
        return info


# ---- commands (doc 13 §13.2, §9) -----------------------------------------------------------------
def register_commands(reg) -> None:
    def cam_show(ctx):
        cam = ctx.require_match().camera
        cx, cy = cam.center
        px = balance.TILE_PX
        return f"Camera {cam.mode}, zoom {cam.zoom:g}, center tile {int(cx // px)},{int(cy // px)}."

    def cam_free(ctx):
        ctx.require_match().camera.mode = "free"
        return "Free camera: WASD / arrows fly it (Shift = faster). The player stands still until 'cam follow'."

    def cam_follow(ctx):
        ctx.require_match().camera.mode = "follow"
        return "The camera follows the player (leaning toward the mouse)."

    def cam_zoom(ctx, x):
        cam = ctx.require_match().camera
        want = x.apply(cam.zoom)
        if want <= 0:
            raise CommandError(f"Zoom must stay above 0 (asked for {want:g}).")
        got = cam.set_zoom(want)
        note = "" if abs(got - want) < 1e-9 else f" (limit {balance.CAMERA_ZOOM_MIN:g}-{balance.CAMERA_ZOOM_MAX:g})"
        return f"Zoom {got:g}{note}."

    def reload_map(ctx):
        scene = ctx.require_match()
        view = (scene.camera.center, scene.camera.zoom)
        out = ctx.reset_scenario(view=view)          # a fresh match reads the map files again
        new = ctx.require_match()
        return [f"Map reloaded and chunks re-baked ({len(new.renderer.chunks.chunks)} chunks)."] + out

    reg.add("cam", cam_show, help="camera mode, zoom and position")
    reg.add("cam free", cam_free, help="free camera (WASD / arrows); the player stands still")
    reg.add("cam follow", cam_follow, help="camera follows the player (the default)")
    reg.add("cam zoom", cam_zoom, args=[Arg("x", AMOUNT, help="1 = normal, 0.5 = see twice as far; +n / -n add")],
            help="zoom out / in (test view)", example="cam zoom 0.5")
    reg.add("reload map", reload_map, help="map files again, re-bake chunks, restart the scenario")

    def after(ctx, seconds, line):
        scene = ctx.require_match()
        due = scene.world.time + seconds
        scene.timers.append((due, len(scene.timers), line.strip()))
        scene.timers.sort()
        return f"'{line.strip()}' runs at game time {due:.2f} s."

    def line_ok(v):
        try:
            calls = reg.parse(v, None)
        except CommandError as e:
            return str(e)
        if any(c.command.name == "after" for c in calls):
            return "an 'after' line can't hold another 'after'"
        return None

    def secs_ok(v):
        return None if v >= 0 else "must be 0 or more seconds"

    reg.add("after", after, args=[Arg("seconds", FLOAT, check=secs_ok, help="game seconds from now"),
                                  Arg("line", REST, check=line_ok, help="one command line")],
            help="test tool: run a command later (game time; scenarios use it for timed steps)",
            example="after 2 kill zombie")
