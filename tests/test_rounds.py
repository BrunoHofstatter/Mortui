"""Slice 7: rounds (doc 04 §1-§5, §8). Wave split, selection, dealing, the load checks, HP rounding per tier,
the round report's kill coins, and the round director on a FAKE world (pure: no pygame, no map) through all
20 rounds on Easy and Hard to the round-20 win."""

import copy

import pytest

import balance
from mortui.core.rng import Streams
from mortui.systems import roundplan as rp
from mortui.systems import rounds

STEP = 1 / 60


# ==================================================================================================
# Wave split (doc 04 §2)
# ==================================================================================================
def test_wave_sizes():
    assert rp.wave_sizes(10, 3) == [3, 3, 4]
    assert rp.wave_sizes(11, 3) == [3, 4, 4]
    assert rp.wave_sizes(9, 3) == [3, 3, 3]
    assert rp.wave_sizes(2, 4) == [0, 0, 1, 1]


def test_split_examples():
    assert rp.split_counts({"zombie": 10}, 3) == [{"zombie": 3}, {"zombie": 3}, {"zombie": 4}]
    assert rp.split_counts({"zombie": 11}, 3) == [{"zombie": 3}, {"zombie": 4}, {"zombie": 4}]


def test_single_tank_lands_in_the_middle_wave():
    waves = rp.split_counts({"zombie": 8, "tank": 1}, 3)
    assert [w.get("tank", 0) for w in waves] == [0, 1, 0]
    assert [sum(w.values()) for w in waves] == [3, 3, 3]


def test_two_tanks_are_spread_apart():
    waves = rp.split_counts({"tank": 2, "zombie": 8}, 5)
    assert [w.get("tank", 0) for w in waves] == [0, 1, 0, 1, 0]       # waves 2 and 4 of 5


def test_split_keeps_totals_and_sizes_for_every_round():
    for n, rd in balance.ROUNDS.items():
        if rd.get("custom_waves") is not None:
            continue
        for d in ("easy", "hard"):
            counts = rd["counts"][d]
            waves = rp.round_waves(rd, d)
            for key, c in counts.items():
                assert sum(w.get(key, 0) for w in waves) == c, (n, d, key)
            assert [sum(w.values()) for w in waves] == rp.wave_sizes(sum(counts.values()), len(waves)), (n, d)


def test_custom_waves_are_played_as_written():
    rd = balance.ROUNDS[20]
    assert rp.round_waves(rd, "easy") == rd["custom_waves"]["easy"]
    assert len(rp.round_waves(rd, "hard")) == 4


# ==================================================================================================
# Selection and dealing (doc 04 §3.2-§3.3)
# ==================================================================================================
def _draw(seed=3):
    s = Streams(seed)
    return lambda pool, weight: s.weighted("spawn", "extra", pool, weight, key=lambda c: c[0])


def test_eligible_sorts_by_distance_then_id_and_falls_back():
    cands, fb = rp.eligible([(16, 30), (15, 7), (18, 7), (40, 90)], 60, 3)
    assert cands == [(15, 7), (18, 7), (16, 30)] and not fb
    cands, fb = rp.eligible([(40, 90), (41, 70), (42, 80), (43, 75)], 60, 3)
    assert cands == [(41, 70), (43, 75), (42, 80)] and fb
    assert rp.eligible([], 60, 3) == ([], False)


def test_selection_core_then_weighted_extras():
    cands = [(1, 5), (2, 6), (3, 7), (4, 20), (5, 30), (6, 40), (7, 50), (8, 59)]
    chosen = rp.select(cands, 10, 3, 6, 60, 0.5, _draw())
    assert len(chosen) == 6
    assert [b for b, _ in chosen[:3]] == [1, 2, 3]              # the 3 closest always
    assert chosen == sorted(chosen, key=lambda c: (c[1], c[0]))  # closest first
    assert rp.select(cands, 10, 3, 6, 60, 0.5, _draw()) == chosen    # same stream, same picks


def test_never_more_barricades_than_creatures():
    cands = [(1, 5), (2, 6), (3, 7), (4, 20)]
    assert rp.select(cands, 2, 3, 6, 60, 0.5, _draw()) == [(1, 5), (2, 6)]
    assert rp.select(cands, 1, 3, 6, 60, 0.5, _draw()) == [(1, 5)]


