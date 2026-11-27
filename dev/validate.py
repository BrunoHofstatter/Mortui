"""Checks outside the game (doc 13 §12):  py -m dev.validate

- balance.py load checks (and where its ROUNDS came from),
- the map: check_map errors / warnings, the map state builds, every barricade has a room,
- art: every required look (player parts, built weapons, rigged creatures) has a PNG or SVG,
- props: every tagged obstacle group has its drawing (slice 11; tag problems are check_map warnings),
- creatures: every creature the rounds name exists in ENEMIES (stand-ins play the unbuilt ones),
- barricades: widths, plank rows, closets, floor front tiles, closet slots (slice 6),
- doors / gates / armor stations: two rooms per door, a price per tier, gate rules, one station per piece x
  tier, all in a room (slice 8),
- dev/scenarios.py: every scenario well formed, every setup line and overlay passes the command check,
  every dev key valid,
- the exe's copy of the rounds file (dist/Mortui/rounds_list.py) equals design/04-rounds-list.py.
- the round report (slice 7): every round expanded into waves per difficulty, shield / Max Ammo candidates,
  kill coins against doc 11 §2. `py -m dev.validate --rounds` also prints every wave.
- power (slice 18): one switch spot per candidate room, the built tasks' balance rows, 1,000 instances of every
  built task per difficulty (Quick Math answers whole and within limits, Timing Bar zones inside the bar).
- clues (slice 19): data/clues.py up to date with design/07-power-clues.md, 93 clues (31 per room, the style
  counts), clue spots in the start and branch rooms only, every clue fits its panel (corner and Tab map); Aim Test
  and Signal Conflict x 1,000 per difficulty.
- perks (slice 20): one station per perk (13), each in a room and naming a PERK_ORDER key, whole-coin prices.
- upgrades (slice 21): one Upgrade Machine in the Kitchen, 3 upgrade rows per weapon (damage steps, prices, texts).
- settings (slice 24): every setting has a label and a valid default, the controls rows, the music files.
- presentation (slice 25): dev/presentation.py parts and slides well formed, base scenarios exist, every slide's
  setup + ALWAYS passes the command check.
Later slices add: more task generators (slices 37-40).

Exit code 0 = no error (warnings are listed but don't fail).
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")    # same bytes in every terminal
    except (AttributeError, ValueError):
        pass
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    from mortui.core import loader, paths
    try:
        loader.load_balance()
    except loader.BalanceError as e:
        print(f"ERROR  balance.py: {e}")
        print("VALIDATE FAILED")
        return 1

    import pygame
    pygame.init()                                   # key names for the dev key check
    from mortui.app import build_registry
    from mortui.devmode import checks

    report = checks.Report()
    checks.check_balance(report)
    checks.check_map(report)
    checks.check_art(report)
    checks.check_sounds(report)
    checks.check_music(report)
    checks.check_texts(report)
    checks.check_settings(report)
    checks.check_props(report)
    checks.check_lights(report)
    checks.check_creatures(report)
    checks.check_barricades(report)
    checks.check_doors(report)
    checks.check_chests(report)
    checks.check_perks(report)
    checks.check_upgrades(report)
    checks.check_uniques(report)
    checks.check_machines(report)
    checks.check_bosses(report)
    checks.check_power(report)
    checks.check_clues(report)
    round_lines = checks.check_rounds_report(report, full="--rounds" in sys.argv[1:])
    registry = build_registry()
    scenarios = checks.check_scenarios(report, registry, None)
    checks.check_presentation(report, registry, None, scenarios=scenarios)
    _check_rounds_copy(report, paths)

    for line in round_lines:
        print(f"ROUND  {line}")
    for line in report.ok:
        print(f"OK     {line}")
    for line in report.warnings:
        print(f"WARN   {line}")
    for line in report.errors:
        print(f"ERROR  {line}")
    if report.errors:
        print(f"VALIDATE FAILED: {len(report.errors)} error(s)")
        return 1
    print(f"VALIDATE OK ({len(report.warnings)} warning(s))")
    return 0


def _check_rounds_copy(report, paths) -> None:
    """The exe uses a copy of the rounds file (plan §2.5): it must equal the source."""
    source = os.path.join(paths.ROOT, "design", "04-rounds-list.py")
    copy = os.path.join(paths.ROOT, "dist", "Mortui", "rounds_list.py")
    if not os.path.exists(source):
        if not paths.FROZEN:
            report.errors.append("design/04-rounds-list.py is missing")
        return
    if not os.path.exists(copy):
        report.ok.append("rounds file: no exe build to compare")
        return

    def text(path):
        with open(path, "rb") as f:
            return f.read().replace(b"\r\n", b"\n")

    if text(source) == text(copy):
        report.ok.append("rounds file: the exe's rounds_list.py equals design/04-rounds-list.py")
    else:
        report.warnings.append("rounds file: dist/Mortui/rounds_list.py differs from design/04-rounds-list.py "
                               "(rebuild the exe: py tools/build_exe.py)")


if __name__ == "__main__":
    sys.exit(main())
