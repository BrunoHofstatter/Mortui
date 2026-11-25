"""Proposes prop tags for the obstacle groups of a map, from the room descriptions of doc 02 §7.

    py tools/propose_props.py                 tags every UNTAGGED group of maps/mansion_final and saves it
    py tools/propose_props.py --dry           only prints what it would tag
    py tools/propose_props.py maps/other      another map

A group is the 4-connected set of `O` and `+` tiles (mortui/mapdata.py). Each guess uses the group's room,
which tile kinds it has (only `O`, only `+`, or both) and its size; where two props of a room look the same
(harp / gramophone, armchair / tea table) the description's position picks (e.g. "the one further east").
Groups that already have a tag are kept. Groups it can't guess stay untagged (a plain block in the game)
and are listed. The user checks the result in map_editor.py (doc 14, slice 11).
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mortui.mapdata import PROP_KINDS, MapData, PropGroup  # noqa: E402

# Room name -> ordered rules (kind, shape, pick). A shape is "tall", "low" or "mixed" plus the size in tiles
# (either orientation); "mixed" ignores the size. pick None = every remaining group of that shape, or a
# direction ("east", "west", "north", "south") = only the one furthest that way. Rules run in order and each
# group is used once. Source: doc 02 §7.
RULES: dict[str, list[tuple[str, str, str | None]]] = {
    "Music Room": [
        ("piano", "mixed", None),                    # 5x5 body + 2x3 keyboard & bench
        ("harp", "tall 3x3", "east"),                # on the east stage
        ("gramophone", "tall 3x3", None),            # south-east
        ("podium", "low 3x3", None),                 # NW
        ("music_table", "low 6x3", None),            # SW
    ],
    "Ballroom": [
        ("pillar", "tall 4x4", None),
        ("credenza", "low 11x2", None),
    ],
    "Dining Room": [
        ("banquet_table", "low 28x5", None),
        ("china_cabinet", "tall 6x2", None),
    ],
    "Kitchen": [
        ("prep_counter", "low 8x3", None),
        ("range", "tall 4x4", None),
    ],
    "Trophy Room": [
        ("knight_armor", "tall 4x4", None),
        ("trophy_monolith", "tall 3x4", None),
        ("display_case", "low 6x2", None),
    ],
    "Reception Hall": [
        ("reception_desk", "low 14x3", None),
        ("column", "tall 3x3", None),
        ("sofa", "low 6x2", None),
    ],
    "Library": [
        ("bookshelf", "tall 3x10", None),
        ("study_table", "low 4x11", None),
    ],
    "Garden": [
        ("fountain", "mixed", None),                 # 14x6 basin + 4x2 statue
        ("hedge", "low 10x2", None),
        ("gazebo_column", "tall 3x3", None),
    ],
    "Taxidermy Room": [
        ("bear_diorama", "tall 6x5", None),
        ("specimen_table", "low 7x2", None),
        ("crate_rack", "low 2x6", None),
    ],
    "Master Bedroom": [
        ("bed", "mixed", None),                      # 2x9 headboard + 7x9 mattress
        ("armoire", "tall 3x7", None),
        ("armchair", "low 3x3", "west"),             # the two 3x3 pieces of the turret: chair west,
        ("tea_table", "low 3x3", None),              # table east
    ],
    "Alchemy Lab": [
        ("potion_bench", "low 4x6", None),
        ("copper_column", "tall 3x3", None),
    ],
}

_PICK = {"east": lambda g: -g.center[0], "west": lambda g: g.center[0],
         "south": lambda g: -g.center[1], "north": lambda g: g.center[1]}


def shape_matches(g: PropGroup, shape: str) -> bool:
    words = shape.split()
    what = words[0]
    if what == "mixed":
        return bool(g.tall) and bool(g.low)
    if what == "tall" and (g.low or not g.tall):
        return False
    if what == "low" and (g.tall or not g.low):
        return False
    w, h = (int(v) for v in words[1].split("x"))
    _x, _y, gw, gh = g.rect
    return sorted((w, h)) == sorted((gw, gh))


def tag_tile(g: PropGroup) -> tuple[int, int]:
    """The group tile nearest its middle (tall part first, so a mixed prop's tag sits on its main piece)."""
    tiles = g.tall or g.tiles
    cx = sum(t[0] for t in tiles) / len(tiles)
    cy = sum(t[1] for t in tiles) / len(tiles)
    return min(tiles, key=lambda t: ((t[0] - cx) ** 2 + (t[1] - cy) ** 2, t[1], t[0]))


def propose(m: MapData) -> tuple[list[tuple[PropGroup, str]], list[PropGroup]]:
    """(group, kind) for every untagged group it can guess, and the groups it can't."""
    groups = m.prop_groups()
    by_room: dict[str, list[PropGroup]] = {}
    for g in groups:
        if not g.tags:
            by_room.setdefault(m.room_name(g.room), []).append(g)
    found: list[tuple[PropGroup, str]] = []
    for room, todo in sorted(by_room.items()):
        left = sorted(todo, key=lambda g: g.index)
        for kind, shape, pick in RULES.get(room, []):
            match = [g for g in left if shape_matches(g, shape)]
            if pick and match:
                match = [min(match, key=lambda g: (_PICK[pick](g), g.index))]
            for g in match:
                found.append((g, kind))
                left.remove(g)
    tagged = {g.index for g, _ in found}
    missed = [g for g in groups if not g.tags and g.index not in tagged]
    return found, missed


def main(argv: list[str]) -> int:
    dry = "--dry" in argv
    names = [a for a in argv if not a.startswith("--")]
    base = os.path.join(ROOT, names[0]) if names else os.path.join(ROOT, "maps", "mansion_final")
    m = MapData.load(base)
    bad = [k for rules in RULES.values() for k, _s, _p in rules if k not in PROP_KINDS]
    if bad:
        print(f"RULES name unknown kinds: {', '.join(bad)}")
        return 1
    found, missed = propose(m)
    for g, kind in sorted(found, key=lambda f: (m.room_name(f[0].room), f[0].index)):
        x, y, w, h = g.rect
        tx, ty = tag_tile(g)
        print(f"{m.room_name(g.room):15s} {kind:16s} group {w}x{h} at {x},{y} "
              f"({len(g.tall)} O, {len(g.low)} +)  tag at {tx},{ty}")
        if not dry:
            m.add_object("prop", tx, ty, props={"kind": kind})
    for g in missed:
        x, y, w, h = g.rect
        print(f"NO GUESS: group {w}x{h} at {x},{y} in {m.room_name(g.room)} ({len(g.tall)} O, {len(g.low)} +)")
    kept = sum(1 for g in m.prop_groups() if g.tags) - (0 if dry else len(found))
    print(f"{len(found)} proposed, {len(missed)} without a guess, {kept} already tagged (kept)")
    if not dry and found:
        m.save(base)
        print(f"saved {os.path.relpath(base, ROOT)}.json (check it in map_editor.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
