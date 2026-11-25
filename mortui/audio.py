"""Audio (plan §2.1). Slice 1: a SILENT stub with the real interface; real sounds arrive in slice 10.

Every slice calls `audio.play(key)` for its sounds from day one and lists its keys with `register()`.
A missing sound is silent and remembered (`assets missing`, slice 10). Nothing here may ever crash the
game: no audio device (--hidden, a school PC) is fine.
"""

from __future__ import annotations

_known: set[str] = set()          # keys some system said it will play
_asked: dict[str, int] = {}       # key -> times asked
_missing: set[str] = set()        # asked for but no sound exists (all of them, in the stub)


def register(*keys: str) -> None:
    _known.update(keys)


def play(key: str, **_kw) -> None:
    """Play a sound by key. The stub only counts the request."""
    _asked[key] = _asked.get(key, 0) + 1
    _missing.add(key)


def missing() -> list[str]:
    return sorted(_missing)


def known() -> list[str]:
    return sorted(_known)


def debug_info() -> dict:
    return {"sounds": "stub (silent)", "keys known": len(_known), "asked": sum(_asked.values()),
            "missing": len(_missing)}
