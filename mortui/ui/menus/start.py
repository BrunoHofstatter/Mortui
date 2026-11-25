"""Start screen menu (slice 9 basic flow; slice 24 expands to the full Main Menu).

Play Easy · Play Hard · Quit. Uses the shared C4 panel and button look (ui/widgets.py).
Mouse click or number keys (1 / 2 / 3); Esc quits.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts
from mortui.ui import widgets

_NUM_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}


class StartMenu:
    def __init__(self, app):
        self.app = app
        self.elapsed = 0.0
        self.buttons: list[widgets.Button] = []
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self._layout()

    def _layout(self) -> None:
        bw, bh = balance.BUTTON_SIZE
        gap = balance.MENU_BUTTON_GAP
        pad = balance.MENU_PAD_PX
        pw = max(balance.START_PANEL_WIDTH, bw + 2 * pad)
        items = [
            (texts.START_PLAY_EASY, "easy", "1"),
            (texts.START_PLAY_HARD, "hard", "2"),
            (texts.START_QUIT, "quit", "3"),
        ]
        ph = len(items) * bh + (len(items) - 1) * gap + 2 * pad
        cx = balance.SCREEN_W // 2
        cy = balance.SCREEN_H // 2 + 54
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        self.buttons = []
        y = self.panel_rect.top + pad
        for label, action, key_hint in items:
            rect = pygame.Rect(cx - bw // 2, y, bw, bh)
            self.buttons.append(widgets.Button(rect, label, action, key_hint=key_hint))
            y += bh + gap

    def update(self, dt: float) -> None:
        self.elapsed += dt
        _w, mouse = self.app.screen.mouse()
        for btn in self.buttons:
            btn.update_hover(mouse)

    def handle_event(self, event) -> str | None:
        """Returns the chosen action ('easy' | 'hard' | 'quit') or None."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            for btn in self.buttons:
                if btn.hit(pos):
                    return btn.action
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return self.buttons[-1].action if self.buttons[-1].trigger() else None
            idx = _NUM_KEYS.get(event.key)
            if idx is not None and 0 <= idx < len(self.buttons):
                if self.buttons[idx].trigger():
                    return self.buttons[idx].action
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.buttons[0].trigger():
                    return self.buttons[0].action
        return None

    def draw(self, target: pygame.Surface) -> None:
        widgets.draw_panel(target, self.panel_rect, open_k=1.0)
        for btn in self.buttons:
            btn.draw(target, self.app.assets, open_k=1.0)
