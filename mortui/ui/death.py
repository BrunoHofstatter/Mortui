"""Death screen (slice 3 stand-in for doc 12 D2 step 4): the world darkened, "Mortuus es" in the title
font, a Restart button. It pauses the game (pause owner `menu`) and takes all input while open. Slow
motion, the fade and the stats screen arrive in slices 9-10.

It is an input layer (core/input.py) placed above the game: the click or key that restarts is eaten, so it
never reaches the new match. Restart calls App.restart_match, the same function as the `restart` command.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts

_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


class DeathScreen:
    name = "death"
    modal = True
    listens_closed = False

    def __init__(self, app):
        self.app = app
        self.open = False
        self.closed = False                    # the match left the stack: never open again

    def is_open(self) -> bool:
        return self.open and not self.closed

    def show(self) -> None:
        if self.open or self.closed:
            return
        self.open = True
        self.app.clock.pause("menu")

    def close(self) -> None:
        self.closed = True
        self.app.input.remove_layer(self)

    def button_rect(self) -> pygame.Rect:
        w, h = balance.BUTTON_SIZE
        title_h = self.app.assets.font("title", balance.FONT_SIZE_DEATH).get_linesize()
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        return pygame.Rect(cx - w // 2, cy + title_h // 2 + balance.BUTTON_GAP - h // 2, w, h)

    def handle_event(self, event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            if self.button_rect().collidepoint(pos):
                self._restart()
        elif event.type == pygame.KEYDOWN and event.key in _KEYS:
            self._restart()
        return True

    def _restart(self) -> None:
        self.open = False
        self.app.restart_match()

    def draw(self, target: pygame.Surface) -> None:
        if not self.is_open():
            return
        assets = self.app.assets
        shade = pygame.Surface(target.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, balance.DEATH_OVERLAY_ALPHA))
        target.blit(shade, (0, 0))
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        title = assets.text("title", balance.FONT_SIZE_DEATH, texts.DEATH_TITLE, balance.COLOR_DEATH_TEXT)
        target.blit(title, title.get_rect(center=(cx, cy - title.get_height() // 2)))
        rect = self.button_rect()
        _window, mouse = self.app.screen.mouse()
        hover = rect.collidepoint(mouse)
        pygame.draw.rect(target, balance.COLOR_BUTTON_HOVER if hover else balance.COLOR_BUTTON, rect)
        pygame.draw.rect(target, balance.COLOR_BUTTON_BORDER, rect, 2)
        label = assets.text("ui", balance.FONT_SIZE_UI, texts.DEATH_RESTART, balance.COLOR_BUTTON_TEXT)
        target.blit(label, label.get_rect(center=rect.center))
