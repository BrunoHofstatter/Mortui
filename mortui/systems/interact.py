"""The E key (doc 01 §8, doc 00 §4). Pure module: no pygame.

One place decides what E does this step, so input, the `use` command and automation all go through it:
    update(world, p)   every game step, with E held or not (p.intent.use, or `use on` = p.forced_use)
    prompt(world, p)   what the bottom-center prompt says: (texts key, "prompt" | "refusal") or None

Slice 6: hold E repairs the nearest damaged barricade (systems/barricades.py). Slice 8 adds press-only E
for doors and armor (the closest interactable wins); later slices add the chest, power, perks, machines.
"""

from __future__ import annotations

from mortui.systems import barricades


def held(p) -> bool:
    if p is None:
        return False
    if p.forced_use is not None:
        return p.forced_use
    return p.intent.use


def update(world, p) -> None:
    barricades.update_repair(world, p, held(p))


def prompt(world, p) -> tuple[str, str] | None:
    return barricades.prompt(world, p)


def describe(world, p) -> str:
    """The player panel's interact line."""
    got = prompt(world, p)
    what = "-" if got is None else f"{got[0]} ({got[1]})"
    return f"{what} · E {'held' if held(p) else 'up'} · repair {world.repair.debug_info(world.time)}"
