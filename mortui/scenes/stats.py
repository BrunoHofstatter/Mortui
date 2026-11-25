"""Stats scene shown after Death ("Mortuus es") or Victory (gold "Vicisti") (doc 12 D2-D3).

Shows: Round reached (with "New best!" when beaten), Kills, Coins earned, Coins spent, Time, Favorite weapon.
Buttons: Play again (same difficulty) · Main menu.
Does NOT pause the app clock; carries over any remaining `after` timers from the finished match so
automated runs (such as `rounds_sim` checking `after 540 rounds expect won`) still finish cleanly.
"""

from __future__ import annotations

import pygame

import balance
from mortui.core import loader
from mortui.data import texts
from mortui.scenes.base import Scene
from mortui.systems import stats as stats_mod
from mortui.ui import widgets

_NUM_KEYS = {pygame.K_1: 0, pygame.K_2: 1}
_LAYOUT_KEYS = ("BUTTON_SIZE", "MENU_BUTTON_GAP", "MENU_PAD_PX", "STATS_PANEL_WIDTH",
                "STATS_ROW_GAP", "FONT_SIZE_DEATH", "FONT_SIZE_STATS_VALUE",
                "FONT_SIZE_MENU_BUTTON", "FONT_SIZE_UI")


class StatsScene(Scene):
    def __init__(self, app, summary: stats_mod.MatchSummary, timers: list | None = None):
        super().__init__(app)
        self.summary = summary
        self.scenario = summary.scenario
        self.timers: list[tuple[float, int, str]] = list(timers) if timers else []
        self.elapsed = 0.0
        self.panel_rect = pygame.Rect(0, 0, 1, 1)
        self.buttons: list[widgets.Button] = []
        app.assets.font("title", balance.FONT_SIZE_DEATH)
        app.assets.font("ui", balance.FONT_SIZE_STATS_VALUE)
        app.assets.font("ui", balance.FONT_SIZE_MENU_BUTTON)
        app.assets.font("ui", balance.FONT_SIZE_UI)
        pygame.mouse.set_visible(True)
        self._layout()
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        if any(k in changed for k in _LAYOUT_KEYS):
            self._layout()

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)

    def _rows(self) -> list[tuple[str, str, str]]:
        s = self.summary
        round_val = texts.roman(s.round_reached) if s.round_reached > 0 else texts.STATS_NONE
        fav = texts.WEAPON_NAMES.get(s.favorite_weapon, s.favorite_weapon) if s.favorite_weapon else texts.STATS_NONE
        return [
            (texts.STATS_LABELS["round"], round_val, texts.STATS_NEW_BEST if s.new_best else ""),
            (texts.STATS_LABELS["kills"], str(s.kills), ""),
            (texts.STATS_LABELS["earned"], texts.price(s.coins_earned), ""),
            (texts.STATS_LABELS["spent"], texts.price(s.coins_spent), ""),
            (texts.STATS_LABELS["time"], stats_mod.format_time(s.time), ""),
            (texts.STATS_LABELS["favorite"], fav, ""),
        ]

    def _layout(self) -> None:
        pad = balance.MENU_PAD_PX
        rows = self._rows()
        row_h = self.app.assets.font("ui", balance.FONT_SIZE_STATS_VALUE).get_linesize() + balance.STATS_ROW_GAP
        bw, bh = balance.BUTTON_SIZE
        pw = max(balance.STATS_PANEL_WIDTH, bw * 2 + balance.MENU_BUTTON_GAP + 2 * pad)
        ph = pad + len(rows) * row_h + 24 + bh + pad
        cx = balance.SCREEN_W // 2
        cy = balance.SCREEN_H // 2 + 52
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        by = self.panel_rect.bottom - pad - bh
        gap = balance.MENU_BUTTON_GAP
        left_x = cx - bw - gap // 2
        right_x = cx + gap // 2
        self.buttons = [
            widgets.Button(pygame.Rect(left_x, by, bw, bh), texts.STATS_PLAY_AGAIN, "play_again", key_hint="1"),
            widgets.Button(pygame.Rect(right_x, by, bw, bh), texts.STATS_MAIN_MENU, "main_menu", key_hint="2"),
        ]

    def update(self, dt: float) -> None:
        now = self.app.clock.now
        while self.timers and now >= self.timers[0][0] - balance.TIME_EPSILON:
            _due, _n, line = self.timers.pop(0)
            ok, out = self.app.run_command(line, source="after")
            if self.app.dev is not None:
                for text in out:
                    self.app.dev.message(text, balance.COLOR_DEV_OK if ok else balance.COLOR_DEV_ERROR)

    def update_view(self, dt: float) -> None:
        pygame.mouse.set_visible(True)
        self.elapsed += dt
        _w, mouse = self.app.screen.mouse()
        for btn in self.buttons:
            btn.update_hover(mouse)

    def handle_event(self, event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = self.app.screen.to_internal(event.pos)
            for btn in self.buttons:
                if btn.hit(pos):
                    self._run(btn.action)
                    return True
        elif event.type == pygame.KEYDOWN:
            idx = _NUM_KEYS.get(event.key)
            if idx is not None and 0 <= idx < len(self.buttons) and self.buttons[idx].trigger():
                self._run(self.buttons[idx].action)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.buttons[0].trigger():
                    self._run(self.buttons[0].action)
                    return True
            if event.key == pygame.K_ESCAPE:
                if self.buttons[1].trigger():
                    self._run(self.buttons[1].action)
                    return True
        return False

    def _run(self, action: str) -> None:
        if action == "play_again":
            self.app.restart_match(difficulty=self.summary.difficulty, from_play=self.summary.scenario == "play")
        elif action == "main_menu":
            self.app.open_start_menu()

    def draw(self, target: pygame.Surface) -> None:
        target.fill(balance.COLOR_BACKGROUND)
        sw = target.get_width()
        assets = self.app.assets

        # Title: "Mortuus es" (red) or gold "Vicisti"
        title_str = texts.VICTORY_TITLE if self.summary.won else texts.DEATH_TITLE
        title_color = balance.COLOR_VICTORY_TEXT if self.summary.won else balance.COLOR_DEATH_TEXT
        shadow = assets.text("title", balance.FONT_SIZE_DEATH, title_str, balance.COLOR_OUTLINE)
        title = assets.text("title", balance.FONT_SIZE_DEATH, title_str, title_color)
        ty = self.panel_rect.top - 78
        target.blit(shadow, shadow.get_rect(center=(sw // 2 + 3, ty + 3)))
        target.blit(title, title.get_rect(center=(sw // 2, ty)))

        diff_name = texts.DIFFICULTY_NAMES.get(self.summary.difficulty, self.summary.difficulty)
        sub = assets.text("ui", balance.FONT_SIZE_UI, diff_name, balance.COLOR_MENU_MUTED)
        target.blit(sub, sub.get_rect(center=(sw // 2, self.panel_rect.top - 22)))

        widgets.draw_panel(target, self.panel_rect, open_k=1.0)

        pad = balance.MENU_PAD_PX
        row_h = assets.font("ui", balance.FONT_SIZE_STATS_VALUE).get_linesize() + balance.STATS_ROW_GAP
        y = self.panel_rect.top + pad
        left = self.panel_rect.left + pad + 8
        right = self.panel_rect.right - pad - 8
        for label_str, value_str, badge in self._rows():
            lbl = assets.text("ui", balance.FONT_SIZE_UI, label_str, balance.COLOR_MENU_MUTED)
            val = assets.text("ui", balance.FONT_SIZE_STATS_VALUE, value_str, balance.COLOR_MENU_TEXT)
            cy = y + row_h // 2
            target.blit(lbl, lbl.get_rect(midleft=(left, cy)))
            val_rect = val.get_rect(midright=(right, cy))
            target.blit(val, val_rect)
            if badge:
                b_surf = assets.text("ui", balance.FONT_SIZE_UI, badge, balance.COLOR_NEW_BEST)
                target.blit(b_surf, b_surf.get_rect(midright=(val_rect.left - 12, cy)))
            y += row_h

        for btn in self.buttons:
            btn.draw(target, assets, open_k=1.0)

    def debug_info(self) -> dict:
        return {"scene": f"stats ({self.summary.outcome})", "round": self.summary.round_reached,
                "kills": self.summary.kills}
