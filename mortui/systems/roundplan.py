"""Round planning rules (doc 04 §2-§4, §8). Pure module: no pygame, and no `import balance` either.

Every value comes in as an argument, because the balance load checks use these same rules while
balance.py itself is still loading (core/loader.py runs `check_rounds` on the new file's names before it
goes live). The round director (systems/rounds.py) passes the live balance values.

    wave_sizes(total, waves)             sizes fixed first: total // waves, the remainder on the LAST waves
    split_counts(counts, waves)          stride split per type, then fitted to those sizes (doc 04 §2)
    round_waves(rd, difficulty, ...)     a round row -> its waves (list of {creature: count}) + how it plays
    tier_mults(tiers, tier, difficulty)  (hp, dmg) multipliers; scaled_hp rounds half up to a whole number
    eligible(dists, radius, fallback)    barricades that may spawn (walking distance; fallback: the closest)
    select(cands, n_creatures, ...)      core (closest) + weighted extras, closest first (doc 04 §3.2)
    deal(items, chosen)                  cards round the chosen barricades, closest first (doc 04 §3.3)
    kill_coins(...)                      the round report's kill coins (doc 11 §2)
    check_rounds(ns)                     every load check of doc 04 §8 on a balance namespace
"""

from __future__ import annotations

DIFFICULTIES = ("easy", "hard")
SPIDER_QUEEN = "spider_queen"
BLOB = "bloblous_blob"


# ==================================================================================================
# Waves (doc 04 §2)
# ==================================================================================================
def wave_sizes(total: int, waves: int) -> list[int]:
    """10 over 3 -> [3, 3, 4]; 11 over 3 -> [3, 4, 4]."""
    base, rest = divmod(total, waves)
    sizes = [base] * waves
    for i in range(rest):
        sizes[waves - 1 - i] += 1
    return sizes


def split_counts(counts: dict[str, int], waves: int) -> list[dict[str, int]]:
    """Totals -> waves. Stride rule per type (creature i of c goes to wave int((i + 0.5) x W / c)), then
    fitted to the sizes: while a wave is too big, one creature of its most common type (ties: the order in
    `counts`) moves to the LATEST wave that is still too small. Rare creatures stay where the stride put them."""
    order = [k for k, c in counts.items() if c > 0]
    out: list[dict[str, int]] = [dict() for _ in range(waves)]
    for key in order:
        c = counts[key]
        for i in range(c):
            w = min(waves - 1, int((i + 0.5) * waves / c))
            out[w][key] = out[w].get(key, 0) + 1
    sizes = wave_sizes(sum(counts[k] for k in order), waves)
    while True:
        over = next((i for i in range(waves) if sum(out[i].values()) > sizes[i]), None)
        if over is None:
            break
        under = next(i for i in range(waves - 1, -1, -1) if sum(out[i].values()) < sizes[i])
        wave = out[over]
        most = max(wave.values())
        key = next(k for k in order if wave.get(k, 0) == most)
        wave[key] -= 1
        if not wave[key]:
            del wave[key]
        out[under][key] = out[under].get(key, 0) + 1
    # keep each wave's keys in `counts` order (stable creature order before the shuffle)
    return [{k: w[k] for k in order if w.get(k)} for w in out]


def per_difficulty(value, difficulty: str):
    """A field that is one value or {"easy": .., "hard": ..}."""
    return value[difficulty] if isinstance(value, dict) else value


def round_waves(rd: dict, difficulty: str) -> list[dict[str, int]]:
    """A round row -> its waves. `custom_waves` as written; else `counts` split over `waves`. A boss round
    whose boss isn't built plays exactly these waves too (round 10: its counts over 4 waves; round 20: its
    custom waves); `boss_waves` (spawned around the boss) are not part of them."""
    if rd.get("custom_waves") is not None:
        return [dict(w) for w in rd["custom_waves"][difficulty]]
    return split_counts(dict(rd["counts"][difficulty]), int(per_difficulty(rd["waves"], difficulty)))


def wave_interval(rd: dict, standin_interval: float) -> float:
    """A boss round's wave_interval is None (its phases follow the boss): the stand-in interval then."""
    v = rd.get("wave_interval")
    return standin_interval if v is None else float(v)


def total(waves: list[dict[str, int]]) -> int:
    return sum(sum(w.values()) for w in waves)


def describe_wave(w: dict[str, int]) -> str:
    return ", ".join(f"{c} {k}" for k, c in w.items()) or "-"


