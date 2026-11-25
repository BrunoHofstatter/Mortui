"""World: the pure state of one match (plan §2.1). No pygame, no drawing.

Slice 1: the map state, the match seed with its rng streams, the clocks and the event bus.
Slice 3: the player (systems/player.py), at the map's player start.
Slice 4: the player's weapons (weapons/base.py), the wallet (systems/economy.py), creatures (the lane
dummy for now) and one id counter for every entity.
Later slices add round state, doors, perks, power...
"""

from __future__ import annotations

import balance
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.core.rng import Streams
from mortui.systems import economy
from mortui.systems import player as player_sys
from mortui.weapons import base as weapons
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
        self._next_id = 0
        self.wallet = economy.Wallet(balance.STARTING_COINS)
        self.creatures: list = []               # every creature (sorted by id: spawn order)
        self.player = player_sys.create(self)
        self.player.weapons = weapons.create()

    def next_id(self) -> int:
        """Ids for creatures, shots and pickups (map objects keep their own #ids)."""
        self._next_id += 1
        return self._next_id

    @property
    def time(self) -> float:
        """Game time (s) at the end of the current game step. Every gameplay timer reads this."""
        return self.clock.now

    def emit(self, kind: str, text: str, **data):
        return self.events.emit(kind, text, **data)

    def update(self, dt: float) -> None:
        """One game step: the player moves and aims (its intent was set by the input before the step), its
        weapons act from the new position, then the creatures."""
        p = self.player
        player_sys.update(self, p, dt)
        weapons.set_trigger(p, p.intent.fire)
        weapons.update(self, p, dt)
        for c in list(self.creatures):
            c.update(self, dt)

    def debug_info(self) -> dict:
        return {"seed": self.seed, "difficulty": self.difficulty, "scenario": self.scenario,
                "map revision": self.map.revision, "creatures": len(self.creatures),
                "coins": round(self.wallet.coins, 3)}
