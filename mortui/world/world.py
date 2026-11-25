"""World: the pure state of one match (plan §2.1). No pygame, no drawing.

Slice 1: the map state, the match seed with its rng streams, the clocks and the event bus.
Later slices add the player, creatures, wallet, round state, doors, perks, power...
"""

from __future__ import annotations

from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.core.rng import Streams
from mortui.world.mapstate import MapState


class World:
    def __init__(self, mapstate: MapState, seed: int, clock: Clocks, events: EventBus, scenario: str = "sandbox",
                 difficulty: str = "easy"):
        self.map = mapstate
        self.seed = int(seed)
        self.scenario = scenario
        self.difficulty = difficulty            # "easy" | "hard" (rounds use it from slice 7)
        self.clock = clock
        self.events = events
        self.rng = Streams(self.seed, emit=self.emit)

    @property
    def time(self) -> float:
        """Game time (s). Every gameplay timer reads this."""
        return self.clock.game_time

    def emit(self, kind: str, text: str, **data):
        return self.events.emit(kind, text, **data)

    def update(self, dt: float) -> None:
        """One game step. Nothing moves on its own yet (systems arrive from slice 3)."""

    def debug_info(self) -> dict:
        return {"seed": self.seed, "difficulty": self.difficulty, "scenario": self.scenario,
                "map revision": self.map.revision}
