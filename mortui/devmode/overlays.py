"""Dev overlays (doc 13 §6.1). Test mode only. They only READ the world; they never change it.

Each overlay is on or off by itself: `overlay <name> [on|off]`, `overlay list`, `overlay clear`.
F10 (`hideall`) hides them all. They are drawn into the world view by the renderer (so they follow the
camera and zoom), plus an optional legend in screen space.

Slice 3: `hitboxes` (F3): the player's collision circle, interact radius and aim line.
Slice 4: `hitboxes` adds creature circles; `shots`: each shot's ray and each melee arc, kept
DEV_SHOT_TRACE_TIME of game time, with the creatures it hit numbered in hit order (from events).
Slice 5: `flow` (the ground field's arrows per tile, walking distances when zoomed in, its root and
state; cached per map chunk until the next finished field) and `ai` (per creature: state + how it
steers, the line to where it walks, wind-up timer and the attack_range + MELEE_HIT_LENIENCY ring).
Slice 2: `tiles` (what every tile IS right now, from world/mapstate.py) and `objects` (map objects with
their #id, footprint, barricade plank row / closet / front tiles).
Slice 6: `objects` writes the planks left on every plank tile and the closet slots used per barricade;
`ai` shows a creature inside a barricade with its opening (break / exit / closet steering).
Slice 7: `spawns` (every barricade's walking distance from the finished field, eligible / far / unreachable,
which ones the last wave or release used (core or extra), queue sizes and the held-back count).
Slice 8: `rooms` (every room's name at its middle with visible / tease / dark and its light level, the room(s)
under the player, map icons outlined as seen or not yet seen).
Slice 11: `tiles` also shows the prop tags: every tagged obstacle group outlined with its kind at the middle and
its tag tile boxed; untagged groups (plain blocks) and groups with 2+ tags in red. `objects` labels a prop
tag with its kind.
Slice 12: `lights`: every light's pool radius (its kind's color), #id, kind, room and how lit it is now; the
Alchemy Lab's channels outlined with their power level; each room's ambient light.
Later slices add their own overlays
to OVERLAYS (hitboxes, flow, spawns, ai, shots, rooms…); names are static so scenarios can be checked
without a running game.
"""

from __future__ import annotations

import math
from collections import deque

import pygame

import balance
from mortui.core.commands import CHOICE, ONOFF, Arg
from mortui.world import flowfield
from mortui.world import mapstate as ms

# name -> what it shows (for `overlay list`, Tab completion and scenario checks)
OVERLAYS = {
    "tiles": "every tile's kind right now: # wall, O tall, + low, doors, plank rows, closets; prop tags, untagged groups",
    "objects": "map objects with their #id and footprint; barricade planks / closet / front tiles",
    "hitboxes": "real collision circles (player, creatures, enemy shots), interact radius, aim line, cobweb, "
                "Max Ammo pickup and Splasher flask splash circles (F3)",
    "shots": "each shot's ray and each melee arc for a few seconds, hits numbered in order",
    "flow": "ground flow field: an arrow per tile toward the player, walking distances (zoom in), its root",
    "flowfly": "flying flow field (Bats: `+` is walkable; built only while bats are alive): arrows, distances, root",
    "ai": "per creature: state, steering, where it walks, wind-up timer, attack range + leniency ring, shooters' line "
          "of sight (green clear / red blocked), [shield], [ammo] carrier",
    "spawns": "per barricade: walking distance, eligible / far / unreachable, the last wave's picks, queue sizes",
    "rooms": "each room: visible / tease / dark + its light, the room(s) under you, map icons seen or not",
    "lights": "every light: pool radius, #id, kind, room, how lit; the Alchemy Lab's channels; room ambient light",
    "chest": "every lucky chest: active (gold, phase, uses) / where the next move may go (green) / locked (gray), "
             "locked doors away, interact range",
    "power": "the 3 power switch spots: chosen (amber, power state, menu phase, interact range) / empty floor (gray); "
             "the room-by-room order of the power-on light wave",
    "clue": "the clue spots (gray), this match's note(s) with state + alpha, the reveal radius, the line-of-sight "
            "test from you (green clear / red blocked), a gone / taken note (red)",
    "perks": "every perk station: #id, perk, price, state (buy / red: can't afford / owned / needs power / coming "
             "soon), E's range; the open side panel's close range (E range + MENU_CLOSE_MARGIN, blue)",
    "machines": "the Upgrade / Specialis Machines and Rota Fortunae: #id, power, E's range, the open panel's close range "
                "(blue), selected weapon / card states / the spin; Dragon's Wrath's radius + targets while its panel "
                "is open; "
                "stunned creatures (yellow ring + seconds left) and bleeding ones (dark red ring + dps)",
    "uniques": "slices 27-28's unique upgrades: Rainbow trails, Sniper U3 crit zones, Rifle U3 lone-target ring, "
               "Ray Gun U2/U3 rear aim line, Hammer U2/U3 360-degree reach ring, and Saber U2/U3 front 90-degree block sector",
    "boss": "the Round 10 fight: gates (rule, open / closed) + the lock-in depth, the big-body field's valid tiles "
            "(blue tiles) and root, the queen (hitbox, phase / lock line / mode / steering), her keep band, hug, web and "
            "bite reach, the brood ring (3-8, up to 12 tiles), the last brood spots and the egg sacs",
    "bob": "Bob the Builder? (slice 36): live placement preview (green build, yellow gaps, red hard stops), plus any "
           "active wall's planks per tile, time left, path cost (+20) and attackers",
}

# 8 arrow directions (dx, dy) -> index into the pre-drawn arrow glyphs
_ARROW_DIRS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))

# Tile kind -> (balance.OVERLAY_TILE_COLORS key, letter drawn on the tile)
_TILE_MARKS = {
    ms.WALL_KIND: ("wall", "#"),
    ms.TALL: ("tall", "O"),
    ms.LOW: ("low", "+"),
    ms.DOOR_CLOSED: ("door_closed", "D"),
    ms.DOOR_OPEN: ("door_open", "d"),
    ms.PLANK: ("plank", "P"),
    ms.CLOSET: ("closet", "C"),
    ms.BOB_WALL: ("bob_wall", "B"),
}
_LEGEND = (("wall", "#", "wall"), ("tall", "O", "tall: blocks shots"), ("low", "+", "low: shots pass"),
           ("door_closed", "D", "door closed"), ("door_open", "d", "door open"),
           ("plank", "P", "plank row"), ("closet", "C", "closet"), ("bob_wall", "B", "bob wall"))
_PROP_LEGEND = (("OVERLAY_PROP_TAG_COLOR", "[ ]", "prop tag + kind"),
                ("OVERLAY_PROP_UNTAGGED_COLOR", "[ ]", "untagged / 2 tags"))


def _brighter(c, f: float = 0.5):
    return tuple(round(v + (255 - v) * f) for v in c)


