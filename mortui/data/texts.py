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

# Interaction prompts (doc 12b §4): bottom-center, UI font. Keyed by what systems/interact.py says.
PROMPTS = {
    "repair": "Hold E – Repair",
    "cant_repair": "Can't repair now",
}

# Refusals (doc 12b §7): short red text where the prompt is, REFUSAL_TIME s.
REFUSALS = {
    "cant_repair": "Can't repair now",
}