def test_extra_weights_lean_toward_closer():
    assert rp.extra_weight(0, 60, 0.5) == pytest.approx(1.5)
    assert rp.extra_weight(60, 60, 0.5) == pytest.approx(1.0)
    picks = {4: 0, 8: 0}
    s = Streams(11)
    for _ in range(4000):
        b = s.weighted("spawn", "x", [(4, 0), (8, 60)], lambda c: rp.extra_weight(c[1], 60, 0.5), key=lambda c: c[0])
        picks[b[0]] += 1
    assert 1.3 < picks[4] / picks[8] < 1.7


def test_dealing():
    chosen = [(15, 7), (16, 24), (18, 54)]
    assert [b[0] for _, b in rp.deal(["a", "b", "c"], chosen)] == [15, 16, 18]
    four = [b[0] for _, b in rp.deal(["a", "b", "c", "d"], chosen)]
    assert four.count(15) == 2 and four.count(16) == 1 and four.count(18) == 1


# ==================================================================================================
# Scaling and the round report (doc 04 §4, doc 11 §2)
# ==================================================================================================
def test_hp_rounding_per_tier():
    assert rp.scaled_hp(100, 1.34) == 134
    assert rp.scaled_hp(65, 1.34) == 87               # 87.1
    assert rp.scaled_hp(25, 1.34) == 34               # 33.500000000000004
    assert rp.scaled_hp(45, 1.67) == 75               # 75.15
    assert rp.scaled_hp(65, 2.5) == 162               # 162.5: Python's round (doc 04 §4), as doc 11 used it
    assert rp.scaled_hp(45, 2.5) == 112
    assert rp.scaled_hp(100, 1.2) == 120
    hp, dmg = rp.tier_mults(balance.SCALING_TIERS, 4, "hard")
    assert (hp, dmg) == (2.5, 1.8)


def test_kill_coins_match_doc_11_outside_boss_rounds():
    for n, rd in balance.ROUNDS.items():
        for i, d in enumerate(("easy", "hard")):
            got = rp.kill_coins(rd, d, balance.ENEMIES, balance.SCALING_TIERS, balance.COINS_PER_HP,
                                balance.CARRIER_BABIES)["total"]
            want = balance.EXPECTED_KILL_COINS[n][i]
            if rd.get("boss"):
                assert got < want, (n, d)              # the boss share comes with the boss
            else:
                assert abs(got - want) <= balance.EXPECTED_KILL_COINS_SLACK, (n, d, got, want)


# ==================================================================================================
# Load checks (doc 04 §8)
# ==================================================================================================
def _ns(**rounds_changes):
    ns = {k: getattr(balance, k) for k in dir(balance) if not k.startswith("_")}
    ns["ROUNDS"] = copy.deepcopy(balance.ROUNDS)
    for n, change in rounds_changes.items():
        change(ns["ROUNDS"])
    return ns


def test_every_round_passes_the_load_checks():
    assert rp.check_rounds(_ns()) == []


@pytest.mark.parametrize("change, words", [
    (lambda r: r.pop(7), "rounds 1-20"),
    (lambda r: r[2].update(custom_waves={"easy": [{"zombie": 1}], "hard": [{"zombie": 1}]}), "exactly one"),
    (lambda r: r[2].pop("waves"), "needs waves"),
    (lambda r: r[2]["counts"]["easy"].update(zombi=3), "unknown creature"),
    (lambda r: r[3]["shield_count"].update(easy=99), "shield_count"),
    (lambda r: r[3]["counts"].update(easy={"bat": 3}, hard={"bat": 3}), "carry it"),
    (lambda r: r[10].pop("boss_waves"), "boss_waves"),
    (lambda r: r[20].update(wave_interval=5.0), "wave_interval = None"),
    (lambda r: r[4].update(wave_interval=None), "only on boss rounds"),
    (lambda r: r[5].update(tier=7), "tier"),
    (lambda r: r[20].update(waves=4), "custom_waves can't have a waves"),
])
def test_load_checks_catch_mistakes(change, words):
    errors = rp.check_rounds(_ns(x=change))
    assert errors and any(words in e for e in errors), errors


def test_max_ammo_carrier_must_come_in_wave_2_or_later():
    def change(r):
        del r[3]["counts"], r[3]["waves"]
        r[3]["custom_waves"] = {d: [{"zombie": 1}, {"bat": 5}] for d in ("easy", "hard")}
        r[3]["shield_count"] = {"easy": 0, "hard": 0}
    errors = rp.check_rounds(_ns(x=change))           # the only zombie is in wave 1, bats can't carry it
    assert any("carry it" in e for e in errors), errors

    def ok(r):
        del r[3]["counts"], r[3]["waves"]
        r[3]["custom_waves"] = {d: [{"bat": 5}, {"zombie": 1}] for d in ("easy", "hard")}
        r[3]["shield_count"] = {"easy": 0, "hard": 0}
    assert rp.check_rounds(_ns(x=ok)) == []


