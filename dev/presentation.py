"""Presentation parts and slides (slice 25). Edit freely: the night before is fine, no rebuild needed.

Loaded by path like dev/scenarios.py. In the exe this file sits next to Mortui.exe (dist/Mortui/dev/presentation.py)
and that copy is the one used: change it, restart the game (or 'reload presentation' in the console), done.

How it works (main menu -> Presentation):
    the part list  ->  click a part  ->  its slide list  ->  click a slide  ->  the slide plays
    in a slide:  PageDown / PageUp or the small buttons at the top = next / previous slide of the part,
                 Backspace = load the slide again, Esc = back to the slide list.
Every slide starts a FRESH match (nothing from the slide before survives), then runs its setup lines, then the
ALWAYS lines. Setup lines are ordinary console commands (type 'help' in the console, ~).

PARTS: a list of parts, shown in this order on the part list (you can open them in any order).
    name     the button text
    slides   a list of slides, in their PageDown order:
        name        the button text
        difficulty  "easy" or "hard"
        seed        a whole number: the same seed + the same setup = the same slide every time
        setup       console command lines, run in order (a bad line: the slide doesn't load and says why)
        scenario    (optional) a scenario id from dev/scenarios.py: its setup runs first, then this setup;
                    difficulty / seed then default to the scenario's
ALWAYS: lines every slide ends with (buddha: your HP never drops below 1).
"""

_SEED = 1042

# A few creatures for the weapon slides (one group per slide).
_TARGETS = [
    "infammo on",
    "spawn zombie 8 at=ring:10",
    "spawn zombie 2 shield at=ring:13",
    "spawn tank at=ring:15",
]

