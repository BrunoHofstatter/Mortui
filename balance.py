"""Mortui — every tweakable number in the game.

Rules (CLAUDE.md, doc 00 §3):
- Game code always does `import balance` and reads `balance.X`. Never `from balance import X`.
- This file is loaded by path (mortui/core/loader.py). F5 in test mode reloads it: the new file is
  loaded on the side, `load_checks()` runs, and only if it passes are the values copied in.
- In the exe this file sits next to Mortui.exe as plain text, so it can be edited without rebuilding.
- Keep it plain Python: builtins and `os` only (the exe has no extra modules for this file).

Sections: VISUALS · CAMERA · PLAYER · PHYSICS · ARMOR · WEAPONS · CREATURES · ECONOMY · MAP · ROUNDS · DEV ·
SAVE · load checks. More sections (ENEMIES, SPAWN, ...) arrive with their slices.
"""

import os

# ==================================================================================================
# VISUALS  (doc 12 A2, A8, B6)
# ==================================================================================================
SCREEN_W = 1280                 # internal surface width (px)
SCREEN_H = 720                  # internal surface height (px)
WINDOW_SCALING = "sdl"          # "sdl" = pygame.SCALED (GPU letterbox) · "manual" = fallback (render/screen.py)
WINDOW_SCALE_FILTER = "linear"  # "linear" (smooth) or "nearest" (sharp pixels) when the window isn't 1280x720
WINDOW_MIN_W = 320              # smallest window the player can drag it to (px)
WINDOW_MIN_H = 180
FPS_CAP = 60                    # frame rate limit

TILE_PX = 20                    # 1 tile = 20 px (doc 12 A2)
CHUNK_TILES = 32                # map chunks are 32 x 32 tiles = 640 x 640 px (plan §2.3)

# Base mansion colors (doc 12 A4)
COLOR_BACKGROUND = (10, 8, 10)          # outside the mansion
COLOR_FLOOR = (0x5C, 0x3A, 0x24)        # wood floor
COLOR_WALL = (0x35, 0x26, 0x2A)         # wall top
COLOR_OUTLINE = (0x1B, 0x12, 0x16)
COLOR_CLOSET = (0x22, 0x1A, 0x1C)       # barricade closet (creature-only space)
COLOR_DOOR = (0x6E, 0x45, 0x29)         # placeholder closed door (wood furniture)
COLOR_GATE = (0x5A, 0x5A, 0x60)         # placeholder closed gate (iron)
COLOR_PLANK = (0x8A, 0x62, 0x3A)        # placeholder plank row

FLOOR_CHECKER = 6               # brightness difference of the floor checker pattern (0 = flat)
OBSTACLE_TALL_DARKEN = 0.55     # `O` tiles: floor color x this (darker = tall, blocks shots)
OBSTACLE_LOW_LIGHTEN = 0.35     # `+` tiles: floor color mixed this much toward white (lighter = low)
OBSTACLE_OUTLINE_PX = 1

# Room tints (doc 12 B6), keyed by room NAME. Mixed into floor, walls and props at low strength.
ROOM_TINTS = {
    "Music Room":     (0xFF, 0x9A, 0x8A),
    "Ballroom":       (0xFF, 0xD9, 0x8A),
    "Dining Room":    (0xFF, 0xB8, 0x5A),
    "Kitchen":        (0xA8, 0xB4, 0xC0),
    "Trophy Room":    (0xA8, 0xB0, 0x60),
    "Reception Hall": (0xEF, 0xE4, 0xCC),
    "Library":        (0xC0, 0x8A, 0x50),
    "Garden":         (0x6A, 0x88, 0xFF),
    "Taxidermy Room": (0x8A, 0x80, 0x70),
    "Master Bedroom": (0xD8, 0x78, 0x90),
    "Alchemy Lab":    (0xC0, 0x90, 0x6A),
}
ROOM_TINT_STRENGTH = 0.10
ROOM_TINT_STRENGTH_OVERRIDE = {"Garden": 0.30}   # the Garden's moonlight is stronger

# Fonts (doc 12 A8): files in assets/fonts/, sizes per role
FONT_FILES = {
    "title": "IMFellEnglishSC-Regular.ttf",
    "message": "SpecialElite-Regular.ttf",
    "ui": "Oswald.ttf",
}
FONT_SIZE_TITLE = 48
FONT_SIZE_MESSAGE = 22
FONT_SIZE_UI = 18
FONT_SIZE_DEV = 14              # watermark, FPS, dev messages (UI font)
COLOR_TITLE_TEXT = (0xC3, 0x9A, 0x4C)   # gold trim
COLOR_DEV_TEXT = (150, 150, 150)        # watermark gray
COLOR_DEV_ERROR = (230, 90, 80)
COLOR_DEV_OK = (140, 210, 140)
TEXT_CACHE_MAX = 512           # rendered texts kept before the cache is cleared
DEV_PANEL_ALPHA = 190
DEV_TEXT_MARGIN = 6

# Console (doc 13 §3) and dev panels / event log tail (doc 13 §6.3, §6.4)
FONT_SIZE_CONSOLE = 16
CONSOLE_HEIGHT_FRACTION = 0.5           # the console covers the top half of the screen
CONSOLE_ALPHA = 225                     # 0-255, background opacity
COLOR_CONSOLE_BG = (12, 10, 14)
COLOR_CONSOLE_TEXT = (210, 205, 195)    # command output
COLOR_CONSOLE_ECHO = (130, 160, 200)    # the command line you typed, echoed
COLOR_CONSOLE_INPUT = (240, 235, 220)   # the input line
COLOR_CONSOLE_BORDER = (0xC3, 0x9A, 0x4C)
CONSOLE_CURSOR_BLINK = 0.5              # s per cursor on / off
CONSOLE_SCROLL_LINES = 3                # lines per mouse-wheel notch / Page Up is a half screen
CONSOLE_KEY_REPEAT = (400, 35)          # ms: held key repeats after / every (console only)
COLOR_DEV_PANEL_TITLE = (0xC3, 0x9A, 0x4C)
COLOR_DEV_LOG = (175, 170, 160)         # event log tail
DEV_PANEL_WIDTH = 300                   # px, left side panels and the event log tail

