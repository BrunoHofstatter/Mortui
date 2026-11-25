"""The window (plan §2.3).

Normal path ("sdl"): set_mode((1280, 720), SCALED | RESIZABLE). SDL keeps the 1280x720 logical size,
letterboxes to any window size on the GPU and maps the mouse back to 1280x720 for us.
Fallback ("manual", balance.WINDOW_SCALING): we draw to our own 1280x720 surface and scale it into the
window with black bars, and convert the mouse ourselves. Everything else only sees `screen.surface`
and `screen.to_internal()`, so switching costs nothing elsewhere.
"""

from __future__ import annotations

import sys

import pygame

import balance


def set_dpi_awareness() -> None:
    """Windows: without this, a 150 % display scale blurs the window. Call before set_mode."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError, ImportError):
        pass


class Screen:
    def __init__(self, title: str):
        set_dpi_awareness()
        self.size = (balance.SCREEN_W, balance.SCREEN_H)
        self.mode = balance.WINDOW_SCALING
        self.window: pygame.Surface | None = None
        self.surface: pygame.Surface
        if self.mode == "sdl":
            try:
                self.surface = pygame.display.set_mode(self.size, pygame.SCALED | pygame.RESIZABLE)
                self.window = self.surface
            except pygame.error:
                self.mode = "manual"
        if self.mode == "manual":
            self.window = pygame.display.set_mode(self.size, pygame.RESIZABLE)
            self.surface = pygame.Surface(self.size).convert()
        pygame.display.set_caption(title)
        self._dest = pygame.Rect(0, 0, *self.size)

    # ---- per frame -------------------------------------------------------------------------------
    def present(self) -> None:
        if self.mode == "manual":
            win = pygame.display.get_surface()
            ww, wh = win.get_size()
            scale = min(ww / self.size[0], wh / self.size[1])
            w, h = max(1, int(self.size[0] * scale)), max(1, int(self.size[1] * scale))
            self._dest = pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)
            win.fill((0, 0, 0))
            if (w, h) == self.size:
                win.blit(self.surface, self._dest)
            else:
                win.blit(pygame.transform.smoothscale(self.surface, (w, h)), self._dest)
        pygame.display.flip()

    # ---- mouse & window --------------------------------------------------------------------------
    def to_internal(self, pos: tuple[int, int]) -> tuple[float, float]:
        """Window mouse position -> internal 1280x720 position (undo bars and scaling)."""
        if self.mode == "sdl":
            return float(pos[0]), float(pos[1])
        d = self._dest
        return ((pos[0] - d.x) * self.size[0] / d.w, (pos[1] - d.y) * self.size[1] / d.h)

    def set_window_size(self, w: int, h: int) -> None:
        """Resize the real window. Never call set_mode again in sdl mode: it would change the logical size."""
        if self.mode == "sdl":
            from pygame._sdl2.video import Window
            Window.from_display_module().size = (w, h)
        else:
            pygame.display.set_mode((w, h), pygame.RESIZABLE)

    def window_size(self) -> tuple[int, int]:
        if self.mode == "sdl":
            try:
                from pygame._sdl2.video import Window
                return tuple(Window.from_display_module().size)
            except Exception:  # noqa: BLE001 - dummy driver
                return self.size
        return pygame.display.get_surface().get_size()
