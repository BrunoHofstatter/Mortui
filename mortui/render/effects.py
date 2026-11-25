"""Shot effects (doc 12 B2, B7): tracers, muzzle flashes, sparks, melee arcs. Reads events, never changes
the world (events are one-way). Lifetimes run on GAME time, so freezing the game freezes a tracer in place.

Slice 4: instant-hit tracer (white-gold core + the weapon's glow, TRACER_TIME), muzzle flash (additive),
a spark where the shot lands (warm on creatures, dusty on walls), a short pale arc for knife swings.
Screen shake, decals, particles per family arrive in slice 10.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance

_GOLDEN = 2.399963                       # radians: spreads spark directions evenly without random


class Effects:
    def __init__(self):
        self.items: deque = deque(maxlen=balance.EFFECTS_MAX)
        self._flash: pygame.Surface | None = None
        self.load()

    NAMES = ("MUZZLE_FLASH_RADIUS", "COLOR_MUZZLE_FLASH", "TILE_PX", "EFFECTS_MAX")

    def load(self) -> None:
        """Pre-render the muzzle flash glow (made here, never during play)."""
        r = max(2, round(balance.MUZZLE_FLASH_RADIUS * balance.TILE_PX))
        surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        cr, cg, cb = balance.COLOR_MUZZLE_FLASH
        steps = r
        for i in range(steps, 0, -1):
            f = i / steps
            a = round(255 * (1 - f) ** 1.5)
            pygame.draw.circle(surf, (round(cr * (1 - f * 0.6)), round(cg * (1 - f * 0.7)), round(cb * (1 - f)), a),
                               (r, r), i)
        self._flash = surf.convert_alpha()
        if self.items.maxlen != balance.EFFECTS_MAX:
            self.items = deque(self.items, maxlen=balance.EFFECTS_MAX)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def clear(self) -> None:
        self.items.clear()

    # ---- events -> effects -----------------------------------------------------------------------
    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind != "weapon":
            return
        what = d.get("what")
        if what == "shot":
            self.items.append(("tracer", ev.time, d))
            self.items.append(("flash", ev.time, d))
            if d.get("stop") in ("wall", "creature"):
                self.items.append(("spark", ev.time, d))
        elif what == "swing_hit":
            self.items.append(("arc", ev.time, d))

    # ---- drawing ---------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface, cam, now: float) -> None:
        if not self.items:
            return
        life = {"tracer": balance.TRACER_TIME, "flash": balance.MUZZLE_FLASH_TIME, "spark": balance.SPARK_TIME,
                "arc": balance.SWING_ARC_TIME}
        while self.items and now - self.items[0][1] > max(life.values()):
            self.items.popleft()
        px = balance.TILE_PX
        for kind, t, d in self.items:
            age = now - t
            if age < 0 or age > life[kind]:
                continue
            if kind == "tracer":
                self._tracer(target, cam, d, px)
            elif kind == "flash":
                self._muzzle(target, cam, d, px)
            elif kind == "spark":
                self._spark(target, cam, d, px, age / balance.SPARK_TIME)
            elif kind == "arc":
                self._arc(target, cam, d, px, age / balance.SWING_ARC_TIME)

    def _tracer(self, target, cam, d, px) -> None:
        ang = d["angle"]
        length = math.hypot(d["x1"] - d["x0"], d["y1"] - d["y0"])
        start = min(balance.MUZZLE_FORWARD, length)
        a = cam.world_to_screen((d["x0"] + math.cos(ang) * start) * px, (d["y0"] + math.sin(ang) * start) * px)
        b = cam.world_to_screen(d["x1"] * px, d["y1"] * px)
        glow = balance.SHOT_GLOW.get(d.get("weapon"), balance.COLOR_SHOT_GLOW_DEFAULT)
        pygame.draw.line(target, glow, a, b, balance.TRACER_GLOW_PX)
        pygame.draw.line(target, balance.COLOR_SHOT_CORE, a, b, balance.TRACER_CORE_PX)

    def _muzzle(self, target, cam, d, px) -> None:
        ang = d["angle"]
        mx = (d["x0"] + math.cos(ang) * balance.MUZZLE_FORWARD) * px
        my = (d["y0"] + math.sin(ang) * balance.MUZZLE_FORWARD) * px
        sx, sy = cam.world_to_screen(mx, my)
        img = self._flash
        target.blit(img, (sx - img.get_width() // 2, sy - img.get_height() // 2), special_flags=pygame.BLEND_ADD)

    def _spark(self, target, cam, d, px, f) -> None:
        cx, cy = cam.world_to_screen(d["x1"] * px, d["y1"] * px)
        back = d["angle"] + math.pi                      # sparks fly back toward the shooter, fanned out
        color = balance.COLOR_SPARK if d.get("stop") == "creature" else balance.COLOR_SPARK_WALL
        length = balance.SPARK_LENGTH * px * (1 - f)
        reach = balance.SPARK_LENGTH * px * f
        for k in range(balance.SPARK_COUNT):
            a = back + math.sin((d.get("shot", 0) + k) * _GOLDEN) * 1.2
            x0, y0 = cx + math.cos(a) * reach, cy + math.sin(a) * reach
            pygame.draw.line(target, color, (x0, y0), (x0 + math.cos(a) * length, y0 + math.sin(a) * length), 1)

    def _arc(self, target, cam, d, px, f) -> None:
        cx, cy = cam.world_to_screen(d["x"] * px, d["y"] * px)
        r = (balance.PLAYER_HITBOX_RADIUS + d["reach"] * 0.75) * px
        half = math.radians(d["arc"]) / 2
        sweep = min(1.0, f * 2)                          # sweeps across in the first half, then fades out
        a0 = d["angle"] + half
        n = 10
        pts = [(cx + math.cos(a0 - 2 * half * sweep * i / n) * r, cy + math.sin(a0 - 2 * half * sweep * i / n) * r)
               for i in range(n + 1)]
        width = max(1, round(balance.SWING_ARC_PX * (1 - max(0.0, f - 0.5) * 2)))
        pygame.draw.lines(target, balance.COLOR_SWING_ARC, False, pts, width)
