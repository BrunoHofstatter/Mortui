"""Audio: sound effects + background music playlist (plan §2.1, Slice 10, doc 00 §16, doc 12 D4).

Sound effects live in assets/sounds/<key>.wav (or .ogg), preloaded at init/reload time.
Background music lives in assets/music/ (menu*.mp3/ogg for menus, track*.mp3/ogg for matches).
Nothing here may ever crash the game: a missing audio device (--hidden, a school PC, mixer init
failure) or missing music folder runs silently without errors.

Music is wired and ready, gated by `balance.AUDIO_MUSIC_ENABLED` (False until Slice 24 adds the
Settings volume mixer; `music on` in the --test console enables it live anytime).
"""

from __future__ import annotations

import os
import random
import re
import time

import balance
from mortui.core import paths

_EXTS = (".wav", ".ogg")
_MUSIC_EXTS = (".ogg", ".mp3", ".wav")   # prefer .ogg over .mp3 over .wav if same stem exists
_MUSIC_MODES = ("none", "menu", "match")
_NUM_RE = re.compile(r"(\d+)")

_known: set[str] = set()               # keys registered by systems
_asked: dict[str, int] = {}            # key -> times play() was called
_missing: set[str] = set()             # asked for via play(), but no file exists
_files: dict[str, str] = {}            # key -> absolute path on disk (scanned at init/reload)
_sounds: dict[str, object] = {}        # key -> pygame.mixer.Sound (loaded at init/reload)
_last_play: dict[str, float] = {}      # key -> perf_counter() of last playback (cooldown guard)
_errors: list[str] = []                # load/init issues (never fatal)

_ready = False                         # True when pygame.mixer is initialized and usable
_initialized = False                   # True once init() has run
_volumes: dict[str, float | None] = {"master": None, "sfx": None, "music": None}
_music_enabled_override: bool | None = None


def _natural_key(name: str) -> list:
    """Sort key so track2 comes before track10."""
    return [int(p) if p.isdigit() else p.lower() for p in _NUM_RE.split(name)]


