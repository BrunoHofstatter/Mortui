"""The round director (doc 04 §1-§5). Pure module: no pygame, and no World import either.

It talks to the match through an ENV object (systems/spawner.py makes it from the World; the pytest director
simulation uses a fake one), so the same rules run in the game, in scenarios and in the tests:

    env.field_ready()               a finished flow field for the current map near the player's tile
    env.barricade_dists()           [(barricade id, walking distance)] of the reachable barricades
    env.free_slots(bid), env.need(key)    closet space (doc 04 §3.4)
    env.spawn(entry, bid, hp, dmg, origin) -> creature id | None   (inside that closet, scaled)
    env.statuses()                  {creature id: "closet" | "alive" | "dead"} (a missing id = dead)
    env.alive_count()               normal creatures alive, closets included
    env.draw(pool, weight_fn), env.shuffle(items)    the `spawn` rng stream (sorted by stable id first)
    env.sample(items, k), env.choice(items)          the same stream: shield owners, the Max Ammo carrier
    env.kill_coins()                hit income so far (the round summary)
    env.kill_all()                  `endround`: every creature, closets too, no coins
    env.emit(kind, text, **data)

Round flow:  grace (ROUND_START_DELAY) -> waves -> everything spawned AND nothing alive (closets included)
-> break (ROUND_BREAK_TIME) -> the next round ... round 20 cleared = victory (stand-in boss, plan §2.6).
A wave starts on its timer (wave_interval after the previous one STARTED) or early (everything before it
spawned, nothing held back, alive <= WAVE_EARLY_THRESHOLD: after WAVE_EARLY_DELAY).
Slice 22, BOSS MODE (a round whose boss is built, balance.BOSSES): no timers. Wave n starts when the boss fight
releases it (`boss_release`: phase n started, systems/boss.py); `allowed_rooms` limits the barricades (the arena's,
doc 04 §9); the alive cap counts only normal creatures (`env.cap_count`: the brood and the boss ignore MAX_ALIVE);
when the boss dies, waves of phases that never started are dropped (`boss_dead`). The round still ends only when
everything is dead, the boss and her brood included. Every start and every
release of held-back creatures waits for a current flow field (walking distances, doc 04 §3.1).
Each planned creature is an Entry: planned -> queued (dealt to a barricade) [-> held (over the alive cap) ->
queued again] -> closet -> alive (out) -> dead; `endround` marks the rest skipped.
The director keeps its own clock: it runs with the game clock and stops on `rounds pause`.
"""

from __future__ import annotations

from collections import deque

import balance
from mortui.systems import roundplan as rp

PHASES = ("off", "grace", "waves", "break", "won")
STATUSES = ("planned", "queued", "held", "closet", "alive", "dead", "skipped")


class Entry:
    """One planned creature of the round."""
    __slots__ = ("id", "key", "wave", "status", "barricade", "creature", "since", "why", "shield", "carrier", "pack")

    def __init__(self, eid: int, key: str, wave: int):
        self.id = eid
        self.key = key
        self.wave = wave                     # 0-based
        self.status = "planned"
        self.barricade: int | None = None
        self.creature: int | None = None
        self.since = 0.0                     # director clock of the last status change
        self.why = ""                        # what it waits for ("closet full", "interval")
        self.shield = False                  # gets an Energy Shield when it spawns (doc 04 §6)
        self.carrier = False                 # carries the round's Max Ammo (doc 04 §7)
        self.pack: int | None = None         # bat pack number (doc 04 §3.3): its bats come out BAT_PACK_GAP apart

    @property
    def label(self) -> str:
        marks = ("+shield" if self.shield else "") + ("+ammo" if self.carrier else "")
        return f"w{self.wave + 1}.{self.id} {self.key}" + (f" {marks}" if marks else "")


