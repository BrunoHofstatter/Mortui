"""The clue panel (doc 07 §3, doc 12 C1-C2): right, under the minimap, the minimap's width, taller for long clues;
the same panel stands next to the Tab full map. Reads the world (systems/clue.py); never changes anything.

Layout: a lacquer panel with the header line naming the 3 candidate rooms (UI font, gold), then the note itself: a
yellowed paper block with the clue typed in the message font. Display rules (data/clues.py): `lines` keeps each
acrostic row on its own line (a wrapped row continues indented, so the first letters stay clear); the others wrap.
`clue browse` (test mode) adds an id / style line under the paper.
Layouts are cached per (clue id, width, browse line); text surfaces come from the asset text cache.
"""

from __future__ import annotations

import pygame

import balance
from mortui.data import clues as clue_data
from mortui.data import texts
from mortui.systems import clue as clue_sys
from mortui.ui import widgets

_NAMES = ("FONT_SIZE_CLUE", "FONT_SIZE_CLUE_HEADER", "FONT_SIZE_CLUE_DEV", "CLUE_PANEL_W", "CLUE_PANEL_PAD",
          "CLUE_WRAP_INDENT", "CLUE_FULLMAP_W", "POWER_ROOMS")


def header_text() -> str:
    return texts.fill(texts.CLUE_HEADER, {"rooms": texts.room_list(balance.POWER_ROOMS)})


def body_lines(font, c: dict, width: int) -> list[tuple[str, int]]:
    """(line, indent px) of a clue's text wrapped to `width` px by its display rule."""
    indent = balance.CLUE_WRAP_INDENT
    out: list[tuple[str, int]] = []
    if c["display"] == "lines":
        for row in c["text"].split("\n"):
            parts = widgets.wrap_lines(font, row, width)
            first, rest = parts[:1], " ".join(parts[1:])
            out.extend((p, 0) for p in first)
            if rest:
                out.extend((p, indent) for p in widgets.wrap_lines(font, rest, width - indent))
        return out
    return [(p, 0) for p in widgets.wrap_lines(font, c["text"], width)]


def layout(fonts, c: dict, width: int, browse: str | None = None) -> dict:
    """Everything the panel draws for clue `c` in a panel `width` px wide: header lines, body lines, the browse
    line and the total height. `fonts` = (header UI font, message font, dev UI font). Also used by dev/validate.py
    (every clue must fit, no overflow)."""
    hfont, mfont, dfont = fonts
    pad = balance.CLUE_PANEL_PAD
    inner = width - 2 * pad
    paper_inner = inner - 2 * pad
    header = widgets.wrap_lines(hfont, header_text(), inner)
    body = body_lines(mfont, c, paper_inner)
    widest = max((mfont.size(t)[0] + i for t, i in body), default=0)
    h_head = len(header) * hfont.get_linesize()
    h_body = len(body) * mfont.get_linesize() + 2 * pad
    h_dev = dfont.get_linesize() + 4 if browse else 0
    return {"header": header, "body": body, "browse": browse, "height": pad + h_head + 6 + h_body + h_dev + pad,
            "h_head": h_head, "h_body": h_body, "overflow": widest > paper_inner}


class CluePanel:
    def __init__(self, app):
        self.app = app
        self._cache: dict[tuple, dict] = {}
        self._paper: dict[tuple, pygame.Surface] = {}     # the paper block per size (made once)
        self._fonts()

    def _fonts(self):
        a = self.app.assets
        return (a.font("ui", balance.FONT_SIZE_CLUE_HEADER), a.font("message", balance.FONT_SIZE_CLUE),
                a.font("ui", balance.FONT_SIZE_CLUE_DEV))

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in _NAMES + ("COLOR_CLUE_PAPER", "CLUE_PAPER_ALPHA")):
            self._cache = {}
            self._paper = {}

    def _browse_line(self, world) -> str | None:
        cs = world.clue
        if cs.browse is None:
            return None
        c = clue_data.CLUES[cs.browse % len(clue_data.CLUES)]
        return texts.fill(texts.CLUE_BROWSE, {"id": c["id"], "style": texts.CLUE_STYLE_NAMES.get(c["style"], c["style"]),
                                              "n": cs.browse % len(clue_data.CLUES) + 1, "total": len(clue_data.CLUES)})

    def size(self, world, width: int) -> int:
        c = clue_sys.shown_clue(world)
        return 0 if c is None else self._layout(c, width, self._browse_line(world))["height"]

    def _layout(self, c: dict, width: int, browse: str | None) -> dict:
        key = (c["id"], width, browse)
        got = self._cache.get(key)
        if got is None:
            if len(self._cache) > 64:
                self._cache.clear()
            got = layout(self._fonts(), c, width, browse)
            self._cache[key] = got
        return got

    def draw(self, target: pygame.Surface, world, left: int, top: int, width: int) -> pygame.Rect | None:
        """The panel with its top-left at (left, top). Returns its rect (None: nothing to show)."""
        c = clue_sys.shown_clue(world)
        if c is None:
            return None
        lay = self._layout(c, width, self._browse_line(world))
        a = self.app.assets
        pad = balance.CLUE_PANEL_PAD
        rect = pygame.Rect(left, top, width, lay["height"])
        widgets.draw_panel(target, rect, open_k=1.0, alpha=balance.MINIMAP_ALPHA, ornaments=False)
        y = rect.top + pad
        hl = a.font("ui", balance.FONT_SIZE_CLUE_HEADER).get_linesize()
        for line in lay["header"]:
            target.blit(a.text("ui", balance.FONT_SIZE_CLUE_HEADER, line, balance.COLOR_CLUE_HEADER), (rect.left + pad, y))
            y += hl
        y = rect.top + pad + lay["h_head"] + 6
        paper = pygame.Rect(rect.left + pad, y, width - 2 * pad, lay["h_body"])
        surf = self._paper.get(paper.size)
        if surf is None:
            if len(self._paper) > 16:
                self._paper.clear()
            surf = pygame.Surface(paper.size, pygame.SRCALPHA)
            surf.fill((*balance.COLOR_CLUE_PAPER, balance.CLUE_PAPER_ALPHA))
            self._paper[paper.size] = surf
        target.blit(surf, paper.topleft)
        pygame.draw.rect(target, balance.COLOR_CLUE_INK, paper, 1)
        lh = a.font("message", balance.FONT_SIZE_CLUE).get_linesize()
        ty = paper.top + pad
        for text, indent in lay["body"]:
            s = a.text("message", balance.FONT_SIZE_CLUE, text, balance.COLOR_CLUE_INK)
            target.blit(s, (paper.left + pad + indent, ty))
            ty += lh
        if lay["browse"]:
            s = a.text("ui", balance.FONT_SIZE_CLUE_DEV, lay["browse"], balance.COLOR_MENU_MUTED)
            target.blit(s, (rect.left + pad, paper.bottom + 4))
        return rect
