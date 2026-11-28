"""Machine looks and the upgrade-related effects (doc 12 B5, B7; doc 05 §2). Reads the world and events; never
changes anything.

- Upgrade Machine: a cast-iron kitchen forge (SVG upgrade_machine) drawn before the lighting (it sits in the Kitchen's
  light). Power on: its 3 burners glow (additive, after the lighting, a slow flicker) and the gauge needle stands up;
  power off: dark burners, the needle down. Buying an upgrade throws sparks from the stove top.
- Specialis Machine (slice 23): a bronze dragon curled around a brass urn (SVG specialis_machine), drawn before the
  lighting. Power on: the dragon's eyes and the urn glow (additive, after the lighting, a slow pulse). Dragon's Wrath:
  a ring of fire bursting out from the player to the full radius (pygame.draw, after the player).
- Rota Fortunae (slice 23): a stone pedestal (SVG rota_fortunae) with the wheel drawn on it by `draw_wheel` at its
  real angle (systems/gamble.wheel_angle), so it spins together with the HUD wheel panel; dark without power.
- Status looks: stunned creatures get stars circling their head; bleeding creatures drip dark drops (no bright red,
  doc 12 B7). The Knife U3 stab: a short white thrust line along the aim.
Every image is made at load, never during play; lifetimes run on game time.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.render.perks import _additive_glow

_GOLDEN = 2.399963


def _mul(color, k) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(c * k))) for c in color)


def _dark(color, dark: bool) -> tuple[int, int, int]:
    if not dark:
        return tuple(color)
    return tuple(round(c * d / 255) for c, d in zip(color, balance.COLOR_WHEEL_DARK))


def wheel_point(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    """A point `deg` degrees clockwise from the top of a circle."""
    a = math.radians(deg)
    return cx + math.sin(a) * r, cy - math.cos(a) * r


def draw_wheel(target: pygame.Surface, center, radius: float, wheel: str, angle: float, dark: bool = False,
               pointer: bool = True) -> None:
    """Rota Fortunae's wheel (doc 12 B5): red / black segments turned `angle` degrees clockwise, a brass rim and
    hub, the pointer at the top. pygame.draw only (cheap: 12 polygons), so any angle is exact."""
    from mortui.systems import gamble
    cx, cy = center
    segs = gamble.segments(wheel)
    n = len(segs)
    step = 360.0 / n
    sides = max(1, balance.GAMBLE_WHEEL_SIDES)
    cols = {"red": _dark(balance.COLOR_WHEEL_RED, dark), "black": _dark(balance.COLOR_WHEEL_BLACK, dark)}
    line = _dark(balance.COLOR_WHEEL_LINE, dark)
    for i, color in enumerate(segs):
        a0 = angle + i * step
        pts = [(cx, cy)] + [wheel_point(cx, cy, radius, a0 + step * j / sides) for j in range(sides + 1)]
        pygame.draw.polygon(target, cols.get(color, cols["black"]), pts)
    if radius >= 18:
        for i in range(n):
            pygame.draw.line(target, line, (cx, cy), wheel_point(cx, cy, radius, angle + i * step), 1)
    rim = max(2, round(radius * 0.09))
    pygame.draw.circle(target, _dark(balance.COLOR_WHEEL_RIM, dark), (round(cx), round(cy)), round(radius), rim)
    pygame.draw.circle(target, _dark(balance.COLOR_WHEEL_HUB, dark), (round(cx), round(cy)),
                       max(2, round(radius * 0.14)))
    if pointer:
        w = max(3.0, radius * 0.16)
        tip = (cx, cy - radius + rim * 1.6)
        pts = [tip, (cx - w, cy - radius - w * 0.9), (cx + w, cy - radius - w * 0.9)]
        pygame.draw.polygon(target, _dark(balance.COLOR_WHEEL_POINTER, dark), pts)
        pygame.draw.polygon(target, _dark(balance.COLOR_WHEEL_LINE, dark), pts, 1)


class MachineLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "UPGRADE_MACHINE_SIZE", "UPGRADE_BURNER_GLOW", "UPGRADE_SPARKS",
             "SPECIALIS_MACHINE_SIZE", "SPECIALIS_EYE_GLOW", "SPECIALIS_URN_GLOW", "SPECIALIS_GLOW_PULSE",
             "ROTA_MACHINE_SIZE", "BURN_GLOW_RADIUS", "BURN_GLOW_ALPHA", "COLOR_BURN_MID", "COLOR_BURN_SMOKE")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.particles_enabled = True
        self.sparks: deque = deque(maxlen=8)        # (time, x, y, seed): an upgrade bought
        self.stabs: deque = deque(maxlen=8)         # (time, x, y, angle)
        self.wraths: deque = deque(maxlen=4)        # (time, x, y, radius): Dragon's Wrath fire rings
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        size = max(1, round(balance.UPGRADE_MACHINE_SIZE * px))
        self.machine = self.assets.image("upgrade_machine", (size, size))
        radius, alpha, color = balance.UPGRADE_BURNER_GLOW
        self.burner = _additive_glow(radius * px, alpha, color)
        self.burner_dim = _additive_glow(radius * px, round(alpha * (1 - balance.UPGRADE_BURNER_FLICKER[0] * 2)), color)
        size = max(1, round(balance.SPECIALIS_MACHINE_SIZE * px))
        self.specialis = self.assets.image("specialis_machine", (size, size))
        er, ea, ec = balance.SPECIALIS_EYE_GLOW
        self.eye = _additive_glow(er * px, ea, ec)
        ur, ua, uc = balance.SPECIALIS_URN_GLOW
        amp = balance.SPECIALIS_GLOW_PULSE[0]
        self.urn = [_additive_glow(ur * px, max(0, min(255, round(ua * (1 + amp * k)))), uc) for k in (-1, 0, 1)]
        size = max(1, round(balance.ROTA_MACHINE_SIZE * px))
        self.rota = self.assets.image("rota_fortunae", (size, size))
        self.burn_glow = _additive_glow(balance.BURN_GLOW_RADIUS * px, balance.BURN_GLOW_ALPHA, balance.COLOR_BURN_MID)
        # Pre-rendered soft smoke puffs (4 fade steps) for burning creatures (doc 12 B7: never allocate during play)
        self.burn_smoke = []
        for step in range(4):
            rad = 3 + step
            a = round(140 * (1.0 - step / 4.0))
            s = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*balance.COLOR_BURN_SMOKE, a), (rad + 1, rad + 1), rad)
            self.burn_smoke.append(s.convert_alpha())

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "machine" and d.get("what") == "upgrade" and "x" in d:
            self.sparks.append((ev.time, d["x"], d["y"], d.get("tier", 1) * 7 + len(self.sparks)))
        elif ev.kind == "weapon" and d.get("what") == "stab_hit":
            self.stabs.append((ev.time, d["x"], d["y"], d["angle"]))
        elif ev.kind == "machine" and d.get("what") == "wrath" and "x" in d:
            self.wraths.append((ev.time, d["x"], d["y"], d.get("radius", balance.DRAGONS_WRATH_RADIUS)))

    def clear(self) -> None:
        self.sparks.clear()
        self.stabs.clear()
        self.wraths.clear()

    # ---- the machine (before the lighting) ------------------------------------------------------------
    def draw_machines(self, target: pygame.Surface, cam) -> None:
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        lit = self.world.power.on
        gx, gy, glen = balance.UPGRADE_GAUGE
        for obj in self.world.upgrade_machines.values():
            x, y, w, h = obj.rect
            if not pygame.Rect(x * px, y * px, w * px, h * px).colliderect(view):
                continue
            cx, cy = obj.center
            c = (round(cx * px) - view.x, round(cy * px) - view.y)
            target.blit(self.machine, self.machine.get_rect(center=c))
            ang = math.radians(balance.UPGRADE_GAUGE_ANGLES[1 if lit else 0])
            g0 = (c[0] + round(gx * px), c[1] + round(gy * px))
            g1 = (g0[0] + round(math.cos(ang) * glen * px), g0[1] + round(math.sin(ang) * glen * px))
            pygame.draw.line(target, balance.COLOR_UPGRADE_GAUGE, g0, g1, 2)
        for obj in self.world.specialis_machines.values():
            c = self._on_screen(obj, view, px)
            if c is not None:
                target.blit(self.specialis, self.specialis.get_rect(center=c))
        if self.world.rota_machines:
            from mortui.systems import gamble
            gs = self.world.gamble
            angle = gamble.wheel_angle(self.world)
            for obj in self.world.rota_machines.values():
                c = self._on_screen(obj, view, px)
                if c is not None:
                    target.blit(self.rota, self.rota.get_rect(center=c))
                    draw_wheel(target, c, balance.ROTA_WHEEL_RADIUS * px, gs.shown_wheel, angle, dark=not lit)

    @staticmethod
    def _on_screen(obj, view: pygame.Rect, px: int):
        x, y, w, h = obj.rect
        if not pygame.Rect(x * px, y * px, w * px, h * px).colliderect(view):
            return None
        cx, cy = obj.center
        return round(cx * px) - view.x, round(cy * px) - view.y

    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        """After the lighting: the burners glow with the power on."""
        if not self.world.power.on:
            return
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = self.world.visibility
        amp, speed = balance.UPGRADE_BURNER_FLICKER
        for obj in self.world.upgrade_machines.values():
            cx, cy = obj.center
            if not vis.shows(cx, cy):
                continue
            for i, (bx, by) in enumerate(balance.UPGRADE_BURNERS):
                sx, sy = (cx + bx) * px - cam.x, (cy + by) * px - cam.y
                g = self.burner if math.sin(now * speed + i * 1.7) > -amp * 4 else self.burner_dim
                if -g.get_width() < sx < w + g.get_width() and -g.get_height() < sy < h + g.get_height():
                    target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                                special_flags=pygame.BLEND_RGB_ADD)
        _amp, speed = balance.SPECIALIS_GLOW_PULSE
        for obj in self.world.specialis_machines.values():
            cx, cy = obj.center
            if not vis.shows(cx, cy):
                continue
            wave = math.sin(now * speed)
            urn = self.urn[0 if wave < -0.33 else 2 if wave > 0.33 else 1]
            for g, (dx, dy) in [(urn, (0.0, 0.0))] + [(self.eye, e) for e in balance.SPECIALIS_EYES]:
                sx, sy = (cx + dx) * px - cam.x, (cy + dy) * px - cam.y
                if -g.get_width() < sx < w + g.get_width() and -g.get_height() < sy < h + g.get_height():
                    target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                                special_flags=pygame.BLEND_RGB_ADD)

    # ---- effects (after the player) -------------------------------------------------------------------
    def draw_fx(self, target: pygame.Surface, cam, now: float) -> None:
        px = balance.TILE_PX
        self._draw_sparks(target, cam, now, px)
        self._draw_stabs(target, cam, now, px)
        self._draw_wraths(target, cam, now, px)
        self._draw_statuses(target, cam, now, px)

    def _draw_sparks(self, target, cam, now: float, px: int) -> None:
        life = balance.UPGRADE_SPARK_TIME
        while self.sparks and now - self.sparks[0][0] > life:
            self.sparks.popleft()
        n = balance.UPGRADE_SPARKS
        for t, x, y, seed in self.sparks:
            f = (now - t) / life
            if f < 0:
                continue
            for i in range(n):
                a = (i * _GOLDEN + seed) % (2 * math.pi)
                sp = balance.UPGRADE_SPARK_SPEED * (0.5 + 0.5 * ((i * 0.618 + seed) % 1.0))
                d = sp * life * f
                sx = (x + math.cos(a) * d) * px - cam.x
                sy = (y - 0.7 + math.sin(a) * d + 1.5 * f * f) * px - cam.y      # they fall a little
                k = 1.0 - f
                col = tuple(round(c * (0.5 + 0.5 * k)) for c in balance.COLOR_UPGRADE_SPARK)
                tail = 0.25 * px * k
                pygame.draw.line(target, col, (sx, sy), (sx - math.cos(a) * tail, sy - math.sin(a) * tail), 2)

    def _draw_wraths(self, target, cam, now: float, px: int) -> None:
        """Dragon's Wrath (doc 12 B7): a ring of fire bursting out to the full radius, then burning out."""
        grow, fade = balance.WRATH_RING_TIME, balance.WRATH_RING_FADE
        while self.wraths and now - self.wraths[0][0] > grow + fade:
            self.wraths.popleft()
        n = max(3, balance.WRATH_FLAMES)
        for t, x, y, radius in self.wraths:
            age = now - t
            if age < 0:
                continue
            f = min(1.0, age / grow) if grow > 0 else 1.0
            if age <= grow:
                k = 1.0
            else:
                k = max(0.0, 1.0 - (age - grow) / fade) if fade > 0 else 0.0
            r = radius * (1.0 - (1.0 - f) ** 2) * px
            if r < 2 or k <= 0:
                continue
            cx, cy = x * px - cam.x, y * px - cam.y
            width = max(2, round(balance.WRATH_RING_WIDTH * px * (0.4 + 0.6 * k)))
            pygame.draw.circle(target, _mul(balance.COLOR_WRATH_OUTER, k), (round(cx), round(cy)), round(r), width)
            pygame.draw.circle(target, _mul(balance.COLOR_WRATH_INNER, k), (round(cx), round(cy)),
                               round(max(1, r - width * 0.3)), max(1, width // 2))
            pygame.draw.circle(target, _mul(balance.COLOR_WRATH_CORE, k), (round(cx), round(cy)),
                               round(max(1, r - width * 0.45)), max(1, width // 5))
            tongue = balance.WRATH_FLAME_LEN * px * k
            half = math.pi / n * 0.8
            base = r + width * 0.3
            for i in range(n):
                a = i * 2 * math.pi / n + t
                wob = 0.55 + 0.45 * math.sin(now * 11.0 + i * _GOLDEN * 3)
                p0 = (cx + math.cos(a - half) * base, cy + math.sin(a - half) * base)
                p1 = (cx + math.cos(a) * (base + tongue * wob), cy + math.sin(a) * (base + tongue * wob))
                p2 = (cx + math.cos(a + half) * base, cy + math.sin(a + half) * base)
                col = balance.COLOR_WRATH_INNER if i % 2 else balance.COLOR_WRATH_OUTER
                pygame.draw.polygon(target, _mul(col, k), (p0, p1, p2))

    def _draw_stabs(self, target, cam, now: float, px: int) -> None:
        life = balance.KNIFE_STAB_FLASH_TIME
        while self.stabs and now - self.stabs[0][0] > life:
            self.stabs.popleft()
        for t, x, y, ang in self.stabs:
            f = (now - t) / life
            if not 0 <= f <= 1:
                continue
            length = balance.KNIFE_STAB_LENGTH * px
            sx, sy = x * px - cam.x, y * px - cam.y
            ex, ey = sx + math.cos(ang) * length, sy + math.sin(ang) * length
            col = tuple(round(c * (1.0 - 0.6 * f)) for c in balance.COLOR_KNIFE_STAB)
            pygame.draw.line(target, col, (sx + math.cos(ang) * length * 0.4, sy + math.sin(ang) * length * 0.4),
                             (ex, ey), max(1, round(4 * (1 - f))))

    def _draw_statuses(self, target, cam, now: float, px: int) -> None:
        from mortui.systems import status
        world = self.world
        w, h = target.get_size()
        vis = world.visibility
        stunned = [c for c in world.creatures if not c.dead and getattr(c, "stun_until", None) is not None
                   and status.stunned(c, now)]
        for c in stunned:
            sx, sy = c.x * px - cam.x, c.y * px - cam.y
            if not (-40 < sx < w + 40 and -40 < sy < h + 40) or not vis.shows(c.x, c.y):
                continue
            r = (c.hitbox + balance.STUN_STAR_RADIUS) * px * 0.6
            for i in range(balance.STUN_STARS):
                a = now * balance.STUN_STAR_SPEED + i * 2 * math.pi / max(1, balance.STUN_STARS)
                p = (round(sx + math.cos(a) * r), round(sy - c.hitbox * px * 0.6 + math.sin(a) * r * 0.45))
                s = balance.STUN_STAR_PX
                pygame.draw.line(target, balance.COLOR_STUN_STAR, (p[0] - s, p[1]), (p[0] + s, p[1]), 2)
                pygame.draw.line(target, balance.COLOR_STUN_STAR, (p[0], p[1] - s), (p[0], p[1] + s), 2)
        if not world.dots:
            return
        every, life = balance.BLEED_DRIP_EVERY, balance.BLEED_DRIP_TIME
        for _cid, d in sorted(world.dots.items()):
            c = d.creature
            if c.dead:
                continue
            sx, sy = c.x * px - cam.x, c.y * px - cam.y
            if not (-40 < sx < w + 40 and -40 < sy < h + 40) or not vis.shows(c.x, c.y):
                continue
            if "burn" in d.runs:
                self._draw_burn_fire(target, c, sx, sy, now, px)
            if "bleed" not in d.runs:
                continue
            for j in range(int(life / every) + 1):
                start = (math.floor(now / every) - j) * every
                f = (now - start) / life
                if not 0 <= f <= 1:
                    continue
                a = (int(start / every) * _GOLDEN + c.id) % (2 * math.pi)
                dx = math.cos(a) * c.hitbox * px * 0.6
                y = sy + math.sin(a) * c.hitbox * px * 0.4 + f * c.hitbox * px * 0.8
                col = tuple(round(v * (1.0 - 0.5 * f)) for v in balance.COLOR_BLEED)
                pygame.draw.circle(target, col, (round(sx + dx), round(y)), max(1, round(3 * (1 - f * 0.5))))

    @staticmethod
    def _flame_poly(bx: float, by: float, w: float, h: float, lean: float) -> list[tuple[float, float]]:
        """Organic teardrop flame silhouette rising from (bx, by) with width `w`, height `h`, tip lean `lean`."""
        return [
            (bx - w * 0.45, by + w * 0.15),
            (bx - w * 0.72, by - h * 0.24),
            (bx - w * 0.34 + lean * 0.45, by - h * 0.64),
            (bx + lean, by - h),
            (bx + w * 0.34 + lean * 0.45, by - h * 0.64),
            (bx + w * 0.72, by - h * 0.24),
            (bx + w * 0.45, by + w * 0.15),
            (bx, by + w * 0.32),
        ]

    def _draw_burn_fire(self, target: pygame.Surface, c, sx: float, sy: float, now: float, px: int) -> None:
        """Burn status (doc 12 B7): soft warm fire glow, multi-layered organic flickering flames, rising smoke wisps & embers."""
        r = max(6.0, c.hitbox * px)
        # Soft flickering warm glow on the burning creature
        g = self.burn_glow
        target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)
        # Rising dark smoke wisps behind/above the flames
        if self.particles_enabled and self.burn_smoke:
            n_smoke = balance.BURN_SMOKE_COUNT
            period = balance.BURN_SMOKE_PERIOD
            rise = balance.BURN_SMOKE_RISE * px
            n_steps = len(self.burn_smoke)
            for i in range(n_smoke):
                f = ((now / period) + i / n_smoke + c.id * 0.19) % 1.0
                ang = i * _GOLDEN + c.id * 1.3
                ox = math.cos(ang) * r * 0.38 + math.sin(now * 3.5 + i * 2.0) * 3.5 * f
                oy = -r * 0.35 - f * rise
                img = self.burn_smoke[min(n_steps - 1, int(f * n_steps))]
                target.blit(img, (round(sx + ox) - img.get_width() // 2, round(sy + oy) - img.get_height() // 2))
        # Multi-layered organic flame tongues arranged around the body (sorted back-to-front by base y)
        count = balance.SLIME_FLAME_COUNT
        spd = balance.SLIME_FLAME_SPEED
        sway_amp = balance.SLIME_FLAME_SWAY
        tongues = []
        for i in range(count):
            ang = i * _GOLDEN + c.id * 0.9
            ring = 0.22 + 0.42 * ((i * 0.618) % 1.0)
            bx = sx + math.cos(ang) * r * ring
            by = sy + math.sin(ang) * r * ring * 0.65 + r * 0.12
            phase = now * spd + i * 2.15 + c.id * 0.7
            scale = 0.72 + 0.34 * ((i * 0.37 + 0.4) % 1.0)
            h = r * (0.85 + sway_amp * math.sin(phase)) * scale
            w = r * (0.34 + 0.08 * math.cos(phase * 0.7)) * scale
            lean = math.sin(phase * 0.8 + i) * w * 0.65
            tongues.append((by, bx, w, h, lean))
        tongues.sort(key=lambda t: t[0])
        for by, bx, w, h, lean in tongues:
            pygame.draw.polygon(target, balance.COLOR_BURN_OUTER, self._flame_poly(bx, by, w, h, lean))
            pygame.draw.polygon(target, balance.COLOR_BURN_MID,
                                self._flame_poly(bx, by - h * 0.04, w * 0.68, h * 0.72, lean * 0.75))
            pygame.draw.polygon(target, balance.COLOR_BURN_CORE,
                                self._flame_poly(bx, by - h * 0.07, w * 0.35, h * 0.42, lean * 0.45))
        # Tiny glowing rising ember sparks
        if self.particles_enabled:
            ne = balance.BURN_EMBER_COUNT
            for i in range(ne):
                f = ((now / (balance.BURN_SMOKE_PERIOD * 0.8)) + i / ne + c.id * 0.31) % 1.0
                ex = sx + math.sin(i * _GOLDEN + c.id) * r * 0.65 + math.sin(now * 9.0 + i * 2.7) * 3.0
                ey = sy - r * 0.2 - f * balance.BURN_SMOKE_RISE * px * 1.15
                col = balance.COLOR_BURN_CORE if f < 0.45 else balance.COLOR_BURN_MID
                pygame.draw.circle(target, col, (round(ex), round(ey)), 2 if f < 0.5 else 1)
