"""Renderer: reads the world, draws it. Never changes state.

Slice 0: baked map chunks, placeholder doors / gates / plank rows on top. Slice 1: camera zoom (view
surface, scaled once). Slice 3: the player through its part rig (render/rigs.py).
Slice 4: creatures (the lane dummy: normal / hit flash / dead images made at load) and shot effects
(render/effects.py, fed by events through the scene).
Slice 5: creatures through their part rigs (render/rigs.CreatureRig, balance.CREATURE_RIGS) or, for keys
whose art isn't built yet, a labeled stand-in circle; the wind-up glow (orange, additive, pre-rendered in
WINDUP_GLOW_LEVELS steps) and the death fade (the rig is drawn into a scratch surface, darkened and faded).
Slice 6: barricades (render/barricades.py): boards over the creatures inside, fallen boards on the floor
under the creatures, wood bits, the repair ring. Fed by "barricade" events through the scene.
Slice 8: doors, gates and armor stands (render/objects.py: swing / slide animations from "map" events, the gold
glow on what E would use), room darkness (render/lighting.py, multiplied over everything but the player and
the shot effects) and hidden creatures: a creature is drawn only while its tile's rooms are lit
(world.visibility.shows; a closet's creatures go with their barricade's room).
Slice 12: lighting (render/lighting.py): the light image (room darkness x ambient by power + light pools) replaces
the slice 8 darkness; the Alchemy Lab's amber channels under the creatures; halos, dust and fireflies (additive)
after the light image; the vignette last (before the dev overlays). Floors and light fixtures are in the chunks.
Slice 13: spiders (render/rigs.SpiderRig; the Translucent Spider drawn see-through with its eyes on top), the
Skeleton (limb rig with the held bone + its purple glow), render/hazards.py: cobwebs and Max Ammo on the floor,
Energy Shield bubbles and pops over the creatures, enemy shots and the Max Ammo glow after the lighting, slow wisps.
Slice 22: the Spider Queen (render/rigs.QueenRig: drop on a thread with her shadow, summon pulse, web / bite tells, the
HP lock's gray shimmer, the death curl), the brood egg sacs on the floor and the summon glow (render/boss.py).
Slice 2: dev overlays (test mode) are drawn into the world view, after the world and before zoom scaling,
through the `overlays(target, cam)` callable the scene passes in. The renderer itself knows nothing of them.
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.render.assets import Assets
from mortui.render.barricades import BarricadeLook
from mortui.render.bob import BobLook
from mortui.render.boss import BossLook
from mortui.render.camera import Camera
from mortui.render.effects import Effects
from mortui.render.hazards import HazardLook
from mortui.render.lighting import Lighting
from mortui.render.mapbake import MapChunks
from mortui.render.objects import ObjectLook
from mortui.render.machines import MachineLook
from mortui.render.perks import PerkLook
from mortui.render.rigs import PlayerRig, make_rig
from mortui.render.uniques import UniqueLook
from mortui.systems import interact
from mortui.world.world import World


class Renderer:
    def __init__(self, world: World, assets: Assets, region: tuple[int, int, int, int] | None = None):
        self.world = world
        self.state = world.map
        self.assets = assets
        self.chunks = MapChunks(self.state, assets, region)     # region: the main menu bakes only its corner
        self.chunks_drawn = 0
        self._view: pygame.Surface | None = None       # zoomed view (test mode `cam zoom`)
        self.player_rig = PlayerRig(assets)            # every part rasterized and rotated now, not in play
        self.effects = Effects()
        self.barricades = BarricadeLook(world, assets)
        self.bob = BobLook(world, assets)              # Bob the Builder? temporary plank wall (slice 36)
        self.objects = ObjectLook(world, assets)
        self.lighting = Lighting(world)
        self.hazards = HazardLook(world, assets)
        self.perks = PerkLook(world, assets)           # perk stations, Golden Bullets flash, tonic pulse (slice 20)
        self.machines = MachineLook(world, assets)     # the Upgrade Machine, its sparks, stun / bleed looks (slice 21)
        self.boss = BossLook(world, assets)            # brood egg sacs, the summon glow (slice 22)
        self.uniques = UniqueLook(world, assets)       # Rainbow trails, the Sniper CRIT (slice 27)
        self._held: list = []                          # this frame's held-bone glow points
        self._focus = None                            # what E would use this frame (the glows read it)
        self.creatures_hidden = 0
        self.creature_imgs: dict[str, tuple] = {}
        self.rigs: dict = {}
        self.standins: dict[str, tuple] = {}
        self.glows: dict[str, list] = {}
        self.creatures_drawn = 0
        self.show_labels = False
        self.show_player = True                        # the main menu's background hides the player (slice 24)
        self._label_cache: dict[str, pygame.Surface] = {}
        self.load_creatures()

    def load_creatures(self) -> None:
        """Everything creatures need, made now so nothing is rasterized during play: the dummy's images
        (normal, white flash, dead), a rig per key in CREATURE_RIGS, a labeled circle (normal, white) for
        every other ENEMIES key (stand-ins), the wind-up glows."""
        self.creature_imgs = {}
        px = balance.TILE_PX
        size = max(1, round(balance.DUMMY_HITBOX_RADIUS * 2 * px))
        img = self.assets.image(balance.DUMMY_LOOK, (size, size))
        white = img.copy()
        white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        dead = img.copy()
        dead.fill(balance.COLOR_DUMMY_DEAD_TINT, special_flags=pygame.BLEND_RGB_MULT)
        self.creature_imgs[balance.DUMMY_LOOK] = (img, white, dead)
        self.rigs = {key: make_rig(self.assets, key) for key in balance.CREATURE_RIGS if key in balance.ENEMIES}
        self.rigs.update({key: make_rig(self.assets, key) for key in balance.BOSS_RIGS if key in balance.BOSSES})
        self.standins = {}
        self.glows = {}
        for key, row in list(balance.ENEMIES.items()) + list(balance.BOSSES.items()):
            r = row["hitbox"] / 2
            self.standins[key] = self._standin_images(key, r)   # also used by `art circle` for rigged creatures
            self.glows[key] = self._glow_images(r)
        # Pre-rendered additive glows for ignited Slime Balls (1 / 2 / 3+ bounces) & Pulse Cannon waves
        self._slime_fire_glows = [
            self._radial_glow(balance.COLOR_BURN_MID, max(4, round(balance.SLIME_FIRE_GLOW_RADIUS * px * (0.75 + 0.2 * i))),
                              0.45 + 0.18 * i)
            for i in range(3)
        ]
        self._pulse_glow = self._radial_glow(balance.PULSE_COLOR, max(4, round(0.75 * px)), 0.55)
        # Slices 33-34: cached rotated Tech Charge & Robotic Boomerang world sprites + additive amber glows
        step = balance.RIG_ANGLE_STEP
        n_ang = 360 // step
        cw, ch = balance.C4_DRAW_SIZE
        c4_base = self.assets.image("tech_charge_held", (max(4, round(cw * px)), max(4, round(ch * px))))
        c4_mini = self.assets.image("tech_charge_held",
                                    (max(4, round(cw * balance.C4_MINI_DRAW_SCALE * px)),
                                     max(4, round(ch * balance.C4_MINI_DRAW_SCALE * px))))
        self._c4_imgs = [pygame.transform.rotate(c4_base, -ai * step).convert_alpha() for ai in range(n_ang)]
        self._c4_mini_imgs = [pygame.transform.rotate(c4_mini, -ai * step).convert_alpha() for ai in range(n_ang)]
        self._c4_glow = self._radial_glow(balance.COLOR_C4_AMBER, max(4, round(balance.C4_LED_GLOW_RADIUS * px)), 0.65)
        bm_d = max(4, round(balance.BOOMERANG_DRAW_SIZE * px))
        bm_base = self.assets.image("boomerang_held", (bm_d, bm_d))
        bm_parked = bm_base.copy()
        bm_parked.fill(balance.BOOMERANG_PARKED_TINT, special_flags=pygame.BLEND_RGB_MULT)
        self._bm_imgs = [pygame.transform.rotate(bm_base, -ai * step).convert_alpha() for ai in range(n_ang)]
        self._bm_parked_imgs = [pygame.transform.rotate(bm_parked, -ai * step).convert_alpha() for ai in range(n_ang)]
        self._bm_glow = self._radial_glow(balance.COLOR_BOOMERANG_TRAIL, max(4, round(balance.BOOMERANG_GLOW_RADIUS * px)), 0.52)

    @staticmethod
    def _radial_glow(color, rad: int, strength: float) -> pygame.Surface:
        cr, cg, cb = color
        surf = pygame.Surface((rad * 2, rad * 2))
        for i in range(rad, 0, -1):
            f = ((1 - i / rad) ** 1.35) * strength
            pygame.draw.circle(surf, (round(cr * f), round(cg * f), round(cb * f)), (rad, rad), i)
        return surf.convert()

    def _standin_images(self, key: str, r: float) -> tuple:
        """A circle of the hitbox with the key written on it (plan 2.6: a labeled shape)."""
        px = balance.TILE_PX
        d = max(2, round(r * 2 * px))
        label = self.assets.font("ui", balance.STANDIN_FONT_SIZE).render(key, True, balance.STANDIN_LABEL_COLOR)
        w, h = max(d, label.get_width()), max(d, label.get_height())
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.circle(surf, balance.STANDIN_COLOR, (w // 2, h // 2), d // 2)
        pygame.draw.circle(surf, balance.COLOR_OUTLINE, (w // 2, h // 2), d // 2, 1)
        surf.blit(label, label.get_rect(center=(w // 2, h // 2)))
        surf = surf.convert_alpha()
        white = surf.copy()
        white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        scratch = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        return surf, white, scratch

    def _glow_images(self, r: float) -> list:
        """Orange wind-up glow in WINDUP_GLOW_LEVELS brightness steps (RGB on black, drawn with ADD)."""
        px = balance.TILE_PX
        rad = max(2, round(r * balance.WINDUP_GLOW_SCALE * px))
        cr, cg, cb = balance.COLOR_WINDUP_GLOW
        levels = []
        for lv in range(1, balance.WINDUP_GLOW_LEVELS + 1):
            k = lv / balance.WINDUP_GLOW_LEVELS
            surf = pygame.Surface((rad * 2, rad * 2))
            for i in range(rad, 0, -1):
                f = (1 - i / rad) * k
                pygame.draw.circle(surf, (round(cr * f), round(cg * f), round(cb * f)), (rad, rad), i)
            levels.append(surf.convert())
        return levels

    def cached_rotations(self) -> int:
        return len(self.player_rig.cache) + sum(r.cached() for r in self.rigs.values())

    # Values that change how already-loaded images look: F5 clears the asset caches for them.
    _ASSET_NAMES = ("SVG_SCALE", "SHAPE_FALLBACK_COLOR", "FONT_FILES", "COLOR_OUTLINE")
    _CREATURE_NAMES = ("DUMMY_LOOK", "DUMMY_HITBOX_RADIUS", "COLOR_DUMMY_DEAD_TINT", "TILE_PX", "ENEMIES", "BOSSES",
                       "BOSS_RIGS", "CARRIER_BABY_POSE", "SLIME_FIRE_GLOW_RADIUS", "COLOR_BURN_MID", "PULSE_COLOR",
                       "C4_DRAW_SIZE", "C4_MINI_DRAW_SCALE", "C4_LED_GLOW_RADIUS", "COLOR_C4_AMBER",
                       "BOOMERANG_DRAW_SIZE", "BOOMERANG_GLOW_RADIUS", "BOOMERANG_PARKED_TINT", "COLOR_BOOMERANG_TRAIL",
                       "CREATURE_RIGS", "RIG_ANGLE_STEP", "STANDIN_COLOR", "STANDIN_LABEL_COLOR", "COLOR_WINDUP_GLOW",
                       "WINDUP_GLOW_SCALE", "WINDUP_GLOW_LEVELS", "STANDIN_FONT_SIZE", "STANDIN_FACING_PX")
    _LABEL_NAMES = ("LABEL_FONT_SIZE", "LABEL_BG_ALPHA", "COLOR_LABEL_TEXT")

    def refresh(self, changed: list[str]) -> None:
        """After F5: reload what was copied at creation. (Baked map values need a map reload.)"""
        if any(name in changed for name in self._ASSET_NAMES):
            self.assets.clear()
            self.player_rig.load()
            self.load_creatures()
            self.barricades.load()
            self.bob.load()
            self.objects.load()
            self.hazards.load()
            self.perks.load()
            self.machines.load()
            self.boss.load()
            self.chunks.bake()                          # props use the art (slice 11)
            self._label_cache.clear()
        else:
            self.player_rig.refresh(changed)
            if any(name in changed for name in self._CREATURE_NAMES):
                self.load_creatures()
            if any(name in changed for name in self._LABEL_NAMES):
                self._label_cache.clear()
        self.effects.refresh(changed)
        self.barricades.refresh(changed)
        self.bob.refresh(changed)
        self.objects.refresh(changed)
        self.lighting.refresh(changed)
        self.hazards.refresh(changed)
        self.perks.refresh(changed)
        self.machines.refresh(changed)
        self.boss.refresh(changed)
        self.uniques.refresh(changed)

    def draw(self, target: pygame.Surface, cam: Camera, overlays=None) -> None:
        """Draw the world. At zoom 1 straight onto the target; zoomed (test mode) into a view surface of
        the camera's size, then scaled onto the target. `overlays(view, cam)` draws on top of the world."""
        sx, sy = self.effects.shake_offset(self.world.time)
        ox, oy = cam.x, cam.y
        if sx or sy:
            cam.x = ox + sx / cam.zoom
            cam.y = oy + sy / cam.zoom
        try:
            if cam.zoom == 1 and (cam.w, cam.h) == target.get_size():
                self._draw_world(target, cam)
                if overlays is not None:
                    overlays(target, cam)
                return
            size = (cam.w, cam.h)
            if self._view is None or self._view.get_size() != size:
                self._view = pygame.Surface(size).convert()
            self._draw_world(self._view, cam)
            if overlays is not None:
                overlays(self._view, cam)
            pygame.transform.scale(self._view, target.get_size(), target)
        finally:
            cam.x, cam.y = ox, oy

    def _draw_world(self, target: pygame.Surface, cam: Camera) -> None:
        target.fill(balance.COLOR_BACKGROUND)
        self.chunks_drawn = self.chunks.draw(target, cam.x, cam.y)
        self.lighting.draw_circuits(target, cam)
        self._draw_map_objects(target, cam)
        now = self.world.time
        self.effects.draw_decals(target, cam, now)
        self.hazards.draw_floor(target, cam, now)
        self.barricades.draw_floor(target, cam, now)
        self.bob.draw_floor(target, cam, now)
        self.boss.draw_floor(target, cam, now)
        self.uniques.draw_floor(target, cam, now)
        self._draw_creatures(target, cam)
        self.hazards.draw_creature_extras(target, cam, now, self._held)
        self.barricades.draw_planks(target, cam, now)
        self.bob.draw_wall(target, cam, now)
        vis = self.world.visibility
        self.lighting.draw(target, cam, vis)
        self.lighting.draw_glows(target, cam, vis)
        self.hazards.draw_bright(target, cam, now)
        self.boss.draw_bright(target, cam, now)
        self.uniques.draw_bright(target, cam, now)
        self.objects.draw_bright(target, cam, now)
        self.objects.draw_switch_bright(target, cam, now)
        self.objects.draw_clue_bright(target, cam, now, self._focus)
        self.perks.draw_bright(target, cam)
        self.machines.draw_bright(target, cam, now)
        p = self.world.player
        if p is not None and self.show_player:
            self.player_rig.draw(target, cam, p, self.world.time, self.world)
            self.hazards.draw_player_status(target, cam, now)
        self._draw_moving_shots(target, cam)
        self.effects.draw(target, cam, self.world.time)
        self.perks.draw_fx(target, cam, now)
        self.machines.draw_fx(target, cam, now)
        self.uniques.draw_fx(target, cam, now)
        self.lighting.draw_vignette(target)
        if self.show_labels:
            self._draw_labels(target, cam)

    def _draw_moving_shots(self, target, cam):
        px = balance.TILE_PX
        now = self.world.time
        for wave in self.world.moving_shots:
            key = wave.gun.key
            if key == "slime_gun":
                self._draw_slime_ball(target, cam, wave, px, now)
            elif key == "tech_charge":
                self._draw_tech_charge(target, cam, wave, px, now)
            elif key == "boomerang":
                self._draw_boomerang(target, cam, wave, px, now)
            else:
                self._draw_pulse_wave(target, cam, wave, px, now)

    def _draw_tech_charge(self, target, cam, charge, px: int, now: float) -> None:
        if not self.world.visibility.shows(charge.x, charge.y):
            return
        sx, sy = cam.world_to_screen(charge.x * px, charge.y * px)
        step = balance.RIG_ANGLE_STEP
        n_ang = len(self._c4_imgs)
        imgs = self._c4_mini_imgs if charge.mini else self._c4_imgs
        if charge.state == "fly":
            lift = math.sin(math.pi * charge.arc_frac) * balance.C4_THROW_ARC_HEIGHT * px
            sh_w = max(4, round(0.45 * px * (0.75 if charge.mini else 1.0)))
            sh_h = max(3, round(0.28 * px * (0.75 if charge.mini else 1.0)))
            pygame.draw.ellipse(target, (18, 14, 16), (round(sx) - sh_w // 2, round(sy) - sh_h // 2 + 2, sh_w, sh_h))
            ang_deg = math.degrees(charge.angle) + charge.state_time * 320.0
            img = imgs[round(ang_deg / step) % n_ang]
            target.blit(img, (round(sx) - img.get_width() // 2, round(sy - lift) - img.get_height() // 2))
            return
        # Landed charge block with steady blinking amber LED (faster double-pulse on U3 2nd blast)
        img = imgs[round(math.degrees(charge.angle) / step) % n_ang]
        target.blit(img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2))
        fast = charge.double_blast and charge.blasts_left == 1
        period = balance.C4_BLINK_FAST_PERIOD if fast else balance.C4_BLINK_PERIOD
        phase = ((now - (charge.landed_at or 0.0)) % period) / period
        lit = phase < 0.45
        if lit:
            g = self._c4_glow
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            rad = max(2, balance.C4_LED_PX - (1 if charge.mini else 0))
            pygame.draw.circle(target, balance.COLOR_C4_AMBER, (round(sx), round(sy)), rad)
            pygame.draw.circle(target, balance.COLOR_C4_AMBER_CORE, (round(sx), round(sy)), max(1, rad // 2))
        # Subtle expanding amber pulse ring on the blink beat so placed charges read unmistakably in combat
        ring_r = round((0.26 + 0.50 * phase) * px * (0.8 if charge.mini else 1.0))
        if phase < 0.65 and ring_r > 2:
            fade = 1.0 - phase / 0.65
            col = tuple(round(c * fade) for c in balance.COLOR_C4_AMBER)
            pygame.draw.circle(target, col, (round(sx), round(sy)), ring_r, 2 if fast else 1)

    def _draw_boomerang(self, target, cam, bm, px: int, now: float) -> None:
        if not self.world.visibility.shows(bm.x, bm.y):
            return
        sx, sy = cam.world_to_screen(bm.x * px, bm.y * px)
        # Fading amber motion trail while flying out or returning (doc 12 B2)
        if bm.state in ("out", "return") and len(bm.trail) >= 2:
            pts = [cam.world_to_screen(tx * px, ty * px) for tx, ty in bm.trail]
            n = len(pts) - 1
            for i in range(n):
                f = (i + 1) / n
                w_outer = max(1, round(balance.BOOMERANG_TRAIL_WIDTH_PX * f))
                col = tuple(round(c * (0.28 + 0.72 * f)) for c in balance.COLOR_BOOMERANG_TRAIL)
                pygame.draw.line(target, col, pts[i], pts[i + 1], w_outer)
                if f > 0.45:
                    core_w = max(1, w_outer // 3)
                    pygame.draw.line(target, balance.COLOR_BOOMERANG_CORE, pts[i], pts[i + 1], core_w)
        # U3 Vortex swirling inward wind arcs & pull perimeter (doc 05 §6.3)
        if bm.state == "spin" and bm.vortex:
            pr_px = balance.BOOMERANG_PULL_RADIUS * px
            swirl_base = now * balance.BOOMERANG_VORTEX_SWIRL_SPEED
            # Subtle perimeter swirl ring
            perim = tuple(round(c * 0.42) for c in balance.COLOR_BOOMERANG_VORTEX)
            pygame.draw.circle(target, perim, (round(sx), round(sy)), max(4, round(pr_px)), 1)
            n_arcs = balance.BOOMERANG_VORTEX_ARCS
            for k in range(n_arcs):
                a0 = swirl_base + k * (math.tau / n_arcs)
                arc_pts = []
                for s in range(10):
                    t = s / 9.0
                    rad = pr_px * (1.0 - 0.72 * t)
                    ang = a0 + t * 1.65
                    arc_pts.append((sx + math.cos(ang) * rad, sy + math.sin(ang) * rad))
                col = tuple(round(c * (0.55 + 0.35 * (0.5 + 0.5 * math.sin(now * 10 + k))))
                            for c in balance.COLOR_BOOMERANG_VORTEX)
                pygame.draw.lines(target, col, False, arc_pts, 2)
                # Bright tip streaking inward
                pygame.draw.circle(target, balance.COLOR_BOOMERANG_CORE, (round(arc_pts[-1][0]), round(arc_pts[-1][1])), 2)
        # U2 / U3 Spin shred blade-blur ring & sparks
        if bm.state == "spin":
            g = self._bm_glow
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            shred_r = max(4, round(balance.BOOMERANG_DRAW_SIZE * 0.56 * px))
            pygame.draw.circle(target, balance.COLOR_BOOMERANG_TRAIL, (round(sx), round(sy)), shred_r,
                               balance.BOOMERANG_SHRED_RING_PX)
            pygame.draw.circle(target, balance.COLOR_BOOMERANG_CORE, (round(sx), round(sy)),
                               max(2, shred_r - 2), 1)
            for k in range(4):
                ang = now * 16.0 + k * (math.pi / 2)
                r1 = shred_r + 2
                r2 = shred_r + 7
                pygame.draw.line(target, balance.COLOR_BOOMERANG_CORE,
                                 (sx + math.cos(ang) * r1, sy + math.sin(ang) * r1),
                                 (sx + math.cos(ang + 0.25) * r2, sy + math.sin(ang + 0.25) * r2), 2)
        elif bm.state in ("out", "return"):
            g = self._bm_glow
            target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        step = balance.RIG_ANGLE_STEP
        imgs = self._bm_parked_imgs if bm.state == "parked" else self._bm_imgs
        img = imgs[round(bm.spin_angle / step) % len(imgs)]
        target.blit(img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2))

    def _draw_slime_ball(self, target, cam, wave, px: int, now: float) -> None:
        if not self.world.visibility.shows(wave.x, wave.y):
            return
        # Visually emerge from the barrel on launch without changing physics (doc 05 §2 center origin).
        vx, vy = wave.x, wave.y
        if wave.bounces == 0 and wave.distance < balance.SLIME_VISUAL_BLEND:
            shift = balance.MUZZLE_FORWARD * (1.0 - wave.distance / balance.SLIME_VISUAL_BLEND)
            cand_x, cand_y = vx + wave.dx * shift, vy + wave.dy * shift
            if not self.world.map.blocks_shots(math.floor(cand_x), math.floor(cand_y)):
                vx, vy = cand_x, cand_y
        pos = cam.world_to_screen(vx * px, vy * px)
        bounces = min(3, wave.bounces)
        ignited = wave.level >= 2 and wave.bounces >= 1
        rad = balance.SLIME_DRAW_RADIUS_PX + bounces * balance.SLIME_BOUNCE_GROW_PX
        # Trailing slime drips (doc 12 B2)
        n_drips = balance.SLIME_DRIPS
        nx, ny = -wave.dy, wave.dx
        for i in range(1, n_drips + 1):
            frac = i / (n_drips + 1)
            back = frac * balance.SLIME_DRIP_SPAN
            wob = math.sin(now * 16.0 + i * 2.3 + wave.sid) * 0.08 * frac
            dx_w = vx - wave.dx * back + nx * wob
            dy_w = vy - wave.dy * back + ny * wob
            dp = cam.world_to_screen(dx_w * px, dy_w * px)
            dr = max(1, round((rad * 0.55) * (1.0 - frac * 0.65)))
            col = balance.COLOR_BURN_MID if (ignited and i % 2 == 1) else balance.SLIME_COLOR
            pygame.draw.circle(target, balance.COLOR_OUTLINE, dp, dr + 1)
            pygame.draw.circle(target, col, dp, dr)
        # U2 / U3 bounced slime balls catch fire (layered fiery aura, flickering flame tail & wrapping tongues)
        if ignited:
            glow = self._slime_fire_glows[min(2, bounces - 1)]
            target.blit(glow, (round(pos[0]) - glow.get_width() // 2, round(pos[1]) - glow.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
            tail_len = balance.SLIME_FIRE_TAIL_LEN * (0.95 + 0.2 * bounces)
            nf = balance.SLIME_FIRE_FLAMES
            for i in range(nf):
                lat = ((i - (nf - 1) / 2.0) / max(1.0, (nf - 1) / 2.0)) * (rad * 0.85)
                flick = 0.75 + 0.35 * math.sin(now * balance.SLIME_FLAME_SPEED * 1.3 + i * 2.4 + wave.sid)
                L = tail_len * px * flick * (1.0 - 0.2 * abs(lat) / max(1.0, rad))
                base_x = pos[0] + nx * lat + wave.dx * (rad * 0.15)
                base_y = pos[1] + ny * lat + wave.dy * (rad * 0.15)
                side_w = max(2.5, rad * 0.65)
                tip_wob = math.sin(now * 19.0 + i * 1.9 + wave.sid) * 3.5
                tip = (base_x - wave.dx * L + nx * tip_wob, base_y - wave.dy * L + ny * tip_wob)
                p_l = (base_x + nx * side_w, base_y + ny * side_w)
                p_r = (base_x - nx * side_w, base_y - ny * side_w)
                pygame.draw.polygon(target, balance.COLOR_BURN_OUTER, (p_l, tip, p_r))
                mid_tip = (base_x - wave.dx * (L * 0.70) + nx * tip_wob * 0.6,
                           base_y - wave.dy * (L * 0.70) + ny * tip_wob * 0.6)
                m_l = (base_x + nx * (side_w * 0.60), base_y + ny * (side_w * 0.60))
                m_r = (base_x - nx * (side_w * 0.60), base_y - ny * (side_w * 0.60))
                pygame.draw.polygon(target, balance.COLOR_BURN_MID, (m_l, mid_tip, m_r))
                core_tip = (base_x - wave.dx * (L * 0.42), base_y - wave.dy * (L * 0.42))
                c_l = (base_x + nx * (side_w * 0.30), base_y + ny * (side_w * 0.30))
                c_r = (base_x - nx * (side_w * 0.30), base_y - ny * (side_w * 0.30))
                pygame.draw.polygon(target, balance.COLOR_BURN_CORE, (c_l, core_tip, c_r))
            # Rising crown flame licking up off the top of the burning slime ball
            fh = (rad * 1.35 + bounces * 2.0) * (0.85 + 0.25 * math.sin(now * balance.SLIME_FLAME_SPEED + wave.sid))
            fw = rad * 0.75
            lean = math.sin(now * 15.0 + wave.sid) * 2.5
            bx, by = pos[0], pos[1] - rad * 0.15
            pygame.draw.polygon(target, balance.COLOR_BURN_OUTER,
                                [(bx - fw, by), (bx + lean, by - fh), (bx + fw, by)])
            pygame.draw.polygon(target, balance.COLOR_BURN_MID,
                                [(bx - fw * 0.62, by), (bx + lean * 0.7, by - fh * 0.72), (bx + fw * 0.62, by)])
            pygame.draw.polygon(target, balance.COLOR_BURN_CORE,
                                [(bx - fw * 0.3, by), (bx + lean * 0.4, by - fh * 0.4), (bx + fw * 0.3, by)])
        # Main glossy green slime ball (outline, two-tone green body, top-left specular highlight)
        rim = balance.COLOR_BURN_MID if ignited else balance.COLOR_OUTLINE
        pygame.draw.circle(target, balance.COLOR_OUTLINE, pos, rad + 2)
        if ignited:
            pygame.draw.circle(target, rim, pos, rad + 1)
        pygame.draw.circle(target, balance.SLIME_DARK, pos, rad)
        pygame.draw.circle(target, balance.SLIME_COLOR, (pos[0] - 1, pos[1] - 1), max(2, rad - 1))
        hi_r = max(2, rad // 3)
        pygame.draw.circle(target, balance.SLIME_CORE, (pos[0] - rad // 3, pos[1] - rad // 3), hi_r)
        if ignited:
            # Tiny hot spark orbiting the rim so the ball clearly burns even head-on
            ang = now * 11.0 + wave.sid
            sx = pos[0] + math.cos(ang) * (rad + 2)
            sy = pos[1] + math.sin(ang) * (rad + 2)
            pygame.draw.circle(target, balance.COLOR_BURN_CORE, (round(sx), round(sy)), 2)

    @staticmethod
    def _catmull_chain(pts: list[tuple[float, float]], subdiv: int) -> list[tuple[float, float]]:
        """Smoothly subdivide a polyline of >=2 points via centripetal-like Catmull-Rom interpolation."""
        if len(pts) < 2 or subdiv <= 1:
            return pts
        out = []
        n = len(pts)
        for i in range(n - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(n - 1, i + 2)]
            for s in range(subdiv):
                t = s / subdiv
                t2 = t * t
                t3 = t2 * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                           + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                           + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                out.append((x, y))
        out.append(pts[-1])
        return out

    def _draw_pulse_wave(self, target, cam, wave, px: int, now: float) -> None:
        # Visually emerge cleanly from the flared muzzle (physics still runs from player center per doc 05 §2).
        blocked = self.world.map.blocks_shots
        vis = self.world.visibility
        ax = wave.x + wave.dx * wave.distance
        ay = wave.y + wave.dy * wave.distance
        if not wave.returning:
            t_launch = min(1.0, wave.distance / balance.PULSE_VISUAL_BLEND)
            shift_fwd = balance.PULSE_MUZZLE_FORWARD * (1.0 - t_launch)
            w_scale = (balance.PULSE_MUZZLE_WIDTH / max(1e-6, wave.width)) * (1.0 - t_launch) + t_launch
            arc_depth = balance.PULSE_ARC_DEPTH * (0.12 + 0.88 * t_launch)
            fade = 1.0
        else:
            shift_fwd = 0.0
            w_scale = 1.0
            arc_depth = -balance.PULSE_ARC_DEPTH * 0.75   # curves toward the return direction while recalling
            fade = min(1.0, wave.distance / 0.7)
        if fade <= 0.05:
            return
        waiting = wave.wait_until is not None
        pulse_k = (0.78 + 0.22 * math.sin(now * 22.0 + wave.sid)) if waiting else 1.0
        # Build contiguous visible runs of surviving wave points (wall cuts split the arc cleanly)
        runs: list[list[tuple[float, float]]] = []
        cur: list[tuple[float, float]] = []
        for offset, point in zip(wave.offsets, wave.points):
            if point is None or not vis.shows(*point):
                if cur:
                    runs.append(cur)
                    cur = []
                continue
            # Scale lateral spread smoothly from muzzle width to full width during launch
            lx = ax + (point[0] - ax) * w_scale
            ly = ay + (point[1] - ay) * w_scale
            bend = arc_depth * (2 * offset) ** 2
            net_fwd = shift_fwd - bend
            vx = lx + wave.dx * net_fwd
            vy = ly + wave.dy * net_fwd
            # Keep visually shifted points from drawing inside a solid wall
            if net_fwd > 0 and blocked(math.floor(vx), math.floor(vy)):
                vx, vy = lx - wave.dx * bend, ly - wave.dy * bend
            cur.append(cam.world_to_screen(vx * px, vy * px))
        if cur:
            runs.append(cur)
        if not runs:
            return
        glow_col = balance.PULSE_GLOW
        main_col = balance.PULSE_RECALL_COLOR if wave.returning else balance.PULSE_COLOR
        core_col = balance.PULSE_CORE
        if pulse_k < 1.0 or fade < 1.0:
            k = pulse_k * fade
            glow_col = tuple(round(c * k) for c in glow_col)
            main_col = tuple(round(c * k) for c in main_col)
            core_col = tuple(round(c * k) for c in core_col)
        gw = max(2, round(balance.PULSE_GLOW_PX * fade))
        mw = max(1, round(balance.PULSE_LINE_PX * fade))
        cw = max(1, round(balance.PULSE_CORE_PX * fade))
        trail_dir = 1.0 if wave.returning else -1.0
        trail_dx = wave.dx * trail_dir * 0.24 * px
        trail_dy = wave.dy * trail_dir * 0.24 * px
        for run in runs:
            if len(run) == 1:
                p0 = run[0]
                pygame.draw.circle(target, glow_col, p0, max(2, gw // 2))
                pygame.draw.circle(target, main_col, p0, max(2, mw // 2))
                pygame.draw.circle(target, core_col, p0, balance.PULSE_POINT_PX)
                continue
            smooth = self._catmull_chain(run, balance.PULSE_ARC_SUBDIV)
            # Subtle trailing energy ripple behind the main crescent
            ripple = [(x + trail_dx, y + trail_dy) for x, y in smooth]
            pygame.draw.lines(target, glow_col, False, ripple, max(1, mw // 2))
            # Outer mint aura, main mint wave, crisp bright white-mint leading edge
            pygame.draw.lines(target, glow_col, False, smooth, gw)
            pygame.draw.lines(target, main_col, False, smooth, mw)
            pygame.draw.lines(target, core_col, False, smooth, cw)
            # Glowing tips and midpoint additive sheen
            for tip in (smooth[0], smooth[-1]):
                pygame.draw.circle(target, main_col, tip, max(2, mw // 2 + 1))
                pygame.draw.circle(target, core_col, tip, balance.PULSE_POINT_PX)
            mid = smooth[len(smooth) // 2]
            g = self._pulse_glow
            target.blit(g, (round(mid[0]) - g.get_width() // 2, round(mid[1]) - g.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)

    def _draw_creatures(self, target: pygame.Surface, cam: Camera) -> None:
        """Dying ones first (under the living), then by id. Only those on screen."""
        self.creatures_drawn = 0
        self.creatures_hidden = 0
        self._held = []
        if not self.world.creatures:
            return
        vis = self.world.visibility
        px = balance.TILE_PX
        now = self.world.time
        w, h = target.get_size()
        margin = balance.CREATURE_DRAW_MARGIN * px   # rigs and glows reach past the hitbox
        ox, oy = cam.x, cam.y
        force_circle = self.assets.force_step == "circle"

        def to_screen(x, y):
            return x * px - ox, y * px - oy

        blits = []
        for c in sorted(self.world.creatures, key=lambda c: (not c.dead, c.id)):
            pop_x, pop_y = self.effects.hit_pop(c.id, now)
            sx, sy = to_screen(c.x + pop_x, c.y + pop_y)
            if not (-margin < sx < w + margin and -margin < sy < h + margin):
                continue
            if not vis.shows(c.x, c.y):                # dark / tease room: not drawn (doc 12 A7)
                self.creatures_hidden += 1
                continue
            self.creatures_drawn += 1
            if c.family == "dummy":
                imgs = self.creature_imgs[balance.DUMMY_LOOK]
                img = imgs[2] if c.dead else (imgs[1] if 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH
                                              else imgs[0])
                blits.append((img, (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)))
                continue
            rig = None if force_circle else self.rigs.get(c.key)
            if rig is None:
                target.fblits(blits)
                blits = []
                self._standin(target, c, now, sx, sy)
                continue
            pose = rig.pose(c, now)
            if pose.get("held_at") is not None:
                self._held.append(pose["held_at"])
            if pose["glow"] > 0:
                target.fblits(blits)
                blits = []
                self._glow(target, c.key, pose["glow"], sx, sy)
            if pose["dying"]:
                target.fblits(blits)
                blits = []
                self._faded(target, rig.scratch, c, rig.blits, pose, sx, sy)
            elif pose["alpha"] < 255:                   # Translucent Spider: see-through, eyes on top
                target.fblits(blits)
                blits = []
                self._see_through(target, rig, c, pose, sx, sy)
            else:
                if pop_x or pop_y:
                    px_dx, px_dy = pop_x * px, pop_y * px
                    blits.extend(rig.blits(c, pose, lambda x, y, dx=px_dx, dy=px_dy: (x * px - ox + dx, y * px - oy + dy)))
                else:
                    blits.extend(rig.blits(c, pose, to_screen))
        target.fblits(blits)

    def _label_surface(self, text: str) -> pygame.Surface:
        surf = self._label_cache.get(text)
        if surf is None:
            t = self.assets.text("ui", balance.LABEL_FONT_SIZE, text, balance.COLOR_LABEL_TEXT)
            surf = pygame.Surface((t.get_width() + 8, t.get_height() + 2), pygame.SRCALPHA)
            surf.fill((0, 0, 0, balance.LABEL_BG_ALPHA))
            surf.blit(t, (4, 1))
            surf = surf.convert_alpha()
            self._label_cache[text] = surf
        return surf

    def _draw_labels(self, target: pygame.Surface, cam: Camera) -> None:
        """`labels on` (doc 13 §13.12): creature names above visible living creatures."""
        if not self.world.creatures:
            return
        vis = self.world.visibility
        px = balance.TILE_PX
        w, h = target.get_size()
        ox, oy = cam.x, cam.y
        blits = []
        for c in self.world.creatures:
            if c.dead:
                continue
            if not vis.shows(c.x, c.y):
                continue
            sx = round(c.x * px - ox)
            sy = round((c.y - c.hitbox) * px - oy) - 4
            if not (-80 < sx < w + 80 and -40 < sy < h + 40):
                continue
            lbl = self._label_surface(c.key if hasattr(c, "key") else c.look)
            blits.append((lbl, (sx - lbl.get_width() // 2, sy - lbl.get_height())))
        if blits:
            target.fblits(blits)

    def _glow(self, target, key: str, k: float, sx: float, sy: float) -> None:
        levels = self.glows.get(key)
        if not levels:
            return
        lv = max(1, min(len(levels), math.ceil(k * len(levels))))
        g = levels[lv - 1]
        target.blit(g, (round(sx) - g.get_width() // 2, round(sy) - g.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)

    def _faded(self, target, scratch, c, make_blits, pose, sx, sy) -> None:
        """A dying creature: drawn whole into the scratch surface, darkened, then blitted with its fade."""
        scratch.fill((0, 0, 0, 0))
        half_w, half_h = scratch.get_width() / 2, scratch.get_height() / 2
        px = balance.TILE_PX
        scratch.fblits(make_blits(c, pose, lambda x, y: ((x - c.x) * px + half_w, (y - c.y) * px + half_h)))
        scratch.fill((*balance.COLOR_CREATURE_DEAD_TINT, 255), special_flags=pygame.BLEND_RGBA_MULT)
        scratch.set_alpha(pose["alpha"])
        target.blit(scratch, (round(sx - half_w), round(sy - half_h)))
        scratch.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def _see_through(self, target, rig, c, pose, sx, sy) -> None:
        """Body parts into the scratch surface, blitted at pose["alpha"]; the overlay parts (eyes) at full."""
        scratch = rig.scratch
        scratch.fill((0, 0, 0, 0))
        half_w, half_h = scratch.get_width() / 2, scratch.get_height() / 2
        px = balance.TILE_PX

        def local(x, y):
            return (x - c.x) * px + half_w, (y - c.y) * px + half_h

        scratch.fblits(rig.blits(c, pose, local))
        scratch.set_alpha(pose["alpha"])
        target.blit(scratch, (round(sx - half_w), round(sy - half_h)))
        scratch.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

        def world(x, y):
            return (x - c.x) * px + sx, (y - c.y) * px + sy

        target.fblits(rig.overlay_blits(c, pose, world))

    def _standin(self, target, c, now, sx, sy) -> None:
        """The labeled circle + a facing tick; glow on wind-ups, white on hits, fade when dying. Honors
        `anim` like the rigs (timed states loop)."""
        surf, white, scratch = self.standins[c.key]
        px = balance.TILE_PX
        state = c.anim or c.state
        forced = c.anim is not None
        flash = 0 <= now - c.last_hit_time < balance.CREATURE_HIT_FLASH
        if state == "windup":
            windup = c.stats["windup"]
            since = (now % windup) if forced else now - (c.windup_start if c.windup_start is not None else now)
            self._glow(target, c.key, min(1.0, max(0.0, since / windup)), sx, sy)
            flash = flash or since < balance.WINDUP_FLASH_TIME
        elif state == "hurt" and forced:
            flash = (now % (2 * balance.CREATURE_HIT_FLASH)) < balance.CREATURE_HIT_FLASH
        img = white if flash and state != "dying" else surf
        top = (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)
        if state == "dying":
            t = (now % balance.DEATH_FADE_TIME) if forced else c.state_time
            k = min(1.0, t / balance.DEATH_FADE_TIME)
            scratch.fill((0, 0, 0, 0))
            scratch.blit(img, (0, 0))
            scratch.fill((*balance.COLOR_CREATURE_DEAD_TINT, 255), special_flags=pygame.BLEND_RGBA_MULT)
            scratch.set_alpha(round(255 * (1 - k)))
            target.blit(scratch, top)
            scratch.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)
            return
        # Visual knockback lean offset for stand-ins (rigged creatures rotate by knock_lean)
        kb = math.hypot(c.kbx, c.kby)
        if kb > balance.CREATURE_KNOCKBACK_STOP and not c.dead:
            k = min(1.0, kb / balance.CREATURE_KNOCKBACK_DECAY) * balance.CREATURE_HIT_POP * px
            sx += (c.kbx / kb) * k
            sy += (c.kby / kb) * k
            top = (round(sx) - img.get_width() // 2, round(sy) - img.get_height() // 2)
        target.blit(img, top)
        r = c.hitbox * px
        pygame.draw.line(target, balance.STANDIN_FACING_COLOR, (sx, sy),
                         (sx + math.cos(c.facing) * r, sy + math.sin(c.facing) * r), balance.STANDIN_FACING_PX)

    def _draw_map_objects(self, target: pygame.Surface, cam: Camera) -> None:
        """Doors, gates and armor stands, on top of the baked floor (they change during play), with the gold
        glow on what E would use. Plank rows: BarricadeLook."""
        p = self.world.player
        focus = interact.target(self.world, p) if p is not None and not p.dead else None
        self._focus = focus
        self.perks.draw_stations(target, cam)
        self.machines.draw_machines(target, cam)
        self.objects.draw(target, cam, self.world.time, focus)
