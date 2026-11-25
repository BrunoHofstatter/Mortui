"""The dev console (doc 13 §3). Test mode only.

- Opens with `~` (the key under Esc, read by SCANCODE so the keyboard layout doesn't matter) or F1.
  Closes with the same keys, Esc, or a click below it. The input that closes it is eaten (core/input.py).
- Covers the top half of the screen; takes ALL input while open (it's a modal input layer).
- Pauses the game while open (pause owner `console`), unless `console_freeze off`.
- Only registered commands run (no free Python). Tab completes, Up / Down browse the history, which is kept
  between launches in dev/console_history.txt. Page Up / Down and the mouse wheel scroll the output.
"""

from __future__ import annotations

import time

import pygame

import balance
from mortui.core import paths
from mortui.core.commands import ONOFF, Arg

TOGGLE_SCANCODE = pygame.KSCAN_GRAVE
TOGGLE_KEYS = (pygame.K_F1,)

OUT, ECHO, ERROR, OK = "out", "echo", "error", "ok"


def is_toggle(event) -> bool:
    return event.type == pygame.KEYDOWN and (
        getattr(event, "scancode", None) == TOGGLE_SCANCODE or event.key in TOGGLE_KEYS)


class Console:
    name = "console"
    modal = True
    listens_closed = True

    def __init__(self, app):
        self.app = app
        self.open = False
        self.freeze_game = balance.DEV_CONSOLE_FREEZE
        self.text = ""
        self.cursor = 0
        self.lines: list[tuple[str, str]] = []        # (text, style), already wrapped
        self.scroll = 0                                # lines scrolled up from the bottom
        self.history: list[str] = self._load_history()
        self._hist_pos: int | None = None              # index while browsing with ↑ / ↓
        self._hist_draft = ""
        self._swallow_text = False                     # the TEXTINPUT of the key that opened it
        self._opened_at = 0.0
        app.assets.font("ui", balance.FONT_SIZE_CONSOLE)   # load now, not on the first open

    # ---- open / close ----------------------------------------------------------------------------
    def is_open(self) -> bool:
        return self.open

    def set_open(self, value: bool) -> None:
        if value == self.open:
            return
        self.open = value
        if value:
            self._swallow_text = True
            self._opened_at = time.perf_counter()
            pygame.key.start_text_input()
            pygame.key.set_repeat(*balance.CONSOLE_KEY_REPEAT)
        else:
            pygame.key.stop_text_input()
            pygame.key.set_repeat()
            self._hist_pos = None
        self._apply_pause()

    def _apply_pause(self) -> None:
        self.app.clock.set_paused("console", self.open and self.freeze_game)

    def set_freeze(self, on: bool) -> None:
        self.freeze_game = on
        self._apply_pause()

    # ---- output ----------------------------------------------------------------------------------
    def print(self, text: str, style: str = OUT) -> None:
        font = self.app.assets.font("ui", balance.FONT_SIZE_CONSOLE)
        width = balance.SCREEN_W - 4 * balance.DEV_TEXT_MARGIN
        for raw in str(text).split("\n"):
            for part in _wrap(raw, font, width):
                self.lines.append((part, style))
        extra = len(self.lines) - balance.DEV_CONSOLE_LINES_MAX
        if extra > 0:
            del self.lines[:extra]
        self.scroll = 0

    def clear(self) -> None:
        self.lines.clear()
        self.scroll = 0

    # ---- input -----------------------------------------------------------------------------------
    def handle_event(self, event) -> bool:
        if not self.open:
            if is_toggle(event):
                self.set_open(True)
                return True
            return False

        t = event.type
        if t == pygame.KEYDOWN:
            if is_toggle(event) or event.key == pygame.K_ESCAPE:
                self.set_open(False)
                return True
            self._swallow_text = False
            self._key(event)
        elif t == pygame.TEXTINPUT:
            if self._swallow_text:
                self._swallow_text = False
                if not event.text.isalnum():
                    return True               # the ` / ~ / ^ of the key that opened it
            self._insert(event.text)
        elif t == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if event.pos[1] > self.height():
                self.set_open(False)          # click below the console closes it (and is eaten)
        elif t == pygame.MOUSEWHEEL:
            self._scroll_by(event.y * balance.CONSOLE_SCROLL_LINES)
        return True

    def _key(self, event) -> None:
        k = event.key
        ctrl = bool(event.mod & pygame.KMOD_CTRL)
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.submit()
        elif k == pygame.K_BACKSPACE:
            if ctrl:
                start = _word_start(self.text, self.cursor)
                self.text = self.text[:start] + self.text[self.cursor:]
                self.cursor = start
            elif self.cursor > 0:
                self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
                self.cursor -= 1
        elif k == pygame.K_DELETE:
            self.text = self.text[:self.cursor] + self.text[self.cursor + 1:]
        elif k == pygame.K_LEFT:
            self.cursor = _word_start(self.text, self.cursor) if ctrl else max(0, self.cursor - 1)
        elif k == pygame.K_RIGHT:
            self.cursor = _word_end(self.text, self.cursor) if ctrl else min(len(self.text), self.cursor + 1)
        elif k == pygame.K_HOME:
            self.cursor = 0
        elif k == pygame.K_END:
            self.cursor = len(self.text)
        elif k == pygame.K_UP:
            self._browse(-1)
        elif k == pygame.K_DOWN:
            self._browse(1)
        elif k == pygame.K_TAB:
            self._complete()
        elif k == pygame.K_PAGEUP:
            self._scroll_by(self._visible_lines() // 2)
        elif k == pygame.K_PAGEDOWN:
            self._scroll_by(-(self._visible_lines() // 2))
        elif ctrl and k == pygame.K_v:
            self._insert(_clipboard())
        elif ctrl and k == pygame.K_l:
            self.clear()
        elif ctrl and k == pygame.K_u:
            self.text, self.cursor = "", 0

    def _insert(self, s: str) -> None:
        s = s.replace("\r", " ").replace("\n", " ")
        if s:
            self.text = self.text[:self.cursor] + s + self.text[self.cursor:]
            self.cursor += len(s)

    def _scroll_by(self, n: int) -> None:
        top = max(0, len(self.lines) - self._visible_lines())
        self.scroll = min(max(self.scroll + n, 0), top)

    def _browse(self, direction: int) -> None:
        if not self.history:
            return
        if self._hist_pos is None:
            if direction > 0:
                return
            self._hist_draft = self.text
            self._hist_pos = len(self.history)
        pos = self._hist_pos + direction
        if pos >= len(self.history):
            self._hist_pos = None
            self.text = self._hist_draft
        else:
            self._hist_pos = max(0, pos)
            self.text = self.history[self._hist_pos]
        self.cursor = len(self.text)

    def _complete(self) -> None:
        before, after = self.text[:self.cursor], self.text[self.cursor:]
        new, options = self.app.commands.complete(before, self.app)
        if options:
            self.print("  ".join(options), OUT)
        self.text = new + after
        self.cursor = len(new)

    def submit(self) -> None:
        line = self.text.strip()
        self.text, self.cursor = "", 0
        self._hist_pos = None
        if not line:
            return
        self.print("> " + line, ECHO)
        self._remember(line)
        ok, out = self.app.run_command(line, source="console")
        for text in out:
            self.print(text, OUT if ok else ERROR)

    # ---- history file ----------------------------------------------------------------------------
    def _load_history(self) -> list[str]:
        try:
            with open(paths.CONSOLE_HISTORY_FILE, encoding="utf-8") as f:
                lines = [ln.rstrip("\n") for ln in f if ln.strip()]
        except OSError:
            return []
        return lines[-balance.DEV_CONSOLE_HISTORY_MAX:]

    def _remember(self, line: str) -> None:
        if self.history and self.history[-1] == line:
            return
        self.history.append(line)
        trimmed = len(self.history) > balance.DEV_CONSOLE_HISTORY_MAX
        if trimmed:
            self.history = self.history[-balance.DEV_CONSOLE_HISTORY_MAX:]
        if not paths.ensure_dir(paths.DEV_DIR):
            return
        try:
            if trimmed:
                with open(paths.CONSOLE_HISTORY_FILE, "w", encoding="utf-8") as f:
                    f.write("\n".join(self.history) + "\n")
            else:
                with open(paths.CONSOLE_HISTORY_FILE, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
        except OSError:
            pass

    # ---- drawing ---------------------------------------------------------------------------------
    def height(self) -> int:
        return round(balance.SCREEN_H * balance.CONSOLE_HEIGHT_FRACTION)

    def _line_h(self) -> int:
        return self.app.assets.font("ui", balance.FONT_SIZE_CONSOLE).get_linesize()

    def _visible_lines(self) -> int:
        m = balance.DEV_TEXT_MARGIN
        return max(1, (self.height() - 3 * m) // self._line_h() - 1)

    def draw(self, target: pygame.Surface) -> None:
        if not self.open:
            return
        assets = self.app.assets
        size = balance.FONT_SIZE_CONSOLE
        font = assets.font("ui", size)
        m = balance.DEV_TEXT_MARGIN
        w, h = target.get_width(), self.height()
        lh = self._line_h()

        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        bg.fill((*balance.COLOR_CONSOLE_BG, balance.CONSOLE_ALPHA))
        target.blit(bg, (0, 0))
        pygame.draw.line(target, balance.COLOR_CONSOLE_BORDER, (0, h - 1), (w, h - 1))

        colors = {OUT: balance.COLOR_CONSOLE_TEXT, ECHO: balance.COLOR_CONSOLE_ECHO,
                  ERROR: balance.COLOR_DEV_ERROR, OK: balance.COLOR_DEV_OK}
        n = self._visible_lines()
        end = len(self.lines) - self.scroll
        shown = self.lines[max(0, end - n):end]
        input_y = h - m - lh
        y = input_y - m - lh * len(shown)
        blits = []
        for text, style in shown:
            if text:
                blits.append((assets.text("ui", size, text, colors.get(style, colors[OUT])), (2 * m, y)))
            y += lh
        target.fblits(blits)
        if self.scroll:
            more = assets.text("ui", size, f"{self.scroll} more lines below (Page Down)", balance.COLOR_DEV_TEXT)
            target.blit(more, more.get_rect(topright=(w - 2 * m, input_y - m - lh)))

        prompt = "> "
        line = assets.text("ui", size, prompt + self.text, balance.COLOR_CONSOLE_INPUT)
        target.blit(line, (2 * m, input_y))
        blink = balance.CONSOLE_CURSOR_BLINK
        if int((time.perf_counter() - self._opened_at) / blink) % 2 == 0:
            cx = 2 * m + font.size(prompt + self.text[:self.cursor])[0]
            pygame.draw.line(target, balance.COLOR_CONSOLE_INPUT, (cx, input_y + 2), (cx, input_y + lh - 3))
        hint = "console · game paused" if self.app.clock.owners & {"console"} else "console · game running"
        hint_s = assets.text("ui", balance.FONT_SIZE_DEV, hint, balance.COLOR_DEV_TEXT)
        target.blit(hint_s, hint_s.get_rect(topright=(w - 2 * m, m)))


def _wrap(text: str, font, width: int) -> list[str]:
    if not text or font.size(text)[0] <= width:
        return [text]
    out, cur = [], ""
    for word in text.split(" "):
        trial = f"{cur} {word}" if cur else word
        if font.size(trial)[0] <= width or not cur:
            cur = trial
        else:
            out.append(cur)
            cur = "  " + word
    if cur:
        out.append(cur)
    return out


def _word_start(text: str, i: int) -> int:
    while i > 0 and text[i - 1] == " ":
        i -= 1
    while i > 0 and text[i - 1] != " ":
        i -= 1
    return i


def _word_end(text: str, i: int) -> int:
    n = len(text)
    while i < n and text[i] == " ":
        i += 1
    while i < n and text[i] != " ":
        i += 1
    return i


def _clipboard() -> str:
    try:
        import pygame.scrap as scrap
        if not scrap.get_init():
            scrap.init()
        return scrap.get_text() or ""
    except Exception:  # noqa: BLE001 - no clipboard is fine
        return ""


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def console_freeze(ctx, state=None):
        con = ctx.require_dev().console
        if state is None:
            return f"console_freeze is {'on' if con.freeze_game else 'off'}."
        con.set_freeze(state == "on")
        return ("The console pauses the game while open." if con.freeze_game
                else "The game keeps running while the console is open.")

    def clear(ctx):
        ctx.require_dev().console.clear()

    reg.add("console_freeze", console_freeze, args=[Arg("state", ONOFF, optional=True)],
            help="does the open console pause the game?", example="console_freeze off")
    reg.add("clear", clear, help="clear the console output (Ctrl+L)")
