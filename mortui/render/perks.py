"""Perk looks (doc 12 B5, B7, C3). Reads the world and "perk" events; never changes anything.

- Perk station: an ornate wooden apothecary cabinet with brass filigree corners and a glass dome (SVG perk_station,
  drawn without the bottle); the faceted tonic bottle under the dome is drawn here in its perk's color: dark without
  power, glowing with it plus an additive glow after the lighting. The brass plaque on the front carries the perk's
  badge (SVG perk_<key>, the same badge as the HUD icon). A perk that isn't built yet: the cabinet dulled, the bottle
  dark ("Coming soon"). The gold interact glow sits on the station E would use.
- Golden Bullets lucky kill: a gold flash + the real bonus rising ("+100", "+40" on a Bat).
- Buying a perk: after the tonic drink (render/rigs.py draws the arm and the bottle) a glow pulse in the perk's
  color spreads out from the player.
- Energy Shield (slice 35): shimmering cyan bubble around the player, shattering into cyan shards when it absorbs a
  hit, and fading back in with a cyan recharge ring after PLAYER_SHIELD_RECHARGE s.
- Heaven's TP (slice 35): celestial lavender & gold sparkle burst fading out at origin and arriving at Music Room,
  plus a brief golden-lavender halo around the player during the 1 s invulnerability window.
Every image is made at load, never during play; lifetimes run on game time.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.data import texts

_GOLDEN_ANGLE = 2.399963


def _additive_glow(radius_px: float, alpha: int, color) -> pygame.Surface:
    gr = max(2, round(radius_px))
    glow = pygame.Surface((gr * 2, gr * 2))
    glow.fill((0, 0, 0))
    for i in range(gr, 0, -1):
        k = alpha / 255 * (1 - i / gr) ** 0.85
        pygame.draw.circle(glow, tuple(round(c * k) for c in color), (gr, gr), i)
    return glow.convert()


def _shade(color, factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(c * factor))) for c in color)


def _tint(color, mix: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(c + (255 - c) * mix))) for c in color)


def bottle_surface(size: tuple[int, int], color, lit: bool) -> pygame.Surface:
    """Victorian apothecary tonic bottle: rounded glass flask, shaded glowing liquid, bright meniscus, brass collar
    and cork stopper. Scales cleanly from hand-held TONIC_BOTTLE_PX up to station display size."""
    w, h = max(4, size[0]), max(6, size[1])
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    k = 1.0 if lit else balance.PERK_BOTTLE_DARK
    base = _shade(color, k)
    deep = _shade(base, 0.58)
    bright = _tint(base, 0.42 if lit else 0.14)
    meniscus = _tint(base, 0.65 if lit else 0.22)

    cx = w // 2
    neck_w = max(3, round(w * 0.34))
    neck_h = max(2, round(h * 0.25))
    cork_h = max(2, round(neck_h * 0.52))
    body = pygame.Rect(1, neck_h, max(2, w - 2), max(3, h - neck_h - 1))

    # Subtle shadow underneath the flask base
    if w >= 12:
        pygame.draw.ellipse(surf, (12, 8, 10, 120), (body.left + 1, body.bottom - 2, body.w - 2, 3))

    # Outer blown-glass silhouette
    glass_fill = (218, 236, 244, 128) if lit else (92, 100, 108, 115)
    glass_rim = (232, 244, 250, 180) if lit else (120, 128, 134, 130)
    pygame.draw.ellipse(surf, glass_fill, body)

    # Shaded liquid body (deep lower half, vibrant midtone, bright glowing upper meniscus)
    pad_x = max(1, round(w * 0.12))
    pad_y = max(1, round(h * 0.08))
    inner = body.inflate(-pad_x * 2, -pad_y * 2)
    if inner.w >= 2 and inner.h >= 2:
        liq_top = inner.top + max(1, round(inner.h * 0.20))
        liq = pygame.Rect(inner.left, liq_top, inner.w, max(2, inner.bottom - liq_top))
        pygame.draw.ellipse(surf, (*deep, 255), liq)
        mid = liq.inflate(-max(1, liq.w // 8), -max(1, liq.h // 6))
        mid.top = liq.top
        if mid.w >= 2 and mid.h >= 2:
            pygame.draw.ellipse(surf, (*base, 255), mid)
        if lit and liq.w >= 6:
            core = pygame.Rect(liq.centerx - liq.w // 4, liq.top + liq.h // 5, max(2, liq.w // 2), max(2, liq.h // 2))
            pygame.draw.ellipse(surf, (*bright, 220), core)
        # Liquid surface meniscus
        men_h = max(2, round(liq.h * 0.24))
        men = pygame.Rect(liq.left + 1, liq.top, max(2, liq.w - 2), men_h)
        pygame.draw.ellipse(surf, (*meniscus, 235 if lit else 185), men)

    # Glass neck + metallic brass collar + tapered cork stopper
    nx = cx - neck_w // 2
    pygame.draw.rect(surf, glass_fill, (nx, cork_h, neck_w, max(2, neck_h - cork_h + 2)))
    pygame.draw.rect(surf, (*balance.COLOR_OUTLINE, 220), (nx, cork_h, neck_w, max(2, neck_h - cork_h + 1)), 1)
    # Brass apothecary collar at neck base
    collar_w = min(w - 2, neck_w + 4)
    collar_y = neck_h - 1
    pygame.draw.rect(surf, (0xD6, 0xAC, 0x52, 255), (cx - collar_w // 2, collar_y, collar_w, max(2, round(h * 0.08))))
    pygame.draw.rect(surf, (0x54, 0x36, 0x12, 255), (cx - collar_w // 2, collar_y, collar_w, max(2, round(h * 0.08))), 1)
    # Cork stopper
    cork_w = max(2, neck_w - (0 if neck_w <= 4 else 1))
    cork_x = cx - cork_w // 2
    pygame.draw.rect(surf, (0x9C, 0x6B, 0x38, 255), (cork_x, 0, cork_w, cork_h + 1))
    pygame.draw.line(surf, (0xC6, 0x94, 0x5C, 255), (cork_x + 1, 1), (cork_x + max(1, cork_w - 2), 1), 1)
    pygame.draw.rect(surf, (*balance.COLOR_OUTLINE, 240), (cork_x, 0, cork_w, cork_h + 1), 1)

    # Crisp glass outline + left specular highlight + subtle right rim glint
    pygame.draw.ellipse(surf, glass_rim, body.inflate(-1, -1), 1)
    pygame.draw.ellipse(surf, (*balance.COLOR_OUTLINE, 255), body, 1)
    if lit:
        spec_w = max(2, round(body.w * 0.24))
        spec_h = max(3, round(body.h * 0.42))
        pygame.draw.ellipse(surf, (255, 255, 255, 175),
                            (body.left + max(2, body.w // 6), body.top + max(2, body.h // 6), spec_w, spec_h))
        if w >= 14:
            pygame.draw.ellipse(surf, (255, 255, 255, 110),
                                (body.right - max(4, body.w // 4), body.bottom - max(5, body.h // 3),
                                 max(1, body.w // 8), max(2, body.h // 6)))
    return surf.convert_alpha()


def _player_bubble(rad: int, k: float) -> pygame.Surface:
    """One shimmer frame of the player's Energy Shield bubble (pre-rendered at load)."""
    pad = 4
    surf = pygame.Surface(((rad + pad) * 2, (rad + pad) * 2), pygame.SRCALPHA)
    c = (rad + pad, rad + pad)
    col = balance.COLOR_ENERGY_SHIELD
    # Translucent cyan energy field + subtle inner glow band
    pygame.draw.circle(surf, (*col, round(balance.SHIELD_BUBBLE_ALPHA * (0.85 + 0.15 * k))), c, rad)
    inner_r = max(2, rad - max(3, rad // 5))
    pygame.draw.circle(surf, (*_tint(col, 0.35), round(38 * k)), c, inner_r, max(1, rad // 9))
    # Crisp outer rim
    pygame.draw.circle(surf, (*col, round(balance.SHIELD_RIM_ALPHA * k)), c, rad, balance.SHIELD_RIM_PX)
    pygame.draw.circle(surf, (*_tint(col, 0.72), round(185 * k)), c, rad - 1, 1)
    # Specular crescent arcs (top-left bright highlight + bottom-right subtle reflection)
    hi = (min(255, col[0] + 150), 255, 255, round(200 * k))
    hi_rect = (c[0] - rad + 4, c[1] - rad + 4, (rad - 4) * 2, (rad - 4) * 2)
    pygame.draw.arc(surf, hi, hi_rect, 1.85, 2.95, 2)
    lo = (min(255, col[0] + 90), 245, 255, round(115 * k))
    pygame.draw.arc(surf, lo, hi_rect, -1.15, -0.35, 1)
    return surf.convert_alpha()


def _draw_sparkle(target: pygame.Surface, cx: int, cy: int, size: int, color) -> None:
    """Crisp 4-point celestial star sparkle for Heaven's TP."""
    if size <= 1:
        pygame.draw.circle(target, color, (cx, cy), 1)
        return
    pygame.draw.line(target, color, (cx - size, cy), (cx + size, cy), 1)
    pygame.draw.line(target, color, (cx, cy - size), (cx, cy + size), 1)
    if size >= 4:
        d = max(1, size // 2)
        pygame.draw.polygon(target, color, [(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)])


class PerkLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "PERK_COLORS", "PERK_STATION_SIZE", "PERK_BOTTLE_SIZE", "PERK_PLAQUE_SIZE",
             "PERK_BOTTLE_DARK", "PERK_GLOW_RADIUS", "PERK_GLOW_ALPHA", "PERK_COMING_SOON_TINT", "GOLDEN_FLASH_RADIUS",
             "COLOR_GOLDEN_FLASH", "FONT_SIZE_GOLDEN_POPUP", "TONIC_PULSE_RADIUS", "COLOR_OUTLINE",
             "PLAYER_HITBOX_RADIUS", "PLAYER_SHIELD_BUBBLE_SCALE", "COLOR_ENERGY_SHIELD", "SHIELD_BUBBLE_ALPHA",
             "SHIELD_RIM_ALPHA", "SHIELD_RIM_PX", "SHIELD_SHIMMER_LEVELS", "HEAVENS_TP_RADIUS", "COLOR_HEAVENS_TP",
             "COLOR_HEAVENS_TP_CORE")

    FLASH_STEPS = 6

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.particles_enabled = True
        self.flashes: deque = deque(maxlen=32)      # (time, x, y, bonus): Golden Bullets lucky kills
        self.pulses: deque = deque(maxlen=8)        # (time, key): tonic drink started (pulse after the drink)
        self.shield_pops: deque = deque(maxlen=16)  # (time, x, y): player Energy Shield broke
        self.shield_rings: deque = deque(maxlen=8)  # (time,): player Energy Shield recharged
        self.tps: deque = deque(maxlen=8)           # (time, x0, y0, x1, y1): Heaven's TP casts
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
        # Player Energy Shield shimmer frames + additive glows for shield recharge & Heaven's TP
        p_rad = max(6, round(balance.PLAYER_HITBOX_RADIUS * balance.PLAYER_SHIELD_BUBBLE_SCALE * px))
        sn = balance.SHIELD_SHIMMER_LEVELS
        self.player_bubbles = [_player_bubble(p_rad, 0.62 + 0.38 * lv / max(1, sn - 1)) for lv in range(sn)]
        self.shield_glow = _additive_glow(p_rad * 1.25, 110, balance.COLOR_ENERGY_SHIELD)
        self.tp_glow = _additive_glow(balance.HEAVENS_TP_RADIUS * px, 155, balance.COLOR_HEAVENS_TP)
        self.assets.font("ui", balance.FONT_SIZE_GOLDEN_POPUP)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind != "perk":
            return
        what = d.get("what")
        if what == "golden" and "x" in d:
            self.flashes.append((ev.time, d["x"], d["y"], d.get("bonus", 0)))
        elif what == "gain" and d.get("perk") in balance.PERK_COLORS:
            self.pulses.append((ev.time, d["perk"]))
        elif what == "shield_break" and "x" in d:
            self.shield_pops.append((ev.time, d["x"], d["y"]))
        elif what == "shield_ready":
            self.shield_rings.append((ev.time,))
        elif what == "heavens_tp" and "x" in d:
            self.tps.append((ev.time, d.get("from_x", d["x"]), d.get("from_y", d["y"]), d["x"], d["y"]))

    def clear(self) -> None:
        self.flashes.clear()
        self.pulses.clear()
        self.shield_pops.clear()
        self.shield_rings.clear()
        self.tps.clear()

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
        from mortui.systems import perks
        px = balance.TILE_PX
        # 1. Golden Bullets flashes + coin bonus popups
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

        # 2. Player Energy Shield shatter shards & shockwave
        while self.shield_pops and now - self.shield_pops[0][0] > balance.SHIELD_POP_TIME:
            self.shield_pops.popleft()
        for t, x, y in self.shield_pops:
            age = now - t
            if age < 0:
                continue
            f = age / balance.SHIELD_POP_TIME
            cx, cy = round(x * px - cam.x), round(y * px - cam.y)
            base_r = balance.PLAYER_HITBOX_RADIUS * balance.PLAYER_SHIELD_BUBBLE_SCALE * px
            ring_r = max(3, round(base_r * (1.0 + 0.9 * f)))
            k = 1.0 - f
            col = _shade(balance.COLOR_ENERGY_SHIELD, 0.55 + 0.45 * k)
            pygame.draw.circle(target, col, (cx, cy), ring_r, max(1, round(3 * k)))
            if self.particles_enabled:
                dist = base_r + balance.PLAYER_SHIELD_SHARD_SPEED * px * age
                n = balance.PLAYER_SHIELD_SHARDS
                for i in range(n):
                    ang = i * _GOLDEN_ANGLE + 0.4
                    sx = round(cx + math.cos(ang) * dist * (0.75 + 0.35 * ((i % 3) / 2.0)))
                    sy = round(cy + math.sin(ang) * dist * (0.75 + 0.35 * ((i % 3) / 2.0)))
                    ex = round(sx + math.cos(ang) * max(2, round(8 * k)))
                    ey = round(sy + math.sin(ang) * max(2, round(8 * k)))
                    scol = balance.COLOR_HEAVENS_TP_CORE if i % 4 == 0 else col
                    pygame.draw.line(target, scol, (sx, sy), (ex, ey), max(1, round(2.5 * k)))

        # 3. Heaven's TP sparkle bursts (fade-out at origin, fade-in at arrival)
        while self.tps and now - self.tps[0][0] > balance.HEAVENS_TP_FX_TIME:
            self.tps.popleft()
        for t, x0, y0, x1, y1 in self.tps:
            age = now - t
            if age < 0:
                continue
            f = age / balance.HEAVENS_TP_FX_TIME
            k = 1.0 - f
            rad_px = balance.HEAVENS_TP_RADIUS * px
            for is_dest, wx, wy in ((False, x0, y0), (True, x1, y1)):
                cx, cy = round(wx * px - cam.x), round(wy * px - cam.y)
                if is_dest and f < 0.65:
                    g = self.tp_glow
                    target.blit(g, (cx - g.get_width() // 2, cy - g.get_height() // 2),
                                special_flags=pygame.BLEND_RGB_ADD)
                # Halo rings: origin collapses inward, arrival expands outward
                r_frac = (0.25 + 0.95 * f) if is_dest else (0.95 * k + 0.15)
                r_px = max(3, round(rad_px * r_frac))
                ring_col = _shade(balance.COLOR_HEAVENS_TP, 0.45 + 0.55 * k)
                pygame.draw.circle(target, ring_col, (cx, cy), r_px, max(1, round(3.5 * k)))
                if is_dest and k > 0.25:
                    core_r = max(2, round(rad_px * (0.15 + 0.55 * f)))
                    pygame.draw.circle(target, _shade(balance.COLOR_HEAVENS_TP_CORE, k), (cx, cy), core_r, 1)
                if self.particles_enabled:
                    n = balance.HEAVENS_TP_SPARKLES
                    for i in range(n):
                        ang = i * _GOLDEN_ANGLE + (1.2 if is_dest else 0.0) + f * 1.4
                        spread = (0.35 + 0.75 * ((i % 5) / 4.0)) * rad_px
                        dist = spread * (f if is_dest else (1.0 - 0.55 * f))
                        lift = -round((12.0 if is_dest else 18.0) * f * (0.6 + 0.4 * (i % 3)))
                        sx = round(cx + math.cos(ang) * dist)
                        sy = round(cy + math.sin(ang) * dist) + lift
                        scol = balance.COLOR_HEAVENS_TP_CORE if i % 3 == 0 else balance.COLOR_HEAVENS_TP
                        _draw_sparkle(target, sx, sy, max(1, round(5 * k)), _shade(scol, 0.4 + 0.6 * k))

        p = self.world.player
        total = balance.TONIC_DRINK_TIME + balance.TONIC_PULSE_TIME
        while self.pulses and now - self.pulses[0][0] > total:
            self.pulses.popleft()
        while self.shield_rings and now - self.shield_rings[0][0] > balance.PLAYER_SHIELD_RING_TIME:
            self.shield_rings.popleft()
        if p is None:
            return
        pc = (round(p.x * px - cam.x), round(p.y * px - cam.y))

        # 4. Active player Energy Shield bubble (shimmering cyan, fades in smoothly on recharge)
        if not p.dead and perks.shield_up(p, now):
            sn = len(self.player_bubbles)
            phase = 0.5 + 0.5 * math.sin(now * 2.0 * math.pi / balance.SHIELD_SHIMMER_PERIOD)
            img = self.player_bubbles[min(sn - 1, int(phase * sn))]
            fade_age = now - p.shield_recharged_at
            pos = (pc[0] - img.get_width() // 2, pc[1] - img.get_height() // 2)
            if 0.0 <= fade_age < balance.PLAYER_SHIELD_FADE_IN:
                a = max(1, min(255, round(255 * fade_age / balance.PLAYER_SHIELD_FADE_IN)))
                img.set_alpha(a)
                target.blit(img, pos)
                img.set_alpha(255)
            else:
                target.blit(img, pos)

        # 5. Energy Shield recharge pulse ring
        for (t,) in self.shield_rings:
            age = now - t
            if age < 0 or p.dead:
                continue
            f = age / balance.PLAYER_SHIELD_RING_TIME
            k = 1.0 - f
            r_px = max(4, round(balance.PLAYER_HITBOX_RADIUS * balance.PLAYER_SHIELD_BUBBLE_SCALE * px * (0.7 + 1.1 * f)))
            pygame.draw.circle(target, _shade(balance.COLOR_ENERGY_SHIELD, 0.55 + 0.45 * k), pc, r_px, max(1, round(3.5 * k)))
            if f < 0.45:
                g = self.shield_glow
                target.blit(g, (pc[0] - g.get_width() // 2, pc[1] - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)

        # 6. Heaven's TP 1 s arrival invulnerability halo around the player
        if not p.dead and now < p.heavens_invuln_until:
            rem = min(1.0, (p.heavens_invuln_until - now) / max(1e-6, balance.HEAVENS_TP_INVULN))
            pulse = 0.85 + 0.15 * math.sin(now * 16.0)
            hr = max(4, round(balance.PLAYER_HITBOX_RADIUS * 1.55 * px * pulse))
            pygame.draw.circle(target, _shade(balance.COLOR_HEAVENS_TP, 0.5 + 0.5 * rem), pc, hr, 2)
            pygame.draw.circle(target, _shade(balance.COLOR_HEAVENS_TP_CORE, 0.4 + 0.6 * rem), pc, max(2, hr - 3), 1)

        # 7. Tonic drink glow pulse
        for t, key in self.pulses:
            age = now - t - balance.TONIC_DRINK_TIME
            if not 0 <= age < balance.TONIC_PULSE_TIME:
                continue
            f = age / balance.TONIC_PULSE_TIME
            color = balance.PERK_COLORS[key]
            r = max(2, round(balance.TONIC_PULSE_RADIUS * px * f))
            k = 1.0 - f
            pygame.draw.circle(target, tuple(round(v * (0.6 + 0.4 * k)) for v in color), pc, r, max(1, round(5 * k)))
            g = self.glows.get(key)
            if g is not None:
                target.blit(g, (pc[0] - g.get_width() // 2, pc[1] - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)
