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
    """One attack on the player. `origin` (tiles) = where the attacker's center is (None = no push). `kind`:
    "melee" | "projectile" | "explosion" | "splash" | "status" | "dev" | "other" (Saber U2 blocks melee and
    projectile hits from the front); `sender`: creature id that sent the attack (Saber U3 reflects back to it);
    `poison`: landing hit applies poison to the player (Poison Zombie, slice 29)."""
    raw: float
    source: str = "dev"                         # who hit: "zombie#17", "dev", "tech charge"...
    pierce: float = 0.0                         # armor_pierce, 0..1
    origin: tuple[float, float] | None = None
    tier_mult: float = 1.0                      # round tier damage multiplier (slice 7)
    knockback: float | None = None              # start speed of the push; None = balance.HIT_KNOCKBACK
    kind: str = "other"                         # "melee" | "projectile" | "explosion" | "splash" | "status" | "dev" | "other"
    sender: int | None = None                   # creature id of the attacker (Saber U3 reflect)
    sender_ref: object | None = None            # optional direct creature reference (avoids scanning world.creatures)
    poison: bool = False                        # Poison Zombie: applies poison when the hit lands (slice 29)
    slow: tuple | None = None                   # (amount, seconds, source): Queen web glob slow when hit lands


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
# same everywhere. Slice 13: the Energy Shield (doc 03 §3, doc 05 §2) lives here too:
#   - a shielded creature's next hit is absorbed WHOLE: 0 damage (even infinite), 0 coins, no knockback, no
#     wind-up cancel; the shield breaks. The hit still counts as a hit (a piercing shot keeps going and the
#     shield counts toward its pierce cap: hitscan.trace already counts it);
#   - the Shotgun rule: a hit marked `blast` (one trigger pull's pellets share the shot id) that breaks a shield
#     makes the creature absorb every other pellet of that same blast too (the hook; the Shotgun is slice 15).
# Slice 20: the perks hook in here too: Slow Bullets slows every player hit that lands (perks.on_hit), Golden
# Bullets counts every kill by the player (perks.on_kill). Slice 21: damage-over-time ticks (systems/status.py) are
# hits too (`dot`: they reach into closets, pay coins, no push / interrupt / Slow Bullets). Slice 22: a creature with
# `clamp_damage` (the Spider Queen) decides how much of a hit gets through (HP lock, summon invulnerability) BEFORE the
# coins are counted, so a locked hit pays only for the HP it really removed.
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
    blast: bool = False                         # Shotgun pellets: a shield breaking on one absorbs the whole blast
    pays: bool = True                           # False: an enemy's blast (doc 11 §1: only the player's damage pays)
    dot: bool = False                           # a damage-over-time tick (slice 21): Slow Bullets doesn't apply
    note: str = ""                              # added to the log line (slice 27: "CRIT x2", "lone target +45%")


@dataclass
class HitResult:
    target: int
    damage: float
    removed: float
    coins: float
    hp_before: float
    hp_after: float
    killed: bool
    absorbed: bool = False                      # an Energy Shield took it (0 damage, 0 coins)


def shield_absorbs(creature, hit: CreatureHit) -> bool:
    """Does the Energy Shield take this hit? Its own break, or another pellet of the blast that broke it."""
    if getattr(creature, "shield", False):
        return True
    broke = getattr(creature, "shield_blast", None)
    return hit.blast and broke is not None and broke == (hit.source, hit.shot)


def knockback_speed(tiles: float, kb_resist: float) -> float:
    """Push distance (tiles) -> start speed (tiles / s) for the creatures' push model: distance x decay."""
    return max(0.0, tiles) * (1.0 - min(max(kb_resist, 0.0), 1.0)) * balance.CREATURE_KNOCKBACK_DECAY


def can_hit(creature, hit: CreatureHit) -> bool:
    """Guns and explosives never hurt creatures still inside a barricade; only melee (and its bleed) reaches in."""
    if creature.dead:
        return False
    return hit.melee or hit.dot or not creature.in_closet


