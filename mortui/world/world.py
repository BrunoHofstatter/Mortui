"""World: the pure state of one match (plan §2.1). No pygame, no drawing.

Slice 1: the map state, the match seed with its rng streams, the clocks and the event bus.
Slice 3: the player (systems/player.py), at the map's player start.
Slice 4: the player's weapons (weapons/base.py), the wallet (systems/economy.py), creatures (the lane
dummy for now) and one id counter for every entity.
Slice 5: the ground flow field (budgeted, double-buffered, rebuilt when the player changes tile or the
map changes), the spatial hash (rebuilt every step), real creatures (creatures/registry.py), `ai off`.
Slice 6: the barricades (systems/barricades.py: planks in the map state, occupants, who hits which plank)
and the player's hold-E repair (systems/interact.py), right after the weapons each step.
Slice 7: the round director (systems/rounds.py, `rounds`) and its window onto this World
(systems/spawner.py, `spawn_env`); it acts after the creatures each step (`autokill` first).
Slice 8: doors (systems/doors.py: bought with E, `unlocked` rooms), armor stations (systems/armor.py), the E
key's shared state (systems/interact.py: closest target, press-only doors / armor, refusals) and room
visibility (world/visibility.py: visible / tease / dark rooms and their fading light, "seen" map icons),
updated every step after the E key (a door bought this step shows at once).
Slice 12: the light sources (world/lights.py, from the map's `light` objects) and the power state
(systems/power.py). The renderer reads both.
Slice 14: the FLYING field (world/flowfield.py on FLYER_WALKABLE: `+` walkable), built only while something that
flies (Bats) is alive; it shares the per-frame budget with the ground field (half each while both build).
Bomber blasts go through systems/explosions.py.
Slice 13: cobwebs and the player's slows (systems/status.py, before the player moves), enemy shots
(weapons/projectiles.py, after the creatures) and pickups (systems/pickups.py: Max Ammo).
Slice 17: the lucky chest (systems/chest.py): the active chest, its roll (rolling -> waiting -> taken / disposed /
expired) and its moves; E / F reach it through systems/interact.py. While its menu is open the game is paused
(owner "chest"), so a step that starts with the menu open does nothing.
Slice 18: the real power (systems/power.py): one switch spot chosen per match (`setup` stream), the power menu
(pause owner "power") with its tasks on the task clock (tasks/), power on from the switch room. E reaches the
switch through systems/interact.py.
Slice 19: the clue note (systems/clue.py): branch, spot(s) and clue text from `setup` after the switch; every step
its reveal (range + line of sight) and fade; E picks it up through systems/interact.py.
Slice 20: perk stations (systems/perks.py: `perk_stations`, the Golden Bullets bag in `perks`) and the non-pausing
side panel (systems/sidepanel.py, `panel`): E at a station opens it; every step, before the E key, it closes when
the player is out of range. Later slices add machines...
Slice 22: the Round 10 boss fight (systems/boss.py, `boss`): gates, lock-in, the Spider Queen (bosses/queen.py), her
brood eggs and phases, stepped after the creatures (before the director, so a phase's wave starts the same step). The
BIG-BODY field (`flow_big`, world/flowfield.BigBody) exists only while she lives and shares the per-frame budget.
Slice 27: the Rainbow trails (weapons/uniques.py, `trails`), stepped right after the statuses (before the player moves:
the speed trail boost counts this step, creatures on a slow trail are slowed before they walk); `unique_counts`.
"""

from __future__ import annotations

import time

import balance
from mortui.core.clock import Clocks
from mortui.core.events import EventBus
from mortui.core.rng import Streams
from mortui.creatures import base as creature_base
from mortui.systems import (armor, barricades, bob, boss, chest, clue, doors, economy, gamble, interact, machines,
                            perks, pickups, power, rounds, sidepanel, spawner, status)