def scan_music_dir(folder: str | None = None) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Scan assets/music/ into (menu_tracks, match_tracks), each a naturally sorted list of (stem, path)."""
    folder = folder if folder is not None else paths.MUSIC_DIR
    if not os.path.isdir(folder):
        return [], []
    by_stem: dict[str, str] = {}
    for entry in sorted(os.listdir(folder)):
        full = os.path.join(folder, entry)
        if not os.path.isfile(full):
            continue
        stem, ext = os.path.splitext(entry)
        low = ext.lower()
        if low not in _MUSIC_EXTS:
            continue
        prev = by_stem.get(stem)
        if prev is None or _MUSIC_EXTS.index(low) < _MUSIC_EXTS.index(os.path.splitext(prev)[1].lower()):
            by_stem[stem] = full
    menu: list[tuple[str, str]] = []
    match: list[tuple[str, str]] = []
    for stem in sorted(by_stem, key=_natural_key):
        low = stem.lower()
        if low.startswith("menu"):
            menu.append((stem, by_stem[stem]))
        elif low.startswith("track"):
            match.append((stem, by_stem[stem]))
    return menu, match


class _PygameMusicBackend:
    """Thin wrapper around pygame.mixer.music so MusicPlayer stays pure and unit-testable."""

    def can_play(self) -> bool:
        return _ready

    def play(self, path: str, loops: int, fade_ms: int, volume: float) -> bool:
        if not _ready:
            return False
        try:
            import pygame
            if not pygame.mixer.get_init():
                return False
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(max(0.0, min(1.0, volume)))
            pygame.mixer.music.play(loops=loops, fade_ms=max(0, int(fade_ms)))
            return True
        except Exception as e:  # noqa: BLE001 - broken file / headless driver must never crash
            _errors.append(f"music {os.path.basename(path)}: {e}")
            return False

    def stop(self) -> None:
        if not _ready:
            return
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:  # noqa: BLE001
            pass

    def fadeout(self, fade_ms: int) -> None:
        if not _ready:
            return
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.fadeout(max(0, int(fade_ms)))
        except Exception:  # noqa: BLE001
            pass

    def is_busy(self) -> bool:
        if not _ready:
            return False
        try:
            import pygame
            return bool(pygame.mixer.get_init() and pygame.mixer.music.get_busy())
        except Exception:  # noqa: BLE001
            return False

    def set_volume(self, volume: float) -> None:
        if not _ready:
            return
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.set_volume(max(0.0, min(1.0, volume)))
        except Exception:  # noqa: BLE001
            pass


class MusicPlayer:
    """Menu loop + Minecraft-style shuffled match playlist with a quiet gap between tracks.

    Pure state machine (pygame calls go through `backend`). Uses its own local Random instance so it
    never touches global `random` or deterministic gameplay rng streams.
    """

    def __init__(self, backend=None, seed: int | None = None):
        self.backend = backend if backend is not None else _PygameMusicBackend()
        self._rng = random.Random(seed if seed is not None else time.time_ns())
        self.menu_tracks: list[tuple[str, str]] = []
        self.match_tracks: list[tuple[str, str]] = []
        self._bag: list[tuple[str, str]] = []
        self._last_match_stem: str | None = None
        self.mode: str = "none"                # desired mode: "none" | "menu" | "match"
        self.state: str = "idle"               # "idle" | "playing" | "gap" | "fading_out"
        self.current: str | None = None        # stem of the track currently playing (or fading out)
        self.gap_left: float = 0.0
        self._fade_left: float = 0.0
        self._pending_mode: str | None = None
        self._pending_track: tuple[str, str, int] | None = None   # (stem, path, loops)

    def set_tracks(self, menu_tracks: list[tuple[str, str]], match_tracks: list[tuple[str, str]]) -> None:
        self.menu_tracks = list(menu_tracks)
        self.match_tracks = list(match_tracks)
        valid = {stem for stem, _ in self.match_tracks}
        self._bag = [(s, p) for s, p in self._bag if s in valid]

    def _next_match_track(self) -> tuple[str, str] | None:
        if not self.match_tracks:
            return None
        if not self._bag:
            self._bag = list(self.match_tracks)
            self._rng.shuffle(self._bag)
            # Avoid playing the exact same track twice in a row across bag boundaries.
            if len(self._bag) >= 2 and self._bag[0][0] == self._last_match_stem:
                self._bag.append(self._bag.pop(0))
        track = self._bag.pop(0)
        self._last_match_stem = track[0]
        return track

    def _start_track(self, stem: str, path: str, loops: int, volume: float, fade_in_ms: int) -> bool:
        if self.backend.play(path, loops=loops, fade_ms=fade_in_ms, volume=volume):
            self.current = stem
            self.state = "playing"
            self.gap_left = 0.0
            self._fade_left = 0.0
            return True
        self.current = None
        self.state = "idle"
        return False

    def _start_mode_now(self, mode: str, volume: float, fade_in_ms: int) -> None:
        if mode == "menu":
            if not self.menu_tracks:
                self.current = None
                self.state = "idle"
                return
            stem, path = self.menu_tracks[0]
            self._start_track(stem, path, loops=-1, volume=volume, fade_in_ms=fade_in_ms)
        elif mode == "match":
            track = self._next_match_track()
            if track is None:
                self.current = None
                self.state = "idle"
                return
            self._start_track(track[0], track[1], loops=0, volume=volume, fade_in_ms=fade_in_ms)
        else:
            self.current = None
            self.state = "idle"
            self.gap_left = 0.0

    def set_mode(self, mode: str, enabled: bool, volume: float, fade_in_ms: int, fade_out_ms: int) -> None:
        if mode not in _MUSIC_MODES:
            raise ValueError(f"unknown music mode: {mode!r}")
        prev_mode = self.mode
        self.mode = mode
        self._pending_track = None
        if not enabled or not self.backend.can_play():
            if self.state in ("playing", "fading_out"):
                self.backend.stop()
            self.state = "idle"
            self.current = None
            self.gap_left = 0.0
            self._pending_mode = None
            return
        # Stay seamless if already in the requested mode (e.g. restarting a match).
        if mode == prev_mode and self.state in ("playing", "gap") and self._pending_mode is None:
            return
        if self.state == "playing" and self.backend.is_busy():
            if fade_out_ms > 0:
                self.backend.fadeout(fade_out_ms)
                self.state = "fading_out"
                self._fade_left = fade_out_ms / 1000.0
                self._pending_mode = mode
                return
            self.backend.stop()
        elif self.state == "fading_out":
            self._pending_mode = mode
            return
        self._pending_mode = None
        self.gap_left = 0.0
        self._start_mode_now(mode, volume=volume, fade_in_ms=fade_in_ms)

    def sync_enabled(self, enabled: bool, volume: float, fade_in_ms: int, fade_out_ms: int) -> None:
        if not enabled:
            self._pending_mode = None
            self._pending_track = None
            self.gap_left = 0.0
            if self.state in ("playing", "fading_out"):
                if fade_out_ms > 0 and self.backend.is_busy():
                    self.backend.fadeout(fade_out_ms)
                else:
                    self.backend.stop()
            self.state = "idle"
            self.current = None
            return
        if self.mode != "none" and self.state == "idle" and self.backend.can_play():
            self._start_mode_now(self.mode, volume=volume, fade_in_ms=fade_in_ms)

    def play_specific(self, stem: str, path: str, loops: int, enabled: bool, volume: float,
                      fade_in_ms: int) -> bool:
        self._pending_mode = None
        self._pending_track = None
        self.gap_left = 0.0
        if not enabled or not self.backend.can_play():
            return False
        return self._start_track(stem, path, loops=loops, volume=volume, fade_in_ms=fade_in_ms)

    def skip_next(self, enabled: bool, volume: float, fade_in_ms: int) -> str | None:
        if not enabled or not self.backend.can_play() or not self.match_tracks:
            return None
        self.mode = "match"
        self._pending_mode = None
        self._pending_track = None
        self.gap_left = 0.0
        track = self._next_match_track()
        if track is None:
            return None
        if self._start_track(track[0], track[1], loops=0, volume=volume, fade_in_ms=fade_in_ms):
            return track[0]
        return None

    def stop_now(self, fade_out_ms: int = 0) -> None:
        self.mode = "none"
        self._pending_mode = None
        self._pending_track = None
        self.gap_left = 0.0
        if self.state in ("playing", "fading_out") and self.backend.is_busy() and fade_out_ms > 0:
            self.backend.fadeout(fade_out_ms)
            self.state = "fading_out"
            self._fade_left = fade_out_ms / 1000.0
            self._pending_mode = "none"
            return
        self.backend.stop()
        self.state = "idle"
        self.current = None

    def update(self, dt: float, enabled: bool, volume: float, gap_s: float, fade_in_ms: int) -> None:
        if not enabled or not self.backend.can_play():
            return
        dt = max(0.0, float(dt))
        if self.state == "fading_out":
            self._fade_left = max(0.0, self._fade_left - dt)
            if self._fade_left <= 0.0 or not self.backend.is_busy():
                target = self._pending_mode if self._pending_mode is not None else self.mode
                self._pending_mode = None
                self.current = None
                self.state = "idle"
                if target != "none":
                    self._start_mode_now(target, volume=volume, fade_in_ms=fade_in_ms)
            return
        if self.state == "playing":
            if not self.backend.is_busy():
                self.current = None
                if self.mode == "match" and self.match_tracks:
                    if gap_s > 0.0:
                        self.state = "gap"
                        self.gap_left = float(gap_s)
                    else:
                        self._start_mode_now("match", volume=volume, fade_in_ms=fade_in_ms)
                elif self.mode == "menu" and self.menu_tracks:
                    self._start_mode_now("menu", volume=volume, fade_in_ms=fade_in_ms)
                else:
                    self.state = "idle"
            return
        if self.state == "gap":
            if self.mode != "match":
                self.state = "idle"
                self.gap_left = 0.0
                return
            self.gap_left = max(0.0, self.gap_left - dt)
            if self.gap_left <= 0.0:
                self._start_mode_now("match", volume=volume, fade_in_ms=fade_in_ms)


_music = MusicPlayer()


def _scan_files() -> dict[str, str]:
    found: dict[str, str] = {}
    folder = paths.SOUNDS_DIR
    if not os.path.isdir(folder):
        return found
    for entry in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(entry)
        low = ext.lower()
        if low not in _EXTS:
            continue
        if stem not in found or _EXTS.index(low) < _EXTS.index(os.path.splitext(found[stem])[1].lower()):
            found[stem] = os.path.join(folder, entry)
    return found


def _find_file(key: str) -> str | None:
    path = _files.get(key)
    if path is not None:
        return path
    folder = paths.SOUNDS_DIR
    for ext in _EXTS:
        cand = os.path.join(folder, key + ext)
        if os.path.isfile(cand):
            _files[key] = cand
            return cand
    return None


def _eff_volume(kind: str) -> float:
    override = _volumes.get(kind)
    if override is not None:
        return max(0.0, min(1.0, float(override)))
    if kind == "master":
        return max(0.0, min(1.0, float(balance.AUDIO_MASTER_VOLUME)))
    if kind == "sfx":
        return max(0.0, min(1.0, float(balance.AUDIO_SFX_VOLUME)))
    if kind == "music":
        return max(0.0, min(1.0, float(balance.AUDIO_MUSIC_VOLUME)))
    return 1.0


def _eff_music_volume() -> float:
    return _eff_volume("master") * _eff_volume("music")


def music_enabled() -> bool:
    if _music_enabled_override is not None:
        return _music_enabled_override
    return bool(balance.AUDIO_MUSIC_ENABLED)


def set_music_enabled(enabled: bool | None) -> None:
    """Override music on/off at runtime (`None` restores balance.AUDIO_MUSIC_ENABLED)."""
    global _music_enabled_override
    _music_enabled_override = None if enabled is None else bool(enabled)
    _music.sync_enabled(
        music_enabled(),
        volume=_eff_music_volume(),
        fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
        fade_out_ms=int(balance.AUDIO_MUSIC_FADE_OUT_MS),
    )


def init() -> bool:
    """Initialize mixer if possible, preload assets/sounds/, and scan assets/music/. Never raises."""
    global _ready, _initialized
    _initialized = True
    _errors.clear()
    _files.clear()
    _files.update(_scan_files())
    _sounds.clear()
    _music.set_tracks(*scan_music_dir())
    _ready = False
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(
                frequency=int(balance.AUDIO_MIXER_FREQ),
                size=-16,
                channels=2,
                buffer=int(balance.AUDIO_MIXER_BUFFER),
            )
        if pygame.mixer.get_init():
            pygame.mixer.set_num_channels(max(8, int(balance.AUDIO_CHANNELS)))
            pygame.mixer.music.set_volume(_eff_music_volume())
            _ready = True
    except Exception as e:  # noqa: BLE001 - headless / missing device must never crash
        _errors.append(f"mixer: {e}")
        _ready = False
    if _ready:
        _load_all_sounds()
    return _ready


def _load_all_sounds() -> None:
    import pygame
    for key, path in sorted(_files.items()):
        try:
            _sounds[key] = pygame.mixer.Sound(path)
        except (pygame.error, OSError) as e:
            _errors.append(f"sound {key}: {e}")


def reload() -> list[str]:
    """`reload assets`: rescan assets/sounds/ and assets/music/, reload every Sound object."""
    _missing.clear()
    _last_play.clear()
    init()
    _music.sync_enabled(
        music_enabled(),
        volume=_eff_music_volume(),
        fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
        fade_out_ms=int(balance.AUDIO_MUSIC_FADE_OUT_MS),
    )
    return list(_errors)


def refresh(changed: list[str]) -> None:
    """F5 balance reload: update mixer channels, live music volume, or music enabled flag."""
    if not _ready:
        return
    if "AUDIO_CHANNELS" in changed:
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.set_num_channels(max(8, int(balance.AUDIO_CHANNELS)))
        except Exception:  # noqa: BLE001
            pass
    if "AUDIO_MASTER_VOLUME" in changed or "AUDIO_MUSIC_VOLUME" in changed:
        _music.backend.set_volume(_eff_music_volume())
    if "AUDIO_MUSIC_ENABLED" in changed and _music_enabled_override is None:
        _music.sync_enabled(
            music_enabled(),
            volume=_eff_music_volume(),
            fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
            fade_out_ms=int(balance.AUDIO_MUSIC_FADE_OUT_MS),
        )


def set_volumes(master: float | None = None, sfx: float | None = None, music: float | None = None) -> None:
    """Runtime volume overrides (for Slice 24 Settings; None restores balance.py default)."""
    if master is not None:
        _volumes["master"] = max(0.0, min(1.0, float(master)))
    if sfx is not None:
        _volumes["sfx"] = max(0.0, min(1.0, float(sfx)))
    if music is not None:
        _volumes["music"] = max(0.0, min(1.0, float(music)))
    if _ready:
        _music.backend.set_volume(_eff_music_volume())


def set_music_mode(mode: str) -> None:
    """Switch background music mode: 'menu', 'match', or 'none'."""
    _music.set_mode(
        mode,
        enabled=music_enabled(),
        volume=_eff_music_volume(),
        fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
        fade_out_ms=int(balance.AUDIO_MUSIC_FADE_OUT_MS),
    )


def update_music(dt: float) -> None:
    """Advance music fades and the quiet gap between match tracks. Called with real dt every frame."""
    _music.update(
        dt,
        enabled=music_enabled(),
        volume=_eff_music_volume(),
        gap_s=float(balance.AUDIO_MUSIC_GAP),
        fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
    )


def next_music_track() -> str | None:
    """Skip straight to the next shuffled match track (enables music if needed via caller)."""
    return _music.skip_next(
        enabled=music_enabled(),
        volume=_eff_music_volume(),
        fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS),
    )


def play_music_track(query: str) -> str | None:
    """Find a track by exact stem or case-insensitive substring and play it immediately."""
    if not _initialized:
        _music.set_tracks(*scan_music_dir())
    all_tracks = [(s, p, -1) for s, p in _music.menu_tracks] + [(s, p, 0) for s, p in _music.match_tracks]
    q = query.strip().lower()
    if not q:
        return None
    exact = [t for t in all_tracks if t[0].lower() == q]
    matches = exact or [t for t in all_tracks if q in t[0].lower()]
    if not matches:
        return None
    stem, path, loops = matches[0]
    _music.mode = "menu" if loops == -1 else "match"
    if _music.play_specific(stem, path, loops=loops, enabled=music_enabled(),
                            volume=_eff_music_volume(), fade_in_ms=int(balance.AUDIO_MUSIC_FADE_IN_MS)):
        return stem
    return None


def stop_music(fade: bool = True) -> None:
    _music.stop_now(fade_out_ms=int(balance.AUDIO_MUSIC_FADE_OUT_MS) if fade else 0)


def music_tracks() -> tuple[list[str], list[str]]:
    """Return (menu_stems, match_stems) from assets/music/."""
    if not _initialized:
        menu, match = scan_music_dir()
        return [s for s, _ in menu], [s for s, _ in match]
    return [s for s, _ in _music.menu_tracks], [s for s, _ in _music.match_tracks]


def music_info() -> dict:
    menu_stems, match_stems = music_tracks()
    state = _music.state
    if state == "gap":
        state = f"gap ({_music.gap_left:.1f}s left)"
    return {
        "enabled": music_enabled(),
        "mode": _music.mode,
        "state": state,
        "track": _music.current or "-",
        "volume": f"{_eff_volume('music'):.2f} (effective {_eff_music_volume():.2f})",
        "gap": f"{float(balance.AUDIO_MUSIC_GAP):.1f}s",
        "tracks": f"{len(menu_stems)} menu, {len(match_stems)} match",
    }


def register(*keys: str) -> None:
    _known.update(keys)


def play(key: str, volume: float = 1.0, **_kw) -> bool:
    """Play a sound by key. Returns True if played, False if missing / throttled / muted / no device."""
    _asked[key] = _asked.get(key, 0) + 1
    if not _initialized:
        _files.update(_scan_files())
    path = _find_file(key)
    if path is None:
        _missing.add(key)
        return False
    if not _ready:
        return False
    snd = _sounds.get(key)
    if snd is None:
        return False
    vol = _eff_volume("master") * _eff_volume("sfx") * float(balance.AUDIO_KEY_VOLUMES.get(key, 1.0)) * float(volume)
    if vol <= 0.0:
        return False
    now = time.perf_counter()
    cd = float(balance.AUDIO_KEY_COOLDOWNS.get(key, balance.AUDIO_COOLDOWN))
    if cd > 0.0 and now - _last_play.get(key, -1e9) < cd:
        return False
    try:
        import pygame
        ch = pygame.mixer.find_channel(False)
        if ch is None:
            return False
        ch.set_volume(max(0.0, min(1.0, vol)))
        ch.play(snd)
        _last_play[key] = now
        return True
    except Exception:  # noqa: BLE001
        return False


def missing() -> list[str]:
    """Sounds asked for via play() that have no audio file on disk."""
    return sorted(_missing)


def missing_known() -> list[str]:
    """Registered sound keys that currently have no audio file in assets/sounds/."""
    files = _files if _initialized else _scan_files()
    return sorted(k for k in _known if k not in files)


def known() -> list[str]:
    return sorted(_known)


def loaded() -> list[str]:
    return sorted(_sounds)


def errors() -> list[str]:
    return list(_errors)


def debug_info() -> dict:
    files = _files if _initialized else _scan_files()
    menu_stems, match_stems = music_tracks()
    status = "ready" if _ready else "no device (silent)"
    return {
        "status": status,
        "files": len(files),
        "loaded": len(_sounds),
        "channels": int(balance.AUDIO_CHANNELS),
        "volumes": f"master {_eff_volume('master'):.2f} · sfx {_eff_volume('sfx'):.2f} · music {_eff_volume('music'):.2f}",
        "music": f"{'on' if music_enabled() else 'off'} · mode {_music.mode} · {_music.state} · "
                 f"{_music.current or '-'} ({len(menu_stems)} menu, {len(match_stems)} match)",
        "keys known": len(_known),
        "asked": sum(_asked.values()),
        "missing": len(_missing),
    }


def register_commands(reg) -> None:
    """Dev console commands for inspecting and testing music before/after Slice 24."""
    from mortui.core.commands import Arg, CommandError, FLOAT, ONOFF, REST, did_you_mean

    def music_status(_ctx, state=None):
        if state is None:
            info = music_info()
            return [f"{k}: {v}" for k, v in info.items()]
        on = state == "on"
        set_music_enabled(on)
        cur = f" (playing {_music.current})" if on and _music.current else ""
        return f"Music {'on' if on else 'off'}{cur}."

    def music_next(_ctx):
        if not music_enabled():
            set_music_enabled(True)
        stem = next_music_track()
        if stem is None:
            return "No match tracks available (or no audio device)."
        return f"Playing next match track: {stem}"

    def music_play(_ctx, name):
        if not music_enabled():
            set_music_enabled(True)
        stem = play_music_track(name)
        if stem is None:
            menu_stems, match_stems = music_tracks()
            cands = menu_stems + match_stems
            if cands:
                raise CommandError(did_you_mean(name, cands, "music track"))
            return "No music tracks found in assets/music/."
        return f"Playing music track: {stem}"

    def music_stop(_ctx):
        stop_music(fade=True)
        return "Music stopped."

    def music_vol(_ctx, value):
        if not 0.0 <= value <= 1.0:
            raise CommandError("Music volume must be between 0.0 and 1.0.")
        set_volumes(music=value)
        return f"Music volume set to {value:.2f} (effective {_eff_music_volume():.2f})."

    def music_list(_ctx):
        menu_stems, match_stems = music_tracks()
        return [
            f"Menu ({len(menu_stems)}): {', '.join(menu_stems) or '(none)'}",
            f"Match ({len(match_stems)}): {', '.join(match_stems) or '(none)'}",
        ]

    reg.add("music", music_status, args=[Arg("state", ONOFF, optional=True)],
            help="show music state, or turn music on/off at runtime", example="music on")
    reg.add("music next", music_next, help="skip to the next shuffled match track")
    reg.add("music play", music_play, args=[Arg("name", REST, help="track stem or substring")],
            help="play a specific track from assets/music/", example="music play glass_key")
    reg.add("music stop", music_stop, help="fade out and stop the current music track")
    reg.add("music vol", music_vol, args=[Arg("value", FLOAT, help="0.0 to 1.0")],
            help="override music volume (0.0 .. 1.0)", example="music vol 0.4")
    reg.add("music list", music_list, help="list discovered menu and match tracks in assets/music/")
