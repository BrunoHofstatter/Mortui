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
             "RIG_SCALE_STEPS", "TILE_PX", "SVG_SCALE", "COLOR_PLAYER_DEAD_TINT", "WEAPON_HELD_SIZE",
             "TECH_DETONATOR_SIZE", "WEAPONS", "PERK_COLORS", "TONIC_BOTTLE_PX")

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
        if "tech_charge" in balance.WEAPONS:
            dl, dt_ = balance.TECH_DETONATOR_SIZE
            base["w:tech_charge_detonator"] = self.assets.image("tech_charge_detonator_held",
                                                                (round(dl * px), round(dt_ * px)))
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
        from mortui.render.perks import bottle_surface      # the tonic bottle in the hand (doc 12 B7)
        self.bottles = {key: bottle_surface(balance.TONIC_BOTTLE_PX, color, True)
                        for key, color in balance.PERK_COLORS.items()}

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

    def pose(self, p, now: float, world=None) -> dict:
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
        hands, weapon = self._hands(p, now, state, swing, world)
        bottle = None
        drink = getattr(p, "drink", None)
        if drink is not None and not p.dead and 0 <= now - drink[1] < balance.TONIC_DRINK_TIME:
            # The tonic drink: the gun goes down, the right hand brings the bottle to the head and back.
            f = (now - drink[1]) / balance.TONIC_DRINK_TIME
            k = math.sin(math.pi * f) * balance.TONIC_ARM_LIFT
            rx, ry = hands["arm_r"]
            mx, my = balance.PLAYER_HEAD_FORWARD + balance.PLAYER_HEAD_SIZE / 2, 0.0
            hands = dict(hands, arm_r=(rx + (mx - rx) * k, ry + (my - ry) * k))
            weapon = None
            bottle = (drink[0], hands["arm_r"])
        flash_left = 0.0
        if p.last_hit is not None and not p.dead:
            flash_left = balance.PLAYER_HURT_FLASH - (now - p.last_hit["time"])
        shove = 0.0
        if flash_left > 0:
            shove = balance.PLAYER_HURT_SHOVE * flash_left / balance.PLAYER_HURT_FLASH
        return {"facing": math.degrees(p.facing), "sway": sway, "scale_index": si, "hands": hands, "weapon": weapon,
                "white": flash_left > 0, "shove": (p.last_push[0] * shove, p.last_push[1] * shove), "bottle": bottle}

    def _hands(self, p, now: float, state: str, swing: float, world=None) -> tuple[dict, tuple | None]:
        """Hand points (player frame: +x forward, +y right) and the held weapon (key, grip point, angle in
        degrees relative to the facing)."""
        from mortui.weapons import boomerang as bm_mod, tech_charge as c4_mod
        lo = getattr(p, "weapons", None)
        w = lo.held_weapon() if lo is not None else None
        hx, hy = balance.PLAYER_HANDS
        if isinstance(w, wb.MeleeWeapon):
            offset = wb.held_angle_offset(p, now)
            right = _rot(balance.PLAYER_HANDS_MELEE, math.radians(offset))
            thrust = wb.stab_thrust(p, now)              # Knife U3 stab: the hand pushes forward and in
            if thrust:
                right = (right[0] + balance.KNIFE_STAB_THRUST * thrust, right[1] * (1.0 - 0.6 * thrust))
            left = balance.PLAYER_HANDS_MELEE_LEFT
            if state == "sprint":
                right = balance.PLAYER_HANDS_SPRINT
            return {"arm_l": (left[0] - swing, left[1]), "arm_r": (right[0] + swing, right[1])}, (w.key, right, offset)
        held_key = w.key if w is not None else None
        if isinstance(w, wb.Gun) and world is not None:
            if w.key == "tech_charge" and c4_mod.show_detonator(world, w):
                held_key = "tech_charge_detonator"
            elif w.key == "boomerang" and bm_mod.active_for(world, w) is not None:
                held_key = None
        if state == "sprint":
            sx, sy = balance.PLAYER_HANDS_SPRINT
            hands = {"arm_l": (sx - swing, -sy), "arm_r": (sx + swing, sy)}
            return hands, ((held_key, (sx, sy), balance.SPRINT_WEAPON_TURN) if held_key is not None else None)
        tilt = 0.0
        if isinstance(w, wb.Gun):
            kick_t = now - w.last_shot
            if 0 <= kick_t < balance.RECOIL_TIME:
                ease = (1.0 - kick_t / balance.RECOIL_TIME) ** 2
                kick = balance.GUN_KICK.get(w.key, balance.RECOIL_KICK)
                hx -= kick * ease
                tilt -= balance.GUN_KICK_ANGLE.get(w.key, 0.0) * ease
            if w.reloading:
                hx -= balance.RELOAD_DIP
                tilt = balance.RELOAD_TILT
        hands = {"arm_l": (hx - swing, -hy), "arm_r": (hx + swing, hy)}
        support = balance.WEAPON_SUPPORT_HAND.get(held_key) if held_key is not None else None
        if support is not None and not (isinstance(w, wb.Gun) and w.reloading):
            fwd, side = support                          # long guns: the left hand holds the barrel / pump
            t = math.radians(tilt)
            hands["arm_l"] = (hx + math.cos(t) * fwd - swing * 0.3, -side + math.sin(t) * fwd)
        return hands, ((held_key, (hx, 0.0), tilt) if held_key is not None else None)

    def draw(self, target: pygame.Surface, cam, p, now: float, world=None) -> None:
        px = balance.TILE_PX
        pose = self.pose(p, now, world)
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
            fwd = (balance.TECH_DETONATOR_GRIP if key == "tech_charge_detonator"
                   else balance.WEAPON_HELD_GRIP.get(key, 0.0))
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
        if pose["bottle"] is not None:
            key, hand_pt = pose["bottle"]
            b = self.bottles.get(key)
            if b is not None:
                hx, hy = _rot(hand_pt, f)
                blits.append((b, _centered(b, cam, (ox + hx) * px, (oy + hy) * px)))
        target.fblits(blits)


