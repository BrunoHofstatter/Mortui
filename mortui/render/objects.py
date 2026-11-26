"""Doors, Ballroom gates and armor stands (doc 12 B5). Reads the world and "map" events; never changes anything.

- Door: two wooden halves (SVG door_half, hinge at its left end) fill the 5-tile gap. Bought: both swing
  open around their hinges INTO the room on the far side from the buyer (DOOR_OPEN_TIME, DOOR_OPEN_ANGLE)
  and stay open. A door that opened before this look existed (a scenario's `door all open`) is drawn open.
- Gate: two iron halves (SVG gate_half, half medallion at the middle) that slide into the walls when it opens
  (GATE_OPEN_TIME, clipped to the footprint) and slam shut at once.
- Armor stand: a round wooden stand (armor_stand) with its piece on top (armor_<piece>_<tier>).
- Lucky chest (slice 17): wooden chest (lucky_chest); locked = dull + chains and padlock (lucky_chest_chains);
  rolling / waiting = lid open (lucky_chest_open) with weapon icons cycling above it, then the rolled weapon
  floating with a shrinking timer ring, flickering over the last CHEST_EXPIRE_FLICKER s. When it moves, chains
  drop onto the old chest and fall off the new one (CHEST_CHAIN_TIME).
- Power switch (slice 18): only the chosen spot (the others are empty floor): an iron breaker box, lever down
  (power_switch) or up with amber bulbs (power_switch_on); pulling it crossfades over POWER_LEVER_TIME, sparks fly
  and the bulbs glow (after the lighting, draw_bright).
- Clue note (slice 19): a folded yellowed sheet (clue_note) on its spot, faded in / out with the note's alpha
  (systems/clue.py: range + line of sight); a soft gold glow while E can pick it up (after the lighting).
- Gold glow (doc 12 A5) on what E would use right now (a door, a stand or the active chest in range), pulsing.
Every image is rasterized and rotated at load (5-degree steps), never during play.
"""

from __future__ import annotations

import math

import pygame

import balance

_STEP = 5            # rotation cache step (degrees), plan §2.3


