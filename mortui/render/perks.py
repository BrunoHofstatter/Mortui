"""Perk looks (doc 12 B5, B7, C3). Reads the world and "perk" events; never changes anything.

- Perk station: a wooden cabinet with brass corners and a glass dome (SVG perk_station, drawn without the bottle);
  the tonic bottle under the dome is drawn here in its perk's color: dark without power, lit with it plus an
  additive glow after the lighting. The brass plaque on the front carries the perk's badge (SVG perk_<key>, the
  same badge as the HUD icon). A perk that isn't built yet: the cabinet dulled, the bottle dark ("Coming soon").
  The gold interact glow sits on the station E would use.
- Golden Bullets lucky kill: a gold flash + the real bonus rising ("+100", "+40" on a Bat).
- Buying a perk: after the tonic drink (render/rigs.py draws the arm and the bottle) a glow pulse in the perk's
  color spreads out from the player.
Every image is made at load, never during play; lifetimes run on game time.
"""

from __future__ import annotations

from collections import deque

import pygame

import balance
from mortui.data import texts


def _additive_glow(radius_px: float, alpha: int, color) -> pygame.Surface:
    gr = max(2, round(radius_px))
    glow = pygame.Surface((gr * 2, gr * 2))
    glow.fill((0, 0, 0))
    for i in range(gr, 0, -1):
        k = alpha / 255 * (1 - i / gr) ** 0.8
        pygame.draw.circle(glow, tuple(round(c * k) for c in color), (gr, gr), i)
    return glow.convert()


