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
Keys of later slices (added with their features): F2 performance (slice 5).
"""

SCENARIOS = {
    "sandbox": {
        "name": "Sandbox",
        "about": "Default for trying things: Easy, Music Room, no rounds, power off.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            # The player starts in the Music Room. 200 coins arrive with the wallet (slice 4): "coins 200".
        ],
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
