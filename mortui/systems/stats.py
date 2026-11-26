"""Match statistics (doc 12 D3, plan §2.1). Pure module: no pygame.

Subscribes one-way to the event bus (`kill` events) and produces a frozen `MatchSummary` when the match
ends (death, victory, or `screen stats`). Never mutates World state.
"""

from __future__ import annotations

from dataclasses import dataclass

import balance
from mortui.systems import economy

_IGNORE_KILL_SOURCES = frozenset({"dev", "killall", "endround", "own blast"})   # own blast: a bomber blew itself up


@dataclass(frozen=True)
class DirectorSnapshot:
    """Frozen snapshot of the round director's real state when a match ends (separate from preview outcome)."""
    phase: str
    round: int
    cleared: tuple[int, ...] = ()


@dataclass(frozen=True)
class MatchSummary:
    outcome: str                # "death" | "victory" (display / preview outcome)
    difficulty: str             # "easy" | "hard"
    round_reached: int          # 0 if no round started (sandbox)
    kills: int
    coins_earned: int
    coins_spent: int
    time: float                 # match game seconds
    favorite_weapon: str | None # weapon key with most kills (None if none)
    new_best: bool = False
    scenario: str = "play"
    director: DirectorSnapshot = DirectorSnapshot("off", 0, ())

    @property
    def won(self) -> bool:
        return self.outcome == "victory"


def format_time(seconds: float) -> str:
    """Format seconds as M:SS (e.g. 0:05, 4:12, 102:09)."""
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"


def round_reached(world) -> int:
    """The round the player reached in this match (0 if no round has begun yet)."""
    d = world.rounds
    if d.phase == "off":
        return 0
    if d.phase == "won":
        return d.round
    if d.phase in ("grace", "break"):
        if d.history:
            return d.history[-1]["round"]
        return d.round if d.rounds_begun > 0 else 0
    return d.round


def display_round(world) -> int:
    """The round numeral shown in the top-left HUD corner (0 = hide)."""
    return round_reached(world)


class MatchStats:
    """Tracks kills and kills-per-weapon for one match via one-way `kill` events."""

    def __init__(self):
        self.kills = 0
        self.kills_by_weapon: dict[str, int] = {}

    def on_event(self, ev) -> None:
        if ev.kind != "kill":
            return
        if ev.data.get("look") == balance.DUMMY_LOOK:
            return
        source = ev.data.get("weapon", "")
        if source in _IGNORE_KILL_SOURCES:
            return
        self.kills += 1
        if source in balance.WEAPONS:
            self.kills_by_weapon[source] = self.kills_by_weapon.get(source, 0) + 1

    def favorite_weapon(self) -> str | None:
        if not self.kills_by_weapon:
            return None
        # Highest kill count; stable tie-breaker by weapon key.
        return min(self.kills_by_weapon, key=lambda k: (-self.kills_by_weapon[k], k))

    def build_summary(self, world, outcome: str, new_best: bool = False) -> MatchSummary:
        d = world.rounds
        snap = DirectorSnapshot(d.phase, d.round, tuple(int(h["round"]) for h in d.history))
        return MatchSummary(
            outcome=outcome,
            difficulty=world.difficulty,
            round_reached=round_reached(world),
            kills=self.kills,
            coins_earned=economy.shown(world.wallet.earned),
            coins_spent=economy.shown(world.wallet.spent),
            time=world.time,
            favorite_weapon=self.favorite_weapon(),
            new_best=new_best,
            scenario=world.scenario,
            director=snap,
        )

    def debug_info(self) -> dict:
        return {"kills": self.kills, "favorite": self.favorite_weapon() or "-"}
