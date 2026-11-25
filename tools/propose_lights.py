"""Proposes light sources (chandeliers, lamps, candles) per room for a map (doc 12 A6, plan §9 #9; slice 12).

    py tools/propose_lights.py                 adds lights to every room of maps/mansion_final that has none, saves
    py tools/propose_lights.py --dry           only prints what it would add
    py tools/propose_lights.py --replace       removes every light first, then proposes all of them again
    py tools/propose_lights.py maps/other      another map

Each room has a few rules (RULES, from the room descriptions of doc 02 §7):
    ("chandelier", "grid", (cols, rows))   points spread over the room's box, each moved to the nearest floor tile
    ("chandelier", "points", [(fx, fy)])   points at fractions of the room's box (nearest floor tile)
    ("candle", "on", kind, n)              n points along the middle of every prop of that kind (on the table)
    ("lamp", "ends", kind)                 a floor tile just past both ends of every prop of that kind (nightstands)
Rooms keep the lights they already have (unless --replace). The user checks the result in map_editor.py (tool I).
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mortui.mapdata import LIGHT_KINDS, MapData, PropGroup, is_room_floor  # noqa: E402

RULES: dict[str, list[tuple]] = {
    "Music Room": [
        ("chandelier", "grid", (1, 1)),
        ("candle", "on", "music_table", 2),
        ("candle", "on", "piano", 1),
    ],
    "Ballroom": [
        ("chandelier", "grid", (3, 2)),
        ("candle", "on", "credenza", 3),
    ],
    "Dining Room": [
        ("chandelier", "on", "banquet_table", 3),
        ("candle", "on", "banquet_table", 6),
    ],
    "Kitchen": [
        ("lamp", "grid", (2, 1)),
        ("candle", "on", "prep_counter", 1),
    ],
    "Trophy Room": [                                # the box includes the north corridor: the hall is its lower part
        ("chandelier", "points", [(0.2, 0.66), (0.49, 0.66), (0.78, 0.66)]),
        ("lamp", "on", "display_case", 1),
    ],
    "Reception Hall": [                             # the upper gallery between the columns + the entrance
        ("chandelier", "points", [(0.13, 0.3), (0.5, 0.3), (0.87, 0.3), (0.5, 0.78)]),
        ("lamp", "on", "reception_desk", 2),
    ],
    "Library": [
        ("chandelier", "grid", (1, 2)),
        ("lamp", "on", "study_table", 3),
    ],
    "Garden": [],                                   # moonlight and fireflies only
    "Taxidermy Room": [
        ("lamp", "grid", (2, 2)),
        ("candle", "on", "specimen_table", 1),
    ],
    "Master Bedroom": [
        ("chandelier", "grid", (1, 1)),
        ("lamp", "ends", "bed"),
        ("candle", "on", "tea_table", 1),
    ],
    "Alchemy Lab": [
        ("candle", "on", "potion_bench", 3),
    ],
}


def room_floor(m: MapData, letter: str) -> list[tuple[int, int]]:
    return [(x, y) for y, row in enumerate(m.grid) for x, ch in enumerate(row) if ch == letter]


def nearest(tiles: list[tuple[int, int]], fx: float, fy: float) -> tuple[int, int]:
    return min(tiles, key=lambda t: ((t[0] + 0.5 - fx) ** 2 + (t[1] + 0.5 - fy) ** 2, t[1], t[0]))


def along(g: PropGroup, n: int, lane: int = 0) -> list[tuple[int, int]]:
    """n tiles of the group spread along its long axis, on its middle line (+ lane tiles across)."""
    x, y, w, h = g.rect
    tiles = set(g.tiles)
    out = []
    for i in range(n):
        f = (i + 0.5) / n
        if w >= h:
            t = (x + int(f * w), y + h // 2 + lane)
        else:
            t = (x + w // 2 + lane, y + int(f * h))
        if t not in tiles:
            t = min(tiles, key=lambda s: ((s[0] - t[0]) ** 2 + (s[1] - t[1]) ** 2, s[1], s[0]))
        out.append(t)
    return out


def ends(m: MapData, g: PropGroup) -> list[tuple[int, int]]:
    """A floor tile just past each end of the group's long axis, at the middle of its short axis."""
    x, y, w, h = g.rect
    if h >= w:
        cands = [(x + w // 2, y - 2), (x + w // 2, y + h + 1)]
    else:
        cands = [(x - 2, y + h // 2), (x + w + 1, y + h // 2)]
    return [c for c in cands if is_room_floor(m.get(*c))]


def propose(m: MapData, replace: bool = False) -> list[tuple[str, str, tuple[int, int]]]:
    """(room name, kind, tile) for every light to add."""
    have = {m.object_room(o) for o in m.objects if o.type == "light"} if not replace else set()
    groups = m.prop_groups()
    out = []
    for letter in sorted(m.rooms):
        name = m.room_name(letter)
        if letter in have:
            continue
        floor = room_floor(m, letter)
        if not floor:
            continue
        xs = [t[0] for t in floor]
        ys = [t[1] for t in floor]
        bx, by, bw, bh = min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        used: set[tuple[int, int]] = set()
        for rule in RULES.get(name, []):
            kind, how = rule[0], rule[1]
            spots: list[tuple[int, int]] = []
            if how == "grid":
                cols, rows = rule[2]
                for j in range(rows):
                    for i in range(cols):
                        spots.append(nearest(floor, bx + (i + 0.5) / cols * bw, by + (j + 0.5) / rows * bh))
            elif how == "points":
                for fx, fy in rule[2]:
                    spots.append(nearest(floor, bx + fx * bw, by + fy * bh))
            elif how == "on":
                mine = sorted((g for g in groups if g.room == letter and g.kind == rule[2]), key=lambda g: g.index)
                for g in mine:
                    pts = along(g, rule[3])
                    if any(s in used for s in pts):       # a second rule on the same prop: one lane over
                        pts = along(g, rule[3], lane=1)
                    spots += pts
            elif how == "ends":
                for g in sorted((g for g in groups if g.room == letter and g.kind == rule[2]), key=lambda g: g.index):
                    spots += ends(m, g)
            for t in spots:
                if t in used:
                    continue
                used.add(t)
                out.append((name, kind, t))
    return out


def main(argv: list[str]) -> int:
    dry = "--dry" in argv
    replace = "--replace" in argv
    names = [a for a in argv if not a.startswith("--")]
    base = os.path.join(ROOT, names[0]) if names else os.path.join(ROOT, "maps", "mansion_final")
    m = MapData.load(base)
    bad = [r[0] for rules in RULES.values() for r in rules if r[0] not in LIGHT_KINDS]
    if bad:
        print(f"RULES name unknown light kinds: {', '.join(bad)}")
        return 1
    if replace and not dry:
        m.objects = [o for o in m.objects if o.type != "light"]
    found = propose(m, replace)
    per_room: dict[str, list[str]] = {}
    for room, kind, (x, y) in found:
        per_room.setdefault(room, []).append(f"{kind} {x},{y}")
        if not dry:
            m.add_object("light", x, y, props={"kind": kind})
    for room, items in sorted(per_room.items()):
        print(f"{room}: {len(items)} lights — {', '.join(items)}")
    total = sum(1 for o in m.objects if o.type == "light")
    if dry:
        print(f"(dry run) would add {len(found)} lights")
    else:
        m.save(base)
        print(f"Added {len(found)} lights; the map now has {total}. Check them in map_editor.py (tool I).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
