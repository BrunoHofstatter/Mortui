"""Prop drawings (doc 12 A3, B6; slice 11). Built once when the map chunks are baked, never during play.

Every obstacle group (4-connected `O` / `+` tiles, mortui/mapdata.py) becomes ONE surface in world pixels,
blitted into every chunk it overlaps. A group has up to two parts, drawn low part first, then tall part:
    1. a soft drop shadow, offset down-right: big for tall (`O`), small for low (`+`),
    2. a base block on the part's tiles in the furniture color (COLOR_PROP_TALL / COLOR_PROP_LOW),
    3. the kind's art on top, fitted into the part's box (turned 90 degrees if that fits better), clipped to
       the part's tiles; tall art a bit darker, low art a bit lighter,
    4. the room tint over the base and art (doc 12 B6: tints cover floor, walls and props),
    5. an outline on every tile edge of the part: strong for tall, thin for low (also between the parts of a
       mixed group, so the piano body and its keyboard read as two heights).
Art: the tall part (or the only part) uses `prop_<kind>`, the low part of a mixed group `prop_<kind>_low`
(PNG -> SVG). Untagged groups and parts without art stay plain blocks. Since the art is clipped to the tiles
and the outline sits on the tile edges, the drawing never lies about collisions.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.mapdata import PropGroup


def _mix_fill(surf: pygame.Surface, color, t: float) -> None:
    """Mix every pixel's RGB toward `color` by t (alpha untouched)."""
    if t <= 0:
        return
    k = round(255 * (1 - t))
    surf.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
    surf.fill(tuple(round(c * t) for c in color), special_flags=pygame.BLEND_RGB_ADD)


class PropBake:
    """Builds the group surfaces for one map state. `assets` may be None (plain blocks only)."""

    def __init__(self, state, assets=None):
        self.state = state
        self.assets = assets
        self.groups: list[PropGroup] = state.prop_groups
        self.art_used: dict[int, dict[str, str | None]] = {}     # group index -> part -> look key that loaded

    def build(self) -> list[tuple[pygame.Surface, pygame.Rect]]:
        """(surface, world-pixel rect) per group, in group order."""
        return [self._group(g) for g in self.groups]

    # ---- one group ----------------------------------------------------------------------------------
    def _group(self, g: PropGroup) -> tuple[pygame.Surface, pygame.Rect]:
        px = balance.TILE_PX
        gx, gy, gw, gh = g.rect
        pad = 2 * balance.PROP_SHADOW_SOFTEN
        off = math.ceil(max(balance.PROP_SHADOW_TALL_OFFSET, balance.PROP_SHADOW_LOW_OFFSET) * px)
        rect = pygame.Rect(gx * px - pad, gy * px - pad, gw * px + 2 * pad + off, gh * px + 2 * pad + off)
        surf = pygame.Surface(rect.size, pygame.SRCALPHA)
        name = self.state.data.room_name(g.room) if g.room else ""
        tint = balance.ROOM_TINTS.get(name)
        strength = balance.ROOM_TINT_STRENGTH_OVERRIDE.get(name, balance.ROOM_TINT_STRENGTH)
        looks = g.looks()
        used = {}
        for part, tiles in (("low", g.low), ("tall", g.tall)):
            if not tiles:
                continue
            tall = part == "tall"
            used[part] = self._part(surf, rect, tiles, tall, looks[part], tint, strength)
        self.art_used[g.index] = used
        return surf, rect

    def _part(self, target, rect, tiles, tall: bool, look, tint, strength) -> str | None:
        px = balance.TILE_PX
        xs = [t[0] for t in tiles]
        ys = [t[1] for t in tiles]
        x0, y0 = min(xs), min(ys)
        w, h = (max(xs) - x0 + 1) * px, (max(ys) - y0 + 1) * px
        inside = set(tiles)
        local = [((tx - x0) * px, (ty - y0) * px) for tx, ty in tiles]
        ox, oy = x0 * px - rect.x, y0 * px - rect.y            # part's top-left inside the group surface

        # 1. shadow
        offset = (balance.PROP_SHADOW_TALL_OFFSET if tall else balance.PROP_SHADOW_LOW_OFFSET) * px
        alpha = balance.PROP_SHADOW_TALL_ALPHA if tall else balance.PROP_SHADOW_LOW_ALPHA
        soften = balance.PROP_SHADOW_SOFTEN
        pad = 2 * soften
        shadow = pygame.Surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
        for lx, ly in local:
            shadow.fill((*balance.COLOR_PROP_SHADOW, alpha), (lx + pad, ly + pad, px, px))
        if soften > 1:
            small = pygame.transform.smoothscale(shadow, (max(1, shadow.get_width() // soften),
                                                          max(1, shadow.get_height() // soften)))
            shadow = pygame.transform.smoothscale(small, shadow.get_size())
        target.blit(shadow, (ox - pad + round(offset), oy - pad + round(offset)))

        # 2. base block
        body = pygame.Surface((w, h), pygame.SRCALPHA)
        base = balance.COLOR_PROP_TALL if tall else balance.COLOR_PROP_LOW
        for lx, ly in local:
            body.fill(base, (lx, ly, px, px))

        # 3. art, clipped to the tiles
        loaded = None
        if look is not None and self.assets is not None:
            art = self._art(look, w, h)
            if art is not None:
                loaded = look
                art = art.copy()
                if tall:
                    k = round(255 * balance.PROP_TALL_SHADE)
                    art.fill((k, k, k), special_flags=pygame.BLEND_RGB_MULT)
                else:
                    _mix_fill(art, (255, 255, 255), balance.PROP_LOW_LIGHTEN)
                body.blit(art, art.get_rect(center=(w // 2, h // 2)))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        for lx, ly in local:
            mask.fill((255, 255, 255, 255), (lx, ly, px, px))
        body.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        # 4. room tint
        if tint:
            _mix_fill(body, tint, strength)

        # 5. outline on the part's tile edges
        lw = balance.PROP_OUTLINE_TALL_PX if tall else balance.PROP_OUTLINE_LOW_PX
        line = balance.COLOR_PROP_OUTLINE_TALL if tall else balance.COLOR_PROP_OUTLINE_LOW
        if lw > 0:
            for (tx, ty), (lx, ly) in zip(tiles, local):
                if (tx, ty - 1) not in inside:
                    body.fill(line, (lx, ly, px, lw))
                if (tx, ty + 1) not in inside:
                    body.fill(line, (lx, ly + px - lw, px, lw))
                if (tx - 1, ty) not in inside:
                    body.fill(line, (lx, ly, lw, px))
                if (tx + 1, ty) not in inside:
                    body.fill(line, (lx + px - lw, ly, lw, px))
        target.blit(body, (ox, oy))
        return loaded

    def _art(self, look: str, w: int, h: int) -> pygame.Surface | None:
        """The art fitted into w x h (minus the inset). SVGs keep their aspect, so if the drawing fills the box
        badly (a long shelf drawn upright in a lying box) it is drawn turned 90 degrees instead."""
        inset = balance.PROP_ART_INSET_PX
        bw, bh = max(1, w - 2 * inset), max(1, h - 2 * inset)
        img = self.assets.art(look, (bw, bh))
        if img is None or bw == bh:
            return img
        fill = img.get_width() * img.get_height() / (bw * bh)
        if fill >= balance.PROP_ART_TURN_FILL:
            return img
        turned = self.assets.art(look, (bh, bw))
        if turned is not None and turned.get_width() * turned.get_height() > img.get_width() * img.get_height():
            return pygame.transform.rotate(turned, -90)
        return img
