"""Power menu & task screens (doc 07 §5, doc 08 §1, §3, §6, doc 12 C4): centered, the game dimmed and paused
(pause owner "power").

Reads world.power (systems/power.py) and calls its plain functions; never changes state itself.
- Offer: the offered tasks as cards (name + one-line description), click or 1 / 2 / 3 selects, Start pays
  (the price red and Start grayed when you can't afford it). Esc or E closes (costs nothing, the offer stays).
- Instructions: the task's rules with the real numbers, the attempt, Ready (click or Enter; the click on Ready
  is not task input).
- Running: the time bar (task clock), attempt X/3, hearts if the task has them, the task itself. Esc opens the
  pause menu (which freezes the task clock); E does nothing. Every key goes to the task.
- Failed: "Failed – attempt X/3", the solution if the task has one, Try again (attempts left) or Close.
- Practice (`task <name>`): the same screens, a "Done!" view on a win.
Colors are never the only signal: the timing zone is striped, hearts are counted shapes, results are words.
"""

from __future__ import annotations

import pygame

import balance
from mortui import audio
from mortui.data import texts
from mortui.systems import power as power_sys
from mortui.ui import widgets

audio.register("power_menu_open", "power_menu_close")

_LAYOUT_KEYS = ("POWER_PANEL_SIZE", "POWER_CARD_SIZE", "POWER_CARD_GAP", "MENU_PAD_PX", "BUTTON_SIZE",
                "FONT_SIZE_MENU_TITLE", "TASK_TIME_BAR_SIZE", "TIMING_BAR_SIZE", "SIGNAL_ARROW_SIZE",
                "COLOR_SIGNAL_ARROW")
_ENTER = (pygame.K_RETURN, pygame.K_KP_ENTER)
_MINUS = (pygame.K_MINUS, pygame.K_KP_MINUS)
_DIRS = {pygame.K_LEFT: "left", pygame.K_a: "left", pygame.K_UP: "up", pygame.K_w: "up",
         pygame.K_RIGHT: "right", pygame.K_d: "right", pygame.K_DOWN: "down", pygame.K_s: "down"}
_DIR_ANGLE = {"right": 0, "up": 90, "left": 180, "down": 270}     # degrees, counter-clockwise (pygame rotate)