class Director:
    def __init__(self, difficulty: str):
        self.difficulty = difficulty
        self.phase = "off"
        self.round = 0
        self.rounds_begun = 0                # rounds whose waves started (decides grace vs break for `round n`)
        self.paused = False
        self.clock = 0.0
        self.timer_end = 0.0                 # end of the grace / break
        self.row: dict | None = None         # the round row, copied at round start (F5 -> next round)
        self.tier = 0
        self.hp_mult = self.dmg_mult = 1.0
        self.interval = 0.0                  # wave_interval (stand-in for boss rounds)
        self.spawn_interval = 0.0
        self.waves: list[list[Entry]] = []
        self.entries: list[Entry] = []
        self.next_wave = 0
        self.wave_started: float | None = None
        self.early_at: float | None = None
        self.force_wave = False
        self.waiting = ""                    # why the due wave hasn't started ("flow field")
        self.queues: dict[int, deque] = {}
        self.last_spawn: dict[int, float] = {}
        self.last_pack: dict[int, int | None] = {}    # barricade -> pack of the last creature out of it
        self.packs_made = 0
        self.held: deque = deque()
        self.max_alive_override: int | None = None
        self.last_choice: list[tuple[int, int]] = []    # barricades the last wave / release used (closest first)
        self.last_fallback = False
        self.round_began = 0.0
        self.coins_at_begin = 0.0
        self.history: list[dict] = []        # one summary per finished round
        self._unreachable_logged = False
        self.boss_mode = False               # slice 22: the round's boss is built (its phases start the waves)
        self.boss_due = 0                    # waves released by the boss fight (phase n started -> n)
        self.allowed_rooms: set | None = None    # boss fight: only these rooms' barricades spawn

    # ---- what other code reads -------------------------------------------------------------------
    def cap(self) -> int:
        if self.max_alive_override is not None:
            return self.max_alive_override
        if self.row is not None and self.row.get("max_alive"):
            return int(self.row["max_alive"])
        return balance.MAX_ALIVE

    def queued(self) -> int:
        return sum(len(q) for q in self.queues.values())

    def fully_spawned(self) -> bool:
        """Nothing queued or held back (doc 04 §2: the early start needs it)."""
        return not self.held and not self.queued()

    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in STATUSES}
        for e in self.entries:
            out[e.status] += 1
        return out

    def is_round_complete(self) -> bool:
        """The hook of doc 04 §9: every wave spawned and nothing alive (checked with the env in update)."""
        return self.phase in ("break", "won")

    def time_left(self) -> float:
        return max(0.0, self.timer_end - self.clock)

    def next_wave_in(self) -> tuple[float, str] | None:
        """(seconds, how) until the next wave of this round starts, or None."""
        if self.phase != "waves" or self.next_wave >= len(self.waves):
            return None
        if self.boss_mode:
            return (0.0, f"boss phase {self.next_wave + 1}") if self.boss_due > self.next_wave else None
        if self.waiting:
            return 0.0, f"waiting for the {self.waiting}"
        t = self.wave_started + self.interval - self.clock
        if self.early_at is not None and self.early_at - self.clock < t:
            return max(0.0, self.early_at - self.clock), "early"
        return max(0.0, t), "timer"

    # ---- plain functions (commands, scenarios, normal play) --------------------------------------
    def start_round(self, env, n: int, delay: float | None = None, phase: str | None = None) -> None:
        """Round n through the real round start: tier, wave plan, shield owners, Max Ammo carrier, then the
        grace (first round of the match) or the break timer. Queued / held creatures of the old round are
        dropped; creatures already out stay (a new round waits for them)."""
        if n not in balance.ROUNDS:
            raise ValueError(f"no round {n} (rounds {min(balance.ROUNDS)}-{max(balance.ROUNDS)})")
        dropped = [e for e in self.entries if e.status in ("planned", "queued", "held")]
        for e in dropped:
            self._set(env, e, "skipped", "a new round started")
        self.queues.clear()
        self.held.clear()
        if phase is None:
            phase = "grace" if self.rounds_begun == 0 else "break"
        if delay is None:
            delay = balance.ROUND_START_DELAY if phase == "grace" else balance.ROUND_BREAK_TIME
        row = balance.ROUNDS[n]
        self.row = row
        self.round = n
        self.tier = row["tier"]
        self.hp_mult, self.dmg_mult = rp.tier_mults(balance.SCALING_TIERS, self.tier, self.difficulty)
        self.interval = rp.wave_interval(row, balance.STANDIN_BOSS_WAVE_INTERVAL)
        self.spawn_interval = float(row["spawn_interval"])
        plan = rp.round_waves(row, self.difficulty)
        self.entries, self.waves = [], []
        for w, table in enumerate(plan):
            wave = []
            for key, count in table.items():
                for _ in range(count):
                    e = Entry(len(self.entries) + 1, key, w)
                    e.since = self.clock
                    self.entries.append(e)
                    wave.append(e)
            self.waves.append(wave)
        owners = rp.pick_shields(self.entries, row["shield_count"][self.difficulty], balance.SHIELD_NEVER, env.sample)
        for e in owners:
            e.shield = True
        carrier = rp.pick_carrier(self.waves, balance.MAX_AMMO_NEVER, env.choice) if row["max_ammo"] else None
        if carrier is not None:
            carrier.carrier = True
        self.next_wave = 0
        self.wave_started = None
        self.early_at = None
        self.force_wave = False
        self.waiting = ""
        self.last_spawn.clear()
        self.last_choice = []
        self.boss_mode = bool(row.get("boss")) and row["boss"] in balance.BOSSES
        self.boss_due = 0
        self.allowed_rooms = None
        self.phase = phase
        self.timer_end = self.clock + delay
        env.emit("round", f"round {n} ({self.difficulty}, tier {self.tier}: hp x{self.hp_mult:g}, dmg x{self.dmg_mult:g}): "
                          f"{len(self.entries)} creatures in {len(self.waves)} waves "
                          f"({' | '.join(rp.describe_wave(t) for t in plan)}), every {self.interval:g} s, "
                          f"cap {self.cap()}; {phase} {delay:g} s" + (f", {len(dropped)} unspawned dropped" if dropped else ""),
                 what="round_start", round=n)
        notes = []
        self.last_pack.clear()
        if row.get("boss") and not self.boss_mode:
            notes.append(f"stand-in boss: {row['boss']} isn't built, its round plays {len(self.waves)} normal waves "
                         f"every {self.interval:g} s" + (" and clearing it wins" if row["boss"] == rp.BLOB else ""))
        if owners:
            env.emit("round", f"round {n}: {len(owners)} Energy Shield(s) on " + ", ".join(e.label for e in owners),
                     what="shields", round=n, entries=[e.id for e in owners])
        if carrier is not None:
            env.emit("round", f"round {n}: Max Ammo carried by {carrier.label}", what="carrier", round=n,
                     entry=carrier.id)
        elif row["max_ammo"]:
            env.emit("error", f"round {n}: max_ammo but no creature can carry it (load check missed it)")
        for note in notes:
            env.emit("round", f"round {n}: {note}", what="later", round=n)

    def start_game(self, env) -> None:
        """Normal play: Round 1 after the match-start grace."""
        self.start_round(env, 1, balance.ROUND_START_DELAY, "grace")

    def skip_break(self) -> bool:
        if self.phase not in ("grace", "break"):
            return False
        self.timer_end = self.clock
        return True

    def request_next_wave(self) -> bool:
        """`nextwave`: the next wave now (still waits for a current field). In the grace / break: skip it."""
        if self.phase in ("grace", "break"):
            return self.skip_break()
        if self.phase != "waves" or self.next_wave >= len(self.waves):
            return False
        self.force_wave = True
        return True

    def end_round(self, env) -> int:
        """`endround`: every creature dies (no coins), the queues empty, the round ends normally."""
        if self.phase != "waves":
            return -1
        for e in self.entries:
            if e.status in ("planned", "queued", "held"):
                self._set(env, e, "skipped", "endround")
        self.queues.clear()
        self.held.clear()
        self.next_wave = len(self.waves)
        killed = env.kill_all()
        self._sync(env)
        return killed

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    # ---- boss mode (slice 22, systems/boss.py) ---------------------------------------------------
    def boss_release(self, env, n: int, skip_before: bool = False) -> None:
        """The boss's phase n started: wave n may start now (it still waits for a current field). skip_before
        (`boss phase <n>`): waves before n that haven't started are dropped."""
        if skip_before:
            for i in range(self.next_wave, min(n - 1, len(self.waves))):
                for e in self.waves[i]:
                    if e.status == "planned":
                        self._set(env, e, "skipped", f"boss phase {i + 1} skipped")
            self.next_wave = max(self.next_wave, min(n - 1, len(self.waves)))
        self.boss_due = max(self.boss_due, n)

    def boss_dead(self, env) -> int:
        """The boss died: the waves of phases that never started are dropped. Returns how many creatures."""
        n = 0
        for i in range(self.next_wave, len(self.waves)):
            for e in self.waves[i]:
                if e.status == "planned":
                    self._set(env, e, "skipped", "the boss died before this phase")
                    n += 1
        self.next_wave = max(self.next_wave, len(self.waves))
        return n

    # ---- per step --------------------------------------------------------------------------------
    def update(self, env, dt: float) -> None:
        if self.paused or self.phase in ("off", "won"):
            return
        self.clock += dt
        self._sync(env)
        if self.phase in ("grace", "break"):
            if self.clock < self.timer_end - balance.TIME_EPSILON:
                return
            self._begin(env)
        self._wave_start(env)
        self._release(env)
        self._spawn_queues(env)
        self._check_end(env)

    def _begin(self, env) -> None:
        self.phase = "waves"
        self.rounds_begun += 1
        self.round_began = self.clock
        self.coins_at_begin = env.kill_coins()
        env.emit("round", f"round {self.round} begins", what="round_begin", round=self.round)

    def _wave_start(self, env) -> None:
        i = self.next_wave
        if i >= len(self.waves):
            return
        why = ""
        if self.boss_mode:
            if self.boss_due <= i:
                return                       # its boss phase hasn't started
            why = f"boss phase {i + 1}"
        elif self.force_wave:
            why = "nextwave"
        elif i == 0:
            why = "round start"
        elif self.clock >= self.wave_started + self.interval - balance.TIME_EPSILON:
            why = "timer"
        else:
            if self.early_at is None and self.fully_spawned():
                alive = env.alive_count()
                if alive <= balance.WAVE_EARLY_THRESHOLD:
                    self.early_at = self.clock + balance.WAVE_EARLY_DELAY
                    env.emit("round", f"wave {i + 1} starts early in {balance.WAVE_EARLY_DELAY:g} s "
                                      f"(all spawned, {alive} alive)", what="early", round=self.round, wave=i + 1)
            if self.early_at is not None and self.clock >= self.early_at - balance.TIME_EPSILON:
                why = "early"
        if not why:
            return
        if not env.field_ready():
            self.waiting = "flow field"
            return
        self.waiting = ""
        self.next_wave = i + 1
        self.wave_started = self.clock
        self.early_at = None
        self.force_wave = False
        wave = self.waves[i]
        env.emit("round", f"wave {i + 1}/{len(self.waves)} of round {self.round} starts ({why}): "
                          f"{rp.describe_wave(_table(wave))}", what="wave", round=self.round, wave=i + 1, why=why)
        self._place(env, wave, f"wave {i + 1}")

    def _place(self, env, entries: list[Entry], what: str) -> None:
        """Pick the barricades (doc 04 §3.1-§3.2) and deal the creatures into their queues (§3.3)."""
        if not entries:
            return
        dists = env.barricade_dists()
        if self.allowed_rooms:
            room_of = getattr(env, "barricade_room", None)
            if room_of is not None:
                dists = [d for d in dists if room_of(d[0]) in self.allowed_rooms]
        cands, fallback = rp.eligible(dists, balance.SPAWN_PATH_RADIUS, balance.SPAWN_FALLBACK_COUNT)
        if not cands:
            for e in entries:
                self._hold(env, e, "no reachable barricade")
            if not self._unreachable_logged:
                env.emit("round", f"{what}: no barricade can be reached from here: {len(entries)} creature(s) held "
                                  f"back until one can", what="unreachable", round=self.round)
                self._unreachable_logged = True
            return
        self._unreachable_logged = False
        packs, others = rp.make_packs(entries, balance.BAT_KEYS, balance.BAT_PACK_SIZE)
        units = len(packs) + len(others)             # a bat pack counts as one (it comes out of one hole)
        chosen = rp.select(cands, units, balance.SPAWN_CORE_COUNT, balance.SPAWN_MAX_BARRICADES,
                           balance.SPAWN_PATH_RADIUS, balance.SPAWN_CLOSE_BONUS, env.draw)
        self.last_choice = chosen
        self.last_fallback = fallback
        per: dict[int, int] = {}
        pack_text = []
        for pack, (bid, _dist) in rp.deal_packs(packs, chosen):
            self.packs_made += 1
            q = self.queues.setdefault(bid, deque())
            behind = sum(1 for x in q if x.pack is not None)
            for e in pack:
                e.pack = self.packs_made
                e.barricade = bid
                q.append(e)
                self._set(env, e, "queued", f"at #{bid}, bat pack {self.packs_made}")
            per[bid] = per.get(bid, 0) + len(pack)
            pack_text.append(f"pack {self.packs_made} ({len(pack)}) -> #{bid}" + (" (queued behind a pack)" if behind else ""))
        dealt = rp.deal(env.shuffle(others), chosen) if others else []
        for e, (bid, _dist) in dealt:
            self.queues.setdefault(bid, deque()).append(e)
            e.barricade = bid
            self._set(env, e, "queued", f"at #{bid}")
            per[bid] = per.get(bid, 0) + 1
        dist = dict(chosen)
        spread = ", ".join(f"#{bid} x{per[bid]} ({dist[bid]} tiles)" for bid, _ in chosen if per.get(bid))
        env.emit("round", f"{what}: {len(entries)} -> {spread}" + (" (fallback: nothing within "
                                                                  f"{balance.SPAWN_PATH_RADIUS} tiles)" if fallback else "")
                 + (f"; bat packs: {', '.join(pack_text)}" if pack_text else ""),
                 what="deal", round=self.round, barricades=[b for b, _ in chosen], packs=len(packs))

    def _hold(self, env, e: Entry, why: str) -> None:
        e.barricade = None
        e.pack = None                        # dealt again on release: bats are packed again then
        self.held.append(e)
        self._set(env, e, "held", why)

    def _release(self, env) -> None:
        """Held-back creatures are dealt again (from the barricades near the player NOW) when the cap has room."""
        if not self.held:
            return
        room = self.cap() - _cap_count(env) - self.queued()
        if room <= 0 or not env.field_ready():
            return
        batch = [self.held.popleft() for _ in range(min(room, len(self.held)))]
        self._place(env, batch, f"release of {len(batch)} held back")

    def _spawn_queues(self, env) -> None:
        if not self.queues:
            return
        cap = self.cap()
        alive = _cap_count(env)
        for bid in sorted(self.queues):
            q = self.queues[bid]
            while q:
                e = q[0]
                last = self.last_spawn.get(bid)
                same_pack = e.pack is not None and self.last_pack.get(bid) == e.pack
                gap = balance.BAT_PACK_GAP if same_pack else self.spawn_interval
                if last is not None and self.clock < last + gap - balance.TIME_EPSILON:
                    e.why = "pack gap" if same_pack else "spawn interval"
                    break
                if alive >= cap:
                    q.popleft()
                    self._hold(env, e, f"alive cap {cap}")
                    continue
                if env.free_slots(bid) < env.need(e.key):
                    e.why = "closet full"
                    break
                origin = f"round {self.round} wave {e.wave + 1} ({e.label})"
                cid = env.spawn(e, bid, self.hp_mult, self.dmg_mult, origin)
                if cid is None:
                    e.why = "no spot"
                    break
                q.popleft()
                e.creature = cid
                e.why = ""
                self.last_spawn[bid] = self.clock
                self.last_pack[bid] = e.pack
                alive += 1
                self._set(env, e, "closet", f"#{bid} as creature #{cid}")
        for bid in [b for b, q in self.queues.items() if not q]:
            del self.queues[bid]

    def _sync(self, env) -> None:
        """closet -> alive (out) -> dead, read from the creatures."""
        live = [e for e in self.entries if e.status in ("closet", "alive")]
        if not live:
            return
        st = env.statuses()
        for e in live:
            now = st.get(e.creature, "dead")
            if now != e.status:
                self._set(env, e, now, "")

    def _check_end(self, env) -> None:
        if self.phase != "waves" or self.next_wave < len(self.waves) or not self.fully_spawned():
            return
        if env.alive_count() > 0:
            return
        took = self.clock - self.round_began
        coins = env.kill_coins() - self.coins_at_begin
        c = self.counts()
        summary = {"round": self.round, "difficulty": self.difficulty, "time": took, "killed": c["dead"],
                   "skipped": c["skipped"], "kill_coins": coins}
        self.history.append(summary)
        env.emit("round", f"round {self.round} cleared in {took:.1f} s: {c['dead']} dead"
                          + (f", {c['skipped']} skipped" if c["skipped"] else "") + f", kill coins {coins:g}",
                 what="round_end", round=self.round, kill_coins=coins, time=took)
        last = max(balance.ROUNDS)
        if self.round >= last:
            self.phase = "won"
            boss = (self.row or {}).get("boss")
            env.emit("round", f"victory: round {self.round} cleared" + (" (stand-in boss)" if boss else ""),
                     what="victory", round=self.round)
            return
        self.start_round(env, self.round + 1, balance.ROUND_BREAK_TIME, "break")

    def _set(self, env, e: Entry, status: str, note: str) -> None:
        e.status = status
        e.since = self.clock
        if status != "queued":
            e.why = ""
        text = {"queued": "queued", "held": "held back", "closet": "in closet", "alive": "out (alive)",
                "dead": "dead", "skipped": "skipped"}.get(status, status)
        env.emit("plan", f"round {self.round} {e.label}: {text}" + (f" ({note})" if note else ""),
                 entry=e.id, status=status, creature=e.creature, barricade=e.barricade)

    # ---- inspection ------------------------------------------------------------------------------
    def debug_info(self) -> dict:
        info = {"round": f"{self.round or '-'} · {self.difficulty} · tier {self.tier or '-'}"
                         f" (hp x{self.hp_mult:g}, dmg x{self.dmg_mult:g})"}
        phase = self.phase
        if phase in ("grace", "break"):
            phase += f" {self.time_left():.1f} s -> round {self.round}"
        elif phase == "waves":
            phase += f" · wave {self.next_wave}/{len(self.waves)}"
            nxt = self.next_wave_in()
            if nxt is not None:
                phase += f" · next in {nxt[0]:.1f} s ({nxt[1]})"
        if self.paused:
            phase += " · PAUSED"
        info["phase"] = phase
        c = self.counts()
        info["creatures"] = " · ".join(f"{s} {c[s]}" for s in STATUSES if c[s] or s in ("planned", "dead")) + \
            f" / {len(self.entries)}"
        info["cap"] = f"{self.cap()}" + (" (maxalive)" if self.max_alive_override is not None else "")
        if self.boss_mode:
            info["boss"] = (f"{(self.row or {}).get('boss')}: waves released {self.boss_due}/{len(self.waves)}"
                            + (f" · only {', '.join(sorted(self.allowed_rooms))}" if self.allowed_rooms else ""))
        return info


