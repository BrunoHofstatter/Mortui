"""Combat rules. Pure module: no pygame (plan §3).

Slice 3: the damage-to-player part (doc 01 §4-§5, doc 03 §Armor pierce):
    effective_defense = defense x (1 - armor_pierce)            # pierce BEFORE the cap
    reduction         = min(effective_defense x DEFENSE_PER_POINT, MAX_DAMAGE_REDUCTION)
    final_damage      = raw_damage x tier_mult x (1 - reduction)
One hit per frame: of the hits landing in the same game step only the one with the most damage AFTER
armor counts (ties: the first one queued).
Slice 4: the shared "shot hits creature" function (`hit_creature`, below).
"""

from __future__ import annotations

from dataclasses import dataclass

import balance


@dataclass
class Hit:
    """One attack on the player. `origin` (tiles) = where the attacker's center is (None = no push)."""
    raw: float
    source: str = "dev"                         # who hit: "zombie#17", "dev", "tech charge"...
    pierce: float = 0.0                         # armor_pierce, 0..1
    origin: tuple[float, float] | None = None
    tier_mult: float = 1.0                      # round tier damage multiplier (slice 7)
    knockback: float | None = None              # start speed of the push; None = balance.HIT_KNOCKBACK


def reduction(defense: float, pierce: float = 0.0) -> float:
    """Fraction of damage blocked."""
    effective = defense * (1.0 - min(max(pierce, 0.0), 1.0))
    return min(effective * balance.DEFENSE_PER_POINT, balance.MAX_DAMAGE_REDUCTION)


def final_damage(hit: Hit, defense: float) -> float:
    return hit.raw * hit.tier_mult * (1.0 - reduction(defense, hit.pierce))


def pick_hit(hits: list[Hit], defense: float) -> Hit | None:
    """One hit per frame: the one that deals the most after armor (the first one on a tie)."""
    best, best_dmg = None, None
    for hit in hits:
        dmg = final_damage(hit, defense)
        if best_dmg is None or dmg > best_dmg:
            best, best_dmg = hit, dmg
    return best


def hit_line(hit: Hit, defense: float, hp_before: float, hp_after: float, note: str = "") -> str:
    """The log line with the whole calculation (doc 13 §6.4)."""
    tier = f" x{hit.tier_mult:g} tier" if hit.tier_mult != 1 else ""
    pct = reduction(defense, hit.pierce) * 100
    text = (f"{hit.source} -> player: raw {hit.raw:g}{tier}, pierce {hit.pierce:g}, defense {defense:g} "
            f"({pct:.0f}%), final {final_damage(hit, defense):.2f}, hp {hp_before:g}->{round(hp_after, 3):g}")
    return text + (f" ({note})" if note else "")


# ==================================================================================================
# The shared "shot hits creature" function (doc 05 §2). EVERY weapon calls it: hitscan rays, melee
# swings, later projectiles, explosions and damage over time. Coins, knockback and the log line behave the
# same everywhere. (Energy Shields hook in here in slice 13, stuns / slows with their upgrades.)
# ==================================================================================================
@dataclass
class CreatureHit:
    """One hit on a creature."""
    damage: float
    source: str                                 # weapon key ("pistol", "knife")
    melee: bool = False                         # melee reaches into barricades; guns never do
    knockback: float = 0.0                      # tiles of push on kb_resist 0 (doc 05 §2)
    direction: tuple[float, float] | None = None   # unit push direction (None = no push)
    interrupts: bool = False                    # cancels the creature's wind-up (knife, hammer)
    shot: int = 0                               # which shot / swing it came from (lane, `shots` overlay)


@dataclass
class HitResult:
    target: int
    damage: float
    removed: float
    coins: float
    hp_before: float
    hp_after: float
    killed: bool


def knockback_speed(tiles: float, kb_resist: float) -> float:
    """Push distance (tiles) -> start speed (tiles / s) for the creatures' push model: distance x decay."""
    return max(0.0, tiles) * (1.0 - min(max(kb_resist, 0.0), 1.0)) * balance.CREATURE_KNOCKBACK_DECAY


def can_hit(creature, hit: CreatureHit) -> bool:
    """Guns and explosives never hurt creatures still inside a barricade; only melee reaches in."""
    if creature.dead:
        return False
    return hit.melee or not creature.in_closet


def hit_creature(world, creature, hit: CreatureHit) -> HitResult | None:
    """Damage, coins (0.5 x HP removed x coin_mult, overkill pays nothing), knockback with kb_resist,
    interrupt, kill, the log line. Returns None if the hit can't land (dead, inside a barricade vs a gun)."""
    from mortui.systems import economy
    if not can_hit(creature, hit):
        return None
    before = creature.hp
    removed, coins = economy.hit_coins(before, hit.damage, creature.coin_mult)
    creature.hp = before - hit.damage
    killed = creature.hp < balance.DEATH_EPSILON
    if killed:
        creature.hp = 0.0
    creature.on_hit(world, hit, removed)
    if hit.direction is not None and hit.knockback > 0:
        creature.push(hit.direction, knockback_speed(hit.knockback, creature.kb_resist))
    if hit.interrupts:
        creature.interrupt(world, hit.source)
    name = creature.name
    hp_text = f"{_hp(before)}->{_hp(creature.hp)}"
    text = (f"{hit.source} -> {name}: {hit.damage:g} dmg, hp {hp_text}, coins +{coins:g} (x{creature.coin_mult:g})"
            + (", overkill" if killed and removed < hit.damage else ""))
    dx, dy = hit.direction if hit.direction is not None else (0.0, 0.0)
    world.emit("hit", text, target=creature.id, weapon=hit.source, damage=hit.damage, removed=removed,
               coins=coins, killed=killed, shot=hit.shot, melee=hit.melee, x=creature.x, y=creature.y,
               look=creature.look, family=creature.family, dx=dx, dy=dy)
    if coins:
        economy.add(world, coins, "hit", f"{hit.source} -> {name}")
    if killed:
        creature.die(world, hit.source)
        world.emit("kill", f"{name} killed by {hit.source}", target=creature.id, weapon=hit.source,
                   look=creature.look, family=creature.family, x=creature.x, y=creature.y)
    return HitResult(creature.id, hit.damage, removed, coins, before, creature.hp, killed)


def _hp(v: float) -> str:
    return "inf" if v == float("inf") else f"{round(v, 3):g}"
