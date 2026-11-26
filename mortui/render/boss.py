"""The Round 10 fight's floor and light looks (doc 12 B4): brood egg sacs that swell and burst, the summon's pale glow.
Reads the world (world.boss, the queen); never changes anything. The queen herself is render/rigs.QueenRig.

- Egg sacs (systems/boss.Egg): pale cream lumps (BROOD_EGG_LOOK) growing from BROOD_EGG_GROW[0] to [1] over their
  egg_time, then a burst of cream shards for BROOD_BURST_TIME. Pre-rendered at BROOD_EGG_STEPS sizes. Drawn on the
  floor (under the creatures), only in lit rooms.
- Summon glow: while a phase summon runs, a pale additive glow around her sac (QUEEN_SUMMON_GLOW), after the lighting
  so it reads in the dark.
"""

from __future__ import annotations

import math

import pygame

import balance


def _radial(color, radius_px: int) -> pygame.Surface:
    surf = pygame.Surface((radius_px * 2, radius_px * 2))
    cr, cg, cb = color
    for i in range(radius_px, 0, -1):
        f = (1 - i / radius_px) ** 1.5
        pygame.draw.circle(surf, (round(cr * f), round(cg * f), round(cb * f)), (radius_px, radius_px), i)
    return surf.convert()


class BossLook:
    NAMES = ("BROOD_EGG_LOOK", "BROOD_EGG_SIZE", "BROOD_EGG_GROW", "BROOD_EGG_STEPS", "TILE_PX", "SVG_SCALE",
             "QUEEN_SUMMON_GLOW", "COLOR_BROOD_SHARD")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        lo, hi = balance.BROOD_EGG_GROW
        n = max(1, balance.BROOD_EGG_STEPS)
        self.eggs = []
        for i in range(n):
            k = lo + (hi - lo) * (i / max(1, n - 1))
            size = max(2, round(balance.BROOD_EGG_SIZE * k * px / hi))
            self.eggs.append(self.assets.image(balance.BROOD_EGG_LOOK, (size, size)))
        r, color = balance.QUEEN_SUMMON_GLOW
        self.glow = _radial(color, max(2, round(r * px)))
        self.shard = pygame.Surface((4, 4), pygame.SRCALPHA)
        pygame.draw.circle(self.shard, (*balance.COLOR_BROOD_SHARD, 230), (2, 2), 2)
        self.shard = self.shard.convert_alpha()

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        f = getattr(self.world, "boss", None)
        if f is None or not f.eggs:
            return
        px = balance.TILE_PX
        vis = self.world.visibility
        w, h = target.get_size()
        blits = []
        for egg in f.eggs:
            sx, sy = egg.x * px - cam.x, egg.y * px - cam.y
            if not (-40 < sx < w + 40 and -40 < sy < h + 40) or not vis.shows(egg.x, egg.y):
                continue
            if egg.hatched is None:
                k = egg.grow(now)
                img = self.eggs[min(len(self.eggs) - 1, round(k * (len(self.eggs) - 1)))]
                wob = math.sin(now * 18.0 + egg.id) * k * 1.5          # it trembles before it bursts
                blits.append((img, (round(sx + wob) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
                continue
            t = (now - egg.hatched) / balance.BROOD_BURST_TIME
            if not 0 <= t < 1:
                continue
            reach = balance.BROOD_EGG_SIZE * px * (0.4 + 0.8 * t)
            for i in range(balance.BROOD_BURST_SHARDS):
                a = 2 * math.pi * i / balance.BROOD_BURST_SHARDS + egg.id * 0.7
                blits.append((self.shard, (round(sx + math.cos(a) * reach) - 2, round(sy + math.sin(a) * reach) - 2)))
        if blits:
            target.fblits(blits)

    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        from mortui.systems import boss
        q = boss.queen(self.world)
        if q is None or q.dead or q.state != "summon" or not self.world.visibility.shows(q.x, q.y):
            return
        px = balance.TILE_PX
        k = 0.5 + 0.5 * math.sin(2 * math.pi * balance.BOSS_RIGS.get(q.key, {}).get("pulse_hz", 2.0) * q.state_time)
        g = self.glow
        if k < 0.99:
            g = g.copy()
            g.fill((round(255 * (0.4 + 0.6 * k)),) * 3, special_flags=pygame.BLEND_RGB_MULT)
        sx, sy = q.x * px - cam.x, q.y * px - cam.y
        target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)
