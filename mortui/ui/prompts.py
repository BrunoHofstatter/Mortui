"""The interaction prompt (doc 12 C1, doc 12b §4, §7): one line bottom-center, UI font, on a soft dark box.

Reads systems/interact.prompt (a texts key, "prompt" or "refusal", and its values: price, armor piece) and
draws the text from mortui/data/texts.py: prompts in the prompt color, refusals in red for REFUSAL_TIME.
Never changes state.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import texts
from mortui.systems import interact


def text_for(key: str, kind: str, args: dict | None = None) -> str:
    table = texts.REFUSALS if kind == "refusal" else texts.PROMPTS
    return texts.fill(table.get(key, key), args or {})


class Prompts:
    def __init__(self, app):
        self.app = app
        self._box: pygame.Surface | None = None
        app.assets.font("ui", balance.FONT_SIZE_PROMPT)      # load now, not on the first frame

    def draw(self, target: pygame.Surface, world) -> None:
        p = world.player
        got = interact.prompt(world, p)
        if got is None:
            return
        key, kind, args = got
        color = balance.COLOR_PROMPT_REFUSAL if kind == "refusal" else balance.COLOR_PROMPT_TEXT
        surf = self.app.assets.text("ui", balance.FONT_SIZE_PROMPT, text_for(key, kind, args), color)
        sw, sh = target.get_size()
        pad = balance.PROMPT_PAD_PX
        rect = surf.get_rect(midbottom=(sw // 2, sh - balance.PROMPT_BOTTOM_PX))
        box = rect.inflate(pad * 2, pad)
        if self._box is None or self._box.get_size() != box.size:
            self._box = pygame.Surface(box.size, pygame.SRCALPHA)
        self._box.fill((*balance.COLOR_PROMPT_BG, balance.PROMPT_BG_ALPHA))
        target.blit(self._box, box)
        target.blit(surf, rect)
