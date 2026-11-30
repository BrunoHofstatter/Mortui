"""The window (plan §2.3).

Normal path ("sdl"): set_mode((1280, 720), SCALED | RESIZABLE). SDL keeps the 1280x720 logical size,
letterboxes to any window size on the GPU and maps the mouse back to 1280x720 for us.
pygame-ce turns on SDL's *integer* scaling for SCALED windows: a window narrower than 1280 then shows
nothing and a 1366x768 screen never scales above 1x. So we switch integer scaling off through SDL itself
(ctypes) and lower the window's minimum size. If that fails, the window still works at 1x and up.
Fallback ("manual", balance.WINDOW_SCALING): we draw to our own 32-bit 1280x720 surface and scale it into
the window with black bars, and convert the mouse ourselves. Everything else only sees
`screen.surface` and `screen.to_internal()`, so switching costs nothing elsewhere.
"""

from __future__ import annotations

import os
import sys

import pygame

import balance
from mortui.core import paths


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


def _sdl_library():
    """The SDL2 library pygame already loaded (same file, so the same module in memory)."""
    import ctypes
    names = ["SDL2.dll"] if sys.platform == "win32" else ["libSDL2-2.0.so.0", "libSDL2.dylib"]
    folder = os.path.dirname(pygame.__file__)
    for name in names:
        for path in (os.path.join(folder, name), name):
            try:
                return ctypes.CDLL(path)
            except OSError:
                continue
    return None


def letterbox(window_size: tuple[int, int], logical: tuple[int, int]) -> pygame.Rect:
    """Where the logical picture sits inside the window: as big as fits, centered, same shape."""
    ww, wh = window_size
    scale = min(ww / logical[0], wh / logical[1])
    w, h = max(1, round(logical[0] * scale)), max(1, round(logical[1] * scale))
    return pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)


