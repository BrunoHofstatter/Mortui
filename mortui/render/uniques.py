"""Looks of slices 27-28's unique upgrades (doc 12 B7). Reads the world and "weapon" events; never changes anything.

- Rainbow trails: the slow trail is a frost-white shimmer, the speed trail a rainbow shimmer. Two thin edge lines on the
  floor (before the creatures, in the room's light) and twinkling sparkles drifting along the strip after the lighting
  (so they read in dark rooms). A trail shrinks away over its last TRAIL_FADE_TIME.
- Sniper headshot crit: a bigger white-gold spark (additive, in steps made at load) and a small "CRIT" pop-up rising.
- Saber U2 / U3 block & reflect: a crimson-white guard arc in front of the player during the 0.2 s block window, a
  bright parry flash + deflecting sparks when an attack is blocked, and a crimson-white reflect beam back to the sender.
- Laser U3 heat speed: electric-blue speed wisps orbiting the player's feet while moving faster from heat.
Every image is made at load (the pop-up text through the text cache), lifetimes run on game time. Only what stands in a
lit room is drawn (world.visibility.shows).
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.data import texts

_GOLDEN = 2.399963


def _additive_glow(radius_px: float, k: float, color) -> pygame.Surface:
    gr = max(2, round(radius_px))
    glow = pygame.Surface((gr * 2, gr * 2))
    glow.fill((0, 0, 0))
    for i in range(gr, 0, -1):
        f = k * (1 - i / gr) ** 0.9
        pygame.draw.circle(glow, tuple(round(c * f) for c in color), (gr, gr), i)
    return glow.convert()


class UniqueLook:
    NAMES = ("TILE_PX", "CRIT_FLASH_RADIUS", "COLOR_CRIT_FLASH", "FONT_SIZE_CRIT_POPUP",
             "SABER_PARRY_RADIUS", "COLOR_SABER_BLOCK", "PULSE_CHARGE_GLOW_RADIUS", "COLOR_PULSE_CHARGE")
    FLASH_STEPS = 6

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.particles_enabled = True
        self.crits: deque = deque(maxlen=32)          # (time, x, y, r)
        self.parries: deque = deque(maxlen=16)        # (time, x, y, angle)
        self.reflects: deque = deque(maxlen=16)       # (time, x0, y0, x1, y1)
        self.charge_rings: deque = deque(maxlen=8)    # (time, stage): Pulse Cannon stage-up flash rings
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        n = self.FLASH_STEPS
        self.flash = [_additive_glow(balance.CRIT_FLASH_RADIUS * px * (0.5 + 0.5 * (i + 1) / n), (i + 1) / n,
                                     balance.COLOR_CRIT_FLASH) for i in range(n)]
        self.parry_flash = [_additive_glow(balance.SABER_PARRY_RADIUS * px * (0.5 + 0.5 * (i + 1) / n), (i + 1) / n,
                                           balance.COLOR_SABER_BLOCK) for i in range(n)]
        self.pulse_charge_glow = [_additive_glow(balance.PULSE_CHARGE_GLOW_RADIUS * px * (0.45 + 0.55 * (i + 1) / n),
                                                 0.35 + 0.65 * (i + 1) / n, balance.COLOR_PULSE_CHARGE) for i in range(n)]
        self.assets.font("ui", balance.FONT_SIZE_CRIT_POPUP)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind != "weapon":
            return
        what = d.get("what")
        if what == "crit" and "x" in d:
            self.crits.append((ev.time, d["x"], d["y"], d.get("r", 0.8)))
        elif what == "block" and "x" in d:
            self.parries.append((ev.time, d["x"], d["y"], d.get("angle", 0.0)))
        elif what == "reflect" and "x0" in d:
            self.reflects.append((ev.time, d["x0"], d["y0"], d["x1"], d["y1"]))
        elif what == "charge_stage":
            self.charge_rings.append((ev.time, d.get("stage", 1)))

    def clear(self) -> None:
        self.crits.clear()
        self.parries.clear()
        self.reflects.clear()
        self.charge_rings.clear()

    # ---- trails ---------------------------------------------------------------------------------------
    def _trails(self, now: float):
        """(trail, shrink 0..1, ux, uy, nx, ny) for the trails drawn (the newest TRAIL_LOOK_MAX)."""
        out = []
        for t in self.world.trails[-balance.TRAIL_LOOK_MAX:]:
            L = t.length
            if L <= 0:
                continue
            left = t.until - now
            if left <= 0:
                continue
            f = min(1.0, left / balance.TRAIL_FADE_TIME)
            ux, uy = (t.x1 - t.x0) / L, (t.y1 - t.y0) / L
            out.append((t, f, ux, uy, -uy, ux))
        return out

    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        """The strip's two thin edge lines (in the room's light)."""
        if not self.world.trails:
            return
        px = balance.TILE_PX
        for t, f, _ux, _uy, nx, ny in self._trails(now):
            half = balance.RAINBOW_TRAIL_WIDTH / 2 * f
            color = balance.COLOR_TRAIL_SLOW_EDGE if t.kind == "slow" else balance.TRAIL_SPEED_COLORS[
                int(now * balance.TRAIL_SPARKLE_SPEED * 4) % len(balance.TRAIL_SPEED_COLORS)]
            for side in (-1, 1):
                a = cam.world_to_screen((t.x0 + nx * half * side) * px, (t.y0 + ny * half * side) * px)
                b = cam.world_to_screen((t.x1 + nx * half * side) * px, (t.y1 + ny * half * side) * px)
                pygame.draw.aaline(target, color, a, b)

    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        """Sparkles drifting along each trail (after the lighting)."""
        if not self.world.trails:
            return
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = self.world.visibility
        spacing = balance.TRAIL_SPARKLE_SPACING
        colors = balance.TRAIL_SPEED_COLORS
        for t, f, ux, uy, nx, ny in self._trails(now):
            L = t.length
            half = balance.RAINBOW_TRAIL_WIDTH / 2 * f
            n = max(1, int(L / spacing))
            drift = (now - t.born) * balance.TRAIL_SPARKLE_SPEED
            for i in range(n):
                along = ((i + drift) % n) * spacing
                across = math.sin(i * _GOLDEN + now * 3.0) * half * 0.8
                x = t.x0 + ux * along + nx * across
                y = t.y0 + uy * along + ny * across
                sx, sy = cam.world_to_screen(x * px, y * px)
                if not (-8 < sx < w + 8 and -8 < sy < h + 8) or not vis.shows(x, y):
                    continue
                twinkle = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(now * 9.0 + i * 1.7))
                r = max(1, round(balance.TRAIL_SPARKLE_PX * twinkle * f))
                color = balance.COLOR_TRAIL_SLOW if t.kind == "slow" else colors[(i + int(drift * 2)) % len(colors)]
                pygame.draw.circle(target, color, (sx, sy), r)

    # ---- crits, Saber block / reflect, Laser heat-speed wisps ----------------------------------------------
    def draw_fx(self, target: pygame.Surface, cam, now: float) -> None:
        px = balance.TILE_PX
        self._draw_player_uniques(target, cam, now, px)
        self._draw_parries(target, cam, now, px)
        self._draw_reflects(target, cam, now, px)
        life = max(balance.CRIT_FLASH_TIME, balance.CRIT_POPUP_TIME)
        while self.crits and now - self.crits[0][0] > life:
            self.crits.popleft()
        if not self.crits:
            return
        size = balance.FONT_SIZE_CRIT_POPUP
        for t0, x, y, r in self.crits:
            age = now - t0
            if age < 0:
                continue
            sx, sy = cam.world_to_screen(x * px, y * px)
            if age < balance.CRIT_FLASH_TIME:
                k = 1.0 - age / balance.CRIT_FLASH_TIME
                g = self.flash[min(self.FLASH_STEPS - 1, int(k * self.FLASH_STEPS))]
                target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                            special_flags=pygame.BLEND_RGB_ADD)
            if age < balance.CRIT_POPUP_TIME:
                f = age / balance.CRIT_POPUP_TIME
                surf = self.assets.text("ui", size, texts.CRIT_POPUP, balance.COLOR_CRIT_POPUP)
                shadow = self.assets.text("ui", size, texts.CRIT_POPUP, balance.COLOR_OUTLINE)
                a = round(255 * min(1.0, 2.0 * (1.0 - f)))
                rise = balance.CRIT_POPUP_RISE * px * f
                pos = (round(sx) - surf.get_width() // 2, round(sy - r * px - rise) - surf.get_height())
                for img, dx in ((shadow, 1), (surf, 0)):
                    img.set_alpha(a)
                    target.blit(img, (pos[0] + dx, pos[1] + dx))
                    img.set_alpha(255)

    def _draw_player_uniques(self, target: pygame.Surface, cam, now: float, px: int) -> None:
        from mortui.weapons import base as wb, laser, uniques
        p = self.world.player
        if p is None or p.dead or getattr(p, "weapons", None) is None:
            return
        cx, cy = cam.world_to_screen(p.x * px, p.y * px)
        if uniques.blocking(p, now):
            m = p.weapons.melee
            left = max(0.0, m.block_until - now)
            k = min(1.0, left / max(1e-6, balance.SABER_BLOCK_WINDOW))
            r = balance.SABER_BLOCK_RADIUS * px
            half = math.radians(balance.SABER_BLOCK_ARC) / 2
            n = 12
            pts = [(cx + math.cos(p.facing - half + 2 * half * i / n) * r,
                    cy + math.sin(p.facing - half + 2 * half * i / n) * r) for i in range(n + 1)]
            gw = max(2, round(balance.SABER_BLOCK_ARC_PX * (0.5 + 0.5 * k)))
            pygame.draw.lines(target, balance.COLOR_SABER_BLOCK, False, pts, gw)
            pygame.draw.lines(target, balance.COLOR_SABER_BLOCK_CORE, False, pts, 2)
        w = p.weapons.held_weapon()
        if (self.particles_enabled and isinstance(w, wb.Gun) and w.heat is not None
                and balance.LASER_HEAT_AURA_WISPS > 0):
            s = wb.wstats(w)
            if uniques.has(s, uniques.HEAT_SPEED):
                frac = laser.fraction(w.heat, s)
                if frac > 0.02:
                    n = balance.LASER_HEAT_AURA_WISPS
                    rad = (p.hitbox + balance.LASER_HEAT_AURA_OFFSET) * px
                    spd0, spd1 = balance.LASER_HEAT_AURA_SPEED
                    px0, px1 = balance.LASER_HEAT_AURA_PX
                    for i in range(n):
                        ang = now * (spd0 + spd1 * frac) + i * (2 * math.pi / n)
                        wx = cx + math.cos(ang) * rad
                        wy = cy + math.sin(ang) * rad
                        sz = max(1, round(px0 + px1 * frac))
                        pygame.draw.circle(target, balance.COLOR_LASER_HEAT_AURA, (round(wx), round(wy)), sz)
        # Pulse Cannon U2/U3 charge visual at the muzzle (doc 12 B7): growing mint-teal glow, converging streaks,
        # bright stage-ready core & expanding stage-up pulse rings.
        charge = wb.pulse_charge_info(self.world, p)
        if charge is not None:
            _held, stage, frac = charge
            fwd = balance.PULSE_MUZZLE_FORWARD
            mx = p.x + math.cos(p.facing) * fwd
            my = p.y + math.sin(p.facing) * fwd
            sx, sy = cam.world_to_screen(mx * px, my * px)
            # Additive mint-teal glow growing with charge progress (pulses at full Stage 2)
            pulse = (0.82 + 0.18 * math.sin(now * 20.0)) if stage >= 2 else 1.0
            idx = min(self.FLASH_STEPS - 1, max(0, int((0.15 + 0.85 * frac) * pulse * self.FLASH_STEPS)))
            g = self.pulse_charge_glow[idx]
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            # Converging energy streaks pulling into the muzzle
            if self.particles_enabled:
                ns = balance.PULSE_CHARGE_STREAKS
                for i in range(ns):
                    cy_f = ((now * (2.6 + 1.4 * frac)) + i / ns) % 1.0
                    a = i * _GOLDEN + now * (1.2 + stage * 0.8)
                    d_out = (0.75 * (1.0 - cy_f) + 0.12) * px * (0.65 + 0.55 * frac)
                    d_in = max(2.0, d_out - (5.0 + 4.0 * frac))
                    p0 = (sx + math.cos(a) * d_out, sy + math.sin(a) * d_out)
                    p1 = (sx + math.cos(a) * d_in, sy + math.sin(a) * d_in)
                    col = balance.COLOR_PULSE_CHARGE_MAX if stage >= 2 else balance.COLOR_PULSE_CHARGE
                    pygame.draw.line(target, col, p0, p1, 2 if stage >= 1 else 1)
            # Growing energy orb & stage rings at muzzle tip
            r_min, r_max = balance.PULSE_CHARGE_ORB_PX
            orb_r = max(2, round(r_min + (r_max - r_min) * frac * pulse))
            pygame.draw.circle(target, balance.PULSE_GLOW, (round(sx), round(sy)), orb_r + 2)
            pygame.draw.circle(target, balance.COLOR_PULSE_CHARGE, (round(sx), round(sy)), orb_r)
            pygame.draw.circle(target, balance.PULSE_CORE, (round(sx), round(sy)), max(2, round(orb_r * (0.45 + 0.2 * stage))))
            if stage >= 1:
                ring_r = orb_r + 4 + (2 if stage >= 2 else 0)
                ring_col = balance.COLOR_PULSE_CHARGE_MAX if stage >= 2 else balance.COLOR_PULSE_CHARGE
                pygame.draw.circle(target, ring_col, (round(sx), round(sy)), ring_r, 2 if stage >= 2 else 1)
        # Expanding stage-up flash rings around the muzzle
        life = balance.PULSE_CHARGE_RING_TIME
        while self.charge_rings and now - self.charge_rings[0][0] > life:
            self.charge_rings.popleft()
        if self.charge_rings:
            fwd = balance.PULSE_MUZZLE_FORWARD
            sx, sy = cam.world_to_screen((p.x + math.cos(p.facing) * fwd) * px, (p.y + math.sin(p.facing) * fwd) * px)
            for t0, st in self.charge_rings:
                age = now - t0
                if 0.0 <= age <= life:
                    f = age / life
                    rad = max(3, round(balance.PULSE_CHARGE_RING_RADIUS * px * (0.3 + 0.85 * f) * (1.0 + 0.25 * (st - 1))))
                    col = balance.COLOR_PULSE_CHARGE_MAX if st >= 2 else balance.COLOR_PULSE_CHARGE
                    pygame.draw.circle(target, col, (round(sx), round(sy)), rad, max(1, round(3 * (1.0 - f))))

    def _draw_parries(self, target: pygame.Surface, cam, now: float, px: int) -> None:
        life = balance.SABER_PARRY_TIME
        while self.parries and now - self.parries[0][0] > life:
            self.parries.popleft()
        for t0, x, y, ang in self.parries:
            age = now - t0
            if age < 0 or age > life:
                continue
            f = age / life
            k = 1.0 - f
            r = balance.SABER_BLOCK_RADIUS
            sx, sy = cam.world_to_screen((x + math.cos(ang) * r) * px, (y + math.sin(ang) * r) * px)
            g = self.parry_flash[min(self.FLASH_STEPS - 1, int(k * self.FLASH_STEPS))]
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            if not self.particles_enabled or balance.SABER_PARRY_SPARKS <= 0:
                continue
            count = balance.SABER_PARRY_SPARKS
            spread = balance.SABER_PARRY_SPREAD
            slen = balance.SPARK_LENGTH * px * (1.2 - 0.8 * f)
            reach = balance.SPARK_LENGTH * px * f * 0.7
            mid = (count - 1) / 2.0
            step = spread / max(1.0, mid)
            for i in range(count):
                a = ang + (i - mid) * step
                x0, y0 = sx + math.cos(a) * reach, sy + math.sin(a) * reach
                pygame.draw.line(target, balance.COLOR_SABER_BLOCK_CORE, (x0, y0),
                                 (x0 + math.cos(a) * slen, y0 + math.sin(a) * slen), balance.SABER_PARRY_SPARK_PX)

    def _draw_reflects(self, target: pygame.Surface, cam, now: float, px: int) -> None:
        life = balance.SABER_REFLECT_TIME
        while self.reflects and now - self.reflects[0][0] > life:
            self.reflects.popleft()
        for t0, x0, y0, x1, y1 in self.reflects:
            age = now - t0
            if age < 0 or age > life:
                continue
            k = 1.0 - age / life
            a = cam.world_to_screen(x0 * px, y0 * px)
            b = cam.world_to_screen(x1 * px, y1 * px)
            gw = max(1, round(balance.SABER_REFLECT_GLOW_PX * (0.35 + 0.65 * k)))
            cw = max(1, round(balance.SABER_REFLECT_CORE_PX * (0.5 + 0.5 * k)))
            pygame.draw.line(target, balance.COLOR_SABER_REFLECT, a, b, gw)
            pygame.draw.line(target, balance.COLOR_SABER_REFLECT_CORE, a, b, cw)
