"""Slice 24: settings in the save (round trip, older saves gain the new fields, bad values), the settings rules."""

import json

import pytest

import balance
from mortui.core import settings
from mortui.core.save import Save


def test_every_setting_has_a_default_and_a_kind():
    assert settings.keys() == tuple(balance.SETTINGS)
    for key in settings.keys():
        default = balance.SAVE_DEFAULTS[key]
        assert isinstance(default, bool) or (isinstance(default, float) and 0 <= default <= 1)
        assert settings.is_volume(key) == isinstance(default, float)
    assert [k for k in settings.keys() if settings.is_volume(k)] == ["volume_master", "volume_music", "volume_sfx"]


def test_settings_round_trip_through_save_json(tmp_path):
    p = tmp_path / "save.json"
    s = Save(str(p))
    settings.set(s, "volume_music", 0.3)
    settings.set(s, "fullscreen", True)
    settings.set(s, "fps", True)
    settings.set(s, "shake", False)
    s.record_round("easy", 4)
    again = Save(str(p))                           # a restart
    vals = settings.values(again)
    assert vals["volume_music"] == pytest.approx(0.3)
    assert vals["fullscreen"] is True and vals["fps"] is True and vals["shake"] is False
    assert vals["hints"] is True and vals["volume_master"] == pytest.approx(balance.AUDIO_MASTER_VOLUME)
    assert again.get("best_round_easy") == 4       # settings don't disturb the rest of the save
    on_disk = json.loads(p.read_text(encoding="utf-8"))
    assert on_disk["volume_music"] == pytest.approx(0.3) and on_disk["fullscreen"] is True


def test_an_older_save_gains_the_new_fields(tmp_path):
    p = tmp_path / "save.json"
    p.write_text(json.dumps({"best_round_easy": 7, "best_round_hard": 2, "power_hint_matches": 1}), encoding="utf-8")
    s = Save(str(p))
    assert s.get("best_round_easy") == 7
    assert settings.values(s) == {k: settings.clean(k, balance.SAVE_DEFAULTS[k]) for k in settings.keys()}
    settings.set(s, "hints", False)                # the first write keeps the old keys and adds the new ones
    on_disk = json.loads(p.read_text(encoding="utf-8"))
    assert on_disk["best_round_easy"] == 7 and on_disk["hints"] is False
    assert all(k in on_disk for k in balance.SAVE_DEFAULTS)


def test_bad_setting_values_in_the_file_fall_back(tmp_path):
    p = tmp_path / "save.json"
    p.write_text(json.dumps({"volume_master": "loud", "volume_music": 7.5, "volume_sfx": -1, "fullscreen": "yes",
                             "fps": 1, "best_round_hard": 3}), encoding="utf-8")
    s = Save(str(p))
    vals = settings.values(s)
    assert vals["volume_master"] == pytest.approx(balance.AUDIO_MASTER_VOLUME)    # wrong type -> default
    assert vals["volume_music"] == 1.0 and vals["volume_sfx"] == 0.0                # out of range -> clamped
    assert vals["fullscreen"] is False and vals["fps"] is False                     # not true / false -> default
    assert s.get("best_round_hard") == 3


def test_volume_snap_step_and_parse():
    step = balance.SETTING_VOLUME_STEP
    assert settings.snap(0.33) == pytest.approx(round(0.33 / step) * step)
    assert settings.snap(1.4) == 1.0 and settings.snap(-0.2) == 0.0
    assert settings.step("volume_sfx", 1.0, +1) == 1.0
    assert settings.step("volume_sfx", 0.0, -1) == 0.0
    assert settings.step("volume_sfx", 0.5, +1) == pytest.approx(0.5 + step)
    assert settings.step("hints", True, +1) is False
    assert settings.parse("volume_music", "50%") == 0.5
    assert settings.parse("volume_music", "0.25") == 0.25
    assert settings.parse("volume_music", "40") == 0.4
    assert settings.parse("fps", "on") is True and settings.parse("fps", "off") is False
    for bad in ("loud", "150%", "-3"):
        with pytest.raises(ValueError):
            settings.parse("volume_master", bad)
    with pytest.raises(ValueError):
        settings.parse("shake", "maybe")


def test_set_writes_only_real_changes_and_reset_restores_defaults(tmp_path):
    p = tmp_path / "save.json"
    s = Save(str(p))
    value, changed = settings.set(s, "volume_sfx", balance.SAVE_DEFAULTS["volume_sfx"])
    assert not changed and not p.exists()          # nothing changed: no file written
    value, changed = settings.set(s, "volume_sfx", 0.21)
    assert changed and value == settings.snap(0.21) and p.exists()
    with pytest.raises(KeyError):
        settings.set(s, "best_round_easy", 3)       # not a setting
    settings.set(s, "fps", True)
    s.record_round("hard", 5)
    assert sorted(settings.reset(s)) == ["fps", "volume_sfx"]
    again = Save(str(p))
    assert settings.values(again)["fps"] is False and again.get("best_round_hard") == 5


def test_in_memory_save_keeps_settings_off_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    s = Save()
    settings.set(s, "volume_master", 0.1)
    assert settings.get(s, "volume_master") == pytest.approx(0.1)
    assert list(tmp_path.iterdir()) == []
