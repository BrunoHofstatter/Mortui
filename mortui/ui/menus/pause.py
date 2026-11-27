"""Pause menu (doc 12 C4, D2 step 3): centered, game dimmed, pauses with pause owner 'pause'.

Buttons: Resume · Settings · Quit match (slice 24 adds Settings: the same page as the main menu's,
ui/menus/settings.py; its Esc / Back returns here, the game stays paused).
Quit match asks once: "Quit this match? It won't be saved." (Quit · Cancel).
Esc opens while playing, leaves Settings, cancels quit confirmation, or closes the pause menu (eaten by InputRouter).
"""

from __future__ import annotations

import weakref

import pygame

import balance
from mortui import audio
from mortui.data import texts
from mortui.ui import widgets
from mortui.ui.menus.settings import LAYOUT_KEYS as SETTINGS_LAYOUT_KEYS, SettingsPage

audio.register("pause_open", "pause_close")

_NUM_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}
_CLOSE_KEYS = (pygame.K_ESCAPE, pygame.K_e)
_LAYOUT_KEYS = ("BUTTON_SIZE", "MENU_BUTTON_GAP", "MENU_PAD_PX", "PAUSE_PANEL_WIDTH",
                "FONT_SIZE_MENU_TITLE", "FONT_SIZE_MENU_BUTTON", "FONT_SIZE_UI")


class PauseMenu:
    name = "pause"
    modal = True
    listens_closed = True

    def __init__(self, app, scene):
        self.app = app
        self._scene = weakref.ref(scene)
        self.open = False
        self.closed = False
        self.confirming_quit = False
        self.view = "main"                    # "main" | "settings"
        self.elapsed = 0.0
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self.buttons: list[widgets.Button] = []
        app.assets.font("title", balance.FONT_SIZE_MENU_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)
        self.settings = SettingsPage(app)

    def refresh(self, changed: list[str]) -> None:
        self.settings.refresh(changed)
        if self.open and any(k in changed for k in _LAYOUT_KEYS + SETTINGS_LAYOUT_KEYS):
            self._build_buttons()

    def is_open(self) -> bool:
        return self.open and not self.closed

    def show(self) -> None:
        if self.open or self.closed:
            return
        self.open = True
        self.confirming_quit = False
        self.view = "main"
        self.elapsed = 0.0
        self._build_buttons()
        self.app.clock.pause("pause")
        audio.play("pause_open")
        self.app.events.emit("dev", "pause menu open")

    def hide(self) -> None:
        if not self.open:
            return
        self.open = False
        self.confirming_quit = False
        self.view = "main"
        self.app.clock.resume("pause")
        audio.play("pause_close")
        self.app.events.emit("dev", "pause menu closed")

    def close(self) -> None:
        if self.open:
            self.app.clock.resume("pause")
        self.open = False
        self.closed = True
        self._scene = None
        self.app.input.remove_layer(self)

    def _build_buttons(self) -> None:
        bw, bh = balance.BUTTON_SIZE
        gap = balance.MENU_BUTTON_GAP
        pad = balance.MENU_PAD_PX
        title_h = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        if self.confirming_quit:
            msg_h = self.app.assets.font("ui", balance.FONT_SIZE_UI).get_linesize() + 18
            items = [(texts.CONFIRM_QUIT, "confirm_quit", "1"), (texts.CONFIRM_CANCEL, "cancel_quit", "2")]
        else:
            msg_h = 0
            items = [(texts.PAUSE_RESUME, "resume", "1"), (texts.PAUSE_SETTINGS, "settings", "2"),
                     (texts.PAUSE_QUIT, "ask_quit", "3")]
        pw = max(balance.PAUSE_PANEL_WIDTH, bw + 2 * pad)
        ph = pad + title_h + 18 + msg_h + len(items) * bh + (len(items) - 1) * gap + pad
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        y = self.panel_rect.top + pad + title_h + 18 + msg_h
        self.buttons = []
        for label, action, key_hint in items:
            self.buttons.append(widgets.Button(pygame.Rect(cx - bw // 2, y, bw, bh), label, action, key_hint=key_hint))
            y += bh + gap

    def show_settings(self) -> None:
        """Settings over the paused game (also the `pause settings` command)."""
        if not self.is_open():
            self.show()
        self.view = "settings"
        self.settings.open()
        self.app.events.emit("dev", "pause menu: settings")

    def update(self, dt: float) -> None:
        if not self.is_open():
            return
        self.elapsed += dt
        if self.view == "settings":
            self.settings.update(dt)
            return
        _w, mouse = self.app.screen.mouse()
        for btn in self.buttons:
            btn.update_hover(mouse)

    def handle_event(self, event) -> bool:
        if self.closed:
            return False
        if not self.open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                scene = self._scene() if self._scene is not None else None
                if scene is not None and scene.ending is None:
                    self.show()
                    return True
            return False

        if self.view == "settings":
            if self.settings.handle_event(event) == "back":
                self.view = "main"
                self.elapsed = 0.0
                self._build_buttons()
            return True
        if event.type == pygame.KEYDOWN:
            if event.key in _CLOSE_KEYS:
                if self.confirming_quit:
                    self.confirming_quit = False
                    self._build_buttons()
                else:
                    self.hide()
                return True
            idx = _NUM_KEYS.get(event.key)
            if idx is not None and 0 <= idx < len(self.buttons) and self.buttons[idx].trigger():
                self._run(self.buttons[idx].action)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.buttons and self.buttons[0].trigger():
                    self._run(self.buttons[0].action)
                    return True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            for btn in self.buttons:
                if btn.hit(pos):
                    self._run(btn.action)
                    return True
        return True

    def _run(self, action: str) -> None:
        if action == "resume":
            self.hide()
        elif action == "settings":
            self.show_settings()
        elif action == "ask_quit":
            self.confirming_quit = True
            self._build_buttons()
        elif action == "cancel_quit":
            self.confirming_quit = False
            self._build_buttons()
        elif action == "confirm_quit":
            self.hide()
            self.app.open_main_menu()

    def draw(self, target: pygame.Surface) -> None:
        if not self.is_open():
            return
        if self.view == "settings":
            widgets.draw_dim(target, round(255 * (1.0 - balance.MENU_DIM)))
            self.settings.draw(target)
            return
        k = min(1.0, self.elapsed / balance.MENU_OPEN_TIME) if balance.MENU_OPEN_TIME > 0 else 1.0
        widgets.draw_dim(target, round(255 * (1.0 - balance.MENU_DIM) * k))
        widgets.draw_panel(target, self.panel_rect, open_k=k)
        assets = self.app.assets
        title = assets.text("title", balance.FONT_SIZE_MENU_TITLE, texts.PAUSE_TITLE, balance.COLOR_TITLE_TEXT)
        target.blit(title, title.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        if self.confirming_quit:
            title_h = assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
            msg = assets.text("ui", balance.FONT_SIZE_UI, texts.PAUSE_QUIT_CONFIRM, balance.COLOR_MENU_TEXT)
            target.blit(msg, msg.get_rect(midtop=(self.panel_rect.centerx,
                                                  self.panel_rect.top + balance.MENU_PAD_PX + title_h + 12)))
        for btn in self.buttons:
            btn.draw(target, assets, open_k=k)