def _centered(img: pygame.Surface, cam, wx: float, wy: float) -> tuple[int, int]:
    sx, sy = cam.world_to_screen(wx, wy)
    return sx - img.get_width() // 2, sy - img.get_height() // 2


# ==================================================================================================
# Creature rigs (doc 12 B3 shared rules): SVG parts <key>_body|head|arm.svg moved by code, sized and
# animated from balance.CREATURE_RIGS[key]. Same caches as the player: every rotation (RIG_ANGLE_STEP)
# and a white copy made when the renderer loads, nothing during play.
#   walk     body sway, hands bob forward / back OUT OF STEP (different phases per hand)
#   windup   hands pulled back and out as the wind-up builds; white flash at its start, orange glow
#            (the renderer draws the glow) growing to its end
#   attack   hands thrust forward, then back (ATTACK_STRIKE_TIME)
#   hurt     white flash (CREATURE_HIT_FLASH)
#   knocked  the body leans away from the push
#   dying    arms drop, the body tips over (DEATH_TOPPLE), darkens and fades (DEATH_FADE_TIME)
# `anim <state>` forces a look (art checks): timed states then loop.
# Slice 13: a rig may name its art prefix ("art", default: the key), wind up ONE hand ("windup_one_hand": the
# Skeleton's throwing hand) and show a "held" image in that hand while winding up (the glowing bone; the
# renderer adds its purple glow at pose["held_at"]).
# ==================================================================================================
def make_rig(assets, key: str):
    """The rig class a CREATURE_RIGS row asks for: "spider" -> SpiderRig, "bat" -> BatRig, else the limb rig. A boss
    key (BOSS_RIGS, slice 22) -> QueenRig."""
    if key in balance.BOSS_RIGS:
        return QueenRig(assets, key)
    kind = balance.CREATURE_RIGS[key].get("rig")
    if kind == "spider":
        return SpiderRig(assets, key)
    if kind == "bat":
        return BatRig(assets, key)
    return CreatureRig(assets, key)


