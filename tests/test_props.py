"""Slice 11: prop tags. Obstacle groups (4-connected `O` / `+`), the prop object, check_map warnings, the tag
proposal for the mansion. Pure: no pygame."""

import os

from mortui.core import paths
from mortui.mapdata import PROP_KINDS, MapData, check_map


def _small(rows: list[str]) -> MapData:
    """A tiny map from text rows; one room 'a' named Test."""
    m = MapData(len(rows[0]), len(rows))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            m.grid[y][x] = ch
    m.add_room("Test")
    return m


# A piano-like prop: an O body with a + keyboard on its west side, a separate + table, and an O 1 tile
# diagonal from the table (diagonal = not connected).
ROWS = [
    "##########",
    "#aaaaaaaa#",
    "#a++OOOaa#",
    "#a++OOOaa#",
    "#aaaaaaaa#",
    "#a++aaaaa#",
    "#a++aaaaa#",
    "#aaaOaaaa#",
    "#aaaaaaaa#",
    "##########",
]


def test_mixed_tall_and_low_tiles_are_one_group():
    m = _small(ROWS)
    piano = m.obstacle_group(5, 2)
    assert len(piano) == 10
    assert (2, 2) in piano and (6, 3) in piano            # the + keyboard and the O body
    assert m.obstacle_group(2, 3) == piano                 # same group from a + tile
    assert m.obstacle_group(1, 1) == []                    # floor is no group


def test_groups_are_4_connected_not_diagonal():
    m = _small(ROWS)
    groups, index = m.obstacle_groups()
    assert len(groups) == 3
    assert index[(3, 6)] != index[(4, 7)]                  # diagonal neighbors stay apart
    g = {len(t) for t in groups}
    assert g == {10, 4, 1}


def test_prop_groups_split_tall_and_low_and_find_their_room():
    m = _small(ROWS)
    m.add_object("prop", 4, 2, props={"kind": "piano"})
    groups = m.prop_groups()
    piano = next(g for g in groups if (4, 2) in g.tiles)
    assert len(piano.tall) == 6 and len(piano.low) == 4
    assert piano.kind == "piano" and piano.room == "a"
    assert piano.rect == (2, 2, 5, 2)
    untagged = [g for g in groups if not g.tags]
    assert len(untagged) == 2 and all(g.kind is None for g in untagged)


def test_object_room_works_for_props():
    m = _small(ROWS)
    tag = m.add_object("prop", 2, 5, props={"kind": "music_table"})
    assert m.object_room(tag) == "a"
    off = m.add_object("prop", 1, 1, props={"kind": "harp"})          # on floor: the floor's room
    assert m.object_room(off) == "a"


def _warnings(m):
    return [i.message for i in check_map(m) if i.severity == "warning"]


def test_check_map_warns_about_untagged_groups():
    m = _small(ROWS)
    msgs = _warnings(m)
    assert sum("has no prop tag" in s for s in msgs) == 3


def test_check_map_warns_tag_off_obstacle_two_tags_and_bad_kind():
    m = _small(ROWS)
    m.add_object("prop", 4, 2, props={"kind": "piano"})
    m.add_object("prop", 2, 3, props={"kind": "piano"})                # 2nd tag in the piano group
    m.add_object("prop", 1, 8, props={"kind": "harp"})                 # on floor
    m.add_object("prop", 2, 5, props={"kind": "spaceship"})            # unknown kind
    m.add_object("prop", 4, 7, props={"kind": ""})                     # no kind
    msgs = _warnings(m)
    assert any("has 2 prop tags" in s for s in msgs)
    assert any("not on an obstacle" in s for s in msgs)
    assert any("unknown kind 'spaceship'" in s for s in msgs)
    assert any("has no kind" in s for s in msgs)
    assert not any("has no prop tag" in s for s in msgs)               # every group has a tag now
    assert not [i for i in check_map(m) if i.severity == "error" and "rop" in i.message]


def test_prop_tag_survives_save_and_load(tmp_path):
    m = _small(ROWS)
    m.add_object("prop", 5, 3, props={"kind": "piano"})
    base = os.path.join(tmp_path, "tiny")
    m.save(base)
    back = MapData.load(base)
    tags = [o for o in back.objects if o.type == "prop"]
    assert len(tags) == 1 and (tags[0].x, tags[0].y, tags[0].props["kind"]) == (5, 3, "piano")
    assert back.prop_groups()[0].kind == "piano"


def _mansion():
    import balance
    return MapData.load(paths.map_base(balance.MAP_NAME))


def test_mansion_every_group_has_exactly_one_known_tag():
    m = _mansion()
    groups = m.prop_groups()
    assert len(groups) == 55                                # doc 02 §7
    assert all(len(g.tags) == 1 and g.kind in PROP_KINDS for g in groups)
    assert not [s for s in _warnings(m) if "rop" in s]
    mixed = sorted(g.kind for g in groups if g.tall and g.low)
    assert mixed == ["bed", "fountain", "piano"]


def test_proposal_rebuilds_the_doc_02_props():
    from tools.propose_props import propose
    m = _mansion()
    m.objects = [o for o in m.objects if o.type != "prop"]
    found, missed = propose(m)
    assert not missed and len(found) == 55
    counts: dict[str, int] = {}
    for _g, kind in found:
        counts[kind] = counts.get(kind, 0) + 1
    assert counts["pillar"] == 4 and counts["bookshelf"] == 4 and counts["hedge"] == 4
    assert counts["column"] == 4 and counts["display_case"] == 4 and counts["copper_column"] == 3
    harp = next(g for g, k in found if k == "harp")
    gramophone = next(g for g, k in found if k == "gramophone")
    assert harp.center[0] > gramophone.center[0]           # the harp is the one on the east stage