# ==================================================================================================
# Hidden scaling (doc 04 §4)
# ==================================================================================================
def tier_mults(tiers: dict, tier: int, difficulty: str) -> tuple[float, float]:
    row = tiers[tier][difficulty]
    return float(row["hp"]), float(row["dmg"])


def scaled_hp(base: float, hp_mult: float) -> float:
    """max_hp = round(base x hp_mult), a whole number: Python's round(), exactly as doc 04 §4 writes it (doc 11
    §2's income table was computed with it: 45 x 2.5 = 112.5 -> 112, 25 x 1.34 = 33.500000000000004 -> 34)."""
    return float(round(base * hp_mult))


# ==================================================================================================
# Spawning (doc 04 §3)
# ==================================================================================================
def eligible(dists: list[tuple[int, int]], radius: float, fallback: int) -> tuple[list[tuple[int, int]], bool]:
    """(barricade id, walking distance) of REACHABLE barricades -> (candidates sorted closest first, ties by
    id; used_fallback). Eligible: dist <= radius. None eligible: the `fallback` closest reachable ones."""
    ranked = sorted(dists, key=lambda d: (d[1], d[0]))
    inside = [d for d in ranked if d[1] <= radius]
    if inside:
        return inside, False
    return ranked[:fallback], bool(ranked)


def extra_weight(dist: float, radius: float, bonus: float) -> float:
    """Extra slots lean toward closer barricades: 1 + bonus x (1 - dist / radius) (>= 1 inside the radius)."""
    return max(1e-6, 1.0 + bonus * (1.0 - dist / radius))


def select(cands: list[tuple[int, int]], n_creatures: int, core: int, most: int, radius: float, bonus: float,
           draw) -> list[tuple[int, int]]:
    """Which barricades a wave uses, closest first. Number = min(most, creatures, candidates); the `core`
    closest always, the rest drawn without repeats with extra_weight. `draw(pool, weight_fn)` picks one
    (the World passes its `spawn` rng stream; candidates are sorted by id there)."""
    n = min(most, n_creatures, len(cands))
    if n <= 0:
        return []
    chosen = list(cands[:min(core, n)])
    pool = list(cands[len(chosen):])
    while len(chosen) < n and pool:
        pick = draw(pool, lambda c: extra_weight(c[1], radius, bonus))
        pool.remove(pick)
        chosen.append(pick)
    return sorted(chosen, key=lambda d: (d[1], d[0]))


def deal(items: list, chosen: list) -> list[tuple[object, object]]:
    """Deal like cards: one per chosen barricade, closest first, then another lap. -> [(item, barricade)]."""
    if not chosen:
        return []
    return [(item, chosen[i % len(chosen)]) for i, item in enumerate(items)]


