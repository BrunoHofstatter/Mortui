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

# Weapon descriptions in the lucky chest menu (doc 06 §3): one line each, no stats or numbers.
WEAPON_DESCRIPTIONS = {
    "shotgun": "Devastating up close. Useless at range.",
    "sniper": "One shot, one kill. Pierces through two.",
    "rifle": "Fast, steady fire. Hungry for ammo.",
    "rainbow": "Colorful three-round bursts. A huge magazine.",
    "pulse_cannon": "A widening wave that shoves the horde back.",
    "ray_gun": "A beam that pierces everything in its path.",
    "laser": "Never runs dry. Don't let it overheat.",
    "slime_gun": "Weak straight on. Bounce it off the walls.",
    "tech_charge": "Throw, then right click. Keep your distance.",
    "boomerang": "Throw it, call it back. Hits both ways.",
    "hammer": "Slow, wide swings that send them flying.",
    "saber": "Cuts deep. Barely pushes.",
}

# Lucky chest menu (doc 06 §2-§3, doc 12 C4).
CHEST_TITLE = "Lucky Chest"
CHEST_OPTIONS = {
    "normal": "Normal roll",
    "eliminate": "Eliminate",
    "pick": "Pick",
    "exact": "Exact",
}
CHEST_OPTION_HINTS = {
    "normal": "A random weapon.",
    "eliminate": "Remove {n} weapons, then roll.",
    "pick": "Choose {n}. One of them comes out.",
    "exact": "Choose the exact weapon.",
}
CHEST_GRID_TITLES = {
    "eliminate": "Choose {n} weapons to remove",
    "pick": "Choose {n} weapons",
    "exact": "Choose your weapon",
}
CHEST_SELECTED = "{k} / {n}"
CHEST_ROLL = "Roll"
CHEST_BACK = "Back"
CHEST_CLOSE_HINT = "Esc or E closes"
CHEST_OWNED = "Owned"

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
    "chest": "Press E – Lucky Chest",
    "chest_take": "Press E – Take {weapon} · F – Dispose",
    "chest_locked": "Press E – Where is the chest?",
    "power": "Press E – Restore power",
    "clue": "Press E – Pick up the note",
}

