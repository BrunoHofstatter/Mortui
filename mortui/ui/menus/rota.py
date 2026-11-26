"""Rota Fortunae: the side panel and the HUD wheel panel (doc 10 §4, doc 12 C1, C4).

Side panel (non-pausing, left side): title · the two wheels as buttons (key 1 / 2, a little wheel, its name; the chosen
one outlined gold) · the colors Red / Black (key 3 switches; a click picks) · the odds line of that choice ("Chance
1/3 · pays x3", the machine's printed odds) · the bet row: [-] bet [+] [Max] (keys - / +, the mouse wheel, Q = Max;
the bet is red when you can't afford it) · the Spin button (E) · the hint.

HUD wheel panel (left side, middle; never at the same time as a side panel, the menu closes when you spin): the
wheel turning at the same angle as the machine (systems/gamble.wheel_angle), "300 on Red" while it spins; when it
stops, the color it landed on and the result "+600" in gold or "-300" in red; then it fades out.
Reads the world; every choice goes through systems/sidepanel.py and systems/gamble.py.
"""

from __future__ import annotations

from fractions import Fraction

import pygame

import balance
from mortui.data import texts
from mortui.render.machines import draw_wheel
from mortui.systems import economy, gamble, sidepanel
from mortui.ui import widgets
from mortui.ui.panels import SidePanelLayer


def _fraction(x: float) -> str:
    f = Fraction(x).limit_denominator(100)
    return f"{f.numerator}/{f.denominator}"


