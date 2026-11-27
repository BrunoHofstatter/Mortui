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
                       "BOSS_RIGS", "CARRIER_BABY_POSE",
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
        self.boss.draw_floor(target, cam, now)
        self.uniques.draw_floor(target, cam, now)
        self._draw_creatures(target, cam)
        self.hazards.draw_creature_extras(target, cam, now, self._held)
        self.barricades.draw_planks(target, cam, now)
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
            self.player_rig.draw(target, cam, p, self.world.time)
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
        for wave in self.world.moving_shots:
            if wave.gun.key == "slime_gun":
                if self.world.visibility.shows(wave.x, wave.y):
                    pos = cam.world_to_screen(wave.x * px, wave.y * px)
                    radius = max(2, round(balance.SLIME_RADIUS * px))
                    pygame.draw.circle(target, balance.SLIME_COLOR, pos, radius + 1)
                    pygame.draw.circle(target, balance.SLIME_CORE, pos, max(1, radius // 2))
                continue
            previous = None
            for offset, point in zip(wave.offsets, wave.points):
                if point is None or not self.world.visibility.shows(*point):
                    previous = None
                    continue
                bend = balance.PULSE_ARC_DEPTH * (2 * offset) ** 2
                pos = cam.world_to_screen((point[0] - bend * wave.dx) * px, (point[1] - bend * wave.dy) * px)
                pygame.draw.circle(target, balance.PULSE_CORE, pos, balance.PULSE_POINT_PX)
                if previous:
                    pygame.draw.line(target, balance.PULSE_COLOR, previous, pos, balance.PULSE_LINE_PX)
                    pygame.draw.line(target, balance.PULSE_CORE, previous, pos)
                previous = pos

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
