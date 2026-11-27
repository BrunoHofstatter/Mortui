"""The Settings page (doc 12 D4, slice 24): reachable from the main menu and the pause menu.

Rows from `balance.SETTINGS`: three volume sliders (Master / Music / Effects) and four toggles (Display: Window /
Fullscreen, Hints, Screen shake, FPS counter), then Back. Changes apply at once and are saved: every change goes
through `app.change_setting` (the same function `settings set` uses).

Controls (doc 12 C4): mouse click (drag a slider, the wheel over a slider steps it, click a toggle), number keys
1-7 pick a row (a toggle flips), Up / Down (W / S) move, Left / Right (A / D) step a slider or flip a toggle,
Enter / Space flips a toggle or presses Back, Esc / Backspace goes back. The owner turns 'back' into its own page.
"""

from __future__ import annotations

import pygame

import balance
from mortui import audio
from mortui.core import settings as settings_mod
from mortui.data import texts
from mortui.ui import widgets

audio.register("ui_slider")

LAYOUT_KEYS = ("SETTINGS_PANEL_WIDTH", "SETTINGS_ROW_H", "SETTINGS_ROW_GAP", "SETTINGS_VALUE_W",
               "SETTINGS_SLIDER_W", "SETTINGS_SLIDER_H", "SETTINGS_KNOB_R", "SETTINGS_TOGGLE_W", "FONT_SIZE_SETTINGS",
               "MENU_PAD_PX", "BUTTON_SIZE", "FONT_SIZE_MENU_TITLE", "SETTINGS")
_UP = (pygame.K_UP, pygame.K_w)
_DOWN = (pygame.K_DOWN, pygame.K_s)
_LEFT = (pygame.K_LEFT, pygame.K_a)
_RIGHT = (pygame.K_RIGHT, pygame.K_d)
_BACK = (pygame.K_ESCAPE, pygame.K_BACKSPACE)
_PRESS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


class _Row:
    def __init__(self, key: str, rect: pygame.Rect, control: pygame.Rect, value_x: int):
        self.key = key
        self.rect = rect
        self.control = control            # slider track or toggle box
        self.value_x = value_x            # right edge of the value text (sliders)
        self.volume = settings_mod.is_volume(key)

    def hit_area(self) -> pygame.Rect:
        """Sliders: the track plus the knob's reach (easy to grab)."""
        if self.volume:
            r = balance.SETTINGS_KNOB_R
            return self.control.inflate(2 * r, max(0, 2 * r - self.control.h) + 8)
        return self.control


