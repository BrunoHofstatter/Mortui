"""Startup checks (doc 13 §2) — the same ones dev/validate.py runs outside the game (doc 13 §12).

- balance.py: its load checks (they already ran when it loaded; a failing file never gets this far).
- the map: `check_map` (mortui/mapdata.py) errors and warnings, and the map state builds.
- art: every look the game needs has a PNG or SVG (player parts, weapons, rigged creatures' parts).
- creatures: every creature a round names exists in balance.ENEMIES; which keys are still stand-ins.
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


def required_looks() -> list[str]:
    """Look keys the game draws that must have real art (PNG or SVG), not the labeled-shape fallback."""
    look = balance.PLAYER_LOOK
    looks = [f"{look}_body", f"{look}_head", f"{look}_arm", balance.DUMMY_LOOK]
    for key in balance.WEAPONS:
        looks.extend((f"{key}_held", f"{key}_icon"))
    for key in balance.CREATURE_RIGS:
        looks.extend(f"{key}_{part}" for part in ("body", "head", "arm"))
    return looks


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


def run_all(registry, ctx, scenarios=None) -> Report:
    """In the game: the scenarios were just read by the app (its problems are already shown)."""
    report = Report()
    check_balance(report)
    check_map(report)
    check_art(report)
    check_creatures(report)
    check_scenarios(report, registry, ctx, scenarios=scenarios)
    return report


def paths_rel(path: str | None) -> str:
    import os
    if not path:
        return "-"
    try:
        return os.path.relpath(path, paths.ROOT)
    except ValueError:
        return path
