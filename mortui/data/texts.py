"""Every player-facing text (doc 12b). UI code never types text itself; it reads it from here.

Started early (slice 0) with the game title; grown by every slice that shows text (plan §2.5).
Note: Oswald has no Unicode arrow glyphs; use plain ASCII `->` when needed.
"""

GAME_TITLE = "Mortui"

# Main menu (doc 12 D1, slice 24). Slice 25 adds Presentation.
MENU_PLAY = "Play"
MENU_PRESENTATION = "Presentation"
MENU_SETTINGS = "Settings"
MENU_CONTROLS = "Controls"
MENU_QUIT = "Quit"
MENU_BACK = "Back"
MENU_PLAY_TITLE = "Choose difficulty"
MENU_PLAY_EASY = "Easy"
MENU_PLAY_HARD = "Hard"

# Presentation (slice 25): the part list and a part's slide list (part and slide names come from dev/presentation.py)
PRESENT_TITLE = "Presentation"
PRESENT_EMPTY = "No parts in dev/presentation.py"
PRESENT_PROBLEMS = "{n} problem(s) in dev/presentation.py: open the console (~) to read them"
PRESENT_SLIDE_FAILED = "That slide didn't load: {error}"

# Settings (doc 12 D4). Keyed like balance.SETTINGS.
SETTINGS_TITLE = "Settings"
SETTING_LABELS = {
    "volume_master": "Master volume",
    "volume_music": "Music volume",
    "volume_sfx": "Effects volume",
    "fullscreen": "Display",
    "hints": "Hints",
    "shake": "Screen shake",
    "fps": "FPS counter",
}
SETTING_ON = "On"
SETTING_OFF = "Off"
SETTING_VALUES = {"fullscreen": {True: "Fullscreen", False: "Window"}}   # toggles with their own words
SETTING_PERCENT = "{n}%"
FPS_COUNTER = "{n} FPS"

# Controls page (doc 12 D1: the controls list only, doc 00 §2). (action, input), top to bottom.
CONTROLS_TITLE = "Controls"
CONTROLS = (
    ("Move", "W A S D"),
    ("Aim", "Mouse"),
    ("Shoot / swing", "Left click (hold for automatic guns)"),
    ("Sprint", "Hold Shift"),
    ("Reload", "R"),
    ("Interact", "E (hold to repair, press to buy / open / read)"),
    ("Weapon slots", "1 / 2 / 3"),
    ("Melee weapon", "Q (Q again: back to the last gun)"),
    ("Cycle guns", "Mouse wheel (guns only, not melee)"),
    ("Expand minimap", "Hold Tab"),
    ("Weapon right-click actions", "Right click (only for the weapon you're holding)"),
    ("Dispose rolled weapon", "F (at the lucky chest, while a rolled weapon waits)"),
    ("Clue panel", "C (after picking up the clue note)"),
    ("Perk keys", "T (Heaven's TP), B (Bob the Builder?), only with those perks"),
    ("Pause menu", "Esc"),
)

DIFFICULTY_NAMES = {
    "easy": "Easy",
    "hard": "Hard",
}

# Pause menu (doc 12 D2 step 3).
PAUSE_TITLE = "Paused"
PAUSE_RESUME = "Resume"
PAUSE_SETTINGS = "Settings"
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
    "slime_gun": "Slime Gun",
    "pulse_cannon": "Pulse Cannon",
    "ray_gun": "Ray Gun",
    "laser": "Laser Pistol",
    "tech_charge": "Tech Charge",
    "boomerang": "Robotic Boomerang",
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
    "perk": "Press E – {perk}: {price}",
    "perk_owned": "Press E – {perk}: Owned",
    "perk_soon": "Press E – {perk}: Coming soon",
    "perk_no_power": "Needs power",
    "upgrade": "Press E – Upgrade Machine",
    "specialis": "Press E – Specialis",
    "rota": "Press E – Rota Fortunae",
    "rota_spinning": "The wheel is still spinning.",
    "machine_no_power": "Needs power",
}