PARTS = [
    {"name": "Rounds", "slides": [
        {"name": "Round 1", "difficulty": "easy", "seed": _SEED, "setup": [
            "round 1",
        ]},
        {"name": "Round 3: doors, armor, chest", "difficulty": "easy", "seed": _SEED, "setup": [
            "coins 5000",
            "chest active music",
            "round 3",
        ]},
        {"name": "Round 6: real coins", "difficulty": "easy", "seed": _SEED, "setup": [
            "coins 4968",                      # doc 11: what an Easy player has after round 6
            "chest active music",
            "power room library",
            "round 6",
        ]},
        {"name": "Round 9: all mixed", "difficulty": "easy", "seed": _SEED, "setup": [
            "coins 3000",
            "armor weak",
            "weapon rifle u1 slot=2",
            "round 9",
        ]},
        {"name": "Hard round 13: bats", "difficulty": "hard", "seed": _SEED, "setup": [
            "tp kitchen",
            "armor strong",
            "weapon shotgun u2 slot=1",
            "weapon rifle u2 slot=2",
            "round 13",
        ]},
    ]},
    {"name": "Creatures", "slides": [
        {"name": "Zombies", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn zombie 6 at=ring:9",
            "spawn zombie 2 shield at=ring:12",
        ]},
        {"name": "Spiders", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn spider 3 at=ring:9",
            "spawn web_spider 3 at=ring:11",
            "spawn translucent_spider 2 at=ring:13",
        ]},
        {"name": "Skeletons", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn skeleton 3 at=ring:12",
        ]},
        {"name": "Bomb Skeletons", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn bomb_skeleton 3 at=ring:10",
            "spawn volatile_bomber 2 at=ring:13",
        ]},
        {"name": "Bats", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn bat 6 at=ring:12",
            "spawn zigzag_bat 6 at=ring:15",
        ]},
        {"name": "Tanks", "difficulty": "easy", "seed": _SEED, "setup": [
            "infammo on",
            "spawn tank 2 at=ring:10",
        ]},
        {"name": "Lineup", "difficulty": "easy", "seed": _SEED, "setup": [
            "ai off",
            "labels on",
            "spawn zombie at=262,101",
            "spawn zombie shield at=268,101",
            "spawn spider at=274,101",
            "spawn web_spider at=280,101",
            "spawn translucent_spider at=286,101",
            "spawn skeleton at=262,119",
            "spawn bomb_skeleton at=268,119",
            "spawn volatile_bomber at=274,119",
            "spawn bat at=280,119",
            "spawn zigzag_bat at=286,119",
            "spawn tank at=293,110",
            "anim walk all",
        ]},
    ]},
    {"name": "Weapons", "slides": [
        {"name": "Pistol, Shotgun, Knife", "difficulty": "easy", "seed": _SEED, "setup": [
            "weapon shotgun slot=2",
            "select 1",
        ] + _TARGETS},
        {"name": "Sniper, Ray Gun, Hammer", "difficulty": "easy", "seed": _SEED, "setup": [
            "weapon sniper slot=1",
            "weapon ray_gun slot=2",
            "melee hammer",
            "select 1",
        ] + _TARGETS},
        {"name": "Rifle, Rainbow, Saber", "difficulty": "easy", "seed": _SEED, "setup": [
            "weapon rifle slot=1",
            "weapon rainbow slot=2",
            "melee saber",
            "select 1",
        ] + _TARGETS},
        {"name": "Upgraded: Pistol, Laser, Knife", "difficulty": "easy", "seed": _SEED, "setup": [
            "weapon pistol u3 slot=1",
            "weapon laser slot=2",
            "melee knife u3",
            "select 1",
        ] + _TARGETS},
    ]},
    {"name": "Perks", "slides": [
        {"name": "Quick Fire", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk quick_fire",
            "dummy hp=inf dist=5 angle=0 pin=on",
            "aim angle 0",
        ]},
        {"name": "Speed", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk speed",
            "spawn zombie 10 at=ring:8",
        ]},
        {"name": "More HP", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk more_hp",
            "spawn zombie 4 at=ring:6",
        ]},
        {"name": "Golden Bullets", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk golden_bullets",
            "infammo on",
            "dummy hp=20 dist=3 angle=0",
            "dummy hp=20 dist=3 angle=180 coin=0.4",
            "aim angle 0",
        ]},
        {"name": "Slow Bullets", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk slow_bullets",
            "infammo on",
            "tp 262 98",
            "spawn zombie 4 at=275,98",
            "aim angle 0",
        ]},
        {"name": "+1 Perk Slot", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "coins 20000",
            "perk perk_slot",
            "perk speed",
            "perk more_hp",
            "tp 264 121.6",                    # at the Quick Fire station: buy a 4th perk, no replace screen
            "aim 264 118",
        ]},
        {"name": "Fast Hands", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk fast_hands",
            "weapon rainbow slot=2",
            "select 1",
            "spawn zombie 8 at=ring:10",
        ]},
        {"name": "Barricadman", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "perk barricadman",
            "planks #15 break",                # the Music Room's east barricade, all planks down: hold E
            "tp 309 110",
            "aim 312 110",
        ]},
    ]},
    {"name": "Power", "slides": [
        {"name": "Notes", "difficulty": "easy", "seed": _SEED, "setup": [
            'door "music-dining" open',
            "clue showcase dining",            # a note on every Dining Room spot, each with its own text
            "tp dining",
        ]},
        {"name": "Switch, task, lights", "difficulty": "easy", "seed": _SEED, "setup": [
            "coins 875",
            "power room library",
            "tp 124.3 91",                     # next to the Library's switch: E
            "aim 121.5 91",
        ]},
        {"name": "Task: Timing Bar", "difficulty": "easy", "seed": _SEED, "setup": [
            "power room library",
            "tp 124.3 91",
            "task timing_bar easy",
        ]},
        {"name": "Task: Aim Test", "difficulty": "easy", "seed": _SEED, "setup": [
            "power room library",
            "tp 124.3 91",
            "task aim_test easy",
        ]},
        {"name": "Task: Quick Math", "difficulty": "easy", "seed": _SEED, "setup": [
            "power room library",
            "tp 124.3 91",
            "task quick_math easy",
        ]},
        {"name": "Task: Signal Conflict", "difficulty": "easy", "seed": _SEED, "setup": [
            "power room library",
            "tp 124.3 91",
            "task signal_conflict easy",
        ]},
        {"name": "Power off", "difficulty": "easy", "seed": _SEED, "setup": [
            "door #5 open",
            "tp #5",                           # the Dining Room / Garden doorway: both rooms in view
            "cam zoom 0.7",
        ]},
        {"name": "Power on", "difficulty": "easy", "seed": _SEED, "setup": [
            "door #5 open",
            "tp #5",
            "cam zoom 0.7",
            "power on",                        # the real light wave from the switch room
        ]},
    ]},
    {"name": "Machines", "slides": [
        {"name": "Upgrade Machine", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "coins 10000",
            "tp 356.5 64.2",                   # the Kitchen, next to the forge: E
            "aim 356.5 60",
        ]},
        {"name": "Dragon's Wrath", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "coins 10000",
            "gate all open",
            "tp 235.5 93.2",                   # the Ballroom, next to the bronze dragon: E
            "aim 235.5 90",
            "ai off",                          # the crowd stands round you until the fire ring
            "spawn zombie 8 at=ring:6",
            "spawn zombie 3 shield at=ring:9",
            "spawn zombie 2 at=ring:16",
        ]},
        {"name": "Rota Fortunae", "difficulty": "easy", "seed": _SEED, "setup": [
            "power on instant=on",
            "coins 10000",
            "tp 7.2 158.5",                    # the Alchemy Lab, next to the wheel: E
            "aim 4.5 158.5",
        ]},
    ]},
    {"name": "Boss", "slides": [
        {"name": "Round 10: Brood Mother", "difficulty": "easy", "seed": _SEED, "setup": [
            "coins 2000",
            "armor weak",
            "weapon shotgun u2 slot=1",
            "weapon ray_gun u1 slot=2",
            "melee hammer",
            "tp 256 110.5",                    # by the Ballroom gate: walk in 3 tiles when it opens
            "aim 240 110.5",
            "round 10",
        ]},
    ]},
]

ALWAYS = [
    "god off",
    "buddha on",
]