# Dev overlays (doc 13 §6.1): drawn in the world by the renderer, test mode only
OVERLAY_FONT_SIZE = 11                  # tile letters and object labels
OVERLAY_TILE_ALPHA = 90                 # 0-255, `tiles` overlay fill
OVERLAY_TILE_COLORS = {                 # `tiles` overlay: one color per tile kind (world/mapstate.py)
    "wall": (150, 150, 160),
    "tall": (230, 70, 60),              # `O`: blocks walking and shots
    "low": (90, 210, 110),              # `+`: blocks walking, shots pass over
    "door_closed": (240, 160, 40),
    "door_open": (250, 230, 120),
    "plank": (240, 220, 60),
    "closet": (170, 90, 220),
}
OVERLAY_OBJECT_COLORS = {               # `objects` overlay: footprint outline per map object type
    "door": (240, 160, 40),
    "gate": (200, 200, 220),
    "barricade": (240, 220, 60),
    "player_start": (90, 220, 255),
    "perk_station": (255, 120, 200),
    "armor_station": (150, 180, 255),
    "power_switch": (255, 240, 90),
    "lucky_chest": (255, 200, 60),
    "upgrade_machine": (120, 255, 200),
    "specialis_machine": (120, 255, 200),
    "rota_fortunae": (255, 120, 90),
    "clue": (200, 255, 120),
    "boss_spot": (255, 70, 70),
}
OVERLAY_OBJECT_DEFAULT_COLOR = (255, 255, 255)   # a type missing from the list above
OVERLAY_BARRICADE_FILL = {              # `objects` overlay: barricade parts (filled at OVERLAY_TILE_ALPHA)
    "planks": (240, 220, 60),
    "closet": (170, 90, 220),
    "front": (90, 220, 255),
}
OVERLAY_LINE_PX = 2                     # outline width
OVERLAY_HITBOX_COLOR = (90, 230, 255)   # `hitboxes` (F3): the player's collision circle
OVERLAY_INTERACT_COLOR = (255, 230, 120)    # `hitboxes`: interact radius
OVERLAY_FACING_COLOR = (255, 255, 255)  # `hitboxes`: the aim line
OVERLAY_LABEL_ALPHA = 170               # 0-255, dark box behind object labels
OVERLAY_CREATURE_COLOR = (255, 130, 90) # `hitboxes`: creature circles
OVERLAY_SHOT_COLOR = (255, 240, 120)    # `shots`: rays
OVERLAY_SHOT_HIT_COLOR = (255, 90, 70)  # `shots`: hit points (numbered in hit order)
OVERLAY_SHOT_WALL_COLOR = (170, 170, 170)   # `shots`: where a ray stopped (wall / range)
OVERLAY_MELEE_COLOR = (150, 220, 255)   # `shots`: melee arcs

# Death screen (slice 3 stand-in for doc 12 D2 step 4; slow motion, fade and stats arrive in slices 9-10)
COLOR_DEATH_TEXT = (0xA8, 0x32, 0x3C)   # "Mortuus es" (title font)
DEATH_OVERLAY_ALPHA = 200               # 0-255, darkness over the world
FONT_SIZE_DEATH = 96
COLOR_BUTTON = (0x2A, 0x20, 0x22)
COLOR_BUTTON_HOVER = (0x45, 0x33, 0x2C)
COLOR_BUTTON_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_BUTTON_BORDER = (0xC3, 0x9A, 0x4C)
BUTTON_SIZE = (220, 56)                 # px
BUTTON_GAP = 40                         # px between the title and the button

# Look chain (render/assets.py): SVGs are rasterized at hitbox size x this
SVG_SCALE = 1.0
SHAPE_FALLBACK_COLOR = (200, 0, 200)    # labeled shape when a look has no PNG/SVG (loud on purpose)

# Player look (doc 12 B1): SVG parts (assets/svg/player_*.svg, drawn facing right = +x) moved by code
# (render/rigs.py). Sizes and points are in TILES, in the player's own frame: +x forward, +y to its right.
PLAYER_LOOK = "player"                  # parts: <look>_body, <look>_head, <look>_arm
PLAYER_BODY_SIZE = (0.8, 1.5)           # shoulders oval: depth (forward), width (side to side)
PLAYER_HEAD_SIZE = 0.82                 # head circle diameter
PLAYER_ARM_SIZE = (0.78, 0.32)          # sleeve + hand: length, thickness
PLAYER_SHOULDER = (0.0, 0.56)           # right shoulder (the left one is mirrored)
PLAYER_HANDS = (0.9, 0.14)              # where the right hand holds the weapon (left mirrored)
PLAYER_HANDS_SPRINT = (0.55, 0.42)      # sprint: weapon lowered, hands back at the sides
PLAYER_HEAD_FORWARD = 0.06              # head center ahead of the shoulders
RIG_ANGLE_STEP = 5                      # degrees: rotations are cached in these steps (CLAUDE.md)
RIG_SCALE_STEPS = (0.97, 0.985, 1.0, 1.015, 1.03)   # body scales cached for breathing
PLAYER_BREATH_SCALE = 0.03              # idle: body scale 1 +/- this
PLAYER_BREATH_PERIOD = 2.6              # s per breath
PLAYER_SWAY_WALK = 6.0                  # walk: shoulder sway, degrees each side
PLAYER_SWAY_SPRINT = 12.0               # sprint: bigger sway
PLAYER_STRIDE_TILES = 1.8               # tiles walked per full sway (left + right)
PLAYER_ARM_SWING = 0.12                 # tiles the hands move forward / back with the sway
PLAYER_HURT_FLASH = 0.12                # s the player is drawn white after a hit
PLAYER_HURT_SHOVE = 0.25                # tiles: visual shove along the push, shrinking over the flash
COLOR_PLAYER_DEAD_TINT = (120, 110, 110)    # multiplied into the rig once dead

# Weapons look (doc 12 B2). Held sprites: top view, drawn pointing right (+x), <key>_held.svg; icons
# (side view, <key>_icon.svg) are for the HUD and menus (slice 9). Sizes in tiles: length, thickness.
WEAPON_HELD_SIZE = {"pistol": (0.95, 0.34), "knife": (0.9, 0.24)}
WEAPON_HELD_GRIP = {"pistol": 0.22, "knife": 0.3}   # tiles from the sprite's center back to the grip (in the hand)
WEAPON_ICON_SIZE = (2.4, 1.2)
PLAYER_HANDS_MELEE = (0.78, 0.36)       # right hand holding a melee weapon
PLAYER_HANDS_MELEE_LEFT = (0.5, -0.46)  # left hand resting while the right one holds the melee weapon
RECOIL_KICK = 0.14                      # tiles the hands and gun jump back on a shot
RECOIL_TIME = 0.08                      # s the kick takes to settle
RELOAD_TILT = 40                        # degrees the held gun tilts while it reloads (it also dips)
RELOAD_DIP = 0.2                        # tiles the hands pull in while reloading
SPRINT_WEAPON_TURN = 55                 # degrees the lowered gun turns outward while sprinting
SWING_ANIM_TIME = 0.2                   # s the melee arm sweep takes (the hit lands at the weapon's hit_delay)

