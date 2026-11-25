"""Room darkness + lighting (doc 12 A6, A7, B7; plan §2.3): reads the world, never changes it.

At load: one mask per room at TILE resolution (white where the tile -> rooms table puts that room, so walls,
furniture and closets belong to their room; a wall between two rooms is in both masks), a soft POOL image per
light kind at tile resolution and a HALO image per kind at world pixels, both in LIGHT_POOL_LEVELS brightness
steps, the fireflies' home spots, the Alchemy Lab's channel rects.

The light image (multiplied over the world with BLEND_MULT, 32-bit): the tiles around the view get the darkest
level; every room brighter than that gets its visibility level x its AMBIENT color (power off: dim and cool, on:
warmer and brighter, outdoor rooms: moonlight whatever the power) plus the pools of its lights (each x how lit it
is), clipped to the room by its mask, laid on with BLEND_RGB_MAX. The small image is smooth-scaled to world pixels
and cached on a LIGHT_CACHE_TILES grid with everything it was made from, so it is rebuilt only when the camera
crosses the grid, a room fades or the power wave runs. No per-pixel Python.

On top (additive, BLEND_RGB_ADD, only in rooms lit enough to show creatures): each light's flickering halo, dust
motes in lamp and chandelier light (power on), the Garden's fireflies. Under the creatures: the Alchemy Lab's
channels glowing amber with power (plain rect fills, pulsing). Last: the vignette (screen edges, always on).

`fx lights|vignette|mood off` (test mode) turns the parts off for comparisons; `reveal on` lights every room.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.systems import power as power_sys
from mortui.world import lights as lights_mod
from mortui.world import mapstate as ms


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Lighting:
    NAMES = ("TILE_PX", "LIGHT_CACHE_TILES", "ROOM_LIGHT_DARK", "LIGHT_KINDS", "LIGHT_POOL_COLOR", "LIGHT_POOL_LEVELS",
             "COLOR_LIGHT_HALO", "COLOR_DUST", "DUST_SIZE_PX", "COLOR_FIREFLY", "FIREFLY_GLOW_PX", "FIREFLY_COUNT",
             "FIREFLY_ROOMS", "CIRCUIT_GROOVE_PX", "CIRCUIT_GLOW_PX", "FLOOR_MATERIALS", "CIRCUIT_STUB_EVERY",
             "CIRCUIT_STUB_LENGTH", "LIGHT_OUTDOOR_ROOMS")

    def __init__(self, world):
        self.world = world
        self.state = world.map
        self.data = world.map.data
        self.letters = tuple(sorted(self.data.rooms))
        self.masks: dict[str, pygame.Surface] = {}
        self.bounds: dict[str, pygame.Rect] = {}
        self._key = None
        self._scaled: pygame.Surface | None = None
        self._small: pygame.Surface | None = None
        self._tmp: pygame.Surface | None = None
        self._vignette: pygame.Surface | None = None
        self.lights_on = True           # `fx lights`: ambient, pools, halos, circuits (off = slice 8 darkness only)
        self.vignette_on = True         # `fx vignette`
        self.mood_on = True             # `fx mood`: dust, fireflies, flicker
        self.rebuilds = 0               # how many times the light image was made (panels / tests)
        self.drawn = {"halos": 0, "motes": 0, "fireflies": 0, "circuits": 0}
        self.build_masks()
        self.load()

    # ---- load -----------------------------------------------------------------------------------------
    def build_masks(self) -> None:
        st = self.state
        w, h = st.width, st.height
        bufs = {r: bytearray(w * h * 4) for r in self.letters}
        boxes = {r: [w, h, -1, -1] for r in self.letters}
        white = b"\xff\xff\xff\xff"
        for i, rooms in enumerate(st.rooms):
            if not rooms:
                continue
            x, y = i % w, i // w
            for r in rooms:
                buf = bufs.get(r)
                if buf is None:
                    continue
                buf[i * 4:i * 4 + 4] = white
                b = boxes[r]
                b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)
        self.masks = {}
        self.bounds = {}
        for r in self.letters:
            surf = pygame.image.frombytes(bytes(bufs[r]), (w, h), "RGBA").convert()
            self.masks[r] = surf
            x0, y0, x1, y1 = boxes[r]
            self.bounds[r] = pygame.Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1) if x1 >= 0 else pygame.Rect(0, 0, 0, 0)
        self._key = None

    def load(self) -> None:
        """Everything the lights need, made now (never during play)."""
        self.lights = self.world.lights
        self.by_room = lights_mod.by_room(self.lights)
        self.outdoor = {r: lights_mod.outdoor(self.data, r) for r in self.letters}
        n = balance.LIGHT_POOL_LEVELS
        self.pools: dict[str, list[pygame.Surface]] = {}
        self.halos: dict[str, list[pygame.Surface]] = {}
        for kind, row in balance.LIGHT_KINDS.items():
            self.pools[kind] = [self._pool(row, (k + 1) / n) for k in range(n)]
            self.halos[kind] = [self._glow(row["halo_radius"] * balance.TILE_PX, balance.COLOR_LIGHT_HALO,
                                           row["halo"] / 255 * (k + 1) / n) for k in range(n)]
        d = balance.DUST_SIZE_PX
        self.motes = []
        for k in range(n):
            s = pygame.Surface((d, d))
            s.fill(tuple(round(c * (k + 1) / n) for c in balance.COLOR_DUST))
            self.motes.append(s.convert())
        self.flies = [self._glow(balance.FIREFLY_GLOW_PX, balance.COLOR_FIREFLY, (k + 1) / n) for k in range(n)]
        self.fireflies = self._fireflies()
        self.circuit_rects = self._circuit_rects()
        self._key = None

    def _pool(self, row: dict, k: float) -> pygame.Surface:
        """Tile-resolution pool: brightest at the light, smooth to 0 at its radius."""
        rad = max(1, math.ceil(row["radius"]))
        size = 2 * rad + 1
        surf = pygame.Surface((size, size), 0, 32)
        surf.fill((0, 0, 0))
        top = row["pool"] * k * 255
        cr, cg, cb = balance.LIGHT_POOL_COLOR
        for y in range(size):
            for x in range(size):
                d = math.hypot(x - rad, y - rad) / row["radius"]
                if d < 1:
                    v = top * (1 - d) ** 2
                    surf.set_at((x, y), (round(v * cr), round(v * cg), round(v * cb)))
        return surf

    @staticmethod
    def _glow(radius: float, color, k: float) -> pygame.Surface:
        """An additive round glow (RGB on black) of `radius` px."""
        rad = max(1, round(radius))
        surf = pygame.Surface((rad * 2, rad * 2))
        surf.fill((0, 0, 0))
        for i in range(rad, 0, -1):
            f = (1 - i / rad) ** 1.5 * k
            pygame.draw.circle(surf, tuple(round(c * f) for c in color), (rad, rad), i)
        return surf.convert()

    def _fireflies(self) -> list[tuple]:
        """(room, home x, home y, n) per firefly: homes spread over the room's floor, fixed by hashes."""
        st = self.state
        out = []
        names = {self.data.room_name(r): r for r in self.letters}
        for name in balance.FIREFLY_ROOMS:
            room = names.get(name)
            if room is None:
                continue
            tiles = [i for i, rooms in enumerate(st.rooms) if rooms == (room,) and st.kinds[i] == ms.FLOOR]
            if not tiles:
                continue
            for n in range(balance.FIREFLY_COUNT):
                i = tiles[int(lights_mod.hashed(n, 11) * len(tiles)) % len(tiles)]
                out.append((room, i % st.width + 0.5, i // st.width + 0.5, n))
        return out

    def _circuit_rects(self) -> list[tuple[str, pygame.Rect, pygame.Rect]]:
        """(room, core rect, glow rect) in world px for every channel run over floor (not under furniture)."""
        st = self.state
        px = balance.TILE_PX
        core, glow = balance.CIRCUIT_GROOVE_PX, balance.CIRCUIT_GLOW_PX
        out = []
        for (ax, ay), (bx, by) in lights_mod.circuits(st):
            x0, y0, x1, y1 = math.floor(ax), math.floor(ay), math.floor(bx), math.floor(by)
            dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
            n = max(abs(x1 - x0), abs(y1 - y0))
            run: list[int] = []                 # steps k along the segment whose tiles are open floor
            for k in range(n + 2):
                if k <= n and st.kind(x0 + dx * k, y0 + dy * k) in (ms.FLOOR, ms.DOOR_OPEN):
                    run.append(k)
                    continue
                if run:
                    k0, k1 = run[0], run[-1]
                    # A run ends at the tile edge where furniture covers the channel, at the tile center (+ half
                    # the width, so bends join) where the segment itself ends.
                    e0 = core / 2 if k0 == 0 else px / 2
                    e1 = core / 2 if k1 == n else px / 2
                    c0 = ((x0 + dx * k0 + 0.5) * px, (y0 + dy * k0 + 0.5) * px)
                    if dx:
                        left = c0[0] - e0 if dx > 0 else c0[0] - (k1 - k0) * px - e1
                        length = (k1 - k0) * px + e0 + e1
                        r = pygame.Rect(round(left), round(c0[1] - core / 2), round(length), core)
                        g = r.inflate(0, glow - core)
                    else:
                        top = c0[1] - e0 if dy > 0 else c0[1] - (k1 - k0) * px - e1
                        length = (k1 - k0) * px + e0 + e1
                        r = pygame.Rect(round(c0[0] - core / 2), round(top), core, round(length))
                        g = r.inflate(glow - core, 0)
                    rooms = st.rooms_at(x0 + dx * k0, y0 + dy * k0)
                    out.append((rooms[0] if rooms else None, r, g))
                    run = []
        return out

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES) or any(n.startswith("ROOM_LIGHT") for n in changed):
            self.load()
        if any(n.startswith("VIGNETTE") for n in changed):
            self._vignette = None
        if any(n.startswith("LIGHT_") or n.startswith("POWER_") for n in changed):
            self._key = None

    # ---- what the power and the room do to a light ---------------------------------------------------
    def room_power(self, room: str | None, now: float) -> float:
        return power_sys.room_level(self.world.power, room, now)

    def ambient(self, room: str, now: float) -> tuple[float, float, float]:
        if not self.lights_on:
            return (1.0, 1.0, 1.0)
        if self.outdoor.get(room):
            return balance.LIGHT_AMBIENT_MOON
        k = self.room_power(room, now)
        off, on = balance.LIGHT_AMBIENT_OFF, balance.LIGHT_AMBIENT_ON
        return tuple(a + (b - a) * k for a, b in zip(off, on))

    def light_power(self, li, now: float) -> float:
        """How lit a light is, 0..1: its kind's `off` level with the power off, 1 with it on."""
        return lights_mod.lit(li, self.room_power(li.room, now))

    def _step(self, k: float) -> int:
        """0 (dark) .. LIGHT_POOL_LEVELS."""
        n = balance.LIGHT_POOL_LEVELS
        return max(0, min(n, round(k * n)))

    # ---- the light image (multiplied) -----------------------------------------------------------------
    def draw(self, target: pygame.Surface, cam, vis) -> None:
        now = self.world.time
        px = balance.TILE_PX
        g = balance.LIGHT_CACHE_TILES
        tx0 = (math.floor(cam.x / px) // g - 1) * g
        ty0 = (math.floor(cam.y / px) // g - 1) * g
        tx1 = (math.ceil((cam.x + cam.w) / px) // g + 2) * g
        ty1 = (math.ceil((cam.y + cam.h) / px) // g + 2) * g
        region = pygame.Rect(tx0, ty0, tx1 - tx0, ty1 - ty0)
        dark = max(0, min(255, round(balance.ROOM_LIGHT_DARK * 255)))
        cols = []
        pools = []
        for r in self.letters:
            v = vis.level(r)
            amb = self.ambient(r, now)
            col = tuple(max(0, min(255, round(v * a * 255))) for a in amb)
            cols.append(col)
            if self.lights_on and max(col) > dark:
                for li in self.by_room.get(r, ()):
                    rad = math.ceil(li.stats()["radius"])
                    if region.inflate(2 * rad, 2 * rad).collidepoint(li.tx, li.ty):
                        s = self._step(v * self.light_power(li, now))
                        if s:
                            pools.append((r, li, s))
        key = (tx0, ty0, tx1, ty1, dark, tuple(cols), tuple((li.id, s) for _r, li, s in pools))
        if key != self._key or self._scaled is None:
            self._build(region, cols, pools, dark)
            self._key = key
        target.blit(self._scaled, (tx0 * px - round(cam.x), ty0 * px - round(cam.y)), special_flags=pygame.BLEND_MULT)

    def _build(self, region: pygame.Rect, cols, pools, dark: int) -> None:
        px = balance.TILE_PX
        tx0, ty0, tw, th = region
        if self._small is None or self._small.get_size() != (tw, th):
            self._small = pygame.Surface((tw, th), 0, 32)
            self._tmp = pygame.Surface((tw, th), 0, 32)
        small, tmp = self._small, self._tmp
        small.fill((dark, dark, dark))
        by_room: dict[str, list] = {}
        for r, li, s in pools:
            by_room.setdefault(r, []).append((li, s))
        for r, col in zip(self.letters, cols):
            if max(col) <= dark or not self.bounds[r].colliderect(region):
                continue
            src = region.clip(self.masks[r].get_rect())
            if src.w <= 0 or src.h <= 0:
                continue
            tmp.fill((0, 0, 0))
            tmp.blit(self.masks[r], (src.x - tx0, src.y - ty0), area=src)
            if col != (255, 255, 255):
                tmp.fill(col, special_flags=pygame.BLEND_MULT)
            mine = by_room.get(r)
            if mine:
                for li, s in mine:
                    img = self.pools[li.kind if li.kind in self.pools else "candle"][s - 1]
                    rad = img.get_width() // 2
                    tmp.blit(img, (li.tx - tx0 - rad, li.ty - ty0 - rad), special_flags=pygame.BLEND_RGB_ADD)
                tmp.blit(self.masks[r], (src.x - tx0, src.y - ty0), area=src, special_flags=pygame.BLEND_MULT)
            small.blit(tmp, (0, 0), special_flags=pygame.BLEND_RGB_MAX)
        size = (tw * px, th * px)
        if self._scaled is None or self._scaled.get_size() != size:
            self._scaled = pygame.Surface(size, 0, 32)
        pygame.transform.smoothscale(small, size, self._scaled)
        self.rebuilds += 1

    # ---- additive parts -----------------------------------------------------------------------------
    def draw_circuits(self, target: pygame.Surface, cam) -> None:
        """The Alchemy Lab's channels glowing amber with power (under the creatures; the light image darkens them
        with their room)."""
        self.drawn["circuits"] = 0
        if not self.lights_on or not self.circuit_rects:
            return
        now = self.world.time
        lo, hi, rate = balance.CIRCUIT_PULSE
        pulse = lo + (hi - lo) * (0.5 + 0.5 * math.sin(math.tau * rate * now)) if self.mood_on else hi
        ox, oy = round(cam.x), round(cam.y)
        view = pygame.Rect(ox, oy, cam.w, cam.h)
        levels: dict = {}
        for room, core, glow in self.circuit_rects:
            if not glow.colliderect(view):
                continue
            k = levels.get(room)
            if k is None:
                k = levels[room] = self.room_power(room, now) * pulse
            if k <= 0:
                continue
            c = balance.COLOR_CIRCUIT_ON
            ga = balance.CIRCUIT_GLOW_ALPHA
            target.fill(tuple(round(v * k * ga) for v in c), glow.move(-ox, -oy), special_flags=pygame.BLEND_RGB_ADD)
            target.fill(tuple(round(v * k) for v in c), core.move(-ox, -oy), special_flags=pygame.BLEND_RGB_ADD)
            self.drawn["circuits"] += 1

    def draw_glows(self, target: pygame.Surface, cam, vis) -> None:
        """Halos on the lights, dust motes in their light, fireflies (after the light image)."""
        for k in self.drawn:
            if k != "circuits":
                self.drawn[k] = 0
        if not self.lights_on:
            return
        now = self.world.time
        px = balance.TILE_PX
        ox, oy = cam.x, cam.y
        w, h = target.get_size()
        show = balance.ROOM_LIGHT_CREATURE_MIN
        n = balance.LIGHT_POOL_LEVELS
        blits = []
        for li in self.lights:
            if li.room is None:
                continue
            row = li.stats()
            reach = max(row["halo_radius"], row["radius"] * balance.DUST_SPREAD) * px
            sx, sy = li.x * px - ox, li.y * px - oy
            if not (-reach < sx < w + reach and -reach < sy < h + reach):
                continue
            lv = vis.level(li.room)
            if lv < show:
                continue
            power = self.light_power(li, now)
            if power <= 0:
                continue
            fl = lights_mod.flicker(li.id, now, row["flicker"]) if self.mood_on else 1.0
            s = self._step(lv * power * fl)
            if s:
                img = self.halos.get(li.kind, self.halos["candle"])[s - 1]
                blits.append((img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
                self.drawn["halos"] += 1
            if self.mood_on and row["dust"] and power > 0.5:
                spread = row["radius"] * balance.DUST_SPREAD * px
                for m in range(row["dust"]):
                    a = lights_mod.hashed(li.id * 31 + m, 1)
                    b = lights_mod.hashed(li.id * 31 + m, 2)
                    c = lights_mod.hashed(li.id * 31 + m, 3)
                    t = now * balance.DUST_SPEED
                    mx = sx + math.cos(t * (0.6 + a) + a * math.tau) * spread * (0.3 + 0.7 * b)
                    my = sy + math.sin(t * (0.5 + c) + c * math.tau) * spread * (0.3 + 0.7 * a)
                    tw = 0.5 + 0.5 * math.sin(now * (0.8 + b) + b * math.tau)
                    ms_ = round(lv * power * tw * n)
                    if ms_ > 0:
                        blits.append((self.motes[min(n, ms_) - 1], (round(mx), round(my))))
                        self.drawn["motes"] += 1
        if self.mood_on:
            for room, hx, hy, k in self.fireflies:
                lv = vis.level(room)
                if lv < show:
                    continue
                t = now * balance.FIREFLY_SPEED
                a, b, c = lights_mod.hashed(k, 21), lights_mod.hashed(k, 22), lights_mod.hashed(k, 23)
                fx = (hx + math.sin(t * (0.7 + a) + a * math.tau) * balance.FIREFLY_WANDER) * px - ox
                fy = (hy + math.sin(t * (0.6 + b) + b * math.tau) * balance.FIREFLY_WANDER) * px - oy
                if not (-20 < fx < w + 20 and -20 < fy < h + 20):
                    continue
                blink = max(0.0, math.sin(math.tau * (now / balance.FIREFLY_BLINK + c))) ** 2
                s = self._step(lv * blink)
                if s:
                    img = self.flies[s - 1]
                    blits.append((img, (round(fx) - img.get_width() // 2, round(fy) - img.get_height() // 2)))
                    self.drawn["fireflies"] += 1
        if blits:
            target.fblits(blits, pygame.BLEND_RGB_ADD)

    # ---- vignette -----------------------------------------------------------------------------------
    def draw_vignette(self, target: pygame.Surface) -> None:
        if not self.vignette_on or balance.VIGNETTE_EDGE >= 1:
            return
        size = target.get_size()
        if self._vignette is None or self._vignette.get_size() != size:
            self._vignette = self._make_vignette(size)
        target.blit(self._vignette, (0, 0), special_flags=pygame.BLEND_MULT)

    @staticmethod
    def _make_vignette(size) -> pygame.Surface:
        gw, gh = balance.VIGNETTE_GRID
        small = pygame.Surface((gw, gh), 0, 32)
        start, edge = balance.VIGNETTE_START, balance.VIGNETTE_EDGE
        for y in range(gh):
            for x in range(gw):
                d = math.hypot(x / (gw - 1) - 0.5, y / (gh - 1) - 0.5) / math.hypot(0.5, 0.5)
                f = 1 - (1 - edge) * _smooth((d - start) / (1 - start))
                v = round(255 * f)
                small.set_at((x, y), (v, v, v))
        out = pygame.Surface(size, 0, 32)
        pygame.transform.smoothscale(small, size, out)
        return out

    def debug_info(self) -> dict:
        ps = self.world.power
        return {"power": ("on" if ps.on else "off") + " (look only)", "lights": len(self.lights),
                "drawn": ", ".join(f"{k} {v}" for k, v in self.drawn.items()), "image rebuilds": self.rebuilds,
                "parts": ", ".join(f"{n} {'on' if on else 'off'}" for n, on in
                                   (("lights", self.lights_on), ("vignette", self.vignette_on), ("mood", self.mood_on)))}
