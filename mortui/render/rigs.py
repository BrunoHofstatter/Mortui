"""Part rigs: SVG parts placed and rotated by code (doc 12 B1, B3 "code-driven, not frame sheets").
Reads the world only; never changes it.

Player parts (assets/svg/<PLAYER_LOOK>_body|head|arm.svg, drawn facing right = +x): two arms (the left
one is the right one mirrored), the shoulders, the head. Every part is rasterized ONCE when the rig is
built, then rotated in RIG_ANGLE_STEP steps (and the body scaled in RIG_SCALE_STEPS for breathing); all
of those, plus a white copy for the hurt flash, are made up front, so nothing is rasterized or rotated
during play. The dead tint is made once, at death.

Animation by state (doc 12 B1):
    idle    slight breathing (body scale)
    walk    shoulder sway with the steps, hands move a little forward / back
    sprint  weapon lowered (hands back at the sides), bigger sway: shows you can't shoot
    hurt    white flash + a small shove along the push
    dead    drawn darker (death animation: slice 9-10)
Slice 4, the held weapon (<key>_held.svg, attached to the hands):
    shoot   recoil kick: hands and gun jump back RECOIL_KICK, settling over RECOIL_TIME
    reload  the gun tilts RELOAD_TILT and the hands pull in RELOAD_DIP while that gun reloads
    sprint  the gun is lowered and turned outward (you can't shoot)
    melee   the right hand holds the knife; a swing sweeps it across the arc in SWING_ANIM_TIME
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.weapons import base as wb


def _rot(local: tuple[float, float], angle: float) -> tuple[float, float]:
    """Player frame (+x forward, +y right) -> world offset, for a facing `angle` (radians, screen y down)."""
    c, s = math.cos(angle), math.sin(angle)
    return local[0] * c - local[1] * s, local[0] * s + local[1] * c


class PlayerRig:
    def __init__(self, assets):
        self.assets = assets
        self.load()

    # Values that change the rig's images: F5 rebuilds it.
    NAMES = ("PLAYER_LOOK", "PLAYER_BODY_SIZE", "PLAYER_HEAD_SIZE", "PLAYER_ARM_SIZE", "RIG_ANGLE_STEP",
             "RIG_SCALE_STEPS", "TILE_PX", "SVG_SCALE", "COLOR_PLAYER_DEAD_TINT", "WEAPON_HELD_SIZE", "WEAPONS")

    def load(self) -> None:
        px = balance.TILE_PX
        look = balance.PLAYER_LOOK
        bw, bh = balance.PLAYER_BODY_SIZE
        aw, ah = balance.PLAYER_ARM_SIZE
        hd = balance.PLAYER_HEAD_SIZE
        base = {
            "body": self.assets.image(f"{look}_body", (round(bw * px), round(bh * px))),
            "head": self.assets.image(f"{look}_head", (round(hd * px), round(hd * px))),
            "arm_r": self.assets.image(f"{look}_arm", (round(aw * px), round(ah * px))),
        }
        base["arm_l"] = pygame.transform.flip(base["arm_r"], False, True)
        for key in balance.WEAPONS:                    # every built weapon's held sprite
            length, thick = balance.WEAPON_HELD_SIZE[key]
            base[f"w:{key}"] = self.assets.image(f"{key}_held", (round(length * px), round(thick * px)))
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.scales = tuple(balance.RIG_SCALE_STEPS)
        self.unit = self.scales.index(1.0) if 1.0 in self.scales else 0
        self.cache: dict[tuple, pygame.Surface] = {}
        self.dead_cache: dict[tuple, pygame.Surface] = {}
        for name, img in base.items():
            scales = range(len(self.scales)) if name == "body" else (self.unit,)
            for si in scales:
                for ai in range(self.n_angles):
                    surf = pygame.transform.rotozoom(img, -ai * self.step,
                                                     self.scales[si] if name == "body" else 1.0).convert_alpha()
                    white = surf.copy()
                    white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
                    self.cache[(name, ai, si, False)] = surf
                    self.cache[(name, ai, si, True)] = white

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def _img(self, name: str, angle_deg: float, si: int, white: bool, dead: bool) -> pygame.Surface:
        ai = round(angle_deg / self.step) % self.n_angles
        if name != "body":
            si = self.unit
        key = (name, ai, si, white)
        base = self.cache.get(key)
        if base is None or not dead:
            return base
        surf = self.dead_cache.get(key)
        if surf is None:                               # made once, at death
            surf = base.copy()
            surf.fill(balance.COLOR_PLAYER_DEAD_TINT, special_flags=pygame.BLEND_RGB_MULT)
            self.dead_cache[key] = surf
        return surf

    def pose(self, p, now: float) -> dict:
        """The pose for this frame (pure numbers; tiles and degrees). Also shown by the inspector later."""
        state = p.state
        phase = p.stride / balance.PLAYER_STRIDE_TILES * 2 * math.pi
        sway = 0.0
        swing = 0.0
        if state in ("walk", "sprint", "hurt") and p.speed > balance.KNOCKBACK_STOP:
            amount = balance.PLAYER_SWAY_SPRINT if state == "sprint" else balance.PLAYER_SWAY_WALK
            sway = math.sin(phase) * amount
            swing = math.sin(phase) * balance.PLAYER_ARM_SWING
        breath = 1.0
        if state == "idle":
            breath = 1.0 + math.sin(now * 2 * math.pi / balance.PLAYER_BREATH_PERIOD) * balance.PLAYER_BREATH_SCALE
        si = min(range(len(self.scales)), key=lambda i: abs(self.scales[i] - breath))
        hands, weapon = self._hands(p, now, state, swing)
        flash_left = 0.0
        if p.last_hit is not None and not p.dead:
            flash_left = balance.PLAYER_HURT_FLASH - (now - p.last_hit["time"])
        shove = 0.0
        if flash_left > 0:
            shove = balance.PLAYER_HURT_SHOVE * flash_left / balance.PLAYER_HURT_FLASH
        return {"facing": math.degrees(p.facing), "sway": sway, "scale_index": si, "hands": hands, "weapon": weapon,
                "white": flash_left > 0, "shove": (p.last_push[0] * shove, p.last_push[1] * shove)}

    def _hands(self, p, now: float, state: str, swing: float) -> tuple[dict, tuple | None]:
        """Hand points (player frame: +x forward, +y right) and the held weapon (key, grip point, angle in
        degrees relative to the facing)."""
        lo = getattr(p, "weapons", None)
        w = lo.held_weapon() if lo is not None else None
        hx, hy = balance.PLAYER_HANDS
        if isinstance(w, wb.MeleeWeapon):
            offset = wb.held_angle_offset(p, now)
            right = _rot(balance.PLAYER_HANDS_MELEE, math.radians(offset))
            left = balance.PLAYER_HANDS_MELEE_LEFT
            if state == "sprint":
                right = balance.PLAYER_HANDS_SPRINT
            return {"arm_l": (left[0] - swing, left[1]), "arm_r": (right[0] + swing, right[1])}, (w.key, right, offset)
        if state == "sprint":
            sx, sy = balance.PLAYER_HANDS_SPRINT
            hands = {"arm_l": (sx - swing, -sy), "arm_r": (sx + swing, sy)}
            return hands, ((w.key, (sx, sy), balance.SPRINT_WEAPON_TURN) if w is not None else None)
        tilt = 0.0
        if isinstance(w, wb.Gun):
            kick_t = now - w.last_shot
            if 0 <= kick_t < balance.RECOIL_TIME:
                hx -= balance.RECOIL_KICK * (1 - kick_t / balance.RECOIL_TIME)
            if w.reloading:
                hx -= balance.RELOAD_DIP
                tilt = balance.RELOAD_TILT
        hands = {"arm_l": (hx - swing, -hy), "arm_r": (hx + swing, hy)}
        return hands, ((w.key, (hx, 0.0), tilt) if w is not None else None)

    def draw(self, target: pygame.Surface, cam, p, now: float) -> None:
        px = balance.TILE_PX
        pose = self.pose(p, now)
        f = p.facing
        body_deg = pose["facing"] + pose["sway"]
        body = math.radians(body_deg)
        ox = p.x + pose["shove"][0]
        oy = p.y + pose["shove"][1]
        white, dead = pose["white"], p.dead
        blits = []
        weapon = pose["weapon"]
        if weapon is not None:
            key, grip, rel = weapon
            ang = f + math.radians(rel)
            g = _rot(grip, f)
            fwd = balance.WEAPON_HELD_GRIP.get(key, 0.0)
            cx = ox + g[0] + math.cos(ang) * fwd
            cy = oy + g[1] + math.sin(ang) * fwd
            img = self._img(f"w:{key}", math.degrees(ang), 0, white, dead)
            if img is not None:
                blits.append((img, _centered(img, cam, cx * px, cy * px)))
        arm_len = balance.PLAYER_ARM_SIZE[0]
        sx, sy = balance.PLAYER_SHOULDER
        for name, side in (("arm_l", -1), ("arm_r", 1)):
            shoulder = _rot((sx, sy * side), body)
            hand = _rot(pose["hands"][name], f)
            dx, dy = hand[0] - shoulder[0], hand[1] - shoulder[1]
            ang = math.atan2(dy, dx)
            # The hand end of the arm sits on the hand point; the shoulder end hides under the body.
            cx = ox + hand[0] - math.cos(ang) * arm_len / 2
            cy = oy + hand[1] - math.sin(ang) * arm_len / 2
            img = self._img(name, math.degrees(ang), 0, white, dead)
            blits.append((img, _centered(img, cam, cx * px, cy * px)))
        img = self._img("body", body_deg, pose["scale_index"], white, dead)
        blits.append((img, _centered(img, cam, ox * px, oy * px)))
        head = _rot((balance.PLAYER_HEAD_FORWARD, 0.0), f)
        img = self._img("head", pose["facing"], 0, white, dead)
        blits.append((img, _centered(img, cam, (ox + head[0]) * px, (oy + head[1]) * px)))
        target.fblits(blits)


def _centered(img: pygame.Surface, cam, wx: float, wy: float) -> tuple[int, int]:
    sx, sy = cam.world_to_screen(wx, wy)
    return sx - img.get_width() // 2, sy - img.get_height() // 2