def _cap_count(env) -> int:
    """Creatures the alive cap counts: the boss and her brood don't (doc 04 §9.1)."""
    fn = getattr(env, "cap_count", None)
    return fn() if fn is not None else env.alive_count()


def _table(entries: list[Entry]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in entries:
        out[e.key] = out.get(e.key, 0) + 1
    return out


# ---- text for `plan`, the round panel and the round report ---------------------------------------
def plan_lines(n: int, difficulty: str) -> list[str]:
    """Round n expanded (doc 13 §13.3 `plan`): tier, intervals, every wave by type, kill coins."""
    rd = balance.ROUNDS[n]
    hp, dmg = rp.tier_mults(balance.SCALING_TIERS, rd["tier"], difficulty)
    waves = rp.round_waves(rd, difficulty)
    interval = rp.wave_interval(rd, balance.STANDIN_BOSS_WAVE_INTERVAL)
    coins = rp.kill_coins(rd, difficulty, balance.ENEMIES, balance.SCALING_TIERS, balance.COINS_PER_HP,
                          balance.CARRIER_BABIES)
    cap = rd.get("max_alive") or balance.MAX_ALIVE
    extras = []
    if rd["shield_count"][difficulty]:
        extras.append(f"shields {rd['shield_count'][difficulty]}")
    if rd["max_ammo"]:
        extras.append("Max Ammo")
    head = (f"round {n} {difficulty} · tier {rd['tier']} (hp x{hp:g}, dmg x{dmg:g}) · {rp.total(waves)} creatures · "
            f"{len(waves)} waves every {interval:g} s" + (" (stand-in)" if rd["wave_interval"] is None else "")
            + f" · spawn {rd['spawn_interval']:g} s · cap {cap}" + (" · " + ", ".join(extras) if extras else "")
            + f" · kill coins {coins['total']:g}")
    lines = [head]
    for i, w in enumerate(waves):
        lines.append(f"  w{i + 1} ({sum(w.values())}): {rp.describe_wave(w)}")
    if rd.get("boss") in balance.BOSSES:
        b = balance.BOSSES[rd["boss"]]
        bw = (rd.get("boss_waves") or {}).get(difficulty) or []
        lines.append(f"  boss {rd['boss']}: {b['hp'][difficulty]:g} HP, phases at "
                     + " / ".join(f"{f * 100:g}%" for f in b["phases"]) + "; each phase starts its wave above + brood "
                     + " | ".join(rp.describe_wave(t) for t in bw))
    elif rd.get("boss"):
        lines.append(f"  boss {rd['boss']}: stand-in (not built); boss_waves / boss HP not played yet")
    return lines


def live_lines(d: Director, limit: int) -> list[str]:
    """The current round's creatures with their status (not-dead first, then the latest dead)."""
    if not d.entries:
        return []
    order = sorted(d.entries, key=lambda e: (e.status in ("dead", "skipped"), -e.since if e.status in ("dead", "skipped")
                                             else e.id))
    out = []
    for e in order[:limit]:
        where = f" #{e.barricade}" if e.barricade is not None and e.status in ("queued", "closet") else ""
        cid = f" = creature #{e.creature}" if e.creature is not None else ""
        why = f" ({e.why})" if e.why and e.status == "queued" else ""
        out.append(f"{e.label}: {e.status}{where}{cid}{why} {d.clock - e.since:.1f} s")
    if len(d.entries) > limit:
        out.append(f"... {len(d.entries) - limit} more ('plan' lists them all)")
    return out
