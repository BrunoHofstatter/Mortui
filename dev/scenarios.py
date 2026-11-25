"""Dev data: scenarios (doc 13 §5) and dev keys (doc 13 §4).

Loaded by path (mortui/core/loader.py), like balance.py. In the exe it sits next to Mortui.exe as plain
text, so scenarios and key bindings can be changed without rebuilding. `reload scenarios` reads it again;
F9 / `scenario reset` then loads the current scenario with its new setup.

SCENARIOS: id -> a short header + an ordered list of console command lines (no second format).
    name, about      shown in `scenario list`
    difficulty, seed used to build the match (before any command runs); --seed / --difficulty override
    setup            console command lines, run in order. Every line is checked first: one bad line and
                     nothing runs. Use room names and map object ids (#49), not raw tile coordinates.
    overlays         (optional) overlays turned on after loading
Rounds never run on their own: nothing spawns until a `round <n>` line (slice 7).

DEV_KEYS: key name -> command line (any console command line, `;` allowed).
Key names are pygame / SDL key names ("F5", "Page Up", "K"); add "shift+" / "ctrl+" / "alt+" in front
for a modifier. `~` and F1 always open the console and can't be rebound.
"""

SCENARIOS = {
    "sandbox": {
        "name": "Sandbox",
        "about": "Default for trying things: Easy, Music Room, no rounds, power off, 200 coins.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            # The player starts in the Music Room with STARTING_COINS (200), Pistol and Knife.
        ],
    },
    "lane": {
        "name": "Firing lane",
        "about": "Slice 4: 100-HP target east (4 pistol hits = 12.5 x4), infinite pinned target NE (burst 125), "
                 "close knife target SE, line of 5 north, and distance markers (1.8 / 2.7 / 5 / 8).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "dummy hp=100 dist=5 angle=0",           # east: 4 pistol hits -> kill, coins 12.5 x4 = 50
            "dummy hp=inf dist=5 angle=330 pin=on",  # NE: empty a mag -> burst DPS 125
            "dummy hp=100 dist=1.2 angle=35",        # SE: inside knife reach (1.6)
            "dummy 5 dist=3 angle=270",              # north: a line of 5 (pierce / crowd)
            "dummy hp=100 dist=1.8 angle=155",       # SW..S: doc 13 §14 distance markers
            "dummy hp=100 dist=2.7 angle=180",
            "dummy hp=100 dist=5 angle=200",
            "dummy hp=100 dist=8 angle=90",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "lane_burst": {
        "name": "Lane burst (Pistol)",
        "about": "Fires a full Pistol magazine into an infinite-HP dummy (checks burst DPS 125, tracers, sparks).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "dummy hp=inf dist=5 angle=0 pin=on",
            "aim 290 110",
            "trigger on",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "lane_knife": {
        "name": "Lane knife",
        "about": "Swings the Knife at close dummies (checks arc, hit delay, knockback, coins, cooldown).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "dummy hp=100 dist=1.2 angle=335",
            "dummy hp=100 dist=1.2 angle=25",
            "aim 290 110",
            "select q",
            "trigger spam",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "player": {
        "name": "Player",
        "about": "Slice 3: walk and sprint round the Music Room furniture; collision circles on (F3).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player on",
        ],
        "overlays": ["hitboxes"],
    },
    "player_slide": {
        "name": "Player slide",
        "about": "Sprints diagonally into the Music Room wall at 4x after a 2 s frame spike: must slide, never "
                 "stick or pass through ('player inside a wall' is an error).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "tp 284 96",              # against the Music Room's top wall
            "timescale 4",
            "aim 300 95",
            "walk 1 -1 sprint",       # into the wall at an angle: slides right into the corner
            "spike 2",                # the first frame takes 2 s (capped): must not pass the wall
        ],
        "overlays": ["hitboxes"],
    },
    "player_hits": {
        "name": "Player hits",
        "about": "damage 6 (14 HP, 3.5 hearts), a second hit inside the invulnerability (blocked); regen at 10 s.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "damage 6 from=e",
            "damage 6",
        ],
        "overlays": ["hitboxes"],
    },
    "player_armor": {
        "name": "Player armor",
        "about": "Full strong armor: damage 10 -> 4 (60% blocked). Then try 'damage 10 pierce=0.5' (30%).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "armor strong",
            "damage 10",
            "timescale 4",
        ],
    },
    "zombies": {
        "name": "Zombies",
        "about": "Slice 5: 10 Zombies in a ring around you in the Music Room. Kite them round the piano; step "
                 "back during a wind-up (orange glow) to dodge. F2 performance, middle click inspects.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "spawn zombie 10 at=ring:8",
        ],
        "overlays": ["ai"],
    },
    "zombie_dodge": {
        "name": "Zombie dodge",
        "about": "One Zombie starts its wind-up at 1 tile; the player walks away at once: the hit must miss "
                 "('attack missed: dodged' in the log, HP stays 20).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "tp 276 110",
            "spawn zombie at=278.4,110",
            "walk -1 0",
        ],
        "overlays": ["ai", "hitboxes"],
    },
    "zombie_flow": {
        "name": "Zombie flow",
        "about": "Zombies on the far side of the piano and the Music Room furniture must walk round them to "
                 "you (flow field arrows on, zoomed out).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 293 110",
            "spawn zombie 4 at=304,105",
            "spawn zombie 4 at=262,122",
            "cam zoom 0.75",
        ],
        "overlays": ["flow", "ai"],
    },
    "cap26": {
        "name": "Cap 26",
        "about": "26 Zombies alive (the normal cap) crowding you in the Music Room, god on, F2 on, `perf log` "
                 "writing frame times to the log file: frame time at the normal cap (doc 13 §14). F10 to measure "
                 "with every diagnostic hidden (the log keeps the numbers).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "spawn zombie 26 at=ring:14",
            "perf on",
            "perf log on",
        ],
    },
    "perf_fullmap": {
        "name": "Perf full map",
        "about": "Every door open, 26 Zombies, the player teleported through all 11 rooms (a full-map field "
                 "rebuild each time); `bench flow route` + `perf log` write wall-clock times to the log file.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "door all open",
            "god on",
            "spawn zombie 26 at=ring:10",
            "bench flow route",
            "perf on",
            "perf log on",
            "hideall on",
            "tour all every=1",
        ],
    },
    "lineup": {
        "name": "Lineup",
        "about": "Every creature key in a row in the Music Room, AI off: Zombie rig, the 14 stand-ins with their "
                 "hitbox sizes. Try 'anim windup all', 'anim dying all', 'anim off all'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "ai off",
            "spawn zombie at=260,101",
            "spawn poison_zombie at=266,101",
            "spawn carrier_zombie at=272,101",
            "spawn baby_zombie at=278,101",
            "spawn spider at=284,101",
            "spawn web_spider at=260,107",
            "spawn translucent_spider at=266,107",
            "spawn tank at=272,107",
            "spawn skeleton at=278,107",
            "spawn splasher at=284,107",
            "spawn bomb_skeleton at=260,119",
            "spawn volatile_bomber at=266,119",
            "spawn bat at=272,119",
            "spawn zigzag_bat at=278,119",
            "spawn hound at=284,119",
            "anim walk all",
        ],
        "overlays": ["hitboxes"],
    },
    "map_check": {
        "name": "Map check",
        "about": "Tile kinds and map objects with their #id, zoomed out over the Music Room.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "cam zoom 0.5",
        ],
        "overlays": ["tiles", "objects"],
    },
}

DEV_KEYS = {
    "F2": "perf",                   # performance overlay (stays visible under F10)
    "F3": "overlay hitboxes",       # collision circles, interact radius
    "F4": "panels",                 # panels on / off
    "F5": "reload balance",
    "F6": "timescale next",         # 1x -> 0.25x -> 0.1x -> 1x
    "F7": "freeze",
    "F8": "step",                   # one tick while frozen
    "F9": "scenario reset",         # load the scenario again from scratch
    "F10": "hideall",               # hide every diagnostic: see exactly what the player sees
    "F12": "shot",                  # screenshot to dev/screens/
}