# ==================================================================================================
# The director on a fake world
# ==================================================================================================
class FakeEnv:
    """Barricades with fixed walking distances and closets; each creature comes out `out_after` s after it
    spawns and dies `life` s after that (the "fake world that kills each spawned creature")."""

    def __init__(self, bars=None, out_after=1.0, life=1.0, seed=5, cap_check=None):
        self.bars = bars or {15: (7, 3), 16: (24, 3), 18: (54, 2)}       # id -> (dist, slots)
        self.out_after, self.life = out_after, life
        self.t = 0.0
        self.c = {}                                     # id -> dict
        self.next = 0
        self.coins = 0.0
        self.ready = True
        self.rng = Streams(seed)
        self.log = []
        self.spawned_at = {}                            # bid -> [times]
        self.max_alive_seen = 0
        self.cap_check = cap_check

    def advance(self, dt):
        self.t += dt
        for c in self.c.values():
            if c["status"] == "closet" and self.t >= c["born"] + self.out_after:
                c["status"] = "alive"
            elif c["status"] == "alive" and self.t >= c["born"] + self.out_after + self.life:
                c["status"] = "dead"
                self.coins += c["hp"] * balance.COINS_PER_HP * balance.ENEMIES[c["key"]]["coin_mult"]

    def field_ready(self):
        return self.ready

    def barricade_dists(self):
        return [(b, d) for b, (d, _s) in self.bars.items()]

    def free_slots(self, bid):
        used = sum(rp_need(c["key"]) for c in self.c.values() if c["bid"] == bid and c["status"] == "closet")
        return self.bars[bid][1] - used

    def need(self, key):
        return rp_need(key)

    def spawn(self, entry, bid, hp, dmg, origin):
        assert self.free_slots(bid) >= self.need(entry.key)
        self.next += 1
        self.c[self.next] = {"key": entry.key, "bid": bid, "status": "closet", "born": self.t,
                             "hp": rp.scaled_hp(balance.ENEMIES[entry.key]["hp"], hp),
                             "shield": entry.shield, "carrier": entry.carrier, "wave": entry.wave}
        self.spawned_at.setdefault(bid, []).append(self.t)
        self.max_alive_seen = max(self.max_alive_seen, self.alive_count())
        return self.next

    def statuses(self):
        return {i: c["status"] for i, c in self.c.items()}

    def alive_count(self):
        return sum(1 for c in self.c.values() if c["status"] != "dead")

    def draw(self, pool, weight):
        return self.rng.weighted("spawn", "extra barricade", pool, weight, key=lambda c: c[0])

    def shuffle(self, items):
        return self.rng.shuffle("spawn", "wave creatures", items, key=lambda e: e.id)

    def sample(self, items, k):
        return self.rng.sample("spawn", "shield owners", items, k, key=lambda e: e.id)

    def choice(self, items):
        return self.rng.choice("spawn", "max ammo carrier", items, key=lambda e: e.id)

    def kill_coins(self):
        return self.coins

    def kill_all(self):
        n = 0
        for c in self.c.values():
            if c["status"] != "dead":
                c["status"] = "dead"
                n += 1
        return n

    def emit(self, kind, text, **data):
        self.log.append((self.t, kind, text, data))

    def whats(self, what):
        return [e for e in self.log if e[3].get("what") == what]


def rp_need(key):
    return int(balance.ENEMIES[key]["barricade_tiles"])


def run(d, env, seconds, until=None):
    for _ in range(int(seconds / STEP)):
        env.advance(STEP)
        d.update(env, STEP)
        if until is not None and until():
            return True
    return False


