"""Slice 0: balance loads, the map loads cleanly, a broken balance file is refused (old values stay)."""

import shutil
import sys

import pytest

from mortui.core import loader, paths
from mortui.mapdata import MapData, check_map


@pytest.fixture
def balance_copy(tmp_path):
    """A copy of balance.py in a temp folder, plus the rounds file it loads (named as next to the exe)."""
    dst = tmp_path / "balance.py"
    shutil.copy(paths.BALANCE_FILE, dst)
    shutil.copy(paths.ROOT + "/design/04-rounds-list.py", tmp_path / "rounds_list.py")
    yield dst
    # Put the real values back for the other tests.
    assert loader.reload_balance(paths.BALANCE_FILE).ok


def _edit(path, old, new):
    with open(path, encoding="utf-8", newline="") as f:      # newline="": keep LF / CRLF exactly as they are
        text = f.read()
    assert old in text, f"{old!r} not in balance.py"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(old, new, 1))


def test_balance_loads():
    import balance
    assert sys.modules["balance"] is balance
    assert balance.load_checks() == []
    assert balance.DT_CAP > 0
    assert balance.SCREEN_W * 9 == balance.SCREEN_H * 16
    assert isinstance(balance.ROUNDS, dict) and len(balance.ROUNDS) == 20


def test_every_room_has_a_tint():
    import balance
    m = MapData.load(paths.map_base(balance.MAP_NAME))
    assert {r.name for r in m.rooms.values()} == set(balance.ROOM_TINTS)


def test_map_loads_without_errors():
    import balance
    m = MapData.load(paths.map_base(balance.MAP_NAME))
    errors = [i.message for i in check_map(m) if i.severity == "error"]
    assert errors == []


def test_rounds_from_exe_copy(balance_copy):
    """Next to the exe there is no design/ folder: balance.py must find rounds_list.py beside it."""
    result = loader.reload_balance(str(balance_copy))
    assert result.ok, result.error
    import balance
    assert balance.ROUNDS_FILE.endswith("rounds_list.py")
    assert len(balance.ROUNDS) == 20


def test_good_change_is_applied_in_place(balance_copy):
    import balance
    module = sys.modules["balance"]
    old = balance.CAMERA_FREE_SPEED
    _edit(balance_copy, f"CAMERA_FREE_SPEED = {old!r}", f"CAMERA_FREE_SPEED = {old + 5!r}")
    result = loader.reload_balance(str(balance_copy))
    assert result.ok, result.error
    assert "CAMERA_FREE_SPEED" in result.changed
    assert sys.modules["balance"] is module          # same object: every `import balance` sees it
    assert balance.CAMERA_FREE_SPEED == old + 5


def test_refresh_hooks_run(balance_copy):
    seen = []
    hook = seen.append
    loader.add_refresh_hook(hook)
    try:
        _edit(balance_copy, "DEV_LOG_TAIL = 8", "DEV_LOG_TAIL = 9")
        assert loader.reload_balance(str(balance_copy)).ok
    finally:
        loader.remove_refresh_hook(hook)
    assert seen and "DEV_LOG_TAIL" in seen[0]


def test_syntax_error_is_refused_and_old_values_stay(balance_copy):
    import balance
    old = balance.CAMERA_FREE_SPEED
    _edit(balance_copy, f"CAMERA_FREE_SPEED = {old!r}", "CAMERA_FREE_SPEED = = 99")
    result = loader.reload_balance(str(balance_copy))
    assert not result.ok
    assert "line" in result.error
    assert balance.CAMERA_FREE_SPEED == old


def test_failed_check_is_refused_and_old_values_stay(balance_copy):
    import balance
    old_cap, old_speed = balance.DT_CAP, balance.CAMERA_FREE_SPEED
    _edit(balance_copy, "DT_CAP = 0.05", "DT_CAP = -1")
    _edit(balance_copy, f"CAMERA_FREE_SPEED = {old_speed!r}", "CAMERA_FREE_SPEED = 1.0")
    result = loader.reload_balance(str(balance_copy))
    assert not result.ok
    assert "DT_CAP" in result.error
    assert balance.DT_CAP == old_cap
    assert balance.CAMERA_FREE_SPEED == old_speed     # nothing from the refused file leaked in


def test_crash_inside_file_is_refused(balance_copy):
    import balance
    old = balance.TILE_PX
    _edit(balance_copy, "TILE_PX = 20", "TILE_PX = 20 / 0")
    result = loader.reload_balance(str(balance_copy))
    assert not result.ok
    assert "ZeroDivisionError" in result.error and "line" in result.error
    assert balance.TILE_PX == old


