"""Shared UI widgets and C4 panel look (doc 12 C4, D1-D3).

Dark lacquer (#251f22), thin gold border (#c39a4c), small corner ornaments, opening fade-in with border
glow, dimming overlay behind pausing menus, hover gold outline + ui_hover sound. Reads balance.X only.
"""

from __future__ import annotations

import pygame

import balance
from mortui import audio

audio.register("ui_hover", "ui_click")

_dim_cache: dict[tuple[int, int], pygame.Surface] = {}
_panel_cache: dict[tuple[int, int], pygame.Surface] = {}


def draw_dim(target: pygame.Surface, alpha: int | None = None) -> None:
    """Dim the screen behind a pausing menu (doc 12 C4: ~70% brightness by default)."""
    if alpha is None:
        alpha = round(255 * (1.0 - balance.MENU_DIM))
    alpha = max(0, min(255, int(alpha)))
    if alpha <= 0:
        return
    size = target.get_size()
    surf = _dim_cache.get(size)
    if surf is None:
        surf = pygame.Surface(size, pygame.SRCALPHA)
        _dim_cache[size] = surf
    surf.fill((0, 0, 0, alpha))
    target.blit(surf, (0, 0))


def draw_corner_ornaments(target: pygame.Surface, rect: pygame.Rect, color=None, length: int | None = None) -> None:
    """Small brass corner L-ornaments + inner pip on a lacquer panel (doc 12 C4)."""
    c = balance.COLOR_MENU_ORNAMENT if color is None else color
    n = balance.MENU_ORNAMENT_PX if length is None else length
    bw = balance.MENU_BORDER_PX
    l, t, r, b = rect.left + bw, rect.top + bw, rect.right - bw - 1, rect.bottom - bw - 1
    if r <= l or b <= t:
        return
    n = min(n, (r - l) // 3, (b - t) // 3)
    if n < 3:
        return
    # Four corner brackets
    pygame.draw.line(target, c, (l + 2, t + 2), (l + 2 + n, t + 2), 1)
    pygame.draw.line(target, c, (l + 2, t + 2), (l + 2, t + 2 + n), 1)
    pygame.draw.line(target, c, (r - 2, t + 2), (r - 2 - n, t + 2), 1)
    pygame.draw.line(target, c, (r - 2, t + 2), (r - 2, t + 2 + n), 1)
    pygame.draw.line(target, c, (l + 2, b - 2), (l + 2 + n, b - 2), 1)
    pygame.draw.line(target, c, (l + 2, b - 2), (l + 2, b - 2 - n), 1)
    pygame.draw.line(target, c, (r - 2, b - 2), (r - 2 - n, b - 2), 1)
    pygame.draw.line(target, c, (r - 2, b - 2), (r - 2, b - 2 - n), 1)
    # Corner pips
    for px, py in ((l + 5, t + 5), (r - 5, t + 5), (l + 5, b - 5), (r - 5, b - 5)):
        target.fill(c, (px, py, 2, 2))


def draw_panel(target: pygame.Surface, rect: pygame.Rect, open_k: float = 1.0, alpha: int | None = None,
               ornaments: bool = True) -> None:
    """Dark lacquer panel with thin gold border, corner ornaments, and opening fade + border glow."""
    k = max(0.0, min(1.0, float(open_k)))
    base_alpha = balance.MENU_BG_ALPHA if alpha is None else alpha
    fill_alpha = round(base_alpha * k)
    size = (max(1, rect.w), max(1, rect.h))
    surf = _panel_cache.get(size)
    if surf is None:
        if len(_panel_cache) > 32:
            _panel_cache.clear()
        surf = pygame.Surface(size, pygame.SRCALPHA)
        _panel_cache[size] = surf
    surf.fill((*balance.COLOR_MENU_BG, fill_alpha))
    target.blit(surf, rect.topleft)
    border = balance.COLOR_MENU_BORDER
    if k < 1.0:
        glow = balance.COLOR_MENU_GLOW
        mix = 1.0 - k
        border = tuple(round(border[i] + (glow[i] - border[i]) * mix) for i in range(3))
        glow_rect = rect.inflate(4, 4)
        pygame.draw.rect(target, border, glow_rect, 1)
    pygame.draw.rect(target, border, rect, balance.MENU_BORDER_PX)
    if ornaments:
        draw_corner_ornaments(target, rect, balance.COLOR_MENU_ORNAMENT)


def wrap_lines(font: pygame.font.Font, text: str, max_width: int) -> list[str]:
    """Word-wrap `text` into lines that fit `max_width` px."""
    if not text:
        return []
    out: list[str] = []
    for para in text.splitlines():
        words = para.split()
        if not words:
            out.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            trial = f"{cur} {w}"
            if font.size(trial)[0] <= max_width:
                cur = trial
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


class Button:
    """Menu button with C4 styling, optional key badge, hover sound and click sound."""

    def __init__(self, rect: pygame.Rect, label: str, action: str, key_hint: str = "", enabled: bool = True):
        self.rect = rect
        self.label = label
        self.action = action
        self.key_hint = key_hint
        self.enabled = enabled
        self.hovered = False

    def update_hover(self, mouse_pos: tuple[float, float]) -> bool:
        now = self.enabled and self.rect.collidepoint(mouse_pos)
        if now and not self.hovered:
            audio.play("ui_hover")
        self.hovered = now
        return now

    def hit(self, mouse_pos: tuple[float, float]) -> bool:
        if self.enabled and self.rect.collidepoint(mouse_pos):
            audio.play("ui_click")
            return True
        return False

    def trigger(self) -> bool:
        if not self.enabled:
            return False
        audio.play("ui_click")
        return True

    def draw(self, target: pygame.Surface, assets, open_k: float = 1.0) -> None:
        bg = balance.COLOR_BUTTON_HOVER if self.hovered else balance.COLOR_BUTTON
        if not self.enabled:
            bg = balance.COLOR_MENU_BG
        pygame.draw.rect(target, bg, self.rect)
        if not self.enabled:
            border, bw = balance.COLOR_MENU_DISABLED, 1
        elif self.hovered:
            border, bw = balance.COLOR_MENU_GLOW, balance.MENU_BORDER_PX
        else:
            border, bw = balance.COLOR_BUTTON_BORDER, 1
        pygame.draw.rect(target, border, self.rect, bw)
        txt_color = balance.COLOR_BUTTON_TEXT if self.enabled else balance.COLOR_MENU_DISABLED
        label = assets.text("ui", balance.FONT_SIZE_MENU_BUTTON, self.label, txt_color)
        if open_k < 1.0:
            label = label.copy()
            label.set_alpha(round(255 * open_k))
        target.blit(label, label.get_rect(center=self.rect.center))
        if self.key_hint:
            hint_color = balance.COLOR_MENU_BORDER if self.enabled else balance.COLOR_MENU_DISABLED
            hint = assets.text("ui", balance.FONT_SIZE_DEV, self.key_hint, hint_color)
            target.blit(hint, hint.get_rect(midleft=(self.rect.left + 12, self.rect.centery)))
