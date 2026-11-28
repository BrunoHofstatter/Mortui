"""Looks of slice 13's world things (doc 12 A5, B3, B5, B7). Reads the world only, never changes it.

- Cobweb patches (frost-white, slightly see-through, fading out as they decay): on the floor, under creatures.
- Max Ammo: an ammo box bobbing on the floor (blinks the last MAX_AMMO_BLINK_TIME), a white-gold glow
  (additive, after the lighting so it reads in dark rooms).
- Enemy shots: the Skeleton's purple bone, spinning, with an additive purple glow; a short purple puff where
  it stopped (fed by "projectile" events).
- Energy Shield: a cyan bubble around the creature with a shimmering rim; it cracks and pops into cyan shards
  when it absorbs a hit (fed by "creature" shield_break events).
- The glowing bone in a winding-up Skeleton's hand: its purple glow (the bone itself is a rig part).
- Slow on the player: frost-white wisps rising at the feet (doc 12 B7; no screen-edge tints).
Everything is rasterized / rotated when loaded (5-degree steps), nothing during play. Only what stands in a lit
room is drawn (world.visibility.shows).
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.systems import status

_GOLDEN = 2.399963


def _radial(color, radius_px: int, strength: float = 1.0) -> pygame.Surface:
    """An additive glow (RGB on black, brightest at the center)."""
    rad = max(2, radius_px)
    surf = pygame.Surface((rad * 2, rad * 2))
    cr, cg, cb = color
    for i in range(rad, 0, -1):
        f = (1 - i / rad) * strength
        pygame.draw.circle(surf, (round(cr * f), round(cg * f), round(cb * f)), (rad, rad), i)
    return surf.convert()


class HazardLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "WEB_RADIUS", "WEB_DRAW_SCALE", "WEB_ALPHA", "MAX_AMMO_LOOK", "MAX_AMMO_SIZE",
             "COLOR_MAX_AMMO_GLOW", "MAX_AMMO_GLOW_RADIUS", "ENEMY_SHOT_LOOK", "ENEMY_SHOT_SIZE", "COLOR_ENEMY_SHOT",
             "ENEMY_SHOT_GLOW_RADIUS", "HELD_GLOW_RADIUS", "COLOR_ENERGY_SHIELD", "SHIELD_BUBBLE_SCALE",
             "SHIELD_BUBBLE_ALPHA", "SHIELD_RIM_ALPHA", "SHIELD_RIM_PX", "SHIELD_SHIMMER_LEVELS", "ENEMIES",
             "RIG_ANGLE_STEP", "COLOR_POISON", "COLOR_POISON_LIGHT", "COLOR_SPLASH_GLASS", "POISON_BOIL_SPOTS",
             "POISON_BOIL_PULSE_RANGE", "POISON_DRIP_SPREAD", "POISON_DRIP_OFFSET", "POISON_DRIP_RADIUS_PX",
             "POISON_BUBBLE_RADIUS_PX", "POISON_BUBBLE_RISE", "SPLASH_RING_WIDTH_PX", "SPLASH_SHARD_LENGTH_PX",
             "SPLASH_DROP_RADIUS_PX")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.pops: deque = deque(maxlen=64)          # (time, x, y, r): shield pops
        self.puffs: deque = deque(maxlen=64)         # (time, x, y): where enemy shots stopped
        self.splashes: deque = deque(maxlen=64)      # (time, x, y, r): Splasher flask shatter rings (slice 29)
        self.drips: deque = deque(maxlen=64)         # (time, x, y, angle): Poison Zombie attack drips (slice 29)
        self.particles_enabled = True
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        d = max(2, round(balance.WEB_RADIUS * 2 * balance.WEB_DRAW_SCALE * px))
        self.web = self.assets.image("cobweb", (d, d)).copy()
        self.web.set_alpha(balance.WEB_ALPHA)
        mw, mh = balance.MAX_AMMO_SIZE
        self.ammo = self.assets.image(balance.MAX_AMMO_LOOK, (round(mw * px), round(mh * px)))
        self.ammo_glow = _radial(balance.COLOR_MAX_AMMO_GLOW, round(balance.MAX_AMMO_GLOW_RADIUS * px), 0.7)
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.shots: dict[str, list] = {}
        for kind, look in balance.ENEMY_SHOT_LOOK.items():
            sl, st = balance.ENEMY_SHOT_SIZE[kind]
            img = self.assets.image(look, (max(1, round(sl * px)), max(1, round(st * px))))
            self.shots[kind] = [pygame.transform.rotate(img, -a * self.step).convert_alpha()
                                for a in range(self.n_angles)]
        self.shot_glow = _radial(balance.COLOR_ENEMY_SHOT, round(balance.ENEMY_SHOT_GLOW_RADIUS * px), 0.8)
        self.held_glow = _radial(balance.COLOR_ENEMY_SHOT, round(balance.HELD_GLOW_RADIUS * px), 0.9)
        # Shield bubbles per creature radius, in SHIELD_SHIMMER_LEVELS rim brightness steps
        self.bubbles: dict[float, list] = {}
        for row in balance.ENEMIES.values():
            r = row["hitbox"] / 2
            if r in self.bubbles:
                continue
            rad = max(3, round(r * balance.SHIELD_BUBBLE_SCALE * px))
            levels = []
            n = balance.SHIELD_SHIMMER_LEVELS
            for lv in range(n):
                k = 0.6 + 0.4 * lv / max(1, n - 1)
                surf = pygame.Surface((rad * 2 + 4, rad * 2 + 4), pygame.SRCALPHA)
                c = (rad + 2, rad + 2)
                pygame.draw.circle(surf, (*balance.COLOR_ENERGY_SHIELD, balance.SHIELD_BUBBLE_ALPHA), c, rad)
                pygame.draw.circle(surf, (*balance.COLOR_ENERGY_SHIELD, round(balance.SHIELD_RIM_ALPHA * k)), c, rad,
                                   balance.SHIELD_RIM_PX)
                hi = (min(255, balance.COLOR_ENERGY_SHIELD[0] + 120), 255, 255, round(160 * k))
                pygame.draw.arc(surf, hi, (c[0] - rad + 3, c[1] - rad + 3, rad * 2 - 6, rad * 2 - 6), 1.9, 2.9, 2)
                levels.append(surf.convert_alpha())
            self.bubbles[r] = levels

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "creature" and d.get("what") == "shield_break" and "x" in d:
            self.pops.append((ev.time, d["x"], d["y"], d.get("r", 0.8)))
        elif ev.kind == "creature" and d.get("what") == "attack" and d.get("key") == "poison_zombie" and "x" in d:
            self.drips.append((ev.time, d["x"], d["y"], d.get("angle", 0.0)))
        elif ev.kind == "projectile" and d.get("what") in ("hit", "wall", "range") and "x" in d:
            if d.get("splash_radius", 0.0) > 0:
                self.splashes.append((ev.time, d["x"], d["y"], d["splash_radius"]))
            else:
                self.puffs.append((ev.time, d["x"], d["y"]))

    def clear(self) -> None:
        self.pops.clear()
        self.puffs.clear()
        self.splashes.clear()
        self.drips.clear()

    # ---- under the creatures (floor) ----------------------------------------------------------------
    def draw_floor(self, target: pygame.Surface, cam, now: float) -> None:
        world = self.world
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = world.visibility
        if world.webs:
            img = self.web
            iw, ih = img.get_size()
            for wb in world.webs:
                sx = round(wb.x * px - cam.x) - iw // 2
                sy = round(wb.y * px - cam.y) - ih // 2
                if sx + iw < 0 or sy + ih < 0 or sx > w or sy > h or not vis.shows(wb.x, wb.y):
                    continue
                a = status.web_alpha(wb, now)
                img.set_alpha(round(balance.WEB_ALPHA * a))
                target.blit(img, (sx, sy))
            img.set_alpha(balance.WEB_ALPHA)
        for pk in world.pickups:
            if pk.blinking(now) and (now % balance.MAX_AMMO_BLINK_PERIOD) < balance.MAX_AMMO_BLINK_PERIOD / 2:
                continue
            if not vis.shows(pk.x, pk.y):
                continue
            bob = math.sin((now - pk.born) * 2 * math.pi / balance.MAX_AMMO_BOB_PERIOD) * balance.MAX_AMMO_BOB
            img = self.ammo
            sx = round(pk.x * px - cam.x) - img.get_width() // 2
            sy = round((pk.y + bob) * px - cam.y) - img.get_height() // 2
            target.blit(img, (sx, sy))

    # ---- creature extras (right after the creatures) -------------------------------------------------
    def draw_creature_extras(self, target: pygame.Surface, cam, now: float, held: list) -> None:
        """Shield bubbles on living shielded creatures, the held-bone glows (`held`: world points)."""
        world = self.world
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = world.visibility
        n = balance.SHIELD_SHIMMER_LEVELS
        blits = []
        for c in world.creatures:
            if not getattr(c, "shield", False) or c.dead:
                continue
            levels = self.bubbles.get(c.hitbox)
            if not levels:
                continue
            sx, sy = c.x * px - cam.x, c.y * px - cam.y
            if not (-40 < sx < w + 40 and -40 < sy < h + 40) or not vis.shows(c.x, c.y):
                continue
            k = 0.5 + 0.5 * math.sin((now + c.id * 0.37) * 2 * math.pi / balance.SHIELD_SHIMMER_PERIOD)
            img = levels[min(n - 1, int(k * n))]
            blits.append((img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
        if blits:
            target.fblits(blits)
        self._draw_creature_slows(target, cam, now, px, w, h)
        self._draw_poison_zombies(target, cam, now, px, w, h)
        for hx, hy in held:
            g = self.held_glow
            target.blit(g, (round(hx * px - cam.x) - g.get_width() // 2, round(hy * px - cam.y) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        self._draw_pops(target, cam, now, px)

    def _draw_poison_zombies(self, target, cam, now: float, px: int, w: int, h: int) -> None:
        """Poison Zombie (doc 12 B3): slowly pulsing toxic-green boils + green drip droplets on attack."""
        vis = self.world.visibility
        period = balance.POISON_BOIL_PERIOD
        spots = balance.POISON_BOIL_SPOTS
        lo, hi = balance.POISON_BOIL_PULSE_RANGE
        for c in self.world.creatures:
            if c.dead or c.key != "poison_zombie":
                continue
            cx, cy = c.x * px - cam.x, c.y * px - cam.y
            if not (-40 < cx < w + 40 and -40 < cy < h + 40) or not vis.shows(c.x, c.y):
                continue
            pulse = 0.5 + 0.5 * math.sin((now / period + c.id * 0.23) * 2 * math.pi)
            scale = lo + (hi - lo) * pulse
            cf, sf = math.cos(c.facing), math.sin(c.facing)
            for lx, ly, base_r in spots:
                bx = cx + (lx * cf - ly * sf) * px
                by = cy + (lx * sf + ly * cf) * px
                rad = max(1, round(base_r * scale))
                pygame.draw.circle(target, balance.COLOR_POISON, (bx, by), rad)
                if pulse > 0.55 and rad >= 2:
                    pygame.draw.circle(target, balance.COLOR_POISON_LIGHT, (bx, by), max(1, rad // 2))
        life = balance.POISON_DRIP_TIME
        while self.drips and now - self.drips[0][0] > life:
            self.drips.popleft()
        if not self.particles_enabled or not self.drips:
            return
        spd = balance.POISON_DRIP_SPEED
        n = balance.POISON_DRIP_COUNT
        spread = balance.POISON_DRIP_SPREAD
        offset = balance.POISON_DRIP_OFFSET
        r0 = balance.POISON_DRIP_RADIUS_PX
        for t0, x, y, ang in self.drips:
            f = (now - t0) / life
            if f < 0 or f > 1 or not vis.shows(x, y):
                continue
            for k in range(n):
                a = ang + (k - (n - 1) / 2) * spread
                dist = (offset + spd * life * f * (0.6 + 0.4 * ((k * 0.37) % 1.0))) * px
                dx = (x * px - cam.x) + math.cos(a) * dist
                dy = (y * px - cam.y) + math.sin(a) * dist
                rad = max(1, round(r0 * (1.0 - 0.65 * f)))
                color = balance.COLOR_POISON_LIGHT if k % 2 == 0 else balance.COLOR_POISON
                pygame.draw.circle(target, color, (dx, dy), rad)

    def _draw_creature_slows(self, target, cam, now: float, px: int, w: int, h: int) -> None:
        """Frost-white wisps at the feet of slowed creatures (Slow Bullets), like the player's."""
        if not self.particles_enabled:
            return
        vis = self.world.visibility
        n = balance.CREATURE_SLOW_WISPS
        period = balance.SLOW_WISP_PERIOD
        for c in self.world.creatures:
            if c.dead or getattr(c, "slow_now", 0.0) <= 0:
                continue
            cx, cy = c.x * px - cam.x, c.y * px - cam.y
            if not (-40 < cx < w + 40 and -40 < cy < h + 40) or c.in_closet or not vis.shows(c.x, c.y):
                continue
            for i in range(n):
                f = ((now / period) + i / n + c.id * 0.13) % 1.0
                a = i * _GOLDEN + c.id
                r = c.hitbox * px * (0.5 + 0.6 * f)
                pygame.draw.circle(target, balance.COLOR_SLOW_WISP,
                                   (cx + math.cos(a) * r, cy + math.sin(a) * r * 0.6 - f * px * 0.5),
                                   max(1, round(3 * (1 - f))))

    def _draw_pops(self, target, cam, now: float, px: int) -> None:
        life = balance.SHIELD_POP_TIME
        while self.pops and now - self.pops[0][0] > life:
            self.pops.popleft()
        color = balance.COLOR_ENERGY_SHIELD
        for t0, x, y, r in self.pops:
            f = (now - t0) / life
            if f < 0 or f > 1:
                continue
            cx, cy = x * px - cam.x, y * px - cam.y
            rad = r * balance.SHIELD_BUBBLE_SCALE * px * (1 + 0.4 * f)
            if f < 0.5:
                pygame.draw.circle(target, color, (cx, cy), rad, max(1, round(3 * (1 - f * 2))))
            if not self.particles_enabled:
                continue
            for k in range(balance.SHIELD_SHARD_COUNT):
                a = (k * _GOLDEN + t0) % (2 * math.pi)
                dist = rad + balance.SHIELD_SHARD_SPEED * px * life * f
                ex, ey = cx + math.cos(a) * dist, cy + math.sin(a) * dist
                size = max(1, round(4 * (1 - f)))
                pygame.draw.line(target, color, (ex, ey), (ex - math.cos(a + 0.6) * size * 2,
                                                           ey - math.sin(a + 0.6) * size * 2), 2)

    # ---- after the lighting (bright things) ------------------------------------------------------
    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        world = self.world
        px = balance.TILE_PX
        w, h = target.get_size()
        vis = world.visibility
        for pk in world.pickups:
            if not vis.shows(pk.x, pk.y):
                continue
            if pk.blinking(now) and (now % balance.MAX_AMMO_BLINK_PERIOD) < balance.MAX_AMMO_BLINK_PERIOD / 2:
                continue
            g = self.ammo_glow
            target.blit(g, (round(pk.x * px - cam.x) - g.get_width() // 2, round(pk.y * px - cam.y) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        blits = []
        for s in world.projectiles:
            sx, sy = s.x * px - cam.x, s.y * px - cam.y
            if not (-30 < sx < w + 30 and -30 < sy < h + 30) or not vis.shows(s.x, s.y):
                continue
            g = self.shot_glow
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            frames = self.shots.get(s.kind)
            if frames:
                ang = math.degrees(s.facing) + balance.ENEMY_SHOT_SPIN * s.state_time
                img = frames[round(ang / self.step) % self.n_angles]
                blits.append((img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
        if blits:
            target.fblits(blits)
        life = balance.ENEMY_SHOT_FADE_TIME
        while self.puffs and now - self.puffs[0][0] > life:
            self.puffs.popleft()
        if self.particles_enabled:
            for t0, x, y in self.puffs:
                f = (now - t0) / life
                if 0 <= f <= 1 and vis.shows(x, y):
                    pygame.draw.circle(target, balance.COLOR_ENEMY_SHOT, (x * px - cam.x, y * px - cam.y),
                                       max(1, round((0.2 + 0.4 * f) * px)), max(1, round(3 * (1 - f))))
        self._draw_splashes(target, cam, now, px)

    def _draw_splashes(self, target, cam, now: float, px: int) -> None:
        """Splasher flask shatter (doc 12 B7): purple splash ring out to SPLASHER_RADIUS + glass shards."""
        life = balance.SPLASH_RING_TIME
        while self.splashes and now - self.splashes[0][0] > life:
            self.splashes.popleft()
        if not self.splashes:
            return
        vis = self.world.visibility
        purple = balance.COLOR_ENEMY_SHOT
        glass = balance.COLOR_SPLASH_GLASS
        n = balance.SPLASH_SHARD_COUNT
        spd = balance.SPLASH_SHARD_SPEED
        ring_w = balance.SPLASH_RING_WIDTH_PX
        shard_len = balance.SPLASH_SHARD_LENGTH_PX
        drop_r = balance.SPLASH_DROP_RADIUS_PX
        for t0, x, y, radius in self.splashes:
            f = (now - t0) / life
            if f < 0 or f > 1 or not vis.shows(x, y):
                continue
            cx, cy = x * px - cam.x, y * px - cam.y
            r_cur = max(2, round(radius * px * (0.25 + 0.75 * (1.0 - (1.0 - f) ** 2))))
            width = max(1, round(ring_w * (1.0 - f)))
            pygame.draw.circle(target, purple, (cx, cy), r_cur, width)
            if f < 0.45:
                inner = max(2, round(r_cur * 0.55))
                pygame.draw.circle(target, glass, (cx, cy), inner, 1)
            if not self.particles_enabled:
                continue
            for k in range(n):
                a = (k * _GOLDEN + t0 * 3.1) % (2 * math.pi)
                dist = (0.25 * radius + spd * life * f * (0.55 + 0.45 * ((k * 0.41) % 1.0))) * px
                ex, ey = cx + math.cos(a) * dist, cy + math.sin(a) * dist
                if k % 3 == 0:
                    # Glass shard streak
                    seg = max(2, round(shard_len * (1.0 - f)))
                    pygame.draw.line(target, glass, (ex, ey),
                                     (ex - math.cos(a + 0.3) * seg, ey - math.sin(a + 0.3) * seg), 2)
                else:
                    # Purple liquid droplet
                    pygame.draw.circle(target, purple, (ex, ey), max(1, round(drop_r * (1.0 - 0.6 * f))))

    def draw_player_status(self, target: pygame.Surface, cam, now: float) -> None:
        """Status visuals on the player (doc 12 B7, no screen-edge tints): frost-white slow wisps & toxic-green poison bubbles."""
        p = self.world.player
        if p is None or p.dead or not self.particles_enabled:
            return
        px = balance.TILE_PX
        cx, cy = p.x * px - cam.x, p.y * px - cam.y
        if status.slow_of(p, now)[0] > 0:
            period = balance.SLOW_WISP_PERIOD
            n = balance.SLOW_WISP_COUNT
            for i in range(n):
                f = ((now / period) + i / n) % 1.0
                a = i * _GOLDEN
                r = p.hitbox * px * (0.5 + 0.6 * f)
                x = cx + math.cos(a) * r
                y = cy + math.sin(a) * r * 0.6 - f * px * 0.5
                size = max(1, round(3 * (1 - f)))
                pygame.draw.circle(target, balance.COLOR_SLOW_WISP, (x, y), size)
        if status.poisoned(p, now):
            period = balance.POISON_BUBBLE_PERIOD
            n = balance.POISON_BUBBLE_COUNT
            b_rad = balance.POISON_BUBBLE_RADIUS_PX
            rise = balance.POISON_BUBBLE_RISE
            for i in range(n):
                f = ((now / period) + i / n + 0.17) % 1.0
                a = i * _GOLDEN + 0.7
                r = p.hitbox * px * (0.35 + 0.55 * (1.0 - 0.3 * f))
                x = cx + math.cos(a) * r
                y = cy + math.sin(a) * r * 0.55 - f * px * rise
                size = max(2, round(b_rad * (1.0 - 0.45 * f)))
                pygame.draw.circle(target, balance.COLOR_POISON, (x, y), size)
                if size >= 2:
                    pygame.draw.circle(target, balance.COLOR_POISON_LIGHT, (x - 1, y - 1), max(1, size // 2))
        # Latching Hound drain tether (doc 12 B7): thin bright crimson line + moving drain bead on each drain tick
        for hound in self.world.latched_hounds.values():
            age = now - hound.last_drain
            if 0.0 <= age <= balance.HOUND_DRAIN_FLASH:
                f = age / balance.HOUND_DRAIN_FLASH
                hx, hy = hound.x * px - cam.x, hound.y * px - cam.y
                pygame.draw.line(target, balance.HOUND_DRAIN_COLOR, (cx, cy), (hx, hy), balance.HOUND_DRAIN_PX)
                bx, by = cx + (hx - cx) * f, cy + (hy - cy) * f
                pygame.draw.circle(target, balance.COLOR_HEART_HI, (round(bx), round(by)), 3)
