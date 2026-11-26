"""Barricade look (doc 12 B5). Reads the world and "barricade" events; never changes anything.

Each plank tile shows BARRICADE_PLANKS_PER_TILE boards across it (SVGs plank_intact / plank_cracking /
plank_fallen, rotated once at load for the row's direction and a few crooked tilts). The room-side board is
board 0; creatures hit from inside, so the inner board falls first.
- intact: nailed on, a little crooked (PLANK_TILT, picked per board, no randomness)
- cracking: the board a creature is hitting shakes and shows a fresh crack
- fallen: it drops into the room (PLANK_FALL_TIME) and lies there as debris for PLANK_DEBRIS_TIME, fading
  out; stubs stay on the frame where it was nailed. Wood bits fly out when it breaks.
- repair: the board flies back from the floor into place (PLANK_FLY_TIME); its debris goes away. A gold
  ring on the plank row shows the wind-up / the plank in progress.
Boards are drawn over creatures inside (they're behind the planks) and under the player.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance

_GOLDEN = 2.399963


class BarricadeLook:
    NAMES = ("TILE_PX", "PLANK_LENGTH", "PLANK_THICKNESS", "PLANK_TILT", "PLANK_FALLEN_TILTS", "SVG_SCALE",
             "PLANK_DEBRIS_MAX")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.imgs: dict[tuple, pygame.Surface] = {}
        self.debris: deque = deque(maxlen=balance.PLANK_DEBRIS_MAX)   # [time, bid, slot, k, x0, y0, x1, y1, tilt i]
        self.flyins: deque = deque(maxlen=balance.PLANK_DEBRIS_MAX)   # (time, bid, slot, k, x0, y0)
        self.bits: deque = deque(maxlen=balance.PLANK_DEBRIS_MAX)     # (time, x, y, out, seed)
        self.particles_enabled = True
        self.load()

    def load(self) -> None:
        """Every board image, rotated now (never during play): 2 states x tilts x 2 directions + fallen."""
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
        if self.debris.maxlen != balance.PLANK_DEBRIS_MAX:
            self.debris = deque(self.debris, maxlen=balance.PLANK_DEBRIS_MAX)
            self.flyins = deque(self.flyins, maxlen=balance.PLANK_DEBRIS_MAX)
            self.bits = deque(self.bits, maxlen=balance.PLANK_DEBRIS_MAX)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def clear(self) -> None:
        self.debris.clear()
        self.flyins.clear()
        self.bits.clear()

    # ---- events ----------------------------------------------------------------------------------
    @staticmethod
    def board_point(b, slot: int, k: int) -> tuple[float, float]:
        """Center of board k on plank tile `slot` (k = 0 is the room-side one)."""
        per = balance.BARRICADE_PLANKS_PER_TILE
        return b.point(slot + 0.5, -(k + 0.5) / per)

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind != "barricade":
            return
        what = d.get("what")
        b = self.world.barricades.get(d.get("barricade"))
        if b is None:
            return
        if what == "plank_break":
            slot, k = d["slot"], d["plank"]
            x0, y0 = self.board_point(b, slot, k)
            seed = b.id * 7 + slot * 3 + k
            side = math.sin(seed * _GOLDEN) * 0.3
            x1, y1 = b.point(slot + 0.5 + side, balance.PLANK_FALL_DISTANCE)
            tilt = seed % len(balance.PLANK_FALLEN_TILTS)
            self.debris.append([ev.time, b.id, slot, k, x0, y0, x1, y1, tilt])
            self.bits.append((ev.time, x0, y0, b.out, seed))
        elif what == "repair_plank":
            slot, k = d["slot"], d["plank"]
            x0, y0 = b.point(slot + 0.5, balance.PLANK_FALL_DISTANCE)
            for item in reversed(self.debris):             # the newest board of that tile goes back up
                if item[1] == b.id and item[2] == slot:
                    x0, y0 = item[6], item[7]
                    self.debris.remove(item)
                    break
            self.flyins.append((ev.time, b.id, slot, k, x0, y0))
        elif what == "set":
            for item in [i for i in self.debris if i[1] == b.id]:
                self.debris.remove(item)

    # ---- drawing ---------------------------------------------------------------------------------
    def _visible(self, b, view: pygame.Rect, px: int) -> bool:
        x, y, w, h = b.obj.rect
        r = pygame.Rect((x - 2) * px, (y - 2) * px, (w + 4) * px, (h + 4) * px)
        return r.colliderect(view)

    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        """Fallen boards on the floor (under the creatures)."""
        if not self.debris:
            return
        px = balance.TILE_PX
        life = balance.PLANK_DEBRIS_TIME
        while self.debris and now - self.debris[0][0] > life:
            self.debris.popleft()
        for t, bid, slot, k, x0, y0, x1, y1, tilt in self.debris:
            age = now - t
            if age < 0:
                continue
            f = min(1.0, age / balance.PLANK_FALL_TIME)
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            b = self.world.barricades.get(bid)
            img = self.imgs[("fallen", tilt, bool(b and b.axis[1]))]
            sx, sy = cam.world_to_screen(x * px, y * px)
            left = life - age
            alpha = 255 if left > balance.PLANK_DEBRIS_FADE else round(255 * max(0.0, left) / balance.PLANK_DEBRIS_FADE)
            if alpha < 255:
                img.set_alpha(alpha)
            target.blit(img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2))
            if alpha < 255:
                img.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def draw_planks(self, target: pygame.Surface, cam, now: float) -> None:
        """The boards on every plank row on screen (over the creatures inside), stubs where they fell, the
        repair ring, then the wood bits."""
        world = self.world
        state = world.map
        px = balance.TILE_PX
        per = balance.BARRICADE_PLANKS_PER_TILE
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        tilts = len(balance.PLANK_TILT)
        flying = {}
        while self.flyins and now - self.flyins[0][0] > balance.PLANK_FLY_TIME:
            self.flyins.popleft()
        for t, bid, slot, k, x0, y0 in self.flyins:
            if now >= t:
                flying[(bid, slot, k)] = (now - t, x0, y0)
        blits = []
        for b in world.barricades.values():
            if not self._visible(b, view, px):
                continue
            vertical = bool(b.axis[1])
            planks = b.planks(state)
            for slot, n in enumerate(planks):
                hit = b.breaking.get(slot)
                for k in range(per):
                    cx, cy = self.board_point(b, slot, k)
                    if k >= n:                              # fallen: stubs at both ends
                        self._stubs(target, cam, b, slot, k, px)
                        continue
                    tilt = (b.id * 7 + slot * 3 + k) % tilts
                    cracking = hit is not None and k == n - 1
                    img = self.imgs[("cracking" if cracking else "intact", tilt, vertical)]
                    if cracking:
                        shake = math.sin(now * balance.PLANK_CRACK_FREQ) * balance.PLANK_CRACK_SHAKE
                        cx += b.out[0] * shake
                        cy += b.out[1] * shake
                    fly = flying.get((b.id, slot, k))
                    if fly is not None:
                        f = min(1.0, fly[0] / balance.PLANK_FLY_TIME)
                        cx, cy = fly[1] + (cx - fly[1]) * f, fly[2] + (cy - fly[2]) * f
                    sx, sy = cam.world_to_screen(cx * px, cy * px)
                    blits.append((img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
        target.fblits(blits)
        self._repair_ring(target, cam, now, px)
        if self.particles_enabled:
            self._bits(target, cam, now, px)

    def _stubs(self, target, cam, b, slot: int, k: int, px: int) -> None:
        per = balance.BARRICADE_PLANKS_PER_TILE
        stub = balance.PLANK_STUB_LENGTH
        th = balance.PLANK_THICKNESS
        outer = -(k + 0.5) / per
        for a0 in (slot, slot + 1 - stub):
            p0 = b.point(a0, outer - th / 2)
            p1 = b.point(a0 + stub, outer + th / 2)
            x0, y0 = cam.world_to_screen(min(p0[0], p1[0]) * px, min(p0[1], p1[1]) * px)
            w = abs(p1[0] - p0[0]) * px
            h = abs(p1[1] - p0[1]) * px
            r = pygame.Rect(round(x0), round(y0), max(1, round(w)), max(1, round(h)))
            target.fill(balance.COLOR_PLANK_STUB, r)

    def _repair_ring(self, target, cam, now: float, px: int) -> None:
        r = self.world.repair
        if r.bid is None or r.state not in ("windup", "repairing"):
            return
        b = self.world.barricades.get(r.bid)
        if b is None:
            return
        cx, cy = b.center
        sx, sy = cam.world_to_screen(cx * px, cy * px)
        rad = max(4, round(px * 0.6))
        rect = pygame.Rect(round(sx) - rad, round(sy) - rad, 2 * rad, 2 * rad)
        pygame.draw.circle(target, balance.COLOR_CROSSHAIR_RING_BG, rect.center, rad, 2)
        f = r.progress(now)
        if f > 0:
            pygame.draw.arc(target, balance.COLOR_REPAIR_RING, rect, math.pi / 2 - 2 * math.pi * f, math.pi / 2, 2)

    def _bits(self, target, cam, now: float, px: int) -> None:
        life = balance.WOOD_BITS_TIME
        while self.bits and now - self.bits[0][0] > life:
            self.bits.popleft()
        size = balance.WOOD_BITS_SIZE
        for t, x, y, out, seed in self.bits:
            age = now - t
            if age < 0:
                continue
            base = math.atan2(out[1], out[0])
            dist = balance.WOOD_BITS_SPEED * age
            for i in range(balance.WOOD_BITS):
                a = base + math.sin((seed + i) * _GOLDEN) * 1.1
                d = dist * (0.6 + 0.4 * ((i * 0.37) % 1))
                sx, sy = cam.world_to_screen((x + math.cos(a) * d) * px, (y + math.sin(a) * d) * px)
                target.fill(balance.COLOR_WOOD_BITS, (round(sx), round(sy), size, size))
