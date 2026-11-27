"""Main menu scene (doc 12 D1, slice 24): the menu pages over a dark, slowly moving view of the mansion.

The background is a world nobody plays in (seed MENU_BG_SEED), drawn with the normal renderer: the Music Room
around the start spot, power off (candles flicker through the lighting's mood), the player hidden, the camera
swaying slowly (MENU_DRIFT_*), darkened by MENU_BG_DARKEN and faded in from black. The zombie shambling past now
and then is slice 43. If the map can't be built, the menu still works over a plain background (an error event).
"""

from __future__ import annotations

import math
import traceback

import pygame

import balance
from mortui.core import loader, paths
from mortui.core import scenarios as sc_mod
from mortui.core.commands import CHOICE, Arg, CommandError
from mortui.mapdata import MapData
from mortui.render.camera import Camera
from mortui.render.renderer import Renderer
from mortui.scenes.base import Scene
from mortui.ui import widgets
from mortui.ui.menus.main import PAGES, MainMenu
from mortui.world.mapstate import MapState
from mortui.world.world import World


class MenuBackground:
    def __init__(self, app):
        self.app = app
        self.time = 0.0
        self.world = World(MapState(MapData.load(paths.map_base(balance.MAP_NAME))), balance.MENU_BG_SEED,
                           app.clock, app.events, "menu", sc_mod.DIFFICULTIES[0])
        px = balance.TILE_PX
        p = self.world.player
        self.home = (p.x * px, p.y * px)
        # Only the chunks the drifting camera can show are baked (the whole map costs ~0.5 s, this a fraction).
        reach_x = balance.MENU_DRIFT_TILES[0] + balance.SCREEN_W / px / 2 + 1
        reach_y = balance.MENU_DRIFT_TILES[1] + balance.SCREEN_H / px / 2 + 1
        region = (int(p.x - reach_x), int(p.y - reach_y), int(p.x + reach_x), int(p.y + reach_y))
        self.renderer = Renderer(self.world, app.assets, region=region)
        self.renderer.show_player = False
        self.camera = Camera(self.world.map.width * px, self.world.map.height * px)
        self.camera.center_on(*self.home)
        self.world.visibility.update(self.world, 0.0)
        self.sync_fx()

    def sync_fx(self) -> None:
        r = self.renderer
        r.lighting.lights_on = self.app.fx_lights
        r.lighting.vignette_on = self.app.fx_vignette
        r.lighting.mood_on = self.app.fx_mood
        r.effects.shake_enabled = False

    def refresh(self, changed: list[str]) -> None:
        self.renderer.refresh(changed)

    def drift(self, t: float) -> tuple[float, float]:
        """The camera center at menu time t: two slow sways (x, y) around the start spot."""
        px = balance.TILE_PX
        (ax, ay), (tx, ty) = balance.MENU_DRIFT_TILES, balance.MENU_DRIFT_PERIOD
        return (self.home[0] + ax * px * math.sin(2 * math.pi * t / tx),
                self.home[1] + ay * px * math.sin(2 * math.pi * t / ty))

    def update(self, dt: float) -> None:
        self.time += dt
        self.camera.center_on(*self.drift(self.time))
        self.world.visibility.update(self.world, dt)

    def draw(self, target: pygame.Surface) -> None:
        self.renderer.draw(target, self.camera)
        widgets.draw_dim(target, balance.MENU_BG_DARKEN)


class MainMenuScene(Scene):
    def __init__(self, app, page: str = "main"):
        super().__init__(app)
        self.scenario = "menu"
        self.background: MenuBackground | None = None
        self.elapsed = 0.0
        try:
            self.background = MenuBackground(app)
        except Exception as e:  # noqa: BLE001 - a broken map must not take the menu with it
            app.events.emit("error", f"main menu background not built ({type(e).__name__}: {e})\n"
                                     f"{traceback.format_exc()}")
        self.menu = MainMenu(app, page=page)
        pygame.mouse.set_visible(True)
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        self.menu.refresh(changed)
        if self.background is not None:
            self.background.refresh(changed)

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)

    def sync_fx(self) -> None:
        if self.background is not None:
            self.background.sync_fx()

    def reload_assets(self) -> None:
        if self.background is not None:
            self.background.refresh(list(self.background.renderer._ASSET_NAMES))

    def set_page(self, page: str) -> None:
        self.menu.set_page(page)

    def handle_event(self, event) -> bool:
        action = self.menu.handle_event(event)
        if action in ("easy", "hard"):
            self.app.start_play(action)
        elif action and action.startswith("slide:"):
            pres = self.app.presentation
            try:
                pres.load_slide(pres.part, int(action[6:]), "menu")
            except CommandError:
                pass                                    # pres.last_error shows under the slide list
        elif action == "quit":
            self.app.running = False
        return True                                     # the menu owns the screen: nothing leaks anywhere

    def update_view(self, dt: float) -> None:
        pygame.mouse.set_visible(True)
        self.elapsed += dt
        if self.background is not None:
            self.background.update(dt)
        self.menu.update(dt)

    def draw(self, target: pygame.Surface) -> None:
        if self.background is not None:
            self.background.draw(target)
        else:
            target.fill(balance.COLOR_BACKGROUND)
        fade = balance.MENU_BG_FADE_IN
        if fade > 0 and self.elapsed < fade:
            widgets.draw_dim(target, round(255 * (1.0 - self.elapsed / fade)))
        self.menu.draw(target)

    def debug_info(self) -> dict:
        info = {"scene": "main menu"}
        info.update(self.menu.debug_info())
        if self.background is not None:
            cx, cy = self.background.camera.center
            px = balance.TILE_PX
            info["background"] = f"tile {int(cx // px)},{int(cy // px)} · drift {self.background.time:.1f} s · " \
                                 f"chunks {self.background.renderer.chunks_drawn}"
        else:
            info["background"] = "none (plain)"
        return info


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def menu(ctx, page=None):
        scene = ctx.scene
        if page is None:
            if not isinstance(scene, MainMenuScene):
                return "Not on the main menu ('screen menu' or 'menu <page>' opens it)."
            return f"Main menu, page {scene.menu.page}."
        if isinstance(scene, MainMenuScene):
            scene.set_page(page)
        else:
            ctx.open_main_menu(page=page)
        return f"Main menu: {page} page."

    reg.add("menu", menu, args=[Arg("page", CHOICE, optional=True, choices=list(PAGES), what="menu page")],
            help="open the main menu on a page (main / play / settings / controls / present / slides); no page = "
                 "which one shows",
            example="menu settings")