@pytest.mark.parametrize("difficulty", ["easy", "hard"])
def test_director_simulation_all_20_rounds_to_the_win(difficulty):
    env = FakeEnv(bars={1: (5, 2), 2: (8, 3), 3: (12, 4), 4: (20, 3), 5: (35, 2), 6: (50, 4), 7: (70, 3)})
    d = rounds.Director(difficulty)
    d.start_game(env)
    assert d.phase == "grace" and d.round == 1
    phases = []
    for _ in range(int(4000 / STEP)):
        env.advance(STEP)
        before = (d.phase, d.round)
        if (d.boss_mode and d.phase == "waves" and d.boss_due == d.next_wave < len(d.waves)
                and d.fully_spawned()):
            d.boss_release(env, d.boss_due + 1)          # slice 22: a fake boss fight starts its next phase
        d.update(env, STEP)
        if (d.phase, d.round) != before:
            phases.append((d.phase, d.round))
        assert env.alive_count() <= d.cap()
        if d.phase == "won":
            break
    assert d.phase == "won", phases[-5:]
    # every round: waves -> break (next round) ... round 20 -> won
    expect = []
    for n in range(1, 21):
        expect.append(("waves", n))
        expect.append(("break", n + 1) if n < 20 else ("won", 20))
    assert phases == expect
    assert [h["round"] for h in d.history] == list(range(1, 21))
    for h in d.history:
        rd = balance.ROUNDS[h["round"]]
        planned = rp.total(rp.round_waves(rd, difficulty))
        assert h["killed"] == planned and h["skipped"] == 0
        want = rp.kill_coins(rd, difficulty, balance.ENEMIES, balance.SCALING_TIERS, balance.COINS_PER_HP, 0)
        assert h["kill_coins"] == pytest.approx(want["waves"])
    assert env.whats("victory")
    # wave starts: every wave of every round, in order
    starts = [(e[3]["round"], e[3]["wave"]) for e in env.whats("wave")]
    want_starts = [(n, w + 1) for n in range(1, 21) for w in range(len(rp.round_waves(balance.ROUNDS[n], difficulty)))]
    assert starts == want_starts


def test_round_1_easy_deals_one_per_barricade_and_closest_first():
    env = FakeEnv(out_after=100, life=100)
    d = rounds.Director("easy")
    d.start_game(env)
    run(d, env, balance.ROUND_START_DELAY + 0.05)
    deal = env.whats("deal")[0]
    assert deal[3]["barricades"] == [15, 16, 18]
    assert sorted(len(v) for v in env.spawned_at.values()) == [1, 1, 1]
    assert [e.status for e in d.waves[0]] == ["closet"] * 3


def test_hard_round_1_closest_gets_two_after_the_interval():
    env = FakeEnv(bars={15: (7, 4), 16: (24, 3), 18: (54, 2)}, out_after=100, life=100)   # #15 holds 2 Zombies
    d = rounds.Director("hard")
    d.start_game(env)
    run(d, env, balance.ROUND_START_DELAY + 0.05)
    assert len(env.spawned_at[15]) == 1                            # one at a time per barricade ...
    run(d, env, balance.ROUNDS[1]["spawn_interval"])
    assert len(env.spawned_at[15]) == 2                            # ... spawn_interval apart
    assert env.spawned_at[15][1] - env.spawned_at[15][0] == pytest.approx(balance.ROUNDS[1]["spawn_interval"], abs=STEP)


def test_next_wave_on_the_timer_and_early():
    env = FakeEnv(out_after=100, life=100)              # nothing dies: only the timer
    d = rounds.Director("easy")
    d.start_game(env)
    run(d, env, balance.ROUND_START_DELAY + 0.05)
    start = env.whats("wave")[0][0]
    run(d, env, balance.ROUNDS[1]["wave_interval"])
    assert len(env.whats("wave")) == 2
    assert env.whats("wave")[1][0] - start == pytest.approx(balance.ROUNDS[1]["wave_interval"], abs=2 * STEP)
    env2 = FakeEnv(out_after=0.5, life=0.5)            # everything dies fast: the early start
    d2 = rounds.Director("easy")
    d2.start_game(env2)
    run(d2, env2, balance.ROUND_START_DELAY + 4.0)
    early = env2.whats("early")
    assert early and env2.whats("wave")[1][3]["why"] == "early"
    assert env2.whats("wave")[1][0] - early[0][0] == pytest.approx(balance.WAVE_EARLY_DELAY, abs=2 * STEP)


def test_wave_start_waits_for_a_current_field():
    env = FakeEnv()
    env.ready = False
    d = rounds.Director("easy")
    d.start_game(env)
    run(d, env, balance.ROUND_START_DELAY + 1)
    assert not env.whats("wave") and d.waiting == "flow field"
    env.ready = True
    run(d, env, STEP * 2)
    assert env.whats("wave")


def test_closet_space_holds_the_queue():
    env = FakeEnv(bars={15: (7, 2)}, out_after=5.0, life=100)      # one 2-slot closet: one Zombie at a time
    d = rounds.Director("easy")
    d.start_game(env)
    run(d, env, balance.ROUND_START_DELAY + 2.0)
    assert len(env.spawned_at[15]) == 1
    assert d.waves[0][0].status in ("queued", "closet")
    assert any(e.why == "closet full" for e in d.entries if e.status == "queued")
    run(d, env, 4.0)                                    # the first one is out: the next one gets in
    assert len(env.spawned_at[15]) == 2


