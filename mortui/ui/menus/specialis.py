"""The Specialis Machine side panel (doc 10 §3, doc 12 C4). Non-pausing, left side.

Title · two cards (key 1 / 2, the card's name, its price in gold (red when you can't afford it) or its state:
"Ammo already full", "Used this round", "Needs power"; the selected one outlined gold) · the selected card's
description · the "No creatures nearby" warning for a Dragon's Wrath that would hit nothing (it still sells) · the
Buy button (E, grayed when it can't buy) · the hint. Reads the world; the choices go through systems/sidepanel.py and
systems/machines.py.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts
from mortui.systems import machines
from mortui.ui import widgets
from mortui.ui.panels import SidePanelLayer


class SpecialisPanel(SidePanelLayer):
    kind = "specialis"

    def _text(self, font: str, size: int, text: str, color) -> pygame.Surface:
        return self.app.assets.text(font, size, text, color)

    def render_body(self, world, p, width: int) -> pygame.Surface:
        ui = self.app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        gap = balance.SIDE_PANEL_ROW_GAP
        parts: list[tuple[pygame.Surface, int, str]] = []
        parts.append((self._text("title", balance.FONT_SIZE_SIDE_TITLE, texts.SPECIALIS_TITLE,
                                 balance.COLOR_TITLE_TEXT), 0, ""))
        sel = machines.selected_card(world)
        for i, card in enumerate(machines.CARDS):
            parts.append((self._card(world, p, card, i, card == sel, width), 0, f"row{i}"))
        lines = widgets.wrap_lines(ui, texts.SPECIALIS_DESCRIPTIONS.get(sel, ""), width)
        line_h = ui.get_linesize()
        block = pygame.Surface((width, max(1, len(lines) * line_h)), pygame.SRCALPHA)
        for j, line in enumerate(lines):
            block.blit(self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_MENU_TEXT), (0, j * line_h))
        parts.append((block, 0, ""))
        state = machines.card_state(world, p, sel)
        if sel == "wrath" and state in ("buy", "poor") and not machines.wrath_targets(world, p):
            warn = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.SPECIALIS_NO_TARGETS, balance.COLOR_SIDE_WARN)
            parts.append((warn, (width - warn.get_width()) // 2, ""))
        hint = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.SPECIALIS_HINT, balance.COLOR_MENU_MUTED)
        bh = balance.SIDE_PANEL_BUTTON_H
        total = sum(s.get_height() for s, _x, _r in parts) + gap * len(parts) + bh + gap + hint.get_height()
        body = pygame.Surface((width, total), pygame.SRCALPHA)
        y = 0
        self.rows = []
        for s, x, role in parts:
            body.blit(s, (x, y))
            if role.startswith("row"):
                self.rows.append((pygame.Rect(x, y, s.get_width(), s.get_height()), int(role[3:])))
            y += s.get_height() + gap
        rect = pygame.Rect(0, y, width, bh)
        enabled = state == "buy"
        if self.button is None or self.button.rect != rect:
            hover = self.button.hovered if self.button is not None else False
            self.button = widgets.Button(rect, texts.SPECIALIS_BUY, "buy", key_hint="E", enabled=enabled)
            self.button.hovered = hover
        self.button.enabled = enabled
        self.button.draw(body, self.app.assets)
        y += bh + gap
        body.blit(hint, ((width - hint.get_width()) // 2, y))
        return body

    def _card(self, world, p, card: str, index: int, selected: bool, width: int) -> pygame.Surface:
        h = balance.SPECIALIS_CARD_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        r = surf.get_rect()
        state = machines.card_state(world, p, card)
        pygame.draw.rect(surf, balance.COLOR_SIDE_ROW if state != "used" else balance.COLOR_MENU_BG, r)
        pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if selected else balance.COLOR_MENU_DISABLED, r,
                         balance.MENU_BORDER_PX if selected else 1)
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, str(index + 1), balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        muted = state in ("full", "used", "no_power")
        name = self._text("title", balance.FONT_SIZE_SIDE_PRICE, texts.SPECIALIS_CARDS[card],
                          balance.COLOR_MENU_MUTED if muted else balance.COLOR_TITLE_TEXT)
        surf.blit(name, name.get_rect(midleft=(28, h // 2 - h // 6)))
        if state in texts.SPECIALIS_STATES:
            line = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.SPECIALIS_STATES[state], balance.COLOR_MENU_MUTED)
        else:
            color = balance.COLOR_SIDE_PRICE if state == "buy" else balance.COLOR_PROMPT_REFUSAL
            line = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.price(machines.card_price(card)), color)
        surf.blit(line, line.get_rect(midleft=(28, h // 2 + h // 5)))
        return surf