class PowerMenu(widgets.PausingMenu):
    name = "power"
    open_sound = "power_menu_open"
    close_sound = "power_menu_close"

    def __init__(self, app, scene):
        super().__init__(app, scene)
        self.card_rects: dict[str, pygame.Rect] = {}
        self.hover: str | None = None
        self.view: str | None = None             # the phase the layout was made for
        self.caret_t = 0.0
        self.arena_rect: pygame.Rect | None = None   # the Aim Test arena on screen (set while drawing it)
        self.arrows: dict[str, pygame.Surface] = {}  # Signal Conflict: the big arrow per direction
        for size in (balance.FONT_SIZE_SIGNAL_BANNER, balance.FONT_SIZE_SIGNAL_WORD):
            app.assets.font("ui", size)
        for size in (balance.FONT_SIZE_POWER_CARD, balance.FONT_SIZE_POWER_DESC, balance.FONT_SIZE_POWER_TEXT,
                     balance.FONT_SIZE_TASK_BIG, balance.FONT_SIZE_UI, balance.FONT_SIZE_DEV,
                     balance.FONT_SIZE_CHEST_PRICE):
            app.assets.font("ui", size)
        app.assets.font("title", balance.FONT_SIZE_MENU_TITLE)

    # ---- state ---------------------------------------------------------------------------------------
    def ps(self):
        return self.world().power

    def world_open(self) -> bool:
        return self.world().power.menu_open

    def covered(self) -> bool:
        scene = self.scene()
        pm = getattr(scene, "pause_menu", None)
        return pm is not None and pm.is_open()

    def request_close(self, source: str) -> None:
        power_sys.close_menu(self.world(), source)

    def refresh(self, changed: list[str]) -> None:
        if any(k in changed for k in _LAYOUT_KEYS):
            self.arrows = {}
            if self.shown():
                self._layout()

    def on_open(self) -> None:
        self.hover = None
        self._layout()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.caret_t += dt
        if self.shown() and self.view != self.ps().phase:
            self._layout()

    # ---- layout --------------------------------------------------------------------------------------
    def _layout(self) -> None:
        ps = self.ps()
        self.view = ps.phase
        pw, ph = balance.POWER_PANEL_SIZE
        if ps.phase == "offer" and ps.offer:           # more cards than usual (`power offer all`): wider panel
            cw, _ch = balance.POWER_CARD_SIZE
            need = len(ps.offer) * cw + (len(ps.offer) - 1) * balance.POWER_CARD_GAP + 2 * balance.MENU_PAD_PX
            pw = max(pw, min(need, balance.SCREEN_W - 2 * balance.MENU_PAD_PX))
        cx, cy = balance.SCREEN_W // 2, balance.SCREEN_H // 2
        self.panel_rect = pygame.Rect(cx - pw // 2, cy - ph // 2, pw, ph)
        pad = balance.MENU_PAD_PX
        bw, bh = balance.BUTTON_SIZE
        by = self.panel_rect.bottom - pad - bh - self._hint_h()
        self.buttons, self.card_rects = [], {}
        self.title = self._title()
        if ps.phase == "offer":
            offer = ps.offer or ()
            cw, ch = balance.POWER_CARD_SIZE
            gap = balance.POWER_CARD_GAP
            total = len(offer) * cw + max(0, len(offer) - 1) * gap
            left = cx - total // 2
            top = self._body_top() + self._line_h()
            for i, key in enumerate(offer):
                self.card_rects[key] = pygame.Rect(left + i * (cw + gap), top, cw, ch)
            self.buttons = [widgets.Button(pygame.Rect(self.panel_rect.right - pad - bw, by, bw, bh),
                                           texts.POWER_START, "start")]
        elif ps.phase == "instructions":
            self.buttons = [widgets.Button(pygame.Rect(cx - bw // 2, by, bw, bh), texts.POWER_READY, "ready")]
        elif ps.phase == "failed":
            again = ps.practice or (ps.paid and ps.attempts < balance.POWER_ATTEMPTS)
            label, action = (texts.POWER_TRY_AGAIN, "again") if again else (texts.POWER_CLOSE, "close")
            self.buttons = [widgets.Button(pygame.Rect(cx - bw // 2, by, bw, bh), label, action)]
        elif ps.phase == "won":
            self.buttons = [widgets.Button(pygame.Rect(cx - bw - 8, by, bw, bh), texts.POWER_TRY_AGAIN, "again"),
                            widgets.Button(pygame.Rect(cx + 8, by, bw, bh), texts.POWER_CLOSE, "close")]
        self._sync()

    def _title(self) -> str:
        ps = self.ps()
        name = texts.TASK_NAMES.get(ps.task_key or "", ps.task_key or "")
        if ps.phase == "offer":
            return texts.POWER_TITLE
        if ps.phase == "failed":
            if ps.practice:
                return texts.POWER_PRACTICE_FAILED
            return texts.fill(texts.POWER_FAILED, {"n": ps.attempts, "max": balance.POWER_ATTEMPTS})
        if ps.phase == "won":
            return texts.POWER_PRACTICE_WON
        return name

    def _line_h(self) -> int:
        return self.app.assets.font("ui", balance.FONT_SIZE_POWER_TEXT).get_linesize()

    def _hint_h(self) -> int:
        return self.app.assets.font("ui", balance.FONT_SIZE_UI).get_linesize()

    def _body_top(self) -> int:
        title_h = self.app.assets.font("title", balance.FONT_SIZE_MENU_TITLE).get_linesize()
        return self.panel_rect.top + balance.MENU_PAD_PX + title_h + 6

    def _sync(self) -> None:
        ps = self.ps()
        if ps.phase == "offer" and self.buttons:
            start = self.buttons[0]
            start.enabled = ps.selected is not None and self._afford()

    def _afford(self) -> bool:
        return self.world().wallet.coins + 1e-9 >= balance.POWER_PRICE

    # ---- input ---------------------------------------------------------------------------------------
    def handle_event(self, event) -> bool:
        if not self.is_open():
            return False
        if not self.was_open:
            self.update(0.0)
        ps = self.ps()
        if ps.phase != "running":
            if event.type == pygame.KEYDOWN and event.key in _ENTER:
                for btn in self.buttons:
                    if btn.enabled and btn.action in ("start", "ready", "again", "close"):
                        btn.trigger()
                        self.on_button(btn.action)
                        break
                return True
            return super().handle_event(event)
        w = self.world()
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            r = self.arena_rect
            if r is not None and ps.task is not None and ps.task.key == "aim_test":
                x, y = self.app.screen.to_internal(event.pos)
                power_sys.click(w, x - r.left, y - r.top)
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                scene = self.scene()
                if scene is not None:
                    scene.pause_menu.show()          # the pause menu freezes the task clock (doc 07 §5)
                return True
            if event.key in _DIRS and ps.task is not None and ps.task.key == "signal_conflict":
                power_sys.press_dir(w, _DIRS[event.key])
            elif event.key == pygame.K_SPACE:
                power_sys.press(w)
            elif event.key in _ENTER:
                power_sys.submit(w)
            elif event.key == pygame.K_BACKSPACE:
                power_sys.backspace(w)
            elif event.key in _MINUS:
                power_sys.type_char(w, "-")
            elif event.unicode and event.unicode.isdigit():
                power_sys.type_char(w, event.unicode)
            self.caret_t = 0.0
        elif event.type == pygame.KEYUP and event.key == pygame.K_SPACE:
            power_sys.release(w)
        return True

    def on_hover(self, mouse) -> None:
        hover = None
        for key, r in self.card_rects.items():
            if r.collidepoint(mouse):
                hover = key
        if hover is not None and hover != self.hover:
            audio.play("ui_hover")
        self.hover = hover
        self._sync()

    def on_number(self, idx: int) -> None:
        ps = self.ps()
        if ps.phase == "offer" and ps.offer and idx < len(ps.offer):
            self._select(ps.offer[idx])

    def on_click(self, pos) -> bool:
        for key, r in self.card_rects.items():
            if r.collidepoint(pos):
                self._select(key)
                return True
        return False

    def _select(self, key: str) -> None:
        if power_sys.select(self.world(), key):
            audio.play("ui_click")
        self._sync()

    def on_button(self, action: str) -> None:
        w = self.world()
        if action == "start":
            if not self._afford():
                audio.play("refusal")
            power_sys.start(w, w.player, source="menu")
        elif action == "ready":
            power_sys.ready(w, "menu")
        elif action == "again":
            power_sys.try_again(w, "menu")
        elif action == "close":
            power_sys.close_menu(w, "Close")
        if self.shown():
            self._layout()

    # ---- drawing -------------------------------------------------------------------------------------
    def draw_body(self, target: pygame.Surface, k: float) -> None:
        ps = self.ps()
        if self.view != ps.phase:
            self._layout()
        getattr(self, f"_draw_{ps.phase}")(target)
        hint = {"running": texts.POWER_PAUSE_HINT}.get(ps.phase, texts.POWER_CLOSE_HINT)
        h = self.app.assets.text("ui", balance.FONT_SIZE_UI, hint, balance.COLOR_MENU_MUTED)
        target.blit(h, h.get_rect(midbottom=(self.panel_rect.centerx, self.panel_rect.bottom - balance.MENU_PAD_PX // 2)))

    def _text(self, target, text, size, color, **pos) -> pygame.Rect:
        surf = self.app.assets.text("ui", size, text, color)
        r = surf.get_rect(**pos)
        target.blit(surf, r)
        return r

    def _wrapped(self, target, text, size, color, top: int, width: int) -> int:
        font = self.app.assets.font("ui", size)
        for line in widgets.wrap_lines(font, text, width):
            r = self._text(target, line, size, color, midtop=(self.panel_rect.centerx, top))
            top = r.bottom
        return top

    def _status_line(self, target, top: int) -> int:
        """Attempt X/3 (or the practice note) under the title."""
        ps = self.ps()
        if ps.practice:
            line = texts.POWER_PRACTICE_NOTE
        else:
            line = texts.fill(texts.POWER_ATTEMPT, {"n": power_sys.attempt_number(ps), "max": balance.POWER_ATTEMPTS})
        r = self._text(target, line, balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED,
                       midtop=(self.panel_rect.centerx, top))
        return r.bottom

    def _draw_offer(self, target) -> None:
        ps = self.ps()
        top = self._body_top()
        self._text(target, texts.POWER_PICK, balance.FONT_SIZE_UI, balance.COLOR_MENU_TEXT,
                   midtop=(self.panel_rect.centerx, top))
        dfont = self.app.assets.font("ui", balance.FONT_SIZE_POWER_DESC)
        for i, (key, r) in enumerate(self.card_rects.items()):
            sel = ps.selected == key
            pygame.draw.rect(target, balance.COLOR_BUTTON_HOVER if self.hover == key else balance.COLOR_POWER_CARD, r)
            if sel:
                pygame.draw.rect(target, balance.COLOR_POWER_SELECTED, r, balance.MENU_BORDER_PX + 1)
            elif self.hover == key:
                pygame.draw.rect(target, balance.COLOR_MENU_GLOW, r, balance.MENU_BORDER_PX)
            else:
                pygame.draw.rect(target, balance.COLOR_HUD_BOX_BORDER, r, 1)
            self._text(target, str(i + 1), balance.FONT_SIZE_DEV, balance.COLOR_MENU_BORDER, topleft=(r.left + 8, r.top + 6))
            name = self._text(target, texts.TASK_NAMES.get(key, key), balance.FONT_SIZE_POWER_CARD,
                              balance.COLOR_BUTTON_TEXT, midtop=(r.centerx, r.top + 18))
            y = name.bottom + 8
            for line in widgets.wrap_lines(dfont, texts.TASK_DESCRIPTIONS.get(key, ""), r.w - 20):
                y = self._text(target, line, balance.FONT_SIZE_POWER_DESC, balance.COLOR_MENU_MUTED,
                               midtop=(r.centerx, y)).bottom
        start = self.buttons[0] if self.buttons else None
        if start is not None:
            afford = self._afford()
            self._text(target, texts.price(balance.POWER_PRICE), balance.FONT_SIZE_CHEST_PRICE,
                       balance.COLOR_COINS if afford else balance.COLOR_PROMPT_REFUSAL,
                       midright=(start.rect.left - 16, start.rect.centery))

    def _draw_instructions(self, target) -> None:
        ps = self.ps()
        top = self._status_line(target, self._body_top())
        self._wrapped(target, ps.task.instruction(), balance.FONT_SIZE_POWER_TEXT, balance.COLOR_MENU_TEXT,
                      top + 30, self.panel_rect.w - 2 * balance.MENU_PAD_PX - 40)

    def _draw_running(self, target) -> None:
        ps = self.ps()
        task = ps.task
        t = power_sys.task_time(self.world())
        top = self._body_top()
        bw, bh = balance.TASK_TIME_BAR_SIZE
        bar = pygame.Rect(self.panel_rect.centerx - bw // 2, top, bw, bh)
        frac = task.time_left(t) / task.time_limit if task.time_limit > 0 else 0.0
        pygame.draw.rect(target, balance.COLOR_TASK_TIME_BG, bar)
        color = balance.COLOR_TASK_TIME_BAR_LOW if frac <= balance.TASK_TIME_LOW else balance.COLOR_TASK_TIME_BAR
        pygame.draw.rect(target, color, (bar.left, bar.top, round(bar.w * frac), bar.h))
        pygame.draw.rect(target, balance.COLOR_HUD_BOX_BORDER, bar, 1)
        y = self._status_line(target, bar.bottom + 8)
        if task.has_hearts:
            self._draw_hearts(target, task, y + 6)
            y += balance.TASK_HEART_PX + 12
        draw = getattr(self, f"_task_{task.key}", None)
        if draw is not None:
            draw(target, task, t, y + 14)
        if ps.show_answer:
            hint = task.answer_hint()
            if hint:
                self._text(target, texts.fill(texts.POWER_ANSWER, {"a": hint}), balance.FONT_SIZE_DEV,
                           balance.COLOR_DEV_OK, bottomright=(self.panel_rect.right - 12, self.panel_rect.bottom - 8))

    def _draw_failed(self, target) -> None:
        ps = self.ps()
        task = ps.task
        top = self._body_top() + 20
        if task is not None and task.why == "time":
            top = self._text(target, texts.POWER_TIME_UP, balance.FONT_SIZE_POWER_TEXT, balance.COLOR_TASK_BAD,
                             midtop=(self.panel_rect.centerx, top)).bottom + 10
        sol = task.solution() if task is not None else None
        if sol:
            self._text(target, sol, balance.FONT_SIZE_TASK_BIG, balance.COLOR_MENU_TEXT,
                       midtop=(self.panel_rect.centerx, top + 20))

    def _draw_won(self, target) -> None:
        self._text(target, texts.POWER_PRACTICE_NOTE, balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED,
                   midtop=(self.panel_rect.centerx, self._body_top() + 20))

    def _draw_hearts(self, target, task, y: int) -> None:
        s = balance.TASK_HEART_PX
        gap = balance.TASK_HEART_GAP
        n = task.hearts_max
        left = self.panel_rect.centerx - (n * s + (n - 1) * gap) // 2
        for i in range(n):
            _heart(target, left + i * (s + gap), y, s, i < task.hearts)

    # ---- the task screens ----------------------------------------------------------------------------
    def _flash(self, t: float) -> str | None:
        f = self.ps().flash
        if f is None or t - f[1] > balance.TASK_FLASH_TIME:
            return None
        return f[0]

    def _task_quick_math(self, target, task, t: float, top: int) -> None:
        cx = self.panel_rect.centerx
        top = self._text(target, texts.fill(texts.TASK_MATH_PROGRESS, {"n": task.done + 1, "total": task.questions}),
                         balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED, midtop=(cx, top)).bottom + 6
        q = self._text(target, f"{task.q_text} =", balance.FONT_SIZE_TASK_BIG, balance.COLOR_MENU_TEXT,
                       midtop=(cx, top))
        box = pygame.Rect(0, 0, balance.TASK_INPUT_BOX_W, q.h + 10)
        box.midtop = (cx, q.bottom + 10)
        pygame.draw.rect(target, balance.COLOR_TASK_INPUT_BG, box)
        flash = self._flash(t)
        border = {"good": balance.COLOR_TASK_GOOD, "bad": balance.COLOR_TASK_BAD}.get(flash, balance.COLOR_MENU_BORDER)
        pygame.draw.rect(target, border, box, balance.MENU_BORDER_PX)
        if flash:
            _mark(target, box.right + balance.TASK_MARK_PX, box.centery, flash == "good", border)
        caret = "_" if (self.caret_t % balance.TASK_CARET_PERIOD) < balance.TASK_CARET_PERIOD / 2 else " "
        self._text(target, task.buffer + caret, balance.FONT_SIZE_TASK_BIG, balance.COLOR_BUTTON_TEXT,
                   center=box.center)
        self._text(target, texts.TASK_MATH_TYPE_HINT, balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED,
                   midtop=(cx, box.bottom + 10))

    def _task_timing_bar(self, target, task, t: float, top: int) -> None:
        cx = self.panel_rect.centerx
        top = self._text(target, texts.fill(texts.TASK_TIMING_PROGRESS, {"n": task.hits, "total": task.hits_needed}),
                         balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED, midtop=(cx, top)).bottom + 18
        w, h = balance.TIMING_BAR_SIZE
        bar = pygame.Rect(cx - w // 2, top, w, h)
        pygame.draw.rect(target, balance.COLOR_TIMING_BAR, bar)
        zone = pygame.Rect(bar.left + round(task.zone * w), bar.top, max(2, round(task.width * w)), h)
        pygame.draw.rect(target, balance.COLOR_TASK_GOOD, zone)
        clip = target.get_clip()
        target.set_clip(zone.clip(clip) if clip else zone)
        step = round(balance.TIMING_STRIPE_PX)
        for x in range(zone.left - h, zone.right + h, step):          # diagonal stripes: not color alone
            pygame.draw.line(target, balance.COLOR_TIMING_STRIPE, (x, zone.bottom), (x + h, zone.top), 3)
        target.set_clip(clip)
        pygame.draw.rect(target, balance.COLOR_HUD_BOX_BORDER, bar, 1)
        mw, mh = balance.TIMING_MARKER_PX
        mx = bar.left + round(task.marker(t) * w)
        flash = self._flash(t)
        mcolor = {"good": balance.COLOR_TASK_GOOD, "bad": balance.COLOR_TASK_BAD}.get(flash, balance.COLOR_TIMING_MARKER)
        pygame.draw.rect(target, mcolor, (mx - mw // 2, bar.centery - mh // 2, mw, mh))
        if flash:                                    # a drawn check / cross over the marker (not color alone)
            _mark(target, mx, bar.centery - mh // 2 - balance.TASK_MARK_PX, flash == "good", mcolor)
        self._text(target, texts.TASK_TIMING_HINT, balance.FONT_SIZE_POWER_TEXT, balance.COLOR_MENU_MUTED,
                   midtop=(cx, bar.bottom + 28))


    def _task_aim_test(self, target, task, t: float, top: int) -> None:
        cx = self.panel_rect.centerx
        top = self._text(target, texts.fill(texts.TASK_AIM_PROGRESS, {"n": min(task.index + 1, task.total),
                                                                       "total": task.total}),
                         balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED, midtop=(cx, top - 6)).bottom + 4
        w, h = balance.AIM_ARENA_SIZE
        arena = pygame.Rect(cx - w // 2, top, w, h)
        self.arena_rect = arena
        pygame.draw.rect(target, balance.COLOR_AIM_ARENA, arena)
        flash = self._flash(t)
        border = {"good": balance.COLOR_TASK_GOOD, "bad": balance.COLOR_TASK_BAD}.get(flash, balance.COLOR_HUD_BOX_BORDER)
        pygame.draw.rect(target, border, arena, balance.MENU_BORDER_PX if flash else 1)
        r = task.current_radius(t)
        if task.running and r > 0:
            x, y = arena.left + round(task.pos[0]), arena.top + round(task.pos[1])
            rr = max(balance.AIM_TARGET_MIN_DRAW_PX, round(r))
            pygame.draw.circle(target, balance.COLOR_AIM_TARGET, (x, y), rr)       # rings + a dot: a shape,
            if rr > 6:                                                            # not a color alone
                pygame.draw.circle(target, balance.COLOR_AIM_TARGET_RING, (x, y), max(2, rr * 2 // 3), 2)
                pygame.draw.circle(target, balance.COLOR_AIM_TARGET_RING, (x, y), max(1, rr // 4))
        if flash == "good" and task.last_click is not None and task.last_click[3]:
            _t, lx, ly, _hit = task.last_click
            _mark(target, arena.left + round(lx), arena.top + round(ly), True, balance.COLOR_TASK_GOOD)
        elif flash == "bad":                          # a target faded: a cross in the corner (not color alone)
            _mark(target, arena.right - balance.TASK_MARK_PX, arena.top + balance.TASK_MARK_PX, False,
                  balance.COLOR_TASK_BAD)
        self._text(target, texts.TASK_AIM_HINT, balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED,
                   midtop=(cx, arena.bottom + 6))

    def _arrow(self, direction: str) -> pygame.Surface:
        """The big Signal Conflict arrow, drawn once pointing right and rotated per direction (cached)."""
        img = self.arrows.get(direction)
        if img is None:
            if "right" not in self.arrows:
                w, h = balance.SIGNAL_ARROW_SIZE
                base = pygame.Surface((w, h), pygame.SRCALPHA)
                shaft = round(h * 0.35)
                head = round(w * 0.40)
                pts = [(0, h // 2 - shaft), (w - head, h // 2 - shaft), (w - head, 0), (w - 1, h // 2),
                       (w - head, h - 1), (w - head, h // 2 + shaft), (0, h // 2 + shaft)]
                pygame.draw.polygon(base, balance.COLOR_SIGNAL_ARROW, pts)
                pygame.draw.polygon(base, balance.COLOR_OUTLINE, pts, 3)
                self.arrows["right"] = base
            img = pygame.transform.rotate(self.arrows["right"], _DIR_ANGLE[direction])
            self.arrows[direction] = img
        return img

    def _task_signal_conflict(self, target, task, t: float, top: int) -> None:
        cx = self.panel_rect.centerx
        p = task.prompt
        top = self._text(target, texts.fill(texts.TASK_SIGNAL_PROGRESS, {"n": min(task.index + 1, task.total),
                                                                          "total": task.total}),
                         balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED, midtop=(cx, top - 6)).bottom + 4
        bw, bh = balance.SIGNAL_BANNER_SIZE
        banner = pygame.Rect(cx - bw // 2, top, bw, bh)
        color = balance.COLOR_SIGNAL_ARROW_RULE if p["rule"] == "arrow" else balance.COLOR_SIGNAL_WORD_RULE
        grace = task.in_grace(t)
        if grace and int((t - (task.shown_at or 0.0)) * balance.SIGNAL_FLASH_HZ * 2) % 2 == 0:
            color = tuple(min(255, c + 70) for c in color)          # the rule switch flashes
        pygame.draw.rect(target, color, banner, border_radius=6)
        pygame.draw.rect(target, balance.COLOR_MENU_BORDER, banner, 3 if grace else 1, border_radius=6)
        self._text(target, texts.TASK_SIGNAL_RULES[p["rule"]], balance.FONT_SIZE_SIGNAL_BANNER,
                   balance.COLOR_MENU_TEXT, center=banner.center)
        aw, _ah = balance.SIGNAL_ARROW_SIZE
        mid = (cx, banner.bottom + 8 + aw // 2)
        img = self._arrow(p["arrow"])
        target.blit(img, img.get_rect(center=mid))
        word = self.app.assets.text("ui", balance.FONT_SIZE_SIGNAL_WORD, texts.TASK_SIGNAL_WORDS[p["word"]],
                                    balance.COLOR_SIGNAL_WORD)
        target.blit(word, word.get_rect(center=mid))
        flash = self._flash(t)
        if flash and task.last_press is not None:
            mc = balance.COLOR_TASK_GOOD if flash == "good" else balance.COLOR_TASK_BAD
            _mark(target, mid[0] + aw // 2 + balance.TASK_MARK_PX * 2, mid[1], flash == "good", mc)
        self._text(target, texts.TASK_SIGNAL_HINT, balance.FONT_SIZE_UI, balance.COLOR_MENU_MUTED,
                   midbottom=(cx, self.panel_rect.bottom - balance.MENU_PAD_PX - 6))


def _mark(target, x: int, y: int, good: bool, color) -> None:
    """A check (good) or a cross (bad), drawn with lines: the result never shows by color alone."""
    n = balance.TASK_MARK_PX // 2
    if good:
        pygame.draw.lines(target, color, False, [(x - n, y), (x - n // 3, y + n * 2 // 3), (x + n, y - n * 2 // 3)], 3)
    else:
        pygame.draw.line(target, color, (x - n, y - n), (x + n, y + n), 3)
        pygame.draw.line(target, color, (x - n, y + n), (x + n, y - n), 3)


def _heart(target, x: int, y: int, s: int, full: bool) -> None:
    """A heart shape (two circles + a point); a lost one is dark with a crack."""
    r = s // 4
    fill = balance.COLOR_HEART_FULL if full else balance.COLOR_HEART_EMPTY
    pygame.draw.circle(target, fill, (x + r, y + r), r)
    pygame.draw.circle(target, fill, (x + s - r, y + r), r)
    pygame.draw.polygon(target, fill, [(x, y + r), (x + s, y + r), (x + s // 2, y + s)])
    if full:
        pygame.draw.circle(target, balance.COLOR_HEART_HI, (x + r - 1, y + r - 2), max(1, r // 3))
    else:
        pts = [(x + s // 2, y + r // 2), (x + s // 2 - r // 2, y + s // 2), (x + s // 2 + r // 3, y + s * 2 // 3),
               (x + s // 2, y + s - 2)]
        pygame.draw.lines(target, balance.COLOR_HEART_CRACK, False, pts, 2)
