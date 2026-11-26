"""Lucky chest menu (doc 06 §3, doc 12 C4): centered, the game dimmed and paused (pause owner "chest").

Reads world.chest (systems/chest.py) and calls its plain functions; never changes state itself.
- Main view: the 4 options with their prices. Can't afford -> red price, grayed button; an option the pool
  can't serve (small-pool guard, plan §2.6) is grayed too. Normal rolls at once; the others open the grid.
- Grid view (Eliminate / Pick / Exact): every chest weapon with its icon, name and one-line description (no
  numbers). Owned weapons are grayed and can't be selected. Select exactly N, then Roll.
- Mouse + number keys (1-4 options, 1-9 cards), Enter = Roll, Backspace = Back. Esc or E closes (costs nothing).
- Rolling pays, closes the menu and unpauses; the roll plays out in the world.
"""

from __future__ import annotations

import pygame

import balance
from mortui import audio
from mortui.data import texts
from mortui.systems import chest as chest_sys
from mortui.ui import widgets

audio.register("chest_menu_open", "chest_menu_close")

_LAYOUT_KEYS = ("CHEST_PANEL_WIDTH", "CHEST_OPTION_SIZE", "CHEST_OPTION_GAP", "CHEST_CARD_SIZE", "CHEST_CARD_GAP",
                "CHEST_GRID_COLUMNS", "CHEST_CARD_ICON", "MENU_PAD_PX", "BUTTON_SIZE", "FONT_SIZE_MENU_TITLE")


