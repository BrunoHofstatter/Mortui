"""Looks of slice 27's unique upgrades (doc 12 B7). Reads the world and "weapon" events; never changes anything.

- Rainbow trails: the slow trail is a frost-white shimmer, the speed trail a rainbow shimmer. Two thin edge lines on the
  floor (before the creatures, in the room's light) and twinkling sparkles drifting along the strip after the lighting
  (so they read in dark rooms). A trail shrinks away over its last TRAIL_FADE_TIME.
- Sniper headshot crit: a bigger white-gold spark (additive, in steps made at load) and a small "CRIT" pop-up rising.
Every image is made at load (the pop-up text through the text cache), lifetimes run on game time. Only what stands in a
lit room is drawn (world.visibility.shows).
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.data import texts

_GOLDEN = 2.399963


def _additive_glow(radius_px: float, k: float, color) -> pygame.Surface:
    gr = max(2, round(radius_px))
    glow = pygame.Surface((gr * 2, gr * 2))
    glow.fill((0, 0, 0))
    for i in range(gr, 0, -1):
        f = k * (1 - i / gr) ** 0.9
        pygame.draw.circle(glow, tuple(round(c * f) for c in color), (gr, gr), i)
    return glow.convert()


class UniqueLook:
    NAMES = ("TILE_PX", "CRIT_FLASH_RADIUS", "COLOR_CRIT_FLASH", "FONT_SIZE_CRIT_POPUP")
    FLASH_STEPS = 6

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.crits: deque = deque(maxlen=32)          # (time, x, y, r)
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        n = self.FLASH_STEPS
        self.flash = [_additive_glow(balance.CRIT_FLASH_RADIUS * px * (0.5 + 0.5 * (i + 1) / n), (i + 1) / n,
                                     balance.COLOR_CRIT_FLASH) for i in range(n)]
        self.assets.font("ui", balance.FONT_SIZE_CRIT_POPUP)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "weapon" and d.get("what") == "crit" and "x" in d:
            self.crits.append((ev.time, d["x"], d["y"], d.get("r", 0.8)))

    def clear(self) -> None:
        self.crits.clear()

    # ---- trails ---------------------------------------------------------------------------------------
    def _trails(self, now: float):
        """(trail, shrink 0..1, ux, uy, nx, ny) for the trails drawn (the newest TRAIL_LOOK_MAX)."""
        out = []
        for t in self.world.trails[-balance.TRAIL_LOOK_MAX:]:
            L = t.length
            if L <= 0:
                continue
            left = t.until - now
            if left <= 0:
                continue
            f = min(1.0, left / balance.TRAIL_FADE_TIME)
            ux, uy = (t.x1 - t.x0) / L, (t.y1 - t.y0) / L
            out.append((t, f, ux, uy, -uy, ux))
        return out

    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        """The strip's two thin edge lines (in the room's light)."""
        if not self.world.trails:
            return
        px = balance.TILE_PX
        for t, f, _ux, _uy, nx, ny in self._trails(now):
            half = balance.RAINBOW_TRAIL_WIDTH / 2 * f
            color = balance.COLOR_TRAIL_SLOW_EDGE if t.kind == "slow" else balance.TRAIL_SPEED_COLORS[
                int(now * balance.TRAIL_SPARKLE_SPEED * 4) % len(balance.TRAIL_SPEED_COLORS)]
            for side in (-1, 1):
                a = cam.world_to_screen((t.x0 + nx * half * side) * px, (t.y0 + ny * half * side) * px)
                b = cam.world_to_screen((t.x1 + nx * half * side) * px, (t.y1 + ny * half * side) * px)
                pygame.draw.aaline(target, color, a, b)

    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        """Sparkles drifting along each trail (after the lighting)."""
        if not self.world.trails:
            return
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = self.world.visibility
        spacing = balance.TRAIL_SPARKLE_SPACING
        colors = balance.TRAIL_SPEED_COLORS
        for t, f, ux, uy, nx, ny in self._trails(now):
            L = t.length
            half = balance.RAINBOW_TRAIL_WIDTH / 2 * f
            n = max(1, int(L / spacing))
            drift = (now - t.born) * balance.TRAIL_SPARKLE_SPEED
            for i in range(n):
                along = ((i + drift) % n) * spacing
                across = math.sin(i * _GOLDEN + now * 3.0) * half * 0.8
                x = t.x0 + ux * along + nx * across
                y = t.y0 + uy * along + ny * across
                sx, sy = cam.world_to_screen(x * px, y * px)
                if not (-8 < sx < w + 8 and -8 < sy < h + 8) or not vis.shows(x, y):
                    continue
                twinkle = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(now * 9.0 + i * 1.7))
                r = max(1, round(balance.TRAIL_SPARKLE_PX * twinkle * f))
                color = balance.COLOR_TRAIL_SLOW if t.kind == "slow" else colors[(i + int(drift * 2)) % len(colors)]
                pygame.draw.circle(target, color, (sx, sy), r)

    # ---- the crit ------------------------------------------------------------------------------------------
    def draw_fx(self, target: pygame.Surface, cam, now: float) -> None:
        life = max(balance.CRIT_FLASH_TIME, balance.CRIT_POPUP_TIME)
        while self.crits and now - self.crits[0][0] > life:
            self.crits.popleft()
        if not self.crits:
            return
        px = balance.TILE_PX
        size = balance.FONT_SIZE_CRIT_POPUP
        for t0, x, y, r in self.crits:
            age = now - t0
            if age < 0:
                continue
            sx, sy = cam.world_to_screen(x * px, y * px)
            if age < balance.CRIT_FLASH_TIME:
                k = 1.0 - age / balance.CRIT_FLASH_TIME
                g = self.flash[min(self.FLASH_STEPS - 1, int(k * self.FLASH_STEPS))]
                target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)
            if age < balance.CRIT_POPUP_TIME:
                f = age / balance.CRIT_POPUP_TIME
                surf = self.assets.text("ui", size, texts.CRIT_POPUP, balance.COLOR_CRIT_POPUP)
                shadow = self.assets.text("ui", size, texts.CRIT_POPUP, balance.COLOR_OUTLINE)
                a = round(255 * min(1.0, 2.0 * (1.0 - f)))
                rise = balance.CRIT_POPUP_RISE * px * f
                pos = (round(sx) - surf.get_width() // 2, round(sy - r * px - rise) - surf.get_height())
                for img, dx in ((shadow, 1), (surf, 0)):
                    img.set_alpha(a)
                    target.blit(img, (pos[0] + dx, pos[1] + dx))
                    img.set_alpha(255)