class CreatureRig:
    NAMES = ("CREATURE_RIGS", "CARRIER_BABY_POSE", "RIG_ANGLE_STEP", "TILE_PX", "SVG_SCALE")

    def __init__(self, assets, key: str):
        self.assets = assets
        self.key = key
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        spec = balance.CREATURE_RIGS[self.key]
        art = spec.get("art", self.key)
        bw, bh = spec["body"]
        aw, ah = spec["arm"]
        hd = spec["head"]
        base = {
            "body": self.assets.image(f"{art}_body", (round(bw * px), round(bh * px))),
            "head": self.assets.image(f"{art}_head", (round(hd * px), round(hd * px))),
            "arm_r": self.assets.image(f"{art}_arm", (round(aw * px), round(ah * px))),
        }
        base["arm_l"] = pygame.transform.flip(base["arm_r"], False, True)
        held = spec.get("held")
        if held is not None:
            look, (hl, ht) = held
            base["held"] = self.assets.image(look, (max(1, round(hl * px)), max(1, round(ht * px))))
        back = spec.get("back")
        if back is not None:                         # Bomb Skeletons: the bomb on their back (slice 14)
            look, (bl, bw_), _off = back
            base["back"] = self.assets.image(look, (max(1, round(bl * px)), max(1, round(bw_ * px))))
            if self.key == "carrier_zombie":
                baby = balance.CREATURE_RIGS["baby_zombie"]
                bundle = pygame.Surface((round(bl * px), round(bw_ * px)), pygame.SRCALPHA)
                for part, center in balance.CARRIER_BABY_POSE:
                    art_part = "arm" if part in ("arm_l", "arm_r") else part
                    size = (baby["head"], baby["head"]) if art_part == "head" else baby[art_part]
                    img = self.assets.image(f"baby_zombie_{art_part}", tuple(round(n * px) for n in size))
                    if part == "arm_l":
                        img = pygame.transform.flip(img, False, True)
                    bundle.blit(img, img.get_rect(center=(round(center[0] * bl * px), round(center[1] * bw_ * px))))
                base["back"] = bundle
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.cache: dict[tuple, pygame.Surface] = {}
        for name, img in base.items():
            for ai in range(self.n_angles):
                surf = pygame.transform.rotate(img, -ai * self.step).convert_alpha()
                white = surf.copy()
                white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
                self.cache[(name, ai, False)] = surf
                self.cache[(name, ai, True)] = white
        # Scratch surface for a dying creature (drawn whole, then faded): big enough for the whole rig.
        reach = max(abs(spec["hands"][0]) + spec["strike_reach"], spec["body"][1] / 2, spec["head"]) + spec["arm"][0]
        side = max(4, int(math.ceil(reach * 2 * px)) + 4)
        self.scratch = pygame.Surface((side, side), pygame.SRCALPHA)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def cached(self) -> int:
        return len(self.cache)

    def _img(self, name: str, angle_deg: float, white: bool) -> pygame.Surface:
        return self.cache[(name, round(angle_deg / self.step) % self.n_angles, white)]

    def pose(self, c, now: float) -> dict:
        """The pose for this frame (tiles in the creature's frame, degrees). Pure numbers."""
        spec = balance.CREATURE_RIGS[self.key]
        state = c.anim or c.state
        forced = c.anim is not None
        stride = spec["stride"]
        if forced:                                      # looping preview of the state
            phase = now * c.speed / stride * 2 * math.pi
        else:
            phase = c.stride / stride * 2 * math.pi
        walking = state in ("walk", "fuse")             # a fusing bomber keeps running
        sway = math.sin(phase) * spec["sway"] if walking else 0.0
        hx, hy = spec["hands"]
        right = [hx, hy]
        left = [hx - spec["hands_uneven"], -hy]
        if walking:
            right[0] += math.sin(phase) * spec["arm_bob"]
            left[0] += math.sin(phase + spec["arm_bob_phase"]) * spec["arm_bob"]
        windup = c.stats["windup"]
        glow = 0.0
        white = False
        if state == "windup":
            if forced:
                since = now % windup
            else:
                since = now - (c.windup_start if c.windup_start is not None else now)
            k = min(1.0, max(0.0, since / windup))
            pull_x, pull_y = spec["windup_pull"]
            right[0] += pull_x * k
            right[1] += pull_y * k
            if not spec.get("windup_one_hand"):
                left[0] += pull_x * k
                left[1] -= pull_y * k
            glow = k
            white = since < balance.WINDUP_FLASH_TIME
        elif state == "break":                          # inside a barricade: strikes at the planks
            period = balance.PLANK_HIT_ANIM_PERIOD
            k = math.sin(math.pi * ((now if forced else c.state_time) % period) / period)
            right[0] += spec["strike_reach"] * k
            left[0] += spec["strike_reach"] * (1 - k)
        elif state == "attack":
            t = (now % balance.ATTACK_STRIKE_TIME) if forced else c.state_time
            k = math.sin(math.pi * min(1.0, t / balance.ATTACK_STRIKE_TIME))
            right[0] += spec["strike_reach"] * k
            left[0] += spec["strike_reach"] * k
        if self.key == "hound" and state == "latched" and now - c.last_drain < balance.HOUND_DRAIN_FLASH:
            sway = spec["sway"] * math.sin((now - c.last_drain) * math.tau / balance.HOUND_DRAIN_FLASH)
        lean = 0.0
        if state == "knocked":                          # preview: a full push from its left side
            kbx, kby = -math.sin(c.facing), math.cos(c.facing)
            kb_ref = 1.0
        else:
            kbx, kby = c.kbx, c.kby
            kb_ref = math.hypot(kbx, kby) / balance.CREATURE_KNOCKBACK_DECAY     # a 1-tile push = full lean
        if kb_ref > 0 and (kbx or kby) and not c.dead:
            side = math.cos(c.facing) * kby - math.sin(c.facing) * kbx   # push across the facing -> lean sideways
            lean = spec["knock_lean"] * min(1.0, kb_ref) * (1 if side >= 0 else -1)
        topple, alpha = 0.0, 255
        dead_look = state == "dying"
        if dead_look:
            t = (now % balance.DEATH_FADE_TIME) if forced else c.state_time
            k = min(1.0, t / balance.DEATH_FADE_TIME)
            right[0] *= 1 - k
            left[0] *= 1 - k
            topple = balance.DEATH_TOPPLE * k
            alpha = round(255 * (1 - k))
        hurt = state == "hurt" and forced and (now % (2 * balance.CREATURE_HIT_FLASH)) < balance.CREATURE_HIT_FLASH
        if not dead_look and (hurt or 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH):
            white = True
        held_at = None
        if "held" in spec and state == "windup":
            hx_, hy_ = _rot(tuple(right), c.facing)
            held_at = (c.x + hx_, c.y + hy_)
        back_white = False
        if state == "fuse":                             # the bomb flashes white / normal + orange glow builds
            start = getattr(c, "fuse_start", None)
            since = (now % windup) if (forced or start is None) else now - start
            glow = min(1.0, max(0.0, since / windup))
            back_white = (since % (2 * balance.FUSE_FLASH_PERIOD)) < balance.FUSE_FLASH_PERIOD
        return {"facing": math.degrees(c.facing), "body": math.degrees(c.facing) + sway + lean + topple,
                "hands": {"arm_r": tuple(right), "arm_l": tuple(left)}, "white": white, "glow": glow,
                "dying": dead_look, "alpha": alpha, "held_at": held_at, "translucent": False,
                "back_white": back_white}

    def blits(self, c, pose: dict, to_screen) -> list:
        """(image, topleft) for the parts, given `to_screen(x tiles, y tiles) -> (sx, sy)`."""
        spec = balance.CREATURE_RIGS[self.key]
        f = math.radians(pose["facing"])
        body = math.radians(pose["body"])
        white = pose["white"]
        arm_len = spec["arm"][0]
        sx, sy = spec["shoulder"]
        out = []
        for name, side in (("arm_l", -1), ("arm_r", 1)):
            shoulder = _rot((sx, sy * side), body)
            hand = _rot(pose["hands"][name], f)
            ang = math.atan2(hand[1] - shoulder[1], hand[0] - shoulder[0])
            cx = c.x + hand[0] - math.cos(ang) * arm_len / 2
            cy = c.y + hand[1] - math.sin(ang) * arm_len / 2
            img = self._img(name, math.degrees(ang), white)
            out.append((img, _topleft(img, to_screen(cx, cy))))
            if name == "arm_r":
                arm_r_angle = math.degrees(ang)
        img = self._img("body", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x, c.y))))
        if self.key == "hound":
            for side, name in ((1, "arm_r"), (-1, "arm_l")):
                stride_off = pose["hands"][name][0] - spec["hands"][0]
                rear = _rot((-sx * 1.15 - stride_off, side * (sy * 0.95)), body)
                leg = self._img(name, pose["body"] + side * 38.0, white)
                out.insert(0, (leg, _topleft(leg, to_screen(c.x + rear[0], c.y + rear[1]))))
        if "back" in spec and not (self.key == "carrier_zombie" and c.dead):
            wiggle = (spec["arm_bob"] * math.sin(c.state_time * math.tau / spec["stride"])
                      if self.key == "carrier_zombie" else 0.0)
            off = _rot((-spec["back"][2], wiggle), body)
            img = self._img("back", pose["body"], white or pose.get("back_white", False))
            out.append((img, _topleft(img, to_screen(c.x + off[0], c.y + off[1]))))
        forward = spec["head_forward"]
        if self.key == "hound" and c.state == "windup":
            forward += pose["glow"] * spec["arm_bob"]
        head = _rot((forward, 0.0), body)
        img = self._img("head", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x + head[0], c.y + head[1]))))
        if pose.get("held_at") is not None and ("held", 0, False) in self.cache:
            hx, hy = pose["held_at"]
            img = self._img("held", arm_r_angle + 90.0, white)       # held across the hand, raised to throw
            out.append((img, _topleft(img, to_screen(hx, hy))))
        return out

    def overlay_blits(self, c, pose: dict, to_screen) -> list:
        """Parts drawn at full opacity over a see-through body (none for limb rigs)."""
        return []


