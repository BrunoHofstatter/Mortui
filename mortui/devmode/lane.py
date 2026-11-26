"""Firing lane numbers (doc 13 §13.5): what the dummies measure. Pure module: no pygame. Test mode only.

It only LISTENS to events (`hit`, `weapon` shots and swings), so it measures exactly what the real systems
did. Numbers:
- burst DPS of a streak: damage of every SHOT but the last / time from the first shot's hits to the last's
  (a Shotgun blast's pellets share one shot id, so a blast counts once).
  A streak = hits by one weapon on one target, each within interval x LANE_STREAK_SLACK of the one before
  (a reload, a pause or a kill + stand-up ends it). On an infinite-HP dummy with uninterrupted fire this
  is damage / fire_interval: the "Burst DPS" column of doc 05 §5.2.
- DPS over the last 3 s / 10 s (LANE_DPS_WINDOWS): HP removed on every dummy / window.
- per kill: hits to kill, time to kill (first hit -> killing hit), coins paid ("12.5 x4").
- ammo used, swings, hits and coins paid since the last reset.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import balance


@dataclass
class Streak:
    target: int
    weapon: str
    first: float
    last: float
    hits: int = 1
    damage_before_last: float = 0.0
    last_damage: float = 0.0
    shots: int = 1
    last_shot: int | None = None

    def burst(self) -> float | None:
        span = self.last - self.first
        if self.shots < 2 or span <= 0:
            return None
        return self.damage_before_last / span


@dataclass
class Life:
    """Hits on one target since it was last killed (or first hit)."""
    first: float
    hits: int = 0
    coins: list = field(default_factory=list)
    weapons: set = field(default_factory=set)


@dataclass
class Kill:
    target: int
    hits: int
    time: float                 # first hit -> killing hit
    coins: list
    weapons: list
    at: float


def coins_text(values: list[float]) -> str:
    """[12.5, 12.5, 12.5, 12.5] -> '12.5 x4'; [12.5, 12.5, 7.5] -> '12.5 x2 + 7.5'."""
    groups: list[list] = []
    for v in values:
        v = round(v, 6)
        if groups and groups[-1][0] == v:
            groups[-1][1] += 1
        else:
            groups.append([v, 1])
    return " + ".join(f"{v:g} x{n}" if n > 1 else f"{v:g}" for v, n in groups) or "-"


class Lane:
    def __init__(self, interval_of=None):
        """`interval_of(weapon key)` -> fire_interval / cooldown (default: from balance.WEAPONS)."""
        self.interval_of = interval_of or _interval
        self.reset()

    def reset(self) -> None:
        self.hits: deque = deque(maxlen=balance.LANE_HITS_KEEP)   # (time, target, weapon, damage, removed)
        self.streaks: dict[tuple[int, str], Streak] = {}
        self.last_burst: dict[str, Streak] = {}                 # weapon -> the latest streak with 2+ hits
        self.lives: dict[int, Life] = {}
        self.kills: deque[Kill] = deque(maxlen=balance.DEV_LOG_TAIL)
        self.ammo = 0
        self.shots = 0
        self.swings = 0
        self.hit_count = 0
        self.coins = 0.0
        self.damage = 0.0
        self.last_target: int | None = None
        self.last_weapon = ""

    # ---- events ----------------------------------------------------------------------------------
    def on_event(self, ev) -> None:
        d = ev.data
        if ev.kind == "weapon":
            if d.get("what") == "shot":
                self.shots += 1
                self.ammo += d.get("ammo", 1)
            elif d.get("what") == "swing":
                self.swings += 1
        elif ev.kind == "hit" and "target" in d:
            self.add_hit(ev.time, d["target"], d["weapon"], d["damage"], d["removed"], d["coins"], d["killed"],
                         d.get("shot"))

    def add_hit(self, t: float, target: int, weapon: str, damage: float, removed: float, coins: float,
                killed: bool, shot: int | None = None) -> None:
        if self.hits.maxlen != balance.LANE_HITS_KEEP:
            self.hits = deque(self.hits, maxlen=balance.LANE_HITS_KEEP)
        self.hits.append((t, target, weapon, damage, removed))
        self.hit_count += 1
        self.coins += coins
        self.damage += removed
        self.last_target, self.last_weapon = target, weapon
        key = (target, weapon)
        s = self.streaks.get(key)
        gap_ok = s is not None and t - s.last <= self.interval_of(weapon) * balance.LANE_STREAK_SLACK + 1e-6
        if gap_ok and shot is not None and shot == s.last_shot:
            s.hits += 1                          # another pellet of the same blast
            s.last_damage += damage
        elif gap_ok:
            s.hits += 1
            s.shots += 1
            s.damage_before_last += s.last_damage
            s.last, s.last_damage, s.last_shot = t, damage, shot
        else:
            s = Streak(target, weapon, t, t, 1, 0.0, damage, 1, shot)
            self.streaks[key] = s
        if s.shots >= 2:
            self.last_burst[weapon] = s
        life = self.lives.setdefault(target, Life(t))
        life.hits += 1
        life.coins.append(coins)
        life.weapons.add(weapon)
        if killed:
            self.kills.append(Kill(target, life.hits, t - life.first, life.coins, sorted(life.weapons), t))
            del self.lives[target]
            self.streaks.pop(key, None)          # a kill ends the streak (the dummy stands up later)

    # ---- numbers ---------------------------------------------------------------------------------
    def burst(self, weapon: str) -> Streak | None:
        return self.last_burst.get(weapon)

    def dps(self, window: float, now: float) -> float:
        start = now - window
        total = sum(h[4] for h in reversed(self.hits) if h[0] > start)
        return total / window

    def lines(self, now: float, held: str) -> dict:
        info = {}
        weapons = [held] + sorted(w for w in self.last_burst if w != held)
        shown = 0
        for w in weapons:                        # one row per weapon (the held one first)
            s = self.last_burst.get(w)
            if s is not None:
                per = f"{s.hits} hits in {s.shots} shots" if s.hits != s.shots else f"{s.hits} hits"
                info[f"burst {w}"] = f"{s.burst():.1f} dps ({per} / {s.last - s.first:.2f} s)"
                shown += 1
        if not shown:
            info["burst dps"] = "- (fire at one dummy)"
        info["dps"] = "  ·  ".join(f"{w:g} s {self.dps(w, now):.1f}" for w in balance.LANE_DPS_WINDOWS)
        if self.kills:
            k = self.kills[-1]
            info["last kill"] = (f"#{k.target} {k.hits} hits, {k.time:.2f} s, coins {coins_text(k.coins)} = "
                                 f"{sum(k.coins):g} ({', '.join(k.weapons)})")
        else:
            info["last kill"] = "-"
        info["shots · ammo"] = f"{self.shots} shots ({self.ammo} ammo)  ·  {self.swings} swings"
        info["hits · coins"] = f"{self.hit_count} hits  ·  {self.coins:g} coins"
        return info


def _interval(key: str) -> float:
    w = balance.WEAPONS.get(key)
    if w is None:
        return 1.0
    return w["fire_interval"] if w["type"] == "gun" else w["cooldown"]
