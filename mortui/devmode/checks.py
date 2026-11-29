"""Startup checks (doc 13 §2) — the same ones dev/validate.py runs outside the game (doc 13 §12).

- balance.py: its load checks (they already ran when it loaded; a failing file never gets this far).
- the map: `check_map` (mortui/mapdata.py) errors and warnings, and the map state builds.
- props (slice 11): every tagged obstacle group has its drawing (prop_<kind>[_low]).
- art: every look the game needs has a PNG or SVG (player parts, weapons, rigged creatures' parts).
- creatures: every creature a round names exists in balance.ENEMIES; which keys are still stand-ins.
- barricades (slice 6): widths, plank rows, closets, floor front tiles, closet slots.
- the round report (slice 7): every round expanded per difficulty, kill coins vs doc 11 §2.
- dev/scenarios.py: the file runs, every scenario is well formed, every setup line and overlay name
  passes the command registry's check, every dev key is valid.
Errors are shown and the game still starts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import balance
from mortui.core import loader, paths
from mortui.core import scenarios as sc_mod


@dataclass
class Report:
    ok: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def read_dev_file() -> tuple[dict | None, list[str]]:
    """dev/scenarios.py -> (its names, problems). None if the file can't run at all."""
    try:
        data = loader.load_data_file(paths.SCENARIOS_FILE, "dev/scenarios.py")
    except loader.DataFileError as e:
        return None, [f"dev/scenarios.py not loaded: {e}"]
    problems = []
    if "SCENARIOS" not in data:
        problems.append("dev/scenarios.py has no SCENARIOS")
    if "DEV_KEYS" not in data:
        problems.append("dev/scenarios.py has no DEV_KEYS")
    return data, problems


def check_balance(report: Report) -> None:
    errors = list(balance.load_checks())
    if errors:
        report.errors += [f"balance.py: {e}" for e in errors]
    else:
        report.ok.append(f"balance.py: load checks OK (rounds from {paths_rel(balance.ROUNDS_FILE)})")


def check_map(report: Report) -> None:
    from mortui.mapdata import MapData, check_map as map_issues
    from mortui.world.mapstate import MapState
    name = balance.MAP_NAME
    try:
        data = MapData.load(paths.map_base(name))
    except (OSError, ValueError, KeyError) as e:
        report.errors.append(f"map {name}: can't load ({type(e).__name__}: {e})")
        return
    issues = map_issues(data)
    for issue in issues:
        where = f" at tile {issue.pos[0]},{issue.pos[1]}" if issue.pos else ""
        (report.errors if issue.severity == "error" else report.warnings).append(f"map {name}: {issue.message}{where}")
    try:
        state = MapState(data)
    except Exception as e:  # noqa: BLE001 - report, don't crash
        report.errors.append(f"map {name}: map state can't be built ({type(e).__name__}: {e})")
        return
    for bid, obj in state.barricades.items():
        if not data.object_room(obj):
            report.errors.append(f"map {name}: barricade #{bid} has no room")
    if not any(i.severity == "error" for i in issues):
        report.ok.append(f"map {name}: {data.width}x{data.height} tiles, {len(data.rooms)} rooms, "
                         f"{len(data.objects)} objects, {len(issues)} warning(s)")


def check_doors(report: Report) -> None:
    """Slice 8 (doc 02 §3, §6): every door joins two different rooms and has a price for its tier, every gate
    has an 'opens' rule and a Ballroom side, the player start is in a room, and the armor stations are one per
    piece x tier, each in a room, with a price (doc 11 §4.4)."""
    from mortui.mapdata import MapData
    from mortui.systems import armor, doors, economy
    from mortui.world.mapstate import MapState
    try:
        state = MapState(MapData.load(paths.map_base(balance.MAP_NAME)))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    data = state.data
    errors = []
    total = 0
    n_doors = n_gates = 0
    for did, obj in sorted(state.doors.items()):
        a, b = data.door_rooms(obj)
        if not a or not b or a == b:
            errors.append(f"{obj.type} #{did} doesn't join two different rooms ({a!r}, {b!r})")
        if obj.type == "door":
            n_doors += 1
            try:
                total += economy.door_price(obj.props.get("tier"))
            except ValueError as e:
                errors.append(f"door #{did}: {e}")
        else:
            n_gates += 1
            if obj.props.get("opens") not in ("round_10", "after_boss"):
                errors.append(f"gate #{did}: bad 'opens' rule {obj.props.get('opens')!r}")
    if n_gates and len(set(doors.gate_labels(state).values())) != n_gates:
        errors.append("the gates can't be told apart by the room they lead to ('gate <room>' needs that)")
    if not doors.start_rooms(state):
        errors.append("the player start isn't in a room (nothing would be unlocked)")
    seen: dict[tuple, int] = {}
    stations = armor.stations(state)
    for sid, obj in stations.items():
        piece, tier = obj.props.get("piece"), obj.props.get("tier")
        if piece not in balance.ARMOR_PIECES or tier not in ("weak", "strong"):
            errors.append(f"armor station #{sid}: bad piece / tier {piece!r} {tier!r}")
            continue
        if (piece, tier) in seen:
            errors.append(f"armor stations #{seen[(piece, tier)]} and #{sid} are both {tier} {piece}")
        seen[(piece, tier)] = sid
        if not data.object_room(obj):
            errors.append(f"armor station #{sid} isn't in a room")
    missing = [f"{t} {p}" for p in balance.ARMOR_PIECES for t in ("weak", "strong") if (p, t) not in seen]
    if missing:
        errors.append(f"no armor station for: {', '.join(missing)}")
    report.errors += [f"doors / armor: {e}" for e in errors]
    if not errors:
        sets = {t: sum(economy.armor_price(p, t) for p in balance.ARMOR_PIECES) for t in ("weak", "strong")}
        report.ok.append(f"doors: {n_doors} doors (all {total:,} coins) + {n_gates} gates, each joins two rooms; "
                         f"armor: {len(stations)} stations, one per piece x tier (full sets {sets['weak']:,} / "
                         f"{sets['strong']:,})")


def check_chests(report: Report) -> None:
    """Slice 17 (doc 06 §1, §5): every chest spot sits in its own room, the start rooms have a chest, the first move
    from every start chest has somewhere to go (fresh match: only the player's room unlocked), and the pool
    serves every option even with the most weapons owned (WEAPON_SLOTS chest guns + 1 chest melee)."""
    from mortui.core.clock import Clocks
    from mortui.core.events import EventBus
    from mortui.mapdata import MapData
    from mortui.systems import chest
    from mortui.world.mapstate import MapState
    from mortui.world.world import World
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    errors = []
    clock = Clocks()
    world = World(MapState(data), balance.DEV_DEFAULT_SEED, clock, EventBus(lambda: clock.now))
    rooms = {}
    for cid, obj in world.chests.items():
        r = data.object_room(obj)
        if not r:
            errors.append(f"chest #{cid} isn't in a room")
        elif r in rooms:
            errors.append(f"chests #{rooms[r]} and #{cid} are in the same room ({data.room_name(r)})")
        else:
            rooms[r] = cid
    names = {data.room_name(r) for r in rooms}
    missing = [n for n in balance.CHEST_START_ROOMS if n not in names]
    if missing:
        errors.append(f"no chest in start room(s) {', '.join(missing)}")
    firsts = {}
    for cid in sorted(world.chests):
        if chest.room_name(world, cid) not in balance.CHEST_START_ROOMS:
            continue
        world.chest.active, world.chest.moves = cid, 0
        cands, rule = chest.move_candidates(world)
        if "no room within" in rule or not cands:
            errors.append(f"first move from #{cid} ({chest.room_name(world, cid)}) has no room within "
                          f"{balance.CHEST_FIRST_MOVE_MAX_LOCKED_DOORS} locked door(s)")
        firsts[cid] = len(cands)
    worst = len(chest.pool_all()) - balance.WEAPON_SLOTS - 1
    need = max(balance.CHEST_ELIMINATE_COUNT + 1, balance.CHEST_PICK_COUNT, 1)
    if worst < need:
        report.warnings.append(f"chest: with every slot holding a chest weapon only {worst} weapons are left "
                               f"(Eliminate / Pick need {need}): the small-pool guard disables them then")
    report.errors += [f"chest: {e}" for e in errors]
    if not errors:
        report.ok.append(f"chests: {len(world.chests)} spots in {len(rooms)} rooms, start pool "
                         f"{', '.join(balance.CHEST_START_ROOMS)}; first moves "
                         + ", ".join(f"#{c}: {n} rooms" for c, n in firsts.items())
                         + f"; pool {len(chest.pool_all())} built weapons ({', '.join(chest.pool_all())})")