# ---- review fixes (Neon / Astra) -----------------------------------------------------------------
def test_edit_with_same_size_and_time_is_not_missed(balance_copy):
    """No .pyc cache: an edit of the same length within the same second is still picked up."""
    import os
    import balance
    assert loader.reload_balance(str(balance_copy)).ok
    st = os.stat(balance_copy)
    _edit(balance_copy, "CAMERA_FREE_SPEED = 40.0", "CAMERA_FREE_SPEED = 80.0")
    os.utime(balance_copy, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert os.stat(balance_copy).st_size == st.st_size
    result = loader.reload_balance(str(balance_copy))
    assert result.ok and "CAMERA_FREE_SPEED" in result.changed
    assert balance.CAMERA_FREE_SPEED == 80.0


def test_removed_name_disappears_and_is_reported(balance_copy):
    import balance
    module = sys.modules["balance"]
    with open(balance_copy, "a", encoding="utf-8") as f:
        f.write("\nTEMP_REVIEW_VALUE = 3\n")
    assert loader.reload_balance(str(balance_copy)).ok
    assert module.TEMP_REVIEW_VALUE == 3
    _edit(balance_copy, "TEMP_REVIEW_VALUE = 3", "")
    result = loader.reload_balance(str(balance_copy))
    assert result.ok and "TEMP_REVIEW_VALUE" in result.changed
    assert not hasattr(balance, "TEMP_REVIEW_VALUE")
    assert sys.modules["balance"] is module


def test_load_checks_see_the_live_values(balance_copy):
    import balance
    _edit(balance_copy, "DEV_LOG_TAIL = 8", "DEV_LOG_TAIL = 9")
    assert loader.reload_balance(str(balance_copy)).ok
    assert balance.load_checks.__globals__ is vars(balance)


def test_restart_only_values_keep_the_old_value(balance_copy):
    import balance
    old_tile = balance.TILE_PX
    _edit(balance_copy, "TILE_PX = 20", "TILE_PX = 10")
    _edit(balance_copy, "DEV_LOG_TAIL = 8", "DEV_LOG_TAIL = 9")
    result = loader.reload_balance(str(balance_copy))
    assert result.ok
    assert result.restart == ["TILE_PX"] and "TILE_PX" not in result.changed
    assert balance.TILE_PX == old_tile
    assert balance.DEV_LOG_TAIL == 9                    # the rest of the file still applies


def test_baked_values_are_reported_as_needing_a_map_reload(balance_copy):
    _edit(balance_copy, "ROOM_TINT_STRENGTH = 0.10", "ROOM_TINT_STRENGTH = 0.20")
    result = loader.reload_balance(str(balance_copy))
    assert result.ok and result.needs_map == ["ROOM_TINT_STRENGTH"]


@pytest.mark.parametrize("old, new", [
    ("COLOR_BACKGROUND = (10, 8, 10)", 'COLOR_BACKGROUND = "typo"'),
    ("COLOR_DEV_TEXT = (150, 150, 150)", "COLOR_DEV_TEXT = (300, 0, 0)"),
    ("DEV_PANEL_ALPHA = 190", "DEV_PANEL_ALPHA = 300"),
    ("FONT_SIZE_DEV = 14", "FONT_SIZE_DEV = 0"),
    ("FONT_SIZE_UI = 18", "FONT_SIZE_UI = 18.5"),
    ("TILE_PX = 20", "TILE_PX = True"),
    ("DEV_FPS_SMOOTHING = 0.1", "DEV_FPS_SMOOTHING = 0"),
    ('WINDOW_SCALE_FILTER = "linear"', 'WINDOW_SCALE_FILTER = "blurry"'),
])
def test_bad_values_are_refused(balance_copy, old, new):
    import balance
    before = dict(vars(balance))
    _edit(balance_copy, old, new)
    result = loader.reload_balance(str(balance_copy))
    assert not result.ok, new
    name = old.split(" =")[0]
    assert getattr(balance, name) == before[name]


def test_missing_load_checks_is_refused(balance_copy):
    _edit(balance_copy, "def load_checks():", "def renamed_checks():")
    result = loader.reload_balance(str(balance_copy))
    assert not result.ok and "load_checks" in result.error


def test_failing_refresh_hook_does_not_lose_the_reload(balance_copy):
    import balance

    def broken(_changed):
        raise RuntimeError("boom")

    loader.add_refresh_hook(broken)
    try:
        _edit(balance_copy, "DEV_LOG_TAIL = 8", "DEV_LOG_TAIL = 9")
        result = loader.reload_balance(str(balance_copy))
    finally:
        loader.remove_refresh_hook(broken)
    assert result.ok and "boom" in result.error
    assert balance.DEV_LOG_TAIL == 9


def test_second_load_keeps_the_same_module():
    module = sys.modules["balance"]
    assert loader.load_balance() is module
    assert sys.modules["balance"] is module
