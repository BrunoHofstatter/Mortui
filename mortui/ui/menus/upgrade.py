"""The Upgrade Machine side panel (doc 10 §2, doc 12 C4, doc 12b §2). Non-pausing, left side.

Title · the weapon list (key 1 / 2 / 3 / Q, icon, name, upgrades bought "n/3"; the selected one outlined gold; it
starts on the weapon in your hands) · the header "Pistol · Double barrel" · the track: 3 squares with arrows between
them (bought: filled with a check mark, still clickable to read; next: gold outline; locked: gray with a lock, no
description; all bought: MAX) · the description of the square being read · its price (gold, red when you can't
afford it) or "Bought" · the Buy button (E) · the hint. Reads the world; the choices go through
systems/sidepanel.py and systems/machines.py.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts
from mortui.systems import economy, machines
from mortui.ui import widgets
from mortui.ui.panels import SidePanelLayer
from mortui.weapons import upgrades


def _check(surf: pygame.Surface, rect: pygame.Rect, color) -> None:
    w = max(2, rect.w // 12)
    pts = [(rect.left + rect.w * 0.25, rect.top + rect.h * 0.52), (rect.left + rect.w * 0.43, rect.top + rect.h * 0.7),
           (rect.left + rect.w * 0.76, rect.top + rect.h * 0.32)]
    pygame.draw.lines(surf, color, False, [(round(x), round(y)) for x, y in pts], w)


def _lock(surf: pygame.Surface, rect: pygame.Rect, color) -> None:
    bw, bh = rect.w * 0.42, rect.h * 0.3
    body = pygame.Rect(0, 0, round(bw), round(bh))
    body.center = (rect.centerx, rect.centery + round(rect.h * 0.08))
    pygame.draw.rect(surf, color, body, border_radius=2)
    shackle = pygame.Rect(0, 0, round(bw * 0.64), round(bh * 1.1))
    shackle.midbottom = (rect.centerx, body.top + 2)
    pygame.draw.arc(surf, color, shackle, 0, 3.1416, max(2, rect.w // 18))


class UpgradePanel(SidePanelLayer):
    kind = "upgrade"
    NAMES = ("UPGRADE_ROW_ICON", "SVG_SCALE")

    def __init__(self, app, scene):
        super().__init__(app, scene)
        self.squares: list[tuple[pygame.Rect, int]] = []        # (rect in body coords, tier)
        self.load()

    def load(self) -> None:
        iw, ih = balance.UPGRADE_ROW_ICON
        self.icons = {k: self.app.assets.image(f"{k}_icon", (iw, ih)) for k in balance.WEAPONS}

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def _text(self, font: str, size: int, text: str, color) -> pygame.Surface:
        return self.app.assets.text(font, size, text, color)

    def handle_event(self, event) -> bool:
        if (self.is_open() and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            local = self._local(self.app.screen.to_internal(event.pos))
            for rect, tier in self.squares:
                if rect.collidepoint(local):
                    world = self.world()
                    machines.view(world, world.player, tier)
                    return True
        return super().handle_event(event)

    def render_body(self, world, p, width: int) -> pygame.Surface:
        ui = self.app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        gap = balance.SIDE_PANEL_ROW_GAP
        parts: list[tuple[pygame.Surface, int, str]] = []          # (surface, x, role)
        parts.append((self._text("title", balance.FONT_SIZE_SIDE_TITLE, texts.UPGRADE_TITLE, balance.COLOR_TITLE_TEXT),
                      0, ""))
        which, w = machines.selected(world, p)
        slots = machines.panel_slots(p)
        sel_index = slots.index(which) if which in slots else machines.QKEY
        for i, slot in enumerate(slots):
            if slot is None:
                continue
            from mortui.weapons import base as wb
            weapon = wb.weapon_at(p, slot)
            parts.append((self._row(weapon, i, i == sel_index, width), 0, f"row{i}"))
        if w is not None:
            top = upgrades.max_level(w.key)
            tier = machines.viewed_tier(world, w)
            name, desc, _general = machines.text_for(w.key, tier)
            header = texts.UPGRADE_HEADER.format(weapon=texts.WEAPON_NAMES.get(w.key, w.key), name=name)
            parts.append((self._text("ui", balance.FONT_SIZE_SIDE_PRICE, header, balance.COLOR_SIDE_PRICE), 0, ""))
            parts.append((self._track(w, tier, top, width), 0, "track"))
            state = machines.tier_state(w, tier)
            lines = widgets.wrap_lines(ui, desc, width)
            line_h = ui.get_linesize()
            block = pygame.Surface((width, max(1, len(lines) * line_h)), pygame.SRCALPHA)
            for j, line in enumerate(lines):
                block.blit(self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_MENU_TEXT), (0, j * line_h))
            parts.append((block, 0, ""))
            buy = machines.buy_state(world, p, w)
            if buy == "max":
                status = self._text("title", balance.FONT_SIZE_SIDE_TITLE, texts.UPGRADE_MAX, balance.COLOR_UPGRADE_MAX)
            elif state == "bought":
                status = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.UPGRADE_BOUGHT, balance.COLOR_MENU_MUTED)
            elif buy == "no_power":
                status = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.PERK_STATES["no_power"],
                                    balance.COLOR_MENU_MUTED)
            else:
                cost = machines.price(w, tier)
                color = balance.COLOR_SIDE_PRICE if economy.can_afford(world, cost) else balance.COLOR_PROMPT_REFUSAL
                status = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.price(cost), color)
            parts.append((status, (width - status.get_width()) // 2, ""))
            enabled = buy == "buy"
        else:
            enabled = False
        hint = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.UPGRADE_HINT, balance.COLOR_MENU_MUTED)
        bh = balance.SIDE_PANEL_BUTTON_H
        total = sum(s.get_height() for s, _x, _r in parts) + gap * len(parts) + bh + gap + hint.get_height()
        body = pygame.Surface((width, total), pygame.SRCALPHA)
        y = 0
        self.rows, self.squares = [], []
        for s, x, role in parts:
            body.blit(s, (x, y))
            if role.startswith("row"):
                self.rows.append((pygame.Rect(x, y, s.get_width(), s.get_height()), int(role[3:])))
            elif role == "track":
                self.squares = [(r.move(x, y), t) for r, t in self._square_rects]
            y += s.get_height() + gap
        rect = pygame.Rect(0, y, width, bh)
        if self.button is None or self.button.rect != rect:
            hover = self.button.hovered if self.button is not None else False
            self.button = widgets.Button(rect, texts.UPGRADE_BUY, "buy", key_hint="E", enabled=enabled)
            self.button.hovered = hover
        self.button.enabled = enabled
        self.button.draw(body, self.app.assets)
        y += bh + gap
        body.blit(hint, ((width - hint.get_width()) // 2, y))
        return body

    def _row(self, w, index: int, selected: bool, width: int) -> pygame.Surface:
        h = balance.SIDE_PANEL_ROW_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        r = surf.get_rect()
        pygame.draw.rect(surf, balance.COLOR_SIDE_ROW, r)
        pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if selected else balance.COLOR_MENU_DISABLED, r,
                         balance.MENU_BORDER_PX if selected else 1)
        keyname = texts.HUD_MELEE_KEY if index == machines.QKEY else str(index + 1)
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, keyname, balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        x = 26
        icon = self.icons.get(w.key)
        if icon is not None:
            surf.blit(icon, icon.get_rect(midleft=(x, h // 2)))
            x += icon.get_width() + 8
        name = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.WEAPON_NAMES.get(w.key, w.key), balance.COLOR_MENU_TEXT)
        surf.blit(name, name.get_rect(midleft=(x, h // 2)))
        top = upgrades.max_level(w.key)
        count = (texts.UPGRADE_MAX if w.level >= top else texts.UPGRADE_COUNT.format(n=w.level, top=top))
        color = balance.COLOR_UPGRADE_MAX if w.level >= top else balance.COLOR_MENU_MUTED
        c = self._text("ui", balance.FONT_SIZE_SIDE_HINT, count, color)
        surf.blit(c, c.get_rect(midright=(width - 8, h // 2)))
        return surf

    def _track(self, w, viewed: int, top: int, width: int) -> pygame.Surface:
        sq, ar = balance.UPGRADE_SQUARE_PX, balance.UPGRADE_ARROW_PX
        total = top * sq + (top - 1) * ar
        surf = pygame.Surface((width, sq + 4), pygame.SRCALPHA)
        x0 = (width - total) // 2
        self._square_rects = []
        for i in range(top):
            tier = i + 1
            rect = pygame.Rect(x0 + i * (sq + ar), 2, sq, sq)
            state = machines.tier_state(w, tier)
            if state == "bought":
                pygame.draw.rect(surf, balance.COLOR_UPGRADE_BOUGHT, rect, border_radius=4)
                _check(surf, rect, balance.COLOR_UPGRADE_CHECK)
            elif state == "next":
                pygame.draw.rect(surf, balance.COLOR_UPGRADE_NEXT, rect, border_radius=4)
                label = self._text("title", balance.FONT_SIZE_SIDE_PRICE, texts.roman(tier), balance.COLOR_SIDE_PRICE)
                surf.blit(label, label.get_rect(center=rect.center))
            else:
                pygame.draw.rect(surf, balance.COLOR_UPGRADE_LOCKED, rect, border_radius=4)
                _lock(surf, rect, balance.COLOR_MENU_DISABLED)
            border = balance.COLOR_SIDE_SELECTED if tier == viewed and state != "locked" else balance.COLOR_MENU_DISABLED
            pygame.draw.rect(surf, border, rect, balance.MENU_BORDER_PX if tier == viewed else 1, border_radius=4)
            if i < top - 1:
                ay = rect.centery
                ax0, ax1 = rect.right + 4, rect.right + ar - 4
                color = balance.COLOR_MENU_BORDER if tier <= w.level else balance.COLOR_MENU_DISABLED
                pygame.draw.line(surf, color, (ax0, ay), (ax1, ay), 2)
                pygame.draw.polygon(surf, color, [(ax1, ay), (ax1 - 6, ay - 5), (ax1 - 6, ay + 5)])
            self._square_rects.append((rect, tier))
        return surf