def pack_sizes(n: int, size: int) -> list[int]:
    """Bat packs (doc 04 §3.3): as few packs as BAT_PACK_SIZE allows, split evenly, bigger first.
    20 -> [10, 10]; 23 -> [8, 8, 7]; 7 -> [7]."""
    if n <= 0:
        return []
    packs = -(-n // size)
    return sorted(wave_sizes(n, packs), reverse=True)


def make_packs(entries: list, keys, size: int) -> tuple[list[list], list]:
    """The wave's Bats (keys) grouped into packs (by id), and every other creature."""
    bats = sorted((e for e in entries if e.key in keys), key=lambda e: e.id)
    others = [e for e in entries if e.key not in keys]
    packs, i = [], 0
    for n in pack_sizes(len(bats), size):
        packs.append(bats[i:i + n])
        i += n
    return packs, others


def deal_packs(packs: list, chosen: list) -> list[tuple[object, object]]:
    """Each pack goes WHOLE to one barricade, one per barricade, closest first; more packs than barricades:
    the extra ones go round again (closest first) and queue behind the earlier pack there."""
    if not chosen:
        return []
    return [(pack, chosen[i % len(chosen)]) for i, pack in enumerate(packs)]


# ==================================================================================================
# Round modifiers (doc 04 §6 Energy Shields, §7 Max Ammo). Entries are the round's planned creatures: anything
# with `.id` (stable, the planning order) and `.key`. Waves = the entries per wave, in order.
# ==================================================================================================
def shield_candidates(entries: list, never) -> list:
    """Directly spawned creatures that may carry a shield (never 1-tile creatures / Babies), by id."""
    return sorted((e for e in entries if e.key not in never), key=lambda e: e.id)


def pick_shields(entries: list, count: int, never, sample) -> list:
    """Exactly `count` owners drawn at random among the candidates (doc 04 §6: fewer if the round has fewer;
    the load check stops that). `sample(candidates, k)` draws without repeats (the `spawn` rng stream)."""
    cands = shield_candidates(entries, never)
    k = max(0, min(int(count), len(cands)))
    if k == 0:
        return []
    return sorted(sample(cands, k), key=lambda e: e.id)


def carrier_candidates(waves: list[list], never) -> list:
    """Who may carry the Max Ammo (doc 04 §7): creatures of wave 2 or later (a 1-wave round: the second half
    of it), never Bats / Bombers. By id."""
    if not waves:
        return []
    if len(waves) > 1:
        pool = [e for w in waves[1:] for e in w]
    else:
        first = sorted(waves[0], key=lambda e: e.id)
        pool = first[len(first) // 2:]
    return sorted((e for e in pool if e.key not in never), key=lambda e: e.id)


def pick_carrier(waves: list[list], never, choice):
    """One carrier drawn among the candidates (None if there is none). `choice(candidates)` draws one."""
    cands = carrier_candidates(waves, never)
    return choice(cands) if cands else None


# ==================================================================================================
# Round report (doc 13 §12, doc 11 §2)
# ==================================================================================================
def kill_coins(rd: dict, difficulty: str, enemies: dict, tiers: dict, coins_per_hp: float,
               carrier_babies: int) -> dict:
    """Kill coins of one round: every planned creature (counts or custom waves), the boss-phase brood
    (`boss_waves`) and the Babies the Carriers drop, at the round's scaled HP. Bosses themselves aren't in
    it (their HP arrives with them). -> {"waves", "brood", "babies", "total"}."""
    hp_mult, _dmg = tier_mults(tiers, rd["tier"], difficulty)

    def coins(table: dict) -> float:
        return sum(c * scaled_hp(enemies[k]["hp"], hp_mult) * coins_per_hp * enemies[k]["coin_mult"]
                   for k, c in table.items())

    waves = round_waves(rd, difficulty)
    w = sum(coins(t) for t in waves)
    brood = sum(coins(t) for t in (rd.get("boss_waves") or {}).get(difficulty, []))
    carriers = sum(t.get("carrier_zombie", 0) for t in waves)
    babies = coins({"baby_zombie": carriers * carrier_babies}) if carriers else 0.0
    return {"waves": w, "brood": brood, "babies": babies, "total": w + brood + babies}


# ==================================================================================================
# Load checks (doc 04 §8): run by core/loader.py on a balance namespace, at start and on every F5
# ==================================================================================================
def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_rounds(ns: dict) -> list[str]:
    """Every round check of doc 04 §8 plus the round / spawn / scaling globals. Returns error strings."""
    errors: list[str] = []

    def need(cond, msg):
        if not cond:
            errors.append(msg)

    g = ns.get
    for name in ("ROUND_START_DELAY", "ROUND_BREAK_TIME", "WAVE_EARLY_DELAY"):
        need(_is_num(g(name)) and g(name) >= 0, f"{name} must be a number >= 0")
    for name in ("STANDIN_BOSS_WAVE_INTERVAL", "SPAWN_PATH_RADIUS", "BAT_PACK_GAP", "MAX_AMMO_DURATION",
                 "MAX_AMMO_BLINK_TIME"):
        need(_is_num(g(name)) and g(name) > 0, f"{name} must be a number > 0")
    for name in ("MAX_ALIVE", "SPAWN_FALLBACK_COUNT", "SPAWN_CORE_COUNT", "SPAWN_MAX_BARRICADES", "BAT_PACK_SIZE"):
        need(_is_int(g(name)) and g(name) > 0, f"{name} must be a whole number > 0")
    for name in ("WAVE_EARLY_THRESHOLD", "SPAWN_FIELD_ROOT_SLACK", "CARRIER_BABIES"):
        need(_is_int(g(name)) and g(name) >= 0, f"{name} must be a whole number >= 0")
    need(_is_num(g("SPAWN_CLOSE_BONUS")) and g("SPAWN_CLOSE_BONUS") >= 0, "SPAWN_CLOSE_BONUS must be a number >= 0")
    need(_is_num(g("EXPECTED_KILL_COINS_SLACK")) and g("EXPECTED_KILL_COINS_SLACK") >= 0,
         "EXPECTED_KILL_COINS_SLACK must be a number >= 0")
    if _is_int(g("SPAWN_CORE_COUNT")) and _is_int(g("SPAWN_MAX_BARRICADES")):
        need(g("SPAWN_CORE_COUNT") <= g("SPAWN_MAX_BARRICADES"), "SPAWN_CORE_COUNT must be <= SPAWN_MAX_BARRICADES")
    if _is_num(g("MAX_AMMO_DURATION")) and _is_num(g("MAX_AMMO_BLINK_TIME")):
        need(g("MAX_AMMO_BLINK_TIME") <= g("MAX_AMMO_DURATION"), "MAX_AMMO_BLINK_TIME must be <= MAX_AMMO_DURATION")
    keys = tuple(g("ENEMY_KEYS") or ())
    for name in ("SHIELD_NEVER", "MAX_AMMO_NEVER"):
        v = g(name)
        need(isinstance(v, tuple) and all(k in keys for k in v), f"{name} must be a tuple of creature keys")
    tier_list = g("ROUND_TIERS")
    tiers = g("SCALING_TIERS")
    need(isinstance(tier_list, tuple) and tier_list and all(_is_int(t) for t in tier_list),
         "ROUND_TIERS must be a tuple of whole numbers")
    tiers_ok = isinstance(tiers, dict) and isinstance(tier_list, tuple) and set(tiers) == set(tier_list)
    if tiers_ok:
        for t, row in tiers.items():
            if not (isinstance(row, dict) and set(row) == set(DIFFICULTIES)
                    and all(isinstance(row[d], dict) and set(row[d]) == {"hp", "dmg"}
                            and all(_is_num(v) and v > 0 for v in row[d].values()) for d in DIFFICULTIES)):
                tiers_ok = False
                errors.append(f"SCALING_TIERS[{t}] needs easy / hard, each with hp and dmg numbers > 0")
    else:
        errors.append("SCALING_TIERS needs one row per ROUND_TIERS entry")
    bosses = g("ROUND_BOSSES")
    need(isinstance(bosses, tuple) and SPIDER_QUEEN in bosses and BLOB in bosses,
         f"ROUND_BOSSES must name {SPIDER_QUEEN!r} and {BLOB!r}")
    expected = g("EXPECTED_KILL_COINS")
    need(isinstance(expected, dict) and all(isinstance(v, tuple) and len(v) == 2 and all(_is_num(c) for c in v)
                                            for v in expected.values()),
         "EXPECTED_KILL_COINS must be {round: (easy, hard)}")

    rounds = g("ROUNDS")
    if not isinstance(rounds, dict):
        return errors + ["ROUNDS must be a dict of round number -> round"]
    if set(rounds) != set(range(1, 21)):
        missing = sorted(set(range(1, 21)) - set(rounds))
        extra = sorted(k for k in rounds if k not in range(1, 21))
        errors.append("ROUNDS must have exactly rounds 1-20" + (f" (missing {missing})" if missing else "")
                      + (f" (unknown {extra})" if extra else ""))
    for n in sorted((k for k in rounds if _is_int(k)), key=int):
        errors += [f"round {n}: {e}" for e in _check_round(rounds[n], keys, tier_list, bosses, g)]
    return errors


def _check_round(rd, keys, tier_list, bosses, g) -> list[str]:
    errors: list[str] = []

    def need(cond, msg):
        if not cond:
            errors.append(msg)

    if not isinstance(rd, dict):
        return ["must be a dict"]
    fields = ("tier", "wave_interval", "spawn_interval", "shield_count", "max_ammo", "boss")
    missing = [f for f in fields if f not in rd]
    if missing:
        return [f"missing {', '.join(missing)}"]
    known = set(fields) | {"waves", "counts", "custom_waves", "boss_waves", "max_alive"}
    unknown = sorted(str(k) for k in rd if k not in known)
    need(not unknown, f"unknown field(s) {', '.join(unknown)}")
    need(rd["tier"] in (tier_list or ()), f"tier must be one of {tier_list}")
    boss = rd["boss"]
    need(boss is None or boss in (bosses or ()), f"boss must be None or one of {bosses}")
    wi = rd["wave_interval"]
    if wi is None:
        need(boss is not None, "wave_interval is None only on boss rounds")
    else:
        need(_is_num(wi) and wi > 0, "wave_interval must be a number > 0 (None only on boss rounds)")
    need(_is_num(rd["spawn_interval"]) and rd["spawn_interval"] > 0, "spawn_interval must be a number > 0")
    need(isinstance(rd["max_ammo"], bool), "max_ammo must be True or False")
    if "max_alive" in rd:
        need(_is_int(rd["max_alive"]) and rd["max_alive"] > 0, "max_alive must be a whole number > 0")
    has_counts, has_custom = rd.get("counts") is not None, rd.get("custom_waves") is not None
    if has_counts == has_custom:
        return errors + ["needs exactly one of counts / custom_waves"]

    def table_ok(t, where) -> bool:
        if not isinstance(t, dict):
            errors.append(f"{where} must be a dict of creature -> count")
            return False
        bad = [k for k in t if k not in keys]
        if bad:
            errors.append(f"{where} names unknown creature(s) {', '.join(map(repr, bad))}")
        counts_bad = [k for k, c in t.items() if not (_is_int(c) and c >= 0)]
        if counts_bad:
            errors.append(f"{where}: counts must be whole numbers >= 0 ({', '.join(map(str, counts_bad))})")
        return not bad and not counts_bad

    def per_diff(v, where) -> bool:
        if not (isinstance(v, dict) and set(v) == set(DIFFICULTIES)):
            errors.append(f"{where} needs exactly easy and hard")
            return False
        return True

    ok = True
    if has_counts:
        if "waves" not in rd:
            errors.append("counts needs waves")
            ok = False
        else:
            w = rd["waves"]
            if isinstance(w, dict):
                if per_diff(w, "waves"):
                    if not all(_is_int(w[d]) and w[d] >= 1 for d in DIFFICULTIES):
                        errors.append("waves must be whole numbers >= 1")
                        ok = False
                else:
                    ok = False
            elif not (_is_int(w) and w >= 1):
                errors.append("waves must be a whole number >= 1 (or {'easy': .., 'hard': ..})")
                ok = False
        if per_diff(rd["counts"], "counts"):
            for d in DIFFICULTIES:
                ok &= table_ok(rd["counts"][d], f"counts[{d!r}]")
                if ok:
                    need(sum(rd["counts"][d].values()) > 0, f"counts[{d!r}] has no creature")
        else:
            ok = False
    else:
        need("waves" not in rd, "custom_waves can't have a waves field (the number of waves is the list's length)")
        if per_diff(rd["custom_waves"], "custom_waves"):
            for d in DIFFICULTIES:
                lst = rd["custom_waves"][d]
                if not (isinstance(lst, list) and lst):
                    errors.append(f"custom_waves[{d!r}] must be a list of waves")
                    ok = False
                    continue
                for i, wave in enumerate(lst):
                    ok &= table_ok(wave, f"custom_waves[{d!r}] wave {i + 1}")
        else:
            ok = False
    if "boss_waves" in rd:
        need(boss is not None, "boss_waves only on boss rounds")
        if per_diff(rd["boss_waves"], "boss_waves"):
            for d in DIFFICULTIES:
                lst = rd["boss_waves"][d]
                if isinstance(lst, list):
                    for i, wave in enumerate(lst):
                        table_ok(wave, f"boss_waves[{d!r}] phase {i + 1}")
    if boss == SPIDER_QUEEN:
        bw = rd.get("boss_waves")
        need(isinstance(bw, dict) and all(isinstance(bw.get(d), list) and len(bw[d]) == 4 for d in DIFFICULTIES),
             f"{SPIDER_QUEEN} rounds need boss_waves with 4 entries per difficulty")
        need(has_counts and rd.get("waves") == 4, f"{SPIDER_QUEEN} rounds need waves = 4 (one per boss phase)")
    if boss == BLOB:
        cw = rd.get("custom_waves")
        need(isinstance(cw, dict) and all(isinstance(cw.get(d), list) and len(cw[d]) == 4 for d in DIFFICULTIES),
             f"{BLOB} rounds need custom_waves with 4 waves per difficulty")
        need(wi is None, f"{BLOB} rounds need wave_interval = None")
    # shields and the Max Ammo carrier need the expanded waves
    sc = rd["shield_count"]
    if not per_diff(sc, "shield_count"):
        ok = False
    elif not all(_is_int(sc[d]) and sc[d] >= 0 for d in DIFFICULTIES):
        errors.append("shield_count must be whole numbers >= 0")
        ok = False
    if not ok:
        return errors
    never_shield = g("SHIELD_NEVER") or ()
    never_carry = g("MAX_AMMO_NEVER") or ()
    for d in DIFFICULTIES:
        waves = round_waves(rd, d)
        able = sum(c for w in waves for k, c in w.items() if k not in never_shield)
        need(sc[d] <= able, f"shield_count[{d!r}] = {sc[d]} but only {able} creatures can carry a shield")
        if rd["max_ammo"]:
            if len(waves) > 1:
                later = [k for w in waves[1:] for k, c in w.items() if c and k not in never_carry]
            else:
                later = [k for k, c in waves[0].items() if c and k not in never_carry]
            need(bool(later), f"max_ammo on {d}: no creature in wave 2 or later can carry it")
    return errors
