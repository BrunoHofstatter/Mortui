"""Every player-facing text (doc 12b). UI code never types text itself; it reads it from here.

Started early (slice 0) with the game title; grown by every slice that shows text (plan §2.5).
"""

GAME_TITLE = "Mortui"

# Death (doc 12 D2 step 4). Slice 3 shows a plain screen with Restart; the stats screen comes in slice 9.
DEATH_TITLE = "Mortuus es"
DEATH_RESTART = "Restart"

# Weapon names (doc 05 §1, doc 12b). Keyed like balance.WEAPONS.
WEAPON_NAMES = {
    "pistol": "Pistol",
    "knife": "Knife",
}

# Interaction prompts (doc 12b §4): bottom-center, UI font, "Press E – [action]: [price]" (no price when free).
# Keyed by what systems/interact.py says; {price} is written with thousands commas (1,175), {item} is the
# armor name below. (12b's door example says 750; the real price comes from the door's tier, plan §9 #11.)
PROMPTS = {
    "repair": "Hold E – Repair",
    "cant_repair": "Can't repair now",
    "door": "Press E – Open door: {price}",
    "gate_locked": "Locked",
    "armor": "Press E – Buy {item}: {price}",
    "armor_better": "Already wearing better",
}

# Refusals (doc 12b §7): short red text where the prompt is, REFUSAL_TIME s.
REFUSALS = {
    "cant_repair": "Can't repair now",
    "no_coins": "Not enough coins (you're poor)",
    "armor_better": "Already wearing better",
}

# Armor piece names (no doc names them: plan §9 #11 reading, "Iron" = weak, "Steel" = strong).
ARMOR_NAMES = {
    ("helmet", "weak"): "Iron Helmet",
    ("chestplate", "weak"): "Iron Chestplate",
    ("leggings", "weak"): "Iron Leggings",
    ("boots", "weak"): "Iron Boots",
    ("helmet", "strong"): "Steel Helmet",
    ("chestplate", "strong"): "Steel Chestplate",
    ("leggings", "strong"): "Steel Leggings",
    ("boots", "strong"): "Steel Boots",
}


def price(n) -> str:
    """1175 -> "1,175" (prices are whole coins)."""
    return f"{int(n):,}"


def fill(template: str, args: dict) -> str:
    """A prompt / refusal with its values: {price} -> "1,175", {item} -> the armor name of piece + tier."""
    values = {}
    if "price" in args:
        values["price"] = price(args["price"])
    if "piece" in args and "tier" in args:
        values["item"] = ARMOR_NAMES.get((args["piece"], args["tier"]), f"{args['tier']} {args['piece']}")
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return template

# Round counter placeholder (slice 7; the real HUD round counter is slice 9, doc 12 C1). Rounds are written
# in Roman numerals (doc 12 C1, doc 12b "Round VII"): {r} = roman(n), {s} = seconds left.
ROUND_TEXTS = {
    "round": "Round {r}",
    "next": "Round {r} in {s}",
    "won": "Victory",
}


def roman(n: int) -> str:
    """1 -> I, 7 -> VII, 20 -> XX."""
    out = ""
    for value, letters in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                           (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += letters
            n -= value
    return out