# Refusals (doc 12b §7): short red text where the prompt is, REFUSAL_TIME s.
REFUSALS = {
    "cant_repair": "Can't repair now",
    "no_coins": "Not enough coins (you're poor)",
    "armor_better": "Already wearing better",
    "chest_locked": "The lucky chest is in the {room}.",
    "hold_gun": "Hold a gun to replace it.",
    "needs_power": "Needs power",
    "perk_owned": "Already owned",
    "perk_soon": "Coming soon",
    "wheel_spinning": "The wheel is still spinning.",
    "wrath_used": "Used this round",
    "ammo_full": "Ammo already full",
    "heaven_closed": "i cant let you do that right now, sorry :(",    # Heaven's TP during the Round 10 fight (slice 35)
}

# Boss health bar names (doc 12 C1: the boss's name in the title font above the bar; doc 12 B4).
BOSS_NAMES = {
    "spider_queen": "The Brood Mother",
    "bloblous_blob": "The Cobalt Cell",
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

# Perks (doc 09 §2, doc 12b §3): names and station descriptions (words only, the joke perk sounds honest).
PERK_NAMES = {
    "quick_fire": "Quick Fire",
    "speed": "Speed",
    "more_hp": "More HP",
    "weapon_slot": "+1 Weapon Slot",
    "golden_bullets": "Golden Bullets",
    "slow_bullets": "Slow Bullets",
    "perk_slot": "+1 Perk Slot",
    "energy_shield": "Energy Shield",
    "heavens_tp": "Heaven's TP",
    "fast_hands": "Fast Hands",
    "sacrifice_of_arms": "Sacrifice of Arms",
    "barricadman": "Barricadman",
    "bob_the_builder": "Bob the Builder?",
}
PERK_DESCRIPTIONS = {
    "quick_fire": "They just fire faster",
    "speed": "You can run around faster (pretty cool)",
    "more_hp": "More HP",
    "weapon_slot": "You can carry 3 guns!! 3! 3! (one more)",
    "golden_bullets": "Every once in a while, killing something gives COINS",
    "slow_bullets": "They get slow a little when hit",
    "perk_slot": "Gives you an extra perk slot",
    "energy_shield": "A little bubble that blocks one hit, then recharges",
    "heavens_tp": "Press T to tp to HEAVEN (Music room) - consumable",
    "fast_hands": "You reload faster, and swap weapons faster",
    "sacrifice_of_arms": "-1 weapon slot, but you deal more damage (insane)",
    "barricadman": "You become a man that repairs barricades faster and gets more coins",
    "bob_the_builder": "What does he even do? builds walls I guess?",
}
PERK_STATES = {                        # the station panel's status line (doc 12b §3)
    "owned": "Owned",
    "no_power": "Needs power",
    "soon": "Coming soon",
}
PERK_BUY = "Buy"
PERK_REPLACE = "Replace"
PERK_REPLACE_TITLE = "Your perk slots are full"
PERK_REPLACE_LINE = "Choose a perk to give up."
PERK_LOSE_GUN_WARN = "You'll lose your {weapon}."
PERK_SACRIFICE_TITLE = "Sacrifice of Arms"
PERK_SACRIFICE_DROP_LINE = "Choose the gun you give up. Its upgrades are lost."
PERK_SACRIFICE_KEEP_LINE = "Choose the one gun to keep. The other two are lost."
PERK_SACRIFICE_DROP_BTN = "Give up"
PERK_SACRIFICE_KEEP_BTN = "Keep"
SIDE_PANEL_HINT = "E buys · Esc closes"
SIDE_PANEL_REPLACE_HINT = "1 / 2 / 3 choose · E gives it up · Esc closes"
SIDE_PANEL_SACRIFICE_DROP_HINT = "1 / 2 / 3 choose · E gives it up · Esc cancels"
SIDE_PANEL_SACRIFICE_KEEP_HINT = "1 / 2 / 3 choose · E keeps it · Esc cancels"
GOLDEN_POPUP = "+{n}"                  # Golden Bullets lucky kill: the real bonus (doc 09 §3.5)
CRIT_POPUP = "CRIT"                    # Sniper U3 headshot pop-up (doc 12 B7: the only word over a hit)

# Weapon upgrades (doc 12b §2, doc 10 §2). The texts of every weapon (also the ones not built yet), U1 / U2 / U3.
# The second sentence of each line is the general upgrade.
UPGRADE_TEXTS = {
    "pistol": ("More damage, more ammo. (boring, I know)",
               "Double barrel: every click fires a second, weaker bullet. More damage, bigger magazine",
               "The second bullet hits as hard as the first. And more damage and ammo..."),
    "shotgun": ("More damage, more ammo. (yeah, just the same)",
                "More pellets in the same spread. More damage, bigger magazine",
                "Glancing stun: creatures grazed by only a pellet or two are stunned. And more damage and ammo..."),
    "sniper": ("More damage, more ammo. (classic)",
               "Pierces even more creatures in a line. More damage, bigger magazine",
               "Headshots: hit a creature dead center for a critical hit. And more damage and ammo..."),
    "rifle": ("More damage, more ammo. (has to be boring)",
              "Fires even faster. More damage, bigger magazine",
              "Lone target: extra damage the less creatures are nearby the one being hit. And more damage and ammo..."),
    "rainbow": ("More damage, more ammo. (lame)",
                "Slow trail: some bursts leave a rainbow trail that slows creatures. More damage, bigger magazine",
                "Speed trail: a second trail that makes you faster when you touch it. And more damage and ammo..."),
    "pulse_cannon": ("More damage, more ammo. (same thing?)",
                     "Charge: hold to fire a wave that reaches farther. More damage, bigger magazine",
                     "Recall: right click pulls the wave back for a second hit. And more damage and ammo..."),
    "ray_gun": ("More damage, more ammo. (omg again?)",
                "Rear shot: right click fires a weaker ray behind you. More damage, bigger magazine",
                "The rear shot hits at full strength. And more damage and ammo..."),
    "laser": ("More damage and more shots before it overheats",
              "Heat damage: the hotter it gets, the harder it hits. Hits harder, more shots before it overheats.",
              "Heat speed: the hotter it gets, the faster you move while holding it. Hits harder, more shots before "
              "it overheats."),
    "slime_gun": ("More damage, more ammo. (just the same)",
                  "Fire: shots that bounce first set creatures on fire. More bounces, hotter fire. More damage, bigger "
                  "magazine",
                  "Spreading fire: burning creatures set their neighbors on fire. And more damage and ammo..."),
    "tech_charge": ("More damage, more charges (yeah more ammo)",
                    "Mini charge: throw a second, smaller charge before you detonate. More damage, more charges",
                    "Double blast: every charge explodes twice. And more damage and charges..."),
    "boomerang": ("More damage (no ammo to increase)",
                  "Spin: right click while it's stopped to make it spin and shred what it touches. More damage",
                  "Vortex: the spin lasts longer and pulls creatures in. And more damage and damage..."),
    "knife": ("More damage and more knockback",
              "Light feet: you move faster while holding the knife. More damage, more knockback",
              "Stab: right click for a heavy stab. The creature bleeds until it dies. And more damage and "
              "am-knockback..."),
    "hammer": ("More damage and more knockback",
               "Full swing: hits all the way around you. More damage, more knockback",
               "Stun: everything you hit is stunned. And more damage and am-knockback..."),
    "saber": ("More damage and larger battery (basically more ammo)",
              "Block: right after a hit lands, attacks from the front are blocked. More damage, more kilo Joules",
              "Reflect: blocked attacks hit back the one who sent them, much harder. And more damage and battery..."),
}
# General-only text (plan §2.6): a U2 / U3 whose unique effect isn't built yet is still sold for its general part
# and says only that part (doc 12b §2 "Normal guns: ...Hits harder, bigger magazine.").
UPGRADE_GENERAL_ONLY = {
    "gun": ("Hits harder. More ammo.", "Hits harder, bigger magazine.", "Hits harder, more ammo."),
    "laser": ("Hits harder, more shots before it overheats.",) * 3,
    "tech_charge": ("Hits harder, more charges.",) * 3,
    "boomerang": ("Hits harder.",) * 3,
    "knife": ("Hits harder, more knockback.",) * 3,
    "hammer": ("Hits harder, more knockback.",) * 3,
    "saber": ("Hits harder, larger battery.",) * 3,
}
# Upgrade panel header (doc 12b §2): "Shotgun · Glancing stun"; U1 (and a U3 without its own name): "Upgrade I".
UPGRADE_NAMES = {
    "pistol": (None, "Double barrel", None),
    "shotgun": (None, "More pellets", "Glancing stun"),
    "sniper": (None, "Pierce", "Headshots"),
    "rifle": (None, "Faster fire", "Lone target"),
    "rainbow": (None, "Slow trail", "Speed trail"),
    "pulse_cannon": (None, "Charge", "Recall"),
    "ray_gun": (None, "Rear shot", None),
    "laser": (None, "Heat damage", "Heat speed"),
    "slime_gun": (None, "Fire", "Spreading fire"),
    "tech_charge": (None, "Mini charge", "Double blast"),
    "boomerang": (None, "Spin", "Vortex"),
    "knife": (None, "Light feet", "Stab"),
    "hammer": (None, "Full swing", "Stun"),
    "saber": (None, "Block", "Reflect"),
}
UPGRADE_HEADER = "{weapon} · {name}"
UPGRADE_TIER = "Upgrade {r}"            # Upgrade I / II / III
UPGRADE_TITLE = "Upgrade Machine"
UPGRADE_COUNT = "{n}/{top}"             # the weapon list: upgrades bought
UPGRADE_MAX = "MAX"
UPGRADE_BOUGHT = "Bought"
UPGRADE_BUY = "Buy"
UPGRADE_EMPTY_SLOT = "Empty"
UPGRADE_HINT = "1 / 2 / Q choose · E buys · Esc closes"

# The Specialis Machine (doc 10 §3, doc 12b §7). Words only.
SPECIALIS_TITLE = "Specialis"
SPECIALIS_CARDS = {
    "ammo": "Ammo refill",
    "wrath": "Dragon's Wrath",
}
SPECIALIS_DESCRIPTIONS = {
    "ammo": "Fills every gun you own, magazine and reserve, and recharges the saber. Like Max Ammo, but bought.",
    "wrath": "The dragon wakes: everything near you burns at once, even behind walls and planks. "
             "No coins for them. Bosses don't care. Once per round.",
}
SPECIALIS_STATES = {                    # a card's status line instead of its price
    "full": "Ammo already full",
    "used": "Used this round",
    "no_power": "Needs power",
}
SPECIALIS_NO_TARGETS = "No creatures nearby"
SPECIALIS_BUY = "Buy"
SPECIALIS_HINT = "1 / 2 choose · E buys · Esc closes"

# Rota Fortunae (doc 10 §4, doc 12b §7). The chances and payouts come from balance (the machine prints its odds).
ROTA_TITLE = "Rota Fortunae"
ROTA_WHEELS = {
    "even": "Even wheel",
    "lopsided": "Lopsided wheel",
}
ROTA_COLORS = {
    "red": "Red",
    "black": "Black",
}
ROTA_ODDS = "Chance {chance} · pays x{payout}"
ROTA_BET = "Bet"
ROTA_MAX = "Max"
ROTA_SPIN = "Spin"
ROTA_HINT = "1 / 2 wheel · 3 color · -/+ bet · Q max · E spins"
ROTA_SPINNING = "{bet} on {color}"
ROTA_WIN = "+{n}"
ROTA_LOSE = "-{n}"                      # ASCII minus: the UI font has no U+2212
ROTA_LANDED = "{color}!"
ROTA_MIX = "{red} / {black}"            # a wheel's red / black segments (from balance)
ROTA_COLOR_KEY = "3"
ROTA_MINUS = "-"
ROTA_PLUS = "+"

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
    if "perk" in args:                         # a perk key -> its name ("perk_slot" -> "+1 Perk Slot")
        values["perk"] = PERK_NAMES.get(args["perk"], args["perk"])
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
