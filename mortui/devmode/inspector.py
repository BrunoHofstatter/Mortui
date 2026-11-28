"""Inspector (doc 13 §6.2). Test mode only; reads the world, never changes it.

Middle click a creature, the player or a map object (or `inspect <player|#id|nearest <type>|at x y>`): a
small box follows the target and lists its `debug_info()`. It stays pinned until you inspect something else,
middle click empty floor or type `inspect off`. `#id` means a creature first, else the map object with
that id (map objects keep their own #ids, like #49).
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.core.commands import REST, Arg, CommandError, did_you_mean


class Inspector:
    def __init__(self, app):
        self.app = app
        self.target: tuple | None = None          # ("creature", id) | ("player",) | ("object", id)

    # ---- choosing --------------------------------------------------------------------------------
    def creature(self, world):
        if self.target is None or self.target[0] != "creature":
            return None
        return next((c for c in world.creatures if c.id == self.target[1]), None)

    def pick(self, world, x: float, y: float) -> str:
        """Middle click at (x, y) tiles: the nearest creature under it, else the player, else a map object
        on that tile, else nothing (unpins)."""
        slack = balance.INSPECT_PICK_SLACK
        best = None
        for c in world.creatures:
            d = math.hypot(c.x - x, c.y - y) - c.hitbox
            if d <= slack and (best is None or (d, c.id) < best[:2]):
                best = (d, c.id, c)
        if best is not None:
            self.target = ("creature", best[2].id)
            return f"Inspecting {best[2].name}."
        p = world.player
        if p is not None and math.hypot(p.x - x, p.y - y) <= p.hitbox + slack:
            self.target = ("player",)
            return "Inspecting the player."
        wall = getattr(getattr(world, "bob", None), "wall", None)
        if wall is not None and wall.slot_of(math.floor(x), math.floor(y)) is not None:
            self.target = ("bob",)
            return f"Inspecting Bob wall #{wall.id}."
        obj = world.map.data.object_at(math.floor(x), math.floor(y))
        if obj is not None:
            self.target = ("object", obj.id)
            return f"Inspecting #{obj.id} {obj.type}."
        self.target = None
        return "Nothing there: inspector unpinned."

    def choose(self, world, text: str) -> str:
        words = text.split()
        if not words:
            raise CommandError("inspect needs player, #id, nearest <type>, at <x> <y> or off.")
        head = words[0].lower()
        if head == "off":
            self.target = None
            return "Inspector off."
        if head == "player":
            self.target = ("player",)
            return "Inspecting the player."
        if head == "at" and len(words) == 3:
            try:
                return self.pick(world, float(words[1]), float(words[2]))
            except ValueError:
                raise CommandError("inspect at <x> <y> needs numbers (tiles).") from None
        if head == "nearest" and len(words) == 2:
            key = words[1]
            if key not in balance.ENEMIES and key != "dummy":
                raise CommandError(did_you_mean(key, list(balance.ENEMIES) + ["dummy"], "creature"))
            p = world.player
            living = [c for c in world.creatures if not c.dead and (c.family == "dummy" if key == "dummy"
                                                                     else getattr(c, "key", None) == key)]
            if not living:
                raise CommandError(f"No living {key}.")
            c = min(living, key=lambda c: ((c.x - p.x) ** 2 + (c.y - p.y) ** 2, c.id))
            self.target = ("creature", c.id)
            return f"Inspecting {c.name}."
        if head.startswith("#") and len(words) == 1:
            try:
                n = int(head[1:])
            except ValueError:
                raise CommandError(f"Bad id '{head}': expected #<number>.") from None
            if any(c.id == n for c in world.creatures):
                self.target = ("creature", n)
                return f"Inspecting creature #{n}."
            if any(o.id == n for o in world.map.data.objects):
                self.target = ("object", n)
                return f"Inspecting map object #{n}."
            raise CommandError(f"No creature or map object #{n}.")
        raise CommandError("inspect needs player, #id, nearest <type>, at <x> <y> or off.")

    # ---- what it shows ---------------------------------------------------------------------------
    def resolve(self, world) -> tuple[str, tuple[float, float] | None, dict] | None:
        """(title, world point in tiles, info) of the target, or None (gone)."""
        if self.target is None:
            return None
        kind = self.target[0]
        now = world.time
        if kind == "player":
            p = world.player
            return ("player", (p.x, p.y), p.debug_info()) if p is not None else None
        if kind == "bob":
            wall = getattr(getattr(world, "bob", None), "wall", None)
            if wall is None:
                return ("Bob wall (gone)", None, {"removed": "crumbled or broken"})
            return (f"Bob wall #{wall.id}", wall.position, wall.debug_info(world))
        if kind == "creature":
            c = self.creature(world)
            if c is None:
                return (f"#{self.target[1]} (gone)", None, {"removed": "faded out or cleared"})
            info = c.debug_info(now) if c.family != "dummy" else c.debug_info()
            p = world.player
            if p is not None:
                info["edge to player"] = f"{math.hypot(p.x - c.x, p.y - c.y) - c.hitbox - p.hitbox:.2f} tiles"
            return (c.name, (c.x, c.y), info)
        obj = next((o for o in world.map.data.objects if o.id == self.target[1]), None)
        if obj is None:
            return None
        cx, cy = obj.center
        info = {"type": obj.type, "rect": obj.rect, "room": world.map.data.object_room(obj) or "-"}
        b = getattr(world, "barricades", {}).get(obj.id)
        if b is not None:
            info.update(b.debug_info(world))
        if obj.id in world.map.doors:
            info["open"] = world.map.door_open[obj.id]
            info["rooms"] = " / ".join(world.map.data.room_name(r) for r in world.map.data.door_rooms(obj) if r)
            if obj.type == "door":
                from mortui.systems import doors
                info["price"] = doors.price(world, obj.id)
        if obj.id in getattr(world, "armor_stations", {}):
            from mortui.systems import armor, economy
            piece, tier = obj.props["piece"], obj.props["tier"]
            p = world.player
            info["price"] = economy.armor_price(piece, tier)
            info["points"] = economy.armor_points(piece, tier)
            info["player has"] = (f"{p.armor[piece]}" + (" (better or same)" if armor.owns_better(p, piece, tier)
                                                          else "")) if p is not None else "-"
        if obj.id in getattr(world, "chests", {}):            # slice 17: the lucky chest (doc 13 §13.7)
            from mortui.systems import chest
            st = world.chest
            if obj.id == st.active:
                info.update(st.debug_info(world.time))
                p = world.player
                if p is not None:
                    info["pool"] = ", ".join(chest.pool(p)) or "-"
                    info["out"] = ", ".join(f"{k} ({why})" for k, why in chest.exclusions(st, p).items())
                cands, rule = chest.move_candidates(world)
                info["next rooms"] = f"{rule}: " + ", ".join(chest.room_name(world, c) for c in cands)
            else:
                info["chest"] = f"locked (active: #{st.active} {chest.room_name(world, st.active)})"
        ps = getattr(world, "power", None)
        if ps is not None and obj.id in ps.switches:           # slice 18: the power switch (doc 13 §13.8)
            if obj.id == ps.switch:
                info.update(ps.debug_info())
                if ps.task is not None:
                    info.update({f"task {k}": v for k, v in ps.task.debug_info(world.clock.task_time).items()})
            else:
                info["power switch"] = f"not chosen: empty floor (the switch is #{ps.switch})"
        li = next((x for x in getattr(world, "lights", ()) if x.id == obj.id), None)
        if li is not None:                              # slice 12: a light's room (tile -> rooms) and how lit it is
            from mortui.systems import power
            from mortui.world import lights
            row = li.stats()
            lit = lights.lit(li, power.room_level(world.power, li.room, world.time))
            info.update(li.debug_info())
            info["lit"] = f"{lit:.2f} (pool {row['pool']}, radius {row['radius']} tiles)"
        vis = getattr(world, "visibility", None)
        if vis is not None and any(o.id == obj.id for o in vis.seen_objects):
            info["seen"] = obj.id in vis.seen
        for k, v in sorted(obj.props.items()):
            info[k] = v
        return (f"#{obj.id} {obj.type}", (cx, cy), info)

    def draw(self, target: pygame.Surface, scene) -> None:
        world = getattr(scene, "world", None)
        cam = getattr(scene, "camera", None)
        if world is None or cam is None:
            return
        got = self.resolve(world)
        if got is None:
            return
        title, point, info = got
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        font = assets.font("ui", size)
        lines = [f"{k}: {v}" for k, v in info.items()]
        width = min(balance.DEV_PANEL_WIDTH, max(font.size(t)[0] for t in lines + [title]) + 2 * m)
        h = font.get_linesize() * (len(lines) + 1) + m
        sw, sh = target.get_size()
        if point is not None:
            px = balance.TILE_PX
            sx = (point[0] * px - cam.x) * cam.zoom
            sy = (point[1] * px - cam.y) * cam.zoom
            ox, oy = balance.INSPECT_OFFSET
            bx = min(max(m, sx + ox), sw - width - m)
            by = min(max(m, sy + oy - h), sh - h - m)
            if 0 <= sx <= sw and 0 <= sy <= sh:
                pygame.draw.line(target, balance.COLOR_INSPECT, (sx, sy), (bx, by + h), 1)
        else:
            bx, by = sw - width - m, sh - h - m
        box = pygame.Surface((width, h), pygame.SRCALPHA)
        box.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(box, (bx, by))
        pygame.draw.rect(target, balance.COLOR_INSPECT, (bx, by, width, h), 1)
        y = by + m // 2
        blits = [(assets.text("ui", size, title, balance.COLOR_INSPECT), (bx + m, y))]
        for line in lines:
            y += font.get_linesize()
            text = line if font.size(line)[0] <= width - 2 * m else _fit(font, line, width - 2 * m)
            blits.append((assets.text("ui", size, text, balance.COLOR_DEV_LOG), (bx + m, y)))
        target.fblits(blits)


def _fit(font, text: str, width: int) -> str:
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def _what_problem(text: str) -> str | None:
    """Syntax check (scenarios are checked before they run); what exists is checked when it runs."""
    w = text.split()
    if not w:
        return "needs player, #id, nearest <type>, at <x> <y> or off"
    head = w[0].lower()
    if head in ("off", "player") and len(w) == 1:
        return None
    if head.startswith("#") and len(w) == 1 and head[1:].isdigit():
        return None
    if head == "nearest" and len(w) == 2:
        return None if w[1] in balance.ENEMIES or w[1] == "dummy" else did_you_mean(w[1], list(balance.ENEMIES), "creature")
    if head == "at" and len(w) == 3:
        try:
            float(w[1]), float(w[2])
            return None
        except ValueError:
            return "at <x> <y> needs numbers (tiles)"
    return "expected player, #id, nearest <type>, at <x> <y> or off"


def register_commands(reg) -> None:
    def inspect(ctx, what):
        dev = ctx.require_dev()
        return dev.inspector.choose(ctx.require_world(), what)

    reg.add("inspect", inspect, args=[Arg("what", REST, check=_what_problem, help="player, #id, nearest <type>, at <x> <y>, or off")],
            help="pin the inspector on something (middle click does the same)", example="inspect nearest zombie")