class RotaPanel(SidePanelLayer):
    kind = "rota"

    def __init__(self, app, scene):
        super().__init__(app, scene)
        self.extra: list[tuple[pygame.Rect, str]] = []          # (rect in body coords, action): colors and bet buttons
        self._role_hits: dict[str, list] = {}                    # "colors" / "bet" -> [(rect in the row, action)]

    def _text(self, font: str, size: int, text: str, color) -> pygame.Surface:
        return self.app.assets.text(font, size, text, color)

    def handle_event(self, event) -> bool:
        if self.is_open() and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            local = self._local(self.app.screen.to_internal(event.pos))
            world = self.world()
            for rect, action in self.extra:
                if rect.collidepoint(local):
                    self._act(world, action)
                    return True
        return super().handle_event(event)

    def _act(self, world, action: str) -> None:
        if action in gamble.COLORS:
            gamble.set_color(world, action)
        elif action == "minus":
            sidepanel.adjust(world, world.player, -1)
        elif action == "plus":
            sidepanel.adjust(world, world.player, 1)
        elif action == "max":
            gamble.bet_max(world)

    def render_body(self, world, p, width: int) -> pygame.Surface:
        gs = world.gamble
        gap = balance.SIDE_PANEL_ROW_GAP
        parts: list[tuple[pygame.Surface, int, str]] = []
        parts.append((self._text("title", balance.FONT_SIZE_SIDE_TITLE, texts.ROTA_TITLE, balance.COLOR_TITLE_TEXT),
                      0, ""))
        for i, wheel in enumerate(gamble.WHEELS):
            parts.append((self._wheel_row(world, wheel, i, wheel == gs.wheel, width), 0, f"row{i}"))
        parts.append((self._colors(gs, width), 0, "colors"))
        odds = texts.fill(texts.ROTA_ODDS, {"chance": _fraction(gamble.chance(gs.wheel, gs.color)),
                                            "payout": f"{gamble.payout(gs.wheel, gs.color):g}"})
        line = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, odds, balance.COLOR_MENU_TEXT)
        parts.append((line, (width - line.get_width()) // 2, ""))
        parts.append((self._bet_row(world, width), 0, "bet"))
        hint = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.ROTA_HINT, balance.COLOR_MENU_MUTED)
        bh = balance.SIDE_PANEL_BUTTON_H
        total = sum(s.get_height() for s, _x, _r in parts) + gap * len(parts) + bh + gap + hint.get_height()
        body = pygame.Surface((width, total), pygame.SRCALPHA)
        y = 0
        self.rows, self.extra = [], []
        for s, x, role in parts:
            body.blit(s, (x, y))
            if role.startswith("row"):
                self.rows.append((pygame.Rect(x, y, s.get_width(), s.get_height()), int(role[3:])))
            elif role in ("colors", "bet"):
                self.extra.extend((r.move(x, y), a) for r, a in self._role_hits.get(role, []))
            y += s.get_height() + gap
        rect = pygame.Rect(0, y, width, bh)
        enabled = gamble.spin_state(world) == "spin"
        if self.button is None or self.button.rect != rect:
            hover = self.button.hovered if self.button is not None else False
            self.button = widgets.Button(rect, texts.ROTA_SPIN, "spin", key_hint="E", enabled=enabled)
            self.button.hovered = hover
        self.button.enabled = enabled
        self.button.draw(body, self.app.assets)
        y += bh + gap
        body.blit(hint, ((width - hint.get_width()) // 2, y))
        return body

    def _wheel_row(self, world, wheel: str, index: int, selected: bool, width: int) -> pygame.Surface:
        h = balance.SIDE_PANEL_ROW_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        r = surf.get_rect()
        pygame.draw.rect(surf, balance.COLOR_SIDE_ROW, r)
        pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if selected else balance.COLOR_MENU_DISABLED, r,
                         balance.MENU_BORDER_PX if selected else 1)
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, str(index + 1), balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        rad = min(balance.ROTA_PANEL_WHEEL // 2, h // 2 - 4)
        draw_wheel(surf, (28 + rad, h // 2), rad, wheel, 0.0, pointer=False)
        name = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.ROTA_WHEELS[wheel],
                          balance.COLOR_MENU_TEXT if selected else balance.COLOR_MENU_MUTED)
        surf.blit(name, name.get_rect(midleft=(28 + 2 * rad + 10, h // 2)))
        counts = balance.GAMBLE_WHEELS[wheel]
        mix = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.fill(texts.ROTA_MIX, counts),
                         balance.COLOR_MENU_MUTED)
        surf.blit(mix, mix.get_rect(midright=(width - 8, h // 2)))
        return surf

    def _colors(self, gs, width: int) -> pygame.Surface:
        h = balance.ROTA_CHOICE_H
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        hits = self._role_hits["colors"] = []
        k = self._text("ui", balance.FONT_SIZE_SIDE_HINT, texts.ROTA_COLOR_KEY, balance.COLOR_MENU_BORDER)
        surf.blit(k, k.get_rect(midleft=(8, h // 2)))
        x0, gap = 24, 8
        bw = (width - x0 - gap) // 2
        for i, color in enumerate(gamble.COLORS):
            rect = pygame.Rect(x0 + i * (bw + gap), 0, bw, h)
            fill = balance.COLOR_WHEEL_RED if color == "red" else balance.COLOR_WHEEL_BLACK
            pygame.draw.rect(surf, fill, rect, border_radius=4)
            chosen = color == gs.color
            pygame.draw.rect(surf, balance.COLOR_SIDE_SELECTED if chosen else balance.COLOR_MENU_DISABLED, rect,
                             balance.MENU_BORDER_PX if chosen else 1, border_radius=4)
            t = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.ROTA_COLORS[color], balance.COLOR_MENU_TEXT)
            surf.blit(t, t.get_rect(center=rect.center))
            hits.append((rect, color))
        return surf

    def _bet_row(self, world, width: int) -> pygame.Surface:
        gs = world.gamble
        h = balance.ROTA_CHOICE_H
        bw = balance.ROTA_BET_BUTTON_W
        surf = pygame.Surface((width, h), pygame.SRCALPHA)
        hits = self._role_hits["bet"] = []
        label = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, texts.ROTA_BET, balance.COLOR_MENU_MUTED)
        surf.blit(label, label.get_rect(midleft=(0, h // 2)))
        x = label.get_width() + 8
        afford = economy.can_afford(world, gs.bet)
        slots = (("minus", texts.ROTA_MINUS, bw), ("value", texts.price(gs.bet), width - x - 3 * bw - 3 * 6),
                 ("plus", texts.ROTA_PLUS, bw),
                 ("max", texts.ROTA_MAX, bw))
        for action, text, w in slots:
            rect = pygame.Rect(x, 0, w, h)
            if action == "value":
                color = balance.COLOR_SIDE_PRICE if afford else balance.COLOR_PROMPT_REFUSAL
                t = self._text("ui", balance.FONT_SIZE_SIDE_PRICE, text, color)
                surf.blit(t, t.get_rect(center=rect.center))
            else:
                pygame.draw.rect(surf, balance.COLOR_BUTTON, rect, border_radius=4)
                pygame.draw.rect(surf, balance.COLOR_BUTTON_BORDER, rect, 1, border_radius=4)
                t = self._text("ui", balance.FONT_SIZE_SIDE_TEXT, text, balance.COLOR_MENU_TEXT)
                surf.blit(t, t.get_rect(center=rect.center))
                hits.append((rect, action))
            x += w + 6
        return surf


class WheelPanel:
    """The HUD wheel panel (doc 10 §4 "The spin"): left side, middle, while the wheel spins and its result shows."""

    def __init__(self, app):
        self.app = app
        app.assets.font("title", balance.FONT_SIZE_SIDE_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_GAMBLE_RESULT)
        app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)

    def draw(self, target: pygame.Surface, world) -> None:
        a = gamble.result_alpha(world)
        sp = world.gamble.spin
        if a <= 0 or sp is None or world.panel.open:
            return
        assets = self.app.assets
        pad = balance.SIDE_PANEL_PAD
        w = balance.GAMBLE_PANEL_W
        rad = balance.GAMBLE_PANEL_WHEEL
        title = assets.text("title", balance.FONT_SIZE_SIDE_TITLE, texts.ROTA_TITLE, balance.COLOR_TITLE_TEXT)
        if not sp.settled:
            line = assets.text("ui", balance.FONT_SIZE_SIDE_TEXT,
                               texts.fill(texts.ROTA_SPINNING, {"bet": texts.price(sp.bet),
                                                                "color": texts.ROTA_COLORS[sp.color]}),
                               balance.COLOR_MENU_TEXT)
            result = None
        else:
            line = assets.text("ui", balance.FONT_SIZE_SIDE_TEXT,
                               texts.fill(texts.ROTA_LANDED, {"color": texts.ROTA_COLORS[sp.landed]}),
                               balance.COLOR_MENU_TEXT)
            n = texts.price(round(abs(sp.profit)))
            result = assets.text("ui", balance.FONT_SIZE_GAMBLE_RESULT,
                                 texts.fill(texts.ROTA_WIN if sp.won else texts.ROTA_LOSE, {"n": n}),
                                 balance.COLOR_GAMBLE_WIN if sp.won else balance.COLOR_GAMBLE_LOSE)
        res_h = result.get_height() if result is not None else assets.font(
            "ui", balance.FONT_SIZE_GAMBLE_RESULT).get_linesize()
        h = pad + title.get_height() + pad + 2 * rad + pad + line.get_height() + 4 + res_h + pad
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        widgets.draw_panel(surf, surf.get_rect())
        y = pad
        surf.blit(title, title.get_rect(midtop=(w // 2, y)))
        y += title.get_height() + pad
        draw_wheel(surf, (w // 2, y + rad), rad, sp.wheel, gamble.wheel_angle(world, sp.wheel))
        y += 2 * rad + pad
        surf.blit(line, line.get_rect(midtop=(w // 2, y)))
        y += line.get_height() + 4
        if result is not None:
            surf.blit(result, result.get_rect(midtop=(w // 2, y)))
        if a < 1.0:
            surf.set_alpha(round(255 * a))
        sh = target.get_height()
        target.blit(surf, (balance.SIDE_PANEL_LEFT, max(0, (sh - h) // 2)))
