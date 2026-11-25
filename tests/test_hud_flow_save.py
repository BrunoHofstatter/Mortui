"""Slice 9 pure-logic tests: Roman numerals 1-20, minimal save.json round-trip / broken-file defaults /
fallback / test-mode isolation, match stats & favorite weapon, and seen vs announced map icons. No pygame."""

from __future__ import annotations

import json

import pytest

import balance
from mortui.core import paths
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.core.save import Save
from mortui.data import texts
from mortui.mapdata import MapData
from mortui.systems import economy, stats as stats_mod
from mortui.world import mapstate as ms
from mortui.world.world import World


# ---- Roman numerals 1-20 (doc 12 C2, plan slice 9) -----------------------------------------------
def test_roman_numerals_1_to_20():
    expected = {
        1: "I", 2: "II", 3: "III", 4: "IV", 5: "V",
        6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X",
        11: "XI", 12: "XII", 13: "XIII", 14: "XIV", 15: "XV",
        16: "XVI", 17: "XVII", 18: "XVIII", 19: "XIX", 20: "XX",
    }
    for n, rom in expected.items():
        assert texts.roman(n) == rom
    assert texts.roman(0) == ""
    assert texts.roman(-3) == ""


# ---- Save file round-trip, broken files, fallback & test-mode isolation --------------------------
def test_save_round_trip(tmp_path):
    p = tmp_path / "save.json"
    s = Save(str(p))
    assert not s.in_memory
    assert s.data == balance.SAVE_DEFAULTS
    assert not p.exists()                        # missing file at load uses defaults without creating one yet

    assert s.record_round("easy", 7) is True
    assert s.record_round("easy", 5) is False    # lower round does not overwrite best
    assert s.record_round("hard", 3) is True
    s.set("power_hint_matches", 2)
    s.set("hints_seen", ["repair", "doors"])
    assert p.exists()

    s2 = Save(str(p))
    assert s2.get("best_round_easy") == 7
    assert s2.get("best_round_hard") == 3
    assert s2.get("power_hint_matches") == 2
    assert s2.get("hints_seen") == ["repair", "doors"]
    assert s2.error == ""


def test_broken_save_gives_defaults(tmp_path):
    p = tmp_path / "save.json"
    # Invalid JSON syntax
    p.write_text("{not valid json", encoding="utf-8")
    s = Save(str(p))
    assert s.data == balance.SAVE_DEFAULTS
    assert s.error

    # Non-dict JSON
    p.write_text("[1, 2, 3]", encoding="utf-8")
    s2 = Save(str(p))
    assert s2.data == balance.SAVE_DEFAULTS
    assert s2.error

    # Valid dict with wrong-typed values -> invalid keys fall back to defaults, valid keys kept
    p.write_text(json.dumps({
        "best_round_easy": "not_an_int",
        "best_round_hard": 12,
        "power_hint_matches": True,              # bool is not a valid int
        "hints_seen": [123, "ok"],               # non-str element invalidates list
        "extra_unknown_key": 999,
    }), encoding="utf-8")
    s3 = Save(str(p))
    assert s3.get("best_round_easy") == balance.SAVE_DEFAULTS["best_round_easy"]
    assert s3.get("best_round_hard") == 12
    assert s3.get("power_hint_matches") == balance.SAVE_DEFAULTS["power_hint_matches"]
    assert s3.get("hints_seen") == balance.SAVE_DEFAULTS["hints_seen"]
    assert "extra_unknown_key" not in s3.data


def test_save_fallback_when_primary_unwritable(tmp_path):
    # A directory standing where the primary file should be causes OSError on open/replace
    bad_primary = tmp_path / "blocked_dir"
    bad_primary.mkdir()
    fallback = tmp_path / "fallback" / "save.json"
    s = Save(str(bad_primary), str(fallback))
    assert s.set("best_round_easy", 9) == 9
    assert fallback.exists()
    assert s.path == str(fallback)
    assert Save(str(bad_primary), str(fallback)).get("best_round_easy") == 9


def test_in_memory_save_never_touches_disk(tmp_path, monkeypatch):
    fake_save = tmp_path / "save.json"
    monkeypatch.setattr(paths, "SAVE_FILE", str(fake_save))
    s = Save()                                   # test mode uses Save() with no path
    assert s.in_memory
    assert s.record_round("easy", 15) is True
    s.set_text("power_hint_matches", "2")
    s.reset()
    assert not fake_save.exists()


def test_record_round_zero_is_never_new_best():
    s = Save()
    assert s.record_round("easy", 0) is False
    assert s.get("best_round_easy") == 0