def _with_white(img: pygame.Surface, angle: float) -> tuple[pygame.Surface, pygame.Surface]:
    surf = pygame.transform.rotate(img, angle).convert_alpha()
    white = surf.copy()
    white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    return surf, white


# ==================================================================================================
# Spider rig (doc 12 B3 Spider / Web Spider / Translucent Spider): abdomen, head (fangs), eyes and 8 legs from
# one leg SVG (the left ones mirrored), from assets/svg/<art>_abdomen|head|eyes|leg.svg; rotations cached at load.
#   walk     legs step in two alternating sets (step_swing degrees), the body sways a little
#   windup   the head pulls back (fangs open) + white flash at its start; the renderer draws the orange glow
#   attack   the head lunges forward          break   the head strikes at the planks
#   knocked  the body leans away from the push
#   dying    legs fold in (death_curl), the body tips over, darkens and fades
# Web Spider: its web wrap ("overlay") over the abdomen. Translucent Spider: pose["alpha"] is its opacity
# (creature.visible_alpha); the eyes are `overlay_blits`, drawn at full opacity on top (doc 12 B3).
# ==================================================================================================
class SpiderRig:
    NAMES = CreatureRig.NAMES

    def __init__(self, assets, key: str):
        self.assets = assets
        self.key = key
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        spec = balance.CREATURE_RIGS[self.key]
        art = spec["art"]

        def img(look, size):
            return self.assets.image(look, (max(1, round(size[0] * px)), max(1, round(size[1] * px))))

        base = {"abdomen": img(f"{art}_abdomen", spec["abdomen"]), "head": img(f"{art}_head", spec["head"]),
                "eyes": img(f"{art}_eyes", spec["eyes"]), "leg_r": img(f"{art}_leg", spec["leg"])}
        base["leg_l"] = pygame.transform.flip(base["leg_r"], False, True)
        if spec["overlay"]:
            base["overlay"] = img(spec["overlay"], spec["abdomen"])
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.cache: dict[tuple, pygame.Surface] = {}
        for name, im in base.items():
            for ai in range(self.n_angles):
                surf, white = _with_white(im, -ai * self.step)
                self.cache[(name, ai, False)] = surf
                self.cache[(name, ai, True)] = white
        reach = max(math.hypot(hx, hy) for hx, hy in spec["hips"]) + spec["leg"][0] + spec["strike_lunge"]
        reach = max(reach, spec["abdomen_back"] + spec["abdomen"][0] / 2, spec["head_forward"] + spec["head"][0])
        side = max(4, int(math.ceil(reach * 2 * px)) + 6)
        self.scratch = pygame.Surface((side, side), pygame.SRCALPHA)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def cached(self) -> int:
        return len(self.cache)

    def _img(self, name: str, angle_deg: float, white: bool) -> pygame.Surface:
        return self.cache[(name, round(angle_deg / self.step) % self.n_angles, white)]

    def pose(self, c, now: float) -> dict:
        """The pose for this frame (tiles, degrees). Pure numbers."""
        spec = balance.CREATURE_RIGS[self.key]
        state = c.anim or c.state
        forced = c.anim is not None
        if forced:
            phase = now * c.speed / spec["stride"] * 2 * math.pi
        else:
            phase = c.stride / spec["stride"] * 2 * math.pi
        swing = math.sin(phase) * spec["step_swing"] if state == "walk" else 0.0
        head = spec["head_forward"]
        glow, white = 0.0, False
        windup = c.stats["windup"]
        if state == "windup":
            since = (now % windup) if forced else now - (c.windup_start if c.windup_start is not None else now)
            k = min(1.0, max(0.0, since / windup))
            head -= spec["windup_rear"] * k
            glow = k
            white = since < balance.WINDUP_FLASH_TIME
        elif state == "attack":
            t = (now % balance.ATTACK_STRIKE_TIME) if forced else c.state_time
            head += spec["strike_lunge"] * math.sin(math.pi * min(1.0, t / balance.ATTACK_STRIKE_TIME))
        elif state == "break":
            period = balance.PLANK_HIT_ANIM_PERIOD
            head += spec["strike_lunge"] * math.sin(math.pi * ((now if forced else c.state_time) % period) / period)
        lean = 0.0
        if state == "knocked":
            kbx, kby, kb_ref = -math.sin(c.facing), math.cos(c.facing), 1.0
        else:
            kbx, kby = c.kbx, c.kby
            kb_ref = math.hypot(kbx, kby) / balance.CREATURE_KNOCKBACK_DECAY
        if kb_ref > 0 and (kbx or kby) and not c.dead:
            side = math.cos(c.facing) * kby - math.sin(c.facing) * kbx
            lean = spec["knock_lean"] * min(1.0, kb_ref) * (1 if side >= 0 else -1)
        curl, topple, alpha = 0.0, 0.0, 255
        dying = state == "dying"
        if dying:
            t = (now % balance.DEATH_FADE_TIME) if forced else c.state_time
            k = min(1.0, t / balance.DEATH_FADE_TIME)
            curl = spec["death_curl"] * k
            topple = balance.DEATH_TOPPLE * k
            alpha = round(255 * (1 - k))
        hurt = state == "hurt" and forced and (now % (2 * balance.CREATURE_HIT_FLASH)) < balance.CREATURE_HIT_FLASH
        if not dying and (hurt or 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH):
            white = True
        translucent = spec["translucent"]
        if translucent and not dying and hasattr(c, "visible_alpha"):
            alpha = round(255 * c.visible_alpha(now))
        return {"facing": math.degrees(c.facing), "body": math.degrees(c.facing) + swing * 0.25 + lean + topple,
                "swing": swing, "head": head, "curl": curl, "white": white, "glow": glow, "dying": dying,
                "alpha": alpha, "held_at": None, "translucent": translucent}

    def blits(self, c, pose: dict, to_screen, eyes: bool | None = None) -> list:
        """(image, topleft) for the parts. The eyes are left out of a translucent body (overlay_blits)."""
        spec = balance.CREATURE_RIGS[self.key]
        body = math.radians(pose["body"])
        white = pose["white"]
        leg_len = spec["leg"][0]
        out = []
        for side, name in ((1, "leg_r"), (-1, "leg_l")):
            for i, ((hx, hy), base) in enumerate(zip(spec["hips"], spec["leg_angles"])):
                alt = 1 if (i + (side > 0)) % 2 else -1          # two alternating sets
                fold = pose["curl"] * (1 if i < 2 else -1)       # front legs fold back, back legs forward
                ang = body + math.radians(base + pose["swing"] * alt + fold) * side
                hip = _rot((hx, hy * side), body)
                cx = c.x + hip[0] + math.cos(ang) * leg_len / 2
                cy = c.y + hip[1] + math.sin(ang) * leg_len / 2
                img = self._img(name, math.degrees(ang), white)
                out.append((img, _topleft(img, to_screen(cx, cy))))
        ab = _rot((-spec["abdomen_back"], 0.0), body)
        img = self._img("abdomen", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x + ab[0], c.y + ab[1]))))
        if spec["overlay"]:
            img = self._img("overlay", pose["body"], white)
            out.append((img, _topleft(img, to_screen(c.x + ab[0], c.y + ab[1]))))
        hd = _rot((pose["head"], 0.0), body)
        img = self._img("head", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x + hd[0], c.y + hd[1]))))
        if eyes is None:
            eyes = not pose["translucent"] or pose["dying"]
        if eyes:
            out.extend(self.overlay_blits(c, pose, to_screen))
        return out

    def overlay_blits(self, c, pose: dict, to_screen) -> list:
        """The eye cluster: at full opacity even on the Translucent Spider (doc 12 B3)."""
        spec = balance.CREATURE_RIGS[self.key]
        body = math.radians(pose["body"])
        ey = _rot((pose["head"] - spec["head_forward"] + spec["eyes_forward"], 0.0), body)
        img = self._img("eyes", pose["body"], pose["white"])
        return [(img, _topleft(img, to_screen(c.x + ey[0], c.y + ey[1])))]