# Shot effects (doc 12 B2, B7): every player shot has a white-gold core; the weapon's color is the glow.
TRACER_TIME = 0.05                      # s a tracer stays
TRACER_CORE_PX = 1
TRACER_GLOW_PX = 3
COLOR_SHOT_CORE = (0xFF, 0xF4, 0xD6)
SHOT_GLOW = {"pistol": (0xE6, 0xBE, 0x5A)}          # per weapon; missing = COLOR_SHOT_GLOW_DEFAULT
COLOR_SHOT_GLOW_DEFAULT = (0xE6, 0xBE, 0x5A)
MUZZLE_FORWARD = 1.15                   # tiles from the player's center to the muzzle (visual only)
MUZZLE_FLASH_TIME = 0.05
MUZZLE_FLASH_RADIUS = 0.45              # tiles
COLOR_MUZZLE_FLASH = (0xFF, 0xE0, 0x9A)
SPARK_TIME = 0.12                       # s the spark where a shot lands stays
SPARK_COUNT = 5
SPARK_LENGTH = 0.35                     # tiles
COLOR_SPARK = (0xFF, 0xDC, 0x96)
COLOR_SPARK_WALL = (0xC8, 0xB4, 0x96)   # sparks + dust on walls / tall obstacles
SWING_ARC_TIME = 0.14                   # s the pale knife arc stays
SWING_ARC_PX = 3
COLOR_SWING_ARC = (0xE6, 0xE1, 0xD2)
EFFECTS_MAX = 240                       # live effects kept (the oldest go first)
CREATURE_HIT_FLASH = 0.08               # s a creature is drawn white after a hit

# Crosshair + minimal ammo text (doc 12 C1, C2; the full HUD is slice 9). Pixel sizes.
CROSSHAIR_DOT_PX = 2
CROSSHAIR_RING_PX = 10
CROSSHAIR_RING_WIDTH = 2
COLOR_CROSSHAIR = (0xF2, 0xD7, 0x8A)    # white-gold
COLOR_CROSSHAIR_RING_BG = (0x5A, 0x50, 0x3C)
HUD_MARGIN = 18
FONT_SIZE_AMMO = 30
COLOR_AMMO_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_AMMO_EMPTY = (0xC8, 0x50, 0x46)

# Firing-lane dummy (doc 13 §13.5): a round target, no rotation
DUMMY_LOOK = "dummy"
COLOR_DUMMY_DEAD_TINT = (90, 80, 70)    # multiplied in while it waits to stand up again

# ==================================================================================================
# CAMERA  (doc 01 §9)
# ==================================================================================================
CAMERA_FREE_SPEED = 40.0        # tiles / s, free camera in the sandbox (WASD / arrows)
CAMERA_FREE_FAST_MULT = 3.0     # x speed while Shift is held
CAMERA_LOOKAHEAD = 0.18         # lean toward the mouse: fraction of its offset from the screen center
CAMERA_SMOOTHING = 10.0         # follow speed, 1/s (frame-rate independent: 1 - e^(-k dt) per frame)
CAMERA_ZOOM_MIN = 0.25          # `cam zoom` limits (test mode: zoom out to see a whole flow field)
CAMERA_ZOOM_MAX = 2.0

# ==================================================================================================
# PLAYER  (doc 01 §1-§5, §10) — distances in tiles, speeds in tiles / s, times in s
# ==================================================================================================
PLAYER_MAX_HP = 20              # 5 hearts x 4 pieces
DEATH_EPSILON = 0.001           # HP below this counts as 0
REGEN_DELAY = 10.0              # s without damage before the first pulse (the first pulse is right then)
REGEN_AMOUNT = 4                # HP per pulse (1 heart)
REGEN_INTERVAL = 1.5            # s between pulses
PLAYER_SPEED = 8.0              # base walk speed (doc 05 §5.2 assumes ~8)
PLAYER_ACCEL_TIME = 0.05        # s from standing to full speed (snappy)
PLAYER_DECEL_TIME = 0.06        # s from full speed to standing
WALK_MULTIPLIER = 1.0           # speed multipliers; bonuses (perks, upgrades) are ADDED to these (doc 05 §2)
SPRINT_MULTIPLIER = 1.5
SPEED_CAP_WALK = 1.8            # safety caps on the multipliers with every bonus (doc 05 §2)
SPEED_CAP_SPRINT = 2.2
PLAYER_HITBOX_RADIUS = 0.6      # collision circle (diameter 1.2: fits the map's 2-wide gaps)
INVULN_TIME = 0.2               # s after a hit: blocks damage and knockback (not body blocking)
HIT_KNOCKBACK = 6.0             # start speed of a hit's push (push distance = speed / decay = 0.5 tiles)
KNOCKBACK_DECAY = 12.0          # 1/s: the push speed shrinks by e^(-decay x dt)
HIT_KNOCKBACK_MAX = 9.0         # cap on the push speed when a new push adds to a running one
KNOCKBACK_STOP = 0.05           # pushes slower than this stop
INTERACT_RADIUS = 1.5           # how close interactables must be (used from slice 6; shown by `hitboxes`)
TELEPORT_SEARCH = 40            # tiles: `tp` looks this far for a free spot
DEV_HIT_DISTANCE = 1.0          # `damage ... from=<side>`: the fake attacker stands this far away

# ==================================================================================================
# PHYSICS  (world/physics.py: circles vs tiles)
# ==================================================================================================
PHYSICS_MAX_STEP = 0.25         # tiles: moves are split into steps no longer than this (no tunneling)
PHYSICS_PUSH_PASSES = 6         # push-out passes per step, deepest overlap first (corners need 2)
TIME_EPSILON = 1e-6             # s: timers count as reached this early (float sums like 9.9999999)

# ==================================================================================================
# ARMOR  (doc 01 §4)
# ==================================================================================================
ARMOR_PIECES = ("helmet", "chestplate", "leggings", "boots")
ARMOR_WEAK = {"helmet": 2, "chestplate": 4, "leggings": 4, "boots": 2}       # full set 12
ARMOR_STRONG = {"helmet": 4, "chestplate": 6, "leggings": 6, "boots": 4}     # full set 20
DEFENSE_PER_POINT = 0.03        # damage blocked per defense point
MAX_DAMAGE_REDUCTION = 0.60     # safety cap (applied after armor pierce)