def hit_creature(world, creature, hit: CreatureHit) -> HitResult | None:
    """Damage, coins (0.5 x HP removed x coin_mult, overkill pays nothing), knockback with kb_resist,
    interrupt, kill, the log line. Returns None if the hit can't land (dead, inside a barricade vs a gun)."""
    from mortui.systems import economy
    if not can_hit(creature, hit):
        return None
    if shield_absorbs(creature, hit):
        return _absorb(world, creature, hit)
    before = creature.hp
    raw_damage = hit.damage
    note = hit.note
    if hit.pays and hit.source != "autokill":
        from mortui.systems import perks
        dmg_mult = perks.damage_mult(getattr(world, "player", None))
        if dmg_mult != 1.0:
            raw_damage = raw_damage * dmg_mult
            sac_note = f"Sacrifice x{dmg_mult:g}"
            note = f"{note}, {sac_note}" if note else sac_note
    damage = raw_damage
    clamp = getattr(creature, "clamp_damage", None)
    if clamp is not None:                        # bosses: the HP lock and the summon's invulnerability (slice 22)
        damage = clamp(world, damage)
    removed, coins = economy.hit_coins(before, damage, creature.coin_mult)
    if not hit.pays:
        coins = 0.0
    creature.hp = before - damage
    killed = creature.hp < balance.DEATH_EPSILON
    if killed:
        creature.hp = 0.0
    creature.on_hit(world, hit, removed)
    if not killed and hit.pays:
        from mortui.systems import perks
        perks.on_hit(world, creature, hit)       # Slow Bullets
    if hit.direction is not None and hit.knockback > 0:
        creature.push(hit.direction, knockback_speed(hit.knockback, creature.kb_resist))
    if hit.interrupts:
        creature.interrupt(world, hit.source)
    name = creature.name
    hp_text = f"{_hp(before)}->{_hp(creature.hp)}"
    text = (f"{hit.source} -> {name}: {raw_damage:g} dmg, hp {hp_text}, coins +{coins:g} (x{creature.coin_mult:g})"
            + (", overkill" if killed and removed < raw_damage else "")
            + (f", {_hp(raw_damage - damage)} stopped by the HP lock" if damage < raw_damage else "")
            + (f" ({note})" if note else ""))
    dx, dy = hit.direction if hit.direction is not None else (0.0, 0.0)
    world.emit("hit", text, target=creature.id, weapon=hit.source, damage=raw_damage, removed=removed,
               coins=coins, killed=killed, shot=hit.shot, melee=hit.melee, x=creature.x, y=creature.y,
               look=creature.look, family=creature.family, dx=dx, dy=dy, dot=hit.dot, locked=damage < raw_damage)
    if coins:
        economy.add(world, coins, "hit", f"{hit.source} -> {name}")
    if killed:
        creature.die(world, hit.source)
        world.emit("kill", f"{name} killed by {hit.source}", target=creature.id, weapon=hit.source,
                   look=creature.look, family=creature.family, x=creature.x, y=creature.y)
        if hit.pays:
            from mortui.systems import perks
            perks.on_kill(world, creature, hit)  # Golden Bullets: the shuffle bag
    return HitResult(creature.id, raw_damage, removed, coins, before, creature.hp, killed)


def _absorb(world, creature, hit: CreatureHit) -> HitResult:
    """The Energy Shield takes the hit: nothing gets through (damage, coins, push, interrupt)."""
    broke_now = bool(getattr(creature, "shield", False))
    if broke_now:
        creature.shield = False
        creature.shield_broken_at = world.time
        creature.shield_blast = (hit.source, hit.shot) if hit.blast else None
    creature.last_hit_time = world.time
    creature.last_hit_by = hit.source
    name = creature.name
    text = (f"{hit.source} -> {name}: Energy Shield absorbs {_hp(hit.damage)} dmg, 0 coins"
            + (" (shield breaks)" if broke_now else " (same blast)"))
    world.emit("hit", text, target=creature.id, weapon=hit.source, damage=0.0, removed=0.0, coins=0.0, killed=False,
               shot=hit.shot, melee=hit.melee, x=creature.x, y=creature.y, look=creature.look, family=creature.family,
               dx=0.0, dy=0.0, shield=True)
    if broke_now:
        world.emit("creature", f"{name} Energy Shield broken by {hit.source}", what="shield_break", target=creature.id,
                   key=creature.key, x=creature.x, y=creature.y, r=creature.hitbox)
    return HitResult(creature.id, hit.damage, 0.0, 0.0, creature.hp, creature.hp, False, absorbed=True)


def _hp(v: float) -> str:
    return "inf" if v == float("inf") else f"{round(v, 3):g}"