def check_perks(report: Report) -> None:
    """Slice 20 (doc 09 §2, §5, doc 13 §2): every perk station names a perk of PERK_ORDER, one station per perk (13),
    each in a room; prices are whole coins; every built perk is a PERK_ORDER key."""
    from mortui.mapdata import MapData
    from mortui.systems import perks
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    errors = []
    by_perk: dict[str, list[int]] = {}
    for obj in sorted(data.objects, key=lambda o: o.id):
        if obj.type != "perk_station":
            continue
        key = obj.props.get("perk", "")
        if key not in balance.PERK_ORDER:
            errors.append(f"station #{obj.id} names unknown perk {key!r}")
            continue
        by_perk.setdefault(key, []).append(obj.id)
        if not data.object_room(obj):
            errors.append(f"station #{obj.id} ({key}) isn't in a room")
    for key in balance.PERK_ORDER:
        ids = by_perk.get(key, [])
        if len(ids) != 1:
            errors.append(f"{key}: {len(ids)} stations (want 1)" + (f": {', '.join(f'#{i}' for i in ids)}" if ids else ""))
    for key in perks.BUILT:
        if key not in balance.PERK_ORDER:
            errors.append(f"built perk {key!r} isn't in PERK_ORDER")
    prices = {k: balance.PERK_PRICE_UNIT * balance.PERK_PRICES[k] for k in balance.PERK_ORDER}
    for k, v in prices.items():
        if abs(v - round(v)) > 1e-9:
            errors.append(f"{k}: price {v:g} isn't whole coins")
    report.errors += [f"perks: {e}" for e in errors]
    if not errors:
        report.ok.append(f"perks: {sum(len(v) for v in by_perk.values())} stations, one per perk, all in rooms; "
                         f"{len(perks.BUILT)} built ({', '.join(perks.BUILT)}); prices "
                         + ", ".join(f"{k} {perks.price(k):,}" for k in balance.PERK_ORDER))


