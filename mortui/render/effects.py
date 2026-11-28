"""Game feel & combat effects (doc 12 B2, B7, D6): tracers, muzzle flashes, sparks, wall dust, melee arcs,
hit / death particles per creature family, short-lived floor decals with a cap, screen shake (player hit,
explosions, boss slams — never your own shots), and creature visual hit pop.

Reads events only, never changes the world (events are one-way). Lifetimes run on GAME time, so freezing the
game freezes every effect in place and automation is deterministic (no global random).
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance

_GOLDEN = 2.399963                       # radians: deterministic angular spread without random
_DECAL_VARIANTS = 3
_SMOKE_STEPS = 6


class Effects:
    NAMES = (
        "MUZZLE_FLASH_RADIUS", "COLOR_MUZZLE_FLASH", "PULSE_COLOR", "SLIME_COLOR", "TILE_PX", "EFFECTS_MAX",
        "PARTICLES_MAX", "DECAL_MAX", "DECAL_HIT_RADIUS", "DECAL_KILL_RADIUS", "DECAL_BULLET_RADIUS",
        "DECAL_EXPLOSION_RADIUS", "DECAL_SPLASH_RADIUS", "DECAL_SLIME_RADIUS",
        "DECAL_ALPHA", "DECAL_COLORS", "WALL_DUST_RADIUS", "COLOR_WALL_DUST", "BOMB_RADIUS", "COLOR_BLAST_SMOKE",
        "BLAST_SMOKE_ALPHA", "C4_RADIUS", "COLOR_PLAYER_BLAST_SMOKE", "PLAYER_BLAST_SMOKE_ALPHA",
    )

    def __init__(self):
        self.items: deque = deque(maxlen=balance.EFFECTS_MAX)
        self.particles: deque = deque(maxlen=balance.PARTICLES_MAX)
        self.decals: deque = deque(maxlen=balance.DECAL_MAX)
        self.shakes: list[tuple[float, float, float, int]] = []    # (time, dur, mag_px, seed)
        self.hit_pops: dict[int, tuple[float, float, float]] = {}  # creature id -> (time, dx, dy)
        self.shake_enabled = True
        self.particles_enabled = True
        self._seq = 0
        self._flash: pygame.Surface | None = None
        self._smoke: list[pygame.Surface] = []          # enemy blast smoke puffs, growing (made in load)
        self._dust: list[pygame.Surface] = []
        self._decals: dict[tuple[str, str, int], pygame.Surface] = {}
        self.load()

    def load(self) -> None:
        """Pre-render muzzle flash, wall dust steps, and floor decals (never allocate during play)."""
        px = balance.TILE_PX
        # Muzzle flash glows (gold default, mint-teal for Pulse Cannon, green-gold for Slime Gun)
        r = max(2, round(balance.MUZZLE_FLASH_RADIUS * px))
        self._flash = self._make_flash(r, balance.COLOR_MUZZLE_FLASH)
        self._flash_by_weapon = {
            "pulse_cannon": self._make_flash(max(2, round(r * 1.25)), balance.PULSE_COLOR),
            "slime_gun": self._make_flash(r, balance.SLIME_COLOR),
        }

        # Enemy blast smoke puffs: SMOKE_STEPS growing sizes (doc 12 B7: heavy black smoke)
        self._smoke = []
        r_full = balance.BOMB_RADIUS * px
        for i in range(_SMOKE_STEPS):
            rad = max(2, round(r_full * (0.22 + 0.25 * i / (_SMOKE_STEPS - 1))))
            s = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*balance.COLOR_BLAST_SMOKE, balance.BLAST_SMOKE_ALPHA), (rad, rad), rad)
            self._smoke.append(s.convert_alpha())

        # Player Tech Charge light smoke puffs (doc 12 B7: distinctly lighter than enemy black smoke)
        self._light_smoke = []
        r_c4 = balance.C4_RADIUS * px
        for i in range(_SMOKE_STEPS):
            rad = max(2, round(r_c4 * (0.18 + 0.20 * i / (_SMOKE_STEPS - 1))))
            s = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*balance.COLOR_PLAYER_BLAST_SMOKE, balance.PLAYER_BLAST_SMOKE_ALPHA), (rad, rad), rad)
            self._light_smoke.append(s.convert_alpha())

        # Wall dust puff sprites in 4 fade steps
        dr = max(2, int(balance.WALL_DUST_RADIUS))
        dc = balance.COLOR_WALL_DUST
        self._dust = []
        for step in range(4):
            alpha = round(170 * (1.0 - step / 4.0))
            rad = dr + step
            s = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*dc, alpha), (rad + 1, rad + 1), rad)
            self._dust.append(s.convert_alpha())

        # Floor decals per (style, size_kind, variant)
        self._decals = {}
        radii = {
            "hit": balance.DECAL_HIT_RADIUS,
            "kill": balance.DECAL_KILL_RADIUS,
            "bullet": balance.DECAL_BULLET_RADIUS,
            "scorch": balance.DECAL_EXPLOSION_RADIUS,
            "splash": balance.DECAL_SPLASH_RADIUS,
            "slime": balance.DECAL_SLIME_RADIUS,
        }
        alpha = int(balance.DECAL_ALPHA)
        for style, rgb in balance.DECAL_COLORS.items():
            if style == "bullet":
                kinds = ("bullet",)
            elif style == "scorch":
                kinds = ("scorch",)
            elif style == "purple_splat":
                kinds = ("splash",)
            elif style == "slime_splat":
                kinds = ("slime",)
            else:
                kinds = ("hit", "kill")
            for kind in kinds:
                rad_px = max(2, round(radii[kind] * px))
                for var in range(_DECAL_VARIANTS):
                    self._decals[(style, kind, var)] = self._make_decal(rgb, rad_px, alpha, kind, var)

        if self.items.maxlen != balance.EFFECTS_MAX:
            self.items = deque(self.items, maxlen=balance.EFFECTS_MAX)
        if self.particles.maxlen != balance.PARTICLES_MAX:
            self.particles = deque(self.particles, maxlen=balance.PARTICLES_MAX)
        if self.decals.maxlen != balance.DECAL_MAX:
            self.decals = deque(self.decals, maxlen=balance.DECAL_MAX)

    @staticmethod
    def _make_flash(r: int, color) -> pygame.Surface:
        surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        cr, cg, cb = color
        for i in range(r, 0, -1):
            f = i / r
            a = round(255 * (1 - f) ** 1.5)
            pygame.draw.circle(surf, (round(cr * (1 - f * 0.45)), round(cg * (1 - f * 0.45)), round(cb * (1 - f * 0.45)), a),
                               (r, r), i)
        return surf.convert_alpha()

    def _make_decal(self, rgb: tuple[int, int, int], rad_px: int, alpha: int, kind: str, var: int) -> pygame.Surface:
        pad = max(3, rad_px // 2 + 2)
        side = (rad_px + pad) * 2
        cx = cy = side // 2
        surf = pygame.Surface((side, side), pygame.SRCALPHA)
        if kind == "scorch":
            # Soft charred outer ring + darker center
            for i in range(rad_px, 0, -2):
                f = i / rad_px
                a = round(alpha * (1 - f * f) * 0.85)
                pygame.draw.circle(surf, (*rgb, a), (cx, cy), i)
        elif kind == "bullet":
            pygame.draw.circle(surf, (*rgb, alpha), (cx, cy), rad_px)
            pygame.draw.circle(surf, (80, 72, 66, alpha // 2), (cx, cy), max(1, rad_px - 1), 1)
        else:
            # Organic multi-droplet splat (deterministic per variant)
            pygame.draw.circle(surf, (*rgb, alpha), (cx, cy), max(2, round(rad_px * 0.72)))
            blobs = 4 if kind == "hit" else 7
            for i in range(blobs):
                ang = (var * 2.1 + i * _GOLDEN)
                dist = rad_px * (0.45 + 0.45 * ((i * 0.37 + var * 0.23) % 1.0))
                br = max(1, round(rad_px * (0.22 + 0.24 * (((i + var) * 0.41) % 1.0))))
                bx = round(cx + math.cos(ang) * dist)
                by = round(cy + math.sin(ang) * dist)
                pygame.draw.circle(surf, (*rgb, round(alpha * 0.88)), (bx, by), br)
        return surf.convert_alpha()

    def refresh(self, changed: list[str]) -> None:
        if any(n in changed for n in self.NAMES):
            self.load()

    def clear(self) -> None:
        self.items.clear()
        self.particles.clear()
        self.decals.clear()
        self.shakes.clear()
        self.hit_pops.clear()

    def count(self) -> int:
        return len(self.items) + len(self.particles) + len(self.decals)

    # ---- screen shake & creature hit pop ---------------------------------------------------------
    def add_shake(self, now: float, mag_px: float, duration: float) -> None:
        if mag_px <= 0 or duration <= 0:
            return
        self._seq += 1
        self.shakes.append((now, duration, float(mag_px), self._seq))

    def shake_offset(self, now: float) -> tuple[float, float]:
        """Current camera shake offset in world/screen pixels. Zero when disabled."""
        if not self.shakes:
            return 0.0, 0.0
        alive = []
        ox = oy = 0.0
        freq = balance.SHAKE_FREQ
        for t0, dur, mag, seed in self.shakes:
            age = now - t0
            if 0.0 <= age < dur:
                alive.append((t0, dur, mag, seed))
                k = 1.0 - age / dur
                amp = mag * k * k
                p1 = seed * _GOLDEN
                p2 = seed * (_GOLDEN * 1.73) + 1.1
                ox += math.sin(age * freq + p1) * amp
                oy += math.cos(age * freq * 1.17 + p2) * amp
        self.shakes = alive
        if not self.shake_enabled:
            return 0.0, 0.0
        cap = balance.SHAKE_MAX_PX
        d = math.hypot(ox, oy)
        if d > cap and d > 1e-9:
            ox, oy = ox / d * cap, oy / d * cap
        return ox, oy

    def hit_pop(self, cid: int, now: float) -> tuple[float, float]:
        """Small visual recoil offset (tiles) on a creature right after taking a hit."""
        pop = self.hit_pops.get(cid)
        if pop is None:
            return 0.0, 0.0
        t0, dx, dy = pop
        age = now - t0
        dur = balance.CREATURE_HIT_POP_TIME
        if age < 0.0 or age >= dur:
            if age >= dur:
                self.hit_pops.pop(cid, None)
            return 0.0, 0.0
        k = (1.0 - age / dur) * balance.CREATURE_HIT_POP
        return dx * k, dy * k

    # ---- events -> effects -----------------------------------------------------------------------
    def on_event(self, ev) -> None:
        d = ev.data
        kind = ev.kind
        if kind == "weapon":
            what = d.get("what")
            if what == "shot":
                if d.get("stop") == "throw":
                    return
                self.items.append(("tracer", ev.time, d))
                self.items.append(("flash", ev.time, d))
                # A Shotgun blast: one spark / dust / scuff per pellet end (the event's x1, y1 is the middle one).
                ends = [{"x1": x, "y1": y, "stop": stop, "angle": a, "shot": d.get("shot", 0) + i}
                        for i, (x, y, stop, a) in enumerate(d["pellets"])] if d.get("pellets") else [d]
                for e in ends:
                    if e.get("stop") in ("wall", "creature"):
                        self.items.append(("spark", ev.time, e))
                    if e.get("stop") == "wall" and self.particles_enabled:
                        self._spawn_wall_dust(ev.time, e["x1"], e["y1"], e["angle"], e.get("shot", 0))
                        self._add_decal(ev.time, e["x1"], e["y1"], "bullet", "bullet")
            elif what == "swing_hit":
                self.items.append(("arc", ev.time, d))
            elif what == "bounce" and self.particles_enabled and "x" in d and "y" in d:
                self._add_decal(ev.time, d["x"], d["y"], "slime_splat", "slime")
                self._spawn_family_particles(ev.time, d["x"], d["y"], "slime", balance.SLIME_BOUNCE_PARTICLES,
                                             0.0, spread=math.pi, directional=False)
                if d.get("ignited"):
                    self._spawn_family_particles(ev.time, d["x"], d["y"], "fire", balance.SLIME_BOUNCE_PARTICLES,
                                                 0.0, spread=math.pi, directional=False)
        elif kind == "hit" and d.get("shield"):
            return                                       # an Energy Shield took it: the pop (render/hazards.py)
        elif kind == "hit":
            cid = d.get("target")
            dx, dy = float(d.get("dx", 0.0)), float(d.get("dy", 0.0))
            if cid is not None and (dx or dy):
                self.hit_pops[cid] = (ev.time, dx, dy)
            if self.particles_enabled and "x" in d and "y" in d:
                look = d.get("look") or d.get("family") or "zombie"
                fam = balance.CREATURE_PARTICLE_FAMILY.get(look, "ichor")
                ang = math.atan2(dy, dx) if (dx or dy) else 0.0
                self._spawn_family_particles(ev.time, d["x"], d["y"], fam, balance.HIT_PARTICLE_COUNT,
                                             ang, spread=1.15, directional=bool(dx or dy))
                sx = d["x"] + dx * 0.25
                sy = d["y"] + dy * 0.25
                self._add_decal(ev.time, sx, sy, fam, "hit")
        elif kind == "kill":
            if self.particles_enabled and "x" in d and "y" in d:
                look = d.get("look") or d.get("family") or "zombie"
                fam = balance.CREATURE_PARTICLE_FAMILY.get(look, "ichor")
                self._spawn_family_particles(ev.time, d["x"], d["y"], fam, balance.KILL_PARTICLE_COUNT,
                                             0.0, spread=math.pi, directional=False)
                self._add_decal(ev.time, d["x"], d["y"], fam, "kill")
        elif kind == "hurt":
            if "final" in d and not d.get("blocked") and not d.get("status"):
                self.add_shake(ev.time, balance.SHAKE_HIT_PX, balance.SHAKE_HIT_TIME)
        elif kind == "projectile":
            if self.particles_enabled and d.get("splash_radius", 0.0) > 0 and "x" in d and "y" in d:
                self._add_decal(ev.time, d["x"], d["y"], "purple_splat", "splash")
        elif kind == "explosion":
            self.add_shake(ev.time, balance.SHAKE_EXPLOSION_PX, balance.SHAKE_EXPLOSION_TIME)
            if "x" in d and "y" in d:
                if d.get("style") == "player":
                    self.items.append(("player_blast", ev.time, d))
                    if self.particles_enabled:
                        self._add_decal(ev.time, d["x"], d["y"], "scorch", "scorch")
                        self._spawn_family_particles(ev.time, d["x"], d["y"], "fire", balance.PLAYER_BLAST_SPARKS,
                                                     0.0, spread=math.pi, directional=False)
                elif self.particles_enabled:
                    self._add_decal(ev.time, d["x"], d["y"], "scorch", "scorch")
                    if d.get("style") == "enemy":
                        self.items.append(("blast", ev.time, d))
                    self._spawn_family_particles(ev.time, d["x"], d["y"], "ash_bone", balance.BLAST_DEBRIS_COUNT,
                                                 0.0, spread=math.pi, directional=False)
        elif kind == "boss_slam":
            self.add_shake(ev.time, balance.SHAKE_BOSS_SLAM_PX, balance.SHAKE_BOSS_SLAM_TIME)

    def _add_decal(self, now: float, x: float, y: float, style: str, size_kind: str) -> None:
        if (style, size_kind, 0) not in self._decals:
            style = "ichor"
            if (style, size_kind, 0) not in self._decals:
                return
        self._seq += 1
        var = self._seq % _DECAL_VARIANTS
        self.decals.append((now, x, y, style, size_kind, var))

    def _spawn_family_particles(self, now: float, x: float, y: float, fam: str, count: int,
                                base_angle: float, spread: float, directional: bool) -> None:
        palette = balance.PARTICLE_PALETTES.get(fam, balance.PARTICLE_PALETTES["ichor"])
        plen = len(palette)
        life = balance.HIT_PARTICLE_TIME
        spd = balance.HIT_PARTICLE_SPEED
        size = balance.HIT_PARTICLE_SIZE
        for k in range(count):
            self._seq += 1
            if directional:
                ang = base_angle + math.sin(self._seq * _GOLDEN) * spread
            else:
                ang = (self._seq * _GOLDEN) % (2 * math.pi)
            speed = spd * (0.45 + 0.75 * ((self._seq * 0.37) % 1.0))
            color = palette[k % plen]
            psz = size if (k % 3) else max(2, size + 1)
            self.particles.append(("chip", now, life, x, y, math.cos(ang) * speed, math.sin(ang) * speed, color, psz))

    def _spawn_wall_dust(self, now: float, x: float, y: float, shot_angle: float, shot_id: int) -> None:
        back = shot_angle + math.pi
        life = balance.WALL_DUST_TIME
        spd = balance.WALL_DUST_SPEED
        for k in range(balance.WALL_DUST_COUNT):
            self._seq += 1
            ang = back + math.sin((shot_id + self._seq) * _GOLDEN) * 1.1
            speed = spd * (0.5 + 0.6 * ((k * 0.43) % 1.0))
            self.particles.append(("dust", now, life, x, y, math.cos(ang) * speed, math.sin(ang) * speed,
                                   balance.COLOR_WALL_DUST, 0))

    # ---- drawing: floor decals (under creatures & fallen planks) ---------------------------------
    def draw_decals(self, target: pygame.Surface, cam, now: float) -> None:
        if not self.particles_enabled or not self.decals:
            return
        life = balance.DECAL_TIME
        fade = balance.DECAL_FADE_TIME
        while self.decals and now - self.decals[0][0] > life:
            self.decals.popleft()
        if not self.decals:
            return
        px = balance.TILE_PX
        ox, oy = cam.x, cam.y
        w, h = target.get_size()
        blits = []
        fading = []
        for t0, x, y, style, kind, var in self.decals:
            age = now - t0
            if age < 0.0 or age > life:
                continue
            img = self._decals.get((style, kind, var))
            if img is None:
                continue
            iw, ih = img.get_size()
            sx = round(x * px - ox) - iw // 2
            sy = round(y * px - oy) - ih // 2
            if sx + iw < 0 or sy + ih < 0 or sx > w or sy > h:
                continue
            left = life - age
            if left > fade:
                blits.append((img, (sx, sy)))
            else:
                fading.append((img, (sx, sy), round(255 * max(0.0, left) / fade)))
        if blits:
            target.fblits(blits)
        for img, pos, a in fading:
            img.set_alpha(a)
            target.blit(img, pos)
            img.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    # ---- drawing: shot effects & particles (above creatures / darkness) --------------------------
    def draw(self, target: pygame.Surface, cam, now: float) -> None:
        px = balance.TILE_PX
        if self.items:
            life = {"tracer": balance.TRACER_TIME, "flash": balance.MUZZLE_FLASH_TIME, "spark": balance.SPARK_TIME,
                    "arc": balance.SWING_ARC_TIME, "blast": balance.BLAST_SMOKE_TIME,
                    "player_blast": balance.PLAYER_BLAST_SMOKE_TIME}
            styles = balance.TRACER_STYLE
            max_life = max(list(life.values()) + [v[0] for v in styles.values()])
            while self.items and now - self.items[0][1] > max_life:
                self.items.popleft()
            for kind, t, d in self.items:
                age = now - t
                limit = styles[d.get("weapon")][0] if kind == "tracer" and d.get("weapon") in styles else life[kind]
                if age < 0 or age > limit:
                    continue
                if kind == "tracer":
                    self._tracer(target, cam, d, px, age)
                elif kind == "flash":
                    self._muzzle(target, cam, d, px)
                elif kind == "spark":
                    if self.particles_enabled:
                        self._spark(target, cam, d, px, age / balance.SPARK_TIME)
                elif kind == "arc":
                    self._arc(target, cam, d, px, age / balance.SWING_ARC_TIME)
                elif kind == "blast":
                    self._blast(target, cam, d, px, age)
                elif kind == "player_blast":
                    self._player_blast(target, cam, d, px, age)
        if self.particles_enabled and self.particles:
            self._draw_particles(target, cam, now, px)

    def _draw_particles(self, target: pygame.Surface, cam, now: float, px: int) -> None:
        max_life = max(balance.HIT_PARTICLE_TIME, balance.WALL_DUST_TIME)
        while self.particles and now - self.particles[0][1] > max_life:
            self.particles.popleft()
        if not self.particles:
            return
        ox, oy = cam.x, cam.y
        w, h = target.get_size()
        dust_sprites = self._dust
        n_dust = len(dust_sprites)
        dust_blits = []
        for pkind, t0, life, x0, y0, vx, vy, color, size in self.particles:
            age = now - t0
            if age < 0.0 or age > life:
                continue
            f = age / life
            # Fast ease-out drag: x = x0 + vx * t * (1 - 0.5*f)
            drag = age * (1.0 - 0.55 * f)
            sx = round((x0 + vx * drag) * px - ox)
            sy = round((y0 + vy * drag) * px - oy)
            if sx < -12 or sy < -12 or sx > w + 12 or sy > h + 12:
                continue
            if pkind == "dust":
                idx = min(n_dust - 1, int(f * n_dust))
                img = dust_sprites[idx]
                dust_blits.append((img, (sx - img.get_width() // 2, sy - img.get_height() // 2)))
            else:
                sz = max(1, round(size * (1.0 - 0.5 * f)))
                target.fill(color, (sx - sz // 2, sy - sz // 2, sz, sz))
        if dust_blits:
            target.fblits(dust_blits)

    def _tracer(self, target, cam, d, px, age: float = 0.0) -> None:
        """Every player shot: a white-gold core with the weapon's glow (doc 12 B2). Per-weapon look from
        TRACER_STYLE: the Sniper's thick lingering streak, the Ray Gun's full beam, short moving streaks for
        Shotgun pellets and Laser bolts; the Rainbow Rifle's glow cycles red / green / blue per bullet."""
        weapon = d.get("weapon")
        style = balance.TRACER_STYLE.get(weapon)
        if style is None:
            style = (balance.TRACER_TIME, balance.TRACER_CORE_PX, balance.TRACER_GLOW_PX, None, False)
        life, core, glow_px, seg, moves = style
        if weapon == "rainbow":
            glows = balance.RAINBOW_GLOWS
            glow = glows[d.get("n", 0) % len(glows)]
        else:
            glow = balance.SHOT_GLOW.get(weapon, balance.COLOR_SHOT_GLOW_DEFAULT)
        fade = max(0.0, 1.0 - age / life)
        if not moves and life > balance.TRACER_TIME:     # lingering beams thin out as they fade
            glow_px = max(1, round(glow_px * (0.4 + 0.6 * fade)))
        x0, y0 = d["x0"], d["y0"]
        rays = [(x, y, a) for x, y, _stop, a in d["pellets"]] if d.get("pellets") else [(d["x1"], d["y1"], d["angle"])]
        for x1, y1, ang in rays:
            length = math.hypot(x1 - x0, y1 - y0)
            start = min(balance.MUZZLE_FORWARD, length)
            end = length
            if seg is not None:
                if moves:                                 # a streak flying from the muzzle to the end over its life
                    head = start + (length - start) * min(1.0, age / life)
                    end = min(length, head + seg * 0.5)
                    start = max(start, end - seg)
                else:
                    start = max(start, length - seg)
            if end <= start:
                continue
            c, s_ = math.cos(ang), math.sin(ang)
            a = cam.world_to_screen((x0 + c * start) * px, (y0 + s_ * start) * px)
            b = cam.world_to_screen((x0 + c * end) * px, (y0 + s_ * end) * px)
            pygame.draw.line(target, glow, a, b, glow_px)
            pygame.draw.line(target, balance.COLOR_SHOT_CORE, a, b, core)

    def _muzzle(self, target, cam, d, px) -> None:
        ang = d["angle"]
        weapon = d.get("weapon")
        fwd = balance.PULSE_MUZZLE_FORWARD if weapon == "pulse_cannon" else balance.MUZZLE_FORWARD
        mx = (d["x0"] + math.cos(ang) * fwd) * px
        my = (d["y0"] + math.sin(ang) * fwd) * px
        sx, sy = cam.world_to_screen(mx, my)
        img = self._flash_by_weapon.get(weapon, self._flash)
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

    def _blast(self, target, cam, d, px, age: float) -> None:
        """An enemy bomb (doc 12 B7): a dirty fire ring that grows and fades, then heavy black smoke."""
        cx, cy = cam.world_to_screen(d["x"] * px, d["y"] * px)
        r_full = d.get("radius", 2.5) * px
        if age < balance.BLAST_TIME:
            f = age / balance.BLAST_TIME
            r = r_full * (0.35 + 0.65 * f)
            if f < 0.4:
                pygame.draw.circle(target, balance.COLOR_BLAST_CORE, (cx, cy), max(2, round(r * 0.55)))
            pygame.draw.circle(target, balance.COLOR_BLAST_FIRE, (cx, cy), max(2, round(r)),
                               max(1, round(6 * (1 - f))))
        f = age / balance.BLAST_SMOKE_TIME
        if f > 1 or not self.particles_enabled:
            return
        steps = self._smoke
        img = steps[min(len(steps) - 1, int(f * len(steps)))]
        rad = img.get_width() // 2
        img.set_alpha(round(255 * (1 - f)))
        for k in range(balance.BLAST_SMOKE_PUFFS):
            a = k * _GOLDEN + d["x"]
            dist = r_full * (0.25 + 0.6 * f) * (0.6 + 0.4 * ((k * 0.37) % 1.0))
            target.blit(img, (cx + math.cos(a) * dist - rad, cy + math.sin(a) * dist - rad - f * px))
        img.set_alpha(255)   # 255, not None: None drops per-pixel blending (black boxes)

    def _player_blast(self, target, cam, d, px, age: float) -> None:
        """Player Tech Charge blast (doc 12 B2, B7): bright white-gold flash, crisp orange fireball ring, light smoke."""
        cx, cy = cam.world_to_screen(d["x"] * px, d["y"] * px)
        r_full = d.get("radius", balance.C4_RADIUS) * px
        if age < balance.PLAYER_BLAST_TIME:
            f = age / balance.PLAYER_BLAST_TIME
            r = r_full * (0.28 + 0.72 * (1.0 - (1.0 - f) ** 2))
            if f < 0.35:
                flash_k = 1.0 - f / 0.35
                pygame.draw.circle(target, balance.COLOR_PLAYER_BLAST_FLASH, (round(cx), round(cy)),
                                   max(3, round(r * (0.55 + 0.30 * flash_k))))
            if f < 0.65:
                inner_r = max(2, round(r * 0.74))
                pygame.draw.circle(target, balance.COLOR_PLAYER_BLAST_INNER, (round(cx), round(cy)), inner_r,
                                   max(1, round(5 * (1.0 - f / 0.65))))
            pygame.draw.circle(target, balance.COLOR_PLAYER_BLAST_RING, (round(cx), round(cy)), max(3, round(r)),
                               max(1, round(8 * (1.0 - f))))
        f = age / balance.PLAYER_BLAST_SMOKE_TIME
        if f > 1.0 or not self.particles_enabled:
            return
        steps = self._light_smoke
        img = steps[min(len(steps) - 1, int(f * len(steps)))]
        rad = img.get_width() // 2
        img.set_alpha(round(255 * (1.0 - f)))
        for k in range(balance.PLAYER_BLAST_SMOKE_PUFFS):
            a = k * _GOLDEN + d["x"] + 0.7
            dist = r_full * (0.20 + 0.52 * f) * (0.55 + 0.45 * ((k * 0.41) % 1.0))
            target.blit(img, (cx + math.cos(a) * dist - rad, cy + math.sin(a) * dist - rad - f * px * 0.8))
        img.set_alpha(255)

    def _arc(self, target, cam, d, px, f) -> None:
        cx, cy = cam.world_to_screen(d["x"] * px, d["y"] * px)
        r = (balance.PLAYER_HITBOX_RADIUS + d["reach"] * 0.75) * px
        half = math.radians(d["arc"]) / 2
        sweep = min(1.0, f * 2)                          # sweeps across in the first half, then fades out
        a0 = d["angle"] + half
        n = max(10, round(d["arc"] / 15))
        pts = [(cx + math.cos(a0 - 2 * half * sweep * i / n) * r, cy + math.sin(a0 - 2 * half * sweep * i / n) * r)
               for i in range(n + 1)]
        width = max(1, round(balance.SWING_ARC_PX * (1 - max(0.0, f - 0.5) * 2)))
        if d.get("weapon") == "saber" and not d.get("hilt"):     # a red glowing trail with a white core (B2)
            glow = max(1, round(balance.SABER_ARC_PX * (1 - max(0.0, f - 0.5) * 2)))
            pygame.draw.lines(target, balance.COLOR_SABER_ARC, False, pts, glow)
            pygame.draw.lines(target, balance.COLOR_SABER_CORE, False, pts, width)
            return
        pygame.draw.lines(target, balance.COLOR_SWING_ARC, False, pts, width)
