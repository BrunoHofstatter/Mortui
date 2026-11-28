"""Bob the Builder? temporary plank wall look (doc 12 B5). Reads the world and "bob" events; never changes state.

The same barricade plank SVGs (`plank_intact`, `plank_cracking`, `plank_fallen`) standing alone in a line with wooden
end-posts at each end of every built segment:
- Builds in plank by plank from the center outward (`BOB_BUILD_ANIM_TIME`).
- Shakes and shows `plank_cracking` while a creature hits a tile.
- Blinks during the last `BOB_BLINK_TIME` (3 s) before crumbling.
- Drops falling boards and wood chips on plank breaks, 20 s crumble, and boss smash.
Every image is rasterized and rotated once at load, never during play.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance

_GOLDEN = 2.399963


class BobLook:
    NAMES = ("TILE_PX", "PLANK_LENGTH", "PLANK_THICKNESS", "PLANK_TILT", "PLANK_FALLEN_TILTS", "SVG_SCALE",
             "PLANK_DEBRIS_MAX", "BOB_POST_SIZE", "COLOR_BOB_POST", "COLOR_BOB_POST_CAP")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.imgs: dict[tuple, pygame.Surface] = {}
        self._shadow: pygame.Surface | None = None
        self.debris: deque = deque(maxlen=balance.PLANK_DEBRIS_MAX)   # [time, x0, y0, x1, y1, tilt, vertical]
        self.bits: deque = deque(maxlen=balance.PLANK_DEBRIS_MAX)     # (time, x, y, out, seed)
        self.particles_enabled = True
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        size = (max(1, round(balance.PLANK_LENGTH * px)), max(1, round(balance.PLANK_THICKNESS * px)))
        self.imgs = {}
        for state in ("intact", "cracking"):
            base = self.assets.image(f"plank_{state}", size)
            for i, tilt in enumerate(balance.PLANK_TILT):
                for vertical in (False, True):
                    self.imgs[(state, i, vertical)] = pygame.transform.rotate(base, tilt + (90 if vertical else 0))
        base = self.assets.image("plank_fallen", size)
        for i, tilt in enumerate(balance.PLANK_FALLEN_TILTS):
            for vertical in (False, True):
                self.imgs[("fallen", i, vertical)] = pygame.transform.rotate(base, tilt + (90 if vertical else 0))
        sh = pygame.Surface((px, px), pygame.SRCALPHA)
        sh.fill((0, 0, 0, 65))
        self._shadow = sh.convert_alpha()
        if self.debris.maxlen != balance.PLANK_DEBRIS_MAX:
            self.debris = deque(self.debris, maxlen=balance.PLANK_DEBRIS_MAX)
            self.bits = deque(self.bits, maxlen=balance.PLANK_DEBRIS_MAX)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def clear(self) -> None:
        self.debris.clear()
        self.bits.clear()

    # ---- events ----------------------------------------------------------------------------------
    def on_event(self, ev) -> None:
        if ev.kind != "bob":
            return
        d = ev.data
        what = d.get("what")
        if what == "build":
            tiles = d.get("tiles") or ()
            normal = d.get("normal") or (0, 1)
            for idx, (tx, ty) in enumerate(tiles):
                self.bits.append((ev.time, tx + 0.5, ty + 0.5, normal, idx * 5 + 1))
        elif what == "plank_break":
            x0, y0 = d["x"], d["y"]
            out = d.get("out") or (0, 1)
            axis = d.get("axis") or (1, 0)
            vertical = bool(axis[1])
            seed = d.get("wall", 1) * 11 + d.get("slot", 0) * 5 + d.get("plank", 0)
            side = math.sin(seed * _GOLDEN) * 0.35
            x1 = x0 + out[0] * balance.PLANK_FALL_DISTANCE + axis[0] * side
            y1 = y0 + out[1] * balance.PLANK_FALL_DISTANCE + axis[1] * side
            tilt = seed % len(balance.PLANK_FALLEN_TILTS)
            self.debris.append([ev.time, x0, y0, x1, y1, tilt, vertical])
            self.bits.append((ev.time, x0, y0, out, seed))
        elif what in ("crumble", "boss_smash"):
            planks = d.get("planks") or ()
            axis = d.get("axis") or (1, 0)
            normal = d.get("normal") or (0, 1)
            vertical = bool(axis[1])
            mult = 1.6 if what == "boss_smash" else 0.9
            for tx, ty, count, slot in planks:
                for k in range(count):
                    seed = d.get("wall", 1) * 13 + slot * 7 + k * 3
                    sign = 1 if (seed % 2 == 0) else -1
                    side = math.sin(seed * _GOLDEN) * 0.45
                    ox = normal[0] * sign * balance.PLANK_FALL_DISTANCE * mult + axis[0] * side
                    oy = normal[1] * sign * balance.PLANK_FALL_DISTANCE * mult + axis[1] * side
                    x0, y0 = tx + 0.5, ty + 0.5
                    tilt = seed % len(balance.PLANK_FALLEN_TILTS)
                    self.debris.append([ev.time, x0, y0, x0 + ox, y0 + oy, tilt, vertical])
                    self.bits.append((ev.time, x0, y0, (normal[0] * sign, normal[1] * sign), seed))

    # ---- drawing ---------------------------------------------------------------------------------
    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        """Fallen boards on the floor (under creatures)."""
        if not self.debris:
            return
        px = balance.TILE_PX
        life = balance.PLANK_DEBRIS_TIME
        while self.debris and now - self.debris[0][0] > life:
            self.debris.popleft()
        vis = self.world.visibility
        for t, x0, y0, x1, y1, tilt, vertical in self.debris:
            age = now - t
            if age < 0:
                continue
            f = min(1.0, age / balance.PLANK_FALL_TIME)
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            if not vis.shows(x, y):
                continue
            img = self.imgs[("fallen", tilt, vertical)]
            sx, sy = cam.world_to_screen(x * px, y * px)
            left = life - age
            alpha = 255 if left > balance.PLANK_DEBRIS_FADE else round(255 * max(0.0, left) / balance.PLANK_DEBRIS_FADE)
            if alpha < 255:
                img.set_alpha(alpha)
            target.blit(img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2))
            if alpha < 255:
                img.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def draw_wall(self, target: pygame.Surface, cam, now: float) -> None:
        """Draw the active Bob wall: shadow, plank-by-plank build-in, cracking shake, last-3 s blink, end-posts & bits."""
        px = balance.TILE_PX
        wall = getattr(getattr(self.world, "bob", None), "wall", None)
        if wall is not None:
            self._draw_active(target, cam, wall, now, px)
        if self.particles_enabled and self.bits:
            self._bits(target, cam, now, px)

    def _draw_active(self, target: pygame.Surface, cam, wall, now: float, px: int) -> None:
        vis = self.world.visibility
        per = int(balance.BOB_PLANKS_PER_TILE)
        vertical = bool(wall.axis[1])
        tilts = len(balance.PLANK_TILT)
        age = max(0.0, now - wall.born)
        left = wall.time_left(now)
        # Blink during the last BOB_BLINK_TIME (3 s), faster in the final second (doc 12 B5).
        alpha = 255
        if left <= balance.BOB_BLINK_TIME:
            period = balance.BOB_BLINK_PERIOD * (0.55 if left <= 1.0 else 1.0)
            phase = (left % period) / period
            if phase < 0.45:
                alpha = 110
        mid_slot = (wall.width - 1) / 2.0
        max_dist = max(1.0, mid_slot)
        build_t = balance.BOB_BUILD_ANIM_TIME
        post_px = max(4, round(balance.BOB_POST_SIZE * px))
        sh_off = max(2, px // 6)

        # Subtle ground shadow under intact tiles
        if self._shadow is not None:
            if alpha < 255:
                self._shadow.set_alpha(alpha)
            for slot, n in enumerate(wall.planks):
                if n <= 0:
                    continue
                tx, ty = wall.tiles[slot]
                if not vis.shows(tx + 0.5, ty + 0.5):
                    continue
                sx, sy = cam.world_to_screen(tx * px, ty * px)
                target.blit(self._shadow, (round(sx) + sh_off, round(sy) + sh_off))
            if alpha < 255:
                self._shadow.set_alpha(255)

        # Planks
        blits = []
        for slot, n in enumerate(wall.planks):
            if n <= 0:
                continue
            tx, ty = wall.tiles[slot]
            if not vis.shows(tx + 0.5, ty + 0.5):
                continue
            hit = wall.breaking.get(slot)
            dist_frac = abs(slot - mid_slot) / max_dist
            for k in range(n):
                # Plank-by-plank build-in from center outward
                pop_at = build_t * (0.7 * dist_frac + 0.3 * (k / max(1, per)))
                if age < pop_at:
                    continue
                across = (k + 0.5) / per
                cx, cy = wall.point(slot + 0.5, across)
                if age < pop_at + 0.08:
                    lift = (1.0 - (age - pop_at) / 0.08) * 0.16
                    cy -= lift
                tilt = (wall.id * 7 + slot * 3 + k) % tilts
                cracking = hit is not None and k == n - 1
                img = self.imgs[("cracking" if cracking else "intact", tilt, vertical)]
                if cracking:
                    shake = math.sin(now * balance.PLANK_CRACK_FREQ) * balance.PLANK_CRACK_SHAKE
                    cx += wall.perp[0] * shake
                    cy += wall.perp[1] * shake
                sx, sy = cam.world_to_screen(cx * px, cy * px)
                pos = (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)
                if alpha < 255:
                    img.set_alpha(alpha)
                    target.blit(img, pos)
                    img.set_alpha(255)
                else:
                    blits.append((img, pos))
        if blits:
            target.fblits(blits)

        # End-posts at each end of every contiguous built segment that still has planks (doc 12 B5)
        for seg_a, seg_b in wall.segments():
            if not any(wall.planks[i] > 0 for i in range(seg_a, seg_b)):
                continue
            for along_end in (seg_a + 0.08, seg_b - 0.08):
                px_w, py_w = wall.point(along_end, 0.5)
                if not vis.shows(px_w, py_w):
                    continue
                sx, sy = cam.world_to_screen(px_w * px, py_w * px)
                r = pygame.Rect(round(sx) - post_px // 2, round(sy) - post_px // 2, post_px, post_px)
                pygame.draw.rect(target, balance.COLOR_BOB_POST, r)
                pygame.draw.rect(target, balance.COLOR_OUTLINE, r, 1)
                cap = r.inflate(-2, -2)
                if cap.width > 0 and cap.height > 0:
                    pygame.draw.rect(target, balance.COLOR_BOB_POST_CAP, cap)

    def _bits(self, target, cam, now: float, px: int) -> None:
        life = balance.WOOD_BITS_TIME
        while self.bits and now - self.bits[0][0] > life:
            self.bits.popleft()
        size = balance.WOOD_BITS_SIZE
        vis = self.world.visibility
        for t, x, y, out, seed in self.bits:
            age = now - t
            if age < 0 or not vis.shows(x, y):
                continue
            base = math.atan2(out[1], out[0])
            dist = balance.WOOD_BITS_SPEED * age
            for i in range(balance.WOOD_BITS):
                a = base + math.sin((seed + i) * _GOLDEN) * 1.1
                d = dist * (0.6 + 0.4 * ((i * 0.37) % 1))
                sx, sy = cam.world_to_screen((x + math.cos(a) * d) * px, (y + math.sin(a) * d) * px)
                target.fill(balance.COLOR_WOOD_BITS, (round(sx), round(sy), size, size))