def check_bosses(report: Report) -> None:
    """Slice 22 (doc 04 §9.1, doc 02 §3, plan §2.7): every built boss has its creature, bar name and rig; the map has a
    `round_10` and an `after_boss` gate joining one arena with barricades; the big-body field (clearance >=
    BOSS_FIELD_CLEARANCE) joins every room with all doors and gates open, and the whole arena with the gates shut;
    a phase's brood fits around a boss in the arena's middle with the player at a gate."""
    from mortui.bosses import queen as queen_mod
    from mortui.data import texts
    from mortui.mapdata import MapData
    from mortui.systems import boss as boss_sys
    from mortui.world import flowfield
    from mortui.world.mapstate import FLOOR, MapState
    errors = []
    for key in balance.BOSSES:
        if key != queen_mod.KEY:
            errors.append(f"bosses: {key!r} is in BOSSES but has no boss creature (only {queen_mod.KEY!r} is built)")
        if not texts.BOSS_NAMES.get(key):
            errors.append(f"bosses: texts.BOSS_NAMES missing {key!r} (the health bar's name)")
        if key not in balance.BOSS_RIGS:
            errors.append(f"bosses: BOSS_RIGS missing {key!r}")
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
        state = MapState(data)
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    rules = sorted(obj.props.get("opens") for obj in state.doors.values() if obj.type == "gate")
    if "round_10" not in rules or "after_boss" not in rules:
        errors.append(f"bosses: the map needs a round_10 and an after_boss gate (has {rules or 'none'})")
    arena = boss_sys.arena_room(state)
    if arena is None:
        errors.append("bosses: the gates share no room (the arena)")
        report.errors += errors
        return
    arena_bars = [b for b in state.barricades.values() if data.object_room(b) == arena]
    if not arena_bars:
        errors.append(f"bosses: the arena ({data.room_name(arena)}) has no barricade (allowed_rooms would spawn none)")
    for did in sorted(state.doors):
        state.set_door_open(did, True)
    grid, _clear = flowfield.big_grid(state, balance.BOSS_FIELD_CLEARANCE)
    start = state.player_start()
    root = flowfield.nearest_valid(grid, start.x + 0.5, start.y + 0.5, balance.BOSS_FIELD_ROOT_SEARCH * 2)
    dist = flowfield.bfs(grid, root)
    w = state.width
    rooms_hit = {r for i, d in enumerate(dist) if d >= 0 for r in state.rooms[i] if len(state.rooms[i]) == 1}
    missing = sorted(data.room_name(r) for r in data.rooms if r not in rooms_hit)
    if missing:
        errors.append(f"bosses: the big-body field (clearance >= {balance.BOSS_FIELD_CLEARANCE}) misses "
                      f"{', '.join(missing)} with every door open")
    valid = sum(grid.walkable)
    for did, obj in sorted(state.doors.items()):
        if obj.type == "gate":
            state.set_door_open(did, False)
    grid, _clear = flowfield.big_grid(state, balance.BOSS_FIELD_CLEARANCE)
    arena_tiles = [i for i in range(len(grid.walkable)) if grid.walkable[i] and state.rooms[i] == (arena,)]
    parts = 0
    if arena_tiles:
        dist = flowfield.bfs(grid, arena_tiles[0])
        parts = sum(1 for i in arena_tiles if dist[i] < 0)
    if not arena_tiles or parts:
        errors.append(f"bosses: with the gates shut, {parts} of {len(arena_tiles)} big-body tiles of the arena can't be "
                      "reached from the rest")
    mid = data.room_label_points().get(arena)
    gate = next(obj for obj in state.doors.values() if obj.type == "gate")
    cands = [(i, i % w + 0.5, i // w + 0.5) for i, k in enumerate(state.kinds)
             if k == FLOOR and state.rooms[i] == (arena,)]
    worst = []
    for key, b in balance.BOSSES.items():
        for d in ("easy", "hard"):
            rows = [rd for rd in balance.ROUNDS.values() if rd.get("boss") == key]
            for rd in rows:
                for n, table in enumerate((rd.get("boss_waves") or {}).get(d) or []):
                    need = sum(table.values())
                    br = b["brood"]
                    spots, ring = queen_mod.brood_spots(need, mid, gate.center, cands, br["ring"], br["ring_max"],
                                                        br["min_player"], br["spacing"], lambda pool: pool[0])
                    if len(spots) < need:
                        errors.append(f"bosses: {key} {d} phase {n + 1}: only {len(spots)} of {need} brood spots fit "
                                      f"around the arena's middle")
                    worst.append(ring)
    report.errors += errors
    if not errors:
        report.ok.append(f"bosses: {', '.join(balance.BOSSES)} built; gates {', '.join(rules)} around the "
                         f"{data.room_name(arena)} ({len(arena_bars)} barricades); big-body field {valid} tiles joins all "
                         f"{len(rooms_hit)} rooms; brood fits within {max(worst or [0]):g} tiles")


def check_upgrades(report: Report) -> None:
    """Slice 21 (doc 05 §6, doc 10 §2, doc 11 §4.5, doc 12b §2): one Upgrade Machine, in the Kitchen; every weapon has
    3 upgrade rows whose damage steps follow base x UPGRADE_DAMAGE_MULTS rounded up (the Knife / Hammer rows are the
    table's 20 / 25 / 30, plan §9 #23); prices are whole multiples of UPGRADE_PRICE_ROUND and rise U1 < U2 < U3; every
    weapon has its 3 upgrade texts and names; built uniques name real upgrade rows."""
    from mortui.data import texts
    from mortui.mapdata import MapData
    from mortui.systems import economy
    from mortui.weapons import upgrades
    errors = []
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        data = None
    if data is not None:
        found = [o for o in data.objects if o.type == "upgrade_machine"]
        if len(found) != 1:
            errors.append(f"{len(found)} Upgrade Machines on the map (want 1)")
        for o in found:
            r = data.object_room(o)
            if not r or data.room_name(r) != "Kitchen":
                errors.append(f"Upgrade Machine #{o.id} is in {data.room_name(r) if r else 'no room'} (doc 10: Kitchen)")
    flat = ("knife", "hammer")              # doc 05 §6.2 writes 20 / 25 / 30 for the 15-damage melee weapons
    uniques_seen = set()
    for key, w in balance.WEAPONS.items():
        for tier in (1, 2, 3):
            got = upgrades.level_stats(key, tier)["damage"]
            want = upgrades.damage_step(w["damage"], tier) if key not in flat else round(w["damage"] * balance.UPGRADE_DAMAGE_MULTS[tier - 1])
            if got != want:
                errors.append(f"{key} U{tier}: damage {got} (base x {balance.UPGRADE_DAMAGE_MULTS[tier - 1]} -> {want})")
            u = upgrades.unique_at(key, tier)
            if u:
                uniques_seen.add(u)
        ps = [economy.upgrade_price(key, t) for t in (1, 2, 3)]
        if any(p % balance.UPGRADE_PRICE_ROUND for p in ps) or not ps[0] < ps[1] < ps[2]:
            errors.append(f"{key}: prices {ps} must be multiples of {balance.UPGRADE_PRICE_ROUND} and rise")
        if len(texts.UPGRADE_TEXTS.get(key, ())) != 3 or len(texts.UPGRADE_NAMES.get(key, ())) != 3:
            errors.append(f"{key}: needs 3 texts in UPGRADE_TEXTS and 3 entries in UPGRADE_NAMES (doc 12b §2)")
    for u in sorted(upgrades.BUILT_UNIQUES - uniques_seen):
        errors.append(f"built unique {u!r} isn't any weapon's upgrade")
    report.errors += [f"upgrades: {e}" for e in errors]
    if not errors:
        built = sorted(uniques_seen & upgrades.BUILT_UNIQUES)
        report.ok.append(f"upgrades: 1 machine (Kitchen), {len(balance.WEAPONS)} weapons x 3 levels, damage steps ok, "
                         f"prices ok (Pistol {', '.join(f'{economy.upgrade_price('pistol', t):,}' for t in (1, 2, 3))}); "
                         f"uniques built {len(built)}/{len(uniques_seen)} ({', '.join(built)})")


def check_uniques(report: Report) -> None:
    """Slices 27-28 (doc 05 §6.3-§6.5): every built unique of weapons/uniques.py belongs to a weapon's U2 / U3 row,
    the U2 rows really change what they promise (Shotgun more pellets, Sniper more pierce, Rifle faster, Hammer 360
    arc), Ray Gun rear shares grow, Laser heat damage / speed & Saber block / reflect constants make sense, the trail
    schedule gives both kinds and never on the same burst, and the crit and lone-target numbers make sense."""
    from mortui.weapons import uniques, upgrades
    errors = []
    owner = {}
    for key in balance.WEAPONS:
        for tier in (2, 3):
            u = upgrades.unique_at(key, tier)
            if u:
                owner[u] = (key, tier)
    for u in sorted(uniques.BUILT):
        if u not in owner:
            errors.append(f"built unique {u!r} isn't any weapon's U2 / U3")
    promises = (("more_pellets", "pellets", 1, ">"), ("pierce_more", "pierce", 0, ">"),
                ("faster_fire", "fire_interval", None, "<"), ("full_swing", "arc", 0, ">"))
    for u, field, default, how in promises:
        if u not in owner:
            continue
        key, tier = owner[u]
        before = upgrades.level_stats(key, tier - 1).get(field, default)
        after = upgrades.level_stats(key, tier).get(field, default)
        if before is None or after is None or not (after > before if how == ">" else after < before):
            errors.append(f"{key} U{tier} {u}: {field} {before} -> {after} doesn't change what it promises")
    u3 = {"uniques": (uniques.SLOW_TRAIL, uniques.SPEED_TRAIL)}
    kinds = [uniques.trail_kind(n, u3) for n in range(1, 2 * balance.RAINBOW_TRAIL_EVERY + 1)]
    if kinds.count("slow") != 2 or kinds.count("speed") != 2:
        errors.append(f"trail schedule over 2 x RAINBOW_TRAIL_EVERY bursts: {kinds} (want 2 slow + 2 speed)")
    if uniques.lone_mult(0) <= 1 or uniques.lone_mult(99) != 1.0:
        errors.append("lone target: no bonus alone, or a bonus in a crowd")
    if balance.SNIPER_CRIT_MULT <= 1:
        errors.append("SNIPER_CRIT_MULT must be above 1 (a crit hits harder)")
    h2 = upgrades.level_stats("hammer", 2).get("arc", 0)
    h3 = upgrades.level_stats("hammer", 3).get("arc", 0)
    if h2 != 360 or h3 != 360:
        errors.append(f"hammer U2/U3 full_swing arc must be 360 (got U2 {h2}, U3 {h3})")
    ray_rows = upgrades.rows("ray_gun")
    r2_raw = ray_rows[1].get("rear") if len(ray_rows) >= 2 else None
    r3_raw = ray_rows[2].get("rear") if len(ray_rows) >= 3 else None
    if r2_raw != balance.RAY_REAR_DAMAGE[0] or r3_raw != balance.RAY_REAR_DAMAGE[1]:
        errors.append(f"ray_gun U2/U3 explicit rear shares {r2_raw}/{r3_raw} must match RAY_REAR_DAMAGE "
                      f"{balance.RAY_REAR_DAMAGE}")
    r2 = upgrades.level_stats("ray_gun", 2).get("rear", 0)
    r3 = upgrades.level_stats("ray_gun", 3).get("rear", 0)
    if not (0 < r2 < r3):
        errors.append(f"ray_gun rear shares U2 {r2} / U3 {r3} must satisfy 0 < U2 < U3")
    if uniques.heat_damage_mult(0.9) <= 1.0 or uniques.heat_speed_bonus(1.0)[0] <= 0.0:
        errors.append("laser heat_damage / heat_speed must raise damage and speed with heat")
    if balance.SABER_REFLECT_MULT <= 1.0 or balance.HAMMER_STUN_TIME <= 0.0:
        errors.append("SABER_REFLECT_MULT must be > 1 and HAMMER_STUN_TIME > 0")
    report.errors += [f"uniques: {e}" for e in errors]
    if not errors:
        lone = " / ".join(f"{(uniques.lone_mult(n) - 1) * 100:.0f}%" for n in range(4))
        report.ok.append(f"uniques: {len(uniques.BUILT)} built in uniques.py ({len(upgrades.BUILT_UNIQUES)} total: "
                         f"all {len(balance.WEAPONS)} weapons U2 / U3); U2 rows ok; trails every {balance.RAINBOW_TRAIL_EVERY} bursts; "
                         f"crit x{balance.SNIPER_CRIT_MULT:g} within {balance.SNIPER_CRIT_ZONE:g} r; lone 0-3: {lone}; "
                         f"rear {r2 * 100:.0f}%/{r3 * 100:.0f}%; heat +{balance.LASER_HEAT_DAMAGE * 100:.0f}%; "
                         f"hammer stun {balance.HAMMER_STUN_TIME:g} s; saber block {balance.SABER_BLOCK_WINDOW:g} s / "
                         f"reflect x{balance.SABER_REFLECT_MULT:g}")


def check_machines(report: Report) -> None:
    """Slice 23 (doc 10 §3-§6, doc 02 §6): one Specialis Machine in the Ballroom, one Rota Fortunae in the Alchemy Lab;
    the odds are fair (chance x payout = 1 for every wheel / color), the segments make the counts, bets are whole steps,
    every payout of a bet step is whole coins; the texts exist for every card, wheel, color and refusal."""
    from mortui.data import texts
    from mortui.mapdata import MapData
    from mortui.systems import gamble
    errors = []
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        data = None
    if data is not None:
        for kind, room in (("specialis_machine", "Ballroom"), ("rota_fortunae", "Alchemy Lab")):
            found = [o for o in data.objects if o.type == kind]
            if len(found) != 1:
                errors.append(f"{len(found)} {kind} on the map (want 1)")
            for o in found:
                r = data.object_room(o)
                if not r or data.room_name(r) != room:
                    errors.append(f"{kind} #{o.id} is in {data.room_name(r) if r else 'no room'} (doc 02: {room})")
    odds = []
    for wheel in gamble.WHEELS:
        segs = gamble.segments(wheel)
        if any(segs.count(c) != n for c, n in balance.GAMBLE_WHEELS[wheel].items()):
            errors.append(f"{wheel} wheel: segments {segs} don't match GAMBLE_WHEELS")
        for color in gamble.COLORS:
            f = gamble.fair(wheel, color)
            if abs(f - 1.0) > 1e-9:
                errors.append(f"{wheel} {color}: chance x payout = {f:.4f} (must be 1)")
            win = balance.GAMBLE_BET_STEP * gamble.payout(wheel, color)
            if abs(win - round(win)) > 1e-9:
                errors.append(f"{wheel} {color}: a {balance.GAMBLE_BET_STEP} bet pays {win:g} (not whole coins)")
            odds.append(f"{wheel} {color} {gamble.chance(wheel, color):.3f} x {gamble.payout(wheel, color):g}")
        if wheel not in texts.ROTA_WHEELS:
            errors.append(f"texts.ROTA_WHEELS has no {wheel!r}")
    for color in gamble.COLORS:
        if color not in texts.ROTA_COLORS:
            errors.append(f"texts.ROTA_COLORS has no {color!r}")
    for card in ("ammo", "wrath"):
        if card not in texts.SPECIALIS_CARDS or card not in texts.SPECIALIS_DESCRIPTIONS:
            errors.append(f"texts: the Specialis card {card!r} needs a name and a description")
    for key in ("wheel_spinning", "wrath_used", "ammo_full"):
        if key not in texts.REFUSALS:
            errors.append(f"texts.REFUSALS has no {key!r} (doc 12b §7)")
    if "rumor_r8" not in texts.ANNOUNCEMENTS:
        errors.append("texts.ANNOUNCEMENTS has no 'rumor_r8' (doc 12b §6)")
    if gamble.max_bet(balance.GAMBLE_MAX_BET * 10) != balance.GAMBLE_MAX_BET:
        errors.append("Max bet with plenty of coins isn't GAMBLE_MAX_BET")
    report.errors += [f"machines: {e}" for e in errors]
    if not errors:
        report.ok.append(f"machines: Specialis (Ballroom) ammo {balance.AMMO_REFILL_PRICE:,} / Wrath "
                         f"{balance.DRAGONS_WRATH_PRICE:,} r {balance.DRAGONS_WRATH_RADIUS:g}; Rota Fortunae (Alchemy "
                         f"Lab) fair odds: {', '.join(odds)}; bets {balance.GAMBLE_MIN_BET}-{balance.GAMBLE_MAX_BET:,} "
                         f"in {balance.GAMBLE_BET_STEP}s")


def check_power(report: Report) -> None:
    """Slice 18 (doc 07 §1, doc 08): one switch spot in each of POWER_ROOMS (and none elsewhere), every built task
    has its balance rows, and TASK_VALIDATE_INSTANCES instances of each task per difficulty generate and play
    within the rules (Quick Math: whole answers within TASK_ANSWER_LIMIT, operands in their ranges, a > b on Easy
    subtraction; Timing Bar: every zone inside the bar, each jump at least TIMING_BAR_MIN_JUMP zone widths)."""
    from mortui.mapdata import MapData
    from mortui.tasks import base as tasks_base
    errors = []
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        data = None
    if data is not None:
        rooms: dict[str, list[int]] = {}
        for o in sorted(data.objects, key=lambda o: o.id):
            if o.type == "power_switch":
                r = data.object_room(o)
                rooms.setdefault(data.room_name(r) if r else "-", []).append(o.id)
        for name in balance.POWER_ROOMS:
            if len(rooms.get(name, [])) != 1:
                errors.append(f"power: {name} needs exactly 1 power_switch spot (has {len(rooms.get(name, []))})")
        extra = [f"{n} {ids}" for n, ids in rooms.items() if n not in balance.POWER_ROOMS]
        if extra:
            errors.append(f"power: switch spots outside POWER_ROOMS: {', '.join(extra)}")
    built = tasks_base.built()
    if not built:
        errors.append("power: no task is built (the power menu would offer nothing)")
    counts = []
    for key in built:
        if key not in balance.TASKS:
            errors.append(f"tasks: {key} is built but has no balance.TASKS row")
            continue
        for diff in tasks_base.DIFFICULTIES:
            bad = task_instance_problems(key, diff)
            errors += [f"tasks: {key} {diff}: {b}" for b in bad[:3]]
            counts.append(f"{key} {diff}")
    if errors:
        report.errors += errors
    else:
        report.ok.append(f"power: switch spots in {', '.join(balance.POWER_ROOMS)}; tasks built {', '.join(built)} "
                         f"({len(balance.TASK_ORDER) - len(built)} not built: not offered); "
                         f"{balance.TASK_VALIDATE_INSTANCES} instances each of {', '.join(counts)} OK")


def check_clues(report: Report) -> None:
    """Slice 19 (doc 07 §3-§4, doc 02 §6, plan §2.5): data/clues.py is up to date with design/07-power-clues.md,
    93 clues (31 per candidate room, the style counts, unique ids), every POWER_ROOMS room has a pool, the map has
    clue spots in the start room and both branch rooms (none elsewhere), and every clue fits its panel (corner and
    next to the Tab map) without running into the weapon boxes."""
    import os
    import pygame
    from mortui.data import clues as clue_data
    from mortui.mapdata import MapData
    from mortui.ui import clue_panel
    errors = []
    try:
        import importlib
        ext = importlib.import_module("tools.extract_clues")
        fresh, problems = ext.generate()
        errors += [f"clues: {p}" for p in problems]
        with open(ext.TARGET, encoding="utf-8") as f:
            if f.read() != fresh:
                errors.append("clues: mortui/data/clues.py is out of date (py tools/extract_clues.py)")
    except ModuleNotFoundError:
        pass                                          # the exe has no tools/ folder: the data file is what counts
    ids = [c["id"] for c in clue_data.CLUES]
    if len(ids) != 93 or len(set(ids)) != 93:
        errors.append(f"clues: {len(ids)} clues, {len(set(ids))} unique ids (want 93)")
    for room in balance.POWER_ROOMS:
        n = sum(1 for c in clue_data.CLUES if c["room"] == room)
        if n != 31:
            errors.append(f"clues: {room} has {n} clues (want 31)")
    for c in clue_data.CLUES:
        if c["display"] not in ("plain", "first_letter", "numbers", "lines") or not c["text"]:
            errors.append(f"clues: {c['id']} has a bad display rule / empty text")
        if c["display"] == "numbers" and not all(p.strip().isdigit() for p in c["text"].split("·")):
            errors.append(f"clues: {c['id']} (numbers) must show only numbers: {c['text']!r}")
        if c["display"] == "first_letter" and any(w[:1].islower() for w in c["text"].split()):
            errors.append(f"clues: {c['id']} (first-letter) must capitalize every word")
    spots = 0
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        data = None
    if data is not None:
        rooms: dict[str, int] = {}
        for o in data.objects:
            if o.type == "clue":
                r = data.object_room(o)
                rooms[data.room_name(r) if r else "-"] = rooms.get(data.room_name(r) if r else "-", 0) + 1
        spots = sum(rooms.values())
        for name in (balance.CLUE_START_ROOM,) + balance.CLUE_BRANCH_ROOMS:
            if not rooms.get(name):
                errors.append(f"clues: no clue spot in the {name}")
        extra = [f"{n} ({k})" for n, k in rooms.items() if n not in (balance.CLUE_START_ROOM,) + balance.CLUE_BRANCH_ROOMS]
        if extra:
            errors.append(f"clues: clue spots outside the start / branch rooms: {', '.join(extra)}")
    tallest = {}
    if pygame.font.get_init() or pygame.init():
        fonts_dir = paths.FONTS_DIR
        hfont = pygame.font.Font(os.path.join(fonts_dir, balance.FONT_FILES["ui"]), balance.FONT_SIZE_CLUE_HEADER)
        mfont = pygame.font.Font(os.path.join(fonts_dir, balance.FONT_FILES["message"]), balance.FONT_SIZE_CLUE)
        dfont = pygame.font.Font(os.path.join(fonts_dir, balance.FONT_FILES["ui"]), balance.FONT_SIZE_CLUE_DEV)
        top = balance.HUD_MARGIN + balance.MINIMAP_SIZE + 4 + pygame.font.Font(
            os.path.join(fonts_dir, balance.FONT_FILES["ui"]), balance.FONT_SIZE_MINIMAP_ROOM).get_linesize()             + balance.CLUE_PANEL_GAP
        room_corner = balance.SCREEN_H - balance.CLUE_PANEL_BOTTOM_CLEAR - top
        room_full = balance.SCREEN_H - 2 * balance.FULLMAP_MARGIN
        for where, width, room in (("corner", balance.CLUE_PANEL_W, room_corner),
                                   ("Tab map", balance.CLUE_FULLMAP_W, room_full)):
            worst = None
            for c in clue_data.CLUES:
                lay = clue_panel.layout((hfont, mfont, dfont), c, width, browse="L1 · riddle · 1/93")
                if lay["overflow"]:
                    errors.append(f"clues: {c['id']} has a word too wide for the {where} panel")
                if worst is None or lay["height"] > worst[1]:
                    worst = (c["id"], lay["height"])
                if lay["height"] > room:
                    errors.append(f"clues: {c['id']} is {lay['height']} px tall in the {where} panel "
                                  f"(room for {room} px)")
            tallest[where] = worst
    if errors:
        report.errors += errors
    else:
        report.ok.append(f"clues: 93 ({', '.join(balance.POWER_ROOMS)}: 31 each, styles as doc 07 §4), data file up "
                         f"to date, {spots} spots; tallest panel " + ", ".join(
                             f"{w} {v[0]} {v[1]} px" for w, v in tallest.items() if v))


def task_instance_problems(key: str, diff: str, n: int | None = None) -> list[str]:
    """Generate and play n (TASK_VALIDATE_INSTANCES) instances; returns the problems found."""
    from mortui.tasks import base as tasks_base
    bad = []
    v = balance.TASKS[key][diff]
    ranges = [r for r in v.values() if isinstance(r, tuple)]
    for seed in range(balance.TASK_VALIDATE_INSTANCES if n is None else n):
        task = tasks_base.make(key, diff, tasks_base.LocalDraw(seed))
        text = task.instruction()
        if not text or "{" in text:
            bad.append(f"seed {seed}: instruction text not filled: {text!r}")
        task.start(0.0)
        t = 0.0
        if key == "quick_math":
            for _q in range(task.questions):
                a = task.q_answer
                if not isinstance(a, int) or abs(a) > balance.TASK_ANSWER_LIMIT:
                    bad.append(f"seed {seed}: {task.q_text} = {a} (not whole or over +-{balance.TASK_ANSWER_LIMIT})")
                if len(str(a)) > balance.TASK_INPUT_MAX_CHARS:
                    bad.append(f"seed {seed}: {a} doesn't fit TASK_INPUT_MAX_CHARS")
                if diff == "easy" and task.q_type == "sub" and a <= 0:
                    bad.append(f"seed {seed}: easy subtraction {task.q_text} must have a > b")
                if eval_question(task.q_text) != a:
                    bad.append(f"seed {seed}: {task.q_text} != {a}")
                nums = [int(x) for x in task.q_text.replace("×", " ").replace("+", " ").replace("-", " ").split()]
                lo, hi = min(r[0] for r in ranges), max(r[1] for r in ranges)
                if any(x < lo or x > hi for x in nums):
                    bad.append(f"seed {seed}: {task.q_text} has an operand outside {lo}..{hi}")
                t += 1.0
                task.answer(a, t)
            if task.result != "win":
                bad.append(f"seed {seed}: right answers didn't win ({task.result}, {task.why})")
        elif key == "timing_bar":
            old = None
            step = 1 / 240
            while task.running and t < task.time_limit:
                if not (0.0 <= task.zone and task.zone + task.width <= 1.0 + 1e-9):
                    bad.append(f"seed {seed}: zone {task.zone:.3f}+{task.width} outside the bar")
                    break
                if old is not None and abs(task.zone - old) < task.width * balance.TIMING_BAR_MIN_JUMP - 1e-9:
                    bad.append(f"seed {seed}: the zone only moved {abs(task.zone - old):.3f}")
                old = task.zone
                while t < task.time_limit and abs(task.marker(t) - (task.zone + task.width / 2)) > task.width / 4:
                    t += step                  # wait until the marker is well inside the zone, then press
                task.press(t)
                task.release()
                t += step
            if task.result != "win":
                bad.append(f"seed {seed}: pressing in the zone didn't win in time ({task.result}, {task.why})")
        elif key == "aim_test":
            bad += _aim_problems(task, seed, diff)
        elif key == "signal_conflict":
            bad += _signal_problems(task, seed, diff)
        task.update(task.time_limit + t + 1)
        if task.result is None:
            bad.append(f"seed {seed}: the task never ended")
    return bad


def _aim_problems(task, seed: int, diff: str) -> list[str]:
    """Aim Test: every target fully inside the arena, the built-in time limit, clicking each target halfway
    through its life wins; a twin instance that never clicks loses a heart per target and fails."""
    from mortui.tasks import base as tasks_base
    bad = []
    v = balance.TASKS["aim_test"][diff]
    w, h = balance.AIM_ARENA_SIZE
    if abs(task.time_limit - v["targets"] * v["target_life"]) > 1e-9:
        bad.append(f"seed {seed}: time limit {task.time_limit} != targets x target_life")
    t = 0.0
    seen = 0
    while task.running:
        x, y = task.pos
        r = task.radius
        if not (r - 1e-9 <= x <= w - r + 1e-9 and r - 1e-9 <= y <= h - r + 1e-9):
            bad.append(f"seed {seed}: target {seen} at {x:.1f},{y:.1f} (r {r}) leaves the arena")
            break
        t += task.life / 2
        task.update(t)
        if task.click(x, y, t) is not True:
            bad.append(f"seed {seed}: a click on target {seen}'s center didn't hit")
            break
        seen += 1
    if task.result != "win" or seen != v["targets"]:
        bad.append(f"seed {seed}: clicking every target didn't win ({task.result}, {seen}/{v['targets']})")
    idle = tasks_base.make("aim_test", diff, tasks_base.LocalDraw(seed))
    idle.start(0.0)
    idle.update(idle.time_limit + 1)
    if idle.result != "fail" or idle.mistakes != v["hearts"]:
        bad.append(f"seed {seed}: never clicking should fail after {v['hearts']} faded targets "
                   f"({idle.result}, {idle.mistakes})")
    return bad


def _signal_problems(task, seed: int, diff: str) -> list[str]:
    """Signal Conflict: the prompt count, rule switches only every low..high prompts, conflicts only between
    different directions, pressing the right direction (after the grace) wins."""
    from mortui.tasks import signal_conflict as sc
    bad = []
    v = balance.TASKS["signal_conflict"][diff]
    lo, hi = v["rule_switch_every"]
    ps = task.prompts
    if len(ps) != v["prompts"]:
        bad.append(f"seed {seed}: {len(ps)} prompts (want {v['prompts']})")
    run = 0
    for i, p in enumerate(ps):
        if p["arrow"] not in sc.DIRECTIONS or p["word"] not in sc.DIRECTIONS or p["rule"] not in sc.RULES:
            bad.append(f"seed {seed}: prompt {i} is broken: {p}")
        if p["switch"]:
            if i == 0 or ps[i - 1]["rule"] == p["rule"] or not lo <= run <= hi:
                bad.append(f"seed {seed}: rule switch at prompt {i} after {run} prompts (want {lo}..{hi})")
            run = 0
        elif i > 0 and ps[i - 1]["rule"] != p["rule"]:
            bad.append(f"seed {seed}: the rule changed at prompt {i} without a switch")
        run += 1
    if run > hi:
        bad.append(f"seed {seed}: the last rule ran {run} prompts (max {hi})")
    t = 0.0
    while task.running:
        t += task.grace + 0.05
        if task.press_dir(sc.answer(task.prompt), t) is not True:
            bad.append(f"seed {seed}: the right direction wasn't taken at prompt {task.index}")
            break
    if task.result != "win":
        bad.append(f"seed {seed}: right presses didn't win ({task.result}, {task.why})")
    return bad


def eval_question(text: str) -> int:
    """'12 + 3 × 4' -> 24 (normal order of operations), for the generator check."""
    tokens = text.replace("×", " * ").replace("+", " + ").replace("-", " - ").split()
    terms, sign, cur = [], 1, 0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("+", "-"):
            terms.append(sign * cur)
            sign = 1 if tok == "+" else -1
        elif tok == "*":
            i += 1
            cur *= int(tokens[i])
        else:
            cur = int(tok)
        i += 1
    terms.append(sign * cur)
    return sum(terms)


def check_barricades(report: Report) -> None:
    """Slice 6 (doc 02 §4): every barricade is 2-4 wide, faces one room with floor front tiles, its closet and
    plank row are where the map state put them, and its closet fits the biggest opening a creature needs."""
    from mortui.mapdata import BARRICADE_WIDTHS, MapData
    from mortui.world.mapstate import CLOSET, FLOOR, PLANK, MapState
    name = balance.MAP_NAME
    try:
        state = MapState(MapData.load(paths.map_base(name)))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    need = max([row.get("barricade_tiles", 1) for row in balance.ENEMIES.values()] + [1])
    bad = 0
    per_room: dict[str, int] = {}
    for bid, obj in sorted(state.barricades.items()):
        planks, closet, front = state.parts[bid]
        problems = []
        if obj.barricade_width not in BARRICADE_WIDTHS:
            problems.append(f"width {obj.barricade_width} (must be {', '.join(map(str, BARRICADE_WIDTHS))})")
        if any(state.kind(tx, ty) != PLANK or state.planks_at(tx, ty) != balance.BARRICADE_PLANKS_PER_TILE
               for tx, ty in planks):
            problems.append("plank row isn't plank tiles with full planks")
        if any(state.kind(tx, ty) != CLOSET for tx, ty in closet):
            problems.append("closet tiles overlap another barricade")
        if any(state.kind(tx, ty) != FLOOR for tx, ty in front):
            problems.append("a front tile isn't floor (creatures couldn't step out)")
        if obj.barricade_width * balance.CLOSET_SLOTS_PER_TILE < need:
            problems.append(f"closet has fewer slots than a {need}-tile creature needs")
        room = state.data.object_room(obj)
        if room:
            per_room[state.data.room_name(room)] = per_room.get(state.data.room_name(room), 0) + 1
        if problems:
            bad += 1
            report.errors.append(f"barricade #{bid}: " + "; ".join(problems))
    rooms = ", ".join(f"{n} {c}" for n, c in sorted(per_room.items()))
    report.ok.append(f"barricades: {len(state.barricades) - bad} of {len(state.barricades)} OK "
                     f"({sum(state.parts[b][0].__len__() for b in state.parts)} plank tiles; {rooms})")


def check_scenarios(report: Report, registry, ctx, scenarios=None, keys=None) -> dict:
    """Scenario + dev key checks. With `scenarios=None` the file is read here. Returns the scenarios."""
    from mortui.devmode.devlayer import check_keys
    from mortui.devmode.overlays import OVERLAYS
    if scenarios is None:
        data, problems = read_dev_file()
        report.errors += problems
        if data is None:
            return {}
        scenarios, scenario_problems = sc_mod.parse_scenarios(data.get("SCENARIOS", {}))
        report.errors += scenario_problems
        keys = data.get("DEV_KEYS", {})
    bad = 0
    for sc in scenarios.values():
        errors = sc_mod.check(sc, registry, ctx, OVERLAYS)
        bad += bool(errors)
        report.errors += [f"scenario '{sc.id}': {e}" for e in errors]
    if sc_mod.DEFAULT_ID not in scenarios:
        report.warnings.append(f"no '{sc_mod.DEFAULT_ID}' scenario: --test starts an empty built-in one")
    if keys is not None:
        bindings, problems = check_keys(keys, registry, ctx)
        report.errors += problems
        report.ok.append(f"dev keys: {len(bindings)} bound")
    report.ok.append(f"scenarios: {len(scenarios) - bad} of {len(scenarios)} OK")
    return scenarios


def check_presentation(report: Report, registry, ctx, scenarios=None) -> None:
    """dev/presentation.py (slice 25): parts and slides well formed, base scenarios exist, every slide's setup (with
    ALWAYS) and wave groups pass the same command check as a scenario's."""
    import dataclasses

    from mortui.core import presentation as pres
    from mortui.devmode.overlays import OVERLAYS
    from mortui.scenes.presentation import read_file
    if scenarios is None:
        data, _problems = read_dev_file()
        scenarios = sc_mod.parse_scenarios(data.get("SCENARIOS", {}))[0] if data is not None else {}
    deck, problems = read_file(set(scenarios))
    report.errors += [f"presentation: {p}" for p in problems]
    bad = 0
    for pi, si, slide in deck.all_slides():
        sc = pres.slide_scenario(deck, pi, si, scenarios)
        errors = sc_mod.check(sc, registry, ctx, OVERLAYS)
        for gi, group in enumerate(slide.waves, 1):     # wave lines: the same command check
            wave = dataclasses.replace(sc, setup=group)
            errors += [f"wave {gi}: {e}" for e in sc_mod.check(wave, registry, ctx, OVERLAYS)]
        bad += bool(errors)
        report.errors += [f"presentation slide {pi + 1}.{si + 1} ({slide.name}): {e}" for e in errors]
    if not deck.parts and not problems:
        report.warnings.append("presentation: dev/presentation.py has no parts")
    report.ok.append(f"presentation: {len(deck.parts)} part(s), {deck.slide_count() - bad} of {deck.slide_count()} "
                     f"slide(s) OK")


def required_looks() -> list[str]:
    """Look keys the game draws that must have real art (PNG or SVG), not the labeled-shape fallback."""
    look = balance.PLAYER_LOOK
    looks = [f"{look}_body", f"{look}_head", f"{look}_arm", balance.DUMMY_LOOK]
    for key in balance.WEAPONS:
        looks.extend((f"{key}_held", f"{key}_icon"))
    if "tech_charge" in balance.WEAPONS:
        looks.append("tech_charge_detonator_held")
    for key, rig in balance.CREATURE_RIGS.items():
        art = rig.get("art", key)
        if rig.get("rig") == "spider":
            looks.extend(f"{art}_{part}" for part in ("abdomen", "head", "eyes", "leg"))
            if rig.get("overlay"):
                looks.append(rig["overlay"])
        elif rig.get("rig") == "bat":
            looks.extend(f"{art}_{part}" for part in ("body", "head", "wing"))
            if rig.get("wing_l"):
                looks.append(rig["wing_l"])
        else:
            looks.extend(f"{art}_{part}" for part in ("body", "head", "arm"))
            if rig.get("held"):
                looks.append(rig["held"][0])
            if rig.get("back"):
                looks.append(rig["back"][0])
    looks.extend(balance.ENEMY_SHOT_LOOK.values())
    looks.extend((balance.MAX_AMMO_LOOK, "cobweb"))
    looks.extend(("plank_intact", "plank_cracking", "plank_fallen"))
    looks.extend(("door_half", "gate_half", "armor_stand"))
    looks.extend(("lucky_chest", "lucky_chest_open", "lucky_chest_chains"))
    looks.extend(("power_switch", "power_switch_on"))
    looks.append("clue_note")
    looks.append("perk_station")
    looks.append("upgrade_machine")                       # slice 21
    looks.extend(("specialis_machine", "rota_fortunae"))  # slice 23
    for key, rig in balance.BOSS_RIGS.items():            # slice 22
        looks.extend(f"{rig['art']}_{part}" for part in ("abdomen", "head", "eyes", "leg", "egg"))
    looks.append(balance.BROOD_EGG_LOOK)
    looks.extend(f"perk_{key}" for key in balance.PERK_ORDER)
    looks.extend(f"armor_{piece}_{tier}" for piece in balance.ARMOR_PIECES for tier in ("weak", "strong"))
    return looks


def check_props(report: Report) -> None:
    """Slice 11: every tagged prop group has its drawing(s) (assets/png or assets/svg prop_<kind>[_low]); how many
    groups are tagged. Tag problems (off an obstacle, two tags, untagged, unknown kind) are check_map warnings."""
    import os
    from mortui.mapdata import MapData
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    groups = data.prop_groups()
    needed = sorted({key for g in groups for key in g.looks().values() if key})
    missing = [k for k in needed if not (os.path.exists(os.path.join(paths.PNG_DIR, k + ".png"))
                                         or os.path.exists(os.path.join(paths.SVG_DIR, k + ".svg")))]
    if missing:
        report.errors.append(f"props: art missing (drawn as plain blocks): {', '.join(missing)}")
    tagged = sum(1 for g in groups if g.tags)
    kinds = len({g.kind for g in groups if g.kind})
    report.ok.append(f"props: {len(groups)} obstacle groups, {tagged} tagged ({kinds} kinds), "
                     f"{len(needed) - len(missing)} of {len(needed)} drawings found")


def check_lights(report: Report) -> None:
    """Slice 12: every light has a known kind and sits in exactly one room (tile -> rooms table), each kind has its
    fixture drawing (light_<kind>), every room of the map has a floor material, the circuit rooms have channels."""
    import os
    from mortui.mapdata import LIGHT_KINDS, MapData
    from mortui.world import lights as lights_mod
    from mortui.world.mapstate import MapState
    try:
        data = MapData.load(paths.map_base(balance.MAP_NAME))
        state = MapState(data)
    except Exception:  # noqa: BLE001 - check_map reports a broken map
        return
    lights = lights_mod.build(state)
    for li in lights:
        if li.kind not in LIGHT_KINDS or li.kind not in balance.LIGHT_KINDS:
            report.errors.append(f"lights: #{li.id} has an unknown kind {li.kind!r}")
        if li.room is None:
            report.errors.append(f"lights: #{li.id} ({li.kind}) at {li.tx},{li.ty} is not in exactly one room")
    kinds = sorted({li.kind for li in lights if li.kind in LIGHT_KINDS})
    missing = [k for k in kinds if not (os.path.exists(os.path.join(paths.PNG_DIR, f"light_{k}.png"))
                                        or os.path.exists(os.path.join(paths.SVG_DIR, f"light_{k}.svg")))]
    if missing:
        report.errors.append(f"lights: fixture art missing (drawn as brass dots): {', '.join('light_' + k for k in missing)}")
    names = [data.room_name(r) for r in sorted(data.rooms)]
    no_floor = [n for n in names if n not in balance.FLOOR_MATERIALS]
    if no_floor:
        report.warnings.append(f"floors: no FLOOR_MATERIALS entry (default {balance.FLOOR_DEFAULT_MATERIAL}): "
                               f"{', '.join(no_floor)}")
    per_room = {}
    for li in lights:
        if li.room:
            per_room[data.room_name(li.room)] = per_room.get(data.room_name(li.room), 0) + 1
    dark = [n for n in names if n not in per_room and n not in balance.LIGHT_OUTDOOR_ROOMS]
    if dark:
        report.warnings.append(f"lights: indoor rooms without a light: {', '.join(dark)}")
    circuit_rooms = [n for n, spec in balance.FLOOR_MATERIALS.items() if spec.get("circuits") and n in names]
    segs = lights_mod.circuits(state)
    if circuit_rooms and not segs:
        report.errors.append(f"floors: {', '.join(circuit_rooms)} should have circuits but no props of "
                             f"those kinds were found")
    report.ok.append(f"lights: {len(lights)} in {len(per_room)} rooms ("
                     + ", ".join(f"{k} {sum(1 for li in lights if li.kind == k)}" for k in kinds)
                     + f"); floors for {len(names) - len(no_floor)}/{len(names)} rooms; {len(segs)} circuit channels")


def check_creatures(report: Report) -> None:
    """Every creature key a round uses exists in ENEMIES (so the stand-in can play it)."""
    from mortui.creatures import registry
    rounds = balance.ROUNDS if isinstance(balance.ROUNDS, dict) else {}
    used: dict[str, list] = {}

    def collect(n, table):
        for key in (table or {}):
            used.setdefault(key, []).append(n)

    for n, rd in sorted(rounds.items()):
        for diff in ("easy", "hard"):
            collect(n, (rd.get("counts") or {}).get(diff))
            for field in ("custom_waves", "boss_waves"):
                for wave in (rd.get(field) or {}).get(diff, []) or []:
                    collect(n, wave if isinstance(wave, dict) else {})
    unknown = sorted(k for k in used if k not in balance.ENEMIES)
    for key in unknown:
        report.errors.append(f"rounds {', '.join(str(n) for n in sorted(set(used[key])))} name creature "
                             f"{key!r}, which is not in ENEMIES")
    standins = [k for k in balance.ENEMIES if registry.behavior(k) == "stand-in"]
    report.ok.append(f"creatures: {len(balance.ENEMIES)} keys, {len(used)} used by rounds, "
                     f"{len(standins)} still stand-ins")


def check_rounds_report(report: Report, full: bool = False) -> list[str]:
    """The round report (doc 13 §12): every round expanded into waves per difficulty, the creatures that can
    carry a shield / the Max Ammo, kill coins against doc 11 §2 (balance.EXPECTED_KILL_COINS). Boss rounds
    lack their boss's coins until the bosses exist (slices 22, 41): shown, not an error. Returns the lines
    (one per round; with full=True every wave too)."""
    from mortui.systems import roundplan as rp
    from mortui.systems import rounds as rounds_mod
    lines: list[str] = []
    bad = []
    rounds = balance.ROUNDS if isinstance(balance.ROUNDS, dict) else {}
    for n in sorted(rounds):
        rd = rounds[n]
        parts = []
        for i, d in enumerate(rp.DIFFICULTIES):
            waves = rp.round_waves(rd, d)
            coins = rp.kill_coins(rd, d, balance.ENEMIES, balance.SCALING_TIERS, balance.COINS_PER_HP,
                                  balance.CARRIER_BABIES)["total"]
            want = balance.EXPECTED_KILL_COINS.get(n, (None, None))[i]
            shields = sum(c for w in waves for k, c in w.items() if k not in balance.SHIELD_NEVER)
            later = waves[1:] if len(waves) > 1 else waves
            carriers = sum(c for w in later for k, c in w.items() if k not in balance.MAX_AMMO_NEVER)
            mark = ""
            if want is None:
                mark = " (no doc value)"
            elif rd.get("boss") in balance.BOSSES:            # a built boss: its HP pays like any creature's
                b = balance.BOSSES[rd["boss"]]
                coins += b["hp"][d] * balance.COINS_PER_HP * b["coin_mult"]
                if abs(coins - want) > balance.EXPECTED_KILL_COINS_SLACK:
                    mark = f" != doc 11 {want:g} (boss included)"
                    bad.append(f"round {n} {d}: kill coins {coins:g} with the boss, doc 11 says {want:g}")
                else:
                    mark = " = doc 11 (boss included)"
            elif rd.get("boss"):
                mark = f" (doc {want:g}: boss share {want - coins:g} comes with {rd['boss']})"
            elif abs(coins - want) > balance.EXPECTED_KILL_COINS_SLACK:
                mark = f" != doc 11 {want:g}"
                bad.append(f"round {n} {d}: kill coins {coins:g}, doc 11 says {want:g}")
            else:
                mark = " = doc 11"
            parts.append(f"{d} {'/'.join(str(sum(w.values())) for w in waves)}, kill coins {coins:g}{mark}, "
                         f"shield-able {shields} (needs {rd['shield_count'][d]})"
                         + (f", Max Ammo carriers {carriers}" if rd["max_ammo"] else ""))
        lines.append(f"round {n} (tier {rd['tier']}): " + " · ".join(parts))
        if full:
            for d in rp.DIFFICULTIES:
                lines += ["    " + line for line in rounds_mod.plan_lines(n, d)]
    if bad:
        report.errors += [f"round report: {b}" for b in bad]
    else:
        pending = [str(n) for n, rd in sorted(rounds.items()) if rd.get("boss") and rd["boss"] not in balance.BOSSES]
        report.ok.append(f"round report: {len(rounds)} rounds x 2 difficulties expanded, kill coins match doc 11 §2"
                         + (f" (boss share pending: round {', '.join(pending)})" if pending else ""))
    return lines


def check_art(report: Report) -> None:
    """Every required look has assets/png/<key>.png or assets/svg/<key>.svg (else it shows as a magenta box)."""
    import os
    missing = [k for k in required_looks()
               if not (os.path.exists(os.path.join(paths.PNG_DIR, k + ".png"))
                       or os.path.exists(os.path.join(paths.SVG_DIR, k + ".svg")))]
    if missing:
        report.errors.append(f"art missing (no png / svg): {', '.join(missing)}")
    else:
        report.ok.append(f"art: {len(required_looks())} required looks found")


def check_texts(report: Report) -> None:
    """Slice 9: player-facing texts exist for every built weapon, Roman numerals 1-20, stats & announcements."""
    from mortui.data import texts
    errors = []
    for key in balance.WEAPONS:
        if not texts.WEAPON_NAMES.get(key):
            errors.append(f"texts.WEAPON_NAMES missing weapon {key!r}")
    romans = [texts.roman(i) for i in range(1, 21)]
    if any(not r for r in romans) or len(set(romans)) != 20:
        errors.append("texts.roman(1..20) must return 20 distinct non-empty numerals")
    for name in ("round", "kills", "earned", "spent", "time", "favorite"):
        if not texts.STATS_LABELS.get(name):
            errors.append(f"texts.STATS_LABELS missing {name!r}")
    if not texts.ANNOUNCEMENTS.get("round_start"):
        errors.append("texts.ANNOUNCEMENTS missing 'round_start'")
    for name in ("HUD_OVERHEAT", "HUD_BATTERY", "HUD_BATTERY_EMPTY"):
        if not getattr(texts, name, None):
            errors.append(f"texts.{name} missing (Laser heat bar / Saber battery HUD)")
    if "{kj}" not in getattr(texts, "HUD_BATTERY", ""):
        errors.append("texts.HUD_BATTERY needs a {kj} slot")
    # Slice 17: the lucky chest menu, prompts and refusals.
    from mortui.systems import chest
    for key in chest.pool_all():
        if not texts.WEAPON_DESCRIPTIONS.get(key):
            errors.append(f"texts.WEAPON_DESCRIPTIONS missing chest weapon {key!r}")
    for opt in chest.OPTIONS:
        if not texts.CHEST_OPTIONS.get(opt) or not texts.CHEST_OPTION_HINTS.get(opt):
            errors.append(f"texts.CHEST_OPTIONS / CHEST_OPTION_HINTS missing {opt!r}")
        if chest.needs(opt) and not texts.CHEST_GRID_TITLES.get(opt):
            errors.append(f"texts.CHEST_GRID_TITLES missing {opt!r}")
    for key in ("chest", "chest_take", "chest_locked"):
        if not texts.PROMPTS.get(key):
            errors.append(f"texts.PROMPTS missing {key!r}")
    for key in ("chest_locked", "hold_gun"):
        if not texts.REFUSALS.get(key):
            errors.append(f"texts.REFUSALS missing {key!r}")
    if "{weapon}" not in texts.PROMPTS.get("chest_take", "") or "{room}" not in texts.REFUSALS.get("chest_locked", ""):
        errors.append("texts: chest_take needs {weapon}, the chest_locked refusal needs {room}")
    # Slice 18: the power menu and the built tasks.
    from mortui.tasks import base as tasks_base
    for key in balance.TASK_ORDER:
        if not texts.TASK_NAMES.get(key) or not texts.TASK_DESCRIPTIONS.get(key):
            errors.append(f"texts.TASK_NAMES / TASK_DESCRIPTIONS missing {key!r}")
    for key in tasks_base.built():
        if not texts.TASK_INSTRUCTIONS.get(key):
            errors.append(f"texts.TASK_INSTRUCTIONS missing built task {key!r}")
    if not texts.PROMPTS.get("power"):
        errors.append("texts.PROMPTS missing 'power'")
    for key in ("power_on", "power_retry"):
        if not texts.ANNOUNCEMENTS.get(key):
            errors.append(f"texts.ANNOUNCEMENTS missing {key!r}")
    for name in ("POWER_ATTEMPT", "POWER_FAILED"):
        if "{n}" not in getattr(texts, name, "") or "{max}" not in getattr(texts, name, ""):
            errors.append(f"texts.{name} needs a {{n}} and a {{max}} slot")
    # Slice 20: perks (names + 12b station descriptions for all 13, prompts, refusals).
    for key in balance.PERK_ORDER:
        if not texts.PERK_NAMES.get(key) or not texts.PERK_DESCRIPTIONS.get(key):
            errors.append(f"texts.PERK_NAMES / PERK_DESCRIPTIONS missing {key!r}")
    for key in ("perk", "perk_owned", "perk_soon", "perk_no_power"):
        if not texts.PROMPTS.get(key):
            errors.append(f"texts.PROMPTS missing {key!r}")
    for key in ("needs_power", "perk_owned", "perk_soon"):
        if not texts.REFUSALS.get(key):
            errors.append(f"texts.REFUSALS missing {key!r}")
    if "{perk}" not in texts.PROMPTS.get("perk", "") or "{price}" not in texts.PROMPTS.get("perk", ""):
        errors.append("texts.PROMPTS['perk'] needs {perk} and {price}")
    if errors:
        report.errors += [f"texts: {e}" for e in errors]
    else:
        report.ok.append(f"texts: {len(texts.WEAPON_NAMES)} weapon names, 20 Roman numerals, "
                         f"{len(texts.ANNOUNCEMENTS)} announcements OK")


def check_sounds(report: Report) -> None:
    """Slice 10: every registered sound key has a .wav or .ogg file in assets/sounds/."""
    from mortui import audio
    # Import modules that register sound keys so audio.known() is complete.
    import mortui.scenes.match  # noqa: F401
    import mortui.ui.menus.pause  # noqa: F401
    import mortui.ui.menus.chest  # noqa: F401
    import mortui.ui.menus.power  # noqa: F401
    import mortui.ui.menus.perk  # noqa: F401
    import mortui.ui.menus.settings  # noqa: F401
    import mortui.ui.panels  # noqa: F401
    import mortui.ui.widgets  # noqa: F401
    missing = audio.missing_known()
    known = audio.known()
    if missing:
        report.errors.append(f"sounds missing in assets/sounds/ ({len(missing)}): {', '.join(missing[:12])}"
                             + (" ..." if len(missing) > 12 else ""))
    else:
        report.ok.append(f"sounds: {len(known)} registered sound keys found in assets/sounds/")


def check_music(report: Report) -> None:
    """Background music tracks in assets/music/ (pre-staged for Slice 24)."""
    from mortui import audio
    menu, match = audio.scan_music_dir()
    if not menu and not match:
        report.warnings.append("music: no menu* or track* audio files found in assets/music/")
        return
    if not menu:
        report.warnings.append("music: no menu* track found in assets/music/")
    if not match:
        report.warnings.append("music: no track* match files found in assets/music/")
    state = "enabled" if balance.AUDIO_MUSIC_ENABLED else "disabled (AUDIO_MUSIC_ENABLED)"
    report.ok.append(f"music: {len(menu)} menu + {len(match)} match track(s) in assets/music/ ({state})")


def check_settings(report: Report) -> None:
    """Slice 24: every setting has its label, a valid default and a menu row; the controls page has its rows;
    the background music is on and has its menu loop + match tracks."""
    from mortui import audio
    from mortui.core import settings as settings_mod
    from mortui.data import texts
    errors = []
    for key in settings_mod.keys():
        if not texts.SETTING_LABELS.get(key):
            errors.append(f"texts.SETTING_LABELS missing {key!r}")
        default = balance.SAVE_DEFAULTS.get(key)
        if settings_mod.is_volume(key) and abs(settings_mod.snap(default) - default) > 1e-9:
            errors.append(f"SAVE_DEFAULTS[{key!r}] = {default} is not on a SETTING_VOLUME_STEP step")
    if len(settings_mod.keys()) > 8:
        errors.append("more than 8 settings: the number keys 1-9 can't reach them and Back")
    if not texts.CONTROLS or any(len(row) != 2 or not all(row) for row in texts.CONTROLS):
        errors.append("texts.CONTROLS must be (action, input) pairs")
    rows_h = len(texts.CONTROLS) * balance.CONTROLS_ROW_H + 2 * balance.MENU_PAD_PX + balance.BUTTON_SIZE[1] + 90
    if rows_h > balance.SCREEN_H:
        errors.append(f"the controls page is {rows_h} px tall, more than the screen")
    menu, match = audio.scan_music_dir()
    if not balance.AUDIO_MUSIC_ENABLED:
        report.warnings.append("settings: AUDIO_MUSIC_ENABLED is False (no background music)")
    if not menu or not match:
        errors.append(f"music: need a menu loop and match tracks in assets/music/ ({len(menu)} menu, {len(match)} match)")
    report.errors.extend(f"settings: {e}" for e in errors)
    if not errors:
        report.ok.append(f"settings: {len(settings_mod.keys())} settings with labels and defaults, "
                         f"{len(texts.CONTROLS)} controls rows, music {len(menu)} menu + {len(match)} match")


def run_all(registry, ctx, scenarios=None) -> Report:
    """In the game: the scenarios were just read by the app (its problems are already shown)."""
    report = Report()
    check_balance(report)
    check_map(report)
    check_art(report)
    check_sounds(report)
    check_music(report)
    check_texts(report)
    check_settings(report)
    check_props(report)
    check_creatures(report)
    check_barricades(report)
    check_doors(report)
    check_perks(report)
    check_power(report)
    check_rounds_report(report)
    check_scenarios(report, registry, ctx, scenarios=scenarios)
    check_presentation(report, registry, ctx, scenarios=scenarios)
    return report


def paths_rel(path: str | None) -> str:
    import os
    if not path:
        return "-"
    try:
        return os.path.relpath(path, paths.ROOT)
    except ValueError:
        return path
