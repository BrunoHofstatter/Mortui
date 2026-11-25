"""Scene interface. The App keeps a stack; only the top scene gets input, update and draw."""

from __future__ import annotations

import pygame


class Scene:
    def __init__(self, app):
        self.app = app

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True if the event was used (eaten)."""
        return False

    def update(self, dt: float) -> None:
        """One game step (game clock). Not called while paused."""

    def update_view(self, dt: float) -> None:
        """Every frame on real (capped) time, also while the game is paused: camera, menus' own motion."""

    def draw(self, target: pygame.Surface) -> None:
        pass

    def close(self) -> None:
        """Called when the scene leaves the stack (unregister refresh hooks here)."""

    def debug_info(self) -> dict:
        return {}
