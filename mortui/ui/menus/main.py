"""The main menu's pages (doc 12 D1, D2 step 1, D4; slice 24). Replaces the slice 9 start screen.

Pages: main (Play · Presentation · Settings · Controls · Quit), play (Easy · Hard · Back),
settings (ui/menus/settings.py, shared with the pause menu) and controls (the controls list of doc 00 §2 only).
Slice 25: present (the presentation's parts) and slides (the open part's slides), plain text buttons in columns of
PRESENT_MENU_ROWS; Esc / Back goes up one level, and leaving the part list ends the presentation.
C4 look and controls: mouse click, number keys, Enter = the first button; Esc / Backspace goes back a page
(on the main page it does nothing: quitting is a button, never an accident). Each page fades in (MENU_OPEN_TIME).
`handle_event` returns 'easy' | 'hard' | 'quit' | 'slide:<n>' for the scene; page changes stay inside.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui import audio
from mortui.data import texts
from mortui.ui import widgets
from mortui.ui.menus.settings import LAYOUT_KEYS as SETTINGS_LAYOUT_KEYS, SettingsPage

PAGES = ("main", "play", "settings", "controls", "present", "slides")
PRESENT_PAGES = ("present", "slides")
LAYOUT_KEYS = ("BUTTON_SIZE", "MENU_BUTTON_GAP", "MENU_PAD_PX", "MAIN_MENU_PANEL_WIDTH", "MAIN_MENU_PANEL_Y",
               "MAIN_MENU_TITLE_GAP", "FONT_SIZE_MENU_TITLE", "FONT_SIZE_MENU_BUTTON", "FONT_SIZE_DEATH",
               "CONTROLS_PANEL_WIDTH", "CONTROLS_ROW_H", "CONTROLS_KEY_COL", "FONT_SIZE_CONTROLS",
               "FONT_SIZE_UI", "PRESENT_MENU_ROWS", "PRESENT_MENU_COL_GAP") + SETTINGS_LAYOUT_KEYS
_BACK = (pygame.K_ESCAPE, pygame.K_BACKSPACE)
_ENTER = (pygame.K_RETURN, pygame.K_KP_ENTER)


class ControlsPage:
    """The controls list (texts.CONTROLS): action on the left, input on the right, then Back."""

    def __init__(self, app):
        self.app = app
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self.back: widgets.Button | None = None
        self.elapsed = 0.0
        app.assets.font("ui", balance.FONT_SIZE_CONTROLS)
        self.layout()

    def layout(self) -> None:
        pad = balance.MENU_PAD_PX
        bw, bh = balance.BUTTON_SIZE
        title_h = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        rows = len(texts.CONTROLS)
        pw = max(balance.CONTROLS_PANEL_WIDTH, bw + 2 * pad)
        ph = pad + title_h + 12 + rows * balance.CONTROLS_ROW_H + 20 + bh + pad
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        self.rows_top = self.panel_rect.top + pad + title_h + 12
        self.back = widgets.Button(pygame.Rect(cx - bw // 2, self.panel_rect.bottom - pad - bh, bw, bh),
                                   texts.MENU_BACK, "back", key_hint="1")

    def update(self, dt: float) -> None:
        self.elapsed += dt
        _w, mouse = self.app.screen.mouse()
        self.back.update_hover(mouse)

    def handle_event(self, event) -> str | None:
        if event.type == pygame.KEYDOWN:
            if event.key in _BACK:
                audio.play("ui_click")
                return "back"
            if (event.key in _ENTER or widgets.NUM_KEYS.get(event.key) == 0) and self.back.trigger():
                return "back"
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.back.hit(self.app.screen.to_internal(event.pos)):
                return "back"
        return None

    def draw(self, target: pygame.Surface, k: float) -> None:
        assets = self.app.assets
        widgets.draw_panel(target, self.panel_rect, open_k=k)
        title = assets.text("title", balance.FONT_SIZE_MENU_TITLE, texts.CONTROLS_TITLE, balance.COLOR_TITLE_TEXT)
        target.blit(title, title.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        left = self.panel_rect.left + balance.MENU_PAD_PX + 8
        keys_x = self.panel_rect.left + balance.CONTROLS_KEY_COL
        fs = balance.FONT_SIZE_CONTROLS
        y = self.rows_top
        for i, (action, keys) in enumerate(texts.CONTROLS):
            mid = y + balance.CONTROLS_ROW_H // 2
            if i % 2 == 0:
                band = pygame.Rect(left - 8, y, self.panel_rect.w - 2 * balance.MENU_PAD_PX, balance.CONTROLS_ROW_H)
                pygame.draw.rect(target, balance.COLOR_BUTTON, band)
            a = assets.text("ui", fs, action, balance.COLOR_MENU_MUTED)
            target.blit(a, a.get_rect(midleft=(left, mid)))
            b = assets.text("ui", fs, keys, balance.COLOR_MENU_TEXT)
            target.blit(b, b.get_rect(midleft=(keys_x, mid)))
            y += balance.CONTROLS_ROW_H
        self.back.draw(target, assets, open_k=k)


class MainMenu:
    def __init__(self, app, page: str = "main"):
        self.app = app
        self.page = "main"
        self.elapsed = 0.0
        self.buttons: list[widgets.Button] = []
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        app.assets.font("title", balance.FONT_SIZE_DEATH)
        app.assets.font("title", balance.FONT_SIZE_MENU_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)
        app.assets.font("ui", balance.FONT_SIZE_UI)
        self.settings = SettingsPage(app)
        self.controls = ControlsPage(app)
        self.set_page(page, sound=False)

    # ---- pages -----------------------------------------------------------------------------------------
    def set_page(self, page: str, sound: bool = True) -> None:
        if page not in PAGES:
            raise ValueError(page)
        pres = self.app.presentation
        if page in PRESENT_PAGES and not pres.active:
            pres.start("menu")
        elif page not in PRESENT_PAGES and pres.active:
            pres.stop("menu")                       # the main menu again: normal play has no dev layer
        if page == "slides" and pres.part is None:
            page = "present"
        self.page = page
        self.elapsed = 0.0
        if page == "settings":
            self.settings.open()
        elif page == "controls":
            self.controls.elapsed = 0.0
        self._layout()
        self.app.events.emit("dev", f"main menu page: {page}")

    def refresh(self, changed: list[str]) -> None:
        if any(k in changed for k in LAYOUT_KEYS):
            self.settings.layout()
            self.controls.layout()
            self._layout()

    def _items(self) -> list[tuple[str, str]]:
        if self.page == "play":
            return [(texts.MENU_PLAY_EASY, "easy"), (texts.MENU_PLAY_HARD, "hard"), (texts.MENU_BACK, "back")]
        if self.page == "present":
            return [(part.name, f"part:{i}") for i, part in enumerate(self.app.presentation.deck.parts)]
        if self.page == "slides":
            pres = self.app.presentation
            part = pres.deck.parts[pres.part]
            return [(slide.name, f"slide:{i}") for i, slide in enumerate(part.slides)]
        return [(texts.MENU_PLAY, "play"), (texts.MENU_PRESENTATION, "present"), (texts.MENU_SETTINGS, "settings"),
                (texts.MENU_CONTROLS, "controls"), (texts.MENU_QUIT, "quit")]

    def page_title(self) -> str:
        if self.page == "slides":
            pres = self.app.presentation
            return pres.deck.parts[pres.part].name
        return texts.PRESENT_TITLE

    def notes(self) -> list[tuple[str, tuple]]:
        """Lines under a presentation page: the last slide that failed, file problems, an empty file."""
        if self.page not in PRESENT_PAGES:
            return []
        pres = self.app.presentation
        out = []
        if pres.last_error:
            out.append((texts.PRESENT_SLIDE_FAILED.format(error=pres.last_error), balance.COLOR_DEV_ERROR))
        if self.page == "present" and not pres.deck.parts:
            out.append((texts.PRESENT_EMPTY, balance.COLOR_MENU_MUTED))
        if self.page == "present" and pres.problems:
            out.append((texts.PRESENT_PROBLEMS.format(n=len(pres.problems)), balance.COLOR_DEV_ERROR))
        return out

    def _layout_present(self) -> None:
        """Columns of plain text buttons (PRESENT_MENU_ROWS each), the page title on top, Back centered below."""
        bw, bh = balance.BUTTON_SIZE
        gap, pad, col_gap = balance.MENU_BUTTON_GAP, balance.MENU_PAD_PX, balance.PRESENT_MENU_COL_GAP
        items = self._items()
        cols = max(1, math.ceil(len(items) / balance.PRESENT_MENU_ROWS))
        rows = max(1, math.ceil(len(items) / cols))           # even columns: 8 -> 4 + 4, not 7 + 1
        head = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize() + 10
        grid_w = cols * bw + (cols - 1) * col_gap
        grid_h = rows * bh + (rows - 1) * gap if items else 0
        pw = max(balance.MAIN_MENU_PANEL_WIDTH, grid_w + 2 * pad)
        ph = pad + head + grid_h + (gap * 2 if items else 0) + bh + pad
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        left = cx - grid_w // 2
        top = self.panel_rect.top + pad + head
        for i, (label, action) in enumerate(items):
            col, row = divmod(i, rows)
            rect = pygame.Rect(left + col * (bw + col_gap), top + row * (bh + gap), bw, bh)
            self.buttons.append(widgets.Button(rect, label, action, key_hint=str(i + 1) if i < 9 else ""))
        back = pygame.Rect(cx - bw // 2, self.panel_rect.bottom - pad - bh, bw, bh)
        self.buttons.append(widgets.Button(back, texts.MENU_BACK, "back"))

    def _layout(self) -> None:
        self.buttons = []
        if self.page in PRESENT_PAGES:
            self._layout_present()
            return
        if self.page not in ("main", "play"):
            return
        bw, bh = balance.BUTTON_SIZE
        gap, pad = balance.MENU_BUTTON_GAP, balance.MENU_PAD_PX
        items = self._items()
        head = 0
        if self.page == "play":
            head = self.app.assets.font("ui", balance.FONT_SIZE_UI).get_linesize() + 14
        pw = max(balance.MAIN_MENU_PANEL_WIDTH, bw + 2 * pad)
        ph = pad + head + len(items) * bh + (len(items) - 1) * gap + pad
        cx = balance.SCREEN_W // 2
        cy = balance.SCREEN_H // 2 + balance.MAIN_MENU_PANEL_Y
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        y = self.panel_rect.top + pad + head
        for i, (label, action) in enumerate(items):
            self.buttons.append(widgets.Button(pygame.Rect(cx - bw // 2, y, bw, bh), label, action, key_hint=str(i + 1)))
            y += bh + gap

    def open_k(self) -> float:
        return min(1.0, self.elapsed / balance.MENU_OPEN_TIME) if balance.MENU_OPEN_TIME > 0 else 1.0

    # ---- per frame -------------------------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.elapsed += dt
        if self.page == "settings":
            self.settings.update(dt)
            return
        if self.page == "controls":
            self.controls.update(dt)
            return
        _w, mouse = self.app.screen.mouse()
        for btn in self.buttons:
            btn.update_hover(mouse)

    def handle_event(self, event) -> str | None:
        """'easy' | 'hard' | 'quit' for the scene, else None (page changes happen here)."""
        if self.page == "settings":
            if self.settings.handle_event(event) == "back":
                self.set_page("main")
            return None
        if self.page == "controls":
            if self.controls.handle_event(event) == "back":
                self.set_page("main")
            return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            for btn in self.buttons:
                if btn.hit(pos):
                    return self._run(btn.action)
        elif event.type == pygame.KEYDOWN:
            if event.key in _BACK:
                if self.page != "main":
                    audio.play("ui_click")
                    self._back()
                return None
            idx = widgets.NUM_KEYS.get(event.key)
            if idx is None and event.key in _ENTER:
                idx = 0
            if idx is not None and 0 <= idx < len(self.buttons) and self.buttons[idx].trigger():
                return self._run(self.buttons[idx].action)
        return None

    def _back(self) -> None:
        """One level up: a part's slides -> the part list -> the main page (the presentation ends)."""
        self.set_page("present" if self.page == "slides" else "main")

    def _run(self, action: str) -> str | None:
        if action in ("play", "settings", "controls", "present"):
            self.set_page(action)
            return None
        if action == "back":
            self._back()
            return None
        if action.startswith("part:"):
            pres = self.app.presentation
            pres.last_error = ""
            pres.open_part(int(action[5:]), "menu")
            self.set_page("slides")
            return None
        return action                                   # easy / hard / quit / slide:<n>

    # ---- drawing ---------------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface) -> None:
        k = self.open_k()
        if self.page == "settings":
            self.settings.draw(target)
            return
        if self.page == "controls":
            self.controls.draw(target, k)
            return
        assets = self.app.assets
        sw = target.get_width()
        if self.page in PRESENT_PAGES:
            self._draw_present(target, k)
            return
        text = texts.GAME_TITLE.upper()
        shadow = assets.text("title", balance.FONT_SIZE_DEATH, text, balance.COLOR_OUTLINE)
        title = assets.text("title", balance.FONT_SIZE_DEATH, text, balance.COLOR_TITLE_TEXT)
        ty = self.panel_rect.top - balance.MAIN_MENU_TITLE_GAP
        target.blit(shadow, shadow.get_rect(center=(sw // 2 + 3, ty + 3)))
        target.blit(title, title.get_rect(center=(sw // 2, ty)))
        widgets.draw_panel(target, self.panel_rect, open_k=k)
        if self.page == "play":
            sub = assets.text("ui", balance.FONT_SIZE_UI, texts.MENU_PLAY_TITLE, balance.COLOR_MENU_MUTED)
            target.blit(sub, sub.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        for btn in self.buttons:
            btn.draw(target, assets, open_k=k)

    def _draw_present(self, target: pygame.Surface, k: float) -> None:
        assets = self.app.assets
        widgets.draw_panel(target, self.panel_rect, open_k=k)
        title = assets.text("title", balance.FONT_SIZE_MENU_TITLE, self.page_title(), balance.COLOR_TITLE_TEXT)
        target.blit(title, title.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + balance.MENU_PAD_PX)))
        for btn in self.buttons:
            btn.draw(target, assets, open_k=k)
        y = self.panel_rect.bottom + balance.MENU_BUTTON_GAP
        for text, color in self.notes():
            surf = assets.text("ui", balance.FONT_SIZE_UI, text, color)
            target.blit(surf, surf.get_rect(midtop=(self.panel_rect.centerx, y)))
            y += surf.get_height() + 4

    def debug_info(self) -> dict:
        info = {"menu page": self.page}
        if self.page == "settings":
            info.update(self.settings.debug_info())
        return info
