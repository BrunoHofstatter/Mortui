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
Rounds never run on their own in test mode: nothing spawns until a `round <n>` line (slice 7).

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
    "c4_lane": {
        "name": "Tech Charge lane",
        "about": "Slice 33 (doc 05 §3, §6.3): U3 Tech Charge throws a full charge and a mini charge (hand switches to "
                 "the detonator), detonates twice (double blast) with a Volatile chain and a pillar-shielded target.",
        "difficulty": "easy", "seed": 1042,
        "setup": [
            "god on", "ai off", "tp 268 108", "power on instant=on", "weapon tech_charge u3",
            "dummy hp=1000 at=275,108 pin=on", "dummy hp=1000 at=277,108 pin=on",
            "spawn zombie shield at=275,106.5", "spawn volatile_bomber at=275,109.5",
            "panel player off", "panel weapons on",
            "aim 275 108",
            "after 0.4 click",
            "after 1.1 aim 271 108",
            "after 1.2 click",
            "after 2.0 click right",
            "after 2.7 click right",
        ],
        "overlays": ["shots"],
    },
    "boomerang_lane": {
        "name": "Robotic Boomerang lane",
        "about": "Slice 34 (doc 05 §3, §6.3): U3 Robotic Boomerang pierces a line of targets, parks, triggers the "
                 "3-tile amber Vortex spin (pulling nearby Zombies in and shredding them), then recalls back through.",
        "difficulty": "easy", "seed": 1042,
        "setup": [
            "god on", "ai off", "tp 262 108", "power on instant=on", "weapon boomerang u3",
            "dummy 3 hp=1000 dist=3 angle=0 gap=2.5 pin=on",
            "spawn zombie at=273.5,105.6", "spawn zombie at=273.5,110.4",
            "panel player off", "panel weapons on",
            "aim angle 0",
            "after 0.4 click",
            "after 1.35 click right",
            "after 2.8 click",
        ],
        "overlays": ["shots"],
    },
    "slime_lane": {
        "name": "Slime Gun bank shot",
        "about": "Shoot west into the wall. The ball bounces past you, ignites the east target and spreads once.",
        "difficulty": "easy", "seed": 1042,
        "setup": ["tp 257 108", "power on instant=on", "weapon slime_gun u3", "aim angle 180",
                  "dummy hp=500 at=261,108 pin=on", "dummy hp=500 at=261,110 pin=on",
                  "dummy hp=500 at=261,112 pin=on", "panel player off", "panel weapons on",
                  "after 0.6 click"],
        "overlays": ["shots"],
    },
    "pulse_lane": {
        "name": "Pulse Cannon lane",
        "about": "U3 charges for one second, fires through the lane, then recalls the wave.",
        "difficulty": "easy", "seed": 1042,
        "setup": ["tp 275 108", "power on instant=on", "weapon pulse_cannon u3", "aim angle 180",
                  "dummy 3 hp=1000 dist=3 angle=180 gap=2 pin=on", "panel weapons on",
                  "after 0.6 trigger on", "after 1.7 trigger off", "after 2.7 click right"],
        "overlays": ["shots"],
    },
    "lane": {
        "name": "Firing lane",
        "about": "Slices 4/15/16: 100-HP target east (4 pistol hits = 12.5 x4), infinite pinned target NE (burst "
                 "DPS of any gun), close melee target SE, a line of 5 north (Sniper pierce 1, Ray Gun all), a crowd "
                 "south, and Shotgun distance markers 1.2 / 1.8 / 2.7 / 5 / 8 tiles from your center (doc 05 §5.2). "
                 "Try each weapon: 'weapon shotgun|sniper|rifle|rainbow|ray_gun|laser', 'melee hammer|saber'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "dummy hp=100 dist=5 angle=0",           # east: 4 pistol hits -> kill, coins 12.5 x4 = 50
            "dummy hp=inf dist=5 angle=330 pin=on",  # NE: empty a mag -> burst DPS (Pistol 125, Rifle 200 ...)
            "dummy hp=100 dist=1.2 angle=35",        # SE: inside knife / saber reach (1.6)
            "dummy 5 dist=3 angle=270",              # north: a line of 5 (pierce / crowd)
            "dummy hp=100 dist=4 angle=95",          # south: a crowd of 4
            "dummy hp=100 dist=4 angle=110",
            "dummy hp=100 dist=5.8 angle=100",
            "dummy hp=100 dist=5.8 angle=115",
            "dummy hp=100 dist=1.2 angle=145 origin=center",   # W: the Shotgun table (doc 05 §5.2), measured
            "dummy hp=100 dist=1.8 angle=165 origin=center",   # from the shot origin (your center) to their edge
            "dummy hp=100 dist=2.7 angle=185 origin=center",
            "dummy hp=100 dist=5 angle=205 origin=center",
            "dummy hp=100 dist=8 angle=225 origin=center",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "lane_guns": {
        "name": "Lane: every gun's burst (automation)",
        "about": "Slices 15/16: one magazine of every gun into an infinite pinned dummy right in front of you: Pistol "
                 "125, Rifle 200, Rainbow 142, Shotgun 229 (point-blank), Sniper 150, Ray Gun 100, Laser 189 (its 7 "
                 "shots, then OVERHEAT). The dummy panel lists the burst DPS of each (doc 05 §5.2, within 5%).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "dummy hp=inf dist=0 angle=0 pin=on",
            "aim angle 0",
            "trigger spam",
            "after 2.3 weapon rifle slot=2",
            "after 5.6 weapon rainbow slot=2",
            "after 13.2 weapon shotgun slot=2",
            "after 17.2 weapon sniper slot=2",
            "after 22.4 weapon ray_gun slot=2",
            "after 28.6 weapon laser slot=2",
            "after 30.5 trigger off",
        ],
        "overlays": ["shots"],
    },
    "lane_shotgun": {
        "name": "Lane: Shotgun distance table (automation)",
        "about": "Slice 15: one blast at each marker, 1.2 / 1.8 / 2.7 / 5 / 8 tiles from your center (doc 05 §5.2): "
                 "6+, 4 (5 aimed a little off-center), 4, 2, 0 pellets. 'N pellets on creatures' in the log; the "
                 "shots overlay draws every pellet. At 6.5 s two dummies in a line: the point-blank blast kills the "
                 "first with 5 pellets and the other 3 fly on into the second (pass-through).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel dummy on",
            "weapon shotgun",
            "infammo on",
            "dummy hp=inf dist=1.2 angle=0 pin=on origin=center",
            "dummy hp=inf dist=1.8 angle=72 pin=on origin=center",
            "dummy hp=inf dist=2.7 angle=144 pin=on origin=center",
            "dummy hp=inf dist=5 angle=216 pin=on origin=center",
            "dummy hp=inf dist=8 angle=288 pin=on origin=center",
            "aim angle 0",
            "after 0.5 click",
            "after 1.4 aim angle 72",
            "after 1.5 click",
            "after 2.4 aim angle 76.3",
            "after 2.5 click",
            "after 3.4 aim angle 144",
            "after 3.5 click",
            "after 4.4 aim angle 216",
            "after 4.5 click",
            "after 5.4 aim angle 288",
            "after 5.5 click",
            "after 6.0 dummy clear",
            "after 6.1 dummy 2 dist=0 angle=0 gap=0.2",
            "after 6.4 aim angle 0",
            "after 6.5 click",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "swap_spam": {
        "name": "Swap spam: Sniper + Shotgun (automation)",
        "about": "Slice 15 (doc 01 §7): each gun's fire_interval keeps counting while holstered, so swapping every "
                 "0.35 s fires both at their own rate: the dummy panel's 3 s DPS goes well past either gun alone "
                 "(Sniper 150 + Shotgun 229). Try it by hand: 1, click, 2, click ...",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "weapon sniper slot=1",
            "weapon shotgun slot=2",
            "dummy hp=inf dist=0 angle=0 pin=on",
            "aim angle 0",
            "trigger spam",
        ] + [f"after {0.35 * i + 0.3:.2f} select {1 + i % 2}" for i in range(26)],
        "overlays": ["shots"],
    },
    "laser_heat": {
        "name": "Laser heat (automation)",
        "about": "Slice 16: hold the Laser: the 7th shot in a row overheats (the bar flashes red, OVERHEAT, 4.7 s "
                 "lock while it drains; R does nothing). From 8 s: bursts of 6 with 2.2 s pauses never overheat "
                 "(~62 DPS managed vs ~40 overheating, doc 05 §3). At 15.5 s it is holstered while hot: it cools "
                 "anyway (back in hand at 17.5 s with an empty bar).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "weapon laser",
            "dummy hp=inf dist=4 angle=0 pin=on",
            "aim angle 0",
            "after 0.3 trigger on",
            "after 2.5 reload",
            "after 5.9 trigger off",
            "after 8.0 trigger on",
            "after 9.0 trigger off",
            "after 11.2 trigger on",
            "after 12.2 trigger off",
            "after 14.4 trigger on",
            "after 15.4 trigger off",
            "after 15.5 select 1",
            "after 17.5 select 2",
        ],
        "overlays": ["shots"],
    },
    "lane_melee": {
        "name": "Lane melee: Hammer & Saber (automation)",
        "about": "Slice 16 (doc 05 §5.3): the Hammer (120 deg, 2.2 tiles, 5 tiles of push, 3 s) swings at a 100-HP "
                 "dummy line; at 7 s the Red Light Saber (60 dmg, 0.6 s, red trail) with 'battery 3': three full "
                 "swings, then the hilt bash (15 dmg, 2 s cooldown, '0 kJ – hilt' on the HUD). Max Ammo recharges it.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel weapons on",
            "panel dummy on",
            "melee hammer",
            "select q",
            "dummy hp=100 dist=0.4 angle=330",
            "dummy hp=100 dist=0.4 angle=30",
            "dummy hp=inf dist=1.9 angle=0 pin=on",
            "aim angle 0",
            "trigger spam",
            "after 7 melee saber",
            "after 7.05 battery 3",
            "after 14 ammo full",
        ],
        "overlays": ["hitboxes", "shots"],
    },
    "shield_guns": {
        "name": "Shield matrix: Sniper & Shotgun (automation)",
        "about": "Slice 15 (doc 05 §2): AI off. The Sniper (pierce 1) fires along a shielded Zombie + 2 normal ones: "
                 "the shield absorbs the hit but counts toward the pierce cap, so only the 2nd Zombie is hurt. Then a "
                 "point-blank Shotgun blast on a shielded Zombie: ALL 8 pellets are absorbed (0 coins, no push); the "
                 "next blast hurts.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "ai off",
            "panel player off",
            "panel weapons on",
            "tp 268 110",
            "spawn zombie shield at=272,110",
            "spawn zombie at=274.5,110",
            "spawn zombie at=277,110",
            "weapon sniper slot=2",
            "aim 290 110",
            "after 0.5 click",
            "after 1.5 spawn zombie shield at=268,112.2",
            "after 1.6 weapon shotgun slot=1",
            "after 1.7 aim 268 120",
            "after 2.0 click",
            "after 3.0 click",
        ],
        "overlays": ["shots", "ai"],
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
        "about": "A real round at the normal alive cap (26): Easy round 14 (60 creatures, stand-ins) with its waves "
                 "rushed, so the cap holds the rest back (round panel: held back). God on, F2 on, `perf log` writes "
                 "frame times to the log file (doc 13 §14). F10 to measure with every diagnostic hidden.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel round on",
            "round 14",
            "skipbreak",
            "after 4 nextwave",
            "after 8 nextwave",
            "after 12 nextwave",
            "perf on",
            "perf log on",
        ],
        "overlays": ["spawns"],
    },
    "perf_fullmap": {
        "name": "Perf full map",
        "about": "Every door open, 26 Zombies, the player teleported through all 11 rooms (a full-map field "
                 "rebuild each time); `bench flow route` + `perf log` write wall-clock times to the log file.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "door all open",
            "gate all open",
            "god on",
            "spawn zombie 26 at=ring:10",
            "bench flow route",
            "perf on",
            "perf log on",
            "hideall on",
            "tour all every=1",
        ],
    },
    "tour": {
        "name": "Room tour",
        "about": "Slices 11-12: every door and gate open, no creatures, power on; the player is teleported through all "
                 "11 rooms, 3 s each: floors and tints, lighting, Garden moonlight, Alchemy circuits, O / + props "
                 "(tall O: dark, strong outline, big shadow; low +: light, thin outline, small shadow). Try 'power off' "
                 "/ 'power on', 'cam zoom 0.6', 'tour props', 'overlay lights', 'overlay tiles', 'art circle'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "door all open",
            "gate all open",
            "god on",
            "power on",
            "tour all every=3",
        ],
    },
    "power_look": {
        "name": "Power look",
        "about": "Slice 12: standing in the open Dining Room / Garden doorway (both rooms visible). Power off, then at "
                 "2 s the lights flicker on room by room from the Dining Room (1.5 s), off again at 6 s, on at 7 s. "
                 "The Dining Room gets a little brighter and warmer, its chandeliers and candles light up; the Garden's "
                 "moonlight never changes. Try 'panel power', 'overlay lights', 'power flicker', 'fx vignette off'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "door #5 open",
            "god on",
            "tp #5",
            "cam zoom 0.7",
            "after 2 power on dining",
            "after 6 power off",
            "after 7 power on dining",
        ],
    },
    "lineup": {
        "name": "Lineup",
        "about": "Every creature key in a row on the Music Room carpet, AI off, labels on: the built rigs (Zombie, the "
                 "3 Spiders, Skeleton, 2 Bomb Skeletons, 2 Bats, Tank) + the stand-ins with their hitbox sizes. Try "
                 "'anim windup all', 'anim fuse all', 'anim dying all', 'art circle', 'art auto'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "ai off",
            "labels on",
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
    "crowd": {
        "name": "Crowd",
        "about": "Slice 10: 26 mixed creatures (16 Zombies + 10 mixed stand-ins) moving on the Music Room carpet, "
                 "god + infinite ammo, particles and decals on. Checks readability on the carpet (doc 12 A4) and "
                 "60 FPS with combat particles. Try 'fx particles off', 'fx shake off', 'art circle', 'labels on'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "panel player off",
            "spawn zombie 16 at=ring:9",
            "spawn spider at=262,101",
            "spawn spider at=290,119",
            "spawn skeleton at=290,101",
            "spawn skeleton at=262,119",
            "spawn tank at=276,99",
            "spawn tank at=276,121",
            "spawn hound at=260,110",
            "spawn hound at=292,110",
            "spawn bat at=266,99",
            "spawn bat at=286,121",
            "perf on",
            "perf log on",
        ],
    },
    "spiders": {
        "name": "Spiders",
        "about": "Slice 13: 3 Spiders, 3 Web Spiders and 2 Translucent Spiders come at you in the Music Room (god on). "
                 "Faster than your walk, slower than your sprint. Web Spiders leave frost-white cobwebs that slow ONLY you "
                 "(35%, frost wisps at your feet; 'panel player' shows the slow); Translucent Spiders are see-through "
                 "with their eyes fully visible and flash solid when hit. Try 'webs', 'overlay hitboxes', 'power on'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "spawn spider 3 at=ring:9",
            "spawn web_spider 3 at=ring:11",
            "spawn translucent_spider 2 at=ring:13",
        ],
        "overlays": ["hitboxes"],
    },
    "skeletons": {
        "name": "Skeletons",
        "about": "Slice 13: 3 Skeletons around you in the Music Room (god on). They walk until you are within 8 tiles AND "
                 "in line of sight (the 'ai' overlay draws it: green clear, red blocked), stand, wind up (glowing "
                 "purple bone) and throw at where you are. Strafe sideways and the bones miss; stand still or run "
                 "straight at them and they hit. Hide behind the piano (O) and they walk round it.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "spawn skeleton 3 at=ring:12",
        ],
        "overlays": ["ai"],
    },
    "skeleton_strafe": {
        "name": "Skeleton strafe",
        "about": "Automation check: one Skeleton 9 tiles east, you walk north-south across its line the whole time "
                 "(walk 0 1 / 0 -1 every 1.2 s): its bones miss ('projectile ... falls' / 'hits a wall' in the log); "
                 "at 8 s you stop and the next bone hits (hp drops, god keeps you alive).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 270 110",
            "spawn skeleton at=280,110",
            "walk 0 1",
            "after 1.2 walk 0 -1",
            "after 2.4 walk 0 1",
            "after 3.6 walk 0 -1",
            "after 4.8 walk 0 1",
            "after 6.0 walk 0 -1",
            "after 7.2 walk 0 1",
            "after 8 walk stop",
        ],
        "overlays": ["ai", "hitboxes"],
    },
    "shield_matrix": {
        "name": "Shield matrix (Pistol part)",
        "about": "Slice 13: AI off. A shielded Zombie in front of a normal one (east) and a shielded Tank in front of a "
                 "normal Tank (north-east); the Pistol fires at each line. The first bullet on a shield is absorbed "
                 "whole: 0 damage, 0 coins, no knockback, the cyan bubble cracks and pops ('Energy Shield absorbs' in "
                 "the log); the next ones hurt and pay as usual. At 9 s the AI wakes: knife a shielded Zombie in its "
                 "wind-up and the first stab does NOT cancel it. Shotgun, Sniper, Tech Charge and Wrath parts join "
                 "with their weapons.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "ai off",
            "panel player off",
            "panel weapons on",
            "tp 268 110",
            "spawn zombie shield at=275,110",
            "spawn zombie at=279,110",
            "spawn tank shield at=275,104.4",
            "spawn tank at=281,99.6",
            "spawn zombie 2 shield at=262,116",
            "aim 290 110",
            "after 0.5 trigger on",
            "after 2.2 trigger off",
            "after 2.6 aim 293 90",
            "after 3 trigger on",
            "after 8.5 trigger off",
            "after 9 ai on",
        ],
        "overlays": ["shots", "ai"],
    },
    "max_ammo": {
        "name": "Max Ammo",
        "about": "Slice 13: a Max Ammo carrier Zombie inside the east closet #15; you stand at its planks with the Knife "
                 "(spam) and an almost empty Pistol. Killed inside, its Max Ammo lands on the ROOM side in front of the "
                 "barricade ('Max Ammo!' + minimap icon); walk onto it and every gun is full. A second carrier "
                 "(Skeleton, AI off) out on the carpet dies at 5 s: that box stays 30 s, blinking the last 5.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 304 110",
            "ammo 1 reserve=4",
            "panel weapons on",
            "spawn zombie maxammo at=closet:#15",
            "spawn skeleton maxammo at=284,104",
            "select q",
            "trigger spam",
            "after 3 trigger off",
            "after 3.2 select 1",
            "after 5 kill skeleton",
        ],
        "overlays": ["hitboxes"],
    },
    "bombers": {
        "name": "Bombers (Knife part)",
        "about": "Slice 14: Bomb Skeletons and Volatile Bomb Skeletons run at you (1.55x: faster than your sprint), "
                 "buddha on. Within 1.5 tiles a bomb lights a 0.3 s flashing fuse and KEEPS CHASING; it blows up where "
                 "it is (2.5 tiles, walls block it). Knife it during the fuse (Q, click): the fuse is cancelled and it "
                 "is knocked away. Shoot a Bomb Skeleton and it just dies (defused); a Volatile (spiked orange bomb) "
                 "explodes when it dies too. Blasts hurt the other creatures (no coins). Slice 16: 'melee hammer' "
                 "(cancels too, bigger push) or 'melee saber' (one-shots a round-1 bomber but never cancels a fuse; "
                 "see bomber_saber).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "buddha on",
            "select q",
            "spawn bomb_skeleton 3 at=ring:10",
            "spawn volatile_bomber 2 at=ring:13",
            "spawn zombie 3 at=ring:6",
        ],
        "overlays": ["ai"],
    },
    "bomber_knife": {
        "name": "Bomber knife (automation)",
        "about": "Automation check: one Bomb Skeleton runs at you from the east; the Knife is out, facing it, and "
                 "swings at 0.7 s just as it lights its fuse: 'fuse cancelled by knife' in the log, it is knocked "
                 "3 tiles away. It comes straight back while the knife is on its 2 s cooldown: the second fuse "
                 "finishes and it explodes (god keeps you alive). One knife = one cancel.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 270 110",
            "select q",
            "aim 290 110",
            "spawn bomb_skeleton at=281,110",
            "after 0.7 trigger spam",
        ],
        "overlays": ["ai", "hitboxes"],
    },
    "bomber_saber": {
        "name": "Bomber Saber vs Hammer (automation)",
        "about": "Slice 16 (doc 05 §4): Hard, tier-3 Bomb Skeletons (90 HP) so one swing doesn't kill. The Red Light "
                 "Saber hits one as it lights its fuse: 60 damage but NO cancel, it keeps fusing and explodes (god "
                 "keeps you alive). At 4 s the Hammer meets the second one: 'fuse cancelled by hammer', pushed 5 "
                 "tiles away.",
        "difficulty": "hard",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 270 110",
            "melee saber",
            "select q",
            "aim 290 110",
            "spawn bomb_skeleton at=281,110 tier=3",
            "after 0.7 trigger spam",
            "after 2.5 trigger off",
            "after 3.0 melee hammer",
            "after 3.1 spawn bomb_skeleton at=281,110 tier=3",
            "after 3.8 trigger spam",
        ],
        "overlays": ["ai", "hitboxes"],
    },
    "bats": {
        "name": "Bats",
        "about": "Slice 14: 6 Bats and 6 Zigzag Bats around you in the Music Room (god on). They fly straight over "
                 "the low tables (+) but not through walls or tall furniture (O); Zigzag Bats weave side to side in "
                 "open space (same forward speed). 'overlay flowfly' shows the flying field (+ walkable), 'overlay "
                 "flow' the ground one.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "spawn bat 6 at=ring:12",
            "spawn zigzag_bat 6 at=ring:15",
        ],
        "overlays": ["flowfly"],
    },
    "tank": {
        "name": "Tank",
        "about": "Slice 14: two Tanks (the Taxidermy Chimera, drawn bigger than their 1.6-tile hitbox) walk at you "
                 "slowly; god + infinite ammo. Knife pushes barely move them (kb_resist 0.75); their hits pierce 30% of "
                 "armor ('armor strong all' to see it in the log). A third one breaks the 3-wide planks of #15 fast "
                 "(0.5 s a plank).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "spawn tank 2 at=ring:10",
            "spawn tank at=closet:#15",
        ],
        "overlays": ["ai"],
    },
    "bats_deadend_r13h": {
        "name": "Bats dead end (Hard round 13)",
        "about": "Hard round 13 (96 Bats + Zigzag Bats in packs of up to 10, 10 Tanks, cap 45) with you in the Kitchen, "
                 "every door closed: only the Kitchen's 2 barricades (#26, #27) can spawn, so the 3 packs of a wave "
                 "queue there (round panel, 'pack gap' / 'queued behind a pack' in the log) and the cap holds the rest "
                 "back. At 45 s the Kitchen and Dining doors open, you are moved to the Dining Room and autokill starts "
                 "freeing the cap: held creatures are dealt again from the barricades near you NOW (Dining Room). God "
                 "on; F2 for frame times (60 FPS).",
        "difficulty": "hard",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "tp kitchen",
            "panel player off",
            "panel round on",
            "round 13",
            "skipbreak",
            "after 6 nextwave",
            "after 12 nextwave",
            "after 18 nextwave",
            "after 45 door \"dining-kitchen\" open",
            "after 45 door \"music-dining\" open",
            "after 45.1 tp dining",
            "after 46 autokill on",
            "perf on",
            "perf log on",
        ],
        "overlays": ["spawns"],
    },
    "stress150": {
        "name": "Stress 150",
        "about": "Diagnostic only (doc 13 §14): 150 creatures alive (maxalive 150): 60 Zombies, 30 Bats, 20 Zigzag "
                 "Bats, 20 Spiders, 10 Skeletons, 10 Tanks around you in the Music Room, god on. Watch F2 (frame time, "
                 "flow field, collisions); `perf log` writes the numbers to the log file.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "maxalive 150",
            "panel player off",
            "spawn zombie 60 at=ring:14",
            "spawn bat 30 at=ring:9",
            "spawn zigzag_bat 20 at=ring:11",
            "spawn spider 20 at=ring:16",
            "spawn skeleton 10 at=ring:12",
            "spawn tank 10 at=ring:7",
            "perf on",
            "perf log on",
        ],
    },
    "barricade": {
        "name": "Barricade",
        "about": "Slice 6: a Zombie inside the Music Room's east closet (#15) breaks 4 planks (1.2 s each), closest "
                 "to you first, and steps out. Pistol can't hit it inside, the Knife (Q) can and knocks it deeper. "
                 "Kill it, then hold E at the planks to repair (15 coins a plank).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "buddha on",
            "tp 304 110",
            "spawn zombie at=closet:#15",
            "inspect #15",
        ],
        "overlays": ["ai"],
    },
    "barricade_guns": {
        "name": "Barricade guns",
        "about": "The Pistol fires at a Zombie inside #15 (infinite ammo): every shot stops at the plank row and "
                 "nothing is hit until it is out. Then it dies to the same stream of shots.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "tp 302 110",
            "spawn zombie at=closet:#15",
            "aim 312 110",
            "trigger on",
        ],
        "overlays": ["shots", "ai"],
    },
    "barricade_knife": {
        "name": "Barricade knife",
        "about": "The Knife swings at a Zombie inside #15 from the front tile: hits land through the planks, pay "
                 "coins and knock it deeper (it loses the plank it was hitting).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 309.4 110",
            "spawn zombie at=closet:#15",
            "aim 312 110",
            "select q",
            "trigger spam",
        ],
        "overlays": ["shots", "ai"],
    },
    "repair": {
        "name": "Repair",
        "about": "#15 fully broken; you stand at it holding E: 1.5 s wind-up, then a plank every 0.8 s, "
                 "6 planks = 90 coins, then it stops by itself.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "planks #15 break",
            "tp 309 110",
            "use on",
            "inspect #15",
        ],
        "overlays": ["objects"],
    },
    "repair_blocked": {
        "name": "Repair blocked",
        "about": "#16 with only its middle tile planked (0,2,0) and a Zombie inside breaking it: holding E is "
                 "refused ('Can't repair now'). At 1.5 s it is killed inside and the repair starts. At 4 s another "
                 "Zombie spawns inside: the repair is blocked (planks kept); at 5 s it dies and the wind-up starts "
                 "over until all 6 planks are back.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "planks #16 0,2,0",
            "spawn zombie at=closet:#16",
            "tp 294.5 125.4",
            "use on",
            "inspect #16",
            "after 1.5 kill zombie",
            "after 4 spawn zombie at=closet:#16",
            "after 5 killall closets",
        ],
        "overlays": ["objects", "ai"],
    },
    "hounds5": {
        "name": "Five Latching Hounds",
        "about": "Three hounds latch and two circle. Walk, aim, shoot or knife them off.",
        "difficulty": "easy", "seed": 1042,
        "setup": ["buddha on", "tp 275 108", "power on instant=on", "spawn hound 5 at=ring:5"],
        "overlays": ["ai", "hitboxes"],
    },
    "closet_lab": {
        "name": "Closet lab",
        "about": "Dining Room: a Tank and a Carrier inside the 4-wide #24 break side by side (each its own half); "
                 "a Baby Zombie and a Bomb Skeleton (1-tile openings) inside the 2-wide #22. Each "
                 "closet is full (try 'spawn zombie at=closet:#24'). God on.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 259 62",
            "spawn tank at=closet:#24",
            "spawn carrier_zombie at=closet:#24",
            "spawn baby_zombie at=closet:#22",
            "spawn bomb_skeleton at=closet:#22",
            "cam zoom 0.6",
        ],
        "overlays": ["objects", "ai"],
    },
    "r1_basic": {
        "name": "Round 1 basic",
        "about": "Slice 7, the first acceptance test (doc 13 §5.4): Easy round 1 starts after the 3 s grace. The "
                 "wave-1 Zombie in the east closet #15 breaks 4 planks (closest to you first) and steps out into your "
                 "Pistol fire: 4 hits x 12.5 = 50 coins. The round panel follows it planned -> queued -> in closet -> "
                 "out -> dead. God on, infinite ammo; the round goes on (waves 2-3) afterwards.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "tp 302 110",
            "aim 312 110",
            "panel player off",
            "panel round on",
            "round 1",
            "trigger on",
        ],
        "overlays": ["spawns", "ai"],
    },
    "rounds_sim": {
        "name": "Rounds sim",
        "about": "All 20 rounds (stand-ins + stand-in bosses) with god on and autokill: every creature that leaves "
                 "its closet dies through the real damage path. Ends in the stand-in victory after round 20 (about "
                 "480 s of game time; checked at 540 s). Run it hidden: "
                 "py main.py --test --scenario rounds_sim --run 541 --quit --hidden",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "autokill on",
            "boss autoenter on",                     # round 10 waits for you in the Ballroom (slice 22)
            "panel player off",
            "panel round on",
            "timescale 4",
            "round 1",
            "after 540 rounds expect won",
        ],
        "overlays": ["spawns"],
    },
    "spawn_pick": {
        "name": "Spawn pick",
        "about": "Every door open, you in the Music Room, Hard round 9 (54 creatures): each wave picks the 3 closest "
                 "barricades by WALKING distance plus up to 3 drawn extras within 60 tiles (spawns overlay: core red, "
                 "extra orange, eligible green, far gray). Walk to another room between waves and watch the picks move.",
        "difficulty": "hard",
        "seed": 1042,
        "setup": [
            "door all open",
            "gate all open",
            "god on",
            "panel player off",
            "panel round on",
            "cam zoom 0.6",
            "round 9",
            "skipbreak",
        ],
        "overlays": ["spawns"],
    },
    "door_buy": {
        "name": "Door buy",
        "about": "Slice 8 main check: you stand south of the Music <-> Dining door (#2, tier 1 = 675) with 3,000 coins. "
                 "Before: Dining is a dark tease, you can't walk / shoot through, its barricades are unreachable "
                 "(spawns overlay). Press E: 675 paid, the halves swing north into the Dining Room, it fades in, "
                 "Dining is unlocked and its barricades get walking distances. Stand in the doorway: both rooms lit.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "coins 3000",
            "tp 275.5 95.4",
            "aim 275.5 80",
            "panel room on",
        ],
        "overlays": ["rooms", "spawns"],
    },
    "door_spawn": {
        "name": "Door spawn",
        "about": "Round 3 with the Dining door shut: no wave ever picks a Dining barricade (spawns overlay: "
                 "unreachable). At 25 s the door opens ('after'); from the next wave the Dining barricades are "
                 "reachable and can be picked. God on, the round panel shows the picks.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel round on",
            "cam zoom 0.6",
            "round 3",
            'after 25 door "music-dining" open',
        ],
        "overlays": ["spawns", "rooms"],
    },
    "doorway": {
        "name": "Doorway",
        "about": "Music <-> Dining open, you stand IN the doorway: both rooms are visible (and the Garden / Kitchen "
                 "teases beyond Dining's closed doors). A Zombie in Dining is drawn; a Zombie in Ballroom (on screen, "
                 "behind the closed gate) and one in a Trophy Room closet (behind a closed door) are hidden. Step south "
                 "into the Music Room: Dining stays lit (open door), the Garden / Kitchen fade to dark. 'reveal on' "
                 "shows everything.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            'door "music-dining" open',
            "god on",
            "ai off",
            "tp 275.5 93.5",
            "spawn zombie at=275.5,85",
            "spawn zombie at=245,108",
            "spawn zombie at=closet:#36",
            "cam zoom 0.6",
            "panel room on",
        ],
        "overlays": ["rooms"],
    },
    "armor_buy": {
        "name": "Armor buy",
        "about": "Next to the Music Room's weak chestplate (#29, 4 points = 700) with 1,000 coins. Press E: 700 paid, "
                 "defense 4 (12%). Press again: 'Already wearing better'. 'coins 0' + 'armor none' + E: 'Not enough "
                 "coins'. Then 'damage 10' and read the log (8.8 after armor).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "coins 1000",
            "tp 254 116.0",
            "aim 254 118",
        ],
        "overlays": ["hitboxes"],
    },
    "chest_cycle": {
        "name": "Lucky chest cycle",
        "about": "Slice 17: at the Music Room's lucky chest (#28, the active one) with 8,000 coins, Music <-> Dining "
                 "open. Press E: the menu (game paused). Try all 4 options (Normal 700, Eliminate 1,050, Pick 1,750, "
                 "Exact 2,800); E takes the weapon, F disposes it, or wait 20 s (it flickers the last 3 s, then is "
                 "gone). After the 3rd use is done the chest moves (first move: a room at most 1 locked door away; "
                 "'chest rooms' / overlay 'chest') with 'The lucky chest moved to the ...' and its icon on the Tab map. "
                 "'coins 0' + E -> options grayed with red prices. Walk to the Dining chest (#33): 'Where is the chest?'",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel chest on",
            "coins 8000",
            "chest active music",
            'door "music-dining" open',
            "tp 290.5 98.3",
            "aim 290.5 95",
        ],
        "overlays": ["chest"],
    },
    "chest_auto": {
        "name": "Lucky chest cycle (automation)",
        "about": "Slice 17: the chest_cycle checks on a timer (headless). 1 s Normal roll (cycling until 4 s), 5 s E "
                 "takes it, 6 s Exact Saber (instant), 7 s F disposes it, 8 s Pick shotgun / sniper / ray_gun -> "
                 "waits from 11 s, flickers from 28 s, expires at 31 s: 3 uses done, the chest moves (first move rule) "
                 "and is announced; 33 s a second Normal at the old chest is 'Where is the chest?'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel chest on",
            "coins 8000",
            "chest active music",
            'door "music-dining" open',
            "tp 290.5 98.3",
            "aim 290.5 95",
            "after 1 chest roll normal",
            "after 5 press",
            "after 6 chest roll exact saber",
            "after 7 press f",
            "after 8 chest roll pick shotgun,sniper,ray_gun",
            "after 33 press",
        ],
        "overlays": ["chest"],
    },
    "power_flow": {
        "name": "Power flow",
        "about": "Slice 18: next to the Library's power switch (#50, chosen with 'power room library') with 875 coins. "
                 "E: the power menu (paused), 'Restore Power' with the offer. Close it (Esc / E) and open it again: the "
                 "same offer. Pick a task, Start (875 paid), read the rules, Ready; fail 3 times ('Failed - attempt "
                 "1/3', the answer, Try again) -> the menu closes with 'Try again.'. E again: Start refused (red price, "
                 "grayed). 'coins +875', pay again, win: the lever goes up, sparks, the lights flicker on room by room "
                 "from the Library, 'The lights return.'. During a task Esc = the pause menu (the task clock stops: "
                 "'panel clock').",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel power on",
            "coins 875",
            "power room library",
            "tp 124.3 91",
            "aim 121.5 91",
        ],
        "overlays": ["power"],
    },
    "power_auto": {
        "name": "Power flow (automation)",
        "about": "Slice 18: the power_flow checks on a timer (headless; the menu pauses the game, so the steps inside "
                 "a quoted 'after' line count frames). 1 s: E opens the menu, close, E (same offer), Start Quick Math "
                 "(875 paid), Ready, a wrong answer (attempt 1), 2 more fails (the 3rd under the pause menu first: "
                 "the task clock stops) -> closed with 'Try again.'. 2 s: E, Start refused (0 coins), 'coins +875', "
                 "Start, Ready, 5 right answers -> power on from the Library. Shots: dev/screens/power_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "coins 875",
            "power room library",
            "tp 124.3 91",
            "aim 121.5 91",
            'after 1 "press; afterframes 12 shot power_1_offer; afterframes 15 power close; afterframes 21 press; '
            'afterframes 27 power start quick_math; afterframes 33 shot power_2_instructions; '
            'afterframes 39 power ready; afterframes 120 task type 0; afterframes 123 shot power_3_running; '
            'afterframes 132 task enter; afterframes 138 shot power_4_failed; '
            'afterframes 144 power again; afterframes 150 power ready; afterframes 156 task fail; '
            'afterframes 162 power again; afterframes 168 power ready; afterframes 174 pause on; '
            'afterframes 180 shot power_5_paused_task; afterframes 270 pause off; afterframes 276 task fail; '
            'afterframes 282 shot power_6_failed3; afterframes 288 power close"',
            'after 2 "press; afterframes 9 power start quick_math; afterframes 15 shot power_7_refused; afterframes 21 coins +875; '
            'afterframes 27 power start quick_math; afterframes 33 power ready; afterframes 39 task solve; '
            'afterframes 42 task solve; afterframes 45 task solve; afterframes 48 task solve; '
            'afterframes 51 task solve"',
        ],
        "overlays": ["power"],
    },
    "task_screens": {
        "name": "Task screens",
        "about": "Slice 18: practice Timing Bar Hard (seed 3; no cost, the power stays off): its instruction screen, "
                 "then running with the striped zone, the marker and 2 hearts; then Quick Math Hard. Try "
                 "'task quick_math hard', 'task timing_bar', 'task answer on', 'task win|fail'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "power room library",
            "tp 124.3 91",
            'after 0.5 "task timing_bar hard seed=3; afterframes 9 shot task_1_timing_instructions; '
            'afterframes 15 power ready; afterframes 90 task space; afterframes 150 shot task_2_timing_running; '
            'afterframes 156 task fail; afterframes 162 power close"',
            'after 1 "task quick_math hard seed=5; afterframes 9 power ready; afterframes 60 task type -4; '
            'afterframes 66 shot task_3_math_running; afterframes 72 task answer on; '
            'afterframes 78 shot task_4_math_answer; afterframes 84 task type 0; afterframes 87 task enter; '
            'afterframes 93 shot task_5_math_failed; afterframes 99 power close"',
        ],
    },
    "task_screens2": {
        "name": "Task screens 2",
        "about": "Slice 19: practice Aim Test Hard (seed 4: 15 shrinking targets, 2 hearts) and Signal Conflict Easy "
                 "(seed 2: the banner, the arrow with its word, 3 hearts). With 4 tasks built the offer rule applies "
                 "('power offer', never the same 3). Try 'task aim_test', 'task signal_conflict hard', 'task solve', "
                 "'task answer on'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "power room library",
            "tp 124.3 91",
            'after 0.5 "task aim_test hard seed=4; afterframes 9 shot task_6_aim_instructions; '
            'afterframes 15 power ready; afterframes 24 task solve; afterframes 33 task solve; '
            'afterframes 45 shot task_7_aim_running; afterframes 120 shot task_8_aim_faded; '
            'afterframes 126 task fail; afterframes 132 power close"',
            'after 1 "task signal_conflict easy seed=2; afterframes 9 shot task_9_signal_instructions; '
            'afterframes 15 power ready; afterframes 45 task solve; afterframes 75 task solve; '
            'afterframes 81 shot task_10_signal_running; afterframes 87 task answer on; '
            'afterframes 93 shot task_11_signal_answer; afterframes 99 task fail; '
            'afterframes 105 shot task_12_signal_failed; afterframes 111 power close"',
        ],
    },
    "clue_branch": {
        "name": "Clue branch",
        "about": "Slice 19: the note is on the Dining / Trophy branch ('clue spot #114': Dining, its Trophy pair kept). "
                 "You stand at the Music <-> Dining door with 3,000 coins. Buy it (E): the Dining Room opened first, so "
                 "the Trophy note is gone at once (log, clue overlay). Walk north to the long table: from its south "
                 "side (5 tiles) the note is hidden behind it; walk round to the east end: it fades in (0.5 s). E "
                 "picks it up: the panel opens under the minimap; C toggles it; hold Tab: the clue next to the map. "
                 "Try 'clue browse' (<- / ->), 'clue L9', 'overlay clue', 'panel match'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "coins 3000",
            "power room library",
            "clue spot #114",
            "clue L9",
            "tp 275.5 95.4",
            "aim 275.5 80",
            "panel player off",
            "panel match on",
        ],
        "overlays": ["clue"],
    },
    "clue_auto": {
        "name": "Clue (automation)",
        "about": "Slice 19: the clue_branch checks on a timer: E buys the Dining door (the Trophy note goes), 5 tiles "
                 "south of the note with the table between (hidden), then east of it in the open (fades in), E picks "
                 "it up (panel), C closes / opens it, the Tab map with the clue, then 'clue browse' on the longest "
                 "acrostic. Shots: dev/screens/clue_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "coins 3000",
            "power room library",
            "clue spot #114",
            "clue L9",
            "tp 275.5 95.4",
            "aim 275.5 80",
            "after 0.3 press",
            "after 1 tp 297.5 52.5",
            "after 2 shot clue_1_hidden_behind_table",
            "after 2.1 tp 302.5 48.5",
            "after 2.35 shot clue_2_fading_in",
            "after 3 shot clue_3_shown",
            "after 3.1 tp 298.9 47.5",
            "after 3.3 shot clue_4_glow",
            "after 3.4 press",
            "after 3.6 shot clue_5_panel",
            "after 3.7 clue panel off",
            "after 3.8 shot clue_6_panel_closed",
            "after 3.9 clue panel on",
            "after 4 fullmap on",
            "after 4.1 shot clue_7_tab_map",
            "after 4.2 fullmap off",
            "after 4.3 clue browse M26",
            "after 4.4 shot clue_8_browse_acrostic",
            "after 4.5 clue browse T4",
            "after 4.6 shot clue_9_browse_long",
            "after 4.7 fullmap on",
            "after 4.8 shot clue_10_browse_tab",
        ],
        "overlays": [],
    },
    "rumor_r1": {
        "name": "Round-1 rumor",
        "about": "Slice 19: Easy round 1 with god + autokill. When it ends the power rumor shows (message font) and "
                 "stays until E or a click dismisses it; the test save counts it ('panel match': counter 1/2). F9 "
                 "twice: the 2nd match shows it too, the 3rd doesn't. 'hint reset' starts over. Normal play counts "
                 "in save.json; test mode never touches it.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "autokill on",
            "panel player off",
            "panel match on",
            "round 1",
        ],
    },
    "rumor_r8": {
        "name": "Round-8 rumor",
        "about": "Slice 23: Easy round 8 with god + autokill. When it ends, 'Some say you can gamble all your coins in "
                 "the lab...' shows in the message font (every match, no save counter) for GAMBLE_HINT_TIME, then "
                 "fades. 'gamble rumor' shows it at once.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "autokill on",
            "panel player off",
            "panel machines on",
            "round 8",
        ],
    },
    "hud_extremes": {
        "name": "HUD extremes",
        "about": "Slice 9: tests HUD layout and overlaps with the parts that exist: Roman Round XVIII + banner, "
                 "queued announcement, huge coins + merged +25 gain, broken-chunk hearts (13.2 HP), full strong armor "
                 "(5 shields), 2 gun slots + holstered reload bar + Q melee, seen minimap icons, bottom-center door "
                 "prompt. Try holding Tab (full map), Esc (pause menu), 'screen death|victory|stats|menu'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "tp 275.5 95.4",
            "aim 275.5 110",
            "coins 987654",
            "damage 6.8",
            "god on",
            "armor strong",
            "weapon pistol slot=2",
            "ammo 5",
            "reload",
            "select 1",
            "seen all",
            "round 18",
            "skipbreak",
            'announce "Max Ammo!"',
            "dummy hp=100 dist=4 angle=90 pin=on",
            "after 0.2 click",
            "after 0.45 click",
        ],
    },
    "minimap_seen": {
        "name": "Minimap seen vs announced",
        "about": "Slice 9: Music Room starts unlocked; its stations become seen only when on screen in a visible "
                 "room. Garden's lucky chest (#52) is announced in a locked unseen room: it shows on the Tab full "
                 "map while Garden's other stations stay hidden. Hold Tab (or 'fullmap on') to inspect.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel room on",
            "seen none",
            "seen announce #52",
        ],
    },
    "perk_shop": {
        "name": "Perk shop",
        "about": "Slice 20: power on, 20,000 coins, next to the Music Room's Quick Fire station (#30). E opens its side "
                 "panel on the left (the game keeps running: walk, but no shooting; 1 / 2 / 3 / Q select inside); E "
                 "buys (the tonic drink + a glow pulse, the icon bottom-left). The 8 built perks: Quick Fire #30 "
                 "(Music), Speed #38 (Trophy), Barricadman #31 (Dining), Golden #45 + Slow #117 (Reception), More HP "
                 "#58 (Garden), +1 Perk Slot #49 (Library), Fast Hands #65 (Master Bedroom): 'tp #45'. With 3 perks "
                 "the 4th opens 'Your perk slots are full' (1 / 2 / 3 choose, E gives it up); +1 Perk Slot never needs "
                 "it and never shows there. Walk away (1 tile past E's range) or Esc: it closes without buying. All 13 "
                 "perks are built (incl. Bob the Builder? #116). 'power off' -> 'Needs power'. The dev "
                 "log is off so it doesn't cover the panel ('log on').",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player on",
            "panel weapons on",
            "log off",
            "coins 20000",
            "power on",
            "tp 264 121.6",
            "aim 264 118",
        ],
        "overlays": ["perks"],
    },
    "perk_auto": {
        "name": "Perk shop (automation)",
        "about": "Slice 20: the perk_shop checks on a timer (headless). Buys Quick Fire, Speed, More HP (3/3), then "
                 "Golden Bullets opens the replace screen: 2 gives up Speed. +1 Perk Slot (4 slots, no replace screen), "
                 "Slow Bullets: the replace screen lists 3 (never +1 Perk Slot), Esc. Fast Hands: open, walk away -> "
                 "closed, nothing bought. Bob the Builder? (#116) station panel. Shots: dev/screens/perk_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "panel player on",
            "log off",
            "coins 20000",
            "power on",
            "tp 264 121.6",
            "aim 264 118",
            "after 0.3 press",
            "after 0.5 shot perk_1_panel",
            "after 0.6 press",
            "after 0.75 shot perk_2_drink",
            "after 1.5 tp #38",
            "after 1.6 press",
            "after 1.7 press",
            "after 2 tp #58",
            "after 2.1 press",
            "after 2.2 press",
            "after 2.5 tp #45",
            "after 2.6 press",
            "after 2.7 press",
            "after 2.8 perk select 2",
            "after 2.9 shot perk_3_replace",
            "after 3 press",
            "after 3.1 shot perk_4_replaced",
            "after 3.3 tp #49",
            "after 3.4 press",
            "after 3.5 press",
            "after 3.8 tp #117",
            "after 3.9 press",
            "after 4 press",
            "after 4.1 shot perk_5_replace_no_perk_slot",
            "after 4.2 perk close",
            "after 4.5 tp #65",
            "after 4.6 press",
            "after 4.7 walk 0 1",
            "after 5.4 walk stop",
            "after 5.5 shot perk_6_walked_away",
            "after 5.6 perks",
            "after 5.8 tp #116",
            "after 5.9 press",
            "after 6 shot perk_7_coming_soon",
        ],
        "overlays": [],
    },
    "perk_golden": {
        "name": "Golden Bullets",
        "about": "Slice 20: Golden Bullets owned, a 20-HP dummy east (one Pistol bullet kills it, it stands up again) "
                 "and the trigger held: exactly 1 kill in every 10 is lucky: gold flash + '+100' (match panel: the "
                 "bag). 'golden next' makes the next one lucky. 'aim angle 180': the Bat-like dummy west (coin=0.4) "
                 "pays +40.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel match on",
            "power on",
            "perk golden_bullets",
            "infammo on",
            "dummy hp=20 dist=3 angle=0",
            "dummy hp=20 dist=3 angle=180 coin=0.4",
            "aim angle 0",
            "trigger on",
        ],
        "overlays": [],
    },
    "perk_slow": {
        "name": "Slow Bullets",
        "about": "Slice 20: Slow Bullets owned, 4 Zombies coming from the east, god on. Every hit slows its creature 30% "
                 "for 1.5 s (frost wisps at its feet; 'inspect' shows 'slow 30% (slow_bullets)'); hit again and the "
                 "timer restarts. Compare: 'perk remove slow_bullets'.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel weapons on",
            "power on",
            "perk slow_bullets",
            "infammo on",
            "tp 262 98",
            "spawn zombie 4 at=275,98",
            "aim angle 0",
        ],
        "overlays": [],
    },
    "upgrade_shop": {
        "name": "Upgrade Machine",
        "about": "Slice 21: in the Kitchen next to the Upgrade Machine (#25), power on, 10,000 coins, Pistol + Knife. "
                 "E opens the side panel on the weapon in your hands; 1 / 2 / Q pick another; E buys the next square "
                 "(it refills that weapon, sparks fly); click a bought square to read it; all 3 = MAX. Try: Pistol to U3 "
                 "(every shot a pair of full bullets), Knife to U3 (U2: faster on your feet while holding it; U3: right "
                 "click stabs, the creature bleeds). 'weapon ray_gun' then upgrade it: U2 / U3 say only the general part "
                 "(its uniques come in slice 28; the Shotgun / Sniper / Rifle / Rainbow ones are built, slice 27). Walk away / Esc closes. 'power off' -> Needs power.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel weapons on",
            "power on",
            "coins 10000",
            "tp 356.5 64.2",
            "aim 356.5 60",
        ],
        "overlays": ["machines"],
    },
    "upgrade_auto": {
        "name": "Upgrade Machine (automation)",
        "about": "Slice 21: the upgrade_shop checks on a timer (headless). Pistol U1-U3 (MAX), Knife U1-U3, read a bought "
                 "square, MAX does nothing; Ray Gun U1 + U2 (general-only text, 'stand-in upgrade' in the log); 0 coins: "
                 "red price + refusal; power off: Needs power; walking away closes it; then the Pistol U3 pairs into a "
                 "pinned dummy (2 full 50s per shot, 0.05 s apart). Shots: dev/screens/upg_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "log off",
            "power on",
            "coins 20000",
            "tp 356.5 64.2",
            "aim 356.5 60",
            "after 0.3 press",
            "after 0.5 shot upg_1_open",
            "after 0.6 press",
            "after 0.7 press",
            "after 0.8 shot upg_2_pistol_u2",
            "after 0.9 press",
            "after 1.0 shot upg_3_pistol_max",
            "after 1.1 upgrade select q",
            "after 1.2 press",
            "after 1.3 press",
            "after 1.4 press",
            "after 1.5 shot upg_4_knife_max",
            "after 1.6 press",
            "after 1.7 upgrade view 1",
            "after 1.8 shot upg_5_view_bought",
            "after 2.0 upgrade close",
            "after 2.1 weapon ray_gun slot=2",
            "after 2.2 press",
            "after 2.3 upgrade select 2",
            "after 2.4 press",
            "after 2.5 shot upg_6_general_only",
            "after 2.6 press",
            "after 3.0 coins 0",
            "after 3.2 shot upg_7_poor",
            "after 3.3 press",
            "after 3.35 shot upg_8_refused",
            "after 3.6 upgrade close",
            "after 3.7 power off",
            "after 3.8 press",
            "after 3.85 shot upg_9_needs_power",
            "after 4.0 power on",
            "after 4.1 press",
            "after 4.3 tp 356.5 70",
            "after 4.5 shot upg_10_walked_away",
            "after 4.6 select 1",
            "after 4.7 dummy hp=inf dist=5 angle=90 pin=on",
            "after 4.8 aim angle 90",
            "after 4.9 trigger on",
            "after 5.9 trigger off",
            "after 6.0 upgrades",
        ],
        "overlays": [],
    },
    "knife_stab": {
        "name": "Knife U3 stab & bleed",
        "about": "Slice 21: Knife U3 in your hands, a Tank (500 HP) standing in reach, AI off. Right click: the stab (4x "
                 "knife damage, no push, 12 s cooldown: red bar under the Q box), then it bleeds 15 every 0.5 s until it "
                 "dies (dark drips; 'dots'; coins per tick). 'cooldowns reset' readies the stab. 'stun nearest 2' shows "
                 "the stun (stars; a new stun restarts the timer). Knife U2's light feet: walk with the knife out "
                 "(player panel speed x).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player on",
            "panel weapons on",
            "melee knife u3",
            "select q",
            "ai off",
            "tp 262 98",
            "spawn tank at=264.6,98",
            "aim angle 0",
            "after 0.5 click right",
            "after 0.65 shot stab_1",
            "after 3 shot stab_2_bleeding",
        ],
        "overlays": ["machines"],
    },
    "r6_package": {
        "name": "Round 6 shopping package",
        "about": "Slice 21 (doc 11 §3, doc 13 §14): the Easy coins after round 6 (200 start + 4,768 kills = 4,968) buy, "
                 "for real, through E and the menus: 1 Normal chest roll (700), a weak chestplate (700), the 3 doors "
                 "Music -> Dining -> Garden -> Library (675 + 675 + 875), a weak helmet (350) and the power (875, Quick "
                 "Math solved) = 4,850, 118 left. No creatures (their coins would muddle the check); 'ledger' at the "
                 "end lists every purchase.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "coins 4968",
            "chest active music",
            "power room library",
            "tp 290.5 98.3",
            "aim 290.5 95",
            "after 0.5 chest roll normal",
            "after 4.0 press",
            "after 4.5 tp 254 116.0",
            "after 4.7 press",
            "after 5.0 tp #2",
            "after 5.1 press",
            "after 5.3 tp #32",
            "after 5.4 press",
            "after 5.6 tp #5",
            "after 5.7 press",
            "after 5.9 tp #6",
            "after 6.0 press",
            "after 6.3 tp 124.3 91",
            "after 6.4 aim 121.5 91",
            'after 6.5 "press; afterframes 9 power start quick_math; afterframes 15 power ready; afterframes 21 task solve; '
            'afterframes 24 task solve; afterframes 27 task solve; afterframes 30 task solve; afterframes 33 task solve"',
            "after 8 ledger 12",
            "after 8 coins",
            "after 8.1 shot r6_package_done",
        ],
        "overlays": [],
    },
    "r10_gate": {
        "name": "Round 10: the gates",
        "about": "Slice 22: round 10 on Easy after the 3 s grace, you in the Music Room by the Ballroom gate. When it "
                 "begins the gate slides open: 'The gates have fallen. The Ballroom awaits.' Nothing spawns while you "
                 "wait. Walk 3 tiles into the Ballroom: both gates slam, the Brood Mother drops on her thread (shadow, "
                 "small shake), egg sacs swell and burst. God on to watch ('god off' to fight). Boss panel + overlay: "
                 "gates, lock-in depth, the big-body field, her rings.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel boss on",
            "weapon shotgun u2 slot=2",
            "tp 256 110.5",
            "aim 240 110.5",
            "round 10",
        ],
        "overlays": ["boss"],
    },
    "r10_phase3": {
        "name": "Round 10: phase 3",
        "about": "Slice 22: locked in with the Spider Queen, then 'boss phase 3' at 2.5 s: she rears up (2 s summon, "
                 "invulnerable: hits shimmer gray and clink), 2 + 4 egg sacs around her, wave 3 from the Ballroom "
                 "barricades, and a Max Ammo at her feet. God on; shoot her to see the HP lock hold at 25% until phase "
                 "4 starts ('boss hp 30', 'boss attack web', 'boss attack bite').",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel boss on",
            "weapon ray_gun u1 slot=2",
            "round 10",
            "boss start",
            "after 2.5 boss phase 3",
        ],
        "overlays": ["boss"],
    },
    "r10_fight": {
        "name": "Round 10: fight it",
        "about": "Slice 22: a decent round-10 loadout (Shotgun U2, Ray Gun U1, Hammer, weak armor, 2,000 coins) by the "
                 "Ballroom gate; round 10 after the grace. No god mode: kill the Brood Mother (4,000 HP, 4 phases) and "
                 "everything she brings. Ranged while 3+ of her brood live (keeps 6-9 tiles away, webs: strafe), melee "
                 "with fewer (bites: step back during the wind-up). Max Ammo at 50%.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel boss on",
            "coins 2000",
            "armor weak",
            "weapon shotgun u2 slot=1",
            "weapon ray_gun u1 slot=2",
            "melee hammer",
            "tp 256 110.5",
            "aim 240 110.5",
            "round 10",
        ],
        "overlays": [],
    },
    "r10_auto": {
        "name": "Round 10 fight (automation)",
        "about": "Slice 22, headless: round 10 begins -> the Music gate opens (Library stays shut); walking in 3 tiles "
                 "-> both slam, the queen drops (phase 1 brood); 'boss hp 10' holds at the 75% line -> phase 2 summon; "
                 "'boss phase 3' -> Max Ammo; phase 4; she dies -> the Music gate opens, the Library gate stays shut "
                 "while the Library is locked; 'door all' -> it opens. 'boss expect' fails the run otherwise. Shots: "
                 "dev/screens/r10_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "log off",
            "tp 256 110.5",
            "aim 240 110.5",
            "round 10",
            "after 2.5 boss expect off",
            "after 2.5 boss expect gate music closed",
            "after 3.2 boss expect waiting",
            "after 3.2 boss expect gate music open",
            "after 3.3 shot r10_1_gates_open",
            "after 3.5 walk -1 0",
            "after 4.4 walk stop",
            "after 4.6 boss expect fight",
            "after 4.6 boss expect gate music closed",
            "after 4.7 shot r10_2_drop",
            "after 6.4 shot r10_3_landed",
            "after 7.0 boss aim on",
            "after 7.0 weapon ray_gun slot=2",
            "after 7.1 trigger spam",
            "after 7.5 boss hp 10",
            "after 7.6 boss expect phase 2",
            "after 7.8 shot r10_4_summon_gray",
            "after 10.0 boss phase 3",
            "after 10.4 shot r10_5_phase3_maxammo",
            "after 13.0 boss phase 4",
            "after 15.5 trigger off",
            "after 15.6 boss hp 0",
            "after 16.0 shot r10_6_dying",
            "after 18.0 boss expect dead",
            "after 18.0 boss expect gate music open",
            "after 18.0 boss expect gate library closed",
            "after 18.1 shot r10_7_dead",
            "after 18.5 door all",
            "after 18.7 boss expect gate library open",
            "after 18.8 boss",
        ],
        "overlays": [],
    },
    "specialis_shop": {
        "name": "Specialis Machine",
        "about": "Slice 23: in the Ballroom next to the bronze dragon (#59), power on, 10,000 coins, the gates open, a "
                 "crowd standing still (AI off): 8 Zombies 6 tiles away, 3 shielded ones at 9, 2 out of range at 16. "
                 "E opens the side panel: 1 = Ammo refill (grayed: everything is full; 'ammo 2 reserve=0' then buy "
                 "it), 2 = Dragon's Wrath: E buys it -> the fire ring, every creature within 12 tiles dies (shields "
                 "too), no coins for them; the 2 at 16 tiles live. Buy it again: 'Used this round'. 'cooldowns reset' "
                 "frees it; 'round 3' starts a new round (free again). 'wrath targets' lists who it would kill.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel machines on",
            "power on",
            "coins 10000",
            "gate all open",
            "tp 235.5 93.2",
            "aim 235.5 90",
            "ai off",
            "spawn zombie 8 at=ring:6",
            "spawn zombie 3 shield at=ring:9",
            "spawn zombie 2 at=ring:16",
        ],
        "overlays": ["machines"],
    },
    "rota_shop": {
        "name": "Rota Fortunae",
        "about": "Slice 23: in the Alchemy Lab next to the wheel (#120), power on, 10,000 coins. E opens the side panel: "
                 "1 / 2 the Even / Lopsided wheel, 3 the color (or click Red / Black), -/+ or the mouse wheel the bet "
                 "(steps of 10), Q / Max = your coins rounded down, at most 3,000; E spins: the bet is paid, the menu "
                 "closes, the wheel spins on the machine and in the HUD panel (left) for 3 s while you walk; '+600' "
                 "gold / '-300' red. E while it spins: 'The wheel is still spinning.' Walk away during a spin: it "
                 "still pays. 'gamble next win|lose|red|black' forces the next one; 'gamble' shows the history.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel machines on",
            "power on",
            "coins 10000",
            "tp 7.2 158.5",
            "aim 4.5 158.5",
        ],
        "overlays": ["machines"],
    },
    "uniques_a": {
        "name": "Upgrades A: Shotgun, Sniper, Rifle, Rainbow uniques (automation)",
        "about": "Slice 27, headless (AI off): Shotgun U2 = 10 pellets; U3 stuns the grazed Zombie (1 pellet, stars) and "
                 "kills the point-blank one (no stun); Sniper U2 pierces 4 of a line of 5; U3 down the line's centers = "
                 "4 CRITs, then 6 degrees off = 2 hits, no crit; Rifle U2 every 0.12 s; U3 lone dummy +45%, with 2 "
                 "neighbors +15%; Rainbow U3: burst 2 lays the speed trail (you get the boost), burst 4 the slow trail "
                 "(the Zombie next to it and the target are slowed); both gone after 3 s, the boost 2 s later. 'uniques expect' fails the run otherwise. "
                 "Shots: dev/screens/uq_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "ai off",
            "panel player off",
            "panel weapons on",
            "tp 262 98",
            "aim angle 0",
            "weapon shotgun u2 slot=2",
            "dummy hp=inf at=264,98 pin=on",
            "after 0.5 click",
            "after 0.6 uniques expect pellets 10",
            "after 0.6 uniques expect hits 10",
            "after 0.65 shot uq_01_shotgun_u2",
            "after 0.7 dummy clear",
            "after 0.7 weapon shotgun u3 slot=2",
            "after 0.7 spawn zombie at=267.65,100.08",
            "after 0.7 spawn zombie at=263.6,98",
            "after 1.4 click",
            "after 1.5 uniques expect stuns 1",
            "after 1.5 machines expect alive 1",
            "after 1.55 shot uq_02_glancing_stun",
            "after 2.0 killall",
            "after 2.1 weapon sniper u2 slot=2",
            "after 2.1 dummy 5 hp=inf dist=3 angle=0 gap=1 pin=on",
            "after 2.8 click",
            "after 2.9 uniques expect hits 4",
            "after 2.95 shot uq_03_sniper_pierce",
            "after 3.1 weapon sniper u3 slot=2",
            "after 3.8 click",
            "after 3.9 uniques expect crits 4",
            "after 3.95 shot uq_04_sniper_crit",
            "after 4.1 aim angle 6",
            "after 5.0 click",
            "after 5.1 uniques expect hits 2",
            "after 5.1 uniques expect crits 4",
            "after 5.2 dummy clear",
            "after 5.2 aim angle 0",
            "after 5.3 weapon rifle u2 slot=2",
            "after 5.4 uniques expect interval 0.12",
            "after 5.5 weapon rifle u3 slot=2",
            "after 5.5 dummy hp=inf at=268,98 pin=on",
            "after 6.1 click",
            "after 6.2 uniques expect mult 1.45",
            "after 6.25 shot uq_05_rifle_lone",
            "after 6.3 dummy hp=inf at=268,99.9 pin=on",
            "after 6.3 dummy hp=inf at=269.8,99.4 pin=on",
            "after 6.6 click",
            "after 6.7 uniques expect mult 1.15",
            "after 6.75 shot uq_06_rifle_crowd",
            "after 6.9 dummy clear",
            "after 7.0 weapon rainbow u3 slot=2",
            "after 7.0 dummy hp=inf at=272,98 pin=on",
            "after 7.0 spawn zombie at=268,99",
            "after 7.5 trigger on",
            "after 8.1 uniques expect trails speed 1",
            "after 8.1 uniques expect boost on",
            "after 8.15 shot uq_07_speed_trail",
            "after 8.9 trigger off",
            "after 9.0 uniques expect trails slow 1",
            "after 9.0 uniques expect slowed 2",               # the Zombie next to it + the target dummy
            "after 9.05 shot uq_08_slow_trail",
            "after 12.0 uniques expect trails 0",
            "after 12.4 uniques expect slowed 0",               # the slow trail went at ~11.9 s + 0.25 s linger
            "after 12.0 uniques expect boost on",                # 2 s more after the speed trail went (~11.0 s)
            "after 13.2 uniques expect boost off",
        ],
        "overlays": ["uniques", "shots"],
    },
    "uniques_look": {
        "name": "Upgrades A: the looks",
        "about": "Slice 27: no panels, zoomed in. A Rainbow Rifle U3 fires at a target: the rainbow speed trail (burst 2, "
                 "you get faster) and the frost-white slow trail (burst 4) shimmer on the floor, the two Zombies next "
                 "to it get frost wisps; at 3.5 s a Sniper U3 shot down a line of dummies: white-gold sparks + CRIT.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "ai off",
            "panels off",
            "log off",
            "tp 262 98",
            "aim angle 0",
            "cam zoom 1.6",
            "weapon rainbow u3 slot=2",
            "dummy hp=inf at=272,98 pin=on",
            "spawn zombie at=267,99.1",
            "spawn zombie at=269.5,99.2",
            "after 0.5 trigger on",
            "after 1.9 trigger off",
            "after 2.0 shot uql_1_trails",
            "after 2.6 dummy clear",
            "after 2.6 killall",
            "after 2.7 weapon sniper u3 slot=2",
            "after 2.7 dummy 4 hp=inf dist=2 angle=0 gap=0.8 pin=on",
            "after 3.4 click",
            "after 3.55 shot uql_2_crit",
        ],
    },
    "machines_auto": {
        "name": "Specialis & Rota Fortunae (automation)",
        "about": "Slice 23, headless: Rota Fortunae (Lopsided, red, 300, forced win -> paid, menu closed, E refused while "
                 "it spins, the result pays +600 while you are in the Music Room; Max bet 3,000 on Even, forced loss); "
                 "the round-8 rumor; the Specialis Machine (ammo full refused, Dragon's Wrath kills 11 incl. shields "
                 "and leaves the 2 at 16 tiles, no coins, 'Used this round', cooldowns reset; a closet zombie dies to "
                 "'wrath now'; an ammo refill). 'machines expect' fails the run otherwise. Shots: dev/screens/mach_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "log off",
            "power on",
            "coins 10000",
            "tp 7.2 158.5",
            "aim 4.5 158.5",
            "after 0.3 press",
            "after 0.4 machines expect panel rota",
            "after 0.5 shot mach_01_rota_panel",
            "after 0.6 rota wheel lopsided",
            "after 0.6 rota color red",
            "after 0.6 rota bet 300",
            "after 0.6 gamble next win",
            "after 0.8 shot mach_02_rota_choice",
            "after 0.9 rota spin",
            "after 1.0 machines expect coins 9700",
            "after 1.0 machines expect panel closed",
            "after 1.0 machines expect spin spinning",
            "after 1.4 shot mach_03_spinning",
            "after 1.5 press",
            "after 1.55 shot mach_04_spin_refused",
            "after 1.8 tp music",
            "after 2.6 shot mach_05_away",
            "after 4.1 machines expect spin won",
            "after 4.1 machines expect coins 10600",
            "after 4.2 shot mach_06_won_away",
            "after 4.5 tp 7.2 158.5",
            "after 4.6 press",
            "after 4.7 rota wheel even",
            "after 4.7 rota max",
            "after 4.7 gamble next lose",
            "after 4.8 shot mach_07_max",
            "after 4.9 rota spin",
            "after 5.0 machines expect coins 7600",
            "after 8.1 machines expect spin lost",
            "after 8.2 shot mach_08_lost",
            "after 8.3 gamble rumor",
            "after 8.6 shot mach_09_rumor_r8",
            "after 9.0 tp 235.5 93.2",
            "after 9.0 aim 235.5 90",
            "after 9.0 ai off",
            "after 9.1 spawn zombie 8 at=ring:6",
            "after 9.1 spawn zombie 3 shield at=ring:9",
            "after 9.1 spawn zombie 2 at=ring:16",
            "after 9.3 press",
            "after 9.4 machines expect panel specialis",
            "after 9.5 shot mach_10_specialis",
            "after 9.6 press",
            "after 9.65 shot mach_11_ammo_full",
            "after 9.8 specialis select 2",
            "after 9.9 shot mach_12_wrath_card",
            "after 10.0 press",
            "after 10.15 shot mach_13_wrath_ring",
            "after 10.4 shot mach_14_wrath_ring_full",
            "after 10.6 machines expect alive 2",
            "after 10.6 machines expect coins 3600",
            "after 10.6 machines expect wrath used",
            "after 10.8 press",
            "after 10.85 shot mach_15_used",
            "after 11.0 cooldowns reset",
            "after 11.0 machines expect wrath free",
            "after 11.1 upgrade close",
            "after 11.2 killall",
            "after 11.3 tp 209 84",
            "after 11.4 spawn zombie at=closet:#19",
            "after 11.5 machines expect alive 1",
            "after 11.6 wrath targets",
            "after 11.6 wrath now",
            "after 11.7 machines expect alive 0",
            "after 11.8 tp 235.5 93.2",
            "after 11.9 ammo 2 reserve=0",
            "after 12.0 press",
            "after 12.1 specialis select 1",
            "after 12.2 shot mach_16_ammo_card",
            "after 12.3 press",
            "after 12.4 machines expect coins 2600",
            "after 12.5 specialis",
        ],
        "overlays": [],
    },
    "settings_flow": {
        "name": "Settings in a match",
        "about": "Slice 24: the settings applied at once in a match (test mode: an in-memory save, save.json is never "
                 "touched). 0.3 s FPS counter on (left of the minimap), shake off, music 30%; a first-time hint shows "
                 "with Hints on and is dropped with Hints off; the pause menu's Settings page; 'settings reset' puts "
                 "every default back; at the end the main menu opens. Esc -> 2 opens the same page by hand.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player off",
            "panel settings on",
            "after 0.3 settings set fps on",
            "after 0.4 settings expect fps on",
            "after 0.5 shot set_01_fps",
            "after 0.6 settings set shake off",
            "after 0.6 damage 5",
            "after 0.7 settings set volume_music 30%",
            "after 0.8 settings expect volume_music 30%",
            "after 0.9 announce kind=hint Hold E to repair. Every plank pays.",
            "after 1.2 shot set_02_hint",
            "after 1.3 settings set hints off",
            "after 1.4 announce kind=hint This hint never shows.",
            "after 1.5 settings expect hints off",
            "after 1.6 afterframes 2 pause settings",
            "after 1.6 afterframes 20 shot set_03_pause_settings",
            "after 1.6 afterframes 22 pause off",
            "after 2.0 settings reset",
            "after 2.1 settings expect fps off",
            "after 2.1 settings expect volume_music 60%",
            "after 2.1 settings expect hints on",
        ],
        "overlays": [],
    },
    "main_menu": {
        "name": "Main menu",
        "about": "Slice 24: the main menu over the dim Music Room (the camera drifts slowly). 1 Play -> Easy / Hard, "
                 "2 Settings (sliders: drag, wheel, Left / Right; toggles: click or their number), 3 Controls, "
                 "4 Quit; Esc goes back a page. 'menu settings|controls|play|main' switches pages.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "panel player off",
            "panel settings on",
            "menu main",
        ],
        "overlays": [],
    },
    "present_flow": {
        "name": "Presentation (automation)",
        "about": "Slice 25, headless: the presentation driven by 'later' lines (they survive scene changes): the part "
                 "list, Weapons & Creatures' slides, the Lineup slide, prev / next clamped at the part's end, Free "
                 "play, Backspace (reset), Esc (the slide list), the notes slide (every Dining spot, own texts), a "
                 "fight slide's waves (A at once, B 15 s later, waves off / now), 'up 1' / 'up' / 'up 0', the all-tasks switch, stop -> "
                 "the main menu with the dev layer as it was. 'present expect' fails the run. Shots: "
                 "dev/screens/present_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "hideall off",                     # stop must give back the diagnostics as they were before start
            "later 5 present start",
            "later 6 present expect active on",
            "later 6 present expect hidden on",
            "later 6 present expect scene MainMenuScene",
            "later 20 shot present_1_parts",
            "later 25 present part 2",
            "later 40 shot present_2_slides",
            "later 45 present slide 2 5",
            "later 46 present expect slide 5",
            "later 46 present expect scene MatchScene",
            "later 80 shot present_3_lineup",
            "later 85 present prev",
            "later 86 present expect slide 4",
            "later 90 present next",
            "later 95 present next",
            "later 96 present expect slide 5",
            "later 100 present slide 1 1",
            "later 101 present expect part 1",
            "later 140 shot present_4_freeplay",
            "later 145 present reset",
            "later 146 present expect slide 1",
            "later 150 present menu",
            "later 151 present expect slide -",
            "later 151 present expect scene MainMenuScene",
            "later 170 shot present_5_play_slides",
            "later 175 present slide 4 1",
            "later 230 shot present_6_notes",
            "later 235 clue",
            "later 236 present slide 2 1",
            "later 238 present expect waves 1",
            "later 300 shot present_7_wave_a",
            "later 301 up 1",
            "later 302 up",
            "later 303 up 0",
            "later 1150 present expect waves 2",
            "later 1180 shot present_8_wave_b",
            "later 1181 waves off",
            "later 1182 present expect waves 2-off",
            "later 1183 killall",
            "later 1184 waves now",
            "later 1186 present expect waves 3-off",   # 'now' fires even while off, and leaves them off
            "later 1190 present slide 4 3",
            "later 1192 present expect waves -",
            "later 1200 power open",
            "later 1215 shot present_9_tasks",
            "later 1220 power close",
            "later 1240 present stop",
            "later 1241 present expect active off",
            "later 1241 present expect hidden off",
            "later 1241 present expect dev on",
        ],
        "overlays": [],
    },
    "uniques_b": {
        "name": "Upgrades B: Ray Gun, Laser, Hammer, Saber uniques (automation)",
        "about": "Slice 28, headless: Ray Gun U2 rear shot 50% (hits=1, dmg=42, independent of left click) & U3 100% "
                 "(hits=1, dmg=100); Laser U2 heat damage (dmg=57 cold, dmg=82.65 at 90% heat) & U3 heat speed (+0.075 "
                 "walk / +0.05 sprint at 50% heat); Hammer U2 360-degree swing hits a Zombie behind you (no stun yet), "
                 "then Hammer U3 stuns 1.0 s; Saber U2 blocks a live Skeleton bone & a front Zombie melee strike and "
                 "does NOT block a rear Zombie melee strike; Saber U3 reflects a Skeleton bone (kills it) and does "
                 "nothing when the bone's sender dies before impact. Shots: dev/screens/uqb_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "ai off",
            "panel player off",
            "panel weapons on",
            "tp 275 108",
            "aim angle 0",
            # 1. Ray Gun U2 rear shot (50%, hits=1, dmg=42) + forward shot 0.05 s earlier, then U3 rear shot (100%, dmg=100)
            "weapon ray_gun u2 slot=2",
            "dummy hp=inf at=279,108 pin=on",
            "dummy hp=inf at=271,108 pin=on",
            "after 0.5 click",
            "after 0.52 uniques expect hits 1",
            "after 0.52 uniques expect last_dmg 84",
            "after 0.55 click right",
            "after 0.60 shot uqb_01_ray_rear_u2",
            "after 0.62 uniques expect rear 1",
            "after 0.62 uniques expect hits 1",
            "after 0.62 uniques expect mult 0.5",
            "after 0.62 uniques expect last_dmg 42",
            "after 0.7 weapon ray_gun u3 slot=2",
            "after 1.3 click right",
            "after 1.35 shot uqb_02_ray_rear_u3",
            "after 1.4 uniques expect rear 2",
            "after 1.4 uniques expect hits 1",
            "after 1.4 uniques expect mult 1.0",
            "after 1.4 uniques expect last_dmg 100",
            # 2. Laser Pistol U2 heat damage (57 cold -> 82.65 at 90% heat) & U3 heat speed
            "after 1.6 dummy clear",
            "after 1.6 weapon laser u2 slot=2",
            "after 1.6 dummy hp=inf at=279,108 pin=on",
            "after 2.2 click",
            "after 2.3 uniques expect hits 1",
            "after 2.3 uniques expect mult 1.0",
            "after 2.3 uniques expect last_dmg 57",
            "after 2.7 heat 9",
            "after 2.75 click",
            "after 2.85 uniques expect hits 1",
            "after 2.85 uniques expect mult 1.45",
            "after 2.85 uniques expect last_dmg 82.65",
            "after 3.0 weapon laser u3 slot=2",
            "after 3.5 heat 6",
            "after 3.55 shot uqb_03_laser_heat",
            "after 3.55 uniques expect speed_walk 1.075",
            "after 3.55 uniques expect speed_sprint 1.55",
            # 3a. Hammer U2 360° swing hits a Zombie BEHIND the player (no stun yet)
            "after 3.8 dummy clear",
            "after 3.8 melee hammer u2",
            "after 3.8 select q",
            "after 3.8 spawn zombie at=272.5,108",
            "after 4.2 click",
            "after 4.45 uniques expect hits 1",
            "after 4.45 uniques expect hammer_stuns 0",
            "after 4.5 killall",
            # 3b. Hammer U3 360° swing stuns 1.0 s (both behind and in front)
            "after 4.6 melee hammer u3",
            "after 4.6 spawn zombie at=272.5,108",
            "after 4.6 spawn zombie at=277.5,108",
            "after 5.0 click",
            "after 5.25 shot uqb_04_hammer_360_stun",
            "after 5.3 uniques expect hammer_stuns 2",
            "after 5.5 killall",
            # 4a. Saber U2 blocks a live Skeleton bone from the front (no reflect)
            "after 5.6 melee saber u2",
            "after 5.6 spawn skeleton at=280.5,108",
            "after 5.7 ai on",
            "after 6.22 click",
            "after 6.38 shot uqb_05_saber_block",
            "after 6.5 uniques expect blocks 1",
            "after 6.5 uniques expect reflects 0",
            "after 6.5 machines expect alive 1",
            "after 6.6 ai off",
            "after 6.6 killall",
            # 4b. Saber U2 blocks a live front Tank melee strike (300 HP survives 101 dmg; Saber never cancels wind-up 0.65 s)
            "after 6.7 spawn tank at=277.6,108",
            "after 6.8 ai on",
            "after 7.35 click",
            "after 7.55 uniques expect blocks 2",
            "after 7.6 ai off",
            "after 7.6 killall",
            # 4c. Saber U2 does NOT block a live rear Zombie melee strike (facing east, Zombie west, wind-up 0.35 s)
            "after 7.7 spawn zombie at=272.9,108",
            "after 7.8 ai on",
            "after 8.05 click",
            "after 8.25 uniques expect blocks 2",
            "after 8.3 ai off",
            "after 8.3 killall",
            # 5a. Saber U3 reflects a live Skeleton bone -> 2x saber damage kills it
            "after 8.4 melee saber u3",
            "after 8.4 spawn skeleton at=280.5,108",
            "after 8.5 ai on",
            "after 9.02 click",
            "after 9.20 shot uqb_06_saber_reflect",
            "after 9.3 uniques expect blocks 3",
            "after 9.3 uniques expect reflects 1",
            "after 9.3 machines expect alive 0",
            "after 9.4 ai off",
            # 5b. Saber U3 blocks a bone whose Skeleton died before impact -> no reflect
            "after 9.5 spawn skeleton at=280.5,108",
            "after 9.6 ai on",
            "after 10.05 killall",
            "after 10.12 click",
            "after 10.4 uniques expect blocks 4",
            "after 10.4 uniques expect reflects 1",
            "after 10.4 ai off",
        ],
        "overlays": ["uniques", "shots"],
    },
    "uniques_b_look": {
        "name": "Upgrades B: looks (Ray Gun rear, Laser heat, Hammer 360, Saber block / reflect)",
        "about": "Slice 28 visual check: hold Saber U3 in front of a Skeleton (press left click just before the bone "
                 "reaches you to see the guard arc, parry sparks and red reflect beam), or switch to Hammer U3 / "
                 "Ray Gun U3 / Laser U3 with overlay 'uniques' on.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "tp 275 108",
            "aim angle 0",
            "weapon ray_gun u3 slot=1",
            "weapon laser u3 slot=2",
            "melee saber u3",
            "select q",
            "spawn skeleton at=281,108",
            "panel player off",
            "panel weapons on",
        ],
        "overlays": ["uniques"],
    },
    "poison_splasher": {
        "name": "Poison Zombie & Splasher (automation)",
        "about": "Slice 29 headless check: 1) Poison Zombie lands direct hit (2.5) + poison (1/s x4), refreshes on 2nd "
                 "hit without stacking, resets regen, grants no i-frames, clears cleanly after 5 ticks (HP 10.0); "
                 "2) Splasher direct flask hit (once, with 0.20 pierce), wall splash, 20-tile max-range splash "
                 "(Zombie beside it unharmed), and Saber U3 block/reflect (no splash, kills Splasher).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "tp 275 108",
            "aim angle 0",
            # 1. Poison Zombie: direct hit (~0.35 s), tick 1 (~1.35 s, no i-frames), 2nd hit refresh (~1.70 s), then 4 more ticks
            "spawn poison_zombie at=277.3,108",
            "after 0.6 poison expect active",
            "after 0.6 poison expect applied 1",
            "after 0.6 poison expect hp_eq 17.5",
            "after 0.6 shot ps_01_poison_active",
            "after 1.45 poison expect ticks 1",
            "after 1.45 poison expect not_invuln",
            "after 1.95 killall",
            "after 2.0 poison expect refreshes 1",
            "after 2.0 poison expect regen_reset",
            "after 5.8 poison expect none",
            "after 5.8 poison expect ticks 5",
            "after 5.8 poison expect hp_eq 10.0",
            # 2a. Splasher direct hit (10 tiles east -> throws at 6.55 s -> hits ~7.03 s, once)
            "after 5.9 heal",
            "after 5.9 armor strong",
            "after 6.0 spawn splasher at=285,108",
            "after 7.4 killall",
            "after 7.45 enemyshots expect direct 1",
            "after 7.45 enemyshots expect hits 1",
            # 2b. Splasher wall splash (player near west wall x=253, steps south so flask hits wall and splashes player)
            "after 7.5 heal",
            "after 7.5 armor none",
            "after 7.5 tp 254.0 108",
            "after 7.5 spawn splasher at=262,108",
            "after 8.1 tp 254.0 109.2",
            "after 8.60 shot ps_02_wall_splash",
            "after 8.8 killall",
            "after 8.85 enemyshots expect wall 1",
            "after 8.85 enemyshots expect hits 2",
            # 2c. Splasher 20-tile max-range splash (Splasher at 277 throws west -> max range 257; player moved to 257,109.2;
            #     bystander Zombie inside the 1.5-tile splash stays at full HP)
            "after 8.9 heal",
            "after 8.9 tp 265 108",
            "after 8.9 spawn splasher at=277,108",
            "after 9.55 tp 257 109.2",
            "after 10.4 spawn zombie at=257,107.0",
            "after 10.62 shot ps_03_range_splash",
            "after 10.70 creatures expect zombie full_hp",
            "after 11.0 killall",
            "after 11.05 enemyshots expect range 1",
            "after 11.05 enemyshots expect hits 3",
            "after 11.05 enemyshots expect splashes 3 mode=eq",
            # 2d. Saber U3 blocks & reflects Splasher flask (no extra splash, kills Splasher)
            "after 11.1 heal",
            "after 11.1 tp 275 108",
            "after 11.1 aim angle 0",
            "after 11.1 melee saber u3",
            "after 11.1 select q",
            "after 11.1 spawn splasher at=281,108",
            "after 11.78 click",
            "after 12.2 enemyshots expect blocked 1",
            "after 12.2 enemyshots expect splashes 3 mode=eq",
            "after 12.2 machines expect alive 0",
        ],
        "overlays": ["hitboxes", "ai"],
    },
    "poison_splasher_look": {
        "name": "Poison Zombie & Splasher: looks",
        "about": "Slice 29 visual check (power on, god on): Poison Zombies (greener skin, darker torn clothes, pulsing "
                 "toxic-green boils, green drip on attack, rising green bubbles on you) and Apothecary Splashers "
                 "(dark plague-doctor coat, bone beak mask, goggles, bandolier, throwing glowing purple flasks that "
                 "shatter into purple rings, glass bits and floor splats).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "infammo on",
            "power on instant=on",
            "labels on",
            "tp 275 108",
            "aim angle 0",
            "spawn poison_zombie 2 at=277.5,106.5",
            "spawn splasher 2 at=284,109.5",
            "poison 6",
        ],
        "overlays": ["hitboxes", "ai"],
    },
    "hard_perks": {
        "name": "Hard perks (Energy Shield, Heaven's TP, +1 Slot, Sacrifice)",
        "about": "Slice 35: tests all 4 hard perks (doc 09 §3.4, §3.8, §3.9, §3.11) and upgraded perk art. "
                 "Buys Energy Shield at #119 (cyan bubble around player), takes a Zombie hit (bubble shatters, HP stays "
                 "full, HUD icon dims with cyan recharge ring), uses Heaven's TP with T from Garden #57 (sparkle burst "
                 "to Music Room + 1 s invuln halo), equips 3 guns with +1 Weapon Slot, opens Sacrifice of Arms #66 "
                 "(gun-choice side panel), and verifies x1.5 damage. Shots: dev/screens/hard_perks_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "log off",
            "coins 30000",
            "power on instant=on",
            "infammo on",
            "tp #119",
            "aim angle 90",
            "after 0.20 press",
            "after 0.35 shot hard_perks_1_station_panel",
            "after 0.45 press",
            "after 0.50 perk weapon_slot",
            "after 0.50 perk heavens_tp",
            "after 0.50 weapon shotgun slot=2",
            "after 0.50 weapon ray_gun slot=3",
            "after 0.55 perk expect shield up",
            "after 0.55 perk expect slots 3",
            "after 1.45 tp 264 108",
            "after 1.50 shot hard_perks_2_shield_bubble",
            "after 1.60 god off",
            "after 1.65 spawn zombie at=265.1,108",
            "after 2.25 shot hard_perks_3_shield_break",
            "after 2.35 killall",
            "after 2.40 perk expect shield recharging",
            "after 6.50 shot hard_perks_4_shield_ring",
            "after 6.60 cooldowns reset",
            "after 6.65 perk expect shield up",
            "after 6.75 tp #57",
            "after 6.90 press t",
            "after 7.05 shot hard_perks_5_heavens_tp",
            "after 7.10 perk expect lacks heavens_tp",
            "after 7.25 tp #66",
            "after 7.40 press",
            "after 7.55 press",
            "after 7.70 shot hard_perks_6_sacrifice_panel",
            "after 7.80 perk select 2",
            "after 7.90 press",
            "after 8.05 perk expect slots 2",
            "after 8.05 perk expect has sacrifice_of_arms",
            "after 8.10 shot hard_perks_7_sacrificed",
        ],
        "overlays": [],
    },
    "slot_swap": {
        "name": "Weapon slots & swaps",
        "about": "Slice 35 (doc 13 §14): full 3 weapon slots (+1 Weapon Slot) with Pistol, Tech Charge, and Boomerang. "
                 "Places a Tech Charge and throws the Boomerang, then buys Sacrifice of Arms replacing +1 Weapon Slot "
                 "(3 -> 1: keeps slot 1 Pistol, drops Tech Charge & Boomerang and clears their world objects), then "
                 "re-acquires +1 Weapon Slot + 3 guns and replaces +1 Weapon Slot with Quick Fire (loses slot 3).",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "panel player on",
            "panel weapons on",
            "log off",
            "coins 40000",
            "power on instant=on",
            "infammo on",
            "perk weapon_slot",
            "perk speed",
            "perk fast_hands",
            "weapon tech_charge slot=2",
            "weapon boomerang slot=3",
            "tp 264 108",
            "aim angle 0",
            "after 0.20 select 2",
            "after 0.45 click",
            "after 0.75 select 3",
            "after 1.00 click",
            "after 1.15 shot slot_swap_1_three_guns",
            "after 1.25 perk sacrifice_of_arms replace=weapon_slot keep=1",
            "after 1.35 perk expect slots 1",
            "after 1.35 perk expect guns 1",
            "after 1.40 shot slot_swap_2_keep_one",
            "after 1.55 perk remove sacrifice_of_arms",
            "after 1.60 perk weapon_slot replace=speed",
            "after 1.65 weapon shotgun slot=2",
            "after 1.65 weapon ray_gun slot=3",
            "after 1.70 select 3",
            "after 1.85 perk quick_fire replace=weapon_slot",
            "after 1.95 perk expect slots 2",
            "after 1.95 perk expect guns 2",
            "after 2.00 shot slot_swap_3_lost_slot3",
        ],
        "overlays": [],
    },
    "bob_corridor": {
        "name": "Bob the Builder? (corridor, doorway, tunnel)",
        "about": "Slice 36 (doc 13 §14): Bob the Builder? in the 9-wide Reception/Trophy corridor with Zombies, Bats, "
                 "a Tank and a Skeleton on the far side. Press B aiming west to seal the 9-wide corridor: shots stop "
                 "both ways, Bats break 1 tile (2 planks), Zombies (~4.8 s) and the Tank (~2 s) break 2 tiles (4 planks). "
                 "Run 'cooldowns reset' to try the doorway ('tp 241 161; aim angle 180') or the 3-wide Alchemy tunnel "
                 "('tp 52 158; aim angle 180'). Watch the last-3 s blink, crumble and pale HUD cooldown ring.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panel player on",
            "panel match on",
            "door all open",
            "power on instant=on",
            "coins 5000",
            "perk bob_the_builder",
            "tp 245 161",
            "aim angle 180",
            "spawn zombie at=235,160",
            "spawn tank at=234,162",
            "spawn bat 2 at=233,159",
            "spawn skeleton at=231,161",
        ],
        "overlays": ["bob"],
    },
    "bob_auto": {
        "name": "Bob the Builder? (automation)",
        "about": "Slice 36 headless check: builds a 9-tile wall across the Reception/Trophy corridor (blocks Skeleton "
                 "shots, Bats & Zombie break planks), checks 5-tile doorway snap, 3-tile Alchemy tunnel snap, creature "
                 "gap placement, last-3 s blink, 20 s crumble and 45 s cooldown / reset. Shots: dev/screens/bob_*.png.",
        "difficulty": "easy",
        "seed": 1042,
        "setup": [
            "god on",
            "panels off",
            "panel match on",
            "log off",
            "door all open",
            "power on instant=on",
            "perk bob_the_builder",
            "tp 245 161",
            "aim angle 180",
            "spawn bat at=236,161",
            "spawn zombie at=235,163",
            "spawn skeleton at=233,161",
            "after 0.15 press b",
            "after 0.25 bob expect wall up",
            "after 0.25 bob expect tiles 9",
            "after 0.25 bob expect cd cooling",
            "after 0.55 shot bob_1_corridor",
            "after 3.50 bob expect broken 2",
            "after 3.55 shot bob_2_breaking",
            "after 3.60 killall",
            "after 3.65 cooldowns reset",
            "after 3.70 bob expect cd ready",
            "after 3.75 tp 241 161",
            "after 3.75 aim angle 180",
            "after 3.85 press b",
            "after 3.95 bob expect tiles 5",
            "after 4.10 shot bob_3_doorway",
            "after 4.20 cooldowns reset",
            "after 4.25 tp 52 158",
            "after 4.25 aim angle 180",
            "after 4.35 press b",
            "after 4.45 bob expect tiles 3",
            "after 4.60 shot bob_4_tunnel",
            "after 4.65 bob crumble",
            "after 4.70 cooldowns reset",
            "after 4.75 ai off",
            "after 4.80 spawn bat at=50.5,158.5",
            "after 4.90 press b",
            "after 5.00 bob expect gaps 1",
            "after 5.00 bob expect tiles 2",
            "after 5.15 shot bob_5_gap",
            "after 22.80 shot bob_6_blink",
            "after 25.20 bob expect wall down",
            "after 25.30 shot bob_7_crumbled",
        ],
        "overlays": ["bob"],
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