# ==================================================================================================
# WEAPONS  (doc 05 §2, §5, §7; doc 01 §6-§7) — damage in HP, times in s, distances in tiles
# ==================================================================================================
GUN_MAX_RANGE = 30.0            # default range of instant-hit shots (about the screen edge)
RELOAD_TIME_DEFAULT = 1.2       # shared reload time; a gun's "reload_time" overrides it
CLICK_BUFFER = 0.1              # a click this early before the weapon is ready is remembered
WEAPON_SWITCH_TIME = 0.1        # (0.01 with Fast Hands, slice 20)
WEAPON_SLOTS = 2                # gun slots (3 with +1 Weapon Slot, slice 20)
STARTING_GUNS = ("pistol",)     # slot 1, slot 2 ... (doc 01 §1)
STARTING_MELEE = "knife"

# Per weapon (doc 05 §5). "type": "gun" | "melee".
# Guns: "fire_mode" auto | semi, "shot" hitscan, "fire_interval" start-to-start, "magazine", "reserve" (what
# a fresh gun comes with), "reload_time" (None = RELOAD_TIME_DEFAULT), "range" (None = GUN_MAX_RANGE),
# "pierce" (creatures it goes through after the first), "knockback" (tiles of push on kb_resist 0).
# Melee (doc 01 §6 names them KNIFE_*): "arc" (degrees), "reach" (tiles, measured to the creature's edge),
# "cooldown" (from the swing; counts while holstered), "hit_delay", "interrupts" (cancels wind-ups).
# Only built weapons are listed: the chest and the `weapon` command offer exactly these.
WEAPONS = {
    "pistol": {"type": "gun", "fire_mode": "auto", "shot": "hitscan", "damage": 25, "fire_interval": 0.20,
               "magazine": 10, "reserve": 290, "reload_time": None, "range": None, "pierce": 0,
               "knockback": 0.0},
    "knife": {"type": "melee", "damage": 15, "knockback": 3.0, "arc": 90, "reach": 1.6, "cooldown": 2.0,
              "hit_delay": 0.10, "interrupts": True},
}

# ==================================================================================================
# CREATURES  (doc 05 §2 knockback; the full ENEMIES table arrives in slice 5)
# ==================================================================================================
CREATURE_KNOCKBACK_DECAY = 8.0  # 1/s: a push of D tiles starts at D x this tiles / s and slows by e^(-decay t)
CREATURE_KNOCKBACK_STOP = 0.05  # pushes slower than this (tiles / s) stop

# Firing-lane dummy (doc 13 §13.5): a target that doesn't move or attack (knockback still pushes it).
DUMMY_HP = 100                  # a round-1 Zombie
DUMMY_HITBOX_RADIUS = 0.8       # a Zombie's (1.6 tiles across, doc 05 §5.2)
DUMMY_RESPAWN_TIME = 1.0        # s after a kill until it stands up again with full HP (respawn=off: it stays dead)
DUMMY_SPAWN_DISTANCE = 3.0      # `dummy` with no dist=: tiles edge to edge in front of the player
DUMMY_LINE_GAP = 0.6            # `dummy n=5`: tiles between neighbors, edge to edge
DUMMY_SEARCH = 6                # tiles to look for a free spot
DUMMY_MAX = 60                  # dummies alive at once
LANE_DPS_WINDOWS = (3.0, 10.0)  # s: the `dummy` panel's damage-per-second windows
LANE_STREAK_SLACK = 1.5         # a burst streak breaks when two hits are further apart than interval x this
LANE_HITS_KEEP = 2000           # hits the lane remembers

# ==================================================================================================
# ECONOMY  (doc 11 §1, §5)
# ==================================================================================================
COINS_PER_HP = 0.5              # coins per HP a hit actually removes (x the creature's coin_mult)
STARTING_COINS = 200
LEDGER_KEEP = 500               # coin ledger lines kept in memory (the log file keeps all of them)

# ==================================================================================================
# MAP
# ==================================================================================================
MAP_NAME = "mansion_final"      # maps/<name>.txt + .json

# ==================================================================================================
# ROUNDS  (doc 04 §8) — the source of truth is design/04-rounds-list.py, never edited here.
# In the exe the build copies it next to Mortui.exe as rounds_list.py.
# ==================================================================================================
def _load_rounds():
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "design", "04-rounds-list.py"), os.path.join(here, "rounds_list.py")):
        if os.path.exists(path):
            scope = {}
            with open(path, encoding="utf-8") as f:
                exec(compile(f.read(), path, "exec"), scope)
            return scope.get("ROUNDS"), path
    return None, None


ROUNDS, ROUNDS_FILE = _load_rounds()

# ==================================================================================================
# DEV  (doc 13 §17)
# ==================================================================================================
DT_CAP = 0.05                   # s, longest frame step (window drag freeze, doc 00 §3)
DEV_STEP_TIME = 1 / 60          # one step while frozen (F8)
DEV_TIMESCALE_MIN = 0.05
DEV_TIMESCALE_MAX = 4.0
DEV_TIMESCALE_PRESETS = (1, 0.25, 0.1)
DEV_LOG_TAIL = 8                # event log lines on screen
DEV_BUG_LOG_LINES = 200
DEV_SHOT_TRACE_TIME = 2.0       # s
DEV_PERF_GRAPH_TIME = 5         # s
DEV_SMOKE_TIME = 3              # s of game time per scenario in --smoke
DEV_SMOKE_TIMESCALE = 4.0       # --smoke runs every scenario at this timescale
DEV_AUTOMATION_STEP = 1 / 60    # automation (--run, --shots, --smoke): fixed real time per frame, no waiting
DEV_TICK_BUDGET_MULT = 12       # automation tick budget: frames allowed = needed frames x this + EXTRA ...
DEV_TICK_BUDGET_EXTRA = 120     # ... so a slow timescale (0.1x) still fits, but a stuck pause owner fails
DEV_BUG_HASH_CHARS = 12         # length of the file hashes written in a bug record
DEV_MESSAGE_TIME = 6.0          # s a dev message (e.g. the F5 result) stays on screen
DEV_FPS_SMOOTHING = 0.1         # FPS counter: weight of the newest frame
DEV_RELOAD_SHOW_NAMES = 6       # changed names listed in the F5 message
DEV_DEFAULT_SEED = 1042         # match seed in test mode when no --seed / scenario seed is given
DEV_LOG_FILES_KEEP = 40         # older dev/logs/*.log files are deleted
DEV_CONSOLE_HISTORY_MAX = 300   # command lines kept in dev/console_history.txt
DEV_CONSOLE_LINES_MAX = 600     # console scrollback lines
DEV_CONSOLE_FREEZE = True       # the console pauses the game while open (`console_freeze off`)
DEV_PANELS_DEFAULT = ("player",)    # panels shown at start (F4 hides / shows them all)
DEV_LOG_TAIL_QUIET = ("weapon", "coins")   # kinds the on-screen log tail skips (shots, ledger) unless
                                           # `log filter` names them; the log file always has everything