def test_alive_cap_holds_back_and_redeals_from_the_new_barricades():
    env = FakeEnv(out_after=0.2, life=1000)
    d = rounds.Director("easy")
    d.max_alive_override = 4
    d.start_round(env, 2, 0.0, "grace")                 # 12 zombies, 3 waves of 4
    run(d, env, 0.1)
    run(d, env, 30.0)                                   # waves 2-3 come on the timer, all over the cap
    assert env.alive_count() == 4
    assert d.counts()["held"] == 8
    assert not d.is_round_complete()
    env.bars = {30: (3, 3), 31: (9, 3)}                 # the player moved: new barricades nearby
    for c in list(env.c.values())[:2]:
        c["status"] = "dead"
    run(d, env, 2.0)
    redeal = [e for e in env.whats("deal") if e[3]["barricades"] and set(e[3]["barricades"]) <= {30, 31}]
    assert redeal and env.alive_count() == 4 and d.counts()["held"] == 6


def test_leaving_one_alive_holds_the_next_round():
    env = FakeEnv(bars={15: (7, 8), 16: (24, 8), 18: (54, 8)}, out_after=0.2, life=0.2)
    d = rounds.Director("easy")
    d.start_round(env, 1, 0.0, "grace")
    run(d, env, 0.05)
    straggler = next(iter(env.c.values()))
    straggler["born"] = 1e9                             # never comes out
    run(d, env, 60.0)
    assert d.phase == "waves" and d.next_wave == 3 and d.fully_spawned()
    straggler["status"] = "dead"
    run(d, env, 0.1)
    assert d.phase == "break" and d.round == 2


def test_endround_nextwave_skipbreak_pause():
    env = FakeEnv(bars={15: (7, 8), 16: (24, 8), 18: (54, 8)}, out_after=100, life=100)
    d = rounds.Director("easy")
    d.start_game(env)
    d.set_paused(True)
    run(d, env, 10.0)
    assert d.phase == "grace" and not env.whats("wave")
    d.set_paused(False)
    assert d.request_next_wave()                        # in the grace: starts the round
    run(d, env, STEP * 2)
    assert len(env.whats("wave")) == 1
    assert d.request_next_wave()
    run(d, env, STEP * 2)
    assert len(env.whats("wave")) == 2
    run(d, env, balance.ROUNDS[1]["spawn_interval"] + 0.1)    # wave 2 waits its spawn_interval, then spawns
    assert d.end_round(env) == 6
    run(d, env, STEP * 2)
    assert d.phase == "break" and d.round == 2 and d.history[-1]["skipped"] == 3
    assert d.skip_break()
    run(d, env, STEP * 2)
    assert d.phase == "waves" and d.round == 2


def test_boss_rounds_play_as_stand_in_waves():
    """Round 10's boss is built (slice 22): its 4 waves wait for the boss phases. Round 20's blob isn't: stand-in."""
    env = FakeEnv()
    d = rounds.Director("easy")
    d.start_round(env, 10, 0.0, "grace")
    assert len(d.waves) == 4 and d.boss_mode
    assert not any("stand-in boss" in e[2] for e in env.log)
    run(d, env, 60.0)
    assert d.next_wave == 0                                  # nothing without a phase start
    d.boss_release(env, 1)
    run(d, env, 0.1)
    assert d.next_wave == 1
    d.start_round(env, 20, 0.0, "grace")
    assert not d.boss_mode and d.interval == balance.STANDIN_BOSS_WAVE_INTERVAL
    assert any("stand-in boss" in e[2] for e in env.log)
    assert [len(w) for w in d.waves] == [sum(w.values()) for w in balance.ROUNDS[20]["custom_waves"]["easy"]]


def test_same_seed_same_deals():
    def deals(seed):
        env = FakeEnv(bars={i: (i * 4, 3) for i in range(1, 9)}, seed=seed, out_after=0.5, life=0.5)
        d = rounds.Director("hard")
        d.start_round(env, 9, 0.0, "grace")
        run(d, env, 90.0)
        return [e[3]["barricades"] for e in env.whats("deal")], [e[2] for e in env.log if e[1] == "plan"]
    assert deals(7) == deals(7)
    assert deals(7) != deals(8)