# ==================================================================================================
# Bat rig (doc 12 B3 Bat / Zigzag Bat): body, head, two wings from <art>_body|head|wing.svg (the wing root at
# its LEFT end; the left wing mirrored, or its own look "wing_l": the torn wing of the Zigzag Bat). Rotations cached.
#   flying   fast flap (flap_rate Hz, flap_angle degrees, on the game clock); the Zigzag Bat flaps unevenly and
#            tilts its body into its weave (tilt degrees at full sideways speed)
#   windup   head pulls back + white flash; the renderer draws the orange glow    attack  head lunges
#   knocked  leans away from the push      dying  wings fold, tips over, darkens and fades
# ==================================================================================================
class BatRig:
    NAMES = CreatureRig.NAMES

    def __init__(self, assets, key: str):
        self.assets = assets
        self.key = key
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        spec = balance.CREATURE_RIGS[self.key]
        art = spec["art"]

        def img(look, size):
            return self.assets.image(look, (max(1, round(size[0] * px)), max(1, round(size[1] * px))))

        base = {"body": img(f"{art}_body", spec["body"]), "head": img(f"{art}_head", spec["head"]),
                "wing_r": img(f"{art}_wing", spec["wing"])}
        base["wing_l"] = (pygame.transform.flip(img(spec["wing_l"], spec["wing"]), False, True) if spec["wing_l"]
                          else pygame.transform.flip(base["wing_r"], False, True))
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.cache: dict[tuple, pygame.Surface] = {}
        for name, im in base.items():
            for ai in range(self.n_angles):
                surf, white = _with_white(im, -ai * self.step)
                self.cache[(name, ai, False)] = surf
                self.cache[(name, ai, True)] = white
        reach = math.hypot(*spec["shoulder"]) + spec["wing"][0] + spec["strike_lunge"] + spec["head_forward"]
        side = max(4, int(math.ceil(reach * 2 * px)) + 6)
        self.scratch = pygame.Surface((side, side), pygame.SRCALPHA)

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def cached(self) -> int:
        return len(self.cache)

    def _img(self, name: str, angle_deg: float, white: bool) -> pygame.Surface:
        return self.cache[(name, round(angle_deg / self.step) % self.n_angles, white)]

    def pose(self, c, now: float) -> dict:
        """The pose for this frame (tiles, degrees). Pure numbers."""
        spec = balance.CREATURE_RIGS[self.key]
        state = c.anim or c.state
        forced = c.anim is not None
        phase = now * 2 * math.pi * spec["flap_rate"] + c.id * 1.7
        flap_r = math.sin(phase) * spec["flap_angle"]
        flap_l = math.sin(phase + spec["flap_uneven"]) * spec["flap_angle"]
        head = spec["head_forward"]
        glow, white = 0.0, False
        windup = c.stats["windup"]
        if state == "windup":
            since = (now % windup) if forced else now - (c.windup_start if c.windup_start is not None else now)
            k = min(1.0, max(0.0, since / windup))
            head -= spec["windup_rear"] * k
            glow = k
            white = since < balance.WINDUP_FLASH_TIME
        elif state == "attack":
            t = (now % balance.ATTACK_STRIKE_TIME) if forced else c.state_time
            head += spec["strike_lunge"] * math.sin(math.pi * min(1.0, t / balance.ATTACK_STRIKE_TIME))
        elif state == "break":
            period = balance.PLANK_HIT_ANIM_PERIOD
            head += spec["strike_lunge"] * math.sin(math.pi * ((now if forced else c.state_time) % period) / period)
        lean = 0.0
        if state == "knocked":
            kbx, kby, kb_ref = -math.sin(c.facing), math.cos(c.facing), 1.0
        else:
            kbx, kby = c.kbx, c.kby
            kb_ref = math.hypot(kbx, kby) / balance.CREATURE_KNOCKBACK_DECAY
        if kb_ref > 0 and (kbx or kby) and not c.dead:
            side = math.cos(c.facing) * kby - math.sin(c.facing) * kbx
            lean = spec["knock_lean"] * min(1.0, kb_ref) * (1 if side >= 0 else -1)
        tilt = 0.0
        if spec["tilt"] and c.speed > 0 and not c.dead:     # rolls into its sideways motion (zigzag)
            side_v = math.cos(c.facing) * c.vy - math.sin(c.facing) * c.vx
            tilt = spec["tilt"] * max(-1.0, min(1.0, side_v / c.speed))
        fold, topple, alpha = 0.0, 0.0, 255
        dying = state == "dying"
        if dying:
            t = (now % balance.DEATH_FADE_TIME) if forced else c.state_time
            k = min(1.0, t / balance.DEATH_FADE_TIME)
            fold = 50.0 * k
            flap_r = flap_l = 0.0
            topple = balance.DEATH_TOPPLE * k
            alpha = round(255 * (1 - k))
        hurt = state == "hurt" and forced and (now % (2 * balance.CREATURE_HIT_FLASH)) < balance.CREATURE_HIT_FLASH
        if not dying and (hurt or 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH):
            white = True
        return {"facing": math.degrees(c.facing), "body": math.degrees(c.facing) + lean + topple + tilt,
                "flap_r": flap_r, "flap_l": flap_l, "fold": fold, "head": head, "white": white, "glow": glow,
                "dying": dying, "alpha": alpha, "held_at": None, "translucent": False}

    def blits(self, c, pose: dict, to_screen) -> list:
        spec = balance.CREATURE_RIGS[self.key]
        body = math.radians(pose["body"])
        white = pose["white"]
        span = spec["wing"][0]
        sx, sy = spec["shoulder"]
        out = []
        for side, name, flap in ((1, "wing_r", pose["flap_r"]), (-1, "wing_l", pose["flap_l"])):
            ang = body + math.radians(spec["wing_angle"] + flap + pose["fold"]) * side
            sh = _rot((sx, sy * side), body)
            cx = c.x + sh[0] + math.cos(ang) * span / 2
            cy = c.y + sh[1] + math.sin(ang) * span / 2
            img = self._img(name, math.degrees(ang), white)
            out.append((img, _topleft(img, to_screen(cx, cy))))
        img = self._img("body", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x, c.y))))
        hd = _rot((pose["head"], 0.0), body)
        img = self._img("head", pose["body"], white)
        out.append((img, _topleft(img, to_screen(c.x + hd[0], c.y + hd[1]))))
        return out

    def overlay_blits(self, c, pose: dict, to_screen) -> list:
        return []