class ChestMenu(widgets.PausingMenu):
    name = "chest"
    open_sound = "chest_menu_open"
    close_sound = "chest_menu_close"

    def __init__(self, app, scene):
        super().__init__(app, scene)
        self.title = texts.CHEST_TITLE
        self.view = "options"                   # "options" | "grid"
        self.option: str | None = None          # the grid's option
        self.selected: list[str] = []
        self.hover: tuple | None = None         # ("option", key) | ("card", key)
        self.option_rects: dict[str, pygame.Rect] = {}
        self.card_rects: dict[str, pygame.Rect] = {}
        self.icons: dict[str, tuple[pygame.Surface, pygame.Surface]] = {}
        for size in (balance.FONT_SIZE_CHEST_PRICE, balance.FONT_SIZE_CHEST_CARD, balance.FONT_SIZE_CHEST_DESC,
                     balance.FONT_SIZE_UI):
            app.assets.font("ui", size)
        self.load()

    # ---- state ---------------------------------------------------------------------------------------
    def world_open(self) -> bool:
        return self.world().chest.menu_open

    def request_close(self, source: str) -> None:
        chest_sys.close_menu(self.world(), source)

    def load(self) -> None:
        """Icons rasterized once (a normal and a grayed copy per weapon), never during play."""
        self.icons = {}
        size = balance.CHEST_CARD_ICON
        for key in chest_sys.pool_all():
            img = self.app.assets.image(f"{key}_icon", size)
            dim = img.copy()
            dim.fill((*balance.COLOR_MENU_DISABLED, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.icons[key] = (img, dim)

    def refresh(self, changed: list[str]) -> None:
        if any(k in changed for k in ("CHEST_CARD_ICON", "WEAPONS", "CHEST_NEVER")):
            self.load()
        if self.is_open() and any(k in changed for k in _LAYOUT_KEYS):
            self._layout()

    def on_open(self) -> None:
        self.view, self.option, self.selected = "options", None, []
        self.hover = None
        self._layout()

    # ---- layout --------------------------------------------------------------------------------------
    def _layout(self) -> None:
        pad = balance.MENU_PAD_PX
        title_h = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        ui_h = self.app.assets.font("ui", balance.FONT_SIZE_UI).get_linesize()
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        pw = balance.CHEST_PANEL_WIDTH
        self.option_rects, self.card_rects, self.buttons = {}, {}, []
        if self.view == "options":
            ow, oh = balance.CHEST_OPTION_SIZE
            gap = balance.CHEST_OPTION_GAP
            pw = max(pw, 2 * ow + gap + 2 * pad)
            ph = pad + title_h + gap + 2 * oh + gap + gap + ui_h + pad
            self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
            top = self.panel_rect.top + pad + title_h + gap
            left = cx - (2 * ow + gap) // 2
            for i, opt in enumerate(chest_sys.OPTIONS):
                r, c = divmod(i, 2)
                self.option_rects[opt] = pygame.Rect(left + c * (ow + gap), top + r * (oh + gap), ow, oh)
            return
        cw, ch = balance.CHEST_CARD_SIZE
        gap = balance.CHEST_CARD_GAP
        cols = balance.CHEST_GRID_COLUMNS
        keys = chest_sys.pool_all()
        rows = max(1, (len(keys) + cols - 1) // cols)
        bw, bh = balance.BUTTON_SIZE
        pw = max(pw, cols * cw + (cols - 1) * gap + 2 * pad)
        ph = pad + title_h + ui_h + gap + rows * ch + (rows - 1) * gap + 2 * gap + bh + pad
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        top = self.panel_rect.top + pad + title_h + ui_h + gap
        left = cx - (cols * cw + (cols - 1) * gap) // 2
        for i, key in enumerate(keys):
            r, c = divmod(i, cols)
            self.card_rects[key] = pygame.Rect(left + c * (cw + gap), top + r * (ch + gap), cw, ch)
        by = self.panel_rect.bottom - pad - bh
        self.buttons = [widgets.Button(pygame.Rect(self.panel_rect.left + pad, by, bw, bh), texts.CHEST_BACK, "back"),
                        widgets.Button(pygame.Rect(self.panel_rect.right - pad - bw, by, bw, bh), "", "roll")]
        self._sync_roll_button()

    def _sync_roll_button(self) -> None:
        if self.view != "grid" or len(self.buttons) < 2:
            return
        w = self.world()
        roll = self.buttons[1]
        price = chest_sys.price(self.option)
        roll.label = f"{texts.CHEST_ROLL}: {texts.price(price)}"
        roll.enabled = (w is not None and len(self.selected) == chest_sys.needs(self.option)
                        and w.wallet.coins + 1e-9 >= price
                        and chest_sys.choice_problem(w.player, self.option, self.selected) is None)

    # ---- input ---------------------------------------------------------------------------------------
    def on_hover(self, mouse) -> None:
        hover = None
        for opt, r in self.option_rects.items():
            if r.collidepoint(mouse) and self._option_enabled(opt):
                hover = ("option", opt)
        for key, r in self.card_rects.items():
            if r.collidepoint(mouse) and self._card_enabled(key):
                hover = ("card", key)
        if hover is not None and hover != self.hover:
            audio.play("ui_hover")
        self.hover = hover
        self._sync_roll_button()

    def _option_enabled(self, opt: str) -> bool:
        w = self.world()
        if w is None:
            return False
        return w.wallet.coins + 1e-9 >= chest_sys.price(opt) and chest_sys.option_problem(w.player, opt) is None

    def _card_enabled(self, key: str) -> bool:
        w = self.world()
        return w is not None and key not in chest_sys.owned(w.player)

    def on_number(self, idx: int) -> None:
        if self.view == "options":
            if idx < len(chest_sys.OPTIONS):
                self._choose(chest_sys.OPTIONS[idx])
        else:
            keys = chest_sys.pool_all()
            if idx < len(keys):
                self._toggle(keys[idx])

    def on_key(self, event) -> None:
        if self.view != "grid":
            return
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.on_button("roll")
        elif event.key == pygame.K_BACKSPACE:
            self.on_button("back")

    def on_click(self, pos) -> bool:
        for opt, r in self.option_rects.items():
            if r.collidepoint(pos):
                self._choose(opt)
                return True
        for key, r in self.card_rects.items():
            if r.collidepoint(pos):
                self._toggle(key)
                return True
        return False

    def _choose(self, opt: str) -> None:
        w = self.world()
        if w is None or not self._option_enabled(opt):
            if w is not None and w.wallet.coins + 1e-9 < chest_sys.price(opt):
                audio.play("refusal")
            return
        audio.play("ui_click")
        if opt == "normal":
            chest_sys.roll(w, w.player, "normal", (), source="menu")
            return
        self.view, self.option, self.selected = "grid", opt, []
        self._layout()

    def _toggle(self, key: str) -> None:
        if not self._card_enabled(key):
            return
        audio.play("ui_click")
        if key in self.selected:
            self.selected.remove(key)
            return
        want = chest_sys.needs(self.option)
        if want == 1:
            self.selected = [key]
        elif len(self.selected) < want:
            self.selected.append(key)
        self._sync_roll_button()

    def on_button(self, action: str) -> None:
        w = self.world()
        if w is None:
            return
        if action == "back":
            self.view, self.option, self.selected = "options", None, []
            self._layout()
        elif action == "roll":
            self._sync_roll_button()
            if len(self.buttons) > 1 and self.buttons[1].enabled:
                chest_sys.roll(w, w.player, self.option, tuple(self.selected), source="menu")

    # ---- drawing -------------------------------------------------------------------------------------
    def draw_body(self, target: pygame.Surface, k: float) -> None:
        w = self.world()
        if self.view == "options":
            self._draw_options(target, w)
            hint = self.app.assets.text("ui", balance.FONT_SIZE_UI, texts.CHEST_CLOSE_HINT, balance.COLOR_MENU_MUTED)
            target.blit(hint, hint.get_rect(midbottom=(self.panel_rect.centerx,
                                                       self.panel_rect.bottom - balance.MENU_PAD_PX // 2)))
        else:
            self._draw_grid(target, w)

    def _draw_options(self, target, w) -> None:
        assets = self.app.assets
        for i, opt in enumerate(chest_sys.OPTIONS):
            r = self.option_rects[opt]
            price = chest_sys.price(opt)
            afford = w.wallet.coins + 1e-9 >= price
            enabled = afford and chest_sys.option_problem(w.player, opt) is None
            hovered = self.hover == ("option", opt)
            pygame.draw.rect(target, balance.COLOR_BUTTON_HOVER if hovered else
                             (balance.COLOR_BUTTON if enabled else balance.COLOR_MENU_BG), r)
            border = (balance.COLOR_MENU_GLOW if hovered else
                      (balance.COLOR_BUTTON_BORDER if enabled else balance.COLOR_MENU_DISABLED))
            pygame.draw.rect(target, border, r, balance.MENU_BORDER_PX if hovered else 1)
            txt = balance.COLOR_BUTTON_TEXT if enabled else balance.COLOR_MENU_DISABLED
            key = assets.text("ui", balance.FONT_SIZE_DEV, str(i + 1),
                              balance.COLOR_MENU_BORDER if enabled else balance.COLOR_MENU_DISABLED)
            target.blit(key, key.get_rect(topleft=(r.left + 10, r.top + 8)))
            label = assets.text("ui", balance.FONT_SIZE_MENU_BUTTON, texts.CHEST_OPTIONS[opt], txt)
            target.blit(label, label.get_rect(topleft=(r.left + 28, r.top + 6)))
            hint_text = texts.fill(texts.CHEST_OPTION_HINTS[opt], {"n": chest_sys.needs(opt)})
            hint = assets.text("ui", balance.FONT_SIZE_CHEST_DESC, hint_text,
                               balance.COLOR_MENU_MUTED if enabled else balance.COLOR_MENU_DISABLED)
            target.blit(hint, hint.get_rect(bottomleft=(r.left + 28, r.bottom - 8)))
            pc = balance.COLOR_COINS if afford else balance.COLOR_PROMPT_REFUSAL
            ptxt = assets.text("ui", balance.FONT_SIZE_CHEST_PRICE, texts.price(price), pc)
            target.blit(ptxt, ptxt.get_rect(midright=(r.right - 14, r.centery)))

    def _draw_grid(self, target, w) -> None:
        assets = self.app.assets
        pad = balance.MENU_PAD_PX
        title_h = assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        want = chest_sys.needs(self.option)
        sub = texts.fill(texts.CHEST_GRID_TITLES[self.option], {"n": want})
        count = texts.fill(texts.CHEST_SELECTED, {"k": len(self.selected), "n": want})
        s = assets.text("ui", balance.FONT_SIZE_UI, f"{texts.CHEST_OPTIONS[self.option]} – {sub}   ({count})",
                        balance.COLOR_MENU_TEXT)
        target.blit(s, s.get_rect(midtop=(self.panel_rect.centerx, self.panel_rect.top + pad + title_h - 6)))
        have = chest_sys.owned(w.player)
        dfont = assets.font("ui", balance.FONT_SIZE_CHEST_DESC)
        for i, (key, r) in enumerate(self.card_rects.items()):
            own = key in have
            sel = key in self.selected
            hovered = self.hover == ("card", key)
            pygame.draw.rect(target, balance.COLOR_CHEST_CARD if not own else balance.COLOR_MENU_BG, r)
            if sel:
                color = balance.COLOR_CHEST_ELIMINATED if self.option == "eliminate" else balance.COLOR_CHEST_SELECTED
                pygame.draw.rect(target, color, r, balance.MENU_BORDER_PX + 1)
            elif hovered:
                pygame.draw.rect(target, balance.COLOR_MENU_GLOW, r, balance.MENU_BORDER_PX)
            else:
                pygame.draw.rect(target, balance.COLOR_MENU_DISABLED if own else balance.COLOR_HUD_BOX_BORDER, r, 1)
            img, dim = self.icons.get(key, (None, None))
            if img is not None:
                target.blit(dim if own else img, (dim if own else img).get_rect(midtop=(r.centerx, r.top + 8)))
            tc = balance.COLOR_MENU_DISABLED if own else balance.COLOR_BUTTON_TEXT
            n = assets.text("ui", balance.FONT_SIZE_DEV, str(i + 1) if i < 9 else "", tc)
            target.blit(n, (r.left + 6, r.top + 4))
            name = assets.text("ui", balance.FONT_SIZE_CHEST_CARD, texts.WEAPON_NAMES.get(key, key), tc)
            y = r.top + 8 + balance.CHEST_CARD_ICON[1] + 4
            target.blit(name, name.get_rect(midtop=(r.centerx, y)))
            y += name.get_height()
            desc = texts.CHEST_OWNED if own else texts.WEAPON_DESCRIPTIONS.get(key, "")
            for line in widgets.wrap_lines(dfont, desc, r.w - 12):
                t = assets.text("ui", balance.FONT_SIZE_CHEST_DESC, line,
                                balance.COLOR_MENU_DISABLED if own else balance.COLOR_MENU_MUTED)
                target.blit(t, t.get_rect(midtop=(r.centerx, y)))
                y += t.get_height()
            if sel and self.option == "eliminate":       # crossed out: these leave the pool
                pygame.draw.line(target, balance.COLOR_CHEST_ELIMINATED, (r.left + 8, r.top + 8),
                                 (r.right - 8, r.top + 8 + balance.CHEST_CARD_ICON[1]), 3)
                pygame.draw.line(target, balance.COLOR_CHEST_ELIMINATED, (r.right - 8, r.top + 8),
                                 (r.left + 8, r.top + 8 + balance.CHEST_CARD_ICON[1]), 3)

    def show_grid(self, option: str, chosen=()) -> None:
        """Test tool (`chest menu`): the grid of an option with a selection, as if clicked."""
        self.update(0.0)
        self.view, self.option = "grid", option
        self.selected = [k for k in chosen][:chest_sys.needs(option)]
        self._layout()


def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, REST, Arg, CommandError

    def menu(ctx, option, weapons=""):
        scene = ctx.require_match()
        world = scene.world
        if not world.chest.menu_open and not chest_sys.open_menu(world, world.player, source="chest menu"):
            raise CommandError(f"The menu can't open now (chest {world.chest.phase}).")
        if option == "options":
            scene.chest_menu.update(0.0)
            scene.chest_menu.on_button("back")
            return "Chest menu: the 4 options."
        chosen = [w.strip().lower() for w in weapons.replace(",", " ").split()]
        bad = [k for k in chosen if k not in chest_sys.pool_all()]
        if bad:
            raise CommandError(f"Not in the pool: {', '.join(bad)}.")
        scene.chest_menu.show_grid(option, chosen)
        return f"Chest menu: {option} grid, selected {', '.join(scene.chest_menu.selected) or '-'}."

    reg.add("chest menu", menu, args=[Arg("option", CHOICE, choices=["options", "eliminate", "pick", "exact"]),
                                      Arg("weapons", REST, optional=True, default="", help="pre-selected weapons")],
            help="test tool: open the chest menu on a view (pauses), e.g. the Pick grid with a selection",
            example="chest menu pick shotgun,sniper")
