"""Tests for background music discovery, shuffled playlist, 8 s gap, fades, and assets/music/ loading."""

from __future__ import annotations

import os

import pytest

import balance
from mortui import audio
from mortui.core import paths


class FakeMusicBackend:
    """In-memory stand-in for pygame.mixer.music so MusicPlayer can be tested without audio hardware."""

    def __init__(self, ready: bool = True):
        self.ready = ready
        self.busy = False
        self.calls: list[tuple] = []
        self.volume: float = 1.0
        self.current_path: str | None = None

    def can_play(self) -> bool:
        return self.ready

    def play(self, path: str, loops: int, fade_ms: int, volume: float) -> bool:
        if not self.ready:
            return False
        self.current_path = path
        self.volume = volume
        self.busy = True
        self.calls.append(("play", os.path.basename(path), loops, fade_ms, round(volume, 4)))
        return True

    def stop(self) -> None:
        self.busy = False
        self.current_path = None
        self.calls.append(("stop",))

    def fadeout(self, fade_ms: int) -> None:
        self.calls.append(("fadeout", fade_ms))

    def is_busy(self) -> bool:
        return self.busy

    def set_volume(self, volume: float) -> None:
        self.volume = volume
        self.calls.append(("volume", round(volume, 4)))


def _make_player(n_match: int = 4, seed: int = 123) -> tuple[audio.MusicPlayer, FakeMusicBackend]:
    backend = FakeMusicBackend()
    player = audio.MusicPlayer(backend=backend, seed=seed)
    menu = [("menu-map", "/fake/menu-map.mp3")]
    match = [(f"track{i}-song{i}", f"/fake/track{i}-song{i}.mp3") for i in range(1, n_match + 1)]
    player.set_tracks(menu, match)
    return player, backend


def test_scan_music_dir_natural_order_and_ext_priority(tmp_path):
    for name in ("track10-ten.mp3", "track2-two.mp3", "track1-one.mp3", "track1-one.ogg",
                 "menu-map.mp3", "notes.txt", "random.mp3"):
        (tmp_path / name).write_bytes(b"")
    menu, match = audio.scan_music_dir(str(tmp_path))
    assert [s for s, _ in menu] == ["menu-map"]
    assert [s for s, _ in match] == ["track1-one", "track2-two", "track10-ten"]
    # .ogg wins over .mp3 when both exist for the same stem
    assert match[0][1].endswith("track1-one.ogg")


def test_disabled_stays_silent_and_remembers_mode():
    player, backend = _make_player()
    player.set_mode("menu", enabled=False, volume=0.5, fade_in_ms=1000, fade_out_ms=800)
    assert player.mode == "menu"
    assert player.state == "idle"
    assert backend.calls == []

    # Switching to match while disabled still stays silent, remembers "match"
    player.set_mode("match", enabled=False, volume=0.5, fade_in_ms=1000, fade_out_ms=800)
    assert player.mode == "match"
    assert backend.calls == []

    # Enabling immediately starts playing the remembered mode
    player.sync_enabled(True, volume=0.5, fade_in_ms=1000, fade_out_ms=800)
    assert player.state == "playing"
    assert player.current is not None and player.current.startswith("track")
    assert backend.calls[-1][0] == "play"
    assert backend.calls[-1][2] == 0  # match tracks play once (loops=0)


def test_menu_loops_and_match_waits_8s_gap_between_tracks():
    player, backend = _make_player(n_match=4, seed=42)
    player.set_mode("menu", enabled=True, volume=0.48, fade_in_ms=1200, fade_out_ms=800)
    assert player.current == "menu-map"
    assert backend.calls[-1] == ("play", "menu-map.mp3", -1, 1200, 0.48)

    # Re-entering menu does not restart the looping track
    prev_len = len(backend.calls)
    player.set_mode("menu", enabled=True, volume=0.48, fade_in_ms=1200, fade_out_ms=800)
    assert len(backend.calls) == prev_len

    # Switching menu -> match fades out first, then starts a match track once fade finishes
    player.set_mode("match", enabled=True, volume=0.48, fade_in_ms=1200, fade_out_ms=800)
    assert player.state == "fading_out"
    assert backend.calls[-1] == ("fadeout", 800)

    player.update(0.4, enabled=True, volume=0.48, gap_s=8.0, fade_in_ms=1200)
    assert player.state == "fading_out"

    backend.busy = False
    player.update(0.5, enabled=True, volume=0.48, gap_s=8.0, fade_in_ms=1200)
    assert player.state == "playing"
    first_track = player.current
    assert first_track is not None and first_track.startswith("track")

    # Track finishes -> enters 8.0s quiet gap
    backend.busy = False
    player.update(0.1, enabled=True, volume=0.48, gap_s=8.0, fade_in_ms=1200)
    assert player.state == "gap"
    assert player.gap_left == pytest.approx(8.0)

    # 7.9s later: still in quiet gap
    player.update(7.9, enabled=True, volume=0.48, gap_s=8.0, fade_in_ms=1200)
    assert player.state == "gap"
    assert player.current is None

    # Remaining 0.1s elapses -> next match track starts automatically
    player.update(0.15, enabled=True, volume=0.48, gap_s=8.0, fade_in_ms=1200)
    assert player.state == "playing"
    assert player.current is not None and player.current != first_track


def test_shuffle_bag_visits_all_tracks_without_boundary_repeat():
    player, backend = _make_player(n_match=5, seed=7)
    seen: list[str] = []
    for _ in range(15):
        stem = player.skip_next(enabled=True, volume=0.5, fade_in_ms=0)
        assert stem is not None
        seen.append(stem)
    # Every bag of 5 contains all 5 distinct tracks
    assert len(set(seen[0:5])) == 5
    assert len(set(seen[5:10])) == 5
    assert len(set(seen[10:15])) == 5
    # Never plays the same track twice in a row across bag boundaries
    for a, b in zip(seen, seen[1:]):
        assert a != b


def test_project_assets_music_present_and_loadable():
    menu, match = audio.scan_music_dir(paths.MUSIC_DIR)
    assert [s for s, _ in menu] == ["menu-map"]
    assert len(match) == 10
    assert match[0][0].startswith("track1-")
    assert match[-1][0].startswith("track10-")
    # Default balance flag keeps music off until Slice 24
    assert balance.AUDIO_MUSIC_ENABLED is False
    assert balance.AUDIO_MUSIC_GAP == pytest.approx(8.0)

    # Every file in assets/music/ loads cleanly via pygame.mixer.music (dummy driver)
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    import pygame
    if not pygame.mixer.get_init():
        pygame.mixer.init(frequency=balance.AUDIO_MIXER_FREQ, size=-16, channels=2,
                          buffer=balance.AUDIO_MIXER_BUFFER)
    for stem, path in menu + match:
        pygame.mixer.music.load(path)
        assert os.path.isfile(path), stem


def test_music_commands_registered():
    from mortui.app import build_registry
    reg = build_registry()
    for name in ("music", "music next", "music play", "music stop", "music vol", "music list"):
        assert name in reg.commands
