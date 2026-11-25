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
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in balance.py"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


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