def _ease_out(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return 1 - (1 - k) * (1 - k)


def _outlined(img: pygame.Surface) -> pygame.Surface:
    """The icon with a light outline (made once at load from its mask): dark metal guns read on any floor."""
    n = balance.CHEST_ICON_OUTLINE_PX
    w, h = img.get_size()
    out = pygame.Surface((w + 2 * n, h + 2 * n), pygame.SRCALPHA)
    sil = pygame.mask.from_surface(img).to_surface(setcolor=(*balance.COLOR_CHEST_ICON_OUTLINE, 255),
                                                   unsetcolor=(0, 0, 0, 0))
    for dx in range(-n, n + 1):
        for dy in range(-n, n + 1):
            if dx * dx + dy * dy <= n * n:
                out.blit(sil, (n + dx, n + dy))
    out.blit(img, (n, n))
    return out.convert_alpha()


def _additive_glow(radius_px: float, alpha: int, color) -> pygame.Surface:
    """A soft round glow for BLEND_RGB_ADD (black adds nothing), made once at load."""
    gr = max(2, round(radius_px))
    glow = pygame.Surface((gr * 2, gr * 2))
    glow.fill((0, 0, 0))
    for i in range(gr, 0, -1):
        k = alpha / 255 * (1 - i / gr) ** 0.8
        pygame.draw.circle(glow, tuple(round(c * k) for c in color), (gr, gr), i)
    return glow.convert()


class ObjectLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "DOOR_THICKNESS", "GATE_THICKNESS", "ARMOR_STAND_SIZE", "ARMOR_PIECE_SIZE",
             "COLOR_INTERACT_GLOW", "INTERACT_GLOW_PX", "CHEST_ICON_SIZE", "CHEST_LOCKED_TINT", "CHEST_GLOW_RADIUS",
             "COLOR_CHEST_GLOW", "WEAPONS", "CHEST_NEVER", "CHEST_ICON_OUTLINE_PX",
             "COLOR_CHEST_ICON_OUTLINE", "CHEST_GLOW_ALPHA", "POWER_SWITCH_SIZE", "POWER_BULB_GLOW_RADIUS",
             "POWER_BULB_GLOW_ALPHA", "COLOR_POWER_BULB", "CLUE_NOTE_SIZE", "CLUE_GLOW_RADIUS", "CLUE_GLOW_ALPHA",
             "COLOR_CLUE_GLOW")
    GLOW_LEVELS = 4                          # the note's glow follows its fade in this many steps

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.opened: dict[int, tuple[float, int]] = {}     # door id -> (game time it opened, side it swings into)
        self.door_rot: dict[tuple[int, int], pygame.Surface] = {}   # (length px, angle) -> rotated half
        self.gate_imgs: dict[tuple, pygame.Surface] = {}       # (length px, vertical, mirrored) -> half
        self.stands: dict[int, tuple[pygame.Surface, pygame.Surface]] = {}
        self.glows: dict[tuple, pygame.Surface] = {}
        self.chest_imgs: dict[int, dict[str, pygame.Surface]] = {}   # chest id -> closed / open / locked / chains
        self.chest_icons: dict[str, pygame.Surface] = {}
        self.chest_glow: pygame.Surface | None = None
        self.switch_imgs: dict[str, pygame.Surface] = {}
        self.bulb_glow: pygame.Surface | None = None
        self.note_img: pygame.Surface | None = None
        self.note_glows: list[pygame.Surface] = []
        self.load()

    # ---- loading ------------------------------------------------------------------------------------
    def load(self) -> None:
        px = balance.TILE_PX
        state = self.world.map
        self.door_rot = {}
        lengths = sorted({max(obj.size) for obj in state.doors.values() if obj.type == "door"})
        for length in lengths:
            half_px = max(1, round(length / 2 * px))
            base = self.assets.image("door_half", (half_px, max(1, round(balance.DOOR_THICKNESS * px))))
            for a in range(0, 360, _STEP):
                self.door_rot[(half_px, a)] = pygame.transform.rotate(base, a)
        self.gate_imgs = {}
        for obj in state.doors.values():
            if obj.type != "gate":
                continue
            half_px = max(1, round(max(obj.size) / 2 * px))
            base = self.assets.image("gate_half", (half_px, max(1, round(balance.GATE_THICKNESS * px))))
            for mirrored in (False, True):
                img = pygame.transform.flip(base, True, False) if mirrored else base
                self.gate_imgs[(half_px, False, mirrored)] = img
                self.gate_imgs[(half_px, True, mirrored)] = pygame.transform.rotate(img, -90)
        self.stands = {}
        stand = max(1, round(balance.ARMOR_STAND_SIZE * px))
        piece = max(1, round(balance.ARMOR_PIECE_SIZE * px))
        for sid, obj in self.world.armor_stations.items():
            self.stands[sid] = (self.assets.image("armor_stand", (stand, stand)),
                                self.assets.image(f"armor_{obj.props['piece']}_{obj.props['tier']}", (piece, piece)))
        self._load_chests()
        self._load_switch()
        size = max(1, round(balance.CLUE_NOTE_SIZE * px))
        self.note_img = self.assets.image("clue_note", (size, size))
        n = self.GLOW_LEVELS
        self.note_glows = [_additive_glow(balance.CLUE_GLOW_RADIUS * px, round(balance.CLUE_GLOW_ALPHA * (i + 1) / n),
                                          balance.COLOR_CLUE_GLOW) for i in range(n)]
        self.glows = {}
        for did, obj in state.doors.items():
            if obj.type == "door":
                self._glow_rect(obj)
        if self.world.armor_stations:
            self._glow_ring()
        for obj in self.world.chests.values():
            self._glow_rect(obj)
        for obj in self.world.power.switches.values():
            self._glow_rect(obj)
        for obj in self.world.perk_stations.values():
            self._glow_rect(obj)

    def _load_switch(self) -> None:
        px = balance.TILE_PX
        size = max(1, round(balance.POWER_SWITCH_SIZE * px))
        self.switch_imgs = {"off": self.assets.image("power_switch", (size, size)),
                            "on": self.assets.image("power_switch_on", (size, size))}
        self.bulb_glow = _additive_glow(balance.POWER_BULB_GLOW_RADIUS * px, balance.POWER_BULB_GLOW_ALPHA,
                                        balance.COLOR_POWER_BULB)

    def _load_chests(self) -> None:
        from mortui.systems import chest as chest_sys
        px = balance.TILE_PX
        self.chest_imgs = {}
        for cid, obj in self.world.chests.items():
            _x, _y, w, h = obj.rect
            turned = obj.rot % 2 == 1                # the SVGs are drawn 3 x 2 (front = bottom edge)
            size = (round(h * px), round(w * px)) if turned else (round(w * px), round(h * px))
            imgs = {}
            for name, look in (("closed", "lucky_chest"), ("open", "lucky_chest_open"),
                               ("chains", "lucky_chest_chains")):
                img = self.assets.image(look, size)
                imgs[name] = pygame.transform.rotate(img, -90 * (obj.rot % 4)) if obj.rot % 4 else img
            locked = imgs["closed"].copy()
            locked.fill((*balance.CHEST_LOCKED_TINT, 255), special_flags=pygame.BLEND_RGBA_MULT)
            imgs["locked"] = locked
            self.chest_imgs[cid] = imgs
        iw, ih = balance.CHEST_ICON_SIZE
        self.chest_icons = {k: _outlined(self.assets.image(f"{k}_icon", (round(iw * px), round(ih * px))))
                            for k in chest_sys.pool_all()}
        self.chest_glow = _additive_glow(balance.CHEST_GLOW_RADIUS * px, balance.CHEST_GLOW_ALPHA,
                                         balance.COLOR_CHEST_GLOW)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "map" and d.get("what") == "door" and "open" in d:
            if d["open"]:
                self.opened[d["door"]] = (ev.time, 1 - d.get("side", 0))
            else:
                self.opened.pop(d["door"], None)

    # ---- drawing ------------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface, cam, now: float, focus=None) -> None:
        """Every door, gate and stand on screen; `focus` = interact.target (the glow)."""
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        state = self.world.map
        reach = 3 * px
        for did, obj in state.doors.items():
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            if not r.inflate(reach * 2, reach * 2).colliderect(view):
                continue
            if obj.type == "gate":
                self._draw_gate(target, view, obj, state.door_open[did], now)
            else:
                self._draw_door(target, view, obj, state.door_open[did], now)
        for sid, obj in self.world.armor_stations.items():
            x, y, w, h = obj.rect
            if not pygame.Rect(x * px, y * px, w * px, h * px).colliderect(view):
                continue
            stand, piece = self.stands[sid]
            cx, cy = obj.center
            c = (round(cx * px) - view.x, round(cy * px) - view.y)
            target.blit(stand, stand.get_rect(center=c))
            target.blit(piece, piece.get_rect(center=c))
        self._draw_chests(target, view, now)
        self._draw_switch(target, view, now)
        self._draw_notes(target, view)
        if focus is not None:
            self._draw_glow(target, view, focus, now)

    def _draw_door(self, target, view, obj, is_open: bool, now: float) -> None:
        px = balance.TILE_PX
        length = max(obj.size)
        half_px = max(1, round(length / 2 * px))
        x, y, _w, _h = obj.rect
        horizontal = obj.rot % 2 == 0
        u = (1.0, 0.0) if horizontal else (0.0, 1.0)
        n = (0.0, 1.0) if horizontal else (1.0, 0.0)
        theta = 0.0
        into = 1
        if is_open:
            t0, into = self.opened.get(obj.id, (None, 1))
            k = 1.0 if t0 is None else _ease_out((now - t0) / balance.DOOR_OPEN_TIME)
            theta = math.radians(balance.DOOR_OPEN_ANGLE) * k
        s = 1.0 if into == 1 else -1.0
        # Hinges at both ends, on the footprint's middle line.
        a = (x + n[0] * 0.5, y + n[1] * 0.5)
        b = (a[0] + u[0] * length, a[1] + u[1] * length)
        half = length / 2
        for hinge, sign in ((a, 1.0), (b, -1.0)):
            dx = sign * u[0] * math.cos(theta) + s * n[0] * math.sin(theta)
            dy = sign * u[1] * math.cos(theta) + s * n[1] * math.sin(theta)
            cx, cy = hinge[0] + dx * half / 2, hinge[1] + dy * half / 2
            deg = -math.degrees(math.atan2(dy, dx))
            step = round(deg / _STEP) * _STEP % 360
            img = self.door_rot.get((half_px, step))
            if img is None:
                continue
            target.blit(img, img.get_rect(center=(round(cx * px) - view.x, round(cy * px) - view.y)))

    def _draw_gate(self, target, view, obj, is_open: bool, now: float) -> None:
        px = balance.TILE_PX
        length = max(obj.size)
        half_px = max(1, round(length / 2 * px))
        k = 0.0
        if is_open:
            t0, _into = self.opened.get(obj.id, (None, 1))
            k = 1.0 if t0 is None else min(1.0, max(0.0, (now - t0) / balance.GATE_OPEN_TIME))
            if k >= 1.0:
                return
        x, y, w, h = obj.rect
        vertical = obj.rot % 2 == 1
        foot = pygame.Rect(x * px - view.x, y * px - view.y, w * px, h * px)
        clip = target.get_clip()
        target.set_clip(foot.clip(clip) if clip else foot)
        shift = round(k * half_px)
        for mirrored in (False, True):
            img = self.gate_imgs.get((half_px, vertical, mirrored))
            if img is None:
                continue
            r = img.get_rect()
            off = -shift if not mirrored else shift
            if vertical:
                r.centerx = foot.centerx
                r.top = foot.top + (half_px if mirrored else 0) + off
            else:
                r.centery = foot.centery
                r.left = foot.left + (half_px if mirrored else 0) + off
            target.blit(img, r)
        target.set_clip(clip)

    # ---- the power switch ---------------------------------------------------------------------------
    def _switch_k(self, now: float) -> float:
        """0 = lever down (off) .. 1 = up (on); the pull crossfades over POWER_LEVER_TIME."""
        ps = self.world.power
        if not ps.on:
            return 0.0
        if ps.pulled_at is None or balance.POWER_LEVER_TIME <= 0:
            return 1.0
        return min(1.0, max(0.0, (now - ps.pulled_at) / balance.POWER_LEVER_TIME))

    def _draw_switch(self, target, view, now: float) -> None:
        from mortui.systems import power as power_sys
        obj = power_sys.switch_obj(self.world)
        if obj is None or not self.switch_imgs:
            return
        px = balance.TILE_PX
        cx, cy = obj.center
        c = (round(cx * px) - view.x, round(cy * px) - view.y)
        off, on = self.switch_imgs["off"], self.switch_imgs["on"]
        r = off.get_rect(center=c)
        if not r.colliderect(target.get_rect()):
            return
        k = self._switch_k(now)
        if k <= 0:
            target.blit(off, r)
        elif k >= 1:
            target.blit(on, r)
        else:
            target.blit(off, r)
            on.set_alpha(round(255 * k))
            target.blit(on, r)
            on.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def draw_switch_bright(self, target: pygame.Surface, cam, now: float) -> None:
        """After the lighting: the lit bulbs glow and the sparks of the pull fly (only while its room shows)."""
        from mortui.systems import power as power_sys
        ps = self.world.power
        obj = power_sys.switch_obj(self.world)
        k = self._switch_k(now)
        if obj is None or k <= 0 or self.bulb_glow is None:
            return
        vis = self.world.visibility
        if not (vis.reveal or vis.object_visible(obj.id)):
            return
        px = balance.TILE_PX
        cx, cy = obj.center
        w, h = target.get_size()
        sx, sy = cx * px - cam.x, cy * px - cam.y
        if not (-4 * px < sx < w + 4 * px and -4 * px < sy < h + 4 * px):
            return
        for bx, by in balance.POWER_BULBS:
            target.blit(self.bulb_glow, self.bulb_glow.get_rect(center=(round(sx + bx * px), round(sy + by * px))),
                        special_flags=pygame.BLEND_RGB_ADD)
        if ps.pulled_at is None:
            return
        age = now - ps.pulled_at
        if not 0 <= age < balance.POWER_SPARK_TIME:
            return
        f = age / balance.POWER_SPARK_TIME
        n = balance.POWER_SPARK_COUNT
        reach = balance.POWER_SPARK_SPEED * age * px
        length = balance.SPARK_LENGTH * px * (1 - f)
        for i in range(n):
            a = 2 * math.pi * i / n + 0.37 * math.sin(i * 2.4)      # fixed fan, no random
            x0, y0 = sx + math.cos(a) * reach, sy + math.sin(a) * reach
            pygame.draw.line(target, balance.COLOR_POWER_SPARK, (x0, y0),
                             (x0 + math.cos(a) * length, y0 + math.sin(a) * length), 2)

    # ---- the clue note -------------------------------------------------------------------------------
    def _draw_notes(self, target, view) -> None:
        img = self.note_img
        if img is None:
            return
        px = balance.TILE_PX
        for n in self.world.clue.notes.values():
            if not n.alive or n.alpha <= 0.0:
                continue
            c = (round(n.x * px) - view.x, round(n.y * px) - view.y)
            r = img.get_rect(center=c)
            if not r.colliderect(target.get_rect()):
                continue
            if n.alpha >= 1.0:
                target.blit(img, r)
            else:
                img.set_alpha(round(255 * n.alpha))
                target.blit(img, r)
                img.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def draw_clue_bright(self, target: pygame.Surface, cam, now: float, focus) -> None:
        """After the lighting: the soft gold glow of a note E can pick up now, pulsing, following its fade."""
        if focus is None or focus[0] != "clue" or not self.note_glows:
            return
        n = self.world.clue.notes.get(focus[1])
        if n is None or not n.alive or n.alpha <= 0:
            return
        px = balance.TILE_PX
        k = 0.5 + 0.5 * math.sin(now * balance.INTERACT_GLOW_PULSE * 2 * math.pi)
        level = n.alpha * (0.6 + 0.4 * k)
        glow = self.note_glows[max(0, min(len(self.note_glows) - 1, round(level * len(self.note_glows)) - 1))]
        target.blit(glow, glow.get_rect(center=(round(n.x * px - cam.x), round(n.y * px - cam.y))),
                    special_flags=pygame.BLEND_RGB_ADD)

    # ---- the lucky chest ----------------------------------------------------------------------------
    def _draw_chests(self, target, view, now: float) -> None:
        px = balance.TILE_PX
        st = self.world.chest
        moved = st.moved_from
        lift = balance.CHEST_ICON_LIFT * px
        for cid, obj in self.world.chests.items():
            x, y, w, h = obj.rect
            area = pygame.Rect(x * px, y * px, w * px, h * px)
            if not area.inflate(round(lift * 2), round(lift * 2 + px * 2)).colliderect(view):
                continue
            imgs = self.chest_imgs.get(cid)
            if imgs is None:
                continue
            cx, cy = obj.center
            c = (round(cx * px) - view.x, round(cy * px) - view.y)
            active = cid == st.active
            if active:
                body = imgs["open"] if st.phase in ("rolling", "waiting") else imgs["closed"]
            else:
                body = imgs["locked"]
            target.blit(body, body.get_rect(center=c))
            chains = imgs["chains"]
            k = 1.0
            if moved is not None and balance.CHEST_CHAIN_TIME > 0:
                k = min(1.0, max(0.0, (now - moved[1]) / balance.CHEST_CHAIN_TIME))
            if not active:
                if moved is not None and cid == moved[0] and k < 1.0:      # chains drop onto the old chest
                    off = -round((1 - _ease_out(k)) * balance.CHEST_CHAIN_DROP * px)
                    chains.set_alpha(round(255 * k))
                    target.blit(chains, chains.get_rect(center=(c[0], c[1] + off)))
                    chains.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)
                else:
                    target.blit(chains, chains.get_rect(center=c))
            elif moved is not None and k < 1.0 and moved[0] != cid:       # ... and fall off the new one
                off = round(_ease_out(k) * balance.CHEST_CHAIN_DROP * px)
                chains.set_alpha(round(255 * (1 - k)))
                target.blit(chains, chains.get_rect(center=(c[0], c[1] + off)))
                chains.set_alpha(255)

    def draw_bright(self, target: pygame.Surface, cam, now: float) -> None:
        """After the lighting: the rolled weapon above the active chest (cycling icons, then the floating weapon
        with its timer ring) stays bright, like the Max Ammo glow. Only while the chest's room is visible."""
        st = self.world.chest
        if st.active is None or st.phase not in ("rolling", "waiting"):
            return
        if not (self.world.visibility.reveal or self.world.visibility.object_visible(st.active)):
            return
        obj = self.world.chests.get(st.active)
        if obj is None:
            return
        px = balance.TILE_PX
        cx, cy = obj.center
        c = (round(cx * px - cam.x), round(cy * px - cam.y))
        w, h = target.get_size()
        margin = round((balance.CHEST_ICON_LIFT + balance.CHEST_RING_RADIUS) * px) * 2
        if -margin < c[0] < w + margin and -margin < c[1] < h + margin:
            self._draw_chest_weapon(target, c, now)

    def _draw_chest_weapon(self, target, c, now: float) -> None:
        px = balance.TILE_PX
        st = self.world.chest
        keys = list(self.chest_icons)
        if not keys:
            return
        ix, iy = c[0], c[1] - round(balance.CHEST_ICON_LIFT * px)
        if st.phase == "rolling":
            i = int(max(0.0, now - st.roll_start) / balance.CHEST_CYCLE_STEP)
            key = keys[i % len(keys)]
        else:
            key = st.weapon
            iy += round(math.sin(now * 2 * math.pi / balance.CHEST_ICON_BOB_PERIOD) * balance.CHEST_ICON_BOB * px)
            left = st.expire_at - now
            if left <= balance.CHEST_EXPIRE_FLICKER and int(left / balance.CHEST_FLICKER_PERIOD) % 2 == 1:
                key = None                                     # flicker: hidden every other beat
            frac = max(0.0, min(1.0, left / balance.CHEST_WEAPON_WAIT))
            r = round(balance.CHEST_RING_RADIUS * px)
            ring = pygame.Rect(ix - r, iy - r, 2 * r, 2 * r)
            pygame.draw.circle(target, balance.COLOR_CHEST_RING_BG, (ix, iy), r, balance.CHEST_RING_PX)
            if frac > 0:
                pygame.draw.arc(target, balance.COLOR_CHEST_RING, ring, math.pi / 2,
                                math.pi / 2 + 2 * math.pi * frac, balance.CHEST_RING_PX)
        if self.chest_glow is not None:
            target.blit(self.chest_glow, self.chest_glow.get_rect(center=(ix, iy)),
                        special_flags=pygame.BLEND_RGB_ADD)
        img = self.chest_icons.get(key) if key else None
        if img is not None:
            target.blit(img, img.get_rect(center=(ix, iy)))

    # ---- the gold glow ------------------------------------------------------------------------------
    def _glow_rect(self, obj) -> pygame.Surface:
        px = balance.TILE_PX
        lw = balance.INTERACT_GLOW_PX
        _x, _y, w, h = obj.rect
        key = ("rect", w, h)
        surf = self.glows.get(key)
        if surf is None:
            surf = pygame.Surface((w * px + 4 * lw, h * px + 4 * lw), pygame.SRCALPHA)
            pygame.draw.rect(surf, (*balance.COLOR_INTERACT_GLOW, 255), surf.get_rect(), lw, border_radius=lw * 2)
            pygame.draw.rect(surf, (*balance.COLOR_INTERACT_GLOW, 120), surf.get_rect().inflate(-2 * lw, -2 * lw), 1)
            self.glows[key] = surf
        return surf

    def _glow_ring(self) -> pygame.Surface:
        px = balance.TILE_PX
        lw = balance.INTERACT_GLOW_PX
        d = round(balance.ARMOR_STAND_SIZE * px) + 4 * lw
        key = ("ring", d)
        surf = self.glows.get(key)
        if surf is None:
            surf = pygame.Surface((d, d), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*balance.COLOR_INTERACT_GLOW, 255), (d // 2, d // 2), d // 2, lw)
            pygame.draw.circle(surf, (*balance.COLOR_INTERACT_GLOW, 120), (d // 2, d // 2), d // 2 - lw, 1)
            self.glows[key] = surf
        return surf

    def _draw_glow(self, target, view, focus, now: float) -> None:
        kind, oid = focus[0], focus[1]
        px = balance.TILE_PX
        if kind == "door":
            obj = self.world.map.doors.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind == "chest":
            obj = self.world.chests.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind == "power":
            obj = self.world.power.switches.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind == "perk":
            obj = self.world.perk_stations.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind == "upgrade":
            obj = self.world.upgrade_machines.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind in ("specialis", "rota"):
            objs = self.world.specialis_machines if kind == "specialis" else self.world.rota_machines
            obj = objs.get(oid)
            surf = self._glow_rect(obj) if obj is not None else None
        elif kind == "armor":
            from mortui.systems import armor
            obj = self.world.armor_stations.get(oid)
            p = self.world.player
            if obj is None or (p is not None and armor.owns_better(p, obj.props["piece"], obj.props["tier"])):
                return
            surf = self._glow_ring()
        else:
            return
        if surf is None:
            return
        lo, hi = balance.INTERACT_GLOW_ALPHA
        k = 0.5 + 0.5 * math.sin(now * balance.INTERACT_GLOW_PULSE * 2 * math.pi)
        surf.set_alpha(round(lo + (hi - lo) * k))
        cx, cy = obj.center
        target.blit(surf, surf.get_rect(center=(round(cx * px) - view.x, round(cy * px) - view.y)))
        surf.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)
