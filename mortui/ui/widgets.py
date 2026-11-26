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


# ---- the pausing, centered menu (doc 12 C4) -------------------------------------------------------------
CLOSE_KEYS = (pygame.K_ESCAPE, pygame.K_e)
NUM_KEYS = {getattr(pygame, f"K_{i}"): i - 1 for i in range(1, 10)}
NUM_KEYS.update({getattr(pygame, f"K_KP{i}"): i - 1 for i in range(1, 10)})


class PausingMenu:
    """Base of the centered menus that pause the game (lucky chest, power menu...). Its open state lives in the
    WORLD (a system opens it with a pause owner), so commands and scenarios open it the same way the E key does;
    this layer only shows it and turns clicks / keys into the system's plain functions.

    Shared look & controls (doc 12 C4): the game dimmed to MENU_DIM, a lacquer panel with a gold border, a
    MENU_OPEN_TIME fade-in with a border glow, the title in the title font, Esc or E closes, number keys and the
    mouse choose. Subclasses give: `world_open()`, `request_close(source)`, `on_open()`, `on_number(i)`,
    `on_key(event)`, `on_click(pos)`, `on_hover(pos)`, `draw_body(target, k)`, and set `panel_rect` + `title`.
    It is a modal input layer: while open it takes every event (the input router eats the one that closes it).
    """
    name = "menu"
    modal = True
    listens_closed = False
    open_sound = ""
    close_sound = ""

    def __init__(self, app, scene):
        import weakref
        self.app = app
        self._scene = weakref.ref(scene)
        self.elapsed = 0.0
        self.was_open = False
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self.title = ""
        self.buttons: list[Button] = []
        app.assets.font("title", balance.FONT_SIZE_MENU_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)

    # ---- for subclasses ------------------------------------------------------------------------------
    def world_open(self) -> bool:
        return False

    def request_close(self, source: str) -> None:
        pass

    def on_open(self) -> None:
        pass

    def on_number(self, index: int) -> None:
        pass

    def on_key(self, event) -> None:
        pass

    def on_click(self, pos) -> bool:
        return False

    def on_hover(self, pos) -> None:
        pass

    def on_button(self, action: str) -> None:
        pass

    def draw_body(self, target: pygame.Surface, k: float) -> None:
        pass

    # ---- shared --------------------------------------------------------------------------------------
    def scene(self):
        return self._scene() if self._scene is not None else None

    def world(self):
        return getattr(self.scene(), "world", None)

    def covered(self) -> bool:
        """Another menu is on top (the pause menu over a running power task): this one is still SHOWN, but the
        input goes past it."""
        return False

    def shown(self) -> bool:
        return self.world() is not None and self.world_open()

    def is_open(self) -> bool:
        return self.shown() and not self.covered()

    def close(self) -> None:
        """The scene is going away: stop being an input layer."""
        self._scene = None
        self.app.input.remove_layer(self)

    def open_k(self) -> float:
        return min(1.0, self.elapsed / balance.MENU_OPEN_TIME) if balance.MENU_OPEN_TIME > 0 else 1.0

    def update(self, dt: float) -> None:
        """Every frame (real time, also while paused): open / close transitions, the fade, hover."""
        now_open = self.shown()
        if now_open and not self.was_open:
            self.elapsed = 0.0
            self.on_open()
            if self.open_sound:
                audio.play(self.open_sound)
        elif self.was_open and not now_open and self.close_sound:
            audio.play(self.close_sound)
        self.was_open = now_open
        if not now_open:
            return
        self.elapsed += dt
        if self.covered():
            return
        _w, mouse = self.app.screen.mouse()
        self.on_hover(mouse)
        for btn in self.buttons:
            btn.update_hover(mouse)

    def handle_event(self, event) -> bool:
        if not self.is_open():
            return False
        if not self.was_open:                      # opened this frame: lay out before the first input
            self.update(0.0)
        if event.type == pygame.KEYDOWN:
            if event.key in CLOSE_KEYS:
                self.request_close("Esc" if event.key == pygame.K_ESCAPE else "E")
                return True
            idx = NUM_KEYS.get(event.key)
            if idx is not None:
                self.on_number(idx)
            else:
                self.on_key(event)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            for btn in self.buttons:
                if btn.hit(pos):
                    self.on_button(btn.action)
                    return True
            self.on_click(pos)
        return True

    def draw(self, target: pygame.Surface) -> None:
        if not self.shown():
            return
        if not self.was_open:
            self.update(0.0)
        k = self.open_k()
        draw_dim(target, round(255 * (1.0 - balance.MENU_DIM) * k))
        draw_panel(target, self.panel_rect, open_k=k)
        if self.title:
            title = self.app.assets.text("title", balance.FONT_SIZE_MENU_TITLE, self.title, balance.COLOR_TITLE_TEXT)
            target.blit(title, title.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        self.draw_body(target, k)
        for btn in self.buttons:
            btn.draw(target, self.app.assets, open_k=k)
