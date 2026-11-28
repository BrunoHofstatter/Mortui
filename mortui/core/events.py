"""Event bus + event log (plan §2.1, doc 13 §6.4). Pure module: no pygame.

Systems emit events (`emit("hit", "pistol → zombie#17: 25 dmg …", target=17)`); effects, audio, the dev
log, the coin ledger and the stats subscribe. Events are one-way: subscribers never change gameplay.

Kinds used across the game: hit, hurt, kill, coins, buy, spawn, round, rng, cmd, error, dev, player
(player: regen pulses, death, teleports, armor and HP changes; `hurt` = hits on the player;
weapon: shots, swings, reloads, switches; `hit` = hits on creatures, `coins` = the coin ledger;
creature: wind-ups, attacks landed / dodged, cancelled wind-ups; map: doors and gates opened / closed;
round: the round director (round start / begin / end, waves, dealing, victory); plan: every planned
creature's status change, planned -> queued -> in closet -> out -> dead; boss: the Round 10 fight (gates, lock-in,
the queen's drop / landing / phases / lines / death, brood eggs and bursts), slice 22).

The log FILE (test mode): every event goes to dev/logs/<date>_<time>_<scenario>.log, one line each,
flushed at once so a crash never loses the last lines. Events from before the file opens are kept and
written first. Old log files beyond balance.DEV_LOG_FILES_KEEP are deleted.
"""

from __future__ import annotations

import os
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

import balance

KINDS = ("hit", "hurt", "kill", "coins", "buy", "spawn", "round", "rng", "cmd", "error", "dev", "player", "weapon",
         "creature", "map", "barricade", "refusal", "plan", "announce", "explosion", "boss_slam", "power",
         "projectile", "pickup", "status", "chest", "boss", "clue", "perk", "panel", "machine", "gamble",
         "present", "bob")


@dataclass
class Event:
    kind: str
    text: str
    time: float                       # game time when it happened
    data: dict = field(default_factory=dict)

    def line(self) -> str:
        """File format: fixed width, so columns line up in a text editor."""
        return f"[{self.time:9.3f}] {self.kind:<5} {self.text}"

    def short(self) -> str:
        """On-screen format (proportional font): first line only."""
        return f"{self.time:.2f}  {self.kind}  {self.text.splitlines()[0] if self.text else ''}"


class EventBus:
    def __init__(self, time_fn: Callable[[], float] = lambda: 0.0):
        self.time_fn = time_fn
        self._subs: list[tuple[frozenset | None, Callable[[Event], None]]] = []
        self.recent: deque[Event] = deque(maxlen=balance.DEV_BUG_LOG_LINES)   # for the bug record
        self.counts: dict[str, int] = {}

    def subscribe(self, fn: Callable[[Event], None], kinds=None) -> None:
        self._subs.append((frozenset(kinds) if kinds else None, fn))

    def unsubscribe(self, fn) -> None:
        # `!=`, not `is not`: a bound method (scene._on_event) is a new object each time it is read.
        self._subs = [(k, f) for k, f in self._subs if f != fn]

    def emit(self, kind: str, text: str, **data) -> Event:
        ev = Event(kind, text, self.time_fn(), data)
        if self.recent.maxlen != balance.DEV_BUG_LOG_LINES:          # F5 changed the size
            self.recent = deque(self.recent, maxlen=balance.DEV_BUG_LOG_LINES)
        self.recent.append(ev)
        self.counts[kind] = self.counts.get(kind, 0) + 1
        for kinds, fn in list(self._subs):
            if kinds is None or kind in kinds:
                fn(ev)
        return ev


def log_file_name(scenario: str, when: float | None = None) -> str:
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(when))
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in scenario) or "match"
    return f"{stamp}_{safe}.log"


class LogFile:
    """Writes every event to one file per match (scenario load)."""

    def __init__(self, folder: str):
        self.folder = folder
        self.path: str | None = None
        self._f = None
        self._early: list[str] = []          # lines from before the first file opened
        self.error = ""

    def open(self, scenario: str, header: list[str] | None = None) -> str | None:
        self.close()
        try:
            os.makedirs(self.folder, exist_ok=True)
            path = os.path.join(self.folder, log_file_name(scenario))
            self._f = open(path, "a", encoding="utf-8", buffering=1)
            self.path = path
        except OSError as e:
            self._f, self.path = None, None
            self.error = f"can't write the log file: {e}"
            return None
        for line in header or []:
            self._f.write(line + "\n")
        for line in self._early:
            self._f.write(line + "\n")
        self._early.clear()
        self._prune()
        return self.path

    def write(self, ev: Event) -> None:
        line = ev.line()
        if self._f is None:
            if len(self._early) < balance.DEV_BUG_LOG_LINES:
                self._early.append(line)
            return
        try:
            self._f.write(line + "\n")
        except (OSError, ValueError):
            self._f = None

    def close(self) -> None:
        if self._f is not None:
            try:
                self._f.close()
            except OSError:
                pass
        self._f = None

    def _prune(self) -> None:
        try:
            logs = sorted(n for n in os.listdir(self.folder) if n.endswith(".log") and n[:4].isdigit())
        except OSError:
            return
        for name in logs[:-balance.DEV_LOG_FILES_KEEP]:
            try:
                os.remove(os.path.join(self.folder, name))
            except OSError:
                pass
