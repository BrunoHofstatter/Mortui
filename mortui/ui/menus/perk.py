"""The perk station side panel (doc 09 §1, doc 10 §1, doc 12 C3, C4, doc 12b §3). Non-pausing, left side.

Station view: the perk's name (title font, gold), its badge, the description, then the price (gold, red when you
can't afford it) or the station's state ("Owned", "Needs power", "Coming soon"), and the Buy button (E).
Replace view (every slot full): "Your perk slots are full" · "Choose a perk to give up." · the new perk with its
price · one row per perk that can be given up (keys 1 / 2 / 3, the selected one outlined gold; never +1 Perk Slot)
· the Replace button (E). Reads the world; the choices go through systems/sidepanel.py.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts
from mortui.systems import economy, perks
from mortui.ui import widgets
from mortui.ui.panels import SidePanelLayer


class PerkPanel(SidePanelLayer):
    kind = "perk"
    NAMES = ("SIDE_PANEL_ICON_PX", "SIDE_PANEL_ROW_ICON_PX", "UPGRADE_ROW_ICON", "PERK_ORDER", "WEAPONS", "SVG_SCALE")

    def __init__(self, app, scene):
        super().__init__(app, scene)
        self.load()

    def load(self) -> None:
        big, small = balance.SIDE_PANEL_ICON_PX, balance.SIDE_PANEL_ROW_ICON_PX
        self.icons = {k: self.app.assets.image(f"perk_{k}", (big, big)) for k in balance.PERK_ORDER}
        self.small = {k: self.app.assets.image(f"perk_{k}", (small, small)) for k in balance.PERK_ORDER}
        iw, ih = balance.UPGRADE_ROW_ICON
        self.weapon_icons = {k: self.app.assets.image(f"{k}_icon", (iw, ih)) for k in balance.WEAPONS}

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def _text(self, font: str, size: int, text: str, color) -> pygame.Surface:
        return self.app.assets.text(font, size, text, color)

    def render_body(self, world, p, width: int) -> pygame.Surface:
        sp = world.panel
        if sp.view == "replace":
            return self._replace(world, p, width)
        if sp.view == "sacrifice":
            return self._sacrifice(world, p, width)
        return self._station(world, p, width)

    # ---- station view -----------------------------------------------------------------------------------
    def _station(self, world, p, width: int) -> pygame.Surface:
        sid = world.panel.station
        key = perks.station_perk(world, sid)
        state = perks.station_state(world, p, sid)
        ui = self.app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        parts: list[tuple[pygame.Surface, int]] = []        # (surface, x) stacked downwards
        title = self._text("title", balance.FONT_SIZE_SIDE_TITLE, texts.PERK_NAMES.get(key, key), balance.COLOR_TITLE_TEXT)
        parts.append((title, 0))
        icon = self.icons.get(key)
        desc_w = width - (icon.get_width() + 12 if icon is not None else 0)
        lines = widgets.wrap_lines(ui, texts.PERK_DESCRIPTIONS.get(key, ""), desc_w)
        line_h = ui.get_linesize()
        block_h = max(icon.get_height() if icon is not None else 0, len(lines) * line_h)
        block = pygame.Surface((width, block_h), pygame.SRCALPHA)
        x = 0
        if icon is not None:
            block.blit(icon, (0, (block_h - icon.get_height()) // 2))
            x = icon.get_width() + 12
        ty = (block_h - len(lines) * line_h) // 2
        for i, line in enumerate(lines):
            block.blit(self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_MENU_TEXT), (x, ty + i * line_h))
        parts.append((block, 0))
        if state in texts.PERK_STATES:
            status = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.PERK_STATES[state], balance.COLOR_MENU_MUTED)
        else:
            color = balance.COLOR_SIDE_PRICE if state == "buy" else balance.COLOR_PROMPT_REFUSAL
            status = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.price(perks.price(key)), color)
        parts.append((status, (width - status.get_width()) // 2))
        return self._stack(parts, width, texts.PERK_BUY, state == "buy", texts.SIDE_PANEL_HINT)

    # ---- replace view -----------------------------------------------------------------------------------
    def _replace(self, world, p, width: int) -> pygame.Surface:
        sid = world.panel.station
        key = perks.station_perk(world, sid)
        ui = self.app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        title_font = self.app.assets.font("title", balance.FONT_SIZE_SIDE_TITLE)
        parts: list[tuple[pygame.Surface, int]] = []
        for line in widgets.wrap_lines(title_font, texts.PERK_REPLACE_TITLE, width):
            parts.append((self._text("title", balance.FONT_SIZE_SIDE_TITLE, line, balance.COLOR_TITLE_TEXT), 0))
        for line in widgets.wrap_lines(ui, texts.PERK_REPLACE_LINE, width):
            parts.append((self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_MENU_TEXT), 0))
        afford = economy.can_afford(world, perks.price(key))
        new = self._row(key, f"{texts.PERK_NAMES.get(key, key)}: {texts.price(perks.price(key))}", width, "+",
                        False, balance.COLOR_SIDE_PRICE if afford else balance.COLOR_PROMPT_REFUSAL)
        parts.append((new, 0))
        self._row_parts = []
        choices = perks.replaceable(p)
        sel = min(world.panel.selected, max(0, len(choices) - 1))
        for i, k in enumerate(choices):
            keyname = str(i + 1) if i < 3 else texts.HUD_MELEE_KEY
            row = self._row(k, texts.PERK_NAMES.get(k, k), width, keyname, i == sel, balance.COLOR_MENU_TEXT)
            parts.append((row, 0))
            self._row_parts.append((len(parts) - 1, i))
        if choices:
            warn = perks.replace_warning(p, key, choices[sel])
            if warn:
                for line in widgets.wrap_lines(ui, warn, width):
                    parts.append((self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_SIDE_WARN), 0))
        return self._stack(parts, width, texts.PERK_REPLACE, afford and bool(choices), texts.SIDE_PANEL_REPLACE_HINT,
                           has_rows=True)

    # ---- Sacrifice of Arms gun-choice view (doc 09 §3.11, doc 12b §3) ------------------------------------
    def _sacrifice(self, world, p, width: int) -> pygame.Surface:
        sid = world.panel.station
        key = perks.station_perk(world, sid)
        replace = world.panel.pending_replace
        mode = perks.sacrifice_mode(p, replace) or "drop"
        ui = self.app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        title_font = self.app.assets.font("title", balance.FONT_SIZE_SIDE_TITLE)
        parts: list[tuple[pygame.Surface, int]] = []
        for line in widgets.wrap_lines(title_font, texts.PERK_SACRIFICE_TITLE, width):
            parts.append((self._text("title", balance.FONT_SIZE_SIDE_TITLE, line, balance.COLOR_TITLE_TEXT), 0))
        prompt = texts.PERK_SACRIFICE_KEEP_LINE if mode == "keep" else texts.PERK_SACRIFICE_DROP_LINE
        for line in widgets.wrap_lines(ui, prompt, width):
            parts.append((self._text("ui", balance.FONT_SIZE_SIDE_TEXT, line, balance.COLOR_MENU_TEXT), 0))
        afford = economy.can_afford(world, perks.price(key))
        price_surf = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, texts.price(perks.price(key)),
                                balance.COLOR_SIDE_PRICE if afford else balance.COLOR_PROMPT_REFUSAL)
        parts.append((price_surf, (width - price_surf.get_width()) // 2))
        self._row_parts = []
        guns = p.weapons.guns() if p is not None and p.weapons is not None else []
        sel = min(world.panel.selected, max(0, len(guns) - 1))
        for i, (_slot_idx, gun) in enumerate(guns):
            row = self._gun_row(gun, str(i + 1), width, i == sel)
            parts.append((row, 0))
            self._row_parts.append((len(parts) - 1, i))
        btn = texts.PERK_SACRIFICE_KEEP_BTN if mode == "keep" else texts.PERK_SACRIFICE_DROP_BTN
        hint = texts.SIDE_PANEL_SACRIFICE_KEEP_HINT if mode == "keep" else texts.SIDE_PANEL_SACRIFICE_DROP_HINT
        return self._stack(parts, width, btn, afford and bool(guns), hint, has_rows=True)

    def _gun_row(self, gun, keyname: str, width: int, selected: bool) -> pygame.Surface:
        h = balance.SIDE_PANEL_ROW_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        r = surf.get_rect()
        pygame.draw.rect(surf, balance.COLOR_SIDE_ROW, r)
        pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if selected else balance.COLOR_MENU_DISABLED, r,
                         balance.MENU_BORDER_PX if selected else 1)
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, keyname, balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        x = 26
        icon = self.weapon_icons.get(gun.key)
        if icon is not None:
            surf.blit(icon, icon.get_rect(midleft=(x, h // 2)))
            x += icon.get_width() + 8
        t = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.WEAPON_NAMES.get(gun.key, gun.key),
                       balance.COLOR_MENU_TEXT)
        surf.blit(t, t.get_rect(midleft=(x, h // 2)))
        if gun.level:
            lv = self._text("ui", balance.FONT_SIZE_SIDE_HINT, f"U{gun.level}", balance.COLOR_SIDE_PRICE)
            surf.blit(lv, lv.get_rect(midright=(width - 8, h // 2)))
        return surf

    def _row(self, key: str, label: str, width: int, keyname: str, selected: bool, color) -> pygame.Surface:
        h = balance.SIDE_PANEL_ROW_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        r = surf.get_rect()
        pygame.draw.rect(surf, balance.COLOR_SIDE_ROW, r)
        pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if selected else balance.COLOR_MENU_DISABLED, r,
                         balance.MENU_BORDER_PX if selected else 1)
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, keyname, balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        icon = self.small.get(key)
        x = 28
        if icon is not None:
            surf.blit(icon, icon.get_rect(midleft=(x, h // 2)))
            x += icon.get_width() + 10
        t = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, label, color)
        surf.blit(t, t.get_rect(midleft=(x, h // 2)))
        return surf

    # ---- layout -------------------------------------------------------------------------------------------
    def _stack(self, parts, width: int, label: str, enabled: bool, hint_text: str, has_rows: bool = False) -> pygame.Surface:
        gap = balance.SIDE_PANEL_ROW_GAP
        hint = self._text("ui", balance.FONT_SIZE_SIDE_HINT, hint_text, balance.COLOR_MENU_MUTED)
        bh = balance.SIDE_PANEL_BUTTON_H
        total = sum(s.get_height() for s, _x in parts) + gap * len(parts) + bh + gap + hint.get_height()
        body = pygame.Surface((width, total), pygame.SRCALPHA)
        y = 0
        rows = dict(getattr(self, "_row_parts", []) if parts and has_rows else [])
        self.rows = []
        for i, (s, x) in enumerate(parts):
            body.blit(s, (x, y))
            if i in rows:
                self.rows.append((pygame.Rect(x, y, s.get_width(), s.get_height()), rows[i]))
            y += s.get_height() + gap
        rect = pygame.Rect(0, y, width, bh)
        if self.button is None or self.button.label != label or self.button.rect != rect:
            hover = self.button.hovered if self.button is not None else False
            self.button = widgets.Button(rect, label, "buy", key_hint="E", enabled=enabled)
            self.button.hovered = hover
        self.button.enabled = enabled
        self.button.draw(body, self.app.assets)
        y += bh + gap
        body.blit(hint, ((width - hint.get_width()) // 2, y))
        return body