# Refusals (doc 12b §7): short red text where the prompt is, REFUSAL_TIME s.
REFUSALS = {
    "cant_repair": "Can't repair now",
    "no_coins": "Not enough coins (you're poor)",
    "armor_better": "Already wearing better",
    "chest_locked": "The lucky chest is in the {room}.",
    "hold_gun": "Hold a gun to replace it.",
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

# Power menu & tasks (doc 07 §5, doc 08 §1-§3, §6). Words only; the real numbers are filled in.
POWER_TITLE = "Restore Power"
POWER_PRACTICE_TITLE = "Practice"
POWER_PICK = "Pick a task"
POWER_START = "Start"
POWER_READY = "Ready"
POWER_TRY_AGAIN = "Try again"
POWER_CLOSE = "Close"
POWER_CLOSE_HINT = "Esc or E closes"
POWER_PAUSE_HINT = "Esc – pause"
POWER_ATTEMPT = "Attempt {n}/{max}"
POWER_FAILED = "Failed – attempt {n}/{max}"
POWER_PRACTICE_FAILED = "Failed"
POWER_PRACTICE_WON = "Done!"
POWER_PRACTICE_NOTE = "Practice: no cost, the power stays as it is."
POWER_ANSWER = "Answer: {a}"
POWER_TIME_UP = "Time's up."
TASK_NAMES = {
    "quick_math": "Quick Math",
    "aim_test": "Aim Test",
    "integral": "Integral",
    "timing_bar": "Timing Bar",
    "box_count": "Box Count",
    "color_sequence": "Color Sequence",
    "code_lock": "Code Lock",
    "typing": "Typing",
    "signal_conflict": "Signal Conflict",
    "relay_logic": "Relay Logic",
}
TASK_DESCRIPTIONS = {                  # the offer's one-liners (doc 08 §2)
    "quick_math": "Mental math against the clock.",
    "aim_test": "Click the targets before they fade.",
    "integral": "Solve one integral. Whole-number answer.",
    "timing_bar": "Hit Space while the marker is in the green.",
    "box_count": "Watch the cubes fall. Count one box.",
    "color_sequence": "Watch the lights. Repeat the sequence.",
    "code_lock": "Crack the code in 7 guesses.",
    "typing": "Type three strange sentences. Fast and clean.",
    "signal_conflict": "Arrow or word? Follow the rule.",
    "relay_logic": "Flip the switches to light the right lamps.",
}
TASK_INSTRUCTIONS = {                  # filled with the task's real values (doc 08)
    "quick_math": "Answer {questions} questions in {time} seconds. One wrong answer and it's over.",
    "aim_test": "Click {targets} targets before they fade away. You can miss {misses}.",
    "timing_bar": "Press SPACE when the marker is in the green zone. {hits} hits needed. Missing costs a heart.",
    "signal_conflict": "Press the direction the banner tells you: the ARROW's direction or the WORD's. "
                       "The rule changes – watch the banner.",
}
TASK_MATH_FORMS = {                    # the question shapes (ASCII minus: the font has no U+2212)
    "add": "{0} + {1}",
    "sub": "{0} - {1}",
    "mul": "{0} × {1}",
    "add_mul": "{0} + {1} × {2}",
    "sub_mul": "{0} - {1} × {2}",
}
TASK_MATH_SOLUTION = "{q} = {a}"
TASK_MATH_PROGRESS = "Question {n}/{total}"
TASK_MATH_TYPE_HINT = "Type the answer, Enter submits"
TASK_TIMING_PROGRESS = "Hits {n}/{total}"
TASK_TIMING_HINT = "SPACE"
TASK_AIM_PROGRESS = "Targets {n}/{total}"
TASK_AIM_HINT = "Click the targets"
TASK_SIGNAL_PROGRESS = "Prompts {n}/{total}"
TASK_SIGNAL_RULES = {                  # the banner (doc 08 §11)
    "arrow": "FOLLOW THE ARROW",
    "word": "READ THE WORD",
}
TASK_SIGNAL_WORDS = {"left": "LEFT", "up": "UP", "right": "RIGHT", "down": "DOWN"}
TASK_SIGNAL_HINT = "Arrow keys or WASD"
TASK_SIGNAL_SOLUTION = "{rule}: {dir}"

# The clue note & panel (doc 07 §2-§3, doc 12 C1). The header always names the 3 candidate rooms.
CLUE_HEADER = "The power: {rooms}"
CLUE_ROOMS_JOIN = ", "
CLUE_ROOMS_LAST = " or "
CLUE_BROWSE = "{id} · {style} · {n}/{total}  (<- / ->)"
CLUE_STYLE_NAMES = {                   # `clue browse` only (test mode)
    "walking_route": "walking route",
    "door_connections": "door connections",
    "position_chain": "position chain",
    "riddle": "riddle",
    "anagram": "anagram",
    "first_letter": "first-letter sentence",
    "acrostic": "acrostic",
    "numbers": "numbers",
    "geometry": "geometry",
}
RUMOR_DISMISS = "E or click"

# HUD / map labels.
HUD_NO_ROOM = "-"
HUD_MELEE_KEY = "Q"
HUD_OVERHEAT = "OVERHEAT"               # Laser heat bar while it drains (doc 12 C5)
HUD_BATTERY = "{kj} kJ"                 # Saber battery (doc 12 C5)
HUD_BATTERY_EMPTY = "0 kJ – hilt"
FULLMAP_TITLE = "Mansion"


def room_list(names) -> str:
    """("Library", "Taxidermy Room", "Master Bedroom") -> "Library, Taxidermy Room or Master Bedroom"."""
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return CLUE_ROOMS_JOIN.join(names[:-1]) + CLUE_ROOMS_LAST + names[-1]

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
    if "weapon" in args:                       # a weapon key -> its name ("ray_gun" -> "Ray Gun")
        values["weapon"] = WEAPON_NAMES.get(args["weapon"], args["weapon"])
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
