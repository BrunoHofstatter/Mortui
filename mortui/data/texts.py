"""Every player-facing text (doc 12b). UI code never types text itself; it reads it from here.

Started early (slice 0) with the game title; grown by every slice that shows text (plan §2.5).
Note: Oswald has no Unicode arrow glyphs; use plain ASCII `->` when needed.
"""

GAME_TITLE = "Mortui"

# Start screen (slice 9 basic flow; slice 24 expands to the full Main Menu).
START_PLAY_EASY = "Play Easy"
START_PLAY_HARD = "Play Hard"
START_QUIT = "Quit"
DIFFICULTY_NAMES = {
    "easy": "Easy",
    "hard": "Hard",
}

# Pause menu (doc 12 D2 step 3).
PAUSE_TITLE = "Paused"
PAUSE_RESUME = "Resume"
PAUSE_QUIT = "Quit match"
PAUSE_QUIT_CONFIRM = "Quit this match? It won't be saved."
CONFIRM_QUIT = "Quit"
CONFIRM_CANCEL = "Cancel"

# Death & Victory (doc 12 D2 steps 4-5).
DEATH_TITLE = "Mortuus es"
VICTORY_TITLE = "Vicisti"
DEATH_RESTART = "Restart"
END_CONTINUE = "Click or press any key"

# Stats screen (doc 12 D3).
STATS_LABELS = {
    "round": "Round reached",
    "kills": "Kills",
    "earned": "Coins earned",
    "spent": "Coins spent",
    "time": "Time",
    "favorite": "Favorite weapon",
}
STATS_NEW_BEST = "New best!"
STATS_PLAY_AGAIN = "Play again"
STATS_MAIN_MENU = "Main menu"
STATS_NONE = "-"

# Weapon names (doc 05 §1, doc 12b). Keyed like balance.WEAPONS.
WEAPON_NAMES = {
    "pistol": "Pistol",
    "shotgun": "Shotgun",
    "sniper": "Sniper",
    "rifle": "Rifle",
    "rainbow": "Rainbow Rifle",
    "ray_gun": "Ray Gun",
    "laser": "Laser Pistol",
    "knife": "Knife",
    "hammer": "Hammer",
    "saber": "Red Light Saber",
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

# Announcements & rumors (doc 12b §6, doc 12 C6).
ANNOUNCEMENTS = {
    "round_start": "Round {r}",
    "power_on": "The lights return.",
    "max_ammo": "Max Ammo!",
    "chest_moved": "The lucky chest moved to the {room}.",
    "gates_open": "The gates have fallen. The Ballroom awaits.",
    "boss_queen": "The Brood Mother wakes (Spider Queen)",
    "boss_blob": "The Cobalt Cell seeps in (Bloblous Blob)",
    "power_retry": "Try again.",
    "rumor_r1": "They say the power can only be in the Library, the Taxidermy Room or the Master Bedroom. "
                "Someone left a note about it somewhere near the start.",
    "rumor_r8": "Some say you can gamble all your coins in the lab...",
}

# HUD / map labels.
HUD_NO_ROOM = "-"
HUD_MELEE_KEY = "Q"
HUD_OVERHEAT = "OVERHEAT"               # Laser heat bar while it drains (doc 12 C5)
HUD_BATTERY = "{kj} kJ"                 # Saber battery (doc 12 C5)
HUD_BATTERY_EMPTY = "0 kJ – hilt"
FULLMAP_TITLE = "Mansion"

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
    values = dict(args)
    if "price" in args:
        values["price"] = price(args["price"])
    if "piece" in args and "tier" in args:
        values["item"] = ARMOR_NAMES.get((args["piece"], args["tier"]), f"{args['tier']} {args['piece']}")
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return template


# Round counter texts (doc 12 C1, doc 12b "Round VII").
ROUND_TEXTS = {
    "round": "Round {r}",
    "next": "Round {r} in {s}",
    "won": "Victory",
}


def roman(n: int) -> str:
    """1 -> I, 7 -> VII, 20 -> XX."""
    if n <= 0:
        return ""
    out = ""
    for value, letters in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                           (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out += letters
            n -= value
    return out
