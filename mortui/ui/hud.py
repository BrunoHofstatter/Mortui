"""In-match HUD. Reads the world, never changes it.

Slice 4 (minimal): the crosshair (doc 12 C2: a white-gold dot + ring that replaces the mouse cursor; the
ring fills to show the held gun's reload or the melee cooldown) and the held weapon's name + ammo text
(bottom-right). Hearts, coins, weapon boxes, the minimap and messages arrive in slice 9.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.data import texts
from mortui.weapons import base as wb


class Hud:
    def __init__(self, app):
        self.app = app
        self.cursor_hidden = None
        app.assets.font("ui", balance.FONT_SIZE_AMMO)          # load now, not on the first frame

    def set_cursor(self, show_system: bool) -> None:
        """The crosshair replaces the system cursor; menus (the death screen) show it again."""
        hide = not show_system
        if hide != self.cursor_hidden:
            pygame.mouse.set_visible(not hide)
            self.cursor_hidden = hide

    def close(self) -> None:
        self.set_cursor(True)

    def draw(self, target: pygame.Surface, world, menu_open: bool) -> None:
        self.set_cursor(menu_open)
        p = world.player
        if p is None or p.weapons is None or p.dead:
            return
        self._ammo(target, world, p)
        if not menu_open:
            _window, mouse = self.app.screen.mouse()
            self._crosshair(target, mouse, wb.ring_progress(world, p))

    def _ammo(self, target, world, p) -> None:
        lo = p.weapons
        w = lo.held_weapon()
        if w is None:
            return
        assets = self.app.assets
        size = balance.FONT_SIZE_AMMO
        m = balance.HUD_MARGIN
        sw, sh = target.get_size()
        name = texts.WEAPON_NAMES.get(w.key, w.key)
        if isinstance(w, wb.Gun):
            ammo = f"{w.mag} / {w.reserve}"
            color = balance.COLOR_AMMO_EMPTY if w.mag == 0 else balance.COLOR_AMMO_TEXT
            surf = assets.text("ui", size, ammo, color)
            target.blit(surf, surf.get_rect(bottomright=(sw - m, sh - m)))
            top = sh - m - surf.get_height()
        else:
            top = sh - m
        label = assets.text("ui", balance.FONT_SIZE_UI, name, balance.COLOR_AMMO_TEXT)
        target.blit(label, label.get_rect(bottomright=(sw - m, top)))

    def _crosshair(self, target, pos, progress: float | None) -> None:
        x, y = round(pos[0]), round(pos[1])
        r = balance.CROSSHAIR_RING_PX
        width = balance.CROSSHAIR_RING_WIDTH
        color = balance.COLOR_CROSSHAIR
        rect = pygame.Rect(x - r, y - r, 2 * r, 2 * r)
        if progress is None:
            pygame.draw.circle(target, color, (x, y), r, width)
        else:
            pygame.draw.circle(target, balance.COLOR_CROSSHAIR_RING_BG, (x, y), r, width)
            if progress > 0:
                # clockwise from the top (pygame arcs run counter-clockwise from +x, y up)
                end = math.pi / 2
                start = end - 2 * math.pi * progress
                pygame.draw.arc(target, color, rect, start, end, width)
        pygame.draw.circle(target, color, (x, y), balance.CROSSHAIR_DOT_PX)