def bottle_surface(size: tuple[int, int], color, lit: bool) -> pygame.Surface:
    """The tonic bottle (pygame.draw shapes): round body, neck, cork; liquid in the perk's color."""
    w, h = max(4, size[0]), max(6, size[1])
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    k = 1.0 if lit else balance.PERK_BOTTLE_DARK
    liquid = tuple(round(c * k) for c in color)
    glass = (210, 225, 230, 110) if lit else (90, 96, 100, 110)
    neck_w = max(2, w // 3)
    neck_h = max(2, h // 4)
    body = pygame.Rect(0, neck_h, w, h - neck_h)
    pygame.draw.ellipse(surf, glass, body)
    inner = body.inflate(-max(2, w // 5), -max(2, h // 7))
    inner.top += max(1, inner.h // 5)
    inner.h -= max(1, inner.h // 5)
    pygame.draw.ellipse(surf, (*liquid, 255), inner)
    pygame.draw.rect(surf, glass, (w // 2 - neck_w // 2, 1, neck_w, neck_h + 1))
    pygame.draw.rect(surf, (0x8A, 0x5A, 0x2C, 255), (w // 2 - neck_w // 2, 0, neck_w, max(2, neck_h // 2)))
    pygame.draw.ellipse(surf, (*balance.COLOR_OUTLINE, 255), body, 1)
    if lit:
        pygame.draw.ellipse(surf, (255, 255, 255, 150), (inner.left + 1, inner.top + 1, max(1, inner.w // 3),
                                                         max(1, inner.h // 3)))
    return surf.convert_alpha()


class PerkLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "PERK_COLORS", "PERK_STATION_SIZE", "PERK_BOTTLE_SIZE", "PERK_PLAQUE_SIZE",
             "PERK_BOTTLE_DARK", "PERK_GLOW_RADIUS", "PERK_GLOW_ALPHA", "PERK_COMING_SOON_TINT", "GOLDEN_FLASH_RADIUS",
             "COLOR_GOLDEN_FLASH", "FONT_SIZE_GOLDEN_POPUP", "TONIC_PULSE_RADIUS", "COLOR_OUTLINE")

    FLASH_STEPS = 6

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.flashes: deque = deque(maxlen=32)      # (time, x, y, bonus): Golden Bullets lucky kills
        self.pulses: deque = deque(maxlen=8)        # (time, key): tonic drink started (pulse after the drink)
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        size = max(1, round(balance.PERK_STATION_SIZE * px))
        cabinet = self.assets.image("perk_station", (size, size))
        soon = cabinet.copy()
        soon.fill((*balance.PERK_COMING_SOON_TINT, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.cabinet = {"built": cabinet, "soon": soon}
        bw, bh = balance.PERK_BOTTLE_SIZE
        bsize = (max(4, round(bw * px)), max(6, round(bh * px)))
        plaque = max(4, round(balance.PERK_PLAQUE_SIZE * px))
        self.bottles: dict[tuple[str, bool], pygame.Surface] = {}
        self.plaques: dict[str, pygame.Surface] = {}
        self.glows: dict[str, pygame.Surface] = {}
        for key, color in balance.PERK_COLORS.items():
            self.bottles[(key, True)] = bottle_surface(bsize, color, True)
            self.bottles[(key, False)] = bottle_surface(bsize, color, False)
            self.plaques[key] = self.assets.image(f"perk_{key}", (plaque, plaque))
            self.glows[key] = _additive_glow(balance.PERK_GLOW_RADIUS * px, balance.PERK_GLOW_ALPHA, color)
        n = self.FLASH_STEPS                         # the flash shrinks and dims in steps (made now, not in play)
        self.flash = [_additive_glow(balance.GOLDEN_FLASH_RADIUS * px * (0.6 + 0.4 * (i + 1) / n),
                                     round(255 * (i + 1) / n), balance.COLOR_GOLDEN_FLASH) for i in range(n)]
        self.assets.font("ui", balance.FONT_SIZE_GOLDEN_POPUP)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind != "perk":
            return
        if d.get("what") == "golden" and "x" in d:
            self.flashes.append((ev.time, d["x"], d["y"], d.get("bonus", 0)))
        elif d.get("what") == "gain" and d.get("perk") in balance.PERK_COLORS:
            self.pulses.append((ev.time, d["perk"]))

    def clear(self) -> None:
        self.flashes.clear()
        self.pulses.clear()

    # ---- stations (before the lighting: they sit in their room's light) ---------------------------------
    def draw_stations(self, target: pygame.Surface, cam) -> None:
        from mortui.systems import perks
        world = self.world
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        lit = world.power.on
        blits = []
        for sid, obj in world.perk_stations.items():
            x, y, w, h = obj.rect
            if not pygame.Rect(x * px, y * px, w * px, h * px).colliderect(view):
                continue
            key = obj.props.get("perk", "")
            is_built = perks.built(key)
            cx, cy = obj.center
            c = (round(cx * px) - view.x, round(cy * px) - view.y)
            img = self.cabinet["built" if is_built else "soon"]
            blits.append((img, img.get_rect(center=c).topleft))
            bottle = self.bottles.get((key, lit and is_built))
            if bottle is not None:
                ox, oy = balance.PERK_BOTTLE_OFFSET
                blits.append((bottle, bottle.get_rect(center=(c[0] + round(ox * px), c[1] + round(oy * px))).topleft))
            plaque = self.plaques.get(key)
            if plaque is not None:
                ox, oy = balance.PERK_PLAQUE_OFFSET
                blits.append((plaque, plaque.get_rect(center=(c[0] + round(ox * px), c[1] + round(oy * px))).topleft))
        if blits:
            target.fblits(blits)

    def draw_bright(self, target: pygame.Surface, cam) -> None:
        """After the lighting: the lit bottles glow in their perk's color (power on, built perks)."""
        from mortui.systems import perks
        world = self.world
        if not world.power.on:
            return
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = world.visibility
        ox, oy = balance.PERK_BOTTLE_OFFSET
        for obj in world.perk_stations.values():
            key = obj.props.get("perk", "")
            if not perks.built(key):
                continue
            cx, cy = obj.center
            bx, by = cx + ox, cy + oy
            sx, sy = bx * px - cam.x, by * px - cam.y
            g = self.glows.get(key)
            if g is None or not (-g.get_width() < sx < w + g.get_width() and -g.get_height() < sy < h + g.get_height()):
                continue
            if not vis.shows(cx, cy):
                continue
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)

    # ---- effects (after the player) -------------------------------------------------------------------
    def draw_fx(self, target: pygame.Surface, cam, now: float) -> None:
        px = balance.TILE_PX
        while self.flashes and now - self.flashes[0][0] > max(balance.GOLDEN_FLASH_TIME, balance.GOLDEN_POPUP_TIME):
            self.flashes.popleft()
        for t, x, y, bonus in self.flashes:
            age = now - t
            if age < 0:
                continue
            sx, sy = x * px - cam.x, y * px - cam.y
            if age < balance.GOLDEN_FLASH_TIME:
                k = 1.0 - age / balance.GOLDEN_FLASH_TIME
                g = self.flash[min(self.FLASH_STEPS - 1, int(k * self.FLASH_STEPS))]
                target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)
            if age < balance.GOLDEN_POPUP_TIME:
                f = age / balance.GOLDEN_POPUP_TIME
                text = texts.GOLDEN_POPUP.format(n=texts.price(round(bonus)))
                surf = self.assets.text("ui", balance.FONT_SIZE_GOLDEN_POPUP, text, balance.COLOR_GOLDEN_FLASH)
                shadow = self.assets.text("ui", balance.FONT_SIZE_GOLDEN_POPUP, text, balance.COLOR_OUTLINE)
                a = round(255 * min(1.0, 2.0 * (1.0 - f)))
                rise = balance.GOLDEN_POPUP_RISE * px * f
                pos = (round(sx) - surf.get_width() // 2, round(sy - px - rise) - surf.get_height() // 2)
                for img, dx in ((shadow, 1), (surf, 0)):
                    img.set_alpha(a)
                    target.blit(img, (pos[0] + dx, pos[1] + dx))
                    img.set_alpha(255)
        p = self.world.player
        total = balance.TONIC_DRINK_TIME + balance.TONIC_PULSE_TIME
        while self.pulses and now - self.pulses[0][0] > total:
            self.pulses.popleft()
        if p is None:
            return
        for t, key in self.pulses:
            age = now - t - balance.TONIC_DRINK_TIME
            if not 0 <= age < balance.TONIC_PULSE_TIME:
                continue
            f = age / balance.TONIC_PULSE_TIME
            color = balance.PERK_COLORS[key]
            r = max(2, round(balance.TONIC_PULSE_RADIUS * px * f))
            k = 1.0 - f
            c = (round(p.x * px - cam.x), round(p.y * px - cam.y))
            pygame.draw.circle(target, tuple(round(v * (0.6 + 0.4 * k)) for v in color), c, r, max(1, round(5 * k)))
            g = self.glows.get(key)
            if g is not None:
                target.blit(g, (c[0] - g.get_width() // 2, c[1] - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)
