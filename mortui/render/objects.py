"""Doors, Ballroom gates and armor stands (doc 12 B5). Reads the world and "map" events; never changes anything.

- Door: two wooden halves (SVG door_half, hinge at its left end) fill the 5-tile gap. Bought: both swing
  open around their hinges INTO the room on the far side from the buyer (DOOR_OPEN_TIME, DOOR_OPEN_ANGLE)
  and stay open. A door that opened before this look existed (a scenario's `door all open`) is drawn open.
- Gate: two iron halves (SVG gate_half, half medallion at the middle) that slide into the walls when it opens
  (GATE_OPEN_TIME, clipped to the footprint) and slam shut at once.
- Armor stand: a round wooden stand (armor_stand) with its piece on top (armor_<piece>_<tier>).
- Gold glow (doc 12 A5) on what E would use right now (a door or a stand in range), pulsing.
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


class ObjectLook:
    NAMES = ("TILE_PX", "SVG_SCALE", "DOOR_THICKNESS", "GATE_THICKNESS", "ARMOR_STAND_SIZE", "ARMOR_PIECE_SIZE",
             "COLOR_INTERACT_GLOW", "INTERACT_GLOW_PX")

    def __init__(self, world, assets):
        self.world = world
        self.assets = assets
        self.opened: dict[int, tuple[float, int]] = {}     # door id -> (game time it opened, side it swings into)
        self.door_rot: dict[tuple[int, int], pygame.Surface] = {}   # (length px, angle) -> rotated half
        self.gate_imgs: dict[tuple, pygame.Surface] = {}       # (length px, vertical, mirrored) -> half
        self.stands: dict[int, tuple[pygame.Surface, pygame.Surface]] = {}
        self.glows: dict[tuple, pygame.Surface] = {}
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
        self.glows = {}
        for did, obj in state.doors.items():
            if obj.type == "door":
                self._glow_rect(obj)
        if self.world.armor_stations:
            self._glow_ring()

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