def _topleft(img: pygame.Surface, pos: tuple[float, float]) -> tuple[int, int]:
    return round(pos[0]) - img.get_width() // 2, round(pos[1]) - img.get_height() // 2


# ==================================================================================================
# Spider Queen rig (doc 12 B4 "Brood Mother"): the spider rig drawn big from BOSS_RIGS[key] (queen_abdomen | head | eyes
# | leg.svg) + her eggs (queen_egg.svg) wobbling inside the see-through sac. Everything rotated at load (RIG_ANGLE_STEP),
# the sac also at a few sizes (summon pulse, death deflate); white (hit) and gray (HP lock) copies of the normal size.
#   drop     the entrance: drawn drop_height tiles up the screen, coming down on a thread; her shadow grows on the floor
#   summon   rears up (head forward), the sac pulses, the eggs shift; a pale glow (the renderer draws it, pose["summon"])
#   windup   web: the sac tilts toward the player (moves forward) + white flash / orange glow; bite: the head pulls back
#   attack   bite: the head lunges; web: the sac springs back
#   walk     legs step in two sets; melee mode: a faster leg cycle (stride_melee)
#   hit      white flash; a hit the HP lock or the summon stopped: the GRAY shimmer instead (doc 12 B4)
#   dying    legs curl in, the sac deflates, darkens and fades over BOSS_DEATH_TIME
# ==================================================================================================
class QueenRig:
    NAMES = ("BOSS_RIGS", "RIG_ANGLE_STEP", "TILE_PX", "SVG_SCALE", "COLOR_HP_LOCK", "QUEEN_SHADOW_ALPHA",
             "QUEEN_SHADOW_STEPS", "COLOR_QUEEN_THREAD", "QUEEN_THREAD_PX", "SCREEN_H")

    def __init__(self, assets, key: str):
        self.assets = assets
        self.key = key
        self.load()

    def load(self) -> None:
        px = balance.TILE_PX
        spec = balance.BOSS_RIGS[self.key]
        art = spec["art"]

        def img(look, size, k=1.0):
            return self.assets.image(look, (max(1, round(size[0] * px * k)), max(1, round(size[1] * px * k))))

        steps = max(1, spec["pulse_steps"])
        self.scales = [1.0] + [1.0 + spec["pulse"] * i / max(1, steps - 1) for i in range(1, steps)]
        self.scales += [1.0 - spec["deflate"] * i / 2 for i in (1, 2)]
        base = {"head": img(f"{art}_head", spec["head"]), "eyes": img(f"{art}_eyes", spec["eyes"]),
                "leg_r": img(f"{art}_leg", spec["leg"]), "egg": img(f"{art}_egg", spec["egg"])}
        base["leg_l"] = pygame.transform.flip(base["leg_r"], False, True)
        sacs = [img(f"{art}_abdomen", spec["abdomen"], k) for k in self.scales]
        self.step = balance.RIG_ANGLE_STEP
        self.n_angles = 360 // self.step
        self.cache: dict[tuple, pygame.Surface] = {}
        gray = balance.COLOR_HP_LOCK
        for ai in range(self.n_angles):
            angle = -ai * self.step
            for name, im in base.items():
                self._put(name, ai, im, angle, gray)
            for si, im in enumerate(sacs):
                if si == 0:
                    self._put(("abdomen", 0), ai, im, angle, gray)
                else:
                    self.cache[(("abdomen", si), ai, 0)] = pygame.transform.rotate(im, angle).convert_alpha()
        # floor shadow (entrance) at QUEEN_SHADOW_STEPS sizes, the thread
        sw, sh = spec["shadow"]
        self.shadows = []
        for i in range(1, balance.QUEEN_SHADOW_STEPS + 1):
            k = i / balance.QUEEN_SHADOW_STEPS
            w, h = max(2, round(sw * px * k)), max(2, round(sh * px * k))
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (0, 0, 0, balance.QUEEN_SHADOW_ALPHA), s.get_rect())
            self.shadows.append(s.convert_alpha())
        th = round(spec["drop_height"] * px + balance.SCREEN_H)
        self.thread = pygame.Surface((balance.QUEEN_THREAD_PX, th), pygame.SRCALPHA)
        self.thread.fill((*balance.COLOR_QUEEN_THREAD, 200))
        self.thread = self.thread.convert_alpha()
        reach = max(math.hypot(hx, hy) for hx, hy in spec["hips"]) + spec["leg"][0] + spec["strike_lunge"]
        reach = max(reach, spec["abdomen_back"] + spec["abdomen"][0] * max(self.scales) / 2 + spec["web_tilt"],
                    spec["head_forward"] + spec["head"][0] + spec["summon_rear"])
        side = max(4, int(math.ceil(reach * 2 * px)) + 6)
        self.scratch = pygame.Surface((side, side), pygame.SRCALPHA)

    def _put(self, name, ai: int, im: pygame.Surface, angle: float, gray) -> None:
        surf = pygame.transform.rotate(im, angle).convert_alpha()
        white = surf.copy()
        white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        dim = surf.copy()
        dim.fill((*gray, 255), special_flags=pygame.BLEND_RGBA_MULT)
        dim.fill((gray[0] // 3, gray[1] // 3, gray[2] // 3, 0), special_flags=pygame.BLEND_RGBA_ADD)
        self.cache[(name, ai, 0)] = surf
        self.cache[(name, ai, 1)] = white
        self.cache[(name, ai, 2)] = dim

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def cached(self) -> int:
        return len(self.cache)

    def _img(self, name, angle_deg: float, tint: int) -> pygame.Surface:
        ai = round(angle_deg / self.step) % self.n_angles
        return self.cache.get((name, ai, tint)) or self.cache[(name, ai, 0)]

    def pose(self, c, now: float) -> dict:
        """The pose for this frame (tiles, degrees). Pure numbers."""
        spec = balance.BOSS_RIGS[self.key]
        state = c.anim or c.state
        forced = c.anim is not None
        melee = getattr(c, "mode", "") == "melee"
        stride = spec["stride_melee"] if melee else spec["stride"]
        phase = (now * c.speed if forced else c.stride) / stride * 2 * math.pi
        swing = math.sin(phase) * spec["step_swing"] if state == "walk" else 0.0
        head = spec["head_forward"]
        sac_shift = 0.0
        sac = 0                                       # index into self.scales
        glow, white, summon, height = 0.0, False, 0.0, 0.0
        kind = getattr(c, "attack_kind", None) or "bite"
        if state == "windup":
            windup = c.windup_time(kind) if hasattr(c, "windup_time") else c.stats["windup"]
            since = (now % windup) if forced else now - (c.windup_start if c.windup_start is not None else now)
            k = min(1.0, max(0.0, since / windup))
            if kind == "web":
                sac_shift = spec["web_tilt"] * k
            else:
                head -= spec["windup_rear"] * k
            glow = k
            white = since < balance.WINDUP_FLASH_TIME
        elif state == "attack":
            t = (now % balance.ATTACK_STRIKE_TIME) if forced else c.state_time
            s = math.sin(math.pi * min(1.0, t / balance.ATTACK_STRIKE_TIME))
            if kind == "web":
                sac_shift = spec["web_tilt"] * (1.0 - min(1.0, t / balance.ATTACK_STRIKE_TIME))
            else:
                head += spec["strike_lunge"] * s
        elif state == "summon":
            t = (now % balance.BOSS_PHASE_INVULN) if forced else c.state_time
            k = min(1.0, t / 0.3)
            head += spec["summon_rear"] * k
            beat = 0.5 + 0.5 * math.sin(2 * math.pi * spec["pulse_hz"] * t)
            steps = max(1, spec["pulse_steps"])
            sac = min(steps - 1, round(beat * (steps - 1)))
            summon = 1.0 - min(1.0, t / balance.BOSS_PHASE_INVULN) * 0.5
        elif state == "drop":
            t = (now % balance.BOSS_PHASE_INVULN) if forced else c.state_time
            land = c.bstats["land_at"] if hasattr(c, "bstats") else balance.BOSS_PHASE_INVULN / 2
            k = min(1.0, t / land)
            height = spec["drop_height"] * (1.0 - k * k)
        curl, topple, alpha = 0.0, 0.0, 255
        dying = state == "dying"
        if dying:
            span = balance.BOSS_DEATH_TIME
            t = (now % span) if forced else c.state_time
            k = min(1.0, t / span)
            curl = spec["death_curl"] * k
            topple = balance.DEATH_TOPPLE * 0.3 * k
            alpha = round(255 * (1 - k))
            sac = len(self.scales) - (1 if k > 0.5 else 2)
        tint = 0
        hurt = state == "hurt" and forced and (now % (2 * balance.CREATURE_HIT_FLASH)) < balance.CREATURE_HIT_FLASH
        if not dying and 0 <= now - getattr(c, "locked_at", -1e9) < balance.HP_LOCK_FLASH_TIME:
            tint = 2
        elif not dying and (white or hurt or 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH):
            tint = 1
        lean = 0.0
        kb = math.hypot(c.kbx, c.kby) / balance.CREATURE_KNOCKBACK_DECAY
        if kb > 0 and not c.dead:
            side = math.cos(c.facing) * c.kby - math.sin(c.facing) * c.kbx
            lean = spec["knock_lean"] * min(1.0, kb) * (1 if side >= 0 else -1)
        return {"facing": math.degrees(c.facing), "body": math.degrees(c.facing) + swing * 0.2 + lean + topple,
                "swing": swing, "head": head, "sac": sac, "sac_shift": sac_shift, "curl": curl, "tint": tint,
                "white": tint == 1, "glow": glow, "dying": dying, "alpha": alpha, "held_at": None,
                "translucent": False, "summon": summon, "height": height, "now": now}

    def blits(self, c, pose: dict, to_screen) -> list:
        spec = balance.BOSS_RIGS[self.key]
        body = math.radians(pose["body"])
        tint = pose["tint"]
        h = pose["height"]
        x, y = c.x, c.y - h                           # in the air: drawn further up the screen
        out = []
        if h > 0:
            px = balance.TILE_PX
            k = 1.0 - h / spec["drop_height"]
            sh = self.shadows[max(0, min(len(self.shadows) - 1, round(k * (len(self.shadows) - 1))))]
            out.append((sh, _topleft(sh, to_screen(c.x, c.y))))
            bx, by = to_screen(x, y)
            out.append((self.thread, (round(bx) - self.thread.get_width() // 2,
                                      round(by) - self.thread.get_height() + round(spec["head"][1] * px / 4))))
        leg_len = spec["leg"][0]
        for side, name in ((1, "leg_r"), (-1, "leg_l")):
            for i, ((hx, hy), base) in enumerate(zip(spec["hips"], spec["leg_angles"])):
                alt = 1 if (i + (side > 0)) % 2 else -1
                fold = pose["curl"] * (1 if i < 2 else -1)
                ang = body + math.radians(base + pose["swing"] * alt + fold) * side
                hip = _rot((hx, hy * side), body)
                cx = x + hip[0] + math.cos(ang) * leg_len / 2
                cy = y + hip[1] + math.sin(ang) * leg_len / 2
                img = self._img(name, math.degrees(ang), tint)
                out.append((img, _topleft(img, to_screen(cx, cy))))
        ab_local = (-spec["abdomen_back"] + pose["sac_shift"], 0.0)
        ab = _rot(ab_local, body)
        sac_tint = tint if pose["sac"] == 0 else 0
        img = self._img(("abdomen", pose["sac"]), pose["body"], sac_tint)
        out.append((img, _topleft(img, to_screen(x + ab[0], y + ab[1]))))
        wob = spec["egg_wobble"] * (3.0 if pose["summon"] else 1.0)
        k = self.scales[pose["sac"]]
        t = pose["now"]
        for i, (ex, ey) in enumerate(spec["eggs"]):
            ox = wob * math.sin(2 * math.pi * spec["egg_wobble_hz"] * t + i * 1.7)
            oy = wob * math.cos(2 * math.pi * spec["egg_wobble_hz"] * t + i * 2.3)
            e = _rot((ab_local[0] + (ex + ox) * k, (ey + oy) * k), body)
            img = self._img("egg", pose["body"] + i * 40, tint)
            out.append((img, _topleft(img, to_screen(x + e[0], y + e[1]))))
        hd = _rot((pose["head"], 0.0), body)
        img = self._img("head", pose["body"], tint)
        out.append((img, _topleft(img, to_screen(x + hd[0], y + hd[1]))))
        out.extend(self.overlay_blits(c, pose, to_screen))
        return out

    def overlay_blits(self, c, pose: dict, to_screen) -> list:
        spec = balance.BOSS_RIGS[self.key]
        body = math.radians(pose["body"])
        ey = _rot((pose["head"] - spec["head_forward"] + spec["eyes_forward"], 0.0), body)
        img = self._img("eyes", pose["body"], pose["tint"])
        return [(img, _topleft(img, to_screen(c.x + ey[0], c.y - pose["height"] + ey[1])))]
