"""Presentation parts and slides (slice 25, reworked 2026-11-29). Edit freely: the night before is fine, no rebuild.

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
        seed        a whole number (the same seed + the same setup = the same slide every time), or "random"
                    (a new match every load: e.g. the power switch lands in another room)
        setup       console command lines, run in order (a bad line: the slide doesn't load and says why)
        waves       (optional) groups of command lines, run in turn: the first at once, then one every
                    wave_every game seconds (A, B, A, B...). A wave due while PRESENT_WAVE_CAP (balance.py)
                    creatures are alive is skipped. Console: 'waves off' / 'waves on' / 'waves now'.
        wave_every  (optional) seconds between waves (default PRESENT_WAVE_EVERY in balance.py, 15)
        scenario    (optional) a scenario id from dev/scenarios.py: its setup runs first, then this setup;
                    difficulty / seed then default to the scenario's
ALWAYS: lines every slide ends with (buddha: your HP never drops below 1).

Handy console lines while presenting: 'up' (the weapon in your hands one upgrade level up, free; 'up max',
'up u0'), 'round <n>', 'coins <n>', 'waves off', 'perk <key>', 'weapon <key> slot=<n>', 'tp switch'.
"""

_SEED = 1042
_COINS = "coins 3141592"                       # every slide but Free play

# The Garden fights: you on the middle-left, the creatures come from the middle-right (28 tiles: the screen's edge).
_YOU = "tp 158 58"
_THEM = "at=186,58"


def _fight(name, guns, melee, wave_a, wave_b, tier=None):
    """A weapons + creatures slide: the guns in slots 1-3 (+1 Weapon Slot when there are 3), the melee weapon,
    infinite ammo (infammo off to show reloads), waves A / B every 15 s from the right. `tier`: the creatures' round
    tier (1-4: hidden HP / damage scaling, 3 = rounds 11-15); None = tier 1."""
    setup = [_COINS, "power on instant=on"]
    if len(guns) > 2:
        setup.append("perk weapon_slot")
    setup += [f"weapon {g} slot={i}" for i, g in enumerate(guns, 1)]
    setup += [f"melee {melee}", "select 1", "infammo on", _YOU]
    return {"name": name, "difficulty": "easy", "seed": _SEED, "setup": setup,
            "waves": [[f"spawn {c} {_THEM}{f' tier={tier}' if tier else ''}" for c in wave]
                      for wave in (wave_a, wave_b)]}


def _perk(name, station, extra=()):
    """Next to the perk's station with the power on and plenty of coins: E opens it, buy it live. `extra`: more setup
    lines (run before the teleport)."""
    return {"name": name, "difficulty": "easy", "seed": _SEED, "setup": [
        _COINS, "power on instant=on", *extra, f"tp #{station}",
    ]}


def _tasks(name, difficulty):
    """A random switch room every load, all 4 tasks offered; finishing one turns the lights on."""
    return {"name": name, "difficulty": difficulty, "seed": "random", "setup": [
        _COINS, "power offer all", "tp switch",
    ]}


PARTS = [
    {"name": "Play", "slides": [
        {"name": "Free play", "difficulty": "easy", "seed": _SEED, "setup": [
            "round 1",                             # normal coins; 'round <n>' in the console to jump
        ]},
        {"name": "Tour", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "door all open",
            "gate all open",
            "perk speed",
            "melee knife u3",                      # light feet: faster while the knife is in your hands
            "select q",
            "cam zoom 0.6",
        ]},
    ]},
    {"name": "Weapons & Creatures", "slides": [
        _fight("Pistol, Laser, Knife", ["pistol", "laser"], "knife",
               ["zombie 2", "skeleton 2"],
               ["spider 2", "web_spider 2", "translucent_spider 2"]),
        _fight("Rifle, Rainbow, Slime, Saber", ["rifle", "rainbow", "slime_gun"], "saber",
               ["bat 10", "tank"],
               ["bomb_skeleton 3", "tank"]),
        _fight("Sniper, Ray Gun, Shotgun, Hammer", ["sniper", "ray_gun", "shotgun"], "hammer",
               ["volatile_bomber 5", "splasher 5"],
               ["zigzag_bat 8", "poison_zombie 6"], tier=3),
        _fight("Pulse, Boomerang, Charge, Hammer", ["pulse_cannon", "boomerang", "tech_charge"], "hammer",
               ["carrier_zombie 4", "baby_zombie 8"],
               ["hound 7"]),
        {"name": "Lineup", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "ai off",
            "labels on",
            "tp 175 69",                           # below the lineup, the camera centered on it
            "cam zoom 0.8",
            "spawn zombie at=160,58",
            "spawn zombie shield at=166,58",
            "spawn poison_zombie at=172,58",
            "spawn carrier_zombie at=178,58",
            "spawn baby_zombie at=184,58",
            "spawn spider at=160,62",
            "spawn web_spider at=166,62",
            "spawn translucent_spider at=172,62",
            "spawn hound at=178,62",
            "spawn splasher at=184,62",
            "spawn skeleton at=160,66",
            "spawn bomb_skeleton at=166,66",
            "spawn volatile_bomber at=172,66",
            "spawn bat at=178,66",
            "spawn zigzag_bat at=184,66",
            "spawn tank at=190,62",
            "anim walk all",
        ]},
    ]},
    {"name": "Perks", "slides": [
        _perk("Quick Fire", 30),
        _perk("Speed", 38),
        _perk("More HP", 58),
        _perk("+1 Weapon Slot", 57),
        _perk("Golden Bullets", 45),
        _perk("Slow Bullets", 117),
        _perk("+1 Perk Slot", 49),
        _perk("Energy Shield", 119),
        _perk("Heaven's TP", 118),
        _perk("Fast Hands", 65, ["weapon rainbow slot=1", "weapon rifle u1 slot=2", "select 1"]),
        _perk("Sacrifice of Arms", 66),
        _perk("Barricadman", 31),
        _perk("Bob the Builder?", 116),
    ]},
    {"name": "Power", "slides": [
        {"name": "Notes", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            'door "music-dining" open',
            "clue showcase dining",                # a note on every Dining Room spot, each with its own text
            "tp dining",
        ]},
        _tasks("Easy tasks", "easy"),
        _tasks("Hard tasks", "hard"),
    ]},
    {"name": "Machines", "slides": [
        {"name": "Upgrade Machine", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "tp 356.5 64.2",                       # the Kitchen, next to the forge: E
        ]},
        {"name": "Dragon's Wrath", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "gate all open",
            "tp 235.5 93.2",                       # the Ballroom, next to the bronze dragon: E
            "ai off",                              # the crowd stands round you until the fire ring
            "spawn zombie 8 at=ring:6",
            "spawn zombie 3 shield at=ring:9",
            "spawn zombie 2 at=ring:16",
        ]},
        {"name": "Rota Fortunae", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "tp 7.2 158.5",                        # the Alchemy Lab, next to the wheel: E
        ]},
    ]},
    {"name": "Boss", "slides": [
        {"name": "Round 10: Brood Mother", "difficulty": "easy", "seed": _SEED, "setup": [
            _COINS,
            "power on instant=on",
            "perk quick_fire",
            "armor weak",
            "weapon rifle u3 slot=1",
            "weapon pulse_cannon u3 slot=2",
            "melee hammer u3",
            "select 1",
            "tp 256 110.5",                        # by the Ballroom gate: walk in 3 tiles when it opens
            "round 10",
        ]},
    ]},
]

ALWAYS = [
    "god off",
    "buddha on",
]
