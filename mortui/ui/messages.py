"""Upper-middle message queue (doc 12 C6, doc 12b §6).

Handles:
- Round-start banner ("Round VII", title font, ROUND_BANNER_TIME, fades out; no round-end banner)
- Announcements (title font, ANNOUNCEMENT_TIME, fade out)
- Rumors & first-time hints (message font Special Elite, HINT_TIME, wrapped in a small dark box)

Rules: one message at a time in the upper middle (the next waits in order); announcements go before hints.
Timing uses the game clock (`world.time`), so pausing freezes the current message.
A message with an endless duration (the round-1 power rumor, slice 19) stays until dismissed: a small "E or click"
line shows under it; the match scene dismisses it through systems/clue.py (a "clue" rumor_dismissed event).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import pygame

import balance
from mortui.data import texts
from mortui.ui import widgets


@dataclass
class Message:
    text: str
    kind: str               # "banner" | "announce" | "rumor" | "hint"
    duration: float
    tag: str = ""
    shown_at: float | None = None


class MessageQueue:
    """Pure queue logic (testable without pygame). Announcements / banners / rumors go before hints."""

    def __init__(self):
        self.announcements: deque[Message] = deque()
        self.hints: deque[Message] = deque()
        self.active: Message | None = None

    def push(self, text: str, kind: str = "announce", duration: float | None = None, tag: str = "") -> None:
        if not text:
            return
        if duration is None:
            if kind == "banner":
                duration = balance.ROUND_BANNER_TIME
            elif kind in ("hint", "rumor"):
                duration = balance.HINT_TIME
            else:
                duration = balance.ANNOUNCEMENT_TIME
        msg = Message(text, kind, float(duration), tag)
        if kind == "hint":
            self.hints.append(msg)
        else:
            self.announcements.append(msg)

    def dismiss_hint(self, tag: str) -> None:
        """Dismiss a hint early ("until you do the thing", doc 12 C6)."""
        if self.active is not None and self.active.kind == "hint" and self.active.tag == tag:
            self.active = None
        self.hints = deque(m for m in self.hints if m.tag != tag)

    def dismiss(self, tag: str) -> None:
        """Remove every message with this tag, the one on screen too (a dismissed rumor)."""
        if self.active is not None and self.active.tag == tag:
            self.active = None
        self.hints = deque(m for m in self.hints if m.tag != tag)
        self.announcements = deque(m for m in self.announcements if m.tag != tag)

    def showing(self, tag: str) -> bool:
        return self.active is not None and self.active.tag == tag and self.active.shown_at is not None

    def update(self, now: float) -> Message | None:
        if self.active is not None:
            if self.active.shown_at is None:
                self.active.shown_at = now
            elif now - self.active.shown_at >= self.active.duration:
                self.active = None
        if self.active is None:
            if self.announcements:
                self.active = self.announcements.popleft()
                self.active.shown_at = now
            elif self.hints:
                self.active = self.hints.popleft()
                self.active.shown_at = now
        return self.active

    def alpha(self, now: float) -> float:
        msg = self.active
        if msg is None or msg.shown_at is None:
            return 0.0
        elapsed = max(0.0, now - msg.shown_at)
        left = msg.duration - elapsed
        if left <= 0:
            return 0.0
        fi, fo = balance.MESSAGE_FADE_IN, balance.MESSAGE_FADE_OUT
        a = 1.0
        if fi > 0 and elapsed < fi:
            a = min(a, elapsed / fi)
        if fo > 0 and left < fo:
            a = min(a, left / fo)
        return max(0.0, min(1.0, a))


class Messages:
    """In-match message display subscribed one-way to the EventBus."""

    def __init__(self, app):
        self.app = app
        self.queue = MessageQueue()
        app.assets.font("title", balance.FONT_SIZE_BANNER)
        app.assets.font("title", balance.FONT_SIZE_ANNOUNCE)
        app.assets.font("message", balance.FONT_SIZE_MESSAGE)
        app.assets.font("ui", balance.FONT_SIZE_RUMOR_DISMISS)
        app.events.subscribe(self.on_event, kinds=("round", "announce", "clue"))

    def close(self) -> None:
        self.app.events.unsubscribe(self.on_event)

    def on_event(self, ev) -> None:
        if ev.kind == "clue":
            if ev.data.get("what") == "rumor_dismissed":
                self.queue.dismiss(ev.data.get("tag", ""))
            return
        if ev.kind == "round":
            if ev.data.get("what") == "round_begin":
                r = texts.roman(int(ev.data.get("round", 0)))
                if r:
                    self.queue.push(texts.fill(texts.ANNOUNCEMENTS["round_start"], {"r": r}), kind="banner")
        elif ev.kind == "announce":
            msg_kind = ev.data.get("msg_kind", "announce")
            if msg_kind == "hint" and not getattr(self.app, "hints_on", True):
                return                                   # the Hints setting is off (doc 12 C6, D4)
            key = ev.data.get("key")
            args = ev.data.get("args") or {}
            if key and key in texts.ANNOUNCEMENTS:
                body = texts.fill(texts.ANNOUNCEMENTS[key], args)
            else:
                body = ev.data.get("body") or ev.text
            self.queue.push(body, kind=msg_kind, duration=ev.data.get("duration"), tag=ev.data.get("tag", ""))

    def draw(self, target: pygame.Surface, now: float) -> None:
        msg = self.queue.update(now)
        if msg is None:
            return
        a = self.queue.alpha(now)
        if a <= 0.01:
            return
        sw = target.get_width()
        assets = self.app.assets
        alpha_u8 = round(255 * a)
        if msg.kind in ("banner", "announce"):
            size = balance.FONT_SIZE_BANNER if msg.kind == "banner" else balance.FONT_SIZE_ANNOUNCE
            color = balance.COLOR_BANNER_TEXT if msg.kind == "banner" else balance.COLOR_ANNOUNCE_TEXT
            shadow = assets.text("title", size, msg.text, balance.COLOR_OUTLINE)
            surf = assets.text("title", size, msg.text, color)
            if alpha_u8 < 255:
                shadow = shadow.copy()
                shadow.set_alpha(alpha_u8)
                surf = surf.copy()
                surf.set_alpha(alpha_u8)
            rect = surf.get_rect(center=(sw // 2, balance.MESSAGE_Y))
            target.blit(shadow, rect.move(2, 2))
            target.blit(surf, rect)
            return

        # Rumor or first-time hint (Special Elite message font, wrapped box)
        font = assets.font("message", balance.FONT_SIZE_MESSAGE)
        pad = balance.HINT_PAD_PX
        lines = widgets.wrap_lines(font, msg.text, balance.HINT_MAX_WIDTH - 2 * pad)
        if not lines:
            return
        lh = font.get_linesize()
        w = min(balance.HINT_MAX_WIDTH, max(font.size(line)[0] for line in lines) + 2 * pad)
        h = lh * len(lines) + 2 * pad
        cy = balance.MESSAGE_Y if msg.kind == "rumor" else balance.MESSAGE_Y + balance.HINT_Y_OFFSET
        box = pygame.Rect(0, 0, w, h)
        box.center = (sw // 2, cy)
        endless = msg.duration == float("inf")
        if endless:
            box.h += balance.FONT_SIZE_RUMOR_DISMISS + pad // 2
        widgets.draw_panel(target, box, open_k=a, alpha=balance.HINT_BG_ALPHA, ornaments=False)
        y = box.top + pad
        for line in lines:
            s = assets.text("message", balance.FONT_SIZE_MESSAGE, line, balance.COLOR_HINT_TEXT)
            if alpha_u8 < 255:
                s = s.copy()
                s.set_alpha(alpha_u8)
            target.blit(s, s.get_rect(midtop=(box.centerx, y)))
            y += lh
        if endless:                                  # waits for E / a click (doc 07 §2)
            s = assets.text("ui", balance.FONT_SIZE_RUMOR_DISMISS, texts.RUMOR_DISMISS, balance.COLOR_MENU_MUTED)
            target.blit(s, s.get_rect(midbottom=(box.centerx, box.bottom - pad // 2)))


# ---- commands (test tool) ------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, REST, Arg

    def announce(ctx, text, kind="announce"):
        world = ctx.require_world()
        body = text.strip().strip('"')
        world.emit("announce", body, msg_kind=kind, body=body)
        return f"Queued {kind}: {body}"

    reg.add("announce", announce,
            args=[Arg("text", REST, help="message text to show in the upper-middle message queue")],
            options=[Arg("kind", CHOICE, default="announce", choices=["banner", "announce", "rumor", "hint"],
                         help="message style")],
            help="test tool: push a banner / announcement / rumor / hint into the HUD message queue",
            example='announce kind=hint Hold E to repair.')