class Screen:
    def __init__(self, title: str):
        set_dpi_awareness()
        self.size = (balance.SCREEN_W, balance.SCREEN_H)
        self.mode = balance.WINDOW_SCALING
        self.problems: list[str] = []           # shown by the dev layer
        self.surface: pygame.Surface
        self._set_icon()                         # before set_mode, so the first frame already has it
        if self.mode == "sdl":
            os.environ["SDL_RENDER_SCALE_QUALITY"] = balance.WINDOW_SCALE_FILTER
            try:
                self.surface = pygame.display.set_mode(self.size, pygame.SCALED | pygame.RESIZABLE)
            except pygame.error as e:
                self.problems.append(f"SCALED window failed ({e}), using manual scaling")
                self.mode = "manual"
        if self.mode == "manual":
            pygame.display.set_mode(self.size, pygame.RESIZABLE)
            self.surface = pygame.Surface(self.size, depth=32)   # 32-bit: smoothscale needs 24/32
        pygame.display.set_caption(title)
        self._sdl = None
        self.fullscreen = False                  # the Display setting (set_fullscreen)
        self._set_minimum_size()
        self.fix_scaling()

    def _set_icon(self) -> None:
        """Window / taskbar icon from assets/svg/app_icon.svg (slice 26). A missing or broken file keeps pygame's."""
        path = os.path.join(paths.SVG_DIR, "app_icon.svg")
        size = (balance.WINDOW_ICON_SIZE, balance.WINDOW_ICON_SIZE)
        try:
            pygame.display.set_icon(pygame.image.load_sized_svg(path, size))
        except (pygame.error, AttributeError, FileNotFoundError, OSError) as e:
            self.problems.append(f"window icon: {e}")

    # ---- SDL window details ----------------------------------------------------------------------
    def _window(self):
        try:
            from pygame._sdl2.video import Window
            return Window.from_display_module()
        except Exception:  # noqa: BLE001 - dummy driver, no window
            return None

    def _set_minimum_size(self) -> None:
        win = self._window()
        if win is None:
            return
        try:
            win.minimum_size = (balance.WINDOW_MIN_W, balance.WINDOW_MIN_H)
        except Exception as e:  # noqa: BLE001
            self.problems.append(f"can't set the window's minimum size: {e}")

    def fix_scaling(self) -> None:
        """sdl mode: turn SDL's integer scaling off so any window size fills (with bars)."""
        if self.mode != "sdl" or os.environ.get("SDL_VIDEODRIVER") == "dummy":
            return
        win = self._window()
        if win is None:
            return
        try:
            import ctypes
            if self._sdl is None:
                self._sdl = _sdl_library()
                if self._sdl is None:
                    raise OSError("SDL2 library not found")
                self._sdl.SDL_GetWindowFromID.restype = ctypes.c_void_p
                self._sdl.SDL_GetWindowFromID.argtypes = [ctypes.c_uint32]
                self._sdl.SDL_GetRenderer.restype = ctypes.c_void_p
                self._sdl.SDL_GetRenderer.argtypes = [ctypes.c_void_p]
                self._sdl.SDL_RenderSetIntegerScale.argtypes = [ctypes.c_void_p, ctypes.c_int]
            renderer = self._sdl.SDL_GetRenderer(self._sdl.SDL_GetWindowFromID(win.id))
            if not renderer or self._sdl.SDL_RenderSetIntegerScale(renderer, 0) != 0:
                raise OSError("SDL_RenderSetIntegerScale failed")
        except (OSError, AttributeError) as e:
            msg = f"window scales in whole steps only ({e})"
            if msg not in self.problems:
                self.problems.append(msg)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type in (pygame.WINDOWSIZECHANGED, pygame.WINDOWRESTORED, pygame.WINDOWMAXIMIZED):
            self.fix_scaling()

    # ---- per frame -------------------------------------------------------------------------------
    def present(self) -> None:
        if self.mode == "manual":
            win = pygame.display.get_surface()
            if win is None:
                return
            ww, wh = win.get_size()
            if ww > 0 and wh > 0:                         # minimized: nothing to draw
                dest = letterbox((ww, wh), self.size)
                win.fill((0, 0, 0))
                if dest.size == self.size:
                    win.blit(self.surface, dest)
                else:
                    win.blit(pygame.transform.smoothscale(self.surface, dest.size), dest)
        pygame.display.flip()

    # ---- mouse & window --------------------------------------------------------------------------
    def to_internal(self, pos: tuple[int, int]) -> tuple[float, float]:
        """Window mouse position -> internal 1280x720 position (undo bars and scaling)."""
        if self.mode == "sdl":
            return float(pos[0]), float(pos[1])
        win = pygame.display.get_surface()
        size = win.get_size() if win is not None else self.size
        if size[0] <= 0 or size[1] <= 0:
            return float(pos[0]), float(pos[1])
        d = letterbox(size, self.size)                    # current window size, same math as present()
        return ((pos[0] - d.x) * self.size[0] / d.w, (pos[1] - d.y) * self.size[1] / d.h)

    def mouse(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """The mouse as (window px, internal 1280x720 px). The `player` panel shows both (black-bar bugs)."""
        pos = pygame.mouse.get_pos()
        if self.mode == "sdl":                            # SDL already gives logical (internal) px
            internal = (float(pos[0]), float(pos[1]))
            d = letterbox(self.window_size(), self.size)
            window = (d.x + internal[0] * d.w / self.size[0], d.y + internal[1] * d.h / self.size[1])
            return window, internal
        return (float(pos[0]), float(pos[1])), self.to_internal(pos)

    def set_window_size(self, w: int, h: int) -> None:
        """Resize the real window. Never call set_mode again in sdl mode: it would change the logical size."""
        if self.mode == "sdl":
            win = self._window()
            if win is not None:
                win.size = (w, h)
            self.fix_scaling()
        else:
            pygame.display.set_mode((w, h), pygame.RESIZABLE)
            self._set_minimum_size()

    def set_fullscreen(self, on: bool) -> bool:
        """The Display setting (slice 24): desktop fullscreen or back to the window. sdl mode keeps the same
        1280x720 surface (SDL letterboxes to the screen); manual mode makes a new window. Headless: only remembered.
        Returns False (and lists a problem) if the system refuses; the game keeps the old mode."""
        on = bool(on)
        if on == self.fullscreen:
            return True
        if os.environ.get("SDL_VIDEODRIVER") == "dummy":
            self.fullscreen = on
            return True
        try:
            if self.mode == "sdl":
                win = self._window()
                if win is None:
                    raise pygame.error("no window")
                if on:
                    win.set_fullscreen(desktop=True)
                else:
                    win.set_windowed()
                self.fix_scaling()
            elif on:
                pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                pygame.display.set_mode(self.size, pygame.RESIZABLE)
                self._set_minimum_size()
        except (pygame.error, AttributeError, OSError) as e:
            msg = f"can't switch to {'fullscreen' if on else 'a window'}: {e}"
            if msg not in self.problems:
                self.problems.append(msg)
            return False
        self.fullscreen = on
        return True

    def window_size(self) -> tuple[int, int]:
        win = self._window()
        if win is not None:
            return tuple(win.size)
        surf = pygame.display.get_surface()
        return surf.get_size() if surf is not None else self.size