class Overlays:
    def __init__(self, app):
        self.app = app
        self.on: set[str] = set()
        self._tile_chunks: dict[tuple[int, int], tuple[int, int, pygame.Surface]] = {}  # -> (state id, rev, surf)
        self._fills: dict[tuple, pygame.Surface] = {}
        self._labels: dict[tuple, pygame.Surface] = {}
        self.traces: deque = deque(maxlen=256)           # `shots`: {"kind", "time", "data", "hits"}
        self._trace_by_shot: dict[int, dict] = {}
        self._pending: dict[int, list] = {}
        self._splashes: deque = deque(maxlen=32)         # `hitboxes`: (time, x, y, r) of recent flask splashes
        self._flow_chunks: dict[tuple[int, int], tuple] = {}   # -> (field serial, show numbers, surface)
        self._arrows: list | None = None
        self._digits: dict[int, pygame.Surface] = {}

    # ---- `shots` traces (events -> what to draw) -------------------------------------------------
    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "weapon" and d.get("what") in ("shot", "swing_hit", "reflect"):
            trace = {"kind": "arc" if d["what"] == "swing_hit" else "ray", "time": ev.time, "data": d, "hits": []}
            if len(self.traces) == self.traces.maxlen:
                old = self.traces[0]
                self._trace_by_shot.pop(old["data"].get("shot"), None)
            self.traces.append(trace)
            self._trace_by_shot[d.get("shot")] = trace
            for x, y in self._pending.pop(d.get("shot"), []):     # hits that landed before the swing / reflect event
                trace["hits"].append((x, y))
        elif ev.kind == "hit" and d.get("shot", 0) > 0:
            trace = self._trace_by_shot.get(d["shot"])
            if trace is not None and trace["kind"] == "ray":
                trace["hits"].append((d["x"], d["y"]))
            else:
                self._pending.setdefault(d["shot"], []).append((d["x"], d["y"]))
        elif ev.kind == "projectile" and d.get("splash_radius", 0.0) > 0 and "x" in d and "y" in d:
            self._splashes.append((ev.time, d["x"], d["y"], d["splash_radius"]))

    def clear_traces(self) -> None:
        self.traces.clear()
        self._trace_by_shot.clear()
        self._pending = {}
        self._splashes.clear()

    def clear_caches(self) -> None:
        self._tile_chunks.clear()
        self._flow_chunks.clear()
        self._arrows = None
        self._digits.clear()
        self._fills.clear()
        self._labels.clear()

    def set(self, name: str, on: bool) -> None:
        (self.on.add if on else self.on.discard)(name)

    # ---- drawing ---------------------------------------------------------------------------------
    def draw_world(self, target: pygame.Surface, cam, scene) -> None:
        """Into the world view (1:1 world px, before zoom scaling)."""
        state = getattr(scene, "state", None)
        if state is None:
            return
        if "tiles" in self.on:
            self._draw_tiles(target, cam, state)
            self._draw_props(target, cam, state)
        if "objects" in self.on:
            self._draw_objects(target, cam, state, getattr(scene, "world", None))
        if "hitboxes" in self.on:
            self._draw_hitboxes(target, cam, getattr(scene, "world", None))
        if "shots" in self.on:
            self._draw_shots(target, cam, getattr(scene, "world", None))
        if "flow" in self.on:
            self._draw_flow(target, cam, getattr(scene, "world", None))
        if "flowfly" in self.on:
            self._draw_flow(target, cam, getattr(scene, "world", None), fly=True)
        if "ai" in self.on:
            self._draw_ai(target, cam, getattr(scene, "world", None))
        if "spawns" in self.on:
            self._draw_spawns(target, cam, getattr(scene, "world", None))
        if "rooms" in self.on:
            self._draw_rooms(target, cam, getattr(scene, "world", None))
        if "lights" in self.on:
            self._draw_lights(target, cam, getattr(scene, "world", None), getattr(scene, "renderer", None))
        if "chest" in self.on:
            self._draw_chest(target, cam, getattr(scene, "world", None))
        if "power" in self.on:
            self._draw_power(target, cam, getattr(scene, "world", None))
        if "clue" in self.on:
            self._draw_clue(target, cam, getattr(scene, "world", None))
        if "perks" in self.on:
            self._draw_perks(target, cam, getattr(scene, "world", None))
        if "machines" in self.on:
            self._draw_machines(target, cam, getattr(scene, "world", None))
        if "boss" in self.on:
            self._draw_boss(target, cam, getattr(scene, "world", None))
        if "uniques" in self.on:
            self._draw_uniques(target, cam, getattr(scene, "world", None))
        if "bob" in self.on:
            self._draw_bob(target, cam, getattr(scene, "world", None))

    def draw_screen(self, target: pygame.Surface) -> None:
        """Legends, in screen space (bottom-left)."""
        if "flow" in self.on:
            self._flow_legend(target)
        if "flowfly" in self.on:
            self._flow_legend(target, fly=True)
        if "tiles" not in self.on:
            return
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        parts = []
        for key, letter, label in _LEGEND:
            color = balance.OVERLAY_TILE_COLORS[key]
            parts.append((assets.text("ui", size, letter, _brighter(color)), assets.text("ui", size, label, color)))
        for name, letter, label in _PROP_LEGEND:
            color = getattr(balance, name)
            parts.append((assets.text("ui", size, letter, color), assets.text("ui", size, label, color)))
        h = max(s.get_height() for pair in parts for s in pair)
        w = sum(a.get_width() + b.get_width() + 3 * m for a, b in parts) + m
        y = target.get_height() - h - 2 * m
        box = pygame.Surface((w, h + m), pygame.SRCALPHA)
        box.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(box, (m, y - m // 2))
        x = 2 * m
        for a, b in parts:
            target.blit(a, (x, y))
            x += a.get_width() + m
            target.blit(b, (x, y))
            x += b.get_width() + 2 * m

    # `tiles`: one cached surface per map chunk, rebuilt when the map revision changes (doors).
    def _draw_tiles(self, target, cam, state) -> None:
        n = balance.CHUNK_TILES
        px = balance.TILE_PX
        cp = n * px
        sw, sh = target.get_size()
        ox, oy = round(cam.x), round(cam.y)
        cols, rows = -(-state.width // n), -(-state.height // n)
        blits = []
        for cy in range(max(0, oy // cp), min(rows - 1, (oy + sh - 1) // cp) + 1):
            for cx in range(max(0, ox // cp), min(cols - 1, (ox + sw - 1) // cp) + 1):
                cached = self._tile_chunks.get((cx, cy))
                if cached is None or cached[0] != id(state) or cached[1] != state.revision:
                    cached = (id(state), state.revision, self._bake_tiles(state, cx, cy))
                    self._tile_chunks[(cx, cy)] = cached
                blits.append((cached[2], (cx * cp - ox, cy * cp - oy)))
        target.fblits(blits)

    def _bake_tiles(self, state, cx: int, cy: int) -> pygame.Surface:
        n, px = balance.CHUNK_TILES, balance.TILE_PX
        surf = pygame.Surface((n * px, n * px), pygame.SRCALPHA)
        x0, y0 = cx * n, cy * n
        glyphs = {}
        for kind, (key, letter) in _TILE_MARKS.items():
            color = balance.OVERLAY_TILE_COLORS[key]
            glyphs[kind] = ((*color, balance.OVERLAY_TILE_ALPHA),
                            self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, letter, _brighter(color)))
        for y in range(y0, min(y0 + n, state.height)):
            for x in range(x0, min(x0 + n, state.width)):
                mark = glyphs.get(state.kinds[y * state.width + x])
                if mark is None:
                    continue
                rx, ry = (x - x0) * px, (y - y0) * px
                surf.fill(mark[0], (rx + 1, ry + 1, px - 2, px - 2))
                surf.blit(mark[1], mark[1].get_rect(center=(rx + px // 2, ry + px // 2)))
        return surf

    # `tiles` (slice 11): prop groups with their tag and kind; untagged ones in red. Only groups on screen.
    def _draw_props(self, target, cam, state) -> None:
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        lw = balance.OVERLAY_LINE_PX
        for g in getattr(state, "prop_groups", ()):
            x, y, w, h = g.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            if not r.colliderect(view):
                continue
            ok = len(g.tags) == 1
            color = balance.OVERLAY_PROP_TAG_COLOR if ok else balance.OVERLAY_PROP_UNTAGGED_COLOR
            pygame.draw.rect(target, color, r.move(-view.x, -view.y), 1)
            for t in g.tags:
                tr = pygame.Rect(t.x * px - view.x, t.y * px - view.y, px, px)
                pygame.draw.rect(target, color, tr, lw)
            if not g.tags:
                text = "untagged"
            else:
                text = g.kind or "no kind"
                if len(g.tags) > 1:
                    text += f" ({len(g.tags)} tags)"
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(center=(r.centerx - view.x, r.centery - view.y)))

    def _label_text(self, text: str, color) -> pygame.Surface:
        key = (text, tuple(color))
        surf = self._labels.get(key)
        if surf is None:
            if len(self._labels) >= balance.TEXT_CACHE_MAX:     # live values (`lights`) make new texts
                self._labels.clear()
            t = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, color)
            surf = pygame.Surface((t.get_width() + 4, t.get_height()), pygame.SRCALPHA)
            surf.fill((0, 0, 0, balance.OVERLAY_LABEL_ALPHA))
            surf.blit(t, (2, 0))
            self._labels[key] = surf
        return surf

    # `objects`: drawn every frame, only what is on screen.
    def _draw_objects(self, target, cam, state, world=None) -> None:
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        lw = balance.OVERLAY_LINE_PX
        fills = balance.OVERLAY_BARRICADE_FILL
        labels = []
        for obj in state.data.objects:
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            if obj.type == "barricade":
                planks, closet, front = obj.barricade_parts()
                r = r.union(pygame.Rect(front[0][0] * px, front[0][1] * px, px, px)).union(
                    pygame.Rect(front[-1][0] * px, front[-1][1] * px, px, px))
            if not r.colliderect(view):
                continue
            color = balance.OVERLAY_OBJECT_COLORS.get(obj.type, balance.OVERLAY_OBJECT_DEFAULT_COLOR)
            if obj.type == "barricade":
                for part, tiles in (("closet", closet), ("planks", planks), ("front", front)):
                    tile = self._fill(fills[part])
                    target.fblits([(tile, (tx * px - view.x, ty * px - view.y)) for tx, ty in tiles])
                for tx, ty in planks:                      # planks left on every plank tile
                    n = state.planks_at(tx, ty)
                    surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, str(n), color)
                    target.blit(surf, surf.get_rect(center=((tx + 0.5) * px - view.x, (ty + 0.5) * px - view.y)))
                b = getattr(world, "barricades", {}).get(obj.id) if world is not None else None
                if b is not None:
                    from mortui.systems import barricades as bar
                    text = f"slots {bar.slots_used(world, b)}/{b.slots()}" + (f" · {len(b.occupants)} in"
                                                                              if b.occupants else "")
                    surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, color)
                    cx, cy = b.point(b.width / 2, -2.0)
                    target.blit(surf, surf.get_rect(center=(cx * px - view.x, cy * px - view.y)))
                rect = pygame.Rect(x * px - view.x, y * px - view.y, w * px, h * px)
            else:
                rect = r.move(-view.x, -view.y)
            pygame.draw.rect(target, color, rect, lw)
            labels.append((self._label(obj, color), rect))
        for surf, rect in labels:                     # labels last, so outlines never cover them
            target.blit(surf, surf.get_rect(midbottom=(rect.centerx, rect.top - 1)))

    # `hitboxes`: the real circles (from the objects' own hitbox values, not the drawing).
    def _draw_hitboxes(self, target, cam, world) -> None:
        p = getattr(world, "player", None)
        if p is None:
            return
        px = balance.TILE_PX
        lw = balance.OVERLAY_LINE_PX
        center = cam.world_to_screen(p.x * px, p.y * px)
        pygame.draw.circle(target, balance.OVERLAY_INTERACT_COLOR, center, round(balance.INTERACT_RADIUS * px), 1)
        pygame.draw.circle(target, balance.OVERLAY_HITBOX_COLOR, center, round(p.hitbox * px), lw)
        reach = (balance.INTERACT_RADIUS * px)
        end = (center[0] + math.cos(p.facing) * reach, center[1] + math.sin(p.facing) * reach)
        pygame.draw.line(target, balance.OVERLAY_FACING_COLOR, center, end, 1)
        w, h = target.get_size()
        for c in world.creatures:
            sx, sy = cam.world_to_screen(c.x * px, c.y * px)
            r = round(c.hitbox * px)
            if -r < sx < w + r and -r < sy < h + r:
                pygame.draw.circle(target, balance.OVERLAY_CREATURE_COLOR, (sx, sy), r, 1 if c.dead else lw)
        for group, color in ((getattr(world, "projectiles", ()), balance.OVERLAY_ENEMY_SHOT_COLOR),
                             (getattr(world, "webs", ()), balance.OVERLAY_WEB_COLOR),
                             (getattr(world, "pickups", ()), balance.OVERLAY_PICKUP_COLOR)):
            for o in group:
                sx, sy = cam.world_to_screen(o.x * px, o.y * px)
                r = max(1, round(o.hitbox * px))
                if -r < sx < w + r and -r < sy < h + r:
                    pygame.draw.circle(target, color, (sx, sy), r, 1)
        now = world.time
        keep = balance.OVERLAY_SPLASH_TIME
        while self._splashes and now - self._splashes[0][0] > keep:
            self._splashes.popleft()
        for t0, x, y, sr in self._splashes:
            if 0 <= now - t0 <= keep:
                sx, sy = cam.world_to_screen(x * px, y * px)
                r = max(1, round(sr * px))
                if -r < sx < w + r and -r < sy < h + r:
                    pygame.draw.circle(target, balance.OVERLAY_SPLASH_COLOR, (sx, sy), r, 1)

    # `shots`: rays (start -> where they stopped), hits numbered in order, melee arcs (reach to the edge).
    def _draw_shots(self, target, cam, world) -> None:
        if world is None or (not self.traces and not world.moving_shots):
            return
        now = world.time
        px = balance.TILE_PX
        keep = balance.DEV_SHOT_TRACE_TIME
        labels = []
        for wave in world.moving_shots:
            if wave.gun.key == "slime_gun":
                path = [cam.world_to_screen(x * px, y * px) for x, y in wave.path + [(wave.x, wave.y)]]
                pygame.draw.lines(target, balance.OVERLAY_SHOT_COLOR, False, path)
                continue
            if wave.gun.key == "tech_charge":
                c = cam.world_to_screen(wave.x * px, wave.y * px)
                col = balance.COLOR_C4_AMBER if wave.can_detonate(now) else balance.OVERLAY_SHOT_WALL_COLOR
                pygame.draw.circle(target, col, (round(c[0]), round(c[1])), max(2, round(wave.radius * px)), 1)
                pygame.draw.circle(target, col, (round(c[0]), round(c[1])), max(2, round(wave.hitbox * px)), 1)
                tag = f"{'MINI' if wave.mini else 'C4'} x{wave.blasts_left}"
                labels.append((tag, (round(c[0]), round(c[1]))))
                continue
            if wave.gun.key == "boomerang":
                c = cam.world_to_screen(wave.x * px, wave.y * px)
                col = balance.COLOR_BOOMERANG_TRAIL if wave.state != "parked" else balance.OVERLAY_SHOT_WALL_COLOR
                if len(wave.trail) >= 2:
                    pts = [cam.world_to_screen(x * px, y * px) for x, y in wave.trail]
                    pygame.draw.lines(target, col, False, pts, 1)
                pygame.draw.circle(target, col, (round(c[0]), round(c[1])), max(2, round(wave.hitbox * px)), 1)
                if wave.state == "spin" and wave.vortex:
                    pygame.draw.circle(target, balance.COLOR_BOOMERANG_VORTEX, (round(c[0]), round(c[1])),
                                       max(2, round(balance.BOOMERANG_PULL_RADIUS * px)), 1)
                labels.append((f"BM {wave.state}", (round(c[0]), round(c[1]))))
                continue
            for point in wave.points:
                if point is not None:
                    pygame.draw.circle(target, balance.OVERLAY_SHOT_COLOR,
                                       cam.world_to_screen(point[0] * px, point[1] * px), 4, 1)
        for tr in self.traces:
            if not 0 <= now - tr["time"] <= keep:
                continue
            d = tr["data"]
            if tr["kind"] == "ray":
                a = cam.world_to_screen(d["x0"] * px, d["y0"] * px)
                ends = [(x, y, stop) for x, y, stop, _a in d["pellets"]] if d.get("pellets") else \
                    [(d["x1"], d["y1"], d.get("stop"))]                 # a Shotgun blast: every pellet's ray
                for x1, y1, stop in ends:
                    b = cam.world_to_screen(x1 * px, y1 * px)
                    pygame.draw.line(target, balance.OVERLAY_SHOT_COLOR, a, b, 1)
                    if stop != "creature":
                        pygame.draw.circle(target, balance.OVERLAY_SHOT_WALL_COLOR, b, 3, 1)
            else:
                c = cam.world_to_screen(d["x"] * px, d["y"] * px)
                r = d.get("radius", balance.PLAYER_HITBOX_RADIUS + d["reach"]) * px
                if d["arc"] >= 360 - 1e-9:
                    pygame.draw.circle(target, balance.OVERLAY_MELEE_COLOR, (round(c[0]), round(c[1])), max(1, round(r)), 1)
                else:
                    half = math.radians(d["arc"]) / 2
                    pts = [c] + [(c[0] + math.cos(d["angle"] - half + 2 * half * i / 12) * r,
                                  c[1] + math.sin(d["angle"] - half + 2 * half * i / 12) * r) for i in range(13)] + [c]
                    pygame.draw.lines(target, balance.OVERLAY_MELEE_COLOR, False, pts, 1)
            for i, (hx, hy) in enumerate(tr["hits"], 1):
                hp = cam.world_to_screen(hx * px, hy * px)
                pygame.draw.circle(target, balance.OVERLAY_SHOT_HIT_COLOR, hp, 4)
                labels.append((str(i), hp))
        for text, (x, y) in labels:
            surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, balance.OVERLAY_SHOT_HIT_COLOR)
            target.blit(surf, (x + 5, y - surf.get_height()))

    # `flow`: arrows (and distances when zoomed in) baked per map chunk, re-baked when a new field finishes.
    def _draw_flow(self, target, cam, world, fly: bool = False) -> None:
        builder = getattr(world, "flow_fly" if fly else "flow", None) if world is not None else None
        if builder is None or builder.field is None:
            return
        field, grid = builder.field, builder.grid
        n = balance.CHUNK_TILES
        px = balance.TILE_PX
        cp = n * px
        numbers = cam.zoom >= balance.OVERLAY_FLOW_DIST_ZOOM
        sw, sh = target.get_size()
        ox, oy = round(cam.x), round(cam.y)
        cols, rows = -(-grid.width // n), -(-grid.height // n)
        blits = []
        for cy in range(max(0, oy // cp), min(rows - 1, (oy + sh - 1) // cp) + 1):
            for cx in range(max(0, ox // cp), min(cols - 1, (ox + sw - 1) // cp) + 1):
                cached = self._flow_chunks.get((fly, cx, cy))
                if cached is None or cached[0] != field.serial or cached[1] != numbers:
                    cached = (field.serial, numbers, self._bake_flow(field, grid, cx, cy, numbers))
                    self._flow_chunks[(fly, cx, cy)] = cached
                blits.append((cached[2], (cx * cp - ox, cy * cp - oy)))
        target.fblits(blits)
        rx, ry = field.root % grid.width, field.root // grid.width
        pygame.draw.rect(target, balance.OVERLAY_FLOW_ROOT_COLOR, (rx * px - ox, ry * px - oy, px, px),
                         balance.OVERLAY_LINE_PX)

    def _arrow_glyphs(self) -> list:
        if self._arrows is None:
            px = balance.TILE_PX
            color = (*balance.OVERLAY_FLOW_COLOR, balance.OVERLAY_FLOW_ALPHA)
            base = pygame.Surface((px, px), pygame.SRCALPHA)
            c = px / 2
            tail, head, wing = px * 0.3, px * 0.38, px * 0.18
            pygame.draw.line(base, color, (c - tail, c), (c + head, c), 1)
            pygame.draw.polygon(base, color, [(c + head, c), (c + head - wing, c - wing * 0.7),
                                              (c + head - wing, c + wing * 0.7)])
            self._arrows = [pygame.transform.rotate(base, -i * 45) for i in range(8)]
        return self._arrows

    def _digit(self, d: int) -> pygame.Surface:
        surf = self._digits.get(d)
        if surf is None:
            font = self.app.assets.font("ui", balance.OVERLAY_FONT_SIZE)
            surf = font.render(str(d), True, balance.OVERLAY_FLOW_TEXT_COLOR)
            self._digits[d] = surf
        return surf

    def _bake_flow(self, field, grid, cx: int, cy: int, numbers: bool) -> pygame.Surface:
        n, px = balance.CHUNK_TILES, balance.TILE_PX
        surf = pygame.Surface((n * px, n * px), pygame.SRCALPHA)
        arrows = self._arrow_glyphs()
        x0, y0 = cx * n, cy * n
        dist = field.dist
        w = grid.width
        blits = []
        for y in range(y0, min(y0 + n, grid.height)):
            for x in range(x0, min(x0 + n, w)):
                d = dist[y * w + x]
                if d < 0:
                    continue
                rx, ry = (x - x0) * px, (y - y0) * px
                if numbers:
                    g = self._digit(d)
                    blits.append((g, (rx + 1, ry)))
                nxt = flowfield.next_tile(field, grid, x, y)
                if nxt is not None:
                    i = _ARROW_DIRS.index((nxt[0] - x, nxt[1] - y))
                    g = arrows[i]
                    blits.append((g, (rx + (px - g.get_width()) // 2, ry + (px - g.get_height()) // 2)))
        surf.fblits(blits)
        return surf

    def _flow_legend(self, target, fly: bool = False) -> None:
        world = getattr(self.app.scene, "world", None)
        if world is None:
            return
        info = (world.flow_fly if fly else world.flow).debug_info()
        f = (world.flow_fly if fly else world.flow).field
        wtag = f" · weighted (+{balance.BOB_WALL_PATH_COST} Bob)" if (f is not None and getattr(f, "weighted", False)) else ""
        text = ("flying flow · " + f"{world.flyers_alive} flying · " if fly else "flow · ") + " · ".join(
            f"{k} {v}" for k, v in info.items()) + wtag
        surf = self.app.assets.text("ui", balance.FONT_SIZE_DEV, text, balance.OVERLAY_FLOW_TEXT_COLOR)
        m = balance.DEV_TEXT_MARGIN
        y = target.get_height() - surf.get_height() - 2 * m - (surf.get_height() + m if "tiles" in self.on else 0)
        if fly and "flow" in self.on:
            y -= surf.get_height() + m                  # above the ground field's line
        box = pygame.Surface((surf.get_width() + 2 * m, surf.get_height() + m), pygame.SRCALPHA)
        box.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(box, (m, y - m // 2))
        target.blit(surf, (2 * m, y))

    # `ai`: per creature, its state and steering, where it walks, wind-up timer + range ring.
    def _draw_ai(self, target, cam, world) -> None:
        if world is None:
            return
        px = balance.TILE_PX
        now = world.time
        w, h = target.get_size()
        p = world.player
        labels = []
        for c in world.creatures:
            if c.dead or c.family == "dummy":
                continue
            sx, sy = cam.world_to_screen(c.x * px, c.y * px)
            mg = balance.CREATURE_DRAW_MARGIN * px
            if not (-mg < sx < w + mg and -mg < sy < h + mg):
                continue
            if c.goal is not None:
                gx, gy = cam.world_to_screen(c.goal[0] * px, c.goal[1] * px)
                color = balance.OVERLAY_AI_DIRECT_COLOR if c.steer == "direct" else balance.OVERLAY_AI_COLOR
                pygame.draw.line(target, color, (sx, sy), (gx, gy), 1)
            text = f"#{c.id} {c.state} · {c.steer}"
            if getattr(c, "shield", False):
                text += " [shield]"
            if getattr(c, "max_ammo", False):
                text += " [ammo]"
            if c.key == "poison_zombie":
                text += " [poison]"
            if getattr(c, "ranged", False) and p is not None and not p.dead and c.barricade is None:
                if c.edge_distance(p) <= c.reach:
                    clear = c.melee_clear(world, p)
                    color = balance.OVERLAY_LOS_CLEAR_COLOR if clear else balance.OVERLAY_LOS_BLOCKED_COLOR
                    pygame.draw.line(target, color, (sx, sy), cam.world_to_screen(p.x * px, p.y * px), 1)
                    text += " LOS" if clear else " no LOS"
            if getattr(c, "barricade", None) is not None:
                text += f" · #{c.barricade} " + ("-" if c.window is None else ",".join(str(i + 1) for i in c.window))
            if c.state == "fuse":
                pygame.draw.circle(target, balance.OVERLAY_AI_RANGE_COLOR, (sx, sy), round(balance.BOMB_RADIUS * px), 1)
                text += f" FUSE {c.windup_left(now):.2f}s"
            elif c.state == "windup":
                if not getattr(c, "ranged", False):
                    ring = c.hitbox + c.reach + balance.MELEE_HIT_LENIENCY
                    pygame.draw.circle(target, balance.OVERLAY_AI_RANGE_COLOR, (sx, sy), round(ring * px), 1)
                text += f" {c.windup_left(now):.2f}s"
            elif now < c.cooldown_until:
                text += f" cd {c.cooldown_until - now:.1f}"
            labels.append((text, (sx, sy - round(c.hitbox * px) - 2)))
        for text, (x, y) in labels:
            surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, balance.OVERLAY_AI_COLOR)
            target.blit(surf, surf.get_rect(midbottom=(x, y)))
        if p is not None and world.latched_hounds:
            center = cam.world_to_screen(p.x * px, p.y * px)
            pygame.draw.circle(target, balance.OVERLAY_AI_RANGE_COLOR, center, round(balance.HOUND_CIRCLE_RADIUS * px), 1)
        if p is not None and any(c.state == "windup" for c in world.creatures if not c.dead):
            center = cam.world_to_screen(p.x * px, p.y * px)
            pygame.draw.circle(target, balance.OVERLAY_AI_RANGE_COLOR, center, round(p.hitbox * px), 1)

    # `spawns`: the round director's view of the barricades (doc 04 §3.1-§3.4).
    def _draw_spawns(self, target, cam, world) -> None:
        if world is None:
            return
        from mortui.systems import spawner
        px = balance.TILE_PX
        colors = balance.OVERLAY_SPAWN_COLORS
        d = world.rounds
        dists = dict(spawner.barricade_dists(world))
        core = {b for b, _ in d.last_choice[:balance.SPAWN_CORE_COUNT]}
        picked = {b for b, _ in d.last_choice}
        w, h = target.get_size()
        lw = balance.OVERLAY_LINE_PX
        for bid, b in world.barricades.items():
            cx, cy = b.center
            sx, sy = cam.world_to_screen(cx * px, cy * px)
            if not (-px * 8 < sx < w + px * 8 and -px * 8 < sy < h + px * 8):
                continue
            dist = dists.get(bid)
            if bid in picked:
                kind = "core" if bid in core else "extra"
            elif dist is None:
                kind = "unreachable"
            elif dist <= balance.SPAWN_PATH_RADIUS:
                kind = "eligible"
            else:
                kind = "far"
            color = colors[kind]
            (x0, y0), (x1, y1) = b.point(0, -3.0), b.point(b.width, 1.0)
            r = pygame.Rect(min(x0, x1) * px, min(y0, y1) * px, abs(x1 - x0) * px, abs(y1 - y0) * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            pygame.draw.rect(target, color, r, lw * (2 if kind in ("core", "extra") else 1))
            q = len(d.queues.get(bid, ()))
            text = f"#{bid} {'-' if dist is None else str(dist) + 't'} {kind}" + (f" q{q}" if q else "")
            surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, text, color)
            tx, ty = b.point(b.width / 2, 1.6)
            target.blit(surf, surf.get_rect(center=cam.world_to_screen(tx * px, ty * px)))
        if d.held:
            p = world.player
            surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, f"{len(d.held)} held back (cap {d.cap()})",
                                        colors["core"])
            sx, sy = cam.world_to_screen(p.x * px, p.y * px)
            target.blit(surf, surf.get_rect(midtop=(sx, sy + 2 * px)))

    def _draw_chest(self, target, cam, world) -> None:
        if world is None or not getattr(world, "chests", None):
            return
        from mortui.systems import chest
        px = balance.TILE_PX
        colors = balance.OVERLAY_CHEST_COLORS
        st = world.chest
        cands, _rule = chest.move_candidates(world)
        dist = chest.door_distance(world)
        lw = balance.OVERLAY_LINE_PX
        reach = balance.INTERACT_RADIUS * px
        for cid, obj in world.chests.items():
            x, y, w, h = obj.rect
            if cid == st.active:
                kind, text = "active", f"#{cid} ACTIVE {st.phase} uses {st.uses}/{balance.LUCKY_CHEST_USES_BEFORE_MOVE}"
            elif cid in cands:
                kind, text = "next", f"#{cid} next move ok"
            else:
                kind, text = "locked", f"#{cid} locked"
            d = dist.get(chest.room_of(world, cid))
            text += f" · doors {'-' if d is None else d}"
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            color = colors[kind]
            pygame.draw.rect(target, color, r, lw * 2)
            if cid == st.active:
                pygame.draw.rect(target, color, r.inflate(2 * reach, 2 * reach), 1, border_radius=round(reach))
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(midleft=(r.right + 6, r.centery)))

    def _draw_perks(self, target, cam, world) -> None:
        if world is None or not getattr(world, "perk_stations", None):
            return
        from mortui.systems import perks, sidepanel
        px = balance.TILE_PX
        colors = balance.OVERLAY_PERK_COLORS
        lw = balance.OVERLAY_LINE_PX
        reach = balance.INTERACT_RADIUS * px
        far = sidepanel.close_range() * px
        p = world.player
        sp = world.panel
        for sid, obj in world.perk_stations.items():
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            if not r.inflate(far * 2 + 300, far * 2).colliderect(target.get_rect()):
                continue
            key = obj.props.get("perk", "")
            state = perks.station_state(world, p, sid)
            color = colors.get(state, colors["buy"])
            pygame.draw.rect(target, color, r, lw * 2)
            pygame.draw.rect(target, color, r.inflate(2 * reach, 2 * reach), 1, border_radius=round(reach))
            if sp.open and sp.kind == "perk" and sp.station == sid:
                pygame.draw.rect(target, colors["open"], r.inflate(2 * far, 2 * far), lw, border_radius=round(far))
            text = f"#{sid} {key} {perks.price(key):,} · {state}" + (f" · {sp.view}" if sp.open and sp.station == sid else "")
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(midleft=(r.right + 6, r.centery)))

    def _draw_machines(self, target, cam, world) -> None:
        if world is None or not hasattr(world, "upgrade_machines"):
            return
        from mortui.systems import machines, sidepanel, status
        px = balance.TILE_PX
        colors = balance.OVERLAY_PERK_COLORS
        lw = balance.OVERLAY_LINE_PX
        reach = balance.INTERACT_RADIUS * px
        far = sidepanel.close_range() * px
        p = world.player
        sp = world.panel
        for mid, obj in world.upgrade_machines.items():
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            color = colors["buy"] if world.power.on else colors["no_power"]
            pygame.draw.rect(target, color, r, lw * 2)
            pygame.draw.rect(target, color, r.inflate(2 * reach, 2 * reach), 1, border_radius=round(reach))
            text = f"#{mid} Upgrade Machine · {'power on' if world.power.on else 'needs power'}"
            if sp.open and sp.kind == "upgrade" and sp.station == mid and p is not None:
                pygame.draw.rect(target, colors["open"], r.inflate(2 * far, 2 * far), lw, border_radius=round(far))
                which, _w = machines.selected(world, p)
                text += f" · {machines.describe_weapon(world, p, which)}"
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(midleft=(r.right + 6, r.centery)))
        self._draw_specialis_rota(target, cam, world)
        now = world.time
        for c in world.creatures:
            if c.dead:
                continue
            lines = []
            if status.stunned(c, now):
                lines.append((balance.COLOR_STUN_STAR, f"stun {status.stun_left(c, now):.1f} s"))
            bleed = status.dot_dps(world, c, "bleed")
            if bleed:
                lines.append((balance.COLOR_BLEED, f"bleed {bleed:g}/s"))
            burn = status.dot_dps(world, c, "burn")
            if burn:
                dot = world.dots.get(c.id)
                spread = " [spread]" if dot is not None and dot.primary_fire else ""
                lines.append((balance.COLOR_BURN_MID, f"burn {burn:g}/s{spread}"))
            if not lines:
                continue
            sx, sy = cam.world_to_screen(c.x * px, c.y * px)
            for i, (col, text) in enumerate(lines):
                pygame.draw.circle(target, col, (round(sx), round(sy)), round(c.hitbox * px) + 3 + 3 * i, lw)
                surf = self._label_text(text, col)
                target.blit(surf, surf.get_rect(midleft=(round(sx + c.hitbox * px + 6), round(sy) + i * 13)))

    def _draw_uniques(self, target, cam, world) -> None:
        """Slice 27: the Rainbow trails (strip + kind / id / time left), the Sniper U3 crit zone on every creature, the
        Rifle U3 lone-target ring on the aimed creature."""
        if world is None or getattr(world, "player", None) is None:
            return
        from mortui.weapons import base as wb, uniques
        px = balance.TILE_PX
        lw = balance.OVERLAY_LINE_PX
        colors = balance.OVERLAY_UNIQUE_COLORS
        now = world.time
        for t in world.trails:
            L = t.length
            if L <= 0:
                continue
            nx, ny = -(t.y1 - t.y0) / L, (t.x1 - t.x0) / L
            half = balance.RAINBOW_TRAIL_WIDTH / 2
            pts = [cam.world_to_screen((x + nx * half * k) * px, (y + ny * half * k) * px)
                   for (x, y, k) in ((t.x0, t.y0, 1), (t.x1, t.y1, 1), (t.x1, t.y1, -1), (t.x0, t.y0, -1))]
            pygame.draw.polygon(target, colors[t.kind], pts, lw)
            surf = self._label_text(f"#{t.id} {t.kind} trail {max(0.0, t.until - now):.1f} s", colors[t.kind])
            target.blit(surf, surf.get_rect(midbottom=pts[0]))
        p = world.player
        g = p.weapons.held_weapon()
        if g is None:
            return
        s = wb.wstats(g)
        if isinstance(g, wb.Gun):
            if uniques.has(s, uniques.HEADSHOT):
                w, h = target.get_size()
                for c in world.creatures:
                    if c.dead:
                        continue
                    sx, sy = cam.world_to_screen(c.x * px, c.y * px)
                    if -40 < sx < w + 40 and -40 < sy < h + 40:
                        pygame.draw.circle(target, colors["crit"], (sx, sy),
                                           max(1, round(c.hitbox * balance.SNIPER_CRIT_ZONE * px)), 1)
            if uniques.has(s, uniques.LONE_TARGET):
                r = wb._trace(world, p, p.facing, wb._shot_range(world, s), 0)
                if r["hits"]:
                    c = r["hits"][0][1]
                    near = uniques.lone_near(world, c)
                    m = uniques.lone_mult(len(near))
                    col = colors["lone"] if m > 1 else colors["lone_off"]
                    cs = cam.world_to_screen(c.x * px, c.y * px)
                    pygame.draw.circle(target, col, cs, round(balance.RIFLE_LONE_RADIUS * px), lw)
                    for o in near:
                        pygame.draw.line(target, col, cs, cam.world_to_screen(o.x * px, o.y * px), 1)
                    surf = self._label_text(f"lone target +{(m - 1) * 100:.0f}% ({len(near)} near)", col)
                    target.blit(surf, surf.get_rect(midbottom=(cs[0], cs[1] - round(balance.RIFLE_LONE_RADIUS * px))))
            if uniques.has(s, uniques.REAR_SHOT):
                ra = uniques.rear_angle(p.facing)
                a = cam.world_to_screen(p.x * px, p.y * px)
                b = cam.world_to_screen((p.x + math.cos(ra) * 5.0) * px, (p.y + math.sin(ra) * 5.0) * px)
                pygame.draw.line(target, colors["rear"], a, b, lw)
                pct = s.get("rear", balance.RAY_REAR_DAMAGE[0]) * 100
                surf = self._label_text(f"rear {pct:.0f}%", colors["rear"])
                target.blit(surf, surf.get_rect(center=b))
        elif isinstance(g, wb.MeleeWeapon):
            pc = cam.world_to_screen(p.x * px, p.y * px)
            if uniques.has(s, uniques.FULL_SWING):
                rr = round((p.hitbox + s["reach"]) * px)
                pygame.draw.circle(target, colors["hammer"], pc, rr, lw)
                tag = "360 deg" + (f" · stun {balance.HAMMER_STUN_TIME:g} s" if uniques.has(s, uniques.HAMMER_STUN) else "")
                surf = self._label_text(tag, colors["hammer"])
                target.blit(surf, surf.get_rect(midbottom=(pc[0], pc[1] - rr - 3)))
            if uniques.has(s, uniques.SABER_BLOCK):
                active = uniques.blocking(p, now)
                col = colors["block"] if active else colors["block_idle"]
                br = balance.SABER_BLOCK_RADIUS * px
                half = math.radians(balance.SABER_BLOCK_ARC) / 2
                pts = [pc] + [(pc[0] + math.cos(p.facing - half + 2 * half * i / 12) * br,
                               pc[1] + math.sin(p.facing - half + 2 * half * i / 12) * br) for i in range(13)] + [pc]
                pygame.draw.lines(target, col, False, pts, lw if active else 1)
                tag = (f"BLOCK {max(0.0, g.block_until - now):.2f} s" if active
                       else f"block {balance.SABER_BLOCK_ARC:g} deg")
                if uniques.has(s, uniques.SABER_REFLECT):
                    tag += f" · reflect x{balance.SABER_REFLECT_MULT:g}"
                surf = self._label_text(tag, col)
                tip = (pc[0] + math.cos(p.facing) * (br + 12), pc[1] + math.sin(p.facing) * (br + 12))
                target.blit(surf, surf.get_rect(center=tip))

    def _draw_specialis_rota(self, target, cam, world) -> None:
        """Slice 23: the Specialis Machine and Rota Fortunae (#id, power, E's range, the open panel's close range,
        card / spin state); with the Specialis panel open, Dragon's Wrath's radius around the player and its targets."""
        from mortui.systems import machines, sidepanel
        px = balance.TILE_PX
        colors = balance.OVERLAY_PERK_COLORS
        lw = balance.OVERLAY_LINE_PX
        reach = balance.INTERACT_RADIUS * px
        far = sidepanel.close_range() * px
        p = world.player
        sp = world.panel
        for kind, objs in (("specialis", world.specialis_machines), ("rota", world.rota_machines)):
            for mid, obj in objs.items():
                x, y, w, h = obj.rect
                r = pygame.Rect(x * px, y * px, w * px, h * px)
                r.topleft = cam.world_to_screen(r.x, r.y)
                color = colors["buy"] if world.power.on else colors["no_power"]
                pygame.draw.rect(target, color, r, lw * 2)
                pygame.draw.rect(target, color, r.inflate(2 * reach, 2 * reach), 1, border_radius=round(reach))
                if kind == "specialis" and p is not None:
                    text = (f"#{mid} Specialis · ammo {machines.card_state(world, p, 'ammo')} · wrath "
                            f"{machines.card_state(world, p, 'wrath')}")
                else:
                    gs = world.gamble
                    text = (f"#{mid} Rota Fortunae · {gs.wheel} {gs.color} {gs.bet}"
                            + (f" · {gs.spin.debug_info(world.time)}" if gs.spin is not None else ""))
                if not world.power.on:
                    text += " · needs power"
                if sp.open and sp.kind == kind and sp.station == mid:
                    pygame.draw.rect(target, colors["open"], r.inflate(2 * far, 2 * far), lw, border_radius=round(far))
                surf = self._label_text(text, color)
                target.blit(surf, surf.get_rect(midleft=(r.right + 6, r.centery)))
        if p is None or not (sp.open and sp.kind == "specialis"):
            return
        col = balance.COLOR_WRATH_INNER
        cx, cy = cam.world_to_screen(p.x * px, p.y * px)
        pygame.draw.circle(target, col, (round(cx), round(cy)), round(balance.DRAGONS_WRATH_RADIUS * px), lw)
        for c in machines.wrath_targets(world, p):
            sx, sy = cam.world_to_screen(c.x * px, c.y * px)
            pygame.draw.circle(target, col, (round(sx), round(sy)), round(c.hitbox * px) + 3, lw)

    def _draw_boss(self, target, cam, world) -> None:
        if world is None or not hasattr(world, "boss"):
            return
        from mortui.systems import boss as boss_sys
        px = balance.TILE_PX
        col = balance.OVERLAY_BOSS_COLORS
        lw = balance.OVERLAY_LINE_PX
        f = world.boss
        st = world.map
        p = world.player
        w, h = target.get_size()
        big = world.flow_big
        if big is not None:                              # valid tiles of the big-body field in view
            grid = big.grid
            x0, y0 = int(cam.x // px), int(cam.y // px)
            x1, y1 = int((cam.x + w) // px) + 1, int((cam.y + h) // px) + 1
            dot = self._fill(col["field"])
            blits = []
            for ty in range(max(0, y0), min(grid.height, y1)):
                for tx in range(max(0, x0), min(grid.width, x1)):
                    if grid.walkable[ty * grid.width + tx]:
                        blits.append((dot, cam.world_to_screen(tx * px, ty * px)))
            if blits:
                target.fblits(blits)
            field = big.builder.field
            if field is not None:
                rx, ry = field.root % grid.width, field.root // grid.width
                pygame.draw.circle(target, col["root"], cam.world_to_screen(rx * px + px // 2, ry * px + px // 2),
                                   px // 2, lw)
        depth = boss_sys.lockin_depth(world, p) if p is not None else None
        for did, rule in f.gates.items():
            obj = st.doors[did]
            x, y, gw, gh = obj.rect
            r = pygame.Rect(x * px, y * px, gw * px, gh * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            is_open = st.door_open.get(did)
            c = col["gate_open"] if is_open else col["gate_closed"]
            pygame.draw.rect(target, c, r, lw)
            d = round(balance.BOSS_LOCKIN_DEPTH * px)
            pygame.draw.rect(target, col["lockin"], r.inflate(2 * d, 2 * d), 1, border_radius=d)
            text = f"#{did} gate {rule} · {'OPEN' if is_open else 'closed'}"
            surf = self._label_text(text, c)
            target.blit(surf, surf.get_rect(midbottom=(r.centerx, r.top - 4)))
        if p is not None and f.state == "waiting":
            text = f"lock-in: {'-' if depth is None else f'{depth:.1f}'} / {balance.BOSS_LOCKIN_DEPTH:g} tiles in"
            surf = self._label_text(text, col["lockin"])
            sx, sy = cam.world_to_screen(p.x * px, p.y * px)
            target.blit(surf, surf.get_rect(midtop=(sx, sy + round(p.hitbox * px) + 4)))
        for sx_, sy_ in f.last_spots:
            sx, sy = cam.world_to_screen(sx_ * px, sy_ * px)
            pygame.draw.line(target, col["spot"], (sx - 4, sy - 4), (sx + 4, sy + 4), lw)
            pygame.draw.line(target, col["spot"], (sx - 4, sy + 4), (sx + 4, sy - 4), lw)
        now = world.time
        for egg in f.eggs:
            sx, sy = cam.world_to_screen(egg.x * px, egg.y * px)
            pygame.draw.circle(target, col["egg"], (sx, sy), round(balance.BROOD_EGG_SIZE * px / 2), 1)
            surf = self._label_text(f"{egg.key} {max(0.0, egg.hatch_at - now):.1f}s", col["egg"])
            target.blit(surf, surf.get_rect(midtop=(sx, sy + 8)))
        q = boss_sys.queen(world)
        if q is None or q.dead:
            return
        b = q.bstats
        sx, sy = cam.world_to_screen(q.x * px, q.y * px)
        pygame.draw.circle(target, col["queen"], (sx, sy), round(q.hitbox * px), lw)
        br = b["brood"]
        for rad in (br["ring"][0], br["ring"][1], br["ring_max"]):
            pygame.draw.circle(target, col["ring"], (sx, sy), round(rad * px), 1)
        if p is not None:
            base = q.hitbox + p.hitbox
            for rad, key in ((b["keep"][0], "keep"), (b["keep"][1], "keep"), (b["hug"], "hug"),
                             (b["web"]["range"], "web"), (b["bite"]["range"] + balance.MELEE_HIT_LENIENCY, "bite")):
                pygame.draw.circle(target, col[key], (sx, sy), round((base + rad) * px), 1)
        if q.goal is not None:
            gx, gy = cam.world_to_screen(q.goal[0] * px, q.goal[1] * px)
            pygame.draw.line(target, col["queen"], (sx, sy), (gx, gy), lw)
        lines = [f"{q.name} phase {q.phase}/{len(b['phases'])} · {round(q.hp):g}/{q.max_hp:g} HP · lock {q.line():g}",
                 f"{q.state} {q.attack_kind or ''} · {q.mode} ({q.brood_alive} brood) · {q.steer}"
                 + (" · INVULNERABLE" if q.invulnerable(now) else "")]
        y = sy - round(q.hitbox * px) - 4
        for text in reversed(lines):
            surf = self._label_text(text, col["queen"])
            target.blit(surf, surf.get_rect(midbottom=(sx, y)))
            y -= surf.get_height()

    def _draw_power(self, target, cam, world) -> None:
        ps = getattr(world, "power", None)
        if ps is None or not ps.switches:
            return
        from mortui.world import lights as lights_mod
        px = balance.TILE_PX
        colors = balance.OVERLAY_POWER_COLORS
        lw = balance.OVERLAY_LINE_PX
        reach = balance.INTERACT_RADIUS * px
        data = world.map.data
        for sid, obj in ps.switches.items():
            x, y, w, h = obj.rect
            r = pygame.Rect(x * px, y * px, w * px, h * px)
            r.topleft = cam.world_to_screen(r.x, r.y)
            room = data.room_name(data.object_room(obj))
            if sid == ps.switch:
                kind = "chosen"
                text = (f"#{sid} SWITCH {room} · power {'on' if ps.on else 'off'} · {ps.phase}"
                        f" · attempts {ps.attempts}/{balance.POWER_ATTEMPTS}")
            else:
                kind, text = "empty", f"#{sid} empty floor ({room})"
            color = colors[kind]
            pygame.draw.rect(target, color, r, lw * 2)
            if sid == ps.switch and not ps.on:
                pygame.draw.rect(target, color, r.inflate(2 * reach, 2 * reach), 1, border_radius=round(reach))
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(midleft=(r.right + 6, r.centery)))
        # the wave order: each room's hop count from the switch room, at its label point
        origin = data.object_room(ps.switches[ps.switch]) if ps.switch in ps.switches else None
        hops = ps.hops if ps.on and ps.hops else lights_mod.room_hops(data, origin)
        if not hasattr(self, "_room_points") or self._room_points[0] is not data:
            self._room_points = (data, data.room_label_points())
        for letter, (x, y) in sorted(self._room_points[1].items()):
            if letter not in hops:
                continue
            sx, sy = cam.world_to_screen(x * px, y * px)
            surf = self._label_text(f"wave {hops[letter]}", colors["wave"])
            target.blit(surf, surf.get_rect(midtop=(sx, sy + 2 * px)))

    def _draw_clue(self, target, cam, world) -> None:
        """Reads the notes' own state (computed by systems/clue.py); the line-of-sight line uses the same test."""
        cs = getattr(world, "clue", None)
        if cs is None or not cs.spots:
            return
        from mortui.systems import clue as clue_sys
        px = balance.TILE_PX
        colors = balance.OVERLAY_CLUE_COLORS
        lw = balance.OVERLAY_LINE_PX
        for sid, obj in cs.spots.items():
            if sid in cs.notes:
                continue
            x, y = cam.world_to_screen(obj.x * px, obj.y * px)
            pygame.draw.rect(target, colors["spot"], (x, y, px, px), 1)
            surf = self._label_text(f"#{sid}", colors["spot"])
            target.blit(surf, surf.get_rect(midtop=(x + px // 2, y + px)))
        p = world.player
        for n in cs.notes.values():
            obj = n.obj
            x, y = cam.world_to_screen(obj.x * px, obj.y * px)
            cx, cy = cam.world_to_screen(n.x * px, n.y * px)
            color = colors["active"] if n.alive else colors["gone"]
            pygame.draw.rect(target, color, (x, y, px, px), lw * 2)
            if n.alive:
                pygame.draw.circle(target, color, (round(cx), round(cy)), round(balance.CLUE_REVEAL_DISTANCE * px), 1)
                if p is not None and not p.dead:
                    d, ok = clue_sys.sees(world, n, p.x, p.y)
                    if d <= balance.CLUE_REVEAL_DISTANCE * 2:
                        sx, sy = cam.world_to_screen(p.x * px, p.y * px)
                        pygame.draw.line(target, colors["clear" if ok else "blocked"], (sx, sy), (cx, cy), lw)
            text = (f"#{n.id} {cs.clue_id} {n.state} a{n.alpha:.2f}"
                    + ("" if n.dist == float("inf") else f" {n.dist:.1f}t") + (f" ({n.why})" if n.why else ""))
            surf = self._label_text(text, color)
            target.blit(surf, surf.get_rect(midleft=(x + px + 6, y + px // 2)))

    def _draw_rooms(self, target, cam, world) -> None:
        vis = getattr(world, "visibility", None)
        if vis is None:
            return
        px = balance.TILE_PX
        colors = balance.OVERLAY_ROOM_COLORS
        data = world.map.data
        if not hasattr(self, "_room_points") or self._room_points[0] is not data:
            self._room_points = (data, data.room_label_points())
        w, h = target.get_size()
        lw = balance.OVERLAY_LINE_PX
        for letter, (x, y) in sorted(self._room_points[1].items()):
            sx, sy = cam.world_to_screen(x * px, y * px)
            if not (-200 < sx < w + 200 and -40 < sy < h + 40):
                continue
            here = letter in vis.here
            status = vis.status(letter)
            color = colors["here"] if here else colors[status]
            lock = "" if letter in world.unlocked else " · locked"
            text = f"{data.room_name(letter)}: {'HERE + ' if here else ''}{status} {vis.levels[letter]:.2f}{lock}"
            surf = self.app.assets.text("ui", balance.FONT_SIZE_DEV, text, color)
            box = surf.get_rect(center=(sx, sy)).inflate(6, 2)
            pygame.draw.rect(target, (0, 0, 0), box)
            target.blit(surf, surf.get_rect(center=(sx, sy)))
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        for obj in vis.seen_objects:
            x, y, ow, oh = obj.rect
            r = pygame.Rect(x * px, y * px, ow * px, oh * px)
            if not r.colliderect(view):
                continue
            seen = obj.id in vis.seen
            color = colors["seen" if seen else "unseen"]
            r.move_ip(-view.x, -view.y)
            pygame.draw.rect(target, color, r.inflate(4, 4), lw)
            surf = self.app.assets.text("ui", balance.OVERLAY_FONT_SIZE, "seen" if seen else "not seen", color)
            target.blit(surf, surf.get_rect(midtop=(r.centerx, r.bottom + 3)))

    def _draw_lights(self, target, cam, world, renderer) -> None:
        lighting = getattr(renderer, "lighting", None)
        if world is None or lighting is None:
            return
        px = balance.TILE_PX
        view = pygame.Rect(round(cam.x), round(cam.y), cam.w, cam.h)
        now = world.time
        data = world.map.data
        for li in world.lights:
            rad = li.stats()["radius"] * px
            cx, cy = li.x * px, li.y * px
            if not view.inflate(2 * rad, 2 * rad).collidepoint(cx, cy):
                continue
            color = balance.OVERLAY_LIGHT_COLORS.get(li.kind, balance.OVERLAY_OBJECT_DEFAULT_COLOR)
            sx, sy = round(cx - view.x), round(cy - view.y)
            pygame.draw.circle(target, color, (sx, sy), round(rad), 1)
            pygame.draw.circle(target, color, (sx, sy), 3)
            lit = lighting.light_power(li, now)
            text = f"#{li.id} {li.kind} · {data.room_name(li.room) if li.room else 'NO ROOM'} · lit {lit:.2f}"
            surf = self._label_text(text, color if li.room else balance.OVERLAY_PROP_UNTAGGED_COLOR)
            target.blit(surf, surf.get_rect(midbottom=(sx, sy - 5)))
        for room, core, glow in lighting.circuit_rects:
            if not glow.colliderect(view):
                continue
            pygame.draw.rect(target, balance.OVERLAY_LIGHT_COLORS["circuit"], glow.move(-view.x, -view.y), 1)
        if not hasattr(self, "_room_points") or self._room_points[0] is not data:
            self._room_points = (data, data.room_label_points())
        w, h = target.get_size()
        for letter, (x, y) in sorted(self._room_points[1].items()):
            sx, sy = cam.world_to_screen(x * px, y * px + 2 * balance.FONT_SIZE_DEV)
            if not (-200 < sx < w + 200 and -40 < sy < h + 40):
                continue
            amb = lighting.ambient(letter, now)
            text = (f"{data.room_name(letter)}: ambient {amb[0]:.2f} {amb[1]:.2f} {amb[2]:.2f}"
                    f"{' (moon)' if lighting.outdoor.get(letter) else f' · power {lighting.room_power(letter, now):.2f}'}")
            surf = self._label_text(text, balance.OVERLAY_LIGHT_COLORS["ambient"])
            target.blit(surf, surf.get_rect(center=(sx, sy)))

    def _draw_bob(self, target, cam, world) -> None:
        """`bob` overlay (doc 13 §13.10): live placement preview + active Bob wall planks, gaps, timer and attackers."""
        if world is None:
            return
        from mortui.systems import bob as bob_sys
        from mortui.systems import perks as perks_sys
        px = balance.TILE_PX
        colors = balance.OVERLAY_BOB_COLORS
        lw = balance.OVERLAY_LINE_PX
        p = world.player
        now = world.time
        # Live placement preview when the player owns Bob (or always in test mode with overlay on)
        plan = bob_sys.preview(world, p)
        if plan is not None:
            for tx, ty in plan["built"]:
                sx, sy = cam.world_to_screen(tx * px, ty * px)
                pygame.draw.rect(target, colors["preview"], (round(sx) + 2, round(sy) + 2, px - 4, px - 4), 1)
            for tx, ty in plan["gaps"]:
                sx, sy = cam.world_to_screen(tx * px, ty * px)
                pygame.draw.rect(target, colors["gap"], (round(sx) + 2, round(sy) + 2, px - 4, px - 4), 1)
            for tx, ty in plan["stops"]:
                sx, sy = cam.world_to_screen(tx * px, ty * px)
                r = pygame.Rect(round(sx) + 3, round(sy) + 3, px - 6, px - 6)
                pygame.draw.line(target, colors["blocked"], r.topleft, r.bottomright, lw)
                pygame.draw.line(target, colors["blocked"], r.topright, r.bottomleft, lw)
        wall = world.bob.wall
        if wall is not None:
            for i, (tx, ty) in enumerate(wall.tiles):
                sx, sy = cam.world_to_screen(tx * px, ty * px)
                r = pygame.Rect(round(sx), round(sy), px, px)
                n = wall.planks[i]
                if not wall.built_slots[i]:
                    pygame.draw.rect(target, colors["gap"], r, lw)
                    lbl = self._label_text("gap", colors["gap"])
                elif n > 0:
                    pygame.draw.rect(target, colors["wall"], r, lw)
                    lbl = self._label_text(str(n), colors["wall"])
                else:
                    pygame.draw.rect(target, colors["wall"], r, 1)
                    lbl = self._label_text("0", colors["wall"])
                target.blit(lbl, lbl.get_rect(center=r.center))
                hit = wall.breaking.get(i)
                if hit is not None:
                    cid, t0, dur = hit
                    pct = min(100, round((now - t0) / max(1e-6, dur) * 100))
                    hl = self._label_text(f"#{cid} {pct}%", colors["attacker"])
                    target.blit(hl, hl.get_rect(midbottom=(r.centerx, r.top - 2)))
            cx, cy = wall.position
            sx, sy = cam.world_to_screen(cx * px, cy * px)
            hdr = self._label_text(
                f"Bob #{wall.id} · {wall.planks_left()}/{wall.full_planks()} planks · "
                f"{wall.time_left(now):.1f}s · cost +{balance.BOB_WALL_PATH_COST}",
                colors["wall"],
            )
            target.blit(hdr, hdr.get_rect(midtop=(round(sx), round(sy) + px)))
        elif p is not None and perks_sys.has(p, "bob_the_builder"):
            cd = "ready (B)" if perks_sys.bob_ready(p, now) else f"cd {perks_sys.bob_cooldown_left(p, now):.1f}s"
            sx, sy = cam.world_to_screen(p.x * px, (p.y - p.hitbox) * px)
            lbl = self._label_text(f"Bob: {cd}", colors["preview"])
            target.blit(lbl, lbl.get_rect(midbottom=(round(sx), round(sy) - 6)))

    def _fill(self, color) -> pygame.Surface:
        key = (tuple(color), balance.OVERLAY_TILE_ALPHA, balance.TILE_PX)
        surf = self._fills.get(key)
        if surf is None:
            px = balance.TILE_PX
            surf = pygame.Surface((px, px), pygame.SRCALPHA)
            surf.fill((*color, balance.OVERLAY_TILE_ALPHA), (1, 1, px - 2, px - 2))
            self._fills[key] = surf
        return surf

    def _label(self, obj, color) -> pygame.Surface:
        text = f"#{obj.id} {obj.type}"
        if obj.type == "door":
            text += f" tier {obj.props.get('tier')}"
        elif obj.type == "gate":
            text += f" {obj.props.get('opens')}"
        elif obj.type == "barricade":
            text += f" w{obj.barricade_width}"
        elif obj.type in ("prop", "light"):
            text += f" {obj.props.get('kind') or '(no kind)'}"
        return self._label_text(text, color)


# ---- commands (doc 13 §6.1) ----------------------------------------------------------------------
def register_commands(reg) -> None:
    def overlay(ctx, name, state=None):
        ov = ctx.require_dev().overlays
        on = (name not in ov.on) if state is None else state == "on"
        ov.set(name, on)
        extra = " (diagnostics are hidden: F10 / 'hideall off')" if ctx.dev.hidden and on else ""
        return f"Overlay {name} {'on' if on else 'off'}.{extra}"

    def overlay_list(ctx):
        on = ctx.dev.overlays.on if ctx.dev is not None else set()
        return [f"{n}: {'on' if n in on else 'off'} — {about}" for n, about in OVERLAYS.items()]

    def overlay_clear(ctx):
        ctx.require_dev().overlays.on.clear()
        return "Every overlay off."

    reg.add("overlay", overlay, args=[Arg("name", CHOICE, choices=lambda ctx: list(OVERLAYS), what="overlay"),
                                      Arg("state", ONOFF, optional=True)],
            help="show / hide one overlay (no state = toggle)", example="overlay tiles on")
    reg.add("overlay list", overlay_list, help="every overlay, on or off, and what it shows")
    reg.add("overlay clear", overlay_clear, help="turn every overlay off")