# ---- MatchStats & favorite weapon ----------------------------------------------------------------
def test_match_stats_counts_kills_and_favorite_weapon():
    bus = EventBus(lambda: 42.0)
    st = stats_mod.MatchStats()
    bus.subscribe(st.on_event, kinds=("kill",))

    # Dummies and dev kills are ignored
    bus.emit("kill", "dummy killed", target=1, weapon="pistol", look=balance.DUMMY_LOOK)
    bus.emit("kill", "dev kill", target=2, weapon="dev", look="zombie")
    bus.emit("kill", "endround", target=3, weapon="endround", look="zombie")
    assert st.kills == 0
    assert st.favorite_weapon() is None

    # Real weapon kills count toward kills + favorite weapon
    bus.emit("kill", "z1", target=4, weapon="knife", look="zombie")
    bus.emit("kill", "z2", target=5, weapon="pistol", look="zombie")
    bus.emit("kill", "z3", target=6, weapon="pistol", look="zombie")
    bus.emit("kill", "z4", target=7, weapon="autokill", look="zombie")
    assert st.kills == 4
    assert st.favorite_weapon() == "pistol"

    # Tie-breaker: stable alphabetical weapon key ("knife" < "pistol")
    bus.emit("kill", "z5", target=8, weapon="knife", look="zombie")
    assert st.favorite_weapon() == "knife"
    assert stats_mod.format_time(0) == "0:00"
    assert stats_mod.format_time(65.9) == "1:05"
    assert stats_mod.format_time(605) == "10:05"


# ---- Seen vs Announced separation (doc 02 §8, doc 06 §5) -----------------------------------------
def test_announced_icons_separate_from_seen():
    data = MapData.load(paths.map_base(balance.MAP_NAME))
    clock = Clocks()
    events = EventBus(lambda: clock.now)
    w = World(ms.MapState(data), 1042, clock, events)
    w.flow_budget = 100_000
    w.update(1 / 60)
    vis = w.visibility
    music = next(k for k, r in data.rooms.items() if r.name == "Music Room")
    garden = next(k for k, r in data.rooms.items() if r.name == "Garden")

    # Pick a lucky chest in Garden (unseen, locked room) and another station in Garden
    garden_objs = [o for o in vis.seen_objects if data.object_room(o) == garden]
    chest = next(o for o in garden_objs if o.type == "lucky_chest")
    other = next(o for o in garden_objs if o.id != chest.id)

    # Even scanning the whole map, Garden is dark so neither is seen
    vis.mark_seen(w, 0, 0, w.map.width, w.map.height)
    assert chest.id not in vis.seen
    assert other.id not in vis.seen
    assert chest.id not in vis.map_icon_ids()

    # Announcing the moving chest shows ONLY the chest on the map, without marking it seen or revealing `other`
    assert vis.announce(w, chest.id) is True
    assert chest.id in vis.announced
    assert chest.id not in vis.seen
    assert chest.id in vis.map_icon_ids()
    assert other.id not in vis.map_icon_ids()

    # Clearing seen never clears announced
    vis.set_seen(w, False)
    assert not vis.seen
    assert chest.id in vis.announced
    assert chest.id in vis.map_icon_ids()

    # Clearing announced removes it cleanly
    assert vis.clear_announced(w, chest.id) == 1
    assert chest.id not in vis.map_icon_ids()
    # Music room objects are not affected by announce/clear
    assert any(data.object_room(o) == music for o in vis.seen_objects)


# ---- Message queue priority & timing (doc 12 C6) -------------------------------------------------
def test_message_queue_announcements_go_before_hints():
    from mortui.ui.messages import MessageQueue
    q = MessageQueue()
    q.push("Hold E to repair", kind="hint", duration=6.0, tag="repair")
    q.push("Round VII", kind="banner", duration=2.5)
    q.push("Max Ammo!", kind="announce", duration=2.0)

    # First up: the banner (announcement priority beats hint even though hint was pushed earlier)
    assert q.update(0.0).text == "Round VII"
    # Still active during its duration
    assert q.update(2.4).text == "Round VII"
    assert q.alpha(1.0) == pytest.approx(1.0)
    # After 2.5 s -> next announcement
    assert q.update(2.5).text == "Max Ammo!"
    # After 2.0 s more -> hint finally shows
    assert q.update(4.5).text == "Hold E to repair"
    # Dismissing the hint early clears it immediately
    q.dismiss_hint("repair")
    assert q.update(4.6) is None