from mortui.systems import player as player_sys
from mortui.weapons import base as weapons
from mortui.creatures.hound import assign_pounces
from mortui.weapons import moving, projectiles, uniques
from mortui.world import flowfield, lights
from mortui.world.mapstate import FLOW_FLY_KINDS, FLOW_GROUND_KINDS, MapState
from mortui.world.spatial import SpatialHash
from mortui.world.visibility import Visibility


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
        self.moving_shots = []                   # player projectiles, oldest first
        self.projectiles: list = []             # enemy shots in the air (weapons/projectiles.py)
        self.splash_stats = projectiles.new_splash_stats()   # Splasher flask splashes / hits / blocks (slice 29)
        self.webs: list = []                    # cobweb patches (systems/status.py), oldest first
        self.dots: dict = {}                    # damage over time on creatures: id -> status.Dots (slice 21)
        self.trails: list = []                  # Rainbow trails on the floor (weapons/uniques.py, slice 27)
        self.unique_counts = uniques.new_counts()   # crits, glancing stuns, trails, boosts (checks)
        self.pickups: list = []                 # Max Ammo on the floor (systems/pickups.py)
        self.latched_hounds = {}
        self.ai_on = True                       # `ai off`: creatures stand still
        self.flow = flowfield.Builder(flowfield.Grid.from_map(mapstate, FLOW_GROUND_KINDS, weighted=True))
        self.flow.before_start = lambda: self.flow.grid.sync(self.map)
        self.flow_plain = flowfield.Builder(flowfield.Grid.from_map(mapstate, FLOW_GROUND_KINDS, weighted=False))
        self.flow_plain.before_start = lambda: self.flow_plain.grid.sync(self.map)
        self.flow_fly = flowfield.Builder(flowfield.Grid.from_map(mapstate, FLOW_FLY_KINDS, weighted=True))
        self.flow_fly.before_start = lambda: self.flow_fly.grid.sync(self.map)
        self.flyers_alive = 0                   # living creatures that fly (the flying field runs only for them)
        self.flow_big = None                    # the big-body field (flowfield.BigBody) while a boss lives (slice 22)
        self.flow_budget: int | None = None     # tiles left this frame (begin_frame); None = a full budget per step
        self.bob = bob.BobState()               # Bob the Builder? temporary plank wall (slice 36)
        self.spatial = SpatialHash(balance.SPATIAL_CELL)
        self.max_creature_radius = creature_base.max_radius()     # spatial hash queries pad by this
        # Wall-clock costs of the last frames (the F2 overlay reads and zeroes them; gameplay never does).
        self.perf = {"flow_ms": 0.0, "flow_nodes": 0, "ai_ms": 0.0, "steps": 0}
        self.barricades = barricades.build(self)     # id -> Barricade
        self.repair = barricades.RepairState()
        self.interact = interact.State()
        self.unlocked: set[str] = doors.start_rooms(mapstate)    # rooms reached through bought doors
        self.armor_stations = armor.stations(mapstate)
        self.perk_stations = perks.stations(mapstate)    # perk station objects by id (slice 20)
        self.perks = perks.PerkState()             # the Golden Bullets bag (the player's perks: player.perks)
        self.panel = sidepanel.SidePanel()          # the open non-pausing side panel (closed: kind None)
        self.upgrade_machines = machines.machine_objs(mapstate)    # the Upgrade Machine (Kitchen) by id (slice 21)
        self.specialis_machines = machines.machine_objs(mapstate, machines.KIND_SPECIALIS)   # Ballroom (slice 23)
        self.specialis = machines.SpecialisState()     # Dragon's Wrath per round, refills
        self.rota_machines = machines.machine_objs(mapstate, gamble.KIND)    # Rota Fortunae (Alchemy Lab, slice 23)
        self.gamble = gamble.GambleState()          # its panel choices, the spin, the results
        self.chests = chest.chests(mapstate)     # lucky chest objects by id (slice 17)
        self.chest = chest.create(self)          # the active one (`setup` stream), its roll and menu
        self.power = power.PowerState()         # matches start with the power off (doc 02 §9)
        power.choose_switch(self)                # the switch spot (`setup` stream, after the chest)
        self.clue = clue.create(self)            # the clue note (`setup` stream, after the switch)
        self.visibility = Visibility(mapstate, power_switch=self.power.switch)
        self.lights = lights.build(mapstate)     # light sources (doc 12 A6), sorted by id
        self.rounds = rounds.Director(difficulty)     # off until `round <n>` (test mode) or normal play starts it
        self.boss = boss.Fight(mapstate)         # the Round 10 boss fight (off until round 10 begins)
        self.spawn_env = spawner.WorldEnv(self)
        self.autokill = False                   # test tool: creatures that leave their closet die at once
        self.player = player_sys.create(self)
        self.player.weapons = weapons.create()
        self.request_flow()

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
        """One game step: the spatial hash, the player moves and aims (its intent was set by the input
        before the step; it can't walk into creatures), its weapons act from the new position, the flow
        field works on its budget, the creatures act, then the hits on the player resolve (one per step)."""
        p = self.player
        if self.chest.menu_open or self.power.menu_open:   # a menu opened inside this frame: later sub-steps wait
            return
        self.spatial.rebuild([c for c in self.creatures if not c.dead])
        status.update(self, dt)
        perks.update(self, p)                    # Energy Shield & Bob cooldown completion (slices 35-36)
        bob.update(self, dt)                     # Bob wall lifetime & crumble (slice 36)
        uniques.update(self, dt)                 # Rainbow trails: slow creatures, the speed boost (slice 27)
        player_sys.update(self, p, dt)
        for hound in self.latched_hounds.values():
            hound.follow(self)
        weapons.set_trigger(p, p.intent.fire)
        weapons.update(self, p, dt)
        moving.update(self, dt)
        if self.dots:
            status.spread_fire(self)
        sidepanel.update(self, p)              # out of range (+ margin) closes it, before E is read
        interact.update(self, p)
        self.visibility.update(self, dt)
        clue.update(self, dt)
        self.request_flow()
        budget = balance.FLOW_NODES_PER_FRAME if self.flow_budget is None else self.flow_budget
        active_builders = []
        if self.flow.running():
            active_builders.append(self.flow)
        if self.bob.wall is not None and self.flow_plain.running():
            active_builders.append(self.flow_plain)
        if self.flyers_alive > 0 and self.flow_fly.running():
            active_builders.append(self.flow_fly)
        if self.flow_big is not None and self.flow_big.builder.running():
            active_builders.append(self.flow_big.builder)
        nodes = 0
        rem = len(active_builders)
        for bld in active_builders:
            left = budget - nodes
            if left <= 0:
                break
            share = max(1, left // rem)
            got = bld.step(share)
            nodes += got
            if got:
                self.perf["flow_ms"] += bld.ms_last
            rem -= 1
        if self.flow_budget is not None:
            self.flow_budget -= nodes
        self.perf["flow_nodes"] += nodes
        t0 = time.perf_counter()
        for c in self.creatures:                 # separation from ONE snapshot of positions (hash in sync)
            if not c.dead and c.family != "dummy":
                c.separate(self)
        assign_pounces(self)
        for c in list(self.creatures):
            c.update(self, dt)
        projectiles.update(self, dt)
        status.update_dots(self)                 # bleed / burn ticks (coins like any hit)
        self.perf["ai_ms"] += (time.perf_counter() - t0) * 1000.0
        pickups.update(self, dt)
        chest.update(self)
        gamble.update(self)                      # a spin that stops pays wherever you are (slice 23)
        boss.update(self, dt)                    # gates, lock-in, phases, eggs (slice 22)
        spawner.update(self, dt)
        self.perf["steps"] += 1
        player_sys.resolve_hits(self, p)
        if any(getattr(c, "gone", False) for c in self.creatures):
            self.creatures[:] = [c for c in self.creatures if not getattr(c, "gone", False)]

    def begin_frame(self) -> None:
        """A new rendered frame: the flow field gets FLOW_NODES_PER_FRAME tiles, shared by all the game
        steps of this frame (timescale > 1 runs several). The match scene calls it every frame."""
        self.flow_budget = balance.FLOW_NODES_PER_FRAME

    def request_flow(self) -> None:
        """Ask for a field from the player's tile and the current map (nothing new if it is already
        finished, running or waiting). The grid catches up with door changes when a job starts."""
        if not self.flow.running():
            self.flow.grid.sync(self.map)
        p = self.player
        if p is not None:
            self.flow.request(self.flow.grid.root_for(p.x, p.y), self.map.revision)
            if self.bob.wall is not None:
                if not self.flow_plain.running():
                    self.flow_plain.grid.sync(self.map)
                self.flow_plain.request(self.flow_plain.grid.root_for(p.x, p.y), self.map.revision)
        self.flyers_alive = sum(1 for c in self.creatures if not c.dead and getattr(c, "flies", False))
        if self.flyers_alive and p is not None:
            if not self.flow_fly.running():
                self.flow_fly.grid.sync(self.map)
            self.flow_fly.request(self.flow_fly.grid.root_for(p.x, p.y), self.map.revision)

    def flow_current(self) -> bool:
        """Is the finished field for the player's tile and this map revision? (wave starts wait for it)"""
        p = self.player
        root = self.flow.grid.root_for(p.x, p.y) if p is not None else None
        return root is not None and self.flow.current(root, self.map.revision)

    def debug_info(self) -> dict:
        return {"seed": self.seed, "difficulty": self.difficulty, "scenario": self.scenario,
                "map revision": self.map.revision, "creatures": len(self.creatures),
                "enemy shots": len(self.projectiles), "webs": len(self.webs), "pickups": len(self.pickups),
                "dots": len(self.dots), "trails": len(self.trails),
                "chest": f"#{self.chest.active} {self.chest.phase} uses {self.chest.uses}",
                "power": f"{'on' if self.power.on else 'off'} · switch #{self.power.switch} · {self.power.phase}",
                "clue": f"{self.clue.clue_id or '-'} · {self.clue.branch or '-'} · "
                        f"{'taken' if self.clue.taken else ', '.join(n.state for n in self.clue.notes.values()) or '-'}",
                "perks": perks.describe(self, self.player) if self.player is not None else "-",
                "side panel": self.panel.debug_info(self.time),
                "unlocked": "".join(sorted(self.unlocked)), "ai": self.ai_on,
                "round": self.rounds.round, "phase": self.rounds.phase, "boss": self.boss.state,
                "coins": round(self.wallet.coins, 3)}
