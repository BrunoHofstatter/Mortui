"""Start scene (slice 9 basic flow; slice 24 replaces with the full Main Menu + settings + live background).

Title "MORTUI" + Play Easy · Play Hard · Quit. Clicking Play starts a fresh match through App.start_play().
"""

from __future__ import annotations

import pygame

import balance
from mortui.core import loader
from mortui.data import texts
from mortui.scenes.base import Scene
from mortui.ui.menus.start import StartMenu

_LAYOUT_KEYS = ("BUTTON_SIZE", "MENU_BUTTON_GAP", "MENU_PAD_PX", "START_PANEL_WIDTH",
                "FONT_SIZE_DEATH", "FONT_SIZE_MENU_BUTTON")


class StartScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.scenario = "menu"
        self.menu = StartMenu(app)
        app.assets.font("title", balance.FONT_SIZE_DEATH)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)
        pygame.mouse.set_visible(True)
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        if any(k in changed for k in _LAYOUT_KEYS):
            self.menu._layout()

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)

    def handle_event(self, event) -> bool:
        action = self.menu.handle_event(event)
        if action in ("easy", "hard"):
            self.app.start_play(action)
            return True
        if action == "quit":
            self.app.running = False
            return True
        return False

    def update_view(self, dt: float) -> None:
        pygame.mouse.set_visible(True)
        self.menu.update(dt)

    def draw(self, target: pygame.Surface) -> None:
        target.fill(balance.COLOR_BACKGROUND)
        # Subtle warm mansion border frame on the backdrop
        sw, sh = target.get_size()
        pygame.draw.rect(target, balance.COLOR_WALL, (18, 18, sw - 36, sh - 36), 2)
        pygame.draw.rect(target, balance.COLOR_MENU_BORDER, (24, 24, sw - 48, sh - 48), 1)
        assets = self.app.assets
        title_text = texts.GAME_TITLE.upper()
        shadow = assets.text("title", balance.FONT_SIZE_DEATH, title_text, balance.COLOR_OUTLINE)
        title = assets.text("title", balance.FONT_SIZE_DEATH, title_text, balance.COLOR_TITLE_TEXT)
        ty = self.menu.panel_rect.top - 72
        target.blit(shadow, shadow.get_rect(center=(sw // 2 + 3, ty + 3)))
        target.blit(title, title.get_rect(center=(sw // 2, ty)))
        self.menu.draw(target)

    def debug_info(self) -> dict:
        return {"scene": "start"}
