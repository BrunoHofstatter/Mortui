"""Match scene: the World (pure state), its renderer and the camera.

Slice 0: the sandbox map with a free camera (WASD / arrows, Shift = faster).
Slice 1: the World with its seed and rng streams; game steps from the clock; the camera runs on real
time so it keeps working while the game is frozen; `cam` and `reload map` commands.
Slice 2: built from a Scenario (id, difficulty, seed) by App.start_match, the one way a match starts.
Building a scene has no side effects: the app swaps it in, then opens the log and resets the clocks.
Later slices add the player, creatures, rounds, the HUD and the camera follow.
"""

from __future__ import annotations

import pygame

import balance
from mortui.core import loader, paths
from mortui.core.commands import AMOUNT, Arg, CommandError
from mortui.core.scenarios import Scenario
from mortui.data import texts
from mortui.mapdata import MapData
from mortui.render.camera import Camera
from mortui.render.renderer import Renderer
from mortui.scenes.base import Scene
from mortui.world.mapstate import MapState
from mortui.world.world import World

_LEFT = (pygame.K_a, pygame.K_LEFT)
_RIGHT = (pygame.K_d, pygame.K_RIGHT)
_UP = (pygame.K_w, pygame.K_UP)
_DOWN = (pygame.K_s, pygame.K_DOWN)
_FAST = (pygame.K_LSHIFT, pygame.K_RSHIFT)


class MatchScene(Scene):
    def __init__(self, app, scenario: Scenario, view: tuple | None = None):
        super().__init__(app)
        self.scenario_info = scenario
        self.scenario = scenario.id
        self.map_data = MapData.load(paths.map_base(balance.MAP_NAME))
        self.world = World(MapState(self.map_data), scenario.seed, app.clock, app.events, scenario.id,
                           scenario.difficulty)
        self.state = self.world.map
        self.renderer = Renderer(self.state, app.assets)
        px = balance.TILE_PX
        self.camera = Camera(self.state.width * px, self.state.height * px)
        if view is not None:                         # `reload map` keeps the view
            (cx, cy), zoom = view
            self.camera.zoom = zoom
            self.camera.center_on(cx, cy)
        else:
            start = self.state.player_start()
            if start is not None:
                cx, cy = start.center
                self.camera.center_on(cx * px, cy * px)
        app.assets.font("title", balance.FONT_SIZE_TITLE)   # load now, not on the first frame
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        """F5: values this scene copied at creation."""
        self.renderer.refresh(changed)
        if any(n in changed for n in ("CAMERA_ZOOM_MIN", "CAMERA_ZOOM_MAX")):
            self.camera.set_zoom(self.camera.zoom)

    def reload_assets(self) -> None:
        self.renderer.refresh(list(self.renderer._ASSET_NAMES))
        self.app.assets.font("title", balance.FONT_SIZE_TITLE)

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)

    # ---- per frame -------------------------------------------------------------------------------
    def update(self, dt: float) -> None:
        """One game step (only while the game clock runs)."""
        self.world.update(dt)

    def update_view(self, dt: float) -> None:
        """Every frame on real (capped) time, also while frozen: the camera."""
        inp = self.app.input
        if self.camera.mode != "free":
            return
        dx = inp.any_key_held(_RIGHT) - inp.any_key_held(_LEFT)
        dy = inp.any_key_held(_DOWN) - inp.any_key_held(_UP)
        if dx or dy:
            speed = balance.CAMERA_FREE_SPEED * balance.TILE_PX / self.camera.zoom
            if inp.any_key_held(_FAST):
                speed *= balance.CAMERA_FREE_FAST_MULT
            if dx and dy:
                speed *= 0.7071067811865476   # same speed on diagonals
            self.camera.move(dx * speed * dt, dy * speed * dt)

    def draw(self, target: pygame.Surface) -> None:
        dev = self.app.dev
        overlays = dev.world_overlay_drawer(self) if dev is not None else None
        self.renderer.draw(target, self.camera, overlays)
        # Placeholder title until the HUD / start screen exist (slice 9). Shows the title font works.
        title = self.app.assets.text("title", balance.FONT_SIZE_TITLE, texts.GAME_TITLE, balance.COLOR_TITLE_TEXT)
        target.blit(title, (balance.DEV_TEXT_MARGIN * 2, balance.DEV_TEXT_MARGIN))

    def debug_info(self) -> dict:
        cx, cy = self.camera.center
        px = balance.TILE_PX
        tx, ty = int(cx // px), int(cy // px)
        rooms = self.state.rooms_at(tx, ty)
        info = {
            "scenario": self.scenario,
            "camera tile": f"{tx},{ty}",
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
        return "Free camera: WASD / arrows fly it (Shift = faster)."

    def cam_follow(ctx):
        raise CommandError("Nothing to follow yet: the camera follows the player once it exists (slice 3).")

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
    reg.add("cam free", cam_free, help="free camera (WASD / arrows)")
    reg.add("cam follow", cam_follow, help="camera follows the player")
    reg.add("cam zoom", cam_zoom, args=[Arg("x", AMOUNT, help="1 = normal, 0.5 = see twice as far; +n / -n add")],
            help="zoom out / in (test view)", example="cam zoom 0.5")
    reg.add("reload map", reload_map, help="map files again, re-bake chunks, restart the scenario")
