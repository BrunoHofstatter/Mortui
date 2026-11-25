"""Assets: the look chain, fonts and the text cache (plan §2.4).

A `look` key resolves to an image in this order:
    assets/png/<key>.png  ->  assets/svg/<key>.svg (rasterized at the asked size)  ->  a labeled shape
Everything is loaded and convert_alpha()'d when asked for the first time, which must be at load time
(scene start), never during play. `force_step` ("png" / "svg" / "shape") makes the chain use one step
only (the `art` command, slice 1).
"""

from __future__ import annotations

import os

import pygame

import balance
from mortui.core import paths

STEPS = ("png", "svg", "circle")


class Assets:
    def __init__(self):
        self._images: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}
        self._fonts: dict[tuple[str, int], pygame.font.Font] = {}
        self._texts: dict[tuple, pygame.Surface] = {}
        self.step_used: dict[str, str] = {}     # look key -> step that produced it (for debug panels / assets missing)
        self.errors: list[str] = []             # load problems, shown by the dev layer / startup checks
        self.force_step: str | None = None

    def set_force_step(self, step: str | None) -> None:
        """`art <auto|png|svg|circle>`: force one step of the fallback chain (None = auto)."""
        if step in (None, "auto"):
            self.force_step = None
        elif step == "shape":
            self.force_step = "circle"
        else:
            self.force_step = step

    def fallbacks(self) -> list[str]:
        """Look keys that fell back to the labeled circle / shape, or a prop drawn as a plain block (no PNG or
        SVG loaded)."""
        return sorted(k for k, step in self.step_used.items() if step in ("circle", "shape", "block"))

    # ---- images ----------------------------------------------------------------------------------
    def image(self, key: str, size: tuple[int, int]) -> pygame.Surface:
        size = (max(1, int(size[0])), max(1, int(size[1])))
        cache_key = (key, size)
        img = self._images.get(cache_key)
        if img is None:
            img = self._resolve(key, size)
            self._images[cache_key] = img
        return img

    def art(self, key: str, size: tuple[int, int]) -> pygame.Surface | None:
        """Like image(), but None instead of the labeled shape when there is no PNG / SVG (props draw a plain
        block then). `art circle` forces None. An SVG keeps its aspect, so the image may be smaller than size."""
        size = (max(1, int(size[0])), max(1, int(size[1])))
        cache_key = ("art", key, size)
        if cache_key in self._images:
            return self._images[cache_key]
        steps = (self.force_step,) if self.force_step else ("png", "svg")
        img = None
        for step in steps:
            if step == "png":
                img = self._load_png(key, size)
            elif step == "svg":
                img = self._load_svg(key, size)
            if img is not None:
                self.step_used[key] = step
                break
        else:
            self.step_used[key] = "block"
        self._images[cache_key] = img
        return img

    def _resolve(self, key: str, size: tuple[int, int]) -> pygame.Surface:
        steps = (self.force_step,) if self.force_step else STEPS
        for step in steps:
            img = None
            if step == "png":
                img = self._load_png(key, size)
            elif step == "svg":
                img = self._load_svg(key, size)
            elif step in ("circle", "shape"):
                img = self._shape(key, size)
            if img is not None:
                self.step_used[key] = step
                return img
        self.step_used[key] = "circle"
        return self._shape(key, size)

    def _load_png(self, key: str, size: tuple[int, int]) -> pygame.Surface | None:
        path = os.path.join(paths.PNG_DIR, key + ".png")
        if not os.path.exists(path):
            return None
        try:
            img = pygame.image.load(path).convert_alpha()
        except pygame.error as e:
            self.errors.append(f"png {key}: {e}")
            return None
        return img if img.get_size() == size else pygame.transform.smoothscale(img, size)

    def _load_svg(self, key: str, size: tuple[int, int]) -> pygame.Surface | None:
        path = os.path.join(paths.SVG_DIR, key + ".svg")
        if not os.path.exists(path):
            return None
        scaled = (max(1, round(size[0] * balance.SVG_SCALE)), max(1, round(size[1] * balance.SVG_SCALE)))
        try:
            return pygame.image.load_sized_svg(path, scaled).convert_alpha()
        except (pygame.error, AttributeError) as e:
            self.errors.append(f"svg {key}: {e}")
            return None

    def _shape(self, key: str, size: tuple[int, int]) -> pygame.Surface:
        surf = pygame.Surface(size, pygame.SRCALPHA)
        rect = surf.get_rect()
        pygame.draw.ellipse(surf, balance.SHAPE_FALLBACK_COLOR, rect)
        pygame.draw.ellipse(surf, balance.COLOR_OUTLINE, rect, 1)
        label = self.text("ui", balance.FONT_SIZE_DEV, key, balance.COLOR_OUTLINE)
        surf.blit(label, label.get_rect(center=rect.center))
        return surf.convert_alpha()

    # ---- fonts & text ----------------------------------------------------------------------------
    def font(self, role: str, size: int) -> pygame.font.Font:
        cache_key = (role, size)
        font = self._fonts.get(cache_key)
        if font is None:
            path = os.path.join(paths.FONTS_DIR, balance.FONT_FILES.get(role, ""))
            try:
                font = pygame.font.Font(path, size)
            except (FileNotFoundError, OSError, pygame.error) as e:
                self.errors.append(f"font {role}: {e}")
                font = pygame.font.Font(None, size)
            self._fonts[cache_key] = font
        return font

    def text(self, role: str, size: int, value: str, color) -> pygame.Surface:
        """Rendered text, cached until the value (or color / size) changes.
        Least recently used texts are dropped first, so fast-changing readouts never flush static texts."""
        cache_key = (role, size, value, tuple(color))
        surf = self._texts.pop(cache_key, None)
        if surf is None:
            while len(self._texts) >= balance.TEXT_CACHE_MAX:
                del self._texts[next(iter(self._texts))]
            surf = self.font(role, size).render(value, True, color)
        self._texts[cache_key] = surf                       # (re)insert = most recently used
        return surf

    def clear(self) -> None:
        """`reload assets`: forget every image, font and text."""
        self._images.clear()
        self._fonts.clear()
        self._texts.clear()
        self.step_used.clear()
        self.errors.clear()