# The power task clock stops only under these pause owners (doc 07 §5: the pause menu freezes it).
# The console too, so typing a command never uses up task time.
TASK_CLOCK_PAUSE_OWNERS = ("pause", "console")

# ==================================================================================================
# SAVE  (doc 12 D5) — what a fresh save holds. Test mode uses an in-memory save that starts from these
# every launch (doc 13 §2): `save show|set|reset`. save.json itself arrives in slice 9, settings in 24.
# ==================================================================================================
SAVE_DEFAULTS = {
    "best_round_easy": 0,
    "best_round_hard": 0,
    "power_hint_matches": 0,    # matches played with the power hint shown (doc 07 §2)
    "hints_seen": [],           # first-time hints already shown (doc 12 C6)
}


# ==================================================================================================
# Reload rules (F5, doc 13 §9)
# ==================================================================================================
# F5 keeps the OLD value of these until the game is restarted (window and map geometry).
RESTART_ONLY = ("SCREEN_W", "SCREEN_H", "WINDOW_SCALING", "WINDOW_SCALE_FILTER", "TILE_PX", "CHUNK_TILES")
# F5 takes these, but they are baked into the map chunks: they show after `reload map` (slice 1) or a restart.
NEEDS_MAP_RELOAD = ("MAP_NAME", "COLOR_BACKGROUND", "COLOR_FLOOR", "COLOR_WALL", "COLOR_OUTLINE",
                    "COLOR_CLOSET", "FLOOR_CHECKER", "OBSTACLE_TALL_DARKEN", "OBSTACLE_LOW_LIGHTEN",
                    "OBSTACLE_OUTLINE_PX", "ROOM_TINTS", "ROOM_TINT_STRENGTH", "ROOM_TINT_STRENGTH_OVERRIDE")