class SettingsPage:
    def __init__(self, app):
        self.app = app
        self.rows: list[_Row] = []
        self.back: widgets.Button | None = None
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self.selected = 0                 # row index; len(rows) = Back
        self.hover: int | None = None
        self.dragging: str | None = None  # the slider key the mouse holds
        self.elapsed = 0.0
        self.center = (balance.SCREEN_W // 2, balance.SCREEN_H // 2)
        app.assets.font("ui", balance.FONT_SIZE_SETTINGS)
        app.assets.font("ui", balance.FONT_SIZE_DEV)
        app.assets.font("title", balance.FONT_SIZE_MENU_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)
        self.layout()

    # ---- layout ----------------------------------------------------------------------------------------
    def open(self) -> None:
        """Shown again (from a menu): the fade, the first row, no drag left over."""
        self.elapsed = 0.0
        self.selected = 0
        self.dragging = None
        self.layout()

    def refresh(self, changed: list[str]) -> None:
        if any(k in changed for k in LAYOUT_KEYS):
            self.layout()

    def layout(self) -> None:
        pad = balance.MENU_PAD_PX
        row_h, gap = balance.SETTINGS_ROW_H, balance.SETTINGS_ROW_GAP
        bw, bh = balance.BUTTON_SIZE
        title_h = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        keys = settings_mod.keys()
        pw = max(balance.SETTINGS_PANEL_WIDTH, bw + 2 * pad)
        ph = pad + title_h + 14 + len(keys) * (row_h + gap) - gap + 22 + bh + pad
        cx, cy = self.center
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        x0, x1 = self.panel_rect.left + pad, self.panel_rect.right - pad
        y = self.panel_rect.top + pad + title_h + 14
        self.rows = []
        for key in keys:
            rect = pygame.Rect(x0, y, x1 - x0, row_h)
            right = rect.right - 12
            if settings_mod.is_volume(key):
                sw, sh = balance.SETTINGS_SLIDER_W, balance.SETTINGS_SLIDER_H
                sx = right - balance.SETTINGS_VALUE_W - sw
                control = pygame.Rect(sx, rect.centery - sh // 2, sw, sh)
            else:
                tw = balance.SETTINGS_TOGGLE_W
                control = pygame.Rect(right - tw, rect.top + 6, tw, rect.h - 12)
            self.rows.append(_Row(key, rect, control, right))
            y += row_h + gap
        y += 22 - gap
        self.back = widgets.Button(pygame.Rect(cx - bw // 2, y, bw, bh), texts.MENU_BACK, "back",
                                   key_hint=str(len(keys) + 1) if len(keys) < 9 else "")
        self.selected = min(self.selected, len(self.rows))

    # ---- changes ---------------------------------------------------------------------------------------
    def _value(self, key: str):
        return settings_mod.get(self.app.save, key)

    def _set(self, key: str, value) -> None:
        old = self._value(key)
        new = self.app.change_setting(key, value, source="menu")
        if new != old:
            audio.play("ui_slider" if settings_mod.is_volume(key) else "ui_click")

    def _step(self, index: int, direction: int) -> None:
        if 0 <= index < len(self.rows):
            key = self.rows[index].key
            self._set(key, settings_mod.step(key, self._value(key), direction))

    def _slider_to(self, row: _Row, x: float) -> None:
        c = row.control
        k = (x - c.left) / c.w if c.w > 0 else 0.0
        self._set(row.key, settings_mod.snap(k))

    def _row_at(self, pos) -> int | None:
        for i, row in enumerate(self.rows):
            if row.rect.collidepoint(pos) or row.hit_area().collidepoint(pos):
                return i
        return None

    # ---- per frame -------------------------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.elapsed += dt
        _w, mouse = self.app.screen.mouse()
        hover = self._row_at(mouse)
        if hover is not None and hover != self.hover:
            audio.play("ui_hover")
        self.hover = hover
        if self.back is not None:
            self.back.update_hover(mouse)
        if self.dragging is not None:
            if not pygame.mouse.get_pressed()[0]:
                self.dragging = None              # released outside the window
            else:
                row = next((r for r in self.rows if r.key == self.dragging), None)
                if row is not None:
                    self._slider_to(row, mouse[0])

    def handle_event(self, event) -> str | None:
        """'back' when the player leaves the page; None otherwise (the page uses every event it gets)."""
        n = len(self.rows)
        if event.type == pygame.KEYDOWN:
            if event.key in _BACK:
                audio.play("ui_click")
                return "back"
            idx = widgets.NUM_KEYS.get(event.key)
            if idx is not None:
                if idx < n:
                    self.selected = idx
                    if not self.rows[idx].volume:
                        self._step(idx, 1)
                    else:
                        audio.play("ui_hover")
                elif idx == n and self.back is not None and self.back.trigger():
                    return "back"
            elif event.key in _UP:
                self.selected = (self.selected - 1) % (n + 1)
                audio.play("ui_hover")
            elif event.key in _DOWN:
                self.selected = (self.selected + 1) % (n + 1)
                audio.play("ui_hover")
            elif event.key in _LEFT or event.key in _RIGHT:
                self._step(self.selected, 1 if event.key in _RIGHT else -1)
            elif event.key in _PRESS:
                if self.selected >= n:
                    if self.back is not None and self.back.trigger():
                        return "back"
                elif not self.rows[self.selected].volume:
                    self._step(self.selected, 1)
            return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            if self.back is not None and self.back.hit(pos):
                return "back"
            i = self._row_at(pos)
            if i is not None:
                self.selected = i
                row = self.rows[i]
                if row.volume:
                    if row.hit_area().collidepoint(pos):
                        self.dragging = row.key
                        self._slider_to(row, pos[0])
                else:
                    self._step(i, 1)
            return None
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = None
            return None
        if event.type == pygame.MOUSEWHEEL and event.y:
            _w, mouse = self.app.screen.mouse()
            i = self._row_at(mouse)
            if i is not None and self.rows[i].volume:
                self.selected = i
                self._step(i, 1 if event.y > 0 else -1)
        return None

    # ---- drawing ---------------------------------------------------------------------------------------
    def open_k(self) -> float:
        return min(1.0, self.elapsed / balance.MENU_OPEN_TIME) if balance.MENU_OPEN_TIME > 0 else 1.0

    def draw(self, target: pygame.Surface) -> None:
        k = self.open_k()
        assets = self.app.assets
        widgets.draw_panel(target, self.panel_rect, open_k=k)
        title = assets.text("title", balance.FONT_SIZE_MENU_TITLE, texts.SETTINGS_TITLE, balance.COLOR_TITLE_TEXT)
        target.blit(title, title.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        fs = balance.FONT_SIZE_SETTINGS
        for i, row in enumerate(self.rows):
            active = i == self.selected or i == self.hover
            if active:
                pygame.draw.rect(target, balance.COLOR_BUTTON_HOVER, row.rect)
                pygame.draw.rect(target, balance.COLOR_MENU_GLOW if i == self.selected else balance.COLOR_BUTTON_BORDER,
                                 row.rect, 1)
            if i < 9:
                num = assets.text("ui", balance.FONT_SIZE_DEV, str(i + 1), balance.COLOR_MENU_BORDER)
                target.blit(num, num.get_rect(midleft=(row.rect.left + 12, row.rect.centery)))
            label = assets.text("ui", fs, texts.SETTING_LABELS.get(row.key, row.key), balance.COLOR_MENU_TEXT)
            target.blit(label, label.get_rect(midleft=(row.rect.left + 38, row.rect.centery)))
            value = self._value(row.key)
            if row.volume:
                self._draw_slider(target, row, value)
            else:
                self._draw_toggle(target, row, value)
        if self.back is not None:
            self.back.hovered = self.back.hovered or self.selected == len(self.rows)
            self.back.draw(target, assets, open_k=k)

    def _draw_slider(self, target: pygame.Surface, row: _Row, value: float) -> None:
        c = row.control
        pygame.draw.rect(target, balance.COLOR_SLIDER_TRACK, c, border_radius=c.h // 2)
        fill = c.copy()
        fill.w = round(c.w * value)
        if fill.w > 0:
            pygame.draw.rect(target, balance.COLOR_SLIDER_FILL, fill, border_radius=c.h // 2)
        knob = (c.left + round(c.w * value), c.centery)
        pygame.draw.circle(target, balance.COLOR_SLIDER_KNOB, knob, balance.SETTINGS_KNOB_R)
        pygame.draw.circle(target, balance.COLOR_OUTLINE, knob, balance.SETTINGS_KNOB_R, 1)
        text = texts.SETTING_PERCENT.format(n=round(value * 100))
        surf = self.app.assets.text("ui", balance.FONT_SIZE_SETTINGS, text, balance.COLOR_MENU_TEXT)
        target.blit(surf, surf.get_rect(midright=(row.value_x, row.rect.centery)))

    def _draw_toggle(self, target: pygame.Surface, row: _Row, value: bool) -> None:
        c = row.control
        words = texts.SETTING_VALUES.get(row.key, {True: texts.SETTING_ON, False: texts.SETTING_OFF})
        color = balance.COLOR_SETTING_ON if value else balance.COLOR_SETTING_OFF
        if row.key in texts.SETTING_VALUES:               # Window / Fullscreen: neither is "off"
            color = balance.COLOR_MENU_TEXT
        pygame.draw.rect(target, balance.COLOR_BUTTON, c)
        pygame.draw.rect(target, balance.COLOR_BUTTON_BORDER, c, 1)
        surf = self.app.assets.text("ui", balance.FONT_SIZE_SETTINGS, words[bool(value)], color)
        target.blit(surf, surf.get_rect(center=c.center))

    def debug_info(self) -> dict:
        keys = [r.key for r in self.rows]
        sel = keys[self.selected] if self.selected < len(keys) else "back"
        return {"settings page": f"row {sel}" + (f" · dragging {self.dragging}" if self.dragging else "")}
