"""Audio (plan §2.1, Slice 10, doc 00 §16, doc 12 D4).

Loads placeholder / final sound effects from assets/sounds/<key>.wav (or .ogg) at init/reload time (never
during play). Every slice calls `audio.play(key)` on events and registers keys via `audio.register(...)`.
A missing sound is silent and remembered (`assets missing`, doc 13 §13.12). Nothing here may ever crash the
game: a missing audio device (--hidden, a school PC, mixer init failure) runs silently without errors.
"""

from __future__ import annotations

import os
import time

import balance
from mortui.core import paths

_EXTS = (".wav", ".ogg")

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
        # Prefer .ogg over .wav only if both exist? Actually .wav/.ogg: first found in _EXTS order (.wav then .ogg)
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


def init() -> bool:
    """Initialize mixer if possible and preload every sound in assets/sounds/. Never raises."""
    global _ready, _initialized
    _initialized = True
    _errors.clear()
    _files.clear()
    _files.update(_scan_files())
    _sounds.clear()
    _ready = False
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        if pygame.mixer.get_init():
            pygame.mixer.set_num_channels(max(8, int(balance.AUDIO_CHANNELS)))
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
    """`reload assets`: rescan assets/sounds/ and reload every Sound object."""
    _missing.clear()
    _last_play.clear()
    init()
    return list(_errors)


def refresh(changed: list[str]) -> None:
    """F5 balance reload: update mixer channel count / volumes if AUDIO_* changed."""
    if not _ready:
        return
    if "AUDIO_CHANNELS" in changed:
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.set_num_channels(max(8, int(balance.AUDIO_CHANNELS)))
        except Exception:  # noqa: BLE001
            pass


def set_volumes(master: float | None = None, sfx: float | None = None, music: float | None = None) -> None:
    """Runtime volume overrides (for Slice 24 Settings; None restores balance.py default)."""
    if master is not None:
        _volumes["master"] = max(0.0, min(1.0, float(master)))
    if sfx is not None:
        _volumes["sfx"] = max(0.0, min(1.0, float(sfx)))
    if music is not None:
        _volumes["music"] = max(0.0, min(1.0, float(music)))
    if _ready:
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.set_volume(_eff_volume("master") * _eff_volume("music"))
        except Exception:  # noqa: BLE001
            pass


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
    status = "ready" if _ready else "no device (silent)"
    return {
        "status": status,
        "files": len(files),
        "loaded": len(_sounds),
        "channels": int(balance.AUDIO_CHANNELS),
        "volumes": f"master {_eff_volume('master'):.2f} · sfx {_eff_volume('sfx'):.2f} · music {_eff_volume('music'):.2f}",
        "keys known": len(_known),
        "asked": sum(_asked.values()),
        "missing": len(_missing),
    }