# ==================================================================================================
# Load checks — run at start and on every reload. Return a list of error strings (empty = OK).
# ==================================================================================================
def load_checks():
    errors = []

    g = globals()

    def need(cond, msg):
        if not cond:
            errors.append(msg)

    def is_int(v):
        return isinstance(v, int) and not isinstance(v, bool)

    def is_num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def is_rgb(v):
        return isinstance(v, tuple) and len(v) == 3 and all(is_int(c) and 0 <= c <= 255 for c in v)

    # Every COLOR_* value is an RGB tuple (a bad color would crash the next frame).
    for name in sorted(k for k in g if k.startswith("COLOR_")):
        need(is_rgb(g[name]), f"{name} must be an (r, g, b) tuple of whole numbers 0-255")
    need(is_rgb(SHAPE_FALLBACK_COLOR), "SHAPE_FALLBACK_COLOR must be an (r, g, b) tuple")
    # Whole numbers > 0 (pixel sizes, counts).
    for name in ("SCREEN_W", "SCREEN_H", "WINDOW_MIN_W", "WINDOW_MIN_H", "TILE_PX", "CHUNK_TILES",
                 "FONT_SIZE_TITLE", "FONT_SIZE_MESSAGE", "FONT_SIZE_UI", "FONT_SIZE_DEV", "TEXT_CACHE_MAX",
                 "DEV_LOG_TAIL", "DEV_BUG_LOG_LINES", "DEV_RELOAD_SHOW_NAMES",
                 "FONT_SIZE_CONSOLE", "CONSOLE_SCROLL_LINES", "DEV_PANEL_WIDTH", "DEV_LOG_FILES_KEEP",
                 "DEV_CONSOLE_HISTORY_MAX", "DEV_CONSOLE_LINES_MAX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("FLOOR_CHECKER", "OBSTACLE_OUTLINE_PX", "DEV_TEXT_MARGIN"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    # Numbers > 0.
    for name in ("FPS_CAP", "SVG_SCALE", "CAMERA_FREE_SPEED", "CAMERA_SMOOTHING", "DEV_STEP_TIME",
                 "DEV_SHOT_TRACE_TIME", "DEV_PERF_GRAPH_TIME", "DEV_SMOKE_TIME", "DEV_MESSAGE_TIME",
                 "CONSOLE_CURSOR_BLINK", "CAMERA_ZOOM_MIN", "CAMERA_ZOOM_MAX"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")

    need(SCREEN_W * 9 == SCREEN_H * 16, "SCREEN_W x SCREEN_H must be 16:9")
    need(WINDOW_MIN_W <= SCREEN_W and WINDOW_MIN_H <= SCREEN_H, "WINDOW_MIN_W/H must not be bigger than the screen")
    need(WINDOW_SCALING in ("sdl", "manual"), "WINDOW_SCALING must be 'sdl' or 'manual'")
    need(WINDOW_SCALE_FILTER in ("linear", "nearest"), "WINDOW_SCALE_FILTER must be 'linear' or 'nearest'")
    need(is_num(ROOM_TINT_STRENGTH) and 0 <= ROOM_TINT_STRENGTH <= 1, "ROOM_TINT_STRENGTH must be 0..1")
    for name, s in ROOM_TINT_STRENGTH_OVERRIDE.items():
        need(is_num(s) and 0 <= s <= 1, f"ROOM_TINT_STRENGTH_OVERRIDE[{name!r}] must be 0..1")
        need(name in ROOM_TINTS, f"ROOM_TINT_STRENGTH_OVERRIDE names unknown room {name!r}")
    for name, rgb in ROOM_TINTS.items():
        need(is_rgb(rgb), f"ROOM_TINTS[{name!r}] must be an (r, g, b) tuple")
    need(isinstance(FONT_FILES, dict) and set(FONT_FILES) == {"title", "message", "ui"}
         and all(isinstance(v, str) for v in FONT_FILES.values()), "FONT_FILES needs exactly title, message, ui")
    need(is_num(OBSTACLE_TALL_DARKEN) and 0 <= OBSTACLE_TALL_DARKEN <= 1, "OBSTACLE_TALL_DARKEN must be 0..1")
    need(is_num(OBSTACLE_LOW_LIGHTEN) and 0 <= OBSTACLE_LOW_LIGHTEN <= 1, "OBSTACLE_LOW_LIGHTEN must be 0..1")
    need(is_int(DEV_PANEL_ALPHA) and 0 <= DEV_PANEL_ALPHA <= 255, "DEV_PANEL_ALPHA must be a whole number 0-255")
    need(is_num(DEV_FPS_SMOOTHING) and 0 < DEV_FPS_SMOOTHING <= 1, "DEV_FPS_SMOOTHING must be in (0, 1]")
    need(isinstance(PLAYER_LOOK, str) and PLAYER_LOOK, "PLAYER_LOOK must be a look key")
    need(isinstance(MAP_NAME, str) and MAP_NAME, "MAP_NAME must be a map name")
    need(is_num(CAMERA_FREE_FAST_MULT) and CAMERA_FREE_FAST_MULT >= 1, "CAMERA_FREE_FAST_MULT must be >= 1")
    need(is_num(CAMERA_LOOKAHEAD) and 0 <= CAMERA_LOOKAHEAD <= 1, "CAMERA_LOOKAHEAD must be 0..1")
    need(is_num(DT_CAP) and 0 < DT_CAP <= 0.25, "DT_CAP must be in (0, 0.25]")
    need(is_num(DEV_TIMESCALE_MIN) and is_num(DEV_TIMESCALE_MAX)
         and 0 < DEV_TIMESCALE_MIN <= 1 <= DEV_TIMESCALE_MAX, "timescale limits must surround 1")
    need(len(DEV_TIMESCALE_PRESETS) > 0
         and all(is_num(p) and DEV_TIMESCALE_MIN <= p <= DEV_TIMESCALE_MAX for p in DEV_TIMESCALE_PRESETS),
         "DEV_TIMESCALE_PRESETS must be inside the timescale limits")
    need(is_num(CONSOLE_HEIGHT_FRACTION) and 0.1 <= CONSOLE_HEIGHT_FRACTION <= 1,
         "CONSOLE_HEIGHT_FRACTION must be 0.1..1")
    need(isinstance(CONSOLE_KEY_REPEAT, tuple) and len(CONSOLE_KEY_REPEAT) == 2
         and all(is_int(v) and v > 0 for v in CONSOLE_KEY_REPEAT), "CONSOLE_KEY_REPEAT must be (delay ms, interval ms)")
    need(is_int(CONSOLE_ALPHA) and 0 <= CONSOLE_ALPHA <= 255, "CONSOLE_ALPHA must be a whole number 0-255")
    need(is_num(CAMERA_ZOOM_MIN) and is_num(CAMERA_ZOOM_MAX) and 0 < CAMERA_ZOOM_MIN <= 1 <= CAMERA_ZOOM_MAX,
         "CAMERA_ZOOM_MIN / MAX must surround 1")
    need(is_int(DEV_DEFAULT_SEED) and DEV_DEFAULT_SEED >= 0, "DEV_DEFAULT_SEED must be a whole number >= 0")
    need(isinstance(DEV_CONSOLE_FREEZE, bool), "DEV_CONSOLE_FREEZE must be True or False")
    owners = ("menu", "chest", "power", "console", "freeze", "pause")
    need(isinstance(TASK_CLOCK_PAUSE_OWNERS, tuple) and all(o in owners for o in TASK_CLOCK_PAUSE_OWNERS),
         f"TASK_CLOCK_PAUSE_OWNERS must be a tuple of pause owners ({', '.join(owners)})")
    need(isinstance(DEV_PANELS_DEFAULT, tuple) and all(isinstance(p, str) for p in DEV_PANELS_DEFAULT),
         "DEV_PANELS_DEFAULT must be a tuple of panel names")
    # Automation and overlays (slice 2)
    for name in ("DEV_SMOKE_TIMESCALE", "DEV_AUTOMATION_STEP"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(DEV_SMOKE_TIMESCALE) and DEV_TIMESCALE_MIN <= DEV_SMOKE_TIMESCALE <= DEV_TIMESCALE_MAX,
         "DEV_SMOKE_TIMESCALE must be inside the timescale limits")
    need(is_num(DEV_AUTOMATION_STEP) and DEV_AUTOMATION_STEP <= DT_CAP, "DEV_AUTOMATION_STEP must be <= DT_CAP")
    need(is_num(DEV_TICK_BUDGET_MULT) and DEV_TICK_BUDGET_MULT >= 1, "DEV_TICK_BUDGET_MULT must be >= 1")
    for name in ("DEV_TICK_BUDGET_EXTRA", "DEV_BUG_HASH_CHARS", "OVERLAY_FONT_SIZE", "OVERLAY_LINE_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("OVERLAY_TILE_ALPHA", "OVERLAY_LABEL_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    tile_kinds = ("wall", "tall", "low", "door_closed", "door_open", "plank", "closet")
    need(isinstance(OVERLAY_TILE_COLORS, dict) and set(OVERLAY_TILE_COLORS) == set(tile_kinds)
         and all(is_rgb(c) for c in OVERLAY_TILE_COLORS.values()),
         f"OVERLAY_TILE_COLORS needs an (r, g, b) for each of: {', '.join(tile_kinds)}")
    need(isinstance(OVERLAY_OBJECT_COLORS, dict) and all(is_rgb(c) for c in OVERLAY_OBJECT_COLORS.values()),
         "OVERLAY_OBJECT_COLORS values must be (r, g, b) tuples")
    need(is_rgb(OVERLAY_OBJECT_DEFAULT_COLOR), "OVERLAY_OBJECT_DEFAULT_COLOR must be an (r, g, b) tuple")
    need(isinstance(OVERLAY_BARRICADE_FILL, dict) and set(OVERLAY_BARRICADE_FILL) == {"planks", "closet", "front"}
         and all(is_rgb(c) for c in OVERLAY_BARRICADE_FILL.values()),
         "OVERLAY_BARRICADE_FILL needs an (r, g, b) for planks, closet and front")
    # Save defaults: plain values the `save set` command can parse.
    need(isinstance(SAVE_DEFAULTS, dict) and all(isinstance(k, str) and " " not in k for k in SAVE_DEFAULTS),
         "SAVE_DEFAULTS must be a dict with one-word names")
    for key, value in (SAVE_DEFAULTS.items() if isinstance(SAVE_DEFAULTS, dict) else ()):
        need(isinstance(value, (bool, int, float, str)) or
             (isinstance(value, list) and all(isinstance(v, str) for v in value)),
             f"SAVE_DEFAULTS[{key!r}] must be a number, text, True/False or a list of texts")
    # Player, physics, armor (slice 3)
    for name in ("PLAYER_MAX_HP", "REGEN_AMOUNT"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("DEATH_EPSILON", "REGEN_DELAY", "REGEN_INTERVAL", "PLAYER_SPEED", "PLAYER_ACCEL_TIME",
                 "PLAYER_DECEL_TIME", "WALK_MULTIPLIER", "SPRINT_MULTIPLIER", "SPEED_CAP_WALK", "SPEED_CAP_SPRINT",
                 "PLAYER_HITBOX_RADIUS", "INVULN_TIME", "KNOCKBACK_DECAY", "HIT_KNOCKBACK_MAX", "KNOCKBACK_STOP",
                 "INTERACT_RADIUS", "PHYSICS_MAX_STEP", "TIME_EPSILON", "DEV_HIT_DISTANCE", "PLAYER_HEAD_SIZE",
                 "PLAYER_BREATH_PERIOD", "PLAYER_STRIDE_TILES", "PLAYER_HURT_FLASH", "FONT_SIZE_DEATH"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("HIT_KNOCKBACK", "PLAYER_BREATH_SCALE", "PLAYER_SWAY_WALK", "PLAYER_SWAY_SPRINT",
                 "PLAYER_ARM_SWING", "PLAYER_HURT_SHOVE", "PLAYER_HEAD_FORWARD"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("PHYSICS_PUSH_PASSES", "TELEPORT_SEARCH", "RIG_ANGLE_STEP", "BUTTON_GAP"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_num(PHYSICS_MAX_STEP) and PHYSICS_MAX_STEP < PLAYER_HITBOX_RADIUS,
         "PHYSICS_MAX_STEP must be smaller than PLAYER_HITBOX_RADIUS (or moves could tunnel)")
    need(is_num(PLAYER_HITBOX_RADIUS) and PLAYER_HITBOX_RADIUS < 1.0,
         "PLAYER_HITBOX_RADIUS must be under 1 tile (the map's narrowest gaps are 2 tiles)")
    need(is_num(DEATH_EPSILON) and DEATH_EPSILON < 0.25, "DEATH_EPSILON must be under a quarter heart (0.25 HP)")
    need(is_num(WALK_MULTIPLIER) and is_num(SPEED_CAP_WALK) and WALK_MULTIPLIER <= SPEED_CAP_WALK,
         "SPEED_CAP_WALK must be >= WALK_MULTIPLIER")
    need(is_num(SPRINT_MULTIPLIER) and is_num(SPEED_CAP_SPRINT) and SPRINT_MULTIPLIER <= SPEED_CAP_SPRINT,
         "SPEED_CAP_SPRINT must be >= SPRINT_MULTIPLIER")
    need(is_num(HIT_KNOCKBACK) and is_num(HIT_KNOCKBACK_MAX) and HIT_KNOCKBACK <= HIT_KNOCKBACK_MAX,
         "HIT_KNOCKBACK_MAX must be >= HIT_KNOCKBACK")
    need(is_num(DEFENSE_PER_POINT) and 0 <= DEFENSE_PER_POINT <= 1, "DEFENSE_PER_POINT must be 0..1")
    need(is_num(MAX_DAMAGE_REDUCTION) and 0 <= MAX_DAMAGE_REDUCTION < 1, "MAX_DAMAGE_REDUCTION must be 0..1 (not 1)")
    need(isinstance(ARMOR_PIECES, tuple) and len(ARMOR_PIECES) > 0 and all(isinstance(p, str) for p in ARMOR_PIECES),
         "ARMOR_PIECES must be a tuple of piece names")
    for name in ("ARMOR_WEAK", "ARMOR_STRONG"):
        table = g.get(name)
        need(isinstance(table, dict) and set(table) == set(ARMOR_PIECES)
             and all(is_int(v) and v >= 0 for v in table.values()),
             f"{name} needs a whole number >= 0 for each of: {', '.join(ARMOR_PIECES)}")
    for name in ("PLAYER_BODY_SIZE", "PLAYER_ARM_SIZE", "PLAYER_SHOULDER", "PLAYER_HANDS", "PLAYER_HANDS_SPRINT"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) for c in v), f"{name} must be (x, y) in tiles")
    for name in ("PLAYER_BODY_SIZE", "PLAYER_ARM_SIZE"):
        need(isinstance(g.get(name), tuple) and all(is_num(c) and c > 0 for c in g[name]), f"{name} must be > 0")
    need(isinstance(RIG_SCALE_STEPS, tuple) and len(RIG_SCALE_STEPS) > 0
         and all(is_num(v) and v > 0 for v in RIG_SCALE_STEPS), "RIG_SCALE_STEPS must be a tuple of numbers > 0")
    need(is_int(RIG_ANGLE_STEP) and 360 % RIG_ANGLE_STEP == 0, "RIG_ANGLE_STEP must divide 360")
    need(is_int(DEATH_OVERLAY_ALPHA) and 0 <= DEATH_OVERLAY_ALPHA <= 255, "DEATH_OVERLAY_ALPHA must be 0-255")
    need(isinstance(BUTTON_SIZE, tuple) and len(BUTTON_SIZE) == 2 and all(is_int(v) and v > 0 for v in BUTTON_SIZE),
         "BUTTON_SIZE must be (w, h) in px")
    for name in ("OVERLAY_HITBOX_COLOR", "OVERLAY_INTERACT_COLOR", "OVERLAY_FACING_COLOR"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    # Weapons, creatures, economy (slice 4)
    for name in ("GUN_MAX_RANGE", "RELOAD_TIME_DEFAULT", "CREATURE_KNOCKBACK_DECAY", "CREATURE_KNOCKBACK_STOP",
                 "DUMMY_HP", "DUMMY_HITBOX_RADIUS", "DUMMY_SPAWN_DISTANCE", "COINS_PER_HP", "LANE_STREAK_SLACK",
                 "TRACER_TIME", "MUZZLE_FLASH_TIME", "MUZZLE_FLASH_RADIUS", "SPARK_TIME", "SPARK_LENGTH",
                 "SWING_ARC_TIME", "CREATURE_HIT_FLASH", "RECOIL_TIME", "SWING_ANIM_TIME"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("CLICK_BUFFER", "WEAPON_SWITCH_TIME", "DUMMY_RESPAWN_TIME", "DUMMY_LINE_GAP", "STARTING_COINS",
                 "RECOIL_KICK", "RELOAD_TILT", "RELOAD_DIP", "SPRINT_WEAPON_TURN", "MUZZLE_FORWARD"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("WEAPON_SLOTS", "DUMMY_SEARCH", "DUMMY_MAX", "LANE_HITS_KEEP", "LEDGER_KEEP", "EFFECTS_MAX",
                 "SPARK_COUNT", "TRACER_CORE_PX", "TRACER_GLOW_PX", "SWING_ARC_PX", "CROSSHAIR_DOT_PX",
                 "CROSSHAIR_RING_PX", "CROSSHAIR_RING_WIDTH", "HUD_MARGIN", "FONT_SIZE_AMMO"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(isinstance(LANE_DPS_WINDOWS, tuple) and len(LANE_DPS_WINDOWS) > 0
         and all(is_num(v) and v > 0 for v in LANE_DPS_WINDOWS), "LANE_DPS_WINDOWS must be a tuple of seconds > 0")
    need(isinstance(DEV_LOG_TAIL_QUIET, tuple) and all(isinstance(k, str) for k in DEV_LOG_TAIL_QUIET),
         "DEV_LOG_TAIL_QUIET must be a tuple of event kinds")
    need(isinstance(DUMMY_LOOK, str) and DUMMY_LOOK, "DUMMY_LOOK must be a look key")
    for name in ("OVERLAY_CREATURE_COLOR", "OVERLAY_SHOT_COLOR", "OVERLAY_SHOT_HIT_COLOR", "OVERLAY_SHOT_WALL_COLOR",
                 "OVERLAY_MELEE_COLOR"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    need(isinstance(SHOT_GLOW, dict) and all(is_rgb(c) for c in SHOT_GLOW.values()),
         "SHOT_GLOW values must be (r, g, b) tuples")
    weapon_errors = check_weapons(WEAPONS)
    errors += weapon_errors
    if not weapon_errors:
        guns = [k for k, w in WEAPONS.items() if w["type"] == "gun"]
        melees = [k for k, w in WEAPONS.items() if w["type"] == "melee"]
        need(isinstance(STARTING_GUNS, tuple) and 0 < len(STARTING_GUNS) <= WEAPON_SLOTS
             and all(k in guns for k in STARTING_GUNS),
             f"STARTING_GUNS must be 1..WEAPON_SLOTS gun keys from WEAPONS ({', '.join(guns)})")
        need(STARTING_MELEE in melees, f"STARTING_MELEE must be a melee key from WEAPONS ({', '.join(melees)})")
        for key in WEAPONS:
            for table in ("WEAPON_HELD_SIZE", "WEAPON_HELD_GRIP"):
                need(key in g[table], f"{table} has no entry for weapon {key!r}")
    for key, size in WEAPON_HELD_SIZE.items():
        need(isinstance(size, tuple) and len(size) == 2 and all(is_num(v) and v > 0 for v in size),
             f"WEAPON_HELD_SIZE[{key!r}] must be (length, thickness) in tiles")
    for key, grip in WEAPON_HELD_GRIP.items():
        need(is_num(grip), f"WEAPON_HELD_GRIP[{key!r}] must be a number (tiles)")
    for name in ("PLAYER_HANDS_MELEE", "PLAYER_HANDS_MELEE_LEFT", "WEAPON_ICON_SIZE"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) for c in v), f"{name} must be (x, y) in tiles")
    for name in RESTART_ONLY + NEEDS_MAP_RELOAD:
        need(name in g, f"reload rules name unknown value {name!r}")
    need(isinstance(ROUNDS, dict) and len(ROUNDS) > 0,
         "ROUNDS not found (design/04-rounds-list.py, or rounds_list.py next to the exe)")
    return errors


def check_weapons(table):
    """WEAPONS rows (doc 05 §5 per-gun fields). Returns error strings."""
    errors = []

    def num(v, low=0.0, strict=False):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        return ok and (v > low if strict else v >= low)

    if not isinstance(table, dict) or not table:
        return ["WEAPONS must be a dict of weapon key -> stats"]
    gun_fields = {"type", "fire_mode", "shot", "damage", "fire_interval", "magazine", "reserve", "reload_time",
                  "range", "pierce", "knockback"}
    melee_fields = {"type", "damage", "knockback", "arc", "reach", "cooldown", "hit_delay", "interrupts"}
    for key, w in table.items():
        where = f"WEAPONS[{key!r}]"
        if not isinstance(w, dict) or w.get("type") not in ("gun", "melee"):
            errors.append(f"{where} must be a dict with type 'gun' or 'melee'")
            continue
        need_fields = gun_fields if w["type"] == "gun" else melee_fields
        missing = sorted(need_fields - set(w))
        if missing:
            errors.append(f"{where} is missing {', '.join(missing)}")
            continue
        if not num(w["damage"], strict=True):
            errors.append(f"{where}['damage'] must be a number > 0")
        if not num(w["knockback"]):
            errors.append(f"{where}['knockback'] must be a number >= 0")
        if w["type"] == "gun":
            if w["fire_mode"] not in ("auto", "semi"):
                errors.append(f"{where}['fire_mode'] must be 'auto' or 'semi'")
            if w["shot"] != "hitscan":
                errors.append(f"{where}['shot'] must be 'hitscan' (moving shots arrive with their guns)")
            if not num(w["fire_interval"], strict=True):
                errors.append(f"{where}['fire_interval'] must be a number > 0")
            for field in ("magazine", "reserve", "pierce"):
                v = w[field]
                low = 1 if field == "magazine" else 0
                if not (isinstance(v, int) and not isinstance(v, bool) and v >= low):
                    errors.append(f"{where}['{field}'] must be a whole number >= {low}")
            for field in ("reload_time", "range"):
                if w[field] is not None and not num(w[field], strict=True):
                    errors.append(f"{where}['{field}'] must be None (the shared default) or a number > 0")
        else:
            if not (num(w["arc"], strict=True) and w["arc"] <= 360):
                errors.append(f"{where}['arc'] must be 0..360 degrees")
            if not (num(w["reach"]) and w["reach"] >= 1.5):
                errors.append(f"{where}['reach'] must be >= 1.5 tiles (doc 05 §4: Bomb Skeleton trigger range)")
            for field in ("cooldown", "hit_delay"):
                if not num(w[field], strict=True):
                    errors.append(f"{where}['{field}'] must be a number > 0")
            if not isinstance(w["interrupts"], bool):
                errors.append(f"{where}['interrupts'] must be True or False")
    return errors
