"""Mortui — every tweakable number in the game.

Rules (CLAUDE.md, doc 00 §3):
- Game code always does `import balance` and reads `balance.X`. Never `from balance import X`.
- This file is loaded by path (mortui/core/loader.py). F5 in test mode reloads it: the new file is
  loaded on the side, `load_checks()` runs, and only if it passes are the values copied in.
- In the exe this file sits next to Mortui.exe as plain text, so it can be edited without rebuilding.
- Keep it plain Python: builtins and `os` only (the exe has no extra modules for this file).

Sections: VISUALS · CAMERA · PLAYER · PHYSICS · ARMOR · WEAPONS · CREATURES (ENEMIES) · FLOW · ECONOMY · MAP ·
ROUNDS · DEV · SAVE · load checks. More sections (SPAWN, BARRICADES, ...) arrive with their slices.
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
WINDOW_ICON_SIZE = 64            # window / taskbar icon, rasterized once from assets/svg/app_icon.svg (slice 26)
GAME_VERSION = "1.0"            # the exe's file properties and the zip name (tools/build_exe.py)
FPS_CAP = 60                    # frame rate limit

TILE_PX = 20                    # 1 tile = 20 px (doc 12 A2)
CHUNK_TILES = 32                # map chunks are 32 x 32 tiles = 640 x 640 px (plan §2.3)

# Base mansion colors (doc 12 A4)
COLOR_BACKGROUND = (10, 8, 10)          # outside the mansion
COLOR_FLOOR = (0x5C, 0x3A, 0x24)        # wood floor
COLOR_WALL = (0x35, 0x26, 0x2A)         # wall top
COLOR_OUTLINE = (0x1B, 0x12, 0x16)
COLOR_CLOSET = (0x22, 0x1A, 0x1C)       # barricade closet (creature-only space)
COLOR_DOOR = (0x6E, 0x45, 0x29)         # door wood (the doors are SVGs since slice 8; kept for the minimap)
COLOR_GATE = (0x5A, 0x5A, 0x60)         # gate iron (SVGs since slice 8; kept for the minimap)
COLOR_PLANK = (0x8A, 0x62, 0x3A)        # plank wood (boards are SVGs since slice 6; kept for the minimap)

FLOOR_CHECKER = 6               # brightness difference of the floor checker pattern (0 = flat)
OBSTACLE_TALL_DARKEN = 0.55     # `O` tiles: floor color x this (darker = tall, blocks shots)
OBSTACLE_LOW_LIGHTEN = 0.35     # `+` tiles: floor color mixed this much toward white (lighter = low)
OBSTACLE_OUTLINE_PX = 1

# Props (doc 12 A3, B6; slice 11): every obstacle group is drawn once into the map chunks: a soft drop shadow,
# a base block in the furniture color (tinted with its room), the kind's SVG (assets/svg/prop_<kind>.svg; the
# low part of a mixed group uses prop_<kind>_low.svg) clipped to the tiles, and an outline on the tile edges, so
# the drawing never lies about collisions. An untagged group (or a kind without art) is the plain block.
# Tall (`O`, blocks shots): darker, stronger outline, bigger shadow. Low (`+`, shots pass): lighter, flatter,
# small shadow. All of it is baked: changing these needs `reload map` (or `reload assets`).
COLOR_PROP_TALL = (0x3E, 0x27, 0x19)          # plain-block base of `O` tiles (dark furniture wood)
COLOR_PROP_LOW = (0x93, 0x6C, 0x48)           # plain-block base of `+` tiles (light furniture wood)
COLOR_PROP_OUTLINE_TALL = (0x14, 0x0C, 0x0F)
COLOR_PROP_OUTLINE_LOW = (0x4A, 0x33, 0x24)
COLOR_PROP_SHADOW = (0x08, 0x05, 0x06)
PROP_OUTLINE_TALL_PX = 2
PROP_OUTLINE_LOW_PX = 1
PROP_SHADOW_TALL_OFFSET = 0.5      # tiles down-right
PROP_SHADOW_LOW_OFFSET = 0.15
PROP_SHADOW_TALL_ALPHA = 150       # 0-255
PROP_SHADOW_LOW_ALPHA = 95
PROP_SHADOW_SOFTEN = 4             # shadow is shrunk by this factor and smooth-scaled back (soft edge); 1 = hard
PROP_TALL_SHADE = 0.88             # tall art x this (a bit darker than its SVG)
PROP_LOW_LIGHTEN = 0.08            # low art mixed this much toward white (a bit lighter than its SVG)
PROP_ART_INSET_PX = 1              # the SVG sits this far inside the part's box (the base block shows as a rim)
PROP_ART_TURN_FILL = 0.6           # art filling less of its box than this is tried turned 90 degrees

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

# Floors (doc 12 B6 room table; slice 12). Every room has a base floor MATERIAL; zones lay other materials over
# part of it. All of it is drawn ONCE into the map chunks (render/floors.py) from small world-aligned pattern
# textures, then the room tint goes on top as before. Changing these needs `reload map`.
#   "carpet": [(material, inset)]                 tiles at least `inset` tiles in from the room's edge (walls)
#   "runner": [(material, axis, width, offset)]   a strip through the room's middle along "x" or "y" (tiles)
#   "around": [(material, [prop kinds], reach)]   tiles within `reach` tiles of those props (paths, plinths)
#   "rugs":   [(material, [(fx, fy, w, h), ...])] smooth oval rugs at fractions (0-1) of the room's box, w x h tiles
#   "circuits": [prop kinds]                      carved channels linking those props (Alchemy Lab; amber with power)
# Zones go on in that order (a later one covers an earlier one).
FLOOR_MATERIALS = {
    "Music Room":     {"base": "wood_dark", "carpet": [("carpet_red", 3)]},
    "Ballroom":       {"base": "parquet"},
    "Dining Room":    {"base": "wood", "runner": [("carpet_red", "x", 11, 0)]},
    "Kitchen":        {"base": "stone_tiles"},
    "Trophy Room":    {"base": "wood_dark", "rugs": [("hide", [(0.36, 0.5, 9, 6), (0.64, 0.5, 9, 6)])]},
    "Reception Hall": {"base": "diamond_tiles", "runner": [("carpet_red", "y", 7, 0)]},
    "Library":        {"base": "wood_dark", "carpet": [("rug_brown", 7)]},
    "Garden":         {"base": "grass", "runner": [("gravel", "x", 4, 0)],
                       "around": [("gravel", ["fountain", "hedge"], 2), ("flagstone", ["gazebo_column"], 2)]},
    "Taxidermy Room": {"base": "wood_dark", "carpet": [("carpet_greengray", 4)]},
    "Master Bedroom": {"base": "wood_dark", "carpet": [("carpet_wine", 1)]},
    "Alchemy Lab":    {"base": "stone_slabs", "circuits": ["copper_column", "potion_bench"]},
}
FLOOR_DEFAULT_MATERIAL = "wood"         # a room missing above, door / gate footprints with no room
# Material -> pattern + colors (doc 12 A4 palette, a little darker than the props so furniture reads on top).
#   pattern: boards · parquet · carpet · tiles · diamonds · grass · gravel · hide · slabs
#   color = main, accent = second color (inlay, checker, motif, spots), line = seams / grout / carpet border,
#   vary = +- brightness per board / slab / tile
FLOOR_TEXTURES = {
    "wood":             {"pattern": "boards", "color": (0x5C, 0x3A, 0x24), "accent": (0x66, 0x42, 0x29),
                         "line": (0x40, 0x28, 0x19), "vary": 7},
    "wood_dark":        {"pattern": "boards", "color": (0x48, 0x2E, 0x1D), "accent": (0x52, 0x35, 0x22),
                         "line": (0x30, 0x1E, 0x13), "vary": 6},
    "parquet":          {"pattern": "parquet", "color": (0x8E, 0x68, 0x42), "accent": (0xB8, 0x92, 0x4C),
                         "line": (0x7C, 0x5A, 0x38), "vary": 6},
    "carpet_red":       {"pattern": "carpet", "color": (0x82, 0x22, 0x2F), "accent": (0x74, 0x1D, 0x29),
                         "line": (0xA8, 0x80, 0x48), "vary": 3},
    "carpet_wine":      {"pattern": "carpet", "color": (0x6A, 0x24, 0x34), "accent": (0x5E, 0x1F, 0x2E),
                         "line": (0x98, 0x70, 0x50), "vary": 3},
    "carpet_greengray": {"pattern": "carpet", "color": (0x50, 0x58, 0x4C), "accent": (0x48, 0x4F, 0x44),
                         "line": (0x7A, 0x74, 0x5C), "vary": 3},
    "rug_brown":        {"pattern": "carpet", "color": (0x6A, 0x4A, 0x32), "accent": (0x60, 0x43, 0x2D),
                         "line": (0x8C, 0x6C, 0x44), "vary": 4},
    "stone_tiles":      {"pattern": "tiles", "color": (0x98, 0x91, 0x80), "accent": (0x84, 0x85, 0x82),
                         "line": (0x5C, 0x58, 0x50), "vary": 4},
    "diamond_tiles":    {"pattern": "diamonds", "color": (0xA8, 0x9C, 0x82), "accent": (0x9A, 0x8E, 0x76),
                         "line": (0x84, 0x78, 0x62), "vary": 3},
    "grass":            {"pattern": "grass", "color": (0x40, 0x5C, 0x2C), "accent": (0x56, 0x72, 0x38),
                         "line": (0x2E, 0x44, 0x20), "vary": 6},
    "gravel":           {"pattern": "gravel", "color": (0x6E, 0x66, 0x56), "accent": (0x84, 0x7C, 0x6A),
                         "line": (0x52, 0x4B, 0x40), "vary": 6},
    "flagstone":        {"pattern": "slabs", "color": (0x76, 0x72, 0x6A), "accent": (0x84, 0x80, 0x76),
                         "line": (0x4A, 0x46, 0x42), "vary": 8},
    "hide":             {"pattern": "hide", "color": (0x9A, 0x7A, 0x52), "accent": (0x5E, 0x44, 0x2C),
                         "line": (0x3A, 0x28, 0x1A), "vary": 0},
    "stone_slabs":      {"pattern": "slabs", "color": (0x4C, 0x46, 0x44), "accent": (0x56, 0x50, 0x4C),
                         "line": (0x2C, 0x28, 0x28), "vary": 7},
}
FLOOR_TEXTURE_TILES = 8                 # every pattern repeats after this many tiles (world-aligned, seamless)
FLOOR_BOARD_TILES = (4, 0.5)            # boards: length, width (tiles)
FLOOR_TILE_TILES = 2                    # tiles / diamonds / slabs / carpet motif: one cell is this many tiles
FLOOR_PARQUET_INLAY_TILES = 4           # parquet: a gold inlay line every this many tiles
FLOOR_DETAIL_PER_TILE = 6               # grass blades / gravel stones / hide spots per tile
FLOOR_CARPET_BORDER = (3, 2)            # carpet edge stripe: px in from the edge, px wide (in the "line" color)
FLOOR_RUG_OUTLINE_PX = 2                # oval rugs: outline width (in the "line" color)
COLOR_CIRCUIT_GROOVE = (0x1E, 0x1A, 0x1A)   # Alchemy Lab: carved channels (power off)
CIRCUIT_GROOVE_PX = 3                   # channel width (px)
CIRCUIT_NODE_PX = 5                     # node radius at bends and stub ends (px)
CIRCUIT_STUB_EVERY = 5                  # a short side stub every this many tiles along a channel
CIRCUIT_STUB_LENGTH = 2                 # tiles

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
    "bob_wall": (164, 184, 72),         # Bob the Builder? temporary plank wall (slice 36)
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
    "prop": (120, 255, 160),
    "light": (255, 214, 120),
}
OVERLAY_LIGHT_COLORS = {                # `lights`: pool radius per kind, Alchemy channels, room ambient text
    "chandelier": (255, 214, 120),
    "lamp": (255, 170, 90),
    "candle": (255, 120, 80),
    "circuit": (255, 168, 48),
    "ambient": (200, 210, 255),
}
OVERLAY_PROP_TAG_COLOR = (120, 255, 160)        # `tiles`: a tagged prop group's outline, its tag tile and kind
OVERLAY_PROP_UNTAGGED_COLOR = (255, 90, 90)     # `tiles`: an untagged group (or one with 2+ tags) and its note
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
OVERLAY_ROOM_COLORS = {                 # `rooms`: room outlines by visibility
    "here": (90, 220, 255),             # the room(s) under the player
    "visible": (120, 230, 120),
    "tease": (240, 180, 60),
    "dark": (120, 120, 130),
    "seen": (255, 230, 120),            # a map icon that counts as seen
    "unseen": (150, 150, 150),
}
OVERLAY_SHOT_HIT_COLOR = (255, 90, 70)  # `shots`: hit points (numbered in hit order)
OVERLAY_SHOT_WALL_COLOR = (170, 170, 170)   # `shots`: where a ray stopped (wall / range)
OVERLAY_MELEE_COLOR = (150, 220, 255)   # `shots`: melee arcs
OVERLAY_FLOW_COLOR = (120, 200, 255)    # `flow`: arrows
OVERLAY_FLOW_ROOT_COLOR = (255, 240, 120)   # `flow`: the field's root tile (the player's tile when built)
OVERLAY_FLOW_TEXT_COLOR = (200, 230, 255)   # `flow`: walking distance numbers
OVERLAY_FLOW_ALPHA = 150                # 0-255, arrows
OVERLAY_FLOW_DIST_ZOOM = 1.25           # walking distances are written on tiles only at zoom >= this
OVERLAY_AI_COLOR = (255, 200, 90)       # `ai`: state tags and target lines
OVERLAY_AI_RANGE_COLOR = (255, 120, 60) # `ai`: attack range + MELEE_HIT_LENIENCY ring during wind-ups
OVERLAY_AI_DIRECT_COLOR = (120, 255, 150)   # `ai`: steering straight at the player (close range)
OVERLAY_LOS_CLEAR_COLOR = (120, 255, 150)   # `ai`: a shooter in range with a clear line of sight to you
OVERLAY_LOS_BLOCKED_COLOR = (255, 90, 90)   # `ai`: ... with the line blocked (it keeps walking)
OVERLAY_ENEMY_SHOT_COLOR = (210, 140, 255)  # `hitboxes`: enemy shot circles
OVERLAY_SPLASH_COLOR = (200, 122, 255)      # `hitboxes`: Splasher flask splash radius rings (slice 29)
OVERLAY_SPLASH_TIME = 0.7                   # s a shattered flask's splash ring stays visible in `hitboxes`
OVERLAY_WEB_COLOR = (230, 240, 250)         # `hitboxes`: cobweb patches (the player is slowed inside)
OVERLAY_PICKUP_COLOR = (255, 224, 154)      # `hitboxes`: Max Ammo pickup radius
OVERLAY_SPAWN_COLORS = {                # `spawns`: each barricade's eligibility for the next wave (doc 04 §3)
    "core": (255, 120, 90),             #   used by the last wave / release: one of the closest (core)
    "extra": (255, 200, 90),            #   used by the last wave / release: a drawn extra
    "eligible": (140, 220, 140),        #   within SPAWN_PATH_RADIUS walking tiles
    "far": (150, 150, 150),             #   reachable, further than that
    "unreachable": (90, 90, 120),       #   not reachable (locked room)
}
OVERLAY_CHEST_COLORS = {"active": (255, 210, 80), "next": (140, 220, 140), "locked": (150, 150, 150)}   # `chest`
OVERLAY_BOSS_COLORS = {"field": (90, 160, 255), "root": (255, 255, 255), "queen": (255, 110, 210),   # `boss` overlay
                       "ring": (255, 170, 225), "keep": (120, 220, 255), "hug": (255, 120, 60), "web": (176, 92, 232),
                       "bite": (255, 70, 70), "spot": (240, 230, 180), "egg": (255, 240, 200),
                       "gate_open": (120, 230, 120), "gate_closed": (230, 110, 90), "lockin": (255, 220, 90)}
OVERLAY_PERK_COLORS = {"buy": (255, 210, 80), "owned": (140, 220, 140), "poor": (230, 110, 90),   # `perks` overlay
                       "no_power": (150, 150, 150), "soon": (110, 110, 130), "open": (120, 200, 255)}
OVERLAY_BOB_COLORS = {"wall": (154, 174, 58), "gap": (245, 210, 80), "blocked": (230, 90, 80),      # `bob` overlay
                      "preview": (120, 220, 120), "attacker": (255, 165, 70)}
OVERLAY_POWER_COLORS = {                # `power` overlay
    "chosen": (255, 184, 48),
    "empty": (150, 150, 150),
    "wave": (255, 220, 140),
}
OVERLAY_UNIQUE_COLORS = {"slow": (200, 230, 255), "speed": (255, 150, 230), "crit": (255, 236, 160),   # `uniques`
                         "lone": (140, 220, 140), "lone_off": (230, 110, 90), "rear": (255, 100, 90),   # (slices 27-28)
                         "hammer": (255, 200, 110), "block": (255, 90, 80), "block_idle": (160, 110, 110)}
OVERLAY_CLUE_COLORS = {                 # `clue` overlay (slice 19)
    "active": (255, 236, 150),          #   the note(s) of this match, the reveal radius
    "spot": (150, 150, 150),            #   every other clue spot (empty floor)
    "gone": (200, 110, 90),             #   a note that disappeared (the other branch room) or was picked up
    "clear": (120, 230, 120),           #   line of sight clear
    "blocked": (235, 90, 80),           #   line of sight blocked (# or O)
}
INSPECT_PICK_SLACK = 0.5                # tiles: middle click picks a creature this far outside its hitbox
COLOR_INSPECT = (255, 230, 120)         # inspector box border and the line to its target
INSPECT_OFFSET = (24, -12)              # px from the target's screen position to the inspector box

# F2 performance overlay (doc 13 §10), right side
PERF_GRAPH_SIZE = (300, 70)             # px: frame-time graph
PERF_GRAPH_MAX_MS = 33.4                # graph top (ms); the 16.7 ms line is drawn
PERF_TARGET_MS = 16.7
COLOR_PERF_GRAPH = (140, 210, 140)
COLOR_PERF_OVER = (230, 90, 80)         # frames over the 16.7 ms line
COLOR_PERF_LINE = (240, 220, 120)
PERF_LOG_INTERVAL = 1.0                 # s of game time between `perf log` lines
PROFILE_TOP = 30                        # functions written by `profile <s>`

# Menus, death / victory transitions & stats screen (doc 12 C4, D2, D3)
COLOR_DEATH_TEXT = (0xA8, 0x32, 0x3C)   # "Mortuus es" (title font)
COLOR_VICTORY_TEXT = (0xE6, 0xBE, 0x5A) # gold "Vicisti" (title font)
COLOR_NEW_BEST = (0xE6, 0xBE, 0x5A)
DEATH_OVERLAY_ALPHA = 210               # 0-255, darkness over the world at end of fade
DEATH_SLOWMO_TIME = 0.5                 # s of slow-motion on death (real time, doc 12 D2 step 4)
DEATH_SLOWMO_SCALE = 0.25               # game speed multiplier during death slow-motion
DEATH_FADE_TO_BLACK = 1.5               # s fade to dark on death / victory (doc 12 D2 step 4)
END_TITLE_HOLD = 1.2                    # s "Mortuus es" / "Vicisti" holds before Stats screen
MATCH_FADE_IN_TIME = 0.5                # s fade-in into Music Room (doc 12 D2 step 2)
FONT_SIZE_DEATH = 96
COLOR_MENU_BG = (0x25, 0x1F, 0x22)      # dark lacquer (doc 12 A4, C4)
MENU_BG_ALPHA = 240                     # 0-255, menu panel fill opacity
COLOR_MENU_BORDER = (0xC3, 0x9A, 0x4C)  # thin gold border
COLOR_MENU_ORNAMENT = (0xE6, 0xBE, 0x5A)# corner ornaments
COLOR_MENU_GLOW = (0xF2, 0xD7, 0x8A)    # opening border glow
COLOR_MENU_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_MENU_MUTED = (0x9A, 0x92, 0x88)
COLOR_MENU_DISABLED = (0x66, 0x5E, 0x5A)
MENU_DIM = 0.70                         # behind pausing menus: 70% brightness (doc 12 C4)
MENU_OPEN_TIME = 0.15                   # s opening fade-in + border glow (doc 12 C4)
MENU_BORDER_PX = 2
MENU_ORNAMENT_PX = 10                   # px, corner L-ornament arm length
MENU_PAD_PX = 28
MENU_BUTTON_GAP = 14
FONT_SIZE_MENU_TITLE = 44
FONT_SIZE_MENU_BUTTON = 22
FONT_SIZE_STATS_VALUE = 24
COLOR_BUTTON = (0x2A, 0x20, 0x22)
COLOR_BUTTON_HOVER = (0x45, 0x33, 0x2C)
COLOR_BUTTON_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_BUTTON_BORDER = (0xC3, 0x9A, 0x4C)
BUTTON_SIZE = (240, 48)                 # px
BUTTON_GAP = 40                         # px between the title and the button
STATS_PANEL_WIDTH = 480                 # px
STATS_ROW_GAP = 10                      # px
MAIN_MENU_PANEL_WIDTH = 340             # px (main menu, play page)
PAUSE_PANEL_WIDTH = 380                 # px

# Main menu & settings (slice 24, doc 12 D1, D4): the menu background is the dim Music Room drawn by the normal
# renderer (a world nobody plays in), the camera drifting slowly around the start spot.
MAIN_MENU_PANEL_Y = 54                  # px: the button panel's center below the screen center
MAIN_MENU_TITLE_GAP = 80                # px: the title's center above the panel's top
MENU_BG_SEED = 24                       # the background world's seed (the same room every time)
MENU_BG_DARKEN = 110                    # 0-255: extra darkness over the background view (it stays dim)
MENU_BG_FADE_IN = 0.8                   # s: the background fades in from black when the menu opens
MENU_DRIFT_TILES = (4.0, 2.2)           # tiles: how far the camera sways from the start spot (x, y)
MENU_DRIFT_PERIOD = (47.0, 31.0)        # s for one full sway (x, y): slow and never quite repeating
SETTINGS_PANEL_WIDTH = 620              # px
SETTINGS_ROW_H = 42                     # px per setting row
SETTINGS_ROW_GAP = 6                    # px between rows
SETTINGS_VALUE_W = 92                   # px: the value text column (right of the slider / toggle)
SETTINGS_SLIDER_W = 250                 # px: volume slider track
SETTINGS_SLIDER_H = 8                   # px
SETTINGS_KNOB_R = 9                     # px: slider knob radius
SETTINGS_TOGGLE_W = 120                 # px: the On / Off box
FONT_SIZE_SETTINGS = 20
COLOR_SLIDER_TRACK = (0x3A, 0x30, 0x30)
COLOR_SLIDER_FILL = (0xC3, 0x9A, 0x4C)  # gold (doc 12 C4)
COLOR_SLIDER_KNOB = (0xF2, 0xD7, 0x8A)
COLOR_SETTING_ON = (0x8C, 0xC0, 0x6A)
COLOR_SETTING_OFF = (0x9A, 0x92, 0x88)
SETTING_VOLUME_STEP = 0.05              # volumes move in these steps (keys, wheel; the mouse snaps to them)
CONTROLS_PANEL_WIDTH = 760              # px
CONTROLS_ROW_H = 26                     # px per controls row
CONTROLS_KEY_COL = 330                  # px: where the input column starts inside the panel
FONT_SIZE_CONTROLS = 17
# Presentation (slice 25): the part / slide lists (main-menu buttons in columns) and the slide's ◀ ▶ buttons.
PRESENT_MENU_ROWS = 7                   # buttons per column before a new column starts (Back stays under them)
PRESENT_MENU_COL_GAP = 18               # px between columns
PRESENT_ARROW_SIZE = (44, 30)           # px: one ◀ / ▶ button
PRESENT_ARROW_GAP = 8                   # px between the two
PRESENT_ARROW_TOP = 10                  # px from the top of the screen (centered horizontally)
PRESENT_ARROW_ALPHA = 150               # 0-255: the buttons' fill while not hovered (they stay out of the way)
PRESENT_ARROW_GLYPH = 0.32              # the triangle's half-height as a share of the button height
PRESENT_WAVE_EVERY = 15.0               # game s between a slide's creature waves (a slide's "wave_every" overrides it)
PRESENT_WAVE_CAP = 30                   # a wave due with this many creatures (or more) alive is skipped
FPS_COUNTER_FONT_SIZE = 16              # the FPS counter setting (left of the minimap, top)
FPS_COUNTER_GAP = 12                    # px left of the minimap
FPS_SMOOTHING = 0.1                     # weight of the newest frame
COLOR_FPS_TEXT = (0xD8, 0xCF, 0xB8)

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
WEAPON_HELD_SIZE = {"slime_gun": (1.6, 0.62), "pulse_cannon": (1.45, 0.56), "pistol": (0.95, 0.34), "shotgun": (1.75, 0.34), "sniper": (2.05, 0.36), "rifle": (1.6, 0.36),
                    "rainbow": (1.95, 0.44), "ray_gun": (1.75, 0.52), "laser": (1.05, 0.38),
                    "tech_charge": (0.72, 0.54), "boomerang": (0.95, 0.95),
                    "knife": (0.9, 0.24), "hammer": (1.55, 0.62), "saber": (1.75, 0.24)}
# tiles from the sprite's center back to the grip (in the hand)
WEAPON_HELD_GRIP = {"slime_gun": 0.46, "pulse_cannon": 0.42, "pistol": 0.22, "shotgun": 0.5, "sniper": 0.62, "rifle": 0.45, "rainbow": 0.55, "ray_gun": 0.5,
                    "laser": 0.25, "tech_charge": 0.12, "boomerang": 0.14,
                    "knife": 0.3, "hammer": 0.55, "saber": 0.65}
TECH_DETONATOR_SIZE = (0.74, 0.44)      # tiles (length, thickness) of tech_charge_detonator_held
TECH_DETONATOR_GRIP = 0.16
# Long guns: the left hand holds the barrel / pump this far (forward, sideways) from the right hand (tiles).
WEAPON_SUPPORT_HAND = {"shotgun": (0.62, 0.03), "sniper": (0.7, 0.03), "rifle": (0.55, 0.03),
                       "rainbow": (0.62, 0.04), "ray_gun": (0.58, 0.05), "slime_gun": (0.48, 0.05)}
WEAPON_ICON_SIZE = (2.4, 1.2)
PLAYER_HANDS_MELEE = (0.78, 0.36)       # right hand holding a melee weapon
PLAYER_HANDS_MELEE_LEFT = (0.5, -0.46)  # left hand resting while the right one holds the melee weapon
RECOIL_KICK = 0.14                      # fallback kick (tiles) if a gun has no GUN_KICK entry
GUN_KICK = {"pistol": 0.16, "shotgun": 0.34, "sniper": 0.38, "rifle": 0.1, "rainbow": 0.1, "ray_gun": 0.22,
            "laser": 0.08, "pulse_cannon": 0.28, "slime_gun": 0.18, "tech_charge": 0.12,
            "boomerang": 0.14}          # tiles the held gun jerks back per shot (doc 12 D6)
GUN_KICK_ANGLE = {"pistol": 4.0, "shotgun": 9.0, "sniper": 7.0, "rifle": 2.0, "rainbow": 2.0, "ray_gun": 4.0,
                  "laser": 1.5, "pulse_cannon": 6.0, "slime_gun": 3.5, "tech_charge": 3.0,
                  "boomerang": 8.0}     # degrees of subtle barrel kick on a shot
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
SHOT_GLOW = {"pistol": (0xE6, 0xBE, 0x5A), "shotgun": (0xE6, 0xB0, 0x50), "sniper": (0xF0, 0xC8, 0x64),
             "rifle": (0xE6, 0xBE, 0x5A), "ray_gun": (0xE8, 0x2A, 0x2A), "laser": (0x3C, 0x9C, 0xFF)}
# missing = COLOR_SHOT_GLOW_DEFAULT. Rainbow Rifle: RAINBOW_GLOWS, cycling per bullet (no purple: enemy shots).
RAINBOW_GLOWS = ((0xF0, 0x46, 0x46), (0x4C, 0xD8, 0x5A), (0x4C, 0x82, 0xF5))
# Per-weapon tracer look: (seconds it stays, core px, glow px, length in tiles or None = the whole ray, moves?).
# Moving tracers are short streaks flying from the muzzle to the end (Shotgun pellets, Laser bolts); the Ray Gun's
# beam is the whole ray and lingers (RAY_BEAM_TIME). Missing = (TRACER_TIME, TRACER_CORE_PX, TRACER_GLOW_PX, None,
# False).
RAY_BEAM_TIME = 0.15
TRACER_STYLE = {"shotgun": (0.07, 1, 2, 1.4, True), "sniper": (0.12, 2, 5, None, False),
                "ray_gun": (RAY_BEAM_TIME, 2, 8, None, False), "laser": (0.08, 2, 5, 1.6, True)}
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
COLOR_SABER_ARC = (0xFF, 0x3A, 0x30)    # the Saber's red glowing trail (white core over it)
COLOR_SABER_CORE = (0xFF, 0xE8, 0xE0)
SABER_ARC_PX = 7                        # glow width of the Saber trail (core = SWING_ARC_PX)
EFFECTS_MAX = 240                       # live effects kept (the oldest go first)
CREATURE_HIT_FLASH = 0.08               # s a creature is drawn white after a hit
CREATURE_HIT_POP = 0.12                 # tiles of visual recoil pop along hit direction (doc 12 D6)
CREATURE_HIT_POP_TIME = 0.08            # s the visual hit pop settles over

# Game feel: screen shake, hit particles, floor decals, low-HP warning, creature labels (doc 12 B7, C2, D6)
SHAKE_HIT_PX = 5.0                      # px: small shake when you get hit (your own shots never shake)
SHAKE_HIT_TIME = 0.18                   # s
SHAKE_EXPLOSION_PX = 9.0                # px: explosions (Tech Charge, Bombers)
SHAKE_EXPLOSION_TIME = 0.30             # s
SHAKE_BOSS_SLAM_PX = 8.0                # px: boss slams / landings
SHAKE_BOSS_SLAM_TIME = 0.28             # s
SHAKE_MAX_PX = 12.0                     # px cap when multiple shakes overlap
SHAKE_FREQ = 52.0                       # rad/s oscillation frequency

PARTICLES_MAX = 320                     # live hit / death / dust particles kept at once
HIT_PARTICLE_COUNT = 6                  # medium particle burst on hit (doc 12 B7)
KILL_PARTICLE_COUNT = 12                # burst on creature death
HIT_PARTICLE_TIME = 0.28                # s particle lifetime
HIT_PARTICLE_SPEED = 4.2                # tiles / s initial spread speed
HIT_PARTICLE_SIZE = 3                   # px
WALL_DUST_COUNT = 4                     # dust puffs when a bullet hits a wall / tall obstacle
WALL_DUST_TIME = 0.22                   # s
WALL_DUST_SPEED = 1.8                   # tiles / s
WALL_DUST_RADIUS = 3                    # px
COLOR_WALL_DUST = (0xB8, 0xAA, 0x98)

# Hit particles & floor decals per creature family (doc 12 B7: NO red blood — dark ichor #2a1a14)
CREATURE_PARTICLE_FAMILY = {
    "zombie": "ichor",
    "poison_zombie": "poison_ichor",
    "carrier_zombie": "ichor",
    "baby_zombie": "ichor",
    "spider": "chitin",
    "web_spider": "chitin",
    "translucent_spider": "chitin",
    "tank": "stuffing",
    "skeleton": "bone",
    "splasher": "bone",
    "bomb_skeleton": "ash_bone",
    "volatile_bomber": "ash_bone",
    "bat": "bat",
    "zigzag_bat": "bat",
    "hound": "fur",
    "dummy": "dummy",
    "spider_queen": "chitin",
    "bloblous_blob": "jelly",
    "mini_blob": "jelly",
}
PARTICLE_PALETTES = {
    "ichor": ((0x2A, 0x1A, 0x14), (0x44, 0x30, 0x26), (0x8C, 0x7A, 0x66)),         # dark ichor + dust
    "poison_ichor": ((0x2A, 0x1A, 0x14), (0x4A, 0x60, 0x28), (0x7A, 0x8A, 0x52)),
    "chitin": ((0x2E, 0x28, 0x30), (0x4C, 0x44, 0x50), (0x88, 0x80, 0x88)),        # chitin bits
    "bone": ((0xDC, 0xD2, 0xBC), (0xB8, 0xAC, 0x96), (0x8A, 0x80, 0x70)),          # bone chips
    "ash_bone": ((0xDC, 0xD2, 0xBC), (0x3A, 0x34, 0x36), (0x7A, 0x68, 0x5C)),
    "stuffing": ((0xD2, 0xBE, 0x98), (0xA8, 0x92, 0x70), (0x54, 0x42, 0x34)),      # stuffing tufts
    "bat": ((0x34, 0x2C, 0x3C), (0x54, 0x48, 0x5E), (0x24, 0x1E, 0x28)),           # dark scraps
    "fur": ((0xEE, 0xE8, 0xDC), (0xD2, 0xCA, 0xBC), (0xA8, 0xA0, 0x92)),           # pale-white Hound fur tufts
    "jelly": ((0x4E, 0x94, 0x58), (0x78, 0xBA, 0x7C), (0x36, 0x6A, 0x40)),         # jelly droplets
    "dummy": ((0xB0, 0x8A, 0x56), (0x88, 0x68, 0x40), (0xD2, 0xB8, 0x86)),         # straw / wood
    "slime": ((0x6A, 0xE0, 0x3A), (0xA8, 0xF5, 0x6E), (0x3A, 0x8C, 0x1E)),         # green slime bounce droplets
    "fire": ((0xFF, 0x94, 0x24), (0xFF, 0xE0, 0x70), (0xE0, 0x3C, 0x12)),          # fiery bounce / ignition sparks
}

DECAL_TIME = 10.0                       # s floor marks stay before vanishing (doc 12 B7)
DECAL_FADE_TIME = 2.0                   # s fade out at the end of DECAL_TIME
DECAL_MAX = 120                         # cap on floor marks alive at once (doc 12 B7)
DECAL_HIT_RADIUS = 0.26                 # tiles
DECAL_KILL_RADIUS = 0.52                # tiles
DECAL_BULLET_RADIUS = 0.14              # tiles
DECAL_EXPLOSION_RADIUS = 1.6            # tiles
DECAL_SPLASH_RADIUS = 1.05              # tiles: Splasher flask purple floor splat (doc 12 B7, slice 29)
DECAL_SLIME_RADIUS = 0.38               # tiles: Slime Gun bounce splat mark (doc 12 B2, slice 32)
DECAL_ALPHA = 185                       # 0-255 max opacity on the floor
DECAL_COLORS = {
    "ichor": (0x2A, 0x1A, 0x14),
    "poison_ichor": (0x2E, 0x38, 0x1E),
    "chitin": (0x2C, 0x26, 0x2E),
    "bone": (0xC6, 0xBC, 0xA6),
    "ash_bone": (0x28, 0x24, 0x26),
    "stuffing": (0xB6, 0xA0, 0x7C),
    "bat": (0x28, 0x22, 0x2C),
    "fur": (0xD6, 0xCE, 0xC0),
    "jelly": (0x48, 0x86, 0x50),
    "dummy": (0x8A, 0x6E, 0x4A),
    "bullet": (0x1E, 0x16, 0x14),
    "scorch": (0x16, 0x12, 0x12),
    "purple_splat": (0x78, 0x36, 0xA8),
    "slime_splat": (0x54, 0xBC, 0x2C),
}

LOW_HP_THRESHOLD = 6.0                  # HP <= this triggers heart blink + heartbeat (1.5 hearts, doc 12 C2)
LOW_HP_BLINK_PERIOD = 0.65              # s per blink cycle
LOW_HP_BLINK_MIN_ALPHA = 85             # 0-255 dim phase of blinking hearts
LOW_HP_HEARTBEAT_INTERVAL = 0.95        # s between heartbeat sounds at low HP

LABEL_FONT_SIZE = 13                    # px, creature name labels (`labels on`, doc 13 §13.12)
LABEL_BG_ALPHA = 175                    # 0-255 dark pill behind creature labels
COLOR_LABEL_TEXT = (0xEF, 0xE4, 0xCC)

# Crosshair & HUD (doc 12 C1, C2, C5, C6). Pixel sizes.
CROSSHAIR_DOT_PX = 2
CROSSHAIR_RING_PX = 10
CROSSHAIR_RING_WIDTH = 2
COLOR_CROSSHAIR = (0xF2, 0xD7, 0x8A)    # white-gold
COLOR_CROSSHAIR_RING_BG = (0x5A, 0x50, 0x3C)
HUD_MARGIN = 18
FONT_SIZE_ROUND = 58                    # big Roman numeral, top-left (title font, doc 12 A8, C1)
COLOR_ROUND_TEXT = (0xA8, 0x32, 0x3C)   # doc 12 C1: #a8323c
FONT_SIZE_COINS = 26
FONT_SIZE_COIN_GAIN = 20
COLOR_COINS = (0xD4, 0xA4, 0x30)        # gold (doc 12 A5)
COLOR_COIN_GAIN = (0xF2, 0xD7, 0x8A)
COLOR_COIN_LOSS = (0xD0, 0x4A, 0x40)
COIN_POPUP_MERGE_TIME = 0.5             # s: coin gains merge over this window (doc 12 C2)
COIN_POPUP_HOLD_TIME = 1.2              # s: merged popup stays visible after last gain
COIN_POPUP_FADE_TIME = 0.4              # s: fade out after hold
COIN_ICON_RADIUS = 7                    # px, small gold coin pip next to the balance

# Hearts & shields (doc 01 §3-§4, doc 12 C1, C5): bottom-left, 4 pieces each, broken chunks for missing pieces
HUD_HEART_SIZE = 28                     # px
HUD_HEART_GAP = 5                       # px
HUD_SHIELD_SIZE = 24                    # px
HUD_SHIELD_GAP = 5                      # px
HUD_ROW_GAP = 6                         # px between hearts and shields
HUD_MAX_HEARTS = 7                      # up to 7 hearts with More HP (doc 12 C5)
HUD_MAX_SHIELDS = 5                     # 5 shields x 4 pieces = 20 defense (doc 01 §4)
COLOR_HEART_FULL = (0xC8, 0x32, 0x3C)   # red (doc 12 A5)
COLOR_HEART_HI = (0xEC, 0x6A, 0x70)     # top-left highlight
COLOR_HEART_EMPTY = (0x34, 0x24, 0x28)  # dark broken-chunk interior
COLOR_HEART_CRACK = (0x1B, 0x12, 0x16)
COLOR_SHIELD_FULL = (0x9A, 0xA6, 0xB4)  # steel gray (doc 12 A5)
COLOR_SHIELD_HI = (0xCA, 0xD4, 0xE0)
COLOR_SHIELD_EMPTY = (0x30, 0x32, 0x38)

# Weapon boxes & ammo (doc 12 C1, C5): bottom-right
FONT_SIZE_AMMO = 30
COLOR_AMMO_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_AMMO_EMPTY = (0xC8, 0x50, 0x46)   # kept for compatibility; normal guns use plain COLOR_AMMO_TEXT (C5)
HUD_SLOT_SIZE = (68, 46)                # px (w, h) per weapon box
HUD_SLOT_GAP = 8                        # px between boxes
HUD_SLOT_BORDER_PX = 2
HUD_RELOAD_BAR_H = 4                    # px, thin bar under a holstered reloading gun's box
HUD_SLOT_KEY_FONT_SIZE = 13
COLOR_HUD_BOX_BG = (0x25, 0x1F, 0x22)
HUD_BOX_ALPHA = 210
COLOR_HUD_BOX_BORDER = (0x5A, 0x4E, 0x4A)
COLOR_HUD_BOX_ACTIVE = (0xD4, 0xA4, 0x30)   # gold outline for the held weapon
COLOR_HUD_RELOAD_BAR = (0xF2, 0xD7, 0x8A)
COLOR_HUD_RELOAD_BG = (0x3A, 0x32, 0x2E)
# Laser heat bar (doc 12 C5): one segment per shot, white -> orange -> red; flashes red with OVERHEAT while it drains
HUD_HEAT_SEGMENT = (14, 22)             # px (w, h) per heat segment
HUD_HEAT_GAP = 3                        # px between segments
COLOR_HEAT_COOL = (0xF4, 0xF0, 0xE8)    # first segments
COLOR_HEAT_WARM = (0xF0, 0x9A, 0x30)    # middle
COLOR_HEAT_HOT = (0xE0, 0x3A, 0x2E)     # last segments
COLOR_HEAT_EMPTY = (0x3A, 0x32, 0x2E)
COLOR_HEAT_OVERHEAT = (0xFF, 0x40, 0x34)
HUD_OVERHEAT_BLINK = 0.25               # s per OVERHEAT flash half-cycle
FONT_SIZE_OVERHEAT = 16
# Saber battery (doc 12 C5): "100 kJ", red at <= SABER_LOW_KJ, "0 kJ – hilt" when empty
SABER_LOW_KJ = 20
COLOR_SABER_LOW = (0xE0, 0x46, 0x3C)

# Messages & announcements (doc 12 C6, doc 12b §6)
ROUND_BANNER_TIME = 2.5                 # s: "Round VII" banner (doc 12 C6)
ANNOUNCEMENT_TIME = 2.0                 # s: title-font announcements
HINT_TIME = 6.0                         # s: first-time hints / rumors (message font)
MESSAGE_FADE_IN = 0.20                  # s
MESSAGE_FADE_OUT = 0.45                 # s
MESSAGE_Y = 120                         # px from top, upper middle
HINT_Y_OFFSET = 58                      # px below the announcement center
HINT_MAX_WIDTH = 540                    # px
HINT_PAD_PX = 12
FONT_SIZE_BANNER = 56                   # title font: "Round VII"
FONT_SIZE_ANNOUNCE = 40                 # title font: announcements
COLOR_BANNER_TEXT = (0xC3, 0x9A, 0x4C)
COLOR_ANNOUNCE_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_HINT_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_HINT_BG = (0x25, 0x1F, 0x22)
HINT_BG_ALPHA = 215

# Minimap & Tab full map (doc 02 §8, doc 12 B6, C1)
MINIMAP_SIZE = 200                      # px square, top-right
MINIMAP_ZOOM = 2.2                      # px per tile on the corner minimap (shows ~91 tiles across)
MINIMAP_ALPHA = 225                     # 0-255, corner minimap panel opacity
MINIMAP_ARROW_PX = 7                    # px, player aim arrow radius
MINIMAP_ICON_PX = 5                     # px, seen / announced station icon radius
FULLMAP_MARGIN = 64                     # px margin around the Tab full map overlay
FULLMAP_ALPHA = 225                     # 0-255, full map background opacity
FULLMAP_ARROW_PX = 9                    # px, player aim arrow radius on Tab map
FULLMAP_ICON_PX = 6                     # px, station icon radius on Tab map
FONT_SIZE_MINIMAP_ROOM = 18
FONT_SIZE_FULLMAP_ROOM = 16
COLOR_MINIMAP_BG = (0x14, 0x10, 0x13)
COLOR_MINIMAP_LOCKED = (0x4A, 0x46, 0x4C)   # locked rooms grayed out
COLOR_MINIMAP_WALL = (0x1D, 0x17, 0x1B)
COLOR_MINIMAP_OBSTACLE = (0x2E, 0x25, 0x29)
COLOR_MINIMAP_PLAYER = (0xFF, 0xF4, 0xD6)
COLOR_MINIMAP_CHEST_LOCKED = (0x7A, 0x70, 0x66)   # a locked lucky chest's icon (the active one is gold)
COLOR_MINIMAP_ROOM_LOCKED_TEXT = (0x8A, 0x84, 0x8C)
COLOR_MINIMAP_ROOM_TEXT = (0xEF, 0xE4, 0xCC)
MINIMAP_ICON_COLORS = {
    "lucky_chest": (0xF2, 0xC8, 0x4B),
    "perk_station": (0xE0, 0x70, 0xB8),
    "armor_station": (0x9A, 0xB4, 0xD6),
    "upgrade_machine": (0xE8, 0x8A, 0x3A),
    "specialis_machine": (0xE0, 0x5A, 0x4A),
    "rota_fortunae": (0xD4, 0xA4, 0x30),
    "power_switch": (0xFF, 0xB8, 0x30),
}

# Barricade planks (doc 12 B5): SVGs plank_intact / plank_cracking / plank_fallen, drawn across each tile
# (long side along the plank row). Planks per tile from BARRICADE_PLANKS_PER_TILE; the room-side one is drawn
# outermost and falls last. Sizes in tiles.
PLANK_LENGTH = 1.2                      # board length (a little longer than the tile: nailed onto its neighbors)
PLANK_THICKNESS = 0.4                   # board width (tiles)
PLANK_TILT = (-6, 4, 7, -3)             # degrees: each board is nailed on a little crooked (picked per board)
PLANK_CRACK_SHAKE = 0.05                # tiles a board shakes while a creature hits it
PLANK_CRACK_FREQ = 30.0                 # radians / s of the shake
PLANK_STUB_LENGTH = 0.16                # tiles: the stubs left on the frame where a board fell
COLOR_PLANK_STUB = (0x5E, 0x40, 0x26)
PLANK_FALL_TIME = 0.25                  # s a broken board takes to drop onto the floor
PLANK_FALL_DISTANCE = 0.9               # tiles it lands out in the room
PLANK_FALLEN_TILTS = (-25, -10, 15, 30) # degrees: boards on the floor lie crooked (picked per board)
PLANK_DEBRIS_TIME = 8.0                 # s boards stay on the floor (fading out the last PLANK_DEBRIS_FADE)
PLANK_DEBRIS_FADE = 1.5
PLANK_DEBRIS_MAX = 120                  # fallen boards kept at once (the oldest go first)
PLANK_FLY_TIME = 0.2                    # s a repaired board flies back into place
WOOD_BITS = 7                           # splinters when a board breaks
WOOD_BITS_TIME = 0.45                   # s
WOOD_BITS_SPEED = 3.0                   # tiles / s
WOOD_BITS_SIZE = 3                      # px
COLOR_WOOD_BITS = (0xB0, 0x82, 0x50)
COLOR_REPAIR_RING = (0xF2, 0xD7, 0x8A)  # the gold progress ring on the plank being repaired

# Interaction prompt (doc 12 C1, doc 12b §4, §7): bottom-center, UI font
FONT_SIZE_PROMPT = 20
PROMPT_BOTTOM_PX = 96                   # px from the screen bottom to the prompt's baseline box
COLOR_PROMPT_TEXT = (0xEF, 0xE4, 0xCC)
COLOR_PROMPT_REFUSAL = (0xD0, 0x4A, 0x40)   # short red refusal text
COLOR_PROMPT_BG = (12, 10, 14)
PROMPT_BG_ALPHA = 150
PROMPT_PAD_PX = 8
REFUSAL_TIME = 1.5                      # s a refusal stays where the prompt is

# Room visibility (doc 12 A7): per-room light multiplied over the world (render/lighting.py, 32-bit BLEND_MULT)
ROOM_FADE_TIME = 0.25                   # s for a room to fade fully in / out when it becomes (in)visible
ROOM_LIGHT_VISIBLE = 1.0                # your room + rooms through an open door / gate (drawn normally)
ROOM_LIGHT_TEASE = 0.20                 # a room behind a CLOSED door / gate next to yours: furniture faintly shows
ROOM_LIGHT_DARK = 0.08                  # every other room and the empty space between rooms
ROOM_LIGHT_CREATURE_MIN = 0.5           # creatures are drawn only while their room's light is at least this
LIGHT_CACHE_TILES = 8                   # the darkness image is cached on a grid this many tiles wide (rebuilt
                                        # when the camera crosses it or a room's light changes)

# Lighting (doc 12 A6, B7; slice 12). Every visible room's light = its visibility level (above) x an AMBIENT
# color (power off: a little darker and cooler; on: brighter and warmer, about 80 % vs 100 %), plus soft POOLS
# around its light sources, clipped to the room. All of it is one 32-bit image multiplied over the world
# (render/lighting.py). Outdoor rooms (moonlight) ignore the power. On top, additive HALOS on each light
# (flickering), the Alchemy Lab's amber circuits (power on), mood details and the vignette.
LIGHT_AMBIENT_OFF = (0.62, 0.64, 0.72)  # r, g, b multipliers 0-1: power off (dim, cool)
LIGHT_AMBIENT_ON = (0.80, 0.76, 0.70)   # power on (warmer, a bit brighter); pools add up to LIGHT_KINDS "pool"
LIGHT_AMBIENT_MOON = (0.66, 0.74, 0.88) # outdoor rooms: moonlight, the same with or without power
LIGHT_OUTDOOR_ROOMS = ("Garden",)
LIGHT_POOL_COLOR = (1.0, 0.86, 0.62)    # pool tint (warm lamplight), x a kind's "pool" strength
LIGHT_POOL_LEVELS = 16                  # pre-rendered pool / halo brightness steps
# kind -> pool: light added at its center (0-1) · radius: pool radius (tiles) · halo: additive glow on the light
# itself (0-255 at its center) · halo_radius (tiles) · flicker: depth 0-1 of its steady flicker · off: how lit it
# is with the power off (0 = dark; candles aren't electric) · size: the fixture drawing (tiles, SVG light_<kind>) ·
# dust: motes floating in its light (power on)
LIGHT_KINDS = {
    "chandelier": {"pool": 0.30, "radius": 11.0, "halo": 70, "halo_radius": 3.0, "flicker": 0.06, "off": 0.0,
                   "size": 2.2, "dust": 7},
    "lamp":       {"pool": 0.24, "radius": 6.0, "halo": 60, "halo_radius": 1.8, "flicker": 0.08, "off": 0.0,
                   "size": 1.1, "dust": 4},
    "candle":     {"pool": 0.14, "radius": 3.5, "halo": 75, "halo_radius": 1.1, "flicker": 0.30, "off": 0.45,
                   "size": 0.7, "dust": 0},
}
COLOR_LIGHT_HALO = (255, 196, 120)      # additive glow on a light (x its halo level)
COLOR_LIGHT_FIXTURE_FALLBACK = (0xC3, 0x9A, 0x4C)   # a light whose SVG is missing: a plain brass dot
LIGHT_FLICKER_SPEED = 9.0               # radians / s of the fastest flicker wave (candles, lamps)
# Power-on moment (doc 12 A6, B7): the lights flicker on room by room, spreading from the switch room through the
# door graph; the whole wave takes POWER_ON_FLICKER_TIME, each room flickers for POWER_ON_ROOM_FLICKER.
POWER_ON_FLICKER_TIME = 1.5
POWER_ON_ROOM_FLICKER = 0.5
POWER_ON_FLICKER_STEPS = ((0.0, 0.7), (0.12, 0.0), (0.24, 0.9), (0.36, 0.15), (0.5, 1.0))   # (fraction, level)
# Alchemy Lab circuits with power (doc 12 B6: amber = power, doc 12 A5)
COLOR_CIRCUIT_ON = (230, 140, 40)       # additive core color at full power
CIRCUIT_GLOW_PX = 13                    # glow width around a channel (px)
CIRCUIT_GLOW_ALPHA = 0.28               # glow strength vs the core
CIRCUIT_PULSE = (0.75, 1.0, 0.6)        # min level, max level, pulses per second
# Vignette (doc 12 A6): slightly darker screen edges, always on
VIGNETTE_EDGE = 0.72                    # light multiplier in the far corners (1 = no vignette)
VIGNETTE_START = 0.45                   # fraction of the half-diagonal where the darkening starts
VIGNETTE_GRID = (32, 18)                # the vignette is computed on this grid, then smooth-scaled to the screen
# Mood details (doc 12 B7): dust in lamp light, flickering candles (LIGHT_KINDS flicker), Garden fireflies
COLOR_DUST = (90, 78, 60)               # additive mote color at full strength
DUST_SPREAD = 0.55                      # motes drift within this fraction of a light's pool radius
DUST_SPEED = 0.25                       # radians / s of a mote's drift
DUST_SIZE_PX = 2
FIREFLY_ROOMS = ("Garden",)
FIREFLY_COUNT = 36                      # per room
FIREFLY_WANDER = 2.5                    # tiles around its home spot
FIREFLY_SPEED = 0.35                    # radians / s of its wander
FIREFLY_BLINK = 2.2                     # s per blink cycle
COLOR_FIREFLY = (190, 240, 90)          # additive at full blink
FIREFLY_GLOW_PX = 9                     # glow radius (px)

# Doors, gates, armor stands (doc 12 B5). SVGs door_half / gate / armor_stand / armor_<piece>_<tier>
DOOR_OPEN_TIME = 0.4                    # s for both halves to swing open into the room
DOOR_OPEN_ANGLE = 95                    # degrees an open half stands from its closed position
DOOR_THICKNESS = 0.45                   # tiles, a door half's thickness
GATE_OPEN_TIME = 0.8                    # s for the gate's halves to slide into the walls
GATE_THICKNESS = 0.6                    # tiles
ARMOR_STAND_SIZE = 1.8                  # tiles, the stand's diameter (its station is 2 x 2)
ARMOR_PIECE_SIZE = 1.2                  # tiles, the armor piece drawn on the stand
COLOR_INTERACT_GLOW = (0xE8, 0xC0, 0x5A)    # gold glow on what E would use (doc 12 A5)
INTERACT_GLOW_PX = 3                    # glow line width (doors, gates)
INTERACT_GLOW_PULSE = 1.6               # glow pulses per second
INTERACT_GLOW_ALPHA = (110, 200)        # glow alpha range of the pulse (0-255)

# Lucky chest look (doc 12 B5). SVGs lucky_chest (closed) / lucky_chest_open / lucky_chest_chains, drawn for the
# 3 x 2 station (rot 1 = turned 90 degrees); weapon icons (<key>_icon) cycle / float above it.
CHEST_ICON_SIZE = (2.8, 1.4)            # tiles: the weapon icon above the chest
CHEST_ICON_OUTLINE_PX = 2               # light outline around it (the icons are dark metal)
COLOR_CHEST_ICON_OUTLINE = (0xFF, 0xF0, 0xC8)
CHEST_ICON_LIFT = 1.9                   # tiles above the chest's center
CHEST_ICON_BOB = 0.12                   # tiles up / down while it waits
CHEST_ICON_BOB_PERIOD = 1.4             # s
CHEST_CYCLE_STEP = 0.12                 # s per icon while it cycles (look only; the result was drawn at the roll)
CHEST_FLICKER_PERIOD = 0.18             # s per flicker in the last CHEST_EXPIRE_FLICKER s
CHEST_RING_RADIUS = 1.55                # tiles: the shrinking timer ring around the floating weapon
CHEST_RING_PX = 3
COLOR_CHEST_RING = (0xF2, 0xD7, 0x8A)
COLOR_CHEST_RING_BG = (0x3A, 0x32, 0x2E)
COLOR_CHEST_GLOW = (0xFF, 0xD8, 0x7A)   # warm light under the floating weapon (additive)
CHEST_GLOW_RADIUS = 1.6                 # tiles
CHEST_GLOW_ALPHA = 150                  # 0-255 at its center
CHEST_CHAIN_TIME = 0.6                  # s: chains drop onto the old chest / fall off the new one when it moves
CHEST_CHAIN_DROP = 1.2                  # tiles the chains fall
CHEST_LOCKED_TINT = (150, 140, 135)     # multiplied into a locked chest (dull)

# Lucky chest menu (doc 06 §3, doc 12 C4): centered, pausing.
CHEST_PANEL_WIDTH = 760                 # px
CHEST_OPTION_SIZE = (340, 64)           # px per option button (2 x 2)
CHEST_OPTION_GAP = 16                   # px
CHEST_CARD_SIZE = (168, 150)            # px per weapon card in the selection grid
CHEST_CARD_GAP = 12                     # px
CHEST_GRID_COLUMNS = 4
CHEST_CARD_ICON = (120, 60)             # px: the icon drawn on a card
FONT_SIZE_CHEST_PRICE = 20
FONT_SIZE_CHEST_CARD = 17
FONT_SIZE_CHEST_DESC = 13
COLOR_CHEST_SELECTED = (0xE8, 0xC0, 0x5A)   # gold outline + fill tint of a selected card
COLOR_CHEST_CARD = (0x30, 0x26, 0x28)
COLOR_CHEST_ELIMINATED = (0xC8, 0x50, 0x46)   # Eliminate marks its picks red (they are removed)

# Power switch (doc 12 B5): an iron breaker box with 3 bulbs and a red lever (SVG power_switch = off, lever down;
# power_switch_on = lever up, amber bulbs). Only the chosen spot is drawn (the others are empty floor). Pulling it:
# the lever swings up over POWER_LEVER_TIME, sparks fly, the bulbs glow (additive, after the lighting).
POWER_SWITCH_SIZE = 2.0                 # tiles (the map object is 2 x 2)
POWER_LEVER_TIME = 0.25                 # s the lever takes to go up (crossfade of the two drawings)
POWER_BULBS = ((-0.5, -0.55), (0.0, -0.55), (0.5, -0.55))    # tiles from the box center: the 3 bulbs
POWER_BULB_GLOW_RADIUS = 0.55           # tiles
POWER_BULB_GLOW_ALPHA = 170             # 0-255 at a bulb's center
COLOR_POWER_BULB = (0xFF, 0xB0, 0x38)   # amber (doc 12 A5: amber = power)
POWER_SPARK_TIME = 0.5                  # s the sparks fly when the lever is pulled
POWER_SPARK_COUNT = 14
POWER_SPARK_SPEED = 3.0                 # tiles / s
COLOR_POWER_SPARK = (0xFF, 0xE0, 0x90)

# Power menu & task screens (doc 07 §5, doc 08 §1, doc 12 C4): centered, pausing (pause owner "power").
POWER_PANEL_SIZE = (780, 510)           # px
POWER_CARD_SIZE = (220, 150)            # px per offered task card
POWER_CARD_GAP = 18                     # px
FONT_SIZE_POWER_CARD = 22
FONT_SIZE_POWER_DESC = 15
FONT_SIZE_POWER_TEXT = 20               # instruction text, results
FONT_SIZE_TASK_BIG = 44                 # the math question, the typed answer
COLOR_POWER_CARD = (0x30, 0x26, 0x28)
COLOR_POWER_SELECTED = (0xE8, 0xC0, 0x5A)
COLOR_TASK_GOOD = (0x6C, 0xC8, 0x6A)    # success / the timing zone (with stripes: never color alone)
COLOR_TASK_BAD = (0xD0, 0x4A, 0x40)
COLOR_TASK_TIME_BAR = (0xE8, 0xC0, 0x5A)
COLOR_TASK_TIME_BAR_LOW = (0xD0, 0x4A, 0x40)
COLOR_TASK_TIME_BG = (0x3A, 0x32, 0x2E)
COLOR_TASK_INPUT_BG = (0x1A, 0x15, 0x17)
TASK_TIME_BAR_SIZE = (600, 12)          # px, under the title
TASK_TIME_LOW = 0.25                    # fraction of the time left where the bar turns red
TASK_HEART_PX = 26                      # task hearts (drawn shapes, doc 08 §1)
TASK_HEART_GAP = 8
TIMING_BAR_SIZE = (640, 44)             # px
TIMING_STRIPE_PX = 10                   # zone stripes (diagonal, every n px)
TIMING_MARKER_PX = (6, 64)              # marker width, height
COLOR_TIMING_BAR = (0x1A, 0x15, 0x17)
COLOR_TIMING_STRIPE = (0x3E, 0x8A, 0x3C)
COLOR_TIMING_MARKER = (0xEF, 0xE4, 0xCC)
TASK_INPUT_BOX_W = 220                  # px: the typed answer's box
TASK_MARK_PX = 22                       # px: the drawn check / cross after an input
TASK_FLASH_TIME = 0.35                  # s a hit / miss / correct flash shows on the task screen (task clock)
TASK_CARET_PERIOD = 1.0                 # s: the typed answer's caret blinks (real time)
# Aim Test (doc 08 §4): the targets live in an arena of AIM_ARENA_SIZE px (radius values are px too)
AIM_ARENA_SIZE = (640, 200)             # px (internal surface), centered under the hearts
COLOR_AIM_ARENA = (0x1A, 0x15, 0x17)
COLOR_AIM_TARGET = (0xE8, 0xC0, 0x5A)   # gold rings + a white center dot (shape, not color alone)
COLOR_AIM_TARGET_RING = (0xEF, 0xE4, 0xCC)
AIM_TARGET_MIN_DRAW_PX = 3              # a shrinking target is never drawn smaller than this
# Signal Conflict (doc 08 §11): the banner, the big arrow with its word
SIGNAL_BANNER_SIZE = (420, 46)          # px
SIGNAL_ARROW_SIZE = (168, 120)          # px: the arrow pointing right (rotated for the other directions)
FONT_SIZE_SIGNAL_BANNER = 26
FONT_SIZE_SIGNAL_WORD = 30
COLOR_SIGNAL_ARROW_RULE = (0x3A, 0x6E, 0xB8)    # FOLLOW THE ARROW banner (blue + an arrow glyph)
COLOR_SIGNAL_WORD_RULE = (0xB0, 0x6A, 0x2A)     # READ THE WORD banner (orange + "Aa")
COLOR_SIGNAL_ARROW = (0xEF, 0xE4, 0xCC)
COLOR_SIGNAL_WORD = (0x1A, 0x15, 0x17)

# Side panels (doc 10 §1, doc 12 C1, C4): non-pausing, left side, middle. Perk station + replace screen (slice 20),
# later the Upgrade / Specialis / Rota menus. The game keeps running; no dim.
SIDE_PANEL_W = 340                      # px
SIDE_PANEL_LEFT = 18                    # px from the left edge
SIDE_PANEL_PAD = 18                     # px inside
SIDE_PANEL_ROW_H = 46                   # px per choice row (replace screen)
SIDE_PANEL_ROW_GAP = 8
SIDE_PANEL_BUTTON_H = 40                # px: the Buy button
SIDE_PANEL_FADE_OUT = 0.15              # s fade-out when it closes (walking away, doc 12 C4)
FONT_SIZE_SIDE_TITLE = 30               # title font (gold)
FONT_SIZE_SIDE_TEXT = 17                # description lines (UI font)
FONT_SIZE_SIDE_PRICE = 22
FONT_SIZE_SIDE_HINT = 14
COLOR_SIDE_ROW = (0x30, 0x26, 0x28)
COLOR_SIDE_SELECTED = (0xE8, 0xC0, 0x5A)
COLOR_SIDE_PRICE = (0xE6, 0xBE, 0x5A)   # gold price; red when you can't afford it (COLOR_PROMPT_REFUSAL)
COLOR_SIDE_WARN = (0xD0, 0x4A, 0x40)
SIDE_PANEL_ICON_PX = 64                 # the perk badge in the station panel
SIDE_PANEL_ROW_ICON_PX = 34             # the badges on the replace screen rows

# Perks (doc 09, doc 12 B5 / B7 / C3). Each perk: one color + one symbol (SVG perk_<key>: a white symbol on a round
# badge in its color), used for the station bottle, the station's brass plaque and the HUD icon.
PERK_COLORS = {
    "quick_fire": (0xE8, 0x74, 0x2A),
    "speed": (0x50, 0x70, 0x9A),
    "more_hp": (0xC8, 0x32, 0x3C),
    "weapon_slot": (0x2F, 0xA8, 0x60),
    "golden_bullets": (0xD4, 0xA4, 0x30),
    "slow_bullets": (0x8F, 0xB8, 0xD4),
    "perk_slot": (0xE0, 0x6A, 0xA8),
    "energy_shield": (0x22, 0xC4, 0xD4),
    "heavens_tp": (0x9A, 0x80, 0xE0),
    "fast_hands": (0x3A, 0x5E, 0xD8),
    "sacrifice_of_arms": (0x7A, 0x1A, 0x3C),
    "barricadman": (0x8A, 0x5A, 0x2C),
    "bob_the_builder": (0x9A, 0xAE, 0x3A),
}
# HUD perk icons (doc 12 C1 bottom-left above the shields, C3): bought order left to right, empty slots dashed.
HUD_PERK_SIZE = 30                      # px
HUD_PERK_GAP = 6                        # px
HUD_PERK_DASH = 4                       # px dash length of an empty slot's outline
COLOR_HUD_PERK_EMPTY = (0x9A, 0x92, 0x88)
HUD_PERK_EMPTY_ALPHA = 120              # 0-255
HUD_PERK_RING_WIDTH = 3                 # px: recharge / cooldown ring around Energy Shield & Bob icons
HUD_PERK_DIM_ALPHA = 140                # 0-255: icon dimming while Energy Shield is recharging
COLOR_HUD_PERK_RING_BG = (0x24, 0x20, 0x26)
COLOR_HUD_PERK_SHIELD_RING = (0x46, 0xE6, 0xF5)
COLOR_HUD_PERK_BOB_RING = (0xE6, 0xDF, 0xCC)  # pale ring around Bob icon while cooling down (doc 12 C3)
BOB_READY_RING_TIME = 0.50                    # s: pale ready pulse ring on HUD Bob icon
# Slice 36: Bob the Builder? temporary plank wall look (doc 12 B5).
BOB_BUILD_ANIM_TIME = 0.28                    # s: plank-by-plank build-in animation
BOB_BLINK_TIME = 3.0                          # s: wall blinks the last 3 s before crumbling
BOB_BLINK_PERIOD = 0.36                       # s: blink cycle during the last BOB_BLINK_TIME
BOB_POST_SIZE = 0.28                          # tiles: wooden end-post size at each end of a wall run
COLOR_BOB_POST = (0x4A, 0x32, 0x20)           # dark timber end-post
COLOR_BOB_POST_CAP = (0x8A, 0x62, 0x38)       # lighter wood / brass top cap on end-post
# Slice 35: player Energy Shield bubble & Heaven's TP sparkle teleport (doc 12 B7, C3).
PLAYER_SHIELD_BUBBLE_SCALE = 1.48       # bubble radius = player hitbox radius x this
PLAYER_SHIELD_FADE_IN = 0.45            # s: fade-in when the shield finishes recharging
PLAYER_SHIELD_RING_TIME = 0.50          # s: expanding cyan pulse ring on recharge
PLAYER_SHIELD_SHARDS = 14               # cyan shards on player shield shatter
PLAYER_SHIELD_SHARD_SPEED = 5.5         # tiles / s
HEAVENS_TP_FX_TIME = 0.75               # s: sparkle fade-out at origin & fade-in at arrival
HEAVENS_TP_SPARKLES = 18                # celestial sparkles per burst
HEAVENS_TP_RADIUS = 1.45                # tiles: sparkle ring radius
COLOR_HEAVENS_TP = (0xB8, 0x9C, 0xFF)   # lavender celestial glow
COLOR_HEAVENS_TP_CORE = (0xFF, 0xF6, 0xDC)  # warm halo gold-white core
# Perk station (doc 12 B5): a wooden cabinet (SVG perk_station, no bottle) with a glass dome; the tonic bottle is
# drawn on top in its perk's color: dark without power, glowing with it (additive glow after the lighting).
PERK_STATION_SIZE = 2.0                 # tiles (the map object is 2 x 2)
PERK_BOTTLE_SIZE = (0.42, 0.62)         # tiles (w, h) of the bottle under the dome
PERK_BOTTLE_OFFSET = (0.0, -0.28)       # tiles from the station center
PERK_PLAQUE_SIZE = 0.42                 # tiles: the perk badge on the brass plaque
PERK_PLAQUE_OFFSET = (0.0, 0.55)        # tiles from the station center
PERK_BOTTLE_DARK = 0.35                 # bottle color multiplier without power
PERK_GLOW_RADIUS = 1.1                  # tiles: the bottle's glow with power
PERK_GLOW_ALPHA = 120                   # 0-255 at its center
PERK_COMING_SOON_TINT = (120, 115, 110) # multiplied into the station of a perk that isn't built yet
# Buying a perk (doc 12 B7): the player drinks the tonic (arms to the head, bottle in the perk's color), then a glow
# pulse in that color.
TONIC_DRINK_TIME = 0.8                  # s (look only: the player keeps moving and the perk works at once)
TONIC_ARM_LIFT = 0.55                   # how far (0..1) the right hand travels from its pose to the mouth
TONIC_BOTTLE_PX = (7, 12)               # px: the bottle in the hand
TONIC_PULSE_TIME = 0.45                 # s the glow pulse takes after drinking
TONIC_PULSE_RADIUS = 2.2                # tiles at its widest
# Golden Bullets lucky kill (doc 09 §3.5, doc 12 B7): gold flash + the real bonus "+100".
GOLDEN_FLASH_TIME = 0.35                # s
GOLDEN_FLASH_RADIUS = 1.4               # tiles
COLOR_GOLDEN_FLASH = (0xFF, 0xD0, 0x50)
GOLDEN_POPUP_TIME = 1.1                 # s the "+100" pop-up rises and fades
GOLDEN_POPUP_RISE = 1.2                 # tiles it rises
# Upgrade Machine (doc 12 B5): a cast-iron kitchen forge (SVG upgrade_machine: stove top, 3 burners, anvil, brass gauge
# and gears). Power on: the burners glow (additive, after the lighting) and the gauge needle lifts. Buying throws sparks.
UPGRADE_MACHINE_SIZE = 3.0              # tiles (the map object is 3 x 3)
UPGRADE_BURNERS = ((-0.85, -0.7), (0.0, -0.7), (0.85, -0.7))   # tiles from the machine's center (glow spots)
UPGRADE_BURNER_GLOW = (0.75, 150, (0xFF, 0x7A, 0x30))          # radius (tiles), alpha at the center, color
UPGRADE_BURNER_FLICKER = (0.12, 7.0)    # glow strength +/- this, rad / s
UPGRADE_GAUGE = (0.85, 0.55, 0.28)      # gauge center (tiles from the machine's center) and needle length
UPGRADE_GAUGE_ANGLES = (210, 330)       # needle degrees (0 = right, y down): power off / on
COLOR_UPGRADE_GAUGE = (0x2A, 0x1C, 0x14)
UPGRADE_SPARKS = 18                     # sparks when an upgrade is bought
UPGRADE_SPARK_TIME = 0.6                # s
UPGRADE_SPARK_SPEED = 5.0               # tiles / s
COLOR_UPGRADE_SPARK = (0xFF, 0xC8, 0x60)
# Specialis Machine (doc 12 B5): a bronze dragon curled around a brass urn on a round stone base (SVG
# specialis_machine). Power on: the dragon's eyes and the urn glow (additive, after the lighting).
SPECIALIS_MACHINE_SIZE = 3.0            # tiles (the map object is 3 x 3)
SPECIALIS_EYES = ((-0.42, -0.86), (-0.18, -0.92))   # tiles from the machine's center: the dragon's eyes
SPECIALIS_EYE_GLOW = (0.3, 210, (0xFF, 0x60, 0x30))     # radius (tiles), alpha at the center, color
SPECIALIS_URN_GLOW = (1.0, 120, (0xFF, 0xA0, 0x40))     # the urn (at the center)
SPECIALIS_GLOW_PULSE = (0.18, 2.2)      # glow strength +/- this, rad / s
SPECIALIS_CARD_H = 64                   # px: one card in the side panel
# Dragon's Wrath (doc 12 B7): a ring of dragon fire bursting out from the player to the full radius.
WRATH_RING_TIME = 0.7                   # s from the player to the full radius
WRATH_RING_FADE = 0.35                  # s the ring burns at the full radius while it fades
WRATH_RING_WIDTH = 1.2                  # tiles: the ring's thickness
WRATH_FLAMES = 48                       # flame tongues around the ring
WRATH_FLAME_LEN = 1.1                   # tiles a tongue licks outward at most
COLOR_WRATH_OUTER = (0xC8, 0x30, 0x14)
COLOR_WRATH_INNER = (0xFF, 0xB0, 0x30)
COLOR_WRATH_CORE = (0xFF, 0xF0, 0xB0)
# Rota Fortunae (doc 12 B5): a flat roulette wheel on a stone pedestal, brass rim, red / black segments, a pointer.
# The pedestal is an SVG (rota_fortunae); the wheel is drawn with pygame.draw at its real angle (the machine and the
# HUD wheel panel show the same spin). Printed odds sit in the menu.
ROTA_MACHINE_SIZE = 3.0                 # tiles (the map object is 3 x 3)
ROTA_WHEEL_RADIUS = 1.15                # tiles: the wheel on the pedestal
GAMBLE_SPIN_TURNS = 5                   # full turns before it slows to a stop
GAMBLE_LAND_SPREAD = 0.35               # of a segment: how far off its middle the pointer may stop (cosmetic stream)
GAMBLE_RESULT_TIME = 2.0                # s the HUD wheel panel shows the result before it fades
GAMBLE_RESULT_FADE = 0.6                # s its fade-out
GAMBLE_PANEL_W = 230                    # px: the HUD wheel panel (left side, middle; doc 12 C1)
GAMBLE_PANEL_WHEEL = 82                 # px: the wheel's radius in it
GAMBLE_WHEEL_SIDES = 6                  # polygon points per segment arc
FONT_SIZE_GAMBLE_RESULT = 34            # "+100" / "-200" (title font)
COLOR_WHEEL_RED = (0xA8, 0x23, 0x2C)
COLOR_WHEEL_BLACK = (0x1E, 0x1A, 0x1C)
COLOR_WHEEL_RIM = (0xC3, 0x9A, 0x4C)    # brass
COLOR_WHEEL_LINE = (0x8A, 0x6A, 0x34)
COLOR_WHEEL_HUB = (0xE6, 0xBE, 0x5A)
COLOR_WHEEL_POINTER = (0xEF, 0xE4, 0xCC)
COLOR_WHEEL_DARK = (0x60, 0x58, 0x58)   # multiplied into the wheel without power
COLOR_GAMBLE_WIN = (0xE6, 0xBE, 0x5A)   # "+100" gold
COLOR_GAMBLE_LOSE = (0xD0, 0x4A, 0x40)  # "-200" red
# Rota side panel (doc 10 §4): wheel buttons, color buttons, odds line, the bet row (-  bet  +  Max), Spin.
ROTA_CHOICE_H = 38                      # px: a wheel / color button
ROTA_BET_BUTTON_W = 44                  # px: - / + / Max
ROTA_PANEL_WHEEL = 34                   # px: the little wheel icon on each wheel button (radius)
# Upgrade side panel (doc 10 §2, doc 12 C4): weapon list (key, icon, name, n/3), header, the 3-square track with arrows.
UPGRADE_ROW_ICON = (54, 27)             # px: weapon icons in the list
UPGRADE_SQUARE_PX = 56                  # px: one square of the track
UPGRADE_ARROW_PX = 22                   # px: the arrow between two squares
COLOR_UPGRADE_BOUGHT = (0x6E, 0x8A, 0x3C)   # filled square (check mark on it)
COLOR_UPGRADE_CHECK = (0xF4, 0xF0, 0xE0)
COLOR_UPGRADE_NEXT = (0x45, 0x33, 0x2C)
COLOR_UPGRADE_LOCKED = (0x2A, 0x24, 0x26)
COLOR_UPGRADE_MAX = (0xE6, 0xBE, 0x5A)
# HUD: the upgrade level of each weapon (small pips under the weapon box's icon) and the Knife stab cooldown bar.
HUD_UPGRADE_PIP_PX = 4                  # px pip size
HUD_UPGRADE_PIP_GAP = 3                 # px
COLOR_HUD_UPGRADE_PIP = (0xE6, 0xBE, 0x5A)
COLOR_HUD_UPGRADE_PIP_EMPTY = (0x4A, 0x40, 0x3C)
COLOR_HUD_STAB_BAR = (0xC8, 0x32, 0x3C)
# Status looks (doc 05 §2): stunned creatures (stars circling the head), bleeding creatures (drips + floor drops).
STUN_STARS = 3
STUN_STAR_RADIUS = 0.45                 # tiles around the creature's center (x its hitbox scale)
STUN_STAR_SPEED = 6.0                   # rad / s
STUN_STAR_PX = 3
COLOR_STUN_STAR = (0xFF, 0xE0, 0x6A)
BLEED_DRIP_EVERY = 0.35                 # s between drips on a bleeding creature
BLEED_DRIP_TIME = 0.5                   # s a drip falls / fades
COLOR_BLEED = (0x6A, 0x14, 0x1C)        # dark red-brown (doc 12 B7: no bright red blood)
KNIFE_STAB_FLASH_TIME = 0.15            # s the stab's thrust line stays
KNIFE_STAB_LENGTH = 1.8                 # tiles from the player's center
KNIFE_STAB_THRUST = 0.45                # tiles the knife hand pushes forward during a stab (rig)
COLOR_KNIFE_STAB = (0xF4, 0xEC, 0xE0)
FONT_SIZE_GOLDEN_POPUP = 22
# Slice 27 (doc 12 B7): the Sniper crit (a bigger white-gold spark + "CRIT" pop-up) and the Rainbow trails (slow =
# frost-white shimmer, speed = rainbow shimmer on the floor: edge lines under the creatures, sparkles after the lighting).
CRIT_FLASH_TIME = 0.3                   # s the white-gold spark lasts
CRIT_FLASH_RADIUS = 1.1                 # tiles
COLOR_CRIT_FLASH = (0xFF, 0xEC, 0xA0)
CRIT_POPUP_TIME = 0.8                   # s the "CRIT" pop-up rises and fades
CRIT_POPUP_RISE = 0.9                   # tiles it rises
FONT_SIZE_CRIT_POPUP = 18
COLOR_CRIT_POPUP = (0xFF, 0xF0, 0xB0)
TRAIL_SPARKLE_SPACING = 0.45            # tiles between two sparkles along a trail
TRAIL_SPARKLE_PX = 3                    # px: the biggest sparkle's radius
TRAIL_SPARKLE_SPEED = 0.7               # sparkle cycles / s
TRAIL_FADE_TIME = 0.6                   # s: a trail shrinks away over its last part
TRAIL_EDGE_ALPHA = 90                   # 0..255 the strip's soft fill
COLOR_TRAIL_SLOW = (0xE8, 0xF4, 0xFF)   # frost-white
COLOR_TRAIL_SLOW_EDGE = (0x9C, 0xB8, 0xD0)
TRAIL_SPEED_COLORS = ((0xF0, 0x46, 0x46), (0xF5, 0xA0, 0x3C), (0xF0, 0xE0, 0x46), (0x4C, 0xD8, 0x5A),
                      (0x4C, 0x82, 0xF5), (0xA0, 0x5A, 0xF0))   # the speed trail's rainbow, cycling along it
TRAIL_LOOK_MAX = 12                     # trails drawn at most (the newest)
# Slice 28: Saber U2 / U3 block guard arc + parry flash + reflect beam, Laser U3 heat-speed wisps.
SABER_BLOCK_RADIUS = 1.15               # tiles: guard arc drawn in front of the player while the window runs
SABER_BLOCK_ARC_PX = 4                  # px: guard arc glow width
COLOR_SABER_BLOCK = (0xFF, 0x48, 0x3C)
COLOR_SABER_BLOCK_CORE = (0xFF, 0xF0, 0xEA)
SABER_PARRY_TIME = 0.22                 # s parry flash lasts on a blocked attack
SABER_PARRY_RADIUS = 1.0                # tiles
SABER_PARRY_SPARKS = 5                  # deflecting spark lines on a blocked attack
SABER_PARRY_SPREAD = 0.9                # radians: fan spread of parry sparks
SABER_PARRY_SPARK_PX = 2                # px: parry spark line width
SABER_REFLECT_TIME = 0.22               # s reflect beam lingers from player to sender
SABER_REFLECT_GLOW_PX = 7               # px
SABER_REFLECT_CORE_PX = 2               # px
COLOR_SABER_REFLECT = (0xFF, 0x32, 0x32)
COLOR_SABER_REFLECT_CORE = (0xFF, 0xFA, 0xF0)
LASER_HEAT_AURA_WISPS = 4               # electric-blue speed wisps around the player while Laser U3 heat speed runs
LASER_HEAT_AURA_OFFSET = 0.25           # tiles outside player hitbox
LASER_HEAT_AURA_SPEED = (3.5, 3.0)      # rad/s: (base orbit speed, extra at full heat)
LASER_HEAT_AURA_PX = (1.5, 2.0)         # px radius: (base, extra at full heat)
COLOR_LASER_HEAT_AURA = (0x5C, 0xB8, 0xFF)
# Slowed creatures (Slow Bullets): frost-white wisps at their feet, like the player's (COLOR_SLOW_WISP).
CREATURE_SLOW_WISPS = 4
SIGNAL_FLASH_HZ = 8.0                   # banner flashes per second during the rule-switch grace

# The clue note (doc 07 §3, doc 12 B5): a folded yellowed sheet on the floor, fading in when revealed
CLUE_NOTE_SIZE = 1.1                    # tiles (the map spot is 1 x 1)
CLUE_GLOW_RADIUS = 0.9                  # tiles: soft gold glow while it can be picked up (additive)
CLUE_GLOW_ALPHA = 120
COLOR_CLUE_GLOW = (0xE8, 0xC0, 0x5A)
# The clue panel (doc 12 C1-C2): right, under the minimap, the minimap's width, taller for long clues;
# also next to the Tab full map
CLUE_PANEL_W = 200                      # px (= MINIMAP_SIZE)
CLUE_PANEL_GAP = 10                     # px under the minimap's room name
CLUE_PANEL_PAD = 10                     # px
CLUE_PANEL_BOTTOM_CLEAR = 120           # px kept free at the bottom (the weapon boxes): no clue may reach it
CLUE_FULLMAP_W = 230                    # px: the clue column next to the Tab map
CLUE_FULLMAP_GAP = 14                   # px between the map and the clue column
CLUE_WRAP_INDENT = 12                   # px: a wrapped acrostic line is indented (first letters stay clear)
FONT_SIZE_CLUE = 15                     # message font (typed note)
FONT_SIZE_CLUE_HEADER = 14              # UI font: the 3 rooms
FONT_SIZE_CLUE_DEV = 13                 # `clue browse`: id + style line
COLOR_CLUE_PAPER = (0xE6, 0xD9, 0xB0)   # the note's paper
COLOR_CLUE_INK = (0x2A, 0x22, 0x1C)
COLOR_CLUE_HEADER = (0xC3, 0x9A, 0x4C)
CLUE_PAPER_ALPHA = 235
FONT_SIZE_RUMOR_DISMISS = 14            # "E or click" under a rumor that waits to be dismissed

# Firing-lane dummy (doc 13 §13.5): a round target, no rotation
DUMMY_LOOK = "dummy"
COLOR_DUMMY_DEAD_TINT = (90, 80, 70)    # multiplied in while it waits to stand up again

# Creature looks (doc 12 B3). A creature with a rig here is drawn from SVG parts (assets/svg/<key>_body|head|
# arm.svg, facing right = +x) moved by code; every other key is a stand-in: a labeled circle of its hitbox.
# Sizes / points in TILES in the creature's frame (+x forward, +y to its right); left side mirrored.
CREATURE_RIGS = {
    "zombie": {
        "body": (0.85, 1.5),            # torso oval: depth (forward), width (shoulder to shoulder)
        "head": 0.78,                   # head circle diameter
        "arm": (0.95, 0.34),            # sleeve + hand: length, thickness
        "shoulder": (0.0, 0.58),        # right shoulder
        "hands": (0.95, 0.34),          # right hand at rest: reaching forward
        "hands_uneven": 0.12,           # tiles the left hand reaches less far (slightly uneven arms)
        "head_forward": 0.1,
        "stride": 1.4,                  # tiles walked per full step cycle
        "sway": 7.0,                    # degrees of body sway each side while walking
        "arm_bob": 0.16,                # tiles the hands bob forward / back (out of step: different phases)
        "arm_bob_phase": 2.2,           # radians between the left and the right hand's bob
        "windup_pull": (-0.35, 0.2),    # wind-up: hands pulled back and out (tiles, at the end of the wind-up)
        "strike_reach": 0.45,           # attack: hands thrust forward this much, then back
        "knock_lean": 10.0,             # degrees the body leans away from a push (knocked back)
    },
    # Skeleton (doc 12 B3): thin separated bones; the same limb rig as the Zombie with its own parts
    # (assets/svg/skeleton_body|head|arm.svg). Wind-up: only the BACK (right) hand pulls back and raises a
    # glowing purple bone ("held", the projectile's look), then throws it.
    "skeleton": {
        "body": (0.72, 1.3), "head": 0.58, "arm": (0.92, 0.22), "shoulder": (0.0, 0.52),
        "hands": (0.62, 0.42), "hands_uneven": 0.06, "head_forward": 0.24, "stride": 1.4, "sway": 6.0,
        "arm_bob": 0.2, "arm_bob_phase": 3.14, "windup_pull": (-0.8, 0.3), "strike_reach": 0.7,
        "knock_lean": 12.0,
        "windup_one_hand": True,        # only the right hand winds up (the throwing hand)
        "held": ("skeleton_bone", (0.62, 0.24)),   # look + (length, thickness) shown in that hand while winding up
    },
}
# Spider rigs (doc 12 B3): abdomen, head (with fangs), a pale eye cluster and 8 legs (one leg SVG, hip at its
# left end), facing right = +x. Legs step in alternating sets. assets/svg/<art>_abdomen|head|eyes|leg.svg.
_SPIDER_RIG = {
    "rig": "spider", "art": "spider",
    "abdomen": (1.0, 0.92),             # depth (forward), width
    "abdomen_back": 0.34,               # its center this far behind the creature's center
    "head": (0.62, 0.66),
    "head_forward": 0.4,
    "eyes": (0.22, 0.4),
    "eyes_forward": 0.5,
    "leg": (0.98, 0.2),                 # length, thickness
    "hips": ((0.3, 0.2), (0.14, 0.27), (-0.04, 0.27), (-0.2, 0.2)),   # right side, front to back
    "leg_angles": (38.0, 72.0, 108.0, 142.0),    # degrees from forward toward the right side
    "step_swing": 16.0,                 # degrees each leg swings while walking
    "stride": 1.2,                      # tiles walked per full step cycle
    "windup_rear": 0.14,                # wind-up: head pulls back (fangs open)
    "strike_lunge": 0.3,                # attack: head lunges forward
    "knock_lean": 10.0,
    "death_curl": 40.0,                 # degrees the legs fold in while it dies
    "overlay": None,                    # an extra image over the abdomen (Web Spider: its web wrap)
    "translucent": False,               # drawn at TRANSLUCENT_ALPHA, eyes fully visible (Translucent Spider)
}
CREATURE_RIGS["spider"] = dict(_SPIDER_RIG)
CREATURE_RIGS["web_spider"] = dict(_SPIDER_RIG, overlay="web_spider_web")
CREATURE_RIGS["translucent_spider"] = dict(_SPIDER_RIG, translucent=True)
# Bomb Skeletons (doc 12 B3): a baby skeleton (big skull, tiny bones) with its bomb on its back ("back": look,
# (length, width), how far behind its center). During the fuse the bomb flashes white / orange (FUSE_FLASH_PERIOD).
CREATURE_RIGS["bomb_skeleton"] = {
    "art": "bomb_skeleton", "body": (0.42, 0.66), "head": 0.6, "arm": (0.46, 0.15), "shoulder": (0.0, 0.28),
    "hands": (0.4, 0.3), "hands_uneven": 0.04, "head_forward": 0.2, "stride": 0.9, "sway": 9.0, "arm_bob": 0.12,
    "arm_bob_phase": 3.14, "windup_pull": (-0.1, 0.12), "strike_reach": 0.2, "knock_lean": 14.0,
    "back": ("bomb", (0.62, 0.62), 0.3),
}
CREATURE_RIGS["volatile_bomber"] = dict(CREATURE_RIGS["bomb_skeleton"], back=("volatile_bomb", (0.66, 0.66), 0.3))
# Tank "Taxidermy Chimera" (doc 12 B3 option B): stuffed bear body, boar head with tusks + antlers, clawed front
# paws; drawn bigger than its 1.6-tile hitbox, heavy lumbering sway.
CREATURE_RIGS["tank"] = {
    "art": "tank", "body": (1.5, 2.0), "head": 1.35, "arm": (1.0, 0.6), "shoulder": (0.25, 0.8),
    "hands": (0.95, 0.62), "hands_uneven": 0.05, "head_forward": 0.78, "stride": 1.8, "sway": 5.0, "arm_bob": 0.16,
    "arm_bob_phase": 3.14, "windup_pull": (-0.45, 0.18), "strike_reach": 0.55, "knock_lean": 4.0,
}
# Bat rigs (doc 12 B3): body, head, 2 wings (one wing SVG, root at its LEFT end; the left one mirrored or its own
# look "wing_l"). Wings flap fast (flap_rate Hz, flap_angle degrees); the Zigzag Bat flaps unevenly
# (flap_uneven: phase gap of the left wing) and tilts into its weave (tilt degrees at full weave speed).
_BAT_RIG = {
    "rig": "bat", "art": "bat",
    "body": (0.5, 0.4), "head": (0.32, 0.36), "head_forward": 0.24,
    "wing": (0.95, 0.6), "shoulder": (0.04, 0.14), "wing_angle": 88.0,
    "flap_rate": 9.0, "flap_angle": 30.0, "flap_uneven": 0.0, "wing_l": None, "tilt": 0.0,
    "windup_rear": 0.1, "strike_lunge": 0.25, "knock_lean": 12.0,
}
CREATURE_RIGS["bat"] = dict(_BAT_RIG)
CREATURE_RIGS["zigzag_bat"] = dict(_BAT_RIG, art="zigzag_bat", wing_l="zigzag_bat_wing_torn", flap_uneven=1.1,
                                   tilt=22.0, flap_rate=8.0)
# Poison Zombie (doc 12 B3, slice 29): same shape as Zombie, greener skin, darker clothes, glowing toxic-green boils.
# Baby Zombie, Carrier Zombie & Latching Hound (doc 12 B3, slice 30)
CREATURE_RIGS["baby_zombie"] = dict(CREATURE_RIGS["zombie"], body=(0.60, 0.92), head=0.76,
    arm=(0.56, 0.22), shoulder=(0.0, 0.34), hands=(0.48, 0.28), head_forward=0.14, stride=0.85, sway=12.0)
CREATURE_RIGS["carrier_zombie"] = dict(CREATURE_RIGS["zombie"], body=(1.18, 1.74), head=0.84, head_forward=0.38,
    arm=(1.04, 0.38), shoulder=(0.08, 0.68), hands=(1.04, 0.42),
    back=("baby_zombie_head", (1.08, 1.04), 0.40))
# Latching Hound: ghostly pale-white visual drawn bigger than its 0.85-tile hitbox so it reads clearly on every floor.
CREATURE_RIGS["hound"] = dict(CREATURE_RIGS["zombie"], body=(1.88, 1.12), head=0.96, head_forward=0.80,
    arm=(0.76, 0.28), shoulder=(0.38, 0.44), hands=(0.82, 0.50), hands_uneven=0.04, stride=1.15, sway=6.5, arm_bob=0.30)
CREATURE_RIGS["poison_zombie"] = dict(CREATURE_RIGS["zombie"], art="poison_zombie")
# Splasher "Apothecary" (doc 12 B3, slice 29): plague-doctor alchemist drawn noticeably bigger (1.6-tile hitbox),
# raising a glowing purple flask in its throwing hand during wind-up.
CREATURE_RIGS["splasher"] = {
    "art": "splasher", "body": (1.15, 1.8), "head": 1.05, "arm": (1.05, 0.38), "shoulder": (0.05, 0.72),
    "hands": (0.82, 0.52), "hands_uneven": 0.08, "head_forward": 0.34, "stride": 1.5, "sway": 5.5,
    "arm_bob": 0.16, "arm_bob_phase": 3.14, "windup_pull": (-0.75, 0.32), "strike_reach": 0.65,
    "knock_lean": 10.0,
    "windup_one_hand": True,
    "held": ("splasher_flask", (0.48, 0.48)),
}
STANDIN_COLOR = (0x7A, 0x6E, 0x62)      # stand-in circle (a creature whose art isn't built yet)
STANDIN_LABEL_COLOR = (0xEF, 0xE4, 0xCC)
STANDIN_FACING_COLOR = (0xEF, 0xE4, 0xCC)
STANDIN_FACING_PX = 2                   # facing tick width
STANDIN_FONT_SIZE = 11                  # the key written on a stand-in
CREATURE_DRAW_MARGIN = 3.0              # tiles past the screen edge a creature is still drawn (arms, glow)
PLANK_HIT_ANIM_PERIOD = 0.4            # s per strike while a creature inside breaks planks (look only)
COLOR_WINDUP_GLOW = (0xFF, 0x8A, 0x2A)  # wind-up tell: orange glow under the creature (doc 12 A5)
WINDUP_GLOW_SCALE = 1.5                 # glow radius = hitbox radius x this
WINDUP_GLOW_LEVELS = 8                  # pre-rendered glow brightness steps
WINDUP_FLASH_TIME = 0.08                # s the creature is drawn white when a wind-up starts (the tell)
COLOR_CREATURE_DEAD_TINT = (110, 95, 90)    # multiplied into a dying creature as it collapses
DEATH_TOPPLE = 35.0                     # degrees a dying creature tips over while it fades

# Boss rigs (doc 12 B4; slice 22). Spider Queen "Brood Mother": the spider rig drawn big from queen_abdomen | head |
# eyes | leg.svg (a huge pale see-through egg sac with eggs inside, a darker chevron head, more eyes, long hairy legs),
# + its eggs (queen_egg.svg) wobbling inside the sac. Sizes in tiles, facing right = +x (like _SPIDER_RIG).
BOSS_RIGS = {
    "spider_queen": {
        "rig": "queen", "art": "queen",
        "abdomen": (3.1, 2.65), "abdomen_back": 1.15, "head": (1.55, 1.6), "head_forward": 0.95,
        "eyes": (0.62, 1.02), "eyes_forward": 1.25, "leg": (2.55, 0.42),
        "hips": ((0.65, 0.5), (0.3, 0.66), (-0.1, 0.66), (-0.48, 0.5)),
        "leg_angles": (36.0, 72.0, 108.0, 144.0),
        "step_swing": 14.0,
        "stride": 2.6,                  # tiles walked per step cycle (ranged mode)
        "stride_melee": 1.5,            # melee mode: a faster leg cycle (doc 12 B4)
        "windup_rear": 0.3,             # bite wind-up: the head pulls back, fangs open
        "strike_lunge": 0.55,           # bite: the head lunges
        "web_tilt": 0.35,               # web wind-up: the abdomen tilts toward the player (moves forward)
        "summon_rear": 0.28,            # summon: she rears up (head forward and up = drawn a bit bigger ahead)
        "knock_lean": 4.0,
        "death_curl": 52.0,
        "eggs": ((0.55, 0.0), (0.06, 0.55), (0.06, -0.55), (-0.5, 0.27), (-0.5, -0.27), (-0.06, 0.0), (0.36, 0.5),
                 (0.36, -0.5)),        # egg centers in the sac (forward, side), tiles
        "egg": (0.52, 0.44),
        "egg_wobble": 0.06,             # tiles the eggs shift
        "egg_wobble_hz": 1.3,
        "pulse": 0.12,                  # summon: the sac swells by this fraction, PULSE_HZ times a second
        "pulse_hz": 2.5,
        "pulse_steps": 3,               # pre-rendered sac sizes (summon pulse)
        "deflate": 0.35,                # death: the sac shrinks by this fraction
        "drop_height": 9.0,             # entrance: tiles above the floor she starts at (drawn that far up the screen)
        "shadow": (3.8, 3.0),           # her floor shadow at full size (tiles)
    },
}
COLOR_QUEEN_THREAD = (0xE8, 0xE0, 0xD0)  # the entrance thread
QUEEN_THREAD_PX = 2
QUEEN_SHADOW_ALPHA = 120                # 0-255 her floor shadow (entrance)
QUEEN_SHADOW_STEPS = 8                  # pre-rendered shadow sizes
COLOR_HP_LOCK = (0x9C, 0x9C, 0xA8)      # gray shimmer on hits that the HP lock / summon stops (doc 12 B4)
HP_LOCK_FLASH_TIME = 0.2                # s the gray shimmer shows after such a hit
QUEEN_SUMMON_GLOW = (3.2, (0x58, 0x50, 0x40))  # summon: pale glow radius (tiles) + color around the sac (additive)
# Brood egg sacs on the floor (doc 12 B4): pale cream lumps that swell and burst (~1 s)
BROOD_EGG_LOOK = "brood_egg_sac"
BROOD_EGG_SIZE = 1.15                   # tiles across at full swell
BROOD_EGG_GROW = (0.45, 1.15)           # scale from appearing to bursting
BROOD_EGG_STEPS = 8                     # pre-rendered sizes
BROOD_BURST_TIME = 0.35                 # s the burst shards fly
BROOD_BURST_SHARDS = 8
COLOR_BROOD_SHARD = (0xEE, 0xE4, 0xC6)
# Boss health bar (doc 12 C1: top-center, the boss's name in the title font above it)
BOSS_BAR_SIZE = (560, 16)               # px
BOSS_BAR_Y = 62                         # px from the top to the bar's top
FONT_SIZE_BOSS_NAME = 30
COLOR_BOSS_BAR = (0xA8, 0x32, 0x3C)
COLOR_BOSS_BAR_BG = (0x25, 0x1F, 0x22)
COLOR_BOSS_BAR_TICK = (0xEF, 0xE4, 0xCC)
COLOR_BOSS_BAR_LOCK = (0xC8, 0xC8, 0xD4)    # the NEXT phase line's tick: she can't drop below it yet (HP lock)
COLOR_BOSS_NAME = (0xEF, 0xE4, 0xCC)
BOSS_BAR_ALPHA = 220
BOSS_BAR_TRAIL_TIME = 0.6               # s the lost-HP trail takes to catch up (look only)
COLOR_BOSS_BAR_TRAIL = (0xE8, 0xC0, 0x88)

# Enemy shots, Energy Shield, cobwebs, Max Ammo, slow wisps (doc 12 A5, B3, B5, B7; slice 13)
COLOR_ENEMY_SHOT = (0xB0, 0x5C, 0xE8)   # enemy shots & splash: purple (doc 12 A5)
ENEMY_SHOT_LOOK = {"bone": "skeleton_bone", "web": "queen_web", "flask": "splasher_flask"}   # shot kind -> assets/svg/<look>.svg
ENEMY_SHOT_SIZE = {"bone": (0.62, 0.24), "web": (0.7, 0.7), "flask": (0.48, 0.48)}           # drawn length, thickness (tiles)
ENEMY_SHOT_SPIN = 900.0                 # degrees / s a thrown bone spins
ENEMY_SHOT_GLOW_RADIUS = 0.55           # tiles: purple glow around a flying shot (additive)
HELD_GLOW_RADIUS = 0.5                  # tiles: purple glow of the bone in a winding-up Skeleton's hand
ENEMY_SHOT_FADE_TIME = 0.15             # s a shot's purple puff lasts where it stopped
COLOR_ENERGY_SHIELD = (0x5C, 0xE6, 0xF0)    # Energy Shield: cyan (doc 12 A5)
SHIELD_BUBBLE_SCALE = 1.3               # bubble radius = hitbox radius x this
SHIELD_BUBBLE_ALPHA = 60                # 0-255 inside of the bubble
SHIELD_RIM_ALPHA = 210                  # 0-255 its rim
SHIELD_RIM_PX = 2
SHIELD_SHIMMER_PERIOD = 1.4             # s: the bubble's rim brightens and dims
SHIELD_SHIMMER_LEVELS = 6               # pre-rendered shimmer steps
SHIELD_POP_TIME = 0.3                   # s the crack ring + cyan shards last when it absorbs a hit
SHIELD_SHARD_COUNT = 10
SHIELD_SHARD_SPEED = 5.0                # tiles / s
WEB_DRAW_SCALE = 1.0                    # drawn diameter = 2 x WEB_RADIUS x this
WEB_ALPHA = 190                         # 0-255 (slightly see-through, doc 12 B5)
WEB_FADE_TIME = 1.5                     # s: a patch fades out over the end of its life
COLOR_SLOW_WISP = (0xE8, 0xF0, 0xF8)    # frost white wisps at the player's feet while slowed (doc 12 B7)
SLOW_WISP_COUNT = 5
SLOW_WISP_PERIOD = 0.9                  # s a wisp takes to rise and fade
# Poison Zombie & Splasher visuals (doc 12 B3, B7; slice 29)
COLOR_POISON = (0x6A, 0xE6, 0x42)       # toxic-green boils, attack drip, rising player bubbles
COLOR_POISON_LIGHT = (0xC0, 0xFF, 0x88)
POISON_BUBBLE_COUNT = 6                 # bubbles rising from a poisoned player (no screen-edge tint)
POISON_BUBBLE_PERIOD = 0.85             # s per bubble rise cycle
POISON_BUBBLE_RADIUS_PX = 3.6           # px starting bubble radius
POISON_BUBBLE_RISE = 0.85               # tiles bubbles rise above player
POISON_BOIL_PERIOD = 1.6                # s per slow boil pulse on Poison Zombies
POISON_BOIL_SPOTS = ((0.14, -0.34, 3.0), (-0.08, 0.36, 3.2), (-0.22, -0.10, 2.4))  # (local x, y tiles, base px r)
# Slices 30-32 visuals (doc 12 B2, B3, B7): Slime Gun (green ball + drips + fiery bounce ignition + layered burn fire),
# Pulse Cannon (mint-teal crescent wave emerging from muzzle + muzzle & crosshair charge indicator), Hound drain tether.
SLIME_COLOR = (106, 224, 58)
SLIME_DARK = (54, 134, 24)
SLIME_CORE = (224, 255, 152)
SLIME_DRAW_RADIUS_PX = 6                # px base radius of the flying slime ball
SLIME_BOUNCE_GROW_PX = 1                # px added per bounce (up to 3 bounces)
SLIME_VISUAL_BLEND = 1.6                # tiles over which visual launch blends from muzzle to physics center
SLIME_DRIPS = 4                         # small slime drips trailing behind the ball (doc 12 B2)
SLIME_DRIP_SPAN = 0.72                  # tiles the trailing drips stretch behind the ball
SLIME_BOUNCE_PARTICLES = 6              # droplets on each wall bounce
SLIME_FIRE_GLOW_RADIUS = 0.9            # tiles additive fire halo around an ignited (bounced U2/U3) slime ball
SLIME_FIRE_TAIL_LEN = 0.9               # tiles flickering flame tail behind an ignited slime ball
SLIME_FIRE_FLAMES = 4                   # flame tongues licking behind an ignited slime ball
SLIME_FLAME = (255, 138, 36)            # primary burn flame color (kept for compatibility)
COLOR_BURN_OUTER = (224, 54, 16)        # deep red-orange outer flame tongue
COLOR_BURN_MID = (255, 146, 36)         # bright amber-orange mid flame
COLOR_BURN_CORE = (255, 242, 178)       # pale yellow-white hot flame core
COLOR_BURN_SMOKE = (54, 48, 50)         # rising dark smoke wisps (doc 12 B7)
SLIME_FLAME_COUNT = 5                   # organic flickering flame tongues per burning creature
SLIME_FLAME_SPEED = 13.0                # rad / s flame flicker speed
SLIME_FLAME_SWAY = 0.28                 # flame height & lean sway fraction
BURN_GLOW_RADIUS = 1.0                  # tiles soft warm glow on burning creatures
BURN_GLOW_ALPHA = 95                    # 0-255 additive glow strength
BURN_SMOKE_COUNT = 3                    # rising smoke wisps above a burning creature
BURN_SMOKE_PERIOD = 0.75                # s per smoke wisp rise cycle
BURN_SMOKE_RISE = 1.15                  # tiles smoke rises above the creature
BURN_EMBER_COUNT = 3                    # tiny rising ember sparks above a burning creature
PULSE_COLOR = (64, 232, 178)            # mint-teal glow (doc 12 B2: mint, NOT cyan like Energy Shield)
PULSE_GLOW = (28, 176, 132)             # deeper mint outer aura band
PULSE_CORE = (242, 255, 248)            # crisp white-mint leading edge
PULSE_RECALL_COLOR = (128, 250, 212)    # brighter mint-white shimmer while recalling
PULSE_ARC_DEPTH = 0.45                  # tiles backward curve of the outer arc tips once away from muzzle
PULSE_ARC_SUBDIV = 4                    # smooth curve subdivisions per adjacent surviving point pair
PULSE_MUZZLE_FORWARD = 1.32             # tiles ahead of player center where the wave visually emerges
PULSE_VISUAL_BLEND = 1.9                # tiles over which visual muzzle offset & width flare catch up to physics
PULSE_MUZZLE_WIDTH = 0.65               # tiles initial visual width right at the flared muzzle
PULSE_GLOW_PX = 9                       # px outer mint-teal wave glow width
PULSE_LINE_PX = 5                       # px mid mint wave thickness
PULSE_CORE_PX = 2                       # px bright white leading edge
PULSE_POINT_PX = 2                      # px endpoint spark radius
PULSE_CHARGE_GLOW_RADIUS = 0.95         # tiles additive mint-teal muzzle glow at full charge (doc 12 B7)
PULSE_CHARGE_ORB_PX = (4, 10)           # px (min, max) muzzle charge orb radius
PULSE_CHARGE_STREAKS = 6                # converging energy streaks pulled into the muzzle while charging
PULSE_CHARGE_RING_RADIUS = 0.85         # tiles expanding pulse ring on crossing a charge stage
PULSE_CHARGE_RING_TIME = 0.24           # s the stage-up pulse ring lasts
PULSE_CROSSHAIR_GAP_DEG = 10            # degrees gap between Stage 1 and Stage 2 arcs on the crosshair
PULSE_CROSSHAIR_WIDTH = 3               # px crosshair charge ring thickness
COLOR_PULSE_CHARGE = (64, 232, 178)     # mint-teal crosshair charge fill
COLOR_PULSE_CHARGE_MAX = (224, 255, 244)  # bright white-mint pulse at full Stage 2 charge
HOUND_DRAIN_COLOR = (232, 54, 48)
HOUND_DRAIN_FLASH = 0.20
HOUND_DRAIN_PX = 2
CARRIER_BABY_POSE = (("arm_l", (0.58, 0.26)), ("arm_r", (0.58, 0.74)),
                     ("body", (0.38, 0.50)), ("head", (0.62, 0.50)))
POISON_BOIL_PULSE_RANGE = (0.75, 1.20)  # min / max boil radius multiplier during pulse
POISON_DRIP_COUNT = 5                   # green droplets flung on a Poison Zombie's attack
POISON_DRIP_TIME = 0.32                 # s
POISON_DRIP_SPEED = 3.0                 # tiles / s
POISON_DRIP_SPREAD = 0.28               # radians between flung drip droplets
POISON_DRIP_OFFSET = 0.55               # tiles forward from center where drips start
POISON_DRIP_RADIUS_PX = 3.0             # px starting drip droplet radius
SPLASH_RING_TIME = 0.32                 # s: Splasher purple splash ring + glass shards
SPLASH_RING_WIDTH_PX = 4                # px starting splash ring outline width
SPLASH_SHARD_COUNT = 10                 # glass bits + purple droplets flying from a shattered flask
SPLASH_SHARD_SPEED = 5.5                # tiles / s
SPLASH_SHARD_LENGTH_PX = 5              # px starting glass shard streak length
SPLASH_DROP_RADIUS_PX = 3               # px starting purple splash droplet radius
COLOR_SPLASH_GLASS = (0xE6, 0xDC, 0xF2)
MAX_AMMO_LOOK = "max_ammo"
MAX_AMMO_SIZE = (1.0, 0.72)             # tiles
MAX_AMMO_BOB = 0.12                     # tiles up / down
MAX_AMMO_BOB_PERIOD = 1.3               # s
MAX_AMMO_BLINK_PERIOD = 0.3             # s per blink in the last MAX_AMMO_BLINK_TIME
COLOR_MAX_AMMO_GLOW = (0xFF, 0xE0, 0x9A)    # white-gold: your shots' color (doc 12 B5)
MAX_AMMO_GLOW_RADIUS = 1.1              # tiles
COLOR_MINIMAP_PICKUP = (0xFF, 0xE0, 0x9A)   # minimap / full map icon of a Max Ammo on the floor
MINIMAP_PICKUP_PX = 4                   # px half size
FUSE_FLASH_PERIOD = 0.06                # s: a fusing bomb flips white / normal this fast (doc 12 B3)
BLAST_TIME = 0.4                        # s: an enemy blast's fire ring grows and fades (doc 12 B7, dirtier than yours)
BLAST_SMOKE_TIME = 1.1                  # s: its heavy black smoke lingers
BLAST_SMOKE_PUFFS = 8
BLAST_DEBRIS_COUNT = 16                 # bone and metal bits flying out
COLOR_BLAST_FIRE = (0xC8, 0x5A, 0x1E)   # dirty orange
COLOR_BLAST_CORE = (0xFF, 0xB8, 0x60)
COLOR_BLAST_SMOKE = (0x22, 0x1E, 0x20)  # heavy black smoke
BLAST_SMOKE_ALPHA = 170                 # 0-255 at its thickest
# Slices 33-34 visuals (doc 12 B2, B7, C5): Tech Charge (blinking amber LED, arcing throw, bright white-gold/orange
# player explosion with light smoke, HUD charge dots) & Robotic Boomerang (amber motion trail, spin shred, U3 vortex).
C4_DRAW_SIZE = (0.88, 0.66)             # tiles: placed / flying Tech Charge size
C4_MINI_DRAW_SCALE = 0.76               # scale multiplier for the U2 mini charge
C4_THROW_ARC_HEIGHT = 0.55              # tiles peak visual arc lift during throw
C4_BLINK_PERIOD = 0.72                  # s per steady amber LED blink cycle while landed
C4_BLINK_FAST_PERIOD = 0.30             # s per faster blink cycle when U3 2nd blast is armed
C4_LED_GLOW_RADIUS = 0.85               # tiles additive amber glow radius around landed charge
C4_LED_PX = 4                           # px bright amber LED dot radius
COLOR_C4_AMBER = (0xFF, 0xB8, 0x30)     # amber LED & glow
COLOR_C4_AMBER_CORE = (0xFF, 0xF6, 0xD2)
COLOR_PLAYER_BLAST_FLASH = (0xFF, 0xF4, 0xD4)   # white-gold player explosion flash (doc 12 B2, B7)
COLOR_PLAYER_BLAST_RING = (0xFF, 0x8E, 0x24)    # bright orange fireball ring
COLOR_PLAYER_BLAST_INNER = (0xFF, 0xD6, 0x6A)   # golden inner shockwave ring
COLOR_PLAYER_BLAST_SMOKE = (0xC8, 0xC0, 0xB4)   # light warm smoke (distinct from enemy black smoke)
PLAYER_BLAST_TIME = 0.38                # s bright fireball ring duration
PLAYER_BLAST_SMOKE_TIME = 0.80          # s light smoke linger duration
PLAYER_BLAST_SMOKE_PUFFS = 7
PLAYER_BLAST_SMOKE_ALPHA = 125          # 0-255 lighter than enemy soot
PLAYER_BLAST_SPARKS = 18                # golden-orange sparks on detonation
HUD_C4_DOT_PX = 5                       # px radius of each placed-charge blinking amber dot on HUD
HUD_C4_DOT_GAP = 14                     # px spacing between HUD placed-charge dots
BOOMERANG_DRAW_SIZE = 1.7              # tiles: flying / parked / spinning Robotic Boomerang diameter
BOOMERANG_SPIN_DEG_S = 1080.0           # deg / s rotation speed while flying out / back
BOOMERANG_SHRED_DEG_S = 2160.0          # deg / s ultra-fast rotation speed during U2/U3 spin
BOOMERANG_TRAIL_POINTS = 14             # recent flight positions kept for the amber motion trail
BOOMERANG_TRAIL_WIDTH_PX = 7            # px max width of the fading amber motion trail
BOOMERANG_GLOW_RADIUS = 0.95            # tiles additive amber glow while active / spinning
BOOMERANG_PARKED_TINT = (130, 126, 122) # dimmed look while parked & powered off
BOOMERANG_SHRED_RING_PX = 3             # px spinning blade ring width during U2/U3 spin
BOOMERANG_VORTEX_ARCS = 4               # swirling inward wind-arc streams during U3 vortex
BOOMERANG_VORTEX_SWIRL_SPEED = 5.5      # rad / s swirl rotation speed for U3 vortex
BOOMERANG_HUD_DIM_ALPHA = 105           # 0-255 HUD icon opacity while boomerang is out (doc 12 C5)
COLOR_BOOMERANG_TRAIL = (0xFF, 0xB4, 0x32)
COLOR_BOOMERANG_CORE = (0xFF, 0xF2, 0xC8)
COLOR_BOOMERANG_VORTEX = (0xFF, 0xC4, 0x48)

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
SPEED_CAP_WALK = 2.5            # safety caps on the multipliers with every bonus (doc 05 §2)
SPEED_CAP_SPRINT = 3.4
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
ARMOR_PRICE_PER_POINT = 175     # every defense point costs the same (doc 11 §4.4) ...
ARMOR_STRONG_TAX = 400          # ... and a strong piece adds this flat tax (strong replaces weak, no refund)
DEFENSE_PER_POINT = 0.03        # damage blocked per defense point
MAX_DAMAGE_REDUCTION = 0.60     # safety cap (applied after armor pierce)

# ==================================================================================================
# WEAPONS  (doc 05 §2, §5, §7; doc 01 §6-§7) — damage in HP, times in s, distances in tiles
# ==================================================================================================
GUN_MAX_RANGE = 35.0            # default range of instant-hit shots (about the screen edge)
RELOAD_TIME_DEFAULT = 1.0       # shared reload time; a gun's "reload_time" overrides it
CLICK_BUFFER = 0.1              # a click this early before the weapon is ready is remembered
WEAPON_SWITCH_TIME = 0.15        # (FAST_HANDS_SWITCH_TIME with Fast Hands)
WEAPON_SLOTS = 2                # gun slots (3 with +1 Weapon Slot, slice 20)
STARTING_GUNS = ("pistol",)     # slot 1, slot 2 ... (doc 01 §1)
STARTING_MELEE = "knife"

# Per weapon (doc 05 §5). "type": "gun" | "melee".
# Guns: "fire_mode" auto | semi, "shot" hitscan, "fire_interval" start-to-start, "magazine", "reserve" (what
# a fresh gun comes with), "reload_time" (None = RELOAD_TIME_DEFAULT), "range" (None = GUN_MAX_RANGE, INF =
# unlimited: stops at walls), "pierce" (creatures it goes through after the first; INF = all of them),
# "knockback" (tiles of push on kb_resist 0; the Shotgun's is PER PELLET that hits).
#   Optional: "pellets" + "spread_angle" (degrees, fixed fan, pellets evenly spaced; overkill pellets pass through
#   dead creatures, one blast = one shield hit); "burst" + "burst_interval" (bullets per trigger pull and the gap
#   between them; fire_interval counts burst start to burst start); "ammo": "heat" (no magazine / reserve /
#   reload: "heat_shots" in a row overheat, after "cool_delay" s without firing the heat drops by "cool_rate" of the
#   bar per second, an overheat locks the gun for "overheat_lock" s while the bar drains).
# Melee (doc 01 §6 names them KNIFE_*): "arc" (degrees), "reach" (tiles, measured to the creature's edge),
# "cooldown" (from the swing; counts while holstered), "hit_delay", "interrupts" (cancels wind-ups and fuses).
#   Optional "battery" (kJ, 1 per swing, hit or miss; Max Ammo recharges it) + "hilt_damage" / "hilt_cooldown"
#   (the empty-battery hilt bash: the knife's 15 and 2.0 s, the saber's own knockback, doc 05 §4).
# Only built weapons are listed: the chest and the `weapon` command offer exactly these.
# "upgrades" (doc 05 §6, slice 21): U1, U2, U3 in their fixed order, each a dict of the stats that change at that
#   level (later levels apply on top). "total" = magazine + reserve of a fresh / refilled gun at that level (the
#   reserve is total - magazine). "unique" names the level's unique effect (doc 05 §6.3: U2 = effect A, U3 = effect
#   B, A stays); only the uniques in systems/machines.BUILT_UNIQUES work yet, the others are sold with their general
#   part only (plan §2.6). Unique values ride along in the same dict ("double", "speed_bonus", "stab").
#   Damage steps = base x UPGRADE_DAMAGE_MULTS rounded up (tests check it; the Knife / Hammer table rows are 20 / 25 /
#   30 as doc 05 §6.2 writes them, plan §9 #23).
INF = float("inf")
LASER_OVERHEAT_LOCK = 4.7       # s locked after an overheat (doc 05 §7)
SABER_BATTERY = 100             # kJ = swings before the hilt bash (doc 05 §7)
DOT_TICK = 0.5                  # s between damage-over-time ticks (bleed, burn; doc 05 §2)
PISTOL_DOUBLE_GAP = 0.15        # s from the 1st to the 2nd bullet of a Pistol U2 / U3 pair (doc 05 §6.3)
PISTOL_DOUBLE_DAMAGE = (0.5, 1.0)   # the 2nd bullet's damage share: U2 half, U3 full
KNIFE_SPEED_BONUS = (0.3, 0.15)    # Knife U2 "light feet": + walk, + sprint while holding the knife
KNIFE_STAB_MULT = 4.0           # Knife U3 stab: x knife damage, one creature, no knockback
KNIFE_STAB_COOLDOWN = 8.0      # s (separate from the swing)
KNIFE_BLEED_DPS = 100            # the stab's bleed: damage / s until the creature dies (ticks every DOT_TICK)
# Slice 27 (doc 05 §6.3-§6.5): the unique upgrades of the Shotgun, Sniper, Rifle and Rainbow Rifle.
SHOTGUN_STUN_MAX_PELLETS = 2    # Shotgun U3 glancing stun: a creature surviving 1..this many landed pellets of a blast
SHOTGUN_STUN_TIME = 1.5         # s stunned
SNIPER_CRIT_ZONE = 0.25         # Sniper U3: the ray passes within this x the creature's radius of its center = crit
SNIPER_CRIT_MULT = 2.0          # crit damage multiplier (coins still follow the HP removed)
RIFLE_LONE_BONUS = 0.45         # Rifle U3 lone target: + damage with no other creature near the target
RIFLE_LONE_PER_NEIGHBOR = 0.15  # - this per other creature near it (3+ = no bonus)
RIFLE_LONE_RADIUS = 3.0         # tiles, target center to the other creature's center
RAINBOW_TRAIL_EVERY = 4         # Rainbow U2: every 4th burst of the gun lays a slow trail (bursts 4, 8, 12...)
RAINBOW_SPEED_TRAIL_OFFSET = 2  # Rainbow U3: the speed trail comes this many bursts after a slow one (2, 6, 10...)
RAINBOW_TRAIL_WIDTH = 1.0       # tiles (the strip along the burst's first bullet)
RAINBOW_TRAIL_TIME = 3.0        # s a trail lasts
RAINBOW_SLOW = 0.30             # slow trail: 30% of the creature's speed removed (strongest slow counts)
RAINBOW_SLOW_LINGER = 0.25      # s the slow stays after the creature leaves the trail
RAINBOW_SPEED_BONUS = (0.6, 0.45)  # speed trail: + walk, + sprint while the boost runs
RAINBOW_SPEED_TIME = 2.0        # s the boost runs, restarted by touching a speed trail again
# Slice 28 (doc 05 §6.3-§6.5): the unique upgrades of the Ray Gun, Laser Pistol, Hammer and Red Light Saber.
RAY_REAR_DAMAGE = (0.5, 1.0)    # Ray Gun U2 / U3 rear shot damage share: U2 50%, U3 full
RAY_REAR_INTERVAL = 0.5         # s: rear shot's own fire_interval (independent of left click, doc 05 §6.3)
LASER_HEAT_DAMAGE = 0.5         # Laser U2: damage x (1 + this x heat fraction); +45% at 90% heat
LASER_HEAT_SPEED = (0.8, 0.50) # Laser U3: + walk, + sprint at full heat while holding it
HAMMER_STUN_TIME = 1.0          # Hammer U3: every creature hit is stunned this long (bosses immune)
SABER_BLOCK_WINDOW = 0.4        # Saber U2: s after a powered swing lands where front attacks are blocked
SABER_BLOCK_ARC = 90            # degrees: front arc centered on facing that blocks
SABER_REFLECT_MULT = 2.0        # Saber U3: blocked attacks deal this x saber damage back to the sender
SLIME_SPEED = 30.0
SLIME_RADIUS = 0.18
SLIME_MAX_BOUNCES = 10
# Rows are weapon levels, columns are direct / one / two / three or more banks.
SLIME_DAMAGE = ((30, 55, 75, 90), (41, 74, 101, 121), (51, 92, 126, 151), (60, 110, 150, 180))
SLIME_BURN_DPS = (0, 15, 30, 45)
SLIME_BURN_TIME = 3.0
SLIME_SPREAD_RADIUS = 1.0
PULSE_POINTS = 7
PULSE_SPEED = 20.0
PULSE_WIDTH = (1.5, 8.0)
PULSE_CHARGE_STAGES = ((0.3, 14.0, 5), (0.7, 18.0, 4))
PULSE_RECALL_DAMAGE = 0.5
PULSE_END_WAIT = 0.5
# Slice 33: Tech Charge (doc 05 §3, §5.1, §6.2-§6.5, §7).
C4_THROW_SPEED = 20.0                   # tiles / s throw speed
C4_THROW_RANGE = 20.0                   # tiles max throw distance
C4_RADIUS = 3.0                         # tiles blast radius (edge to edge, with LOS)
C4_SELF_DAMAGE = 8.0                    # HP self-damage to the player (2 hearts; armor & i-frames apply)
C4_SELF_PUSH_MULT = 4.5                 # player push speed = knockback x this (9.0 = full max shove on main)
C4_MAX_PLACED = 1                       # max charges out at once (U2 raises to C4_U2_MAX_PLACED)
C4_U2_MAX_PLACED = 2                    # max charges out at U2 / U3 (1 full + 1 mini)
C4_INTERVAL_AFTER_BLAST = 0.5           # s wait after detonation before next throw (and between U2 throws)
C4_MINI_SCALE = 0.5                     # U2 mini charge: 50% damage, 50% self-damage (4 HP)
C4_MINI_RADIUS = 2.0                    # U2 mini charge blast radius (tiles)
C4_SECOND_BLAST_DELAY = 0.5             # U3 double blast: min s between 1st and 2nd detonation
C4_HITBOX_RADIUS = 0.22                 # tiles wall-collision radius when thrown
# Slice 34: Robotic Boomerang (doc 05 §3, §5.1, §6.2-§6.5, §7).
BOOMERANG_THROW_INTERVAL = 0.6          # s throw-to-throw interval (caps point-blank spam)
BOOMERANG_CATCH_DELAY = 0.1             # s min wait after catch before next throw
BOOMERANG_SPEED_OUT = 16.0              # tiles / s outbound speed
BOOMERANG_SPEED_BACK = 20.0             # tiles / s return speed (through walls)
BOOMERANG_HITBOX = 1.5                  # tiles diameter (doc 05 §5.1)
BOOMERANG_RADIUS = BOOMERANG_HITBOX / 2 # tiles collision radius
BOOMERANG_SPIN_TIME = 1.5               # U2 spin duration (s)
BOOMERANG_VORTEX_TIME = 1.6             # U3 vortex spin duration (s)
BOOMERANG_SPIN_TICK = 0.2              # s between spin damage ticks
BOOMERANG_SPIN_DAMAGE = 0.40            # fraction of boomerang damage per spin tick
BOOMERANG_PULL_RADIUS = 5.0             # U3 vortex pull radius (tiles)
BOOMERANG_PULL_SPEED = 10.0              # U3 vortex pull speed (tiles / s, reduced by kb_resist)

WEAPONS = {
    "pistol": {"type": "gun", "fire_mode": "semi", "shot": "hitscan", "damage": 25, "fire_interval": 0.40,
               "magazine": 13, "reserve": 290, "reload_time": None, "range": None, "pierce": 0,
               "knockback": 0.0,
               "upgrades": (
                   {"damage": 34, "total": 400},
                   {"damage": 42, "magazine": 16, "knockback": 0.7, "unique": "double_barrel", "double": PISTOL_DOUBLE_DAMAGE[0]},
                   {"damage": 50, "total": 500, "knockback": 1.4, "unique": "full_second", "double": PISTOL_DOUBLE_DAMAGE[1]})},
    "shotgun": {"type": "gun", "fire_mode": "semi", "shot": "hitscan", "damage": 20, "fire_interval": 0.80,
                "magazine": 6, "reserve": 42, "reload_time": None, "range": 10.0, "pierce": 0,
                "knockback": 0.15, "pellets": 8, "spread_angle": 30,
                "upgrades": (
                    {"damage": 27, "total": 60},
                    {"damage": 34, "magazine": 8, "unique": "more_pellets", "pellets": 10},
                    {"damage": 40, "total": 72, "unique": "glancing_stun"})},
    "sniper": {"type": "gun", "fire_mode": "semi", "shot": "hitscan", "damage": 150, "fire_interval": 1.10,
               "magazine": 5, "reserve": 35, "reload_time": None, "range": None, "pierce": 1,
               "knockback": 0.0,
               "upgrades": (
                   {"damage": 201, "total": 50},
                   {"damage": 251, "magazine": 7, "unique": "pierce_more", "pierce": 3},
                   {"damage": 300, "total": 60, "unique": "headshot"})},
    "rifle": {"type": "gun", "fire_mode": "auto", "shot": "hitscan", "damage": 20, "fire_interval": 0.15,
              "magazine": 30, "reserve": 220, "reload_time": None, "range": None, "pierce": 0,
              "knockback": 0.0,
              "upgrades": (
                  {"damage": 27, "total": 350},
                  {"damage": 34, "magazine": 40, "unique": "faster_fire", "fire_interval": 0.12},   # doc x0.8
                  {"damage": 40, "total": 450, "unique": "lone_target"})},
    "rainbow": {"type": "gun", "fire_mode": "auto", "shot": "hitscan", "damage": 17, "fire_interval": 0.45,
                "magazine": 60, "reserve": 300, "reload_time": 1.5, "range": None, "pierce": 0,
                "knockback": 0.0, "burst": 3, "burst_interval": 0.07,
                "upgrades": (
                    {"damage": 23, "total": 450},
                    {"damage": 29, "magazine": 75, "unique": "slow_trail"},
                    {"damage": 34, "total": 540, "unique": "speed_trail"})},
    "slime_gun": {"type": "gun", "fire_mode": "semi", "shot": "slime", "damage": SLIME_DAMAGE[0][0], "fire_interval": 0.4,
                  "magazine": 8, "reserve": 72, "reload_time": 1.2, "range": 50.0, "pierce": 0, "knockback": 0.0,
                  "upgrades": ({"damage": SLIME_DAMAGE[1][0], "total": 100},
                               {"damage": SLIME_DAMAGE[2][0], "magazine": 10, "unique": "fire"},
                               {"damage": SLIME_DAMAGE[3][0], "total": 120, "unique": "spreading_fire"})},
    "pulse_cannon": {"type": "gun", "fire_mode": "semi", "shot": "pulse", "damage": 60, "fire_interval": 0.70,
                     "magazine": 6, "reserve": 42, "reload_time": 1.2, "range": 8.0, "pierce": 6, "knockback": 2.5,
                     "upgrades": ({"damage": 81, "total": 60},
                                  {"damage": 101, "magazine": 8, "unique": "charge"},
                                  {"damage": 120, "total": 72, "unique": "recall"})},
    "ray_gun": {"type": "gun", "fire_mode": "semi", "shot": "hitscan", "damage": 50, "fire_interval": 0.75,
                "magazine": 12, "reserve": 48, "reload_time": None, "range": INF, "pierce": INF,
                "knockback": 0.0,
                "upgrades": (
                    {"damage": 67, "total": 80},
                    {"damage": 84, "magazine": 16, "unique": "rear_shot", "rear": RAY_REAR_DAMAGE[0]},
                    {"damage": 100, "total": 100, "unique": "rear_full", "rear": RAY_REAR_DAMAGE[1]})},
    "laser": {"type": "gun", "fire_mode": "semi", "shot": "hitscan", "damage": 34, "fire_interval": 0.35,
              "magazine": None, "reserve": None, "reload_time": None, "range": None, "pierce": 0,
              "knockback": 0.0, "ammo": "heat", "heat_shots": 8, "cool_delay": 0.4, "cool_rate": 0.5,
              "overheat_lock": LASER_OVERHEAT_LOCK,
              "upgrades": (
                  {"damage": 46, "heat_shots": 9},
                  {"damage": 57, "heat_shots": 10, "unique": "heat_damage"},
                  {"damage": 68, "heat_shots": 12, "unique": "heat_speed"})},
    "tech_charge": {"type": "gun", "fire_mode": "semi", "shot": "tech_charge", "damage": 150,
                    "fire_interval": C4_INTERVAL_AFTER_BLAST, "magazine": None, "reserve": 20,
                    "reload_time": None, "range": C4_THROW_RANGE, "pierce": INF, "knockback": 2.0,
                    "ammo": "charges",
                    "upgrades": (
                        {"damage": 201, "reserve": 25},
                        {"damage": 251, "reserve": 30, "unique": "mini_charge"},
                        {"damage": 300, "reserve": 35, "unique": "double_blast"})},
    "boomerang": {"type": "gun", "fire_mode": "semi", "shot": "boomerang", "damage": 40,
                  "fire_interval": BOOMERANG_THROW_INTERVAL, "magazine": None, "reserve": None,
                  "reload_time": None, "range": 12.0, "pierce": INF, "knockback": 0.5,
                  "ammo": "none",
                  "upgrades": (
                      {"damage": 54},
                      {"damage": 67, "unique": "spin"},
                      {"damage": 80, "unique": "vortex"})},
    "knife": {"type": "melee", "damage": 15, "knockback": 8.0, "arc": 90, "reach": 2.0, "cooldown": 2.0,
              "hit_delay": 0.10, "interrupts": True,
              "upgrades": (
                  {"damage": 20, "knockback": 8.8},
                  {"damage": 25, "knockback": 9.8, "unique": "light_feet", "speed_bonus": KNIFE_SPEED_BONUS},
                  {"damage": 30, "knockback": 11.2, "unique": "stab", "stab": True})},
    "hammer": {"type": "melee", "damage": 15, "knockback": 15.0, "arc": 120, "reach": 3.0, "cooldown": 3.0,
               "hit_delay": 0.15, "interrupts": True,
               "upgrades": (
                   {"damage": 20, "knockback": 16.5},
                   {"damage": 25, "knockback": 17.5, "unique": "full_swing", "arc": 360},
                   {"damage": 30, "knockback": 20.0, "unique": "stun"})},
    "saber": {"type": "melee", "damage": 60, "knockback": 0.75, "arc": 90, "reach": 2.5, "cooldown": 0.4,
              "hit_delay": 0.05, "interrupts": False, "battery": SABER_BATTERY, "hilt_damage": 15,
              "hilt_cooldown": 0.8,
              "upgrades": (
                  {"damage": 81, "battery": 130},
                  {"damage": 101, "battery": 160, "unique": "block"},
                  {"damage": 120, "battery": 200, "unique": "reflect"})},
}

# ==================================================================================================
# CREATURES  (doc 03 §4, §7; doc 05 §2 knockback)
# ==================================================================================================
CREATURE_KNOCKBACK_DECAY = 5.0  # 1/s: a push of D tiles starts at D x this tiles / s and slows by e^(-decay t)
CREATURE_KNOCKBACK_STOP = 0.05  # pushes slower than this (tiles / s) stop

# Base stats per creature, round 1, before hidden scaling (doc 03 §7). Every key exists from slice 5: a
# creature without its own behavior yet uses the stand-in (the basic melee chaser) with these stats.
#   hp · speed (x the player's base walk speed PLAYER_SPEED) · damage (per hit; Hound: per drain tick)
#   armor_pierce 0..1 · attack_range (tiles, edge to edge; Bombers: trigger, Hound: pounce)
#   windup / cooldown (s; Bombers: fuse / None, Hound: pounce / re-latch) · kb_resist 0..1
#   barricade_tiles (opening it needs, 1 or 2) · hitbox (DIAMETER, tiles) · plank_time (s per plank)
#   coin_mult (x 0.5 coins per HP removed)
ENEMIES = {
    "zombie":             {"hp": 100, "speed": 0.75, "damage": 4.0, "armor_pierce": 0.00, "attack_range": 1.3,
                           "windup": 0.35, "cooldown": 1.0, "kb_resist": 0.00, "barricade_tiles": 2,
                           "hitbox": 1.6, "plank_time": 1.2, "coin_mult": 1.0},
    "poison_zombie":      {"hp": 100, "speed": 0.75, "damage": 2.5, "armor_pierce": 0.00, "attack_range": 1.3,
                           "windup": 0.35, "cooldown": 1.0, "kb_resist": 0.00, "barricade_tiles": 2,
                           "hitbox": 1.6, "plank_time": 1.2, "coin_mult": 1.0},
    "carrier_zombie":     {"hp": 120, "speed": 0.70, "damage": 4.0, "armor_pierce": 0.00, "attack_range": 1.3,
                           "windup": 0.35, "cooldown": 1.0, "kb_resist": 0.15, "barricade_tiles": 2,
                           "hitbox": 1.6, "plank_time": 1.2, "coin_mult": 1.0},
    "baby_zombie":        {"hp": 60, "speed": 1.25, "damage": 2.5, "armor_pierce": 0.00, "attack_range": 1.0,
                           "windup": 0.20, "cooldown": 0.7, "kb_resist": 0.00, "barricade_tiles": 1,
                           "hitbox": 0.85, "plank_time": 1.0, "coin_mult": 1.0},
    "spider":             {"hp": 65, "speed": 1.25, "damage": 3.0, "armor_pierce": 0.00, "attack_range": 1.2,
                           "windup": 0.25, "cooldown": 0.8, "kb_resist": 0.10, "barricade_tiles": 2,
                           "hitbox": 1.5, "plank_time": 1.2, "coin_mult": 1.0},
    "web_spider":         {"hp": 65, "speed": 1.20, "damage": 3.0, "armor_pierce": 0.00, "attack_range": 1.2,
                           "windup": 0.25, "cooldown": 0.8, "kb_resist": 0.10, "barricade_tiles": 2,
                           "hitbox": 1.5, "plank_time": 1.2, "coin_mult": 1.0},
    "translucent_spider": {"hp": 55, "speed": 1.25, "damage": 3.0, "armor_pierce": 0.00, "attack_range": 1.2,
                           "windup": 0.25, "cooldown": 0.8, "kb_resist": 0.10, "barricade_tiles": 2,
                           "hitbox": 1.5, "plank_time": 1.2, "coin_mult": 1.0},
    "tank":               {"hp": 300, "speed": 0.55, "damage": 8.0, "armor_pierce": 0.00, "attack_range": 1.8,
                           "windup": 0.65, "cooldown": 1.6, "kb_resist": 0.75, "barricade_tiles": 2,
                           "hitbox": 1.6, "plank_time": 0.5, "coin_mult": 1.0},
    "skeleton":           {"hp": 80, "speed": 0.75, "damage": 3.5, "armor_pierce": 0.00, "attack_range": 8.0,
                           "windup": 0.40, "cooldown": 1.4, "kb_resist": 0.00, "barricade_tiles": 2,
                           "hitbox": 1.5, "plank_time": 1.2, "coin_mult": 1.0},
    "splasher":           {"hp": 90, "speed": 0.75, "damage": 4.5, "armor_pierce": 0.00, "attack_range": 14.0,
                           "windup": 0.55, "cooldown": 2.0, "kb_resist": 0.00, "barricade_tiles": 2,
                           "hitbox": 1.6, "plank_time": 1.2, "coin_mult": 1.0},
    "bomb_skeleton":      {"hp": 45, "speed": 1.55, "damage": 8.0, "armor_pierce": 0.0, "attack_range": 1.5,
                           "windup": 0.30, "cooldown": None, "kb_resist": 0.00, "barricade_tiles": 1,
                           "hitbox": 0.85, "plank_time": 0.9, "coin_mult": 1.0},
    "volatile_bomber":    {"hp": 45, "speed": 1.55, "damage": 8.0, "armor_pierce": 0.0, "attack_range": 1.5,
                           "windup": 0.30, "cooldown": None, "kb_resist": 0.00, "barricade_tiles": 1,
                           "hitbox": 0.85, "plank_time": 0.9, "coin_mult": 1.0},
    "bat":                {"hp": 25, "speed": 1.05, "damage": 1.5, "armor_pierce": 0.00, "attack_range": 1.0,
                           "windup": 0.20, "cooldown": 0.9, "kb_resist": 0.00, "barricade_tiles": 1,
                           "hitbox": 0.7, "plank_time": 1.0, "coin_mult": 0.4},
    "zigzag_bat":         {"hp": 25, "speed": 1.05, "damage": 1.5, "armor_pierce": 0.00, "attack_range": 1.0,
                           "windup": 0.20, "cooldown": 0.9, "kb_resist": 0.00, "barricade_tiles": 1,
                           "hitbox": 0.7, "plank_time": 1.0, "coin_mult": 0.4},
    "hound":              {"hp": 45, "speed": 1.65, "damage": 0.5, "armor_pierce": 0.0, "attack_range": 1.2,
                           "windup": 0.15, "cooldown": 1.5, "kb_resist": 0.10, "barricade_tiles": 1,
                           "hitbox": 0.85, "plank_time": 1.0, "coin_mult": 1.0},
}
HOUND_MAX_LATCHED = 3
HOUND_LATCH_SLOW_BY_COUNT = (0.20, 0.30, 0.35)
HOUND_CIRCLE_RADIUS = 4.0
HOUND_DRAIN_INTERVAL = 0.5
STANDIN_COOLDOWN = 1.0          # s: a stand-in whose own row has no cooldown (Bombers) attacks again after this
STANDIN_MAX_REACH = 1.5         # tiles: a stand-in is a MELEE chaser; ranged rows (Skeleton, Splasher) cap here

# Spiders (doc 03 §2 Fast, §7)
WEB_DROP_INTERVAL = 0.6         # s between cobweb patches a moving Web Spider drops
WEB_DURATION = 5.0              # s a patch lives before it is gone (it fades out over WEB_FADE_TIME)
WEB_SLOW_FACTOR = 0.35          # the player moves 35% slower while standing on a web (webs never slow creatures)
WEB_RADIUS = 0.8                # tiles: a patch's radius; the player is "on" it while their center is inside (default)
WEB_DROP_BEHIND = 0.45          # tiles behind the spider's center a patch is dropped
WEB_SLOW_LINGER = 0.1           # s the web slow holds after stepping off (no flicker between patches)
WEB_MAX = 90                    # patches alive at once (the oldest goes first)
TRANSLUCENT_ALPHA = 0.35        # Translucent Spider opacity (eyes stay fully visible)
TRANSLUCENT_FLASH_TIME = 0.35   # s it shows at full opacity after taking damage

# Poison Zombie (doc 03 §2, §4, §7; doc 04 §4): landing melee hits poison the player. Ticks scale with tier_dmg,
# apply armor normally, reset the 10 s regen timer, and never grant / trigger i-frames or knockback.
POISON_TICK_DAMAGE = 1.0        # raw damage per poison tick (before tier_dmg and armor)
POISON_TICK_INTERVAL = 1.0      # s between poison ticks
POISON_DURATION = 4.0           # s duration of poison (refreshed on re-hit, no stacking)

# Ranged creatures & enemy shots (doc 03 §2 Ranged, §5 positioning). They follow the field until the player is
# within attack_range AND in line of sight (no `#` / `O` / closed door / plank row between), then stand, wind
# up and throw at where the player IS at the release (no leading). No melee; point-blank they keep shooting.
SKELETON_PROJ_SPEED = 20.0      # tiles / s: fast, non-homing (a sideways strafe at walk speed dodges it at range)
SPLASHER_PROJ_SPEED = 18.0      # tiles / s: thrown purple flask (fast, non-homing; splashes on hit / wall / max range)
SPLASHER_RADIUS = 1.5           # tiles: splash damage radius (edge to edge, player only, never hurts creatures)
SPLASH_WALL_BACKOFF = 0.05      # tiles pulled back off a wall face so splash LOS stays on the open floor side
PROJ_MAX_DISTANCE = 20.0        # tiles a Skeleton / Splasher shot flies at most (passes over `+`)
ENEMY_SHOT_KINDS = ("bone", "web", "flask")   # Skeleton bone, Spider Queen web (22), Splasher flask (29)
ENEMY_SHOT_RADIUS = {"bone": 0.18, "web": 0.32, "flask": 0.22}   # collision radius per shot kind (tiles)
ENEMY_SHOTS_MAX = 150           # enemy shots alive at once (the oldest goes first)
RANGED_KEYS = ("skeleton", "splasher")        # creatures that shoot instead of striking

# Bomb Skeletons (doc 03 §2 Hazards, §7). The fuse is the row's `windup` (0.3 s, BOMB_FUSE_TIME in doc 03), the
# trigger its attack_range (1.5 tiles edge to edge); the blast hits the player with the row's damage / armor_pierce.
BOMB_RADIUS = 2.5               # tiles: the blast reaches what it can see within this (edge)
BOMB_FRIENDLY_DAMAGE = 25       # flat damage to creatures in the blast (x the round's HP scale); pays no coins
BOMB_FRIENDLY_KNOCKBACK = 1.5   # tiles of push on creatures in the blast (kb_resist 0)

# Bats (doc 03 §2 Swarm, §5): fly over `+` (the flying field); the Zigzag Bat weaves in open space
ZIGZAG_AMPLITUDE = 2.5          # tiles: total side-to-side width of the weave
ZIGZAG_FREQUENCY = 0.9          # Hz: full weaves per second
BAT_KEYS = ("bat", "zigzag_bat")     # creatures grouped into packs (doc 04 §3.3)

# Combat (doc 03 §4)
MELEE_HIT_LENIENCY = 0.3        # tiles: at the end of a wind-up the hit lands only within attack_range + this
ATTACK_STRIKE_TIME = 0.15       # s the strike ("attack" state) lasts after the hit resolves (look only)
DEATH_FADE_TIME = 0.5           # s a dead creature collapses and fades before it is removed (doc 12 B3)

# Movement & crowds (doc 03 §4 body blocking, §5 pathfinding)
CREATURE_ACCEL_TIME = 0.12      # s from standing to full speed
CREATURE_TURN_RATE = 12.0       # radians / s the facing turns toward where it goes / its target
SEPARATION_STRENGTH = 12.0      # tiles / s of push apart per tile two creatures overlap (soft: they may overlap)
SEPARATION_MAX = 9.0            # tiles / s: cap on the summed push apart (above a Zombie's walk, so crowds spread)
CREATURE_MAX = 200              # alive at once through `spawn` (stress tests; rounds have their own cap)
CREATURE_SPAWN_SEARCH = 8       # tiles `spawn` looks for a free spot around the asked one
CREATURE_SPAWN_SPREAD = 1.1     # `spawn n at=cursor`: spacing of the spiral the n creatures stand on (x diameter)

# ==================================================================================================
# FLOW  (plan §2.7, doc 00 §3) — the ground flow field and the spatial hash
# ==================================================================================================
FLOW_NODES_PER_FRAME = 3000     # tiles the field rebuild may visit per game step (= per frame at 1x), ~2 ms
FLOW_DIRECT_RADIUS = 5.0        # tiles (edge to edge): closer than this with a clear walking line, steer straight
WALK_CLEAR_MARGIN = 0.05        # tiles: the "clear walking line" test runs this far inside the creature's edges
SPATIAL_CELL = 2.0              # tiles per spatial hash cell (>= the biggest creature hitbox diameter)
MAP_CHANGES_KEPT = 64           # map changes (door opened...) remembered; a field further behind rebuilds its
                                # neighbor arrays from scratch

# Firing-lane dummy (doc 13 §13.5): a target that doesn't move or attack (knockback still pushes it).
DUMMY_HP = 100                  # a round-1 Zombie
DUMMY_HITBOX_RADIUS = 0.8       # a Zombie's (1.6 tiles across, doc 05 §5.2)
DUMMY_RESPAWN_TIME = 1.0        # s after a kill until it stands up again with full HP (respawn=off: it stays dead)
DUMMY_SPAWN_DISTANCE = 3.0      # `dummy` with no dist=: tiles edge to edge in front of the player
DUMMY_LINE_GAP = 0.6            # `dummy n=5`: tiles between neighbors, edge to edge
DUMMY_SEARCH = 6                # tiles to look for a free spot
DUMMY_MAX = 60                  # dummies alive at once
AIM_ANGLE_POINT = 10.0          # `aim angle <deg>`: tiles to the point the player faces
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
# Door prices by the tier the map stores (doc 02 §3, doc 11 §4.1: 0.75 / 1 / 1.3 / 1.75 of tier 1). All 11: 8,750.
DOOR_PRICE_TIER_0 = 500         # Dining <-> Kitchen
DOOR_PRICE_TIER_1 = 675         # the outer ring: Music <-> Dining / Trophy, Dining <-> Garden, Trophy <-> Reception
DOOR_PRICE_TIER_2 = 875         # into the Library, Master Bedroom, Taxidermy Room
DOOR_PRICE_TIER_3 = 1175        # Taxidermy <-> Alchemy Lab

# ==================================================================================================
# LUCKY_CHEST  (doc 06, doc 11 §4.2)
# ==================================================================================================
# The pool = every BUILT weapon (balance.WEAPONS) except these (doc 06 §1: never the Pistol or the Knife).
CHEST_NEVER = ("pistol", "knife")
CHEST_PRICE = 700               # x1, fixed for the whole match
CHEST_MULT_NORMAL = 1.0
CHEST_MULT_ELIMINATE = 1.5      # 1,050
CHEST_MULT_PICK = 2.5           # 1,750
CHEST_MULT_EXACT = 4.0          # 2,800
CHEST_ELIMINATE_COUNT = 3       # weapons removed with Eliminate
CHEST_PICK_COUNT = 3            # weapons chosen with Pick
CHEST_ROLL_TIME = 3.0           # s the icons cycle above the chest (not for Exact)
CHEST_WEAPON_WAIT = 20.0        # s the rolled weapon waits on the chest
CHEST_EXPIRE_FLICKER = 3.0      # s: it flickers over the end of the wait
LUCKY_CHEST_USES_BEFORE_MOVE = 3
CHEST_FIRST_MOVE_MAX_LOCKED_DOORS = 1   # first move: at most this many closed doors from the unlocked rooms
CHEST_START_ROOMS = ("Music Room", "Dining Room", "Trophy Room")    # the active chest at match start

# ==================================================================================================
# POWER  (doc 07 §1-§5, §7) — the switch, the power menu and its payment, the rumor and the clue note.
# ==================================================================================================
POWER_ROOMS = ("Library", "Taxidermy Room", "Master Bedroom")   # candidate rooms; one switch spot is chosen
POWER_PRICE = 875               # fixed, paid on Start, covers POWER_ATTEMPTS attempts
POWER_TASK_OPTIONS = 3          # tasks offered per payment
POWER_ATTEMPTS = 3              # attempts per payment
POWER_HINT_MATCHES = 2          # the first matches (save.json counter) that show the candidate-rooms rumor
POWER_HINT_AFTER_ROUND = 1      # the rumor appears when this round ends; it stays until dismissed (E / click)
# The clue note (doc 07 §3, doc 02 §6): 1 note per match, its clue from the switch room's pool (`setup` stream)
CLUE_REVEAL_DISTANCE = 7.0      # tiles, center to center, plus line of sight (# and O block, + doesn't)
CLUE_FADE_TIME = 0.5            # s fade in / out
CLUE_START_ROOM_CHANCE = 0.33   # the note lies in the start room; else in the first opened of CLUE_BRANCH_ROOMS
CLUE_START_ROOM = "Music Room"
CLUE_BRANCH_ROOMS = ("Dining Room", "Trophy Room")    # one spot rolled in each; the first opened keeps its note

# ==================================================================================================
# TASKS  (doc 08) — each task's Easy / Hard values. Timers are guesses until playtesting.
# Ranges are (low, high), both included. Only BUILT tasks are offered (plan §2.6).
# ==================================================================================================
TASK_ORDER = ("quick_math", "aim_test", "integral", "timing_bar", "box_count", "color_sequence", "code_lock",
              "typing", "signal_conflict", "relay_logic")    # doc 08 §2 order (offer cards are shown in it)
TASKS = {
    "quick_math": {
        "easy": {"questions": 5, "time": 30.0, "add": (10, 99), "sub": (10, 99), "mul": (2, 9)},
        "hard": {"questions": 6, "time": 35.0, "mul_a": (12, 99), "mul_b": (3, 9), "mixed_a": (10, 99),
                 "mixed_bc": (2, 9), "sub": (10, 99)},
    },
    "aim_test": {                # one target at a time, shrinking; time limit = targets x target_life (built in)
        "easy": {"targets": 12, "target_radius": 28, "target_life": 1.6, "hearts": 4},  
        "hard": {"targets": 15, "target_radius": 18, "target_life": 1.3, "hearts": 2},
    },
    "timing_bar": {
        "easy": {"hits": 5, "zone_width": 0.15, "marker_speed": 1.0, "speed_gain_per_hit": 0.0, "hearts": 3,
                 "time": 20.0},
        "hard": {"hits": 6, "zone_width": 0.09, "marker_speed": 1.4, "speed_gain_per_hit": 0.05, "hearts": 2,
                 "time": 20.0},
    },
    "signal_conflict": {         # rule_switch_every = (low, high) prompts, both included
        "easy": {"prompts": 16, "rule_switch_every": (3, 5), "conflict_chance": 0.55, "switch_grace": 0.35,
                 "hearts": 3, "time": 30.0},
        "hard": {"prompts": 22, "rule_switch_every": (2, 3), "conflict_chance": 0.85, "switch_grace": 0.35,
                 "hearts": 2, "time": 30.0},
    },
}
TASK_INPUT_MAX_CHARS = 6        # typed answers: digits and a leading minus, at most this many characters
TASK_OFFER_TRIES = 20           # draws before the offer rule swaps a task by hand (never the same 3)
TIMING_BAR_MIN_JUMP = 1.0       # zone widths: after a hit the zone lands at least this far from the old one
AIM_MIN_JUMP = 2.5              # target radii: a new target appears at least this far from the last one
AIM_SPOT_TRIES = 12             # draws for a spot that far away before taking the last one
TASK_VALIDATE_INSTANCES = 1000  # dev/validate.py: instances generated per task and difficulty
TASK_ANSWER_LIMIT = 999         # dev/validate.py: every typed answer must stay within +- this

# ==================================================================================================
# PERKS  (doc 09 §1-§3, §6; doc 10 §1; doc 05 §2 slows / speed bonuses) — prices are PERK_PRICES x PERK_PRICE_UNIT
# ==================================================================================================
PERK_ORDER = ("quick_fire", "speed", "more_hp", "weapon_slot", "golden_bullets", "slow_bullets", "perk_slot",
              "energy_shield", "heavens_tp", "fast_hands", "sacrifice_of_arms", "barricadman", "bob_the_builder")
PERK_SLOTS = 3                  # base perk slots
PERK_PRICE_UNIT = 1000          # real price of 1x (Quick Fire, doc 11 §4.6)
PERK_PRICES = {                 # price multiplier per perk (doc 09 §2)
    "quick_fire": 1.0, "speed": 1.0, "more_hp": 1.5, "weapon_slot": 1.75, "golden_bullets": 1.3,
    "slow_bullets": 0.75, "perk_slot": 0.4, "energy_shield": 2.0, "heavens_tp": 0.75, "fast_hands": 1.0,
    "sacrifice_of_arms": 2.0, "barricadman": 0.8, "bob_the_builder": 1.5,
}
MENU_CLOSE_MARGIN = 1.0         # tiles past INTERACT_RADIUS before a side panel closes (doc 10 §1: no flicker)
QUICK_FIRE_RATE = 1.2           # every gun's fire_interval is divided by this (bursts: burst to burst only)
SPEED_PERK_WALK = 0.3          # added to the walk multiplier
SPEED_PERK_SPRINT = 0.2        # added to the sprint multiplier
MORE_HP_BONUS = 8               # HP (+2 hearts: 20 -> 28)
GOLDEN_BAG_SIZE = 10            # kills per shuffle bag
GOLDEN_LUCKY_PER_BAG = 1        # lucky kills per bag
GOLDEN_BONUS = 100              # coins per lucky kill (x the creature's coin_mult)
SLOW_BULLETS_AMOUNT = 0.30      # slow strength (30% of the speed removed)
SLOW_BULLETS_TIME = 1.5         # s, restarted by each hit
PLAYER_SHIELD_RECHARGE = 20.0   # s (Energy Shield perk, slice 35)
SHIELD_HOUND_BOUNCE = 2.5       # tiles push when Energy Shield bounces a pouncing Hound (slice 35)
HEAVENS_TP_INVULN = 1.0         # s (Heaven's TP, slice 35)
FAST_HANDS_RELOAD_MULT = 0.25   # reload time multiplier
FAST_HANDS_SWITCH_TIME = 0.01   # s weapon switch with the perk
SACRIFICE_DAMAGE_MULT = 1.5     # (Sacrifice of Arms, slice 35)
SACRIFICE_SLOTS_REMOVED = 1
BARRICADMAN_WINDUP = 0.5        # s repair wind-up
BARRICADMAN_INTERVAL = 0.4      # s per repaired plank
BARRICADMAN_COIN_MULT = 2.0     # coins per plank multiplier
BOB_WALL_LENGTH = 9             # tiles (Bob the Builder?, slice 36)
BOB_WALL_DISTANCE = 2           # tiles from the player to the wall's center line
BOB_PLANKS_PER_TILE = 2
BOB_WALL_TIME = 20.0            # s
BOB_COOLDOWN = 45.0             # s, counted from building
BOB_WALL_PATH_COST = 20         # extra flow-field tiles per wall plank tile
BOB_BREAK_REACH = 0.35          # tiles: creature edge-to-wall reach to break Bob planks
BOB_BREAK_ALIGN = 0.45          # tiles: along-wall alignment slack around a creature's window
BOB_BOSS_SMASH_RANGE = 0.9      # tiles: boss edge-to-wall reach to smash Bob's wall in one hit

# ==================================================================================================
# MACHINES  (doc 10 §2-§6; doc 11 §4.5; doc 05 §6.1, §6.5) — the Upgrade Machine (slice 21), the Specialis Machine and
# Rota Fortunae (slice 23). Their menus are non-pausing side panels (MENU_CLOSE_MARGIN, PERKS section).
# ==================================================================================================
UPGRADE_BASE_PRICES = (1500, 2700, 3600)    # U1 / U2 / U3 base price (1 : 1.8 : 2.4)
UPGRADE_PRICE_ROUND = 25                    # prices are base x (1 + adjustment), rounded to this
UPGRADE_PRICE_ADJUST = {                    # per weapon (doc 11 §4.5): how good its upgrades are
    "pistol": -0.20, "knife": -0.20, "rainbow": -0.10, "saber": -0.10, "rifle": -0.05, "shotgun": -0.05,
    "sniper": 0.0, "pulse_cannon": 0.0, "laser": 0.0, "boomerang": 0.0, "ray_gun": 0.05, "slime_gun": 0.05,
    "hammer": 0.05, "tech_charge": 0.10,
}
UPGRADE_DAMAGE_MULTS = (1.34, 1.67, 2.00)   # damage step per upgrade (rounded up), = the Easy HP tiers (doc 04 §4)
# Specialis Machine (doc 10 §3, Ballroom): Ammo refill and Dragon's Wrath
AMMO_REFILL_PRICE = 1000                    # every gun full + the saber battery (like a Max Ammo drop)
DRAGONS_WRATH_PRICE = 4000                  # very expensive
DRAGONS_WRATH_RADIUS = 12.0                 # tiles: a creature dies if any part of its hitbox is inside
DRAGONS_WRATH_PER_ROUND = 1                 # uses per round (a new round frees it)
# Rota Fortunae (doc 10 §4, Alchemy Lab): fair odds, chance x payout = 1 (load check)
GAMBLE_WHEELS = {"even": {"red": 6, "black": 6}, "lopsided": {"red": 4, "black": 8}}     # segments per color
GAMBLE_PAYOUTS = {"even": {"red": 2.0, "black": 2.0}, "lopsided": {"red": 3.0, "black": 1.5}}   # a win = bet x this
GAMBLE_MIN_BET = 10                         # smallest bet
GAMBLE_BET_STEP = 10                        # bets go up / down by this (so x1.5 always gives whole coins)
GAMBLE_MAX_BET = 3000                       # the only limit: biggest bet per spin
GAMBLE_START_BET = 100                      # the panel's bet the first time it opens (kept between openings)
GAMBLE_SPIN_TIME = 3.0                      # s the wheel spins (game clock: you move and fight meanwhile)
GAMBLE_HINT_AFTER_ROUND = 8                 # the round whose end shows the gambling rumor (every match)
GAMBLE_HINT_TIME = 8.0                      # s the round-8 rumor stays (message font; it isn't dismissed like round 1's)

# ==================================================================================================
# BARRICADES  (doc 00 §4, doc 02 §4 + §10, doc 03 §5)
# ==================================================================================================
BARRICADE_PLANKS_PER_TILE = 2   # planks per tile of width (2-wide = 4 planks, 4-wide = 8)
BARRICADE_REPAIR_WINDUP = 1.5   # s of holding E before repairing starts
BARRICADE_REPAIR_INTERVAL = 0.8 # s per repaired plank (the first one lands at windup + interval)
BARRICADE_REPAIR_COINS = 15     # coins per repaired plank (doc 11)
CLOSET_SLOTS_PER_TILE = 1       # closet space: 1 slot per tile of width; a creature takes barricade_tiles slots
BARRICADE_BREAK_REACH = 0.25    # tiles: a creature inside hits planks when its edge is this close to the plank row
BARRICADE_BREAK_ALIGN = 0.35    # tiles: ... and its center this close (along the row) to its opening's center
BARRICADE_STAND_GAP = 0.05      # tiles between a breaking creature's edge and the plank row
BARRICADE_EXIT_STEP = 0.6       # tiles past its own radius a creature walks out onto the room floor
BARRICADE_EXIT_SLACK = 0.001    # tiles: fully out = its whole circle past the plank row (minus this)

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

# Round flow (doc 04 §1, §2, §11)
ROUND_START_DELAY = 3.0         # s of grace before Round 1's first wave
ROUND_BREAK_TIME = 10.0         # s between rounds (also before `round <n>` once a round has run)
WAVE_EARLY_THRESHOLD = 1        # next wave starts early when alive <= this (and nothing left to spawn)
WAVE_EARLY_DELAY = 1.5          # s pause before that early start
MAX_ALIVE = 26                  # normal creatures alive at once, closets included (a round's max_alive overrides)
STANDIN_BOSS_WAVE_INTERVAL = 20.0   # s between waves of a boss round whose boss isn't built yet (plan §2.6)
ROUND_BOSSES = ("spider_queen", "bloblous_blob")   # boss keys a round may name (doc 04 §9)
ROUND_TIERS = (1, 2, 3, 4)      # rows of SCALING_TIERS

# Spawning (doc 04 §3)
SPAWN_PATH_RADIUS = 60          # walking tiles (flow-field distance) for a barricade to be eligible
SPAWN_FALLBACK_COUNT = 3        # closest reachable barricades used if none is eligible
SPAWN_CORE_COUNT = 3            # closest barricades that always spawn
SPAWN_MAX_BARRICADES = 6        # barricades used per wave at most
SPAWN_CLOSE_BONUS = 0.5         # closest barricade is up to 1.5x as likely for the extra slots
SPAWN_FIELD_ROOT_SLACK = 3      # tiles: a wave start / release waits for a finished field of the current map
                                # whose root is this close to the player's tile (a sprint across a big map
                                # changes tile faster than a full field builds)
BAT_PACK_SIZE = 10              # bats per pack (doc 04 §3.3; packs arrive with the Bats, slice 14)
BAT_PACK_GAP = 0.15             # s between bats of a pack at their barricade
SHIELD_NEVER = ("bat", "zigzag_bat", "bomb_skeleton", "volatile_bomber", "hound", "baby_zombie")   # doc 04 §6
MAX_AMMO_NEVER = ("bat", "zigzag_bat", "bomb_skeleton", "volatile_bomber")    # doc 04 §7 (+ dropped Babies, bosses)

# Max Ammo (doc 04 §7, doc 01 §7): one carrier per max_ammo round drops it where it dies
MAX_AMMO_DURATION = 30.0        # s on the ground (the timer runs through the break)
MAX_AMMO_BLINK_TIME = 5.0       # s: blinks over the end of its life
MAX_AMMO_PICKUP_RADIUS = 1.0    # tiles: walking with your center this close picks it up (fills every gun)
MAX_AMMO_DROP_SEARCH = 8        # tiles: a drop on a tile you can't walk on moves to the nearest floor this close

# Hidden scaling (doc 04 §4): HP = round(base x hp), damage = base x dmg. Steps at rounds 6, 11 and 16.
SCALING_TIERS = {
    1: {"easy": {"hp": 1.00, "dmg": 1.00}, "hard": {"hp": 1.20, "dmg": 1.25}},  # R1-5
    2: {"easy": {"hp": 1.34, "dmg": 1.15}, "hard": {"hp": 1.60, "dmg": 1.40}},  # R6-10
    3: {"easy": {"hp": 1.67, "dmg": 1.30}, "hard": {"hp": 2.00, "dmg": 1.60}},  # R11-15
    4: {"easy": {"hp": 2.00, "dmg": 1.50}, "hard": {"hp": 2.50, "dmg": 1.80}},  # R16-20
}

# Round report (dev/validate.py): kill coins per round from doc 11 §2 (easy, hard), checked against the
# rounds file. Carriers drop CARRIER_BABIES Baby Zombie each (counted, as in doc 11). Boss HP arrives with
# the bosses (slices 22, 41): until then rounds 10 and 20 show the boss share as missing, not as an error.
CARRIER_BABIES = 1
EXPECTED_KILL_COINS = {
    1: (450, 720), 2: (600, 900), 3: (698, 1056), 4: (585, 927), 5: (990, 1464),
    6: (1446, 2224), 7: (1279, 2084), 8: (1268, 2000), 9: (1890, 2948), 10: (4766, 6732),
    11: (2904, 4350), 12: (2850, 4110), 13: (2676, 3960), 14: (4138, 5900), 15: (4840, 6960),
    16: (4580, 7525), 17: (4785, 7378), 18: (7575, 11526), 19: (7600, 11371), 20: (10835, 14354),
}
EXPECTED_KILL_COINS_SLACK = 1.0     # coins: doc 11 rounds its numbers

# ==================================================================================================
# BOSSES  (doc 04 §9, §9.1; doc 02 §3 gates; doc 03 §4; doc 11 §1) — slice 22: the Round 10 Spider Queen
# ==================================================================================================
# Only BUILT bosses are listed: a round naming a boss that isn't here plays its stand-in (plan §2.6).
# The arena is the room every Ballroom gate shares (from the map). Boss stats are fixed per difficulty (no
# SCALING_TIERS); the brood uses the round's hidden scaling like any creature. Distances in tiles.
BOSS_LOCKIN_DEPTH = 3.0         # the player's center this far past every gate, inside the arena: both gates slam
BOSS_PHASE_INVULN = 2.0         # s invulnerable while a phase's summon runs (the entrance drop is phase 1's)
BOSS_FIELD_CLEARANCE = 2        # big-body field: tiles whose Chebyshev distance to a blocked tile is >= this (3x3)
BOSS_FIELD_ROOT_SEARCH = 6      # tiles around the player searched for the nearest clearance-valid root tile
BOSS_DROP_DISTANCE = 10.0       # the entrance spot: this far from the player toward the arena's middle
BOSS_DEATH_TIME = 1.6           # s: legs curl in, the sac deflates, she fades (then she is removed)
BOSS_SEPARATION_SCALE = 0.15    # her share of the soft push apart from smaller creatures (she barely moves)
BOSS_GATE_RETRY_LOG = 2.0       # s between "can't close the gate: something stands in it" log lines
QUEEN_LOOKAHEAD = 1.5           # tiles past her edge she checks for walls before backing off / strafing
BOSS_ENTER_DEPTH = 6.0          # `boss enter` (test tool): tiles past the open gate it puts you
SPIDER_KEYS = ("spider", "web_spider", "translucent_spider")
NO_SPIDERS_AFTER = 10           # doc 04 §9.1: the brood dies with its queen; rounds after this never name a spider
BOSSES = {
    "spider_queen": {
        "hp": {"easy": 4000, "hard": 5000},
        "damage_mult": {"easy": 1.0, "hard": 1.2},     # web shot / bite x this (doc 04 §9.1: Hard x1.2)
        "speed": 1.2,                   # x PLAYER_SPEED (like the Web Spider: faster than walking, slower than sprint)
        "hitbox": 2.5,                  # collision DIAMETER (art ~5 tiles with legs); fits the 3x3 field boxes
        "kb_resist": 0.9,               # high knockback resistance (bosses are still pushed, doc 01 §6)
        "coin_mult": 1.0,               # doc 11 §1: 4,000 HP x 0.5 = 2,000 coins on Easy
        "armor_pierce": 0.0,            # plan §9 #6: bosses have no armor pierce
        "phases": (1.0, 0.75, 0.5, 0.25),   # HP lines (fraction of max HP) where phases 1-4 start
        "max_ammo_phase": 3,            # this phase's start drops one Max Ammo at her position
        "web": {"damage": 3.0, "range": 10.0, "cooldown": 1.5, "windup": 0.45, "speed": 13.0, "max_dist": 13.0,
                "slow": 0.30, "slow_time": 2.0},
        "bite": {"damage": 6.0, "range": 1.3, "windup": 0.25, "cooldown": 0.9},
        "keep": (6.0, 9.0),             # ranged mode: edge-to-edge distance she keeps from the player
        "hug": 2.5,                     # closer than this (edge to edge) she bites even in ranged mode
        "ranged_brood": 3,              # ranged mode while at least this many of her brood are alive
        "strafe_flip": 2.2,             # s between strafe direction changes (also when a wall stops her)
        "brood": {"ring": (3.0, 8.0), "ring_max": 12.0, "min_player": 5.0, "spacing": 2.0,
                  "egg_time": 1.0, "egg_stagger": 0.08},
        "land_at": 1.1,                 # s into the entrance drop she lands (small shake)
    },
}

# ==================================================================================================
# AUDIO  (doc 00 §16, doc 12 D4, plan Slice 10 + Slice 24 music setup)
# ==================================================================================================
AUDIO_MUSIC_ENABLED = True              # background music (slice 24; `music off` in --test)
AUDIO_MASTER_VOLUME = 0.80              # 0..1 master volume: the DEFAULT of the setting (save.json wins)
AUDIO_SFX_VOLUME = 0.85                 # 0..1 sound effects volume: the setting's default
AUDIO_MUSIC_VOLUME = 0.60               # 0..1 music volume: the setting's default
AUDIO_MIXER_FREQ = 44100                # Hz (44100 keeps MP3 music crisp; WAV SFX resample cleanly)
AUDIO_MIXER_BUFFER = 1024               # samples (smooth MP3 streaming without crackles)
AUDIO_MUSIC_GAP = 8.0                   # s quiet breather between match tracks (Minecraft-style)
AUDIO_MUSIC_FADE_IN_MS = 1200           # ms soft fade-in when starting a track
AUDIO_MUSIC_FADE_OUT_MS = 800           # ms soft fade-out when switching scenes / stopping
AUDIO_CHANNELS = 32                     # concurrent mixer channels
AUDIO_COOLDOWN = 0.03                   # s minimum gap between identical sound keys (prevents crowd clipping)
AUDIO_KEY_COOLDOWNS = {
    "hit_creature": 0.04,
    "coin_gain": 0.08,
    "zombie_windup": 0.18,
    "zombie_attack": 0.12,
    "ui_hover": 0.04,
}
AUDIO_KEY_VOLUMES = {                   # per-key relative gain (0..1)
    "coin_gain": 0.35,
    "ui_hover": 0.35,
    "ui_click": 0.55,
    "hit_creature": 0.55,
    "pistol_shot": 0.70,
    "heartbeat": 0.75,
    "round_start": 0.90,
    "wave_start": 0.50,
}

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
DEV_TIMER_ECHO_MAX = 3          # `after` lines with more results show one summary line on screen (the log has all)
DEV_TOUR_EVERY = 1.5            # `tour`: game seconds per room
DEV_DEFAULT_SEED = 1042         # match seed in test mode when no --seed / scenario seed is given
DEV_LOG_FILES_KEEP = 40         # older dev/logs/*.log files are deleted
DEV_CONSOLE_HISTORY_MAX = 300   # command lines kept in dev/console_history.txt
DEV_CONSOLE_LINES_MAX = 600     # console scrollback lines
DEV_CONSOLE_FREEZE = True       # the console pauses the game while open (`console_freeze off`)
DEV_PANELS_DEFAULT = ("player",)    # panels shown at start (F4 hides / shows them all)
DEV_ROUND_PANEL_ENTRIES = 9     # planned creatures listed in the `round` panel (round 1 Easy has 9)
DEV_LOG_TAIL_QUIET = ("weapon", "coins", "creature", "plan", "projectile")   # kinds the on-screen log tail skips (shots, ledger) unless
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
    # Settings (doc 12 D4, slice 24): changed in the Settings page, applied at once and saved. An older save.json
    # simply gains the keys it doesn't have yet (their defaults).
    "volume_master": AUDIO_MASTER_VOLUME,
    "volume_music": AUDIO_MUSIC_VOLUME,
    "volume_sfx": AUDIO_SFX_VOLUME,
    "fullscreen": False,        # False = a window
    "hints": True,              # first-time hints (doc 12 C6)
    "shake": True,              # screen shake (doc 12 D6)
    "fps": False,               # FPS counter
}
# The Settings page, top to bottom (each a SAVE_DEFAULTS key: a 0..1 number = a volume slider, True/False = a toggle).
SETTINGS = ("volume_master", "volume_music", "volume_sfx", "fullscreen", "hints", "shake", "fps")


# ==================================================================================================
# Reload rules (F5, doc 13 §9)
# ==================================================================================================
# F5 keeps the OLD value of these until the game is restarted (window and map geometry).
RESTART_ONLY = ("SCREEN_W", "SCREEN_H", "WINDOW_SCALING", "WINDOW_SCALE_FILTER", "TILE_PX", "CHUNK_TILES",
                "AUDIO_MIXER_FREQ", "AUDIO_MIXER_BUFFER")
# F5 takes these, but they are baked into the map chunks: they show after `reload map` (slice 1) or a restart.
NEEDS_MAP_RELOAD = ("MAP_NAME", "COLOR_BACKGROUND", "COLOR_FLOOR", "COLOR_WALL", "COLOR_OUTLINE",
                    "COLOR_CLOSET", "FLOOR_CHECKER", "OBSTACLE_TALL_DARKEN", "OBSTACLE_LOW_LIGHTEN",
                    "OBSTACLE_OUTLINE_PX", "ROOM_TINTS", "ROOM_TINT_STRENGTH", "ROOM_TINT_STRENGTH_OVERRIDE",
                    "COLOR_PROP_TALL", "COLOR_PROP_LOW", "COLOR_PROP_OUTLINE_TALL", "COLOR_PROP_OUTLINE_LOW",
                    "COLOR_PROP_SHADOW", "PROP_OUTLINE_TALL_PX", "PROP_OUTLINE_LOW_PX", "PROP_SHADOW_TALL_OFFSET",
                    "PROP_SHADOW_LOW_OFFSET", "PROP_SHADOW_TALL_ALPHA", "PROP_SHADOW_LOW_ALPHA", "PROP_SHADOW_SOFTEN",
                    "PROP_TALL_SHADE", "PROP_LOW_LIGHTEN", "PROP_ART_INSET_PX", "PROP_ART_TURN_FILL",
                    "FLOOR_MATERIALS", "FLOOR_DEFAULT_MATERIAL", "FLOOR_TEXTURES", "FLOOR_TEXTURE_TILES",
                    "FLOOR_BOARD_TILES", "FLOOR_TILE_TILES", "FLOOR_PARQUET_INLAY_TILES", "FLOOR_DETAIL_PER_TILE",
                    "FLOOR_CARPET_BORDER", "FLOOR_RUG_OUTLINE_PX", "COLOR_CIRCUIT_GROOVE", "CIRCUIT_GROOVE_PX",
                    "CIRCUIT_NODE_PX", "CIRCUIT_STUB_EVERY", "CIRCUIT_STUB_LENGTH",
                    "COLOR_LIGHT_FIXTURE_FALLBACK", "BARRICADE_PLANKS_PER_TILE")   # planks are counted into the map state when it loads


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

    def is_finite(v):
        return is_num(v) and v == v and (v - v) == 0

    def is_rgb(v):
        return isinstance(v, tuple) and len(v) == 3 and all(is_int(c) and 0 <= c <= 255 for c in v)

    # Every COLOR_* value is an RGB tuple (a bad color would crash the next frame).
    for name in sorted(k for k in g if k.startswith("COLOR_")):
        need(is_rgb(g[name]), f"{name} must be an (r, g, b) tuple of whole numbers 0-255")
    need(is_rgb(SHAPE_FALLBACK_COLOR), "SHAPE_FALLBACK_COLOR must be an (r, g, b) tuple")
    # Whole numbers > 0 (pixel sizes, counts).
    for name in ("SCREEN_W", "SCREEN_H", "WINDOW_MIN_W", "WINDOW_MIN_H", "TILE_PX", "CHUNK_TILES",
                 "FONT_SIZE_TITLE", "FONT_SIZE_MESSAGE", "FONT_SIZE_UI", "FONT_SIZE_DEV", "TEXT_CACHE_MAX",
                 "DEV_LOG_TAIL", "DEV_BUG_LOG_LINES", "DEV_RELOAD_SHOW_NAMES", "DEV_ROUND_PANEL_ENTRIES",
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
    for name in ("PROP_OUTLINE_TALL_PX", "PROP_OUTLINE_LOW_PX", "PROP_ART_INSET_PX"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    need(is_int(PROP_SHADOW_SOFTEN) and PROP_SHADOW_SOFTEN >= 1, "PROP_SHADOW_SOFTEN must be a whole number >= 1")
    for name in ("PROP_SHADOW_TALL_OFFSET", "PROP_SHADOW_LOW_OFFSET"):
        need(is_num(g.get(name)) and 0 <= g[name] <= 2, f"{name} must be 0..2 tiles")
    for name in ("PROP_SHADOW_TALL_ALPHA", "PROP_SHADOW_LOW_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    for name in ("PROP_TALL_SHADE", "PROP_LOW_LIGHTEN", "PROP_ART_TURN_FILL"):
        need(is_num(g.get(name)) and 0 <= g[name] <= 1, f"{name} must be 0..1")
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
    for name in ("DEV_SMOKE_TIMESCALE", "DEV_AUTOMATION_STEP", "DEV_TOUR_EVERY"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(DEV_SMOKE_TIMESCALE) and DEV_TIMESCALE_MIN <= DEV_SMOKE_TIMESCALE <= DEV_TIMESCALE_MAX,
         "DEV_SMOKE_TIMESCALE must be inside the timescale limits")
    need(is_num(DEV_AUTOMATION_STEP) and DEV_AUTOMATION_STEP <= DT_CAP, "DEV_AUTOMATION_STEP must be <= DT_CAP")
    need(is_num(DEV_TICK_BUDGET_MULT) and DEV_TICK_BUDGET_MULT >= 1, "DEV_TICK_BUDGET_MULT must be >= 1")
    for name in ("DEV_TICK_BUDGET_EXTRA", "DEV_BUG_HASH_CHARS", "OVERLAY_FONT_SIZE", "OVERLAY_LINE_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("OVERLAY_TILE_ALPHA", "OVERLAY_LABEL_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    tile_kinds = ("wall", "tall", "low", "door_closed", "door_open", "plank", "closet", "bob_wall")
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
    # Settings (slice 24)
    need(isinstance(SETTINGS, tuple) and len(SETTINGS) == len(set(SETTINGS)) and len(SETTINGS) > 0
         and isinstance(SAVE_DEFAULTS, dict) and all(k in SAVE_DEFAULTS for k in SETTINGS),
         "SETTINGS must be a tuple of different SAVE_DEFAULTS keys")
    for key in (SETTINGS if isinstance(SETTINGS, tuple) and isinstance(SAVE_DEFAULTS, dict) else ()):
        value = SAVE_DEFAULTS.get(key)
        need(isinstance(value, bool) or (isinstance(value, float) and 0 <= value <= 1),
             f"SAVE_DEFAULTS[{key!r}] (a setting) must be True/False or a volume 0.0..1.0")
    need(is_num(SETTING_VOLUME_STEP) and 0 < SETTING_VOLUME_STEP <= 0.5, "SETTING_VOLUME_STEP must be in (0, 0.5]")
    for name in ("MAIN_MENU_PANEL_Y", "MAIN_MENU_TITLE_GAP", "SETTINGS_PANEL_WIDTH", "SETTINGS_ROW_H",
                 "SETTINGS_ROW_GAP", "SETTINGS_VALUE_W", "SETTINGS_SLIDER_W", "SETTINGS_SLIDER_H", "SETTINGS_KNOB_R",
                 "SETTINGS_TOGGLE_W", "FONT_SIZE_SETTINGS", "CONTROLS_PANEL_WIDTH", "CONTROLS_ROW_H",
                 "CONTROLS_KEY_COL", "FONT_SIZE_CONTROLS", "FPS_COUNTER_FONT_SIZE", "FPS_COUNTER_GAP"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("PRESENT_MENU_ROWS", "PRESENT_MENU_COL_GAP", "PRESENT_ARROW_GAP", "PRESENT_ARROW_TOP"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(isinstance(PRESENT_ARROW_SIZE, tuple) and len(PRESENT_ARROW_SIZE) == 2
         and all(is_int(v) and v > 0 for v in PRESENT_ARROW_SIZE), "PRESENT_ARROW_SIZE must be (w, h) in px")
    need(is_int(PRESENT_ARROW_ALPHA) and 0 <= PRESENT_ARROW_ALPHA <= 255, "PRESENT_ARROW_ALPHA must be 0-255")
    need(is_num(PRESENT_ARROW_GLYPH) and 0 < PRESENT_ARROW_GLYPH < 0.5, "PRESENT_ARROW_GLYPH must be in (0, 0.5)")
    need(is_num(PRESENT_WAVE_EVERY) and PRESENT_WAVE_EVERY > 0, "PRESENT_WAVE_EVERY must be > 0 s")
    need(is_int(PRESENT_WAVE_CAP) and 1 <= PRESENT_WAVE_CAP <= CREATURE_MAX,
         "PRESENT_WAVE_CAP must be 1..CREATURE_MAX")
    need(is_int(MENU_BG_SEED), "MENU_BG_SEED must be a whole number")
    need(is_int(MENU_BG_DARKEN) and 0 <= MENU_BG_DARKEN <= 255, "MENU_BG_DARKEN must be a whole number 0-255")
    need(is_num(MENU_BG_FADE_IN) and MENU_BG_FADE_IN >= 0, "MENU_BG_FADE_IN must be a number >= 0")
    need(is_num(FPS_SMOOTHING) and 0 < FPS_SMOOTHING <= 1, "FPS_SMOOTHING must be in (0, 1]")
    need(isinstance(MENU_DRIFT_TILES, tuple) and len(MENU_DRIFT_TILES) == 2
         and all(is_num(x) and x >= 0 for x in MENU_DRIFT_TILES), "MENU_DRIFT_TILES must be (x, y) numbers >= 0")
    need(isinstance(MENU_DRIFT_PERIOD, tuple) and len(MENU_DRIFT_PERIOD) == 2
         and all(is_num(x) and x > 0 for x in MENU_DRIFT_PERIOD), "MENU_DRIFT_PERIOD must be (x, y) numbers > 0")
    for name in ("COLOR_SLIDER_TRACK", "COLOR_SLIDER_FILL", "COLOR_SLIDER_KNOB", "COLOR_SETTING_ON",
                 "COLOR_SETTING_OFF", "COLOR_FPS_TEXT"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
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
                 "DUMMY_HP", "DUMMY_HITBOX_RADIUS", "DUMMY_SPAWN_DISTANCE", "AIM_ANGLE_POINT", "COINS_PER_HP", "LANE_STREAK_SLACK",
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
    need(isinstance(RAINBOW_GLOWS, tuple) and RAINBOW_GLOWS and all(is_rgb(c) for c in RAINBOW_GLOWS),
         "RAINBOW_GLOWS must be a tuple of (r, g, b) colors")
    need(isinstance(TRACER_STYLE, dict) and all(
        isinstance(v, tuple) and len(v) == 5 and is_num(v[0]) and v[0] > 0 and is_int(v[1]) and v[1] > 0
        and is_int(v[2]) and v[2] > 0 and (v[3] is None or (is_num(v[3]) and v[3] > 0)) and isinstance(v[4], bool)
        for v in TRACER_STYLE.values()), "TRACER_STYLE values must be (s > 0, core px, glow px, length or None, moves)")
    need(is_num(RAY_BEAM_TIME) and RAY_BEAM_TIME > 0, "RAY_BEAM_TIME must be a number > 0")
    for name in ("COLOR_SABER_ARC", "COLOR_SABER_CORE", "COLOR_HEAT_COOL", "COLOR_HEAT_WARM", "COLOR_HEAT_HOT",
                 "COLOR_HEAT_EMPTY", "COLOR_HEAT_OVERHEAT", "COLOR_SABER_LOW"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    need(isinstance(HUD_HEAT_SEGMENT, tuple) and len(HUD_HEAT_SEGMENT) == 2
         and all(is_int(v) and v > 0 for v in HUD_HEAT_SEGMENT), "HUD_HEAT_SEGMENT must be (w, h) in px")
    need(is_num(HUD_OVERHEAT_BLINK) and HUD_OVERHEAT_BLINK > 0, "HUD_OVERHEAT_BLINK must be a number > 0")
    for key, v in WEAPON_SUPPORT_HAND.items():
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) for c in v),
             f"WEAPON_SUPPORT_HAND[{key!r}] must be (forward, side) in tiles")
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
    # Doors, armor prices, room visibility, door / gate / stand looks (slice 8)
    for t in range(4):
        v = g.get(f"DOOR_PRICE_TIER_{t}")
        need(is_int(v) and v >= 0, f"DOOR_PRICE_TIER_{t} must be a whole number >= 0")
    for name in ("ARMOR_PRICE_PER_POINT", "ARMOR_STRONG_TAX"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    for name in ("ROOM_LIGHT_VISIBLE", "ROOM_LIGHT_TEASE", "ROOM_LIGHT_DARK", "ROOM_LIGHT_CREATURE_MIN"):
        need(is_num(g.get(name)) and 0 <= g[name] <= 1, f"{name} must be 0..1")
    need(is_num(ROOM_LIGHT_DARK) and is_num(ROOM_LIGHT_TEASE) and is_num(ROOM_LIGHT_VISIBLE)
         and ROOM_LIGHT_DARK <= ROOM_LIGHT_TEASE <= ROOM_LIGHT_VISIBLE,
         "room lights must go ROOM_LIGHT_DARK <= ROOM_LIGHT_TEASE <= ROOM_LIGHT_VISIBLE")
    need(is_num(ROOM_LIGHT_CREATURE_MIN) and is_num(ROOM_LIGHT_TEASE) and ROOM_LIGHT_CREATURE_MIN > ROOM_LIGHT_TEASE,
         "ROOM_LIGHT_CREATURE_MIN must be above ROOM_LIGHT_TEASE (no creatures in tease or dark rooms)")
    for name in ("ROOM_FADE_TIME", "DOOR_OPEN_TIME", "DOOR_THICKNESS", "GATE_OPEN_TIME", "GATE_THICKNESS",
                 "ARMOR_STAND_SIZE", "ARMOR_PIECE_SIZE", "INTERACT_GLOW_PULSE"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(DOOR_OPEN_ANGLE) and 0 < DOOR_OPEN_ANGLE <= 180, "DOOR_OPEN_ANGLE must be 1-180 degrees")
    for name in ("LIGHT_CACHE_TILES", "INTERACT_GLOW_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_rgb(COLOR_INTERACT_GLOW), "COLOR_INTERACT_GLOW must be an (r, g, b) tuple")
    need(isinstance(INTERACT_GLOW_ALPHA, tuple) and len(INTERACT_GLOW_ALPHA) == 2
         and all(is_int(a) and 0 <= a <= 255 for a in INTERACT_GLOW_ALPHA), "INTERACT_GLOW_ALPHA must be (low, high) 0-255")
    need(isinstance(OVERLAY_LIGHT_COLORS, dict)
         and set(OVERLAY_LIGHT_COLORS) == {"chandelier", "lamp", "candle", "circuit", "ambient"}
         and all(is_rgb(c) for c in OVERLAY_LIGHT_COLORS.values()),
         "OVERLAY_LIGHT_COLORS needs an (r, g, b) for chandelier, lamp, candle, circuit, ambient")
    need(isinstance(OVERLAY_ROOM_COLORS, dict)
         and set(OVERLAY_ROOM_COLORS) == {"here", "visible", "tease", "dark", "seen", "unseen"}
         and all(is_rgb(c) for c in OVERLAY_ROOM_COLORS.values()),
         "OVERLAY_ROOM_COLORS needs an (r, g, b) for here, visible, tease, dark, seen, unseen")
    # Floors & lighting (slice 12)
    patterns = ("boards", "parquet", "carpet", "tiles", "diamonds", "grass", "gravel", "hide", "slabs")
    for mat, tex in FLOOR_TEXTURES.items():
        ok = (isinstance(tex, dict) and tex.get("pattern") in patterns
              and all(is_rgb(tex.get(k)) for k in ("color", "accent", "line")) and is_int(tex.get("vary"))
              and tex["vary"] >= 0)
        need(ok, f"FLOOR_TEXTURES[{mat!r}] needs pattern ({'/'.join(patterns)}), color, accent, line (r, g, b) "
                 "and vary (whole number >= 0)")
    need(FLOOR_DEFAULT_MATERIAL in FLOOR_TEXTURES, "FLOOR_DEFAULT_MATERIAL must be a FLOOR_TEXTURES key")
    zone_names = ("base", "carpet", "runner", "around", "rugs", "circuits")
    for room, spec in FLOOR_MATERIALS.items():
        where = f"FLOOR_MATERIALS[{room!r}]"
        if not isinstance(spec, dict):
            need(False, f"{where} must be a dict")
            continue
        need(room in ROOM_TINTS, f"{where}: unknown room (not in ROOM_TINTS)")
        need(set(spec) <= set(zone_names), f"{where}: keys must be among {', '.join(zone_names)}")
        need(spec.get("base") in FLOOR_TEXTURES, f"{where}: base must be a FLOOR_TEXTURES key")
        for z in spec.get("carpet", []):
            need(isinstance(z, tuple) and len(z) == 2 and z[0] in FLOOR_TEXTURES and is_int(z[1]) and z[1] >= 0,
                 f"{where} carpet: (material, inset >= 0)")
        for z in spec.get("runner", []):
            need(isinstance(z, tuple) and len(z) == 4 and z[0] in FLOOR_TEXTURES and z[1] in ("x", "y")
                 and is_int(z[2]) and z[2] > 0 and is_int(z[3]), f"{where} runner: (material, 'x'|'y', width > 0, offset)")
        for z in spec.get("around", []):
            need(isinstance(z, tuple) and len(z) == 3 and z[0] in FLOOR_TEXTURES and isinstance(z[1], list)
                 and is_int(z[2]) and z[2] > 0, f"{where} around: (material, [prop kinds], reach > 0)")
        for z in spec.get("rugs", []):
            need(isinstance(z, tuple) and len(z) == 2 and z[0] in FLOOR_TEXTURES and isinstance(z[1], list)
                 and all(isinstance(r, tuple) and len(r) == 4 and all(is_num(v) for v in r) and 0 <= r[0] <= 1
                         and 0 <= r[1] <= 1 and r[2] > 0 and r[3] > 0 for r in z[1]),
                 f"{where} rugs: (material, [(fx 0-1, fy 0-1, w > 0, h > 0), ...])")
        need(isinstance(spec.get("circuits", []), list), f"{where} circuits: a list of prop kinds")
    for name in ("FLOOR_TEXTURE_TILES", "FLOOR_TILE_TILES", "FLOOR_PARQUET_INLAY_TILES", "FLOOR_DETAIL_PER_TILE",
                 "CIRCUIT_GROOVE_PX", "CIRCUIT_NODE_PX", "CIRCUIT_STUB_EVERY", "CIRCUIT_STUB_LENGTH", "LIGHT_POOL_LEVELS",
                 "CIRCUIT_GLOW_PX", "DUST_SIZE_PX", "FIREFLY_COUNT", "FIREFLY_GLOW_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(FLOOR_TEXTURE_TILES % FLOOR_TILE_TILES == 0 and FLOOR_TEXTURE_TILES % FLOOR_PARQUET_INLAY_TILES == 0,
         "FLOOR_TEXTURE_TILES must be a multiple of FLOOR_TILE_TILES and FLOOR_PARQUET_INLAY_TILES (seamless)")
    need(isinstance(FLOOR_BOARD_TILES, tuple) and len(FLOOR_BOARD_TILES) == 2 and is_int(FLOOR_BOARD_TILES[0])
         and FLOOR_BOARD_TILES[0] > 0 and FLOOR_TEXTURE_TILES % FLOOR_BOARD_TILES[0] == 0
         and is_num(FLOOR_BOARD_TILES[1]) and 0 < FLOOR_BOARD_TILES[1] <= 1,
         "FLOOR_BOARD_TILES must be (length dividing FLOOR_TEXTURE_TILES, width 0-1 tiles)")
    need(isinstance(FLOOR_CARPET_BORDER, tuple) and len(FLOOR_CARPET_BORDER) == 2
         and all(is_int(v) and v >= 0 for v in FLOOR_CARPET_BORDER), "FLOOR_CARPET_BORDER must be (px in, px wide)")
    need(is_int(FLOOR_RUG_OUTLINE_PX) and FLOOR_RUG_OUTLINE_PX >= 0, "FLOOR_RUG_OUTLINE_PX must be a whole number >= 0")

    def is_mult(v):
        return isinstance(v, tuple) and len(v) == 3 and all(is_num(c) and 0 <= c <= 1 for c in v)

    for name in ("LIGHT_AMBIENT_OFF", "LIGHT_AMBIENT_ON", "LIGHT_AMBIENT_MOON", "LIGHT_POOL_COLOR"):
        need(is_mult(g.get(name)), f"{name} must be (r, g, b) multipliers 0-1")
    need(isinstance(LIGHT_OUTDOOR_ROOMS, tuple) and all(r in ROOM_TINTS for r in LIGHT_OUTDOOR_ROOMS),
         "LIGHT_OUTDOOR_ROOMS must be a tuple of room names")
    need(isinstance(FIREFLY_ROOMS, tuple) and all(r in ROOM_TINTS for r in FIREFLY_ROOMS),
         "FIREFLY_ROOMS must be a tuple of room names")
    light_keys = {"pool", "radius", "halo", "halo_radius", "flicker", "off", "size", "dust"}
    need(isinstance(LIGHT_KINDS, dict) and set(LIGHT_KINDS) == {"chandelier", "lamp", "candle"},
         "LIGHT_KINDS needs chandelier, lamp and candle (mortui/mapdata.py LIGHT_KINDS)")
    for kind, row in (LIGHT_KINDS.items() if isinstance(LIGHT_KINDS, dict) else ()):
        ok = (isinstance(row, dict) and set(row) == light_keys and is_num(row["pool"]) and 0 <= row["pool"] <= 1
              and is_num(row["radius"]) and row["radius"] > 0 and is_int(row["halo"]) and 0 <= row["halo"] <= 255
              and is_num(row["halo_radius"]) and row["halo_radius"] > 0 and is_num(row["flicker"])
              and 0 <= row["flicker"] <= 1 and is_num(row["off"]) and 0 <= row["off"] <= 1
              and is_num(row["size"]) and row["size"] > 0 and is_int(row["dust"]) and row["dust"] >= 0)
        need(ok, f"LIGHT_KINDS[{kind!r}] needs pool 0-1, radius > 0, halo 0-255, halo_radius > 0, flicker 0-1, "
                 "off 0-1, size > 0, dust >= 0")
    for name in ("LIGHT_FLICKER_SPEED", "POWER_ON_FLICKER_TIME", "POWER_ON_ROOM_FLICKER", "DUST_SPREAD", "DUST_SPEED",
                 "FIREFLY_WANDER", "FIREFLY_SPEED", "FIREFLY_BLINK"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(POWER_ON_ROOM_FLICKER <= POWER_ON_FLICKER_TIME, "POWER_ON_ROOM_FLICKER must not be longer than POWER_ON_FLICKER_TIME")
    steps = POWER_ON_FLICKER_STEPS
    need(isinstance(steps, tuple) and steps and all(isinstance(st, tuple) and len(st) == 2 and is_num(st[0])
                                                    and 0 <= st[0] < 1 and is_num(st[1]) and 0 <= st[1] <= 1
                                                    for st in steps)
         and steps[0][0] == 0 and all(a[0] < b[0] for a, b in zip(steps, steps[1:])),
         "POWER_ON_FLICKER_STEPS must be ((fraction 0-1 rising from 0, level 0-1), ...)")
    need(is_num(CIRCUIT_GLOW_ALPHA) and 0 <= CIRCUIT_GLOW_ALPHA <= 1, "CIRCUIT_GLOW_ALPHA must be 0..1")
    need(isinstance(CIRCUIT_PULSE, tuple) and len(CIRCUIT_PULSE) == 3 and all(is_num(v) for v in CIRCUIT_PULSE)
         and 0 <= CIRCUIT_PULSE[0] <= CIRCUIT_PULSE[1] <= 1 and CIRCUIT_PULSE[2] >= 0,
         "CIRCUIT_PULSE must be (min, max level 0-1, pulses per second >= 0)")
    need(is_num(VIGNETTE_EDGE) and 0 <= VIGNETTE_EDGE <= 1, "VIGNETTE_EDGE must be 0..1")
    need(is_num(VIGNETTE_START) and 0 <= VIGNETTE_START < 1, "VIGNETTE_START must be 0..1 (below 1)")
    need(isinstance(VIGNETTE_GRID, tuple) and len(VIGNETTE_GRID) == 2 and all(is_int(v) and v >= 2 for v in VIGNETTE_GRID),
         "VIGNETTE_GRID must be (w, h) whole numbers >= 2")
    # Barricades, planks, the interaction prompt (slice 6)
    need(is_int(BARRICADE_PLANKS_PER_TILE) and 1 <= BARRICADE_PLANKS_PER_TILE <= 9,
         "BARRICADE_PLANKS_PER_TILE must be a whole number 1-9")
    need(is_int(CLOSET_SLOTS_PER_TILE) and CLOSET_SLOTS_PER_TILE >= 1, "CLOSET_SLOTS_PER_TILE must be a whole number >= 1")
    for name in ("BARRICADE_REPAIR_WINDUP", "BARRICADE_REPAIR_INTERVAL", "BARRICADE_BREAK_REACH", "BARRICADE_BREAK_ALIGN",
                 "BARRICADE_EXIT_STEP", "BARRICADE_EXIT_SLACK", "PLANK_HIT_ANIM_PERIOD", "PLANK_LENGTH", "PLANK_THICKNESS",
                 "PLANK_FALL_TIME", "PLANK_FLY_TIME", "PLANK_DEBRIS_TIME", "PLANK_DEBRIS_FADE", "WOOD_BITS_TIME",
                 "REFUSAL_TIME", "PLANK_CRACK_FREQ"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("BARRICADE_REPAIR_COINS", "BARRICADE_STAND_GAP", "PLANK_CRACK_SHAKE", "PLANK_STUB_LENGTH",
                 "PLANK_FALL_DISTANCE", "WOOD_BITS_SPEED"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("FONT_SIZE_PROMPT", "PROMPT_PAD_PX", "PLANK_DEBRIS_MAX", "WOOD_BITS_SIZE"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("PROMPT_BOTTOM_PX", "WOOD_BITS"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    need(is_int(PROMPT_BG_ALPHA) and 0 <= PROMPT_BG_ALPHA <= 255, "PROMPT_BG_ALPHA must be a whole number 0-255")
    need(is_num(BARRICADE_STAND_GAP) and BARRICADE_STAND_GAP < BARRICADE_BREAK_REACH,
         "BARRICADE_STAND_GAP must be smaller than BARRICADE_BREAK_REACH (else creatures never reach their planks)")
    need(is_num(PLANK_STUB_LENGTH) and PLANK_STUB_LENGTH < 0.5, "PLANK_STUB_LENGTH must be under 0.5 tiles")
    for name in ("PLANK_TILT", "PLANK_FALLEN_TILTS"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) > 0 and all(is_num(a) for a in v), f"{name} must be a tuple of degrees")
    # Creatures, flow field, dev overlays (slice 5)
    enemy_errors = check_enemies(ENEMIES)
    errors += enemy_errors
    for name in ("MELEE_HIT_LENIENCY", "STANDIN_COOLDOWN", "STANDIN_MAX_REACH", "ATTACK_STRIKE_TIME", "DEATH_FADE_TIME",
                 "CREATURE_ACCEL_TIME", "CREATURE_TURN_RATE", "SPATIAL_CELL", "CREATURE_SPAWN_SPREAD",
                 "WINDUP_GLOW_SCALE", "WINDUP_FLASH_TIME", "INSPECT_PICK_SLACK", "CREATURE_DRAW_MARGIN", "PERF_GRAPH_MAX_MS",
                 "PERF_TARGET_MS", "PERF_LOG_INTERVAL", "OVERLAY_FLOW_DIST_ZOOM"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("SEPARATION_STRENGTH", "SEPARATION_MAX", "FLOW_DIRECT_RADIUS", "DEATH_TOPPLE", "WALK_CLEAR_MARGIN"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("FLOW_NODES_PER_FRAME", "MAP_CHANGES_KEPT", "CREATURE_MAX", "STANDIN_FACING_PX", "STANDIN_FONT_SIZE", "CREATURE_SPAWN_SEARCH", "WINDUP_GLOW_LEVELS",
                 "PROFILE_TOP"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    if not enemy_errors and is_num(PHYSICS_MAX_STEP):
        biggest = max(row["hitbox"] for row in ENEMIES.values())
        need(is_num(SPATIAL_CELL) and SPATIAL_CELL >= biggest,
             f"SPATIAL_CELL must be >= the biggest creature hitbox diameter ({biggest:g})")
        need(PHYSICS_MAX_STEP < min(row["hitbox"] for row in ENEMIES.values()) / 2,
             "PHYSICS_MAX_STEP must be smaller than the smallest creature hitbox radius (or moves could tunnel)")
    need(is_int(OVERLAY_FLOW_ALPHA) and 0 <= OVERLAY_FLOW_ALPHA <= 255, "OVERLAY_FLOW_ALPHA must be 0-255")
    need(isinstance(INSPECT_OFFSET, tuple) and len(INSPECT_OFFSET) == 2 and all(is_int(v) for v in INSPECT_OFFSET),
         "INSPECT_OFFSET must be (x, y) in px")
    need(isinstance(PERF_GRAPH_SIZE, tuple) and len(PERF_GRAPH_SIZE) == 2
         and all(is_int(v) and v > 0 for v in PERF_GRAPH_SIZE), "PERF_GRAPH_SIZE must be (w, h) in px")
    need(isinstance(CREATURE_RIGS, dict), "CREATURE_RIGS must be a dict of creature key -> rig sizes")
    rig_pairs = ("body", "arm", "shoulder", "hands", "windup_pull")
    rig_nums = ("head", "hands_uneven", "head_forward", "stride", "sway", "arm_bob", "arm_bob_phase",
                "strike_reach", "knock_lean")
    rig_optional = {"windup_one_hand", "held", "art", "back"}
    bat_pairs = ("body", "head", "wing", "shoulder")
    bat_nums = ("head_forward", "wing_angle", "flap_rate", "flap_angle", "flap_uneven", "tilt", "windup_rear",
                "strike_lunge", "knock_lean")
    bat_keys = set(bat_pairs + bat_nums) | {"rig", "art", "wing_l"}
    spider_pairs = ("abdomen", "head", "eyes", "leg")
    spider_nums = ("abdomen_back", "head_forward", "eyes_forward", "step_swing", "stride", "windup_rear",
                   "strike_lunge", "knock_lean", "death_curl")
    spider_keys = set(spider_pairs + spider_nums) | {"rig", "art", "hips", "leg_angles", "overlay", "translucent"}
    for key, rig in (CREATURE_RIGS.items() if isinstance(CREATURE_RIGS, dict) else ()):
        if isinstance(ENEMIES, dict):
            need(key in ENEMIES, f"CREATURE_RIGS[{key!r}]: no such creature in ENEMIES")
        if isinstance(rig, dict) and rig.get("rig") == "bat":
            if set(rig) != bat_keys:
                errors.append(f"CREATURE_RIGS[{key!r}] (bat) needs exactly: {', '.join(sorted(bat_keys))}")
                continue
            for f in bat_pairs:
                need(isinstance(rig[f], tuple) and len(rig[f]) == 2 and all(is_num(c) for c in rig[f]),
                     f"CREATURE_RIGS[{key!r}][{f!r}] must be a pair of numbers (tiles)")
            for f in bat_nums:
                need(is_num(rig[f]), f"CREATURE_RIGS[{key!r}][{f!r}] must be a number")
            need(all(c > 0 for c in rig["body"] + rig["head"] + rig["wing"]),
                 f"CREATURE_RIGS[{key!r}]: body, head and wing sizes must be > 0")
            need(rig["wing_l"] is None or isinstance(rig["wing_l"], str),
                 f"CREATURE_RIGS[{key!r}]['wing_l'] must be None or a look key")
            continue
        if isinstance(rig, dict) and rig.get("rig") == "spider":
            if set(rig) != spider_keys:
                errors.append(f"CREATURE_RIGS[{key!r}] (spider) needs exactly: {', '.join(sorted(spider_keys))}")
                continue
            for f in spider_pairs:
                need(isinstance(rig[f], tuple) and len(rig[f]) == 2 and all(is_num(c) and c > 0 for c in rig[f]),
                     f"CREATURE_RIGS[{key!r}][{f!r}] must be (length, width) > 0 in tiles")
            for f in spider_nums:
                need(is_num(rig[f]), f"CREATURE_RIGS[{key!r}][{f!r}] must be a number")
            need(isinstance(rig["hips"], tuple) and len(rig["hips"]) == 4
                 and all(isinstance(h, tuple) and len(h) == 2 and all(is_num(c) for c in h) for h in rig["hips"]),
                 f"CREATURE_RIGS[{key!r}]['hips'] must be 4 (x, y) points (right side, front to back)")
            need(isinstance(rig["leg_angles"], tuple) and len(rig["leg_angles"]) == 4
                 and all(is_num(a) for a in rig["leg_angles"]), f"CREATURE_RIGS[{key!r}]['leg_angles'] must be 4 degrees")
            need(isinstance(rig["art"], str) and rig["art"], f"CREATURE_RIGS[{key!r}]['art'] must be a look prefix")
            need(rig["overlay"] is None or isinstance(rig["overlay"], str),
                 f"CREATURE_RIGS[{key!r}]['overlay'] must be None or a look key")
            need(isinstance(rig["translucent"], bool), f"CREATURE_RIGS[{key!r}]['translucent'] must be True or False")
            need(is_num(rig["stride"]) and rig["stride"] > 0, f"CREATURE_RIGS[{key!r}]: stride must be > 0")
            continue
        if not isinstance(rig, dict) or not (set(rig_pairs + rig_nums) <= set(rig) <= set(rig_pairs + rig_nums)
                                             | rig_optional):
            errors.append(f"CREATURE_RIGS[{key!r}] needs exactly: {', '.join(rig_pairs + rig_nums)} "
                          f"(optional: {', '.join(sorted(rig_optional))})")
            continue
        if "back" in rig:
            b = rig["back"]
            need(isinstance(b, tuple) and len(b) == 3 and isinstance(b[0], str) and isinstance(b[1], tuple)
                 and len(b[1]) == 2 and all(is_num(c) and c > 0 for c in b[1]) and is_num(b[2]),
                 f"CREATURE_RIGS[{key!r}]['back'] must be (look, (length, width), tiles behind the center)")
        if "held" in rig:
            h = rig["held"]
            need(isinstance(h, tuple) and len(h) == 2 and isinstance(h[0], str) and isinstance(h[1], tuple)
                 and len(h[1]) == 2 and all(is_num(c) and c > 0 for c in h[1]),
                 f"CREATURE_RIGS[{key!r}]['held'] must be (look, (length, thickness))")
        for f in rig_pairs:
            need(isinstance(rig[f], tuple) and len(rig[f]) == 2 and all(is_num(c) for c in rig[f]),
                 f"CREATURE_RIGS[{key!r}][{f!r}] must be (x, y) in tiles")
        for f in rig_nums:
            need(is_num(rig[f]), f"CREATURE_RIGS[{key!r}][{f!r}] must be a number")
        need(is_num(rig["head"]) and rig["head"] > 0 and is_num(rig["stride"]) and rig["stride"] > 0,
             f"CREATURE_RIGS[{key!r}]: head and stride must be > 0")
        need(all(is_num(c) and c > 0 for c in rig["body"] + rig["arm"]),
             f"CREATURE_RIGS[{key!r}]: body and arm sizes must be > 0")
    # Spiders, Skeleton & enemy shots, Energy Shield, Max Ammo (slice 13)
    for name in ("WEB_DROP_INTERVAL", "WEB_DURATION", "WEB_RADIUS", "TRANSLUCENT_FLASH_TIME", "SKELETON_PROJ_SPEED",
                 "PROJ_MAX_DISTANCE", "MAX_AMMO_DURATION", "MAX_AMMO_PICKUP_RADIUS", "ENEMY_SHOT_SPIN",
                 "ENEMY_SHOT_GLOW_RADIUS", "HELD_GLOW_RADIUS", "ENEMY_SHOT_FADE_TIME", "SHIELD_BUBBLE_SCALE",
                 "SHIELD_SHIMMER_PERIOD", "SHIELD_POP_TIME", "SHIELD_SHARD_SPEED", "WEB_DRAW_SCALE", "WEB_FADE_TIME",
                 "SLOW_WISP_PERIOD", "MAX_AMMO_BOB_PERIOD", "MAX_AMMO_BLINK_PERIOD", "MAX_AMMO_GLOW_RADIUS"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("WEB_DROP_BEHIND", "WEB_SLOW_LINGER", "MAX_AMMO_BLINK_TIME", "MAX_AMMO_BOB"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("WEB_SLOW_FACTOR", "TRANSLUCENT_ALPHA"):
        need(is_num(g.get(name)) and 0 <= g[name] < 1, f"{name} must be in [0, 1)")
    for name in ("WEB_MAX", "ENEMY_SHOTS_MAX", "MAX_AMMO_DROP_SEARCH", "SHIELD_SHIMMER_LEVELS", "SHIELD_SHARD_COUNT",
                 "SHIELD_RIM_PX", "SLOW_WISP_COUNT", "MINIMAP_PICKUP_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("SHIELD_BUBBLE_ALPHA", "SHIELD_RIM_ALPHA", "WEB_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    need(is_num(MAX_AMMO_BLINK_TIME) and is_num(MAX_AMMO_DURATION) and MAX_AMMO_BLINK_TIME <= MAX_AMMO_DURATION,
         "MAX_AMMO_BLINK_TIME must not be longer than MAX_AMMO_DURATION")
    need(is_num(WEB_FADE_TIME) and is_num(WEB_DURATION) and WEB_FADE_TIME <= WEB_DURATION,
         "WEB_FADE_TIME must not be longer than WEB_DURATION")
    need(isinstance(RANGED_KEYS, tuple) and all(k in ENEMIES for k in RANGED_KEYS),
         "RANGED_KEYS must be a tuple of ENEMIES keys")
    for name in ("PULSE_COLOR", "PULSE_GLOW", "PULSE_CORE", "PULSE_RECALL_COLOR", "COLOR_PULSE_CHARGE",
                 "COLOR_PULSE_CHARGE_MAX", "SLIME_COLOR", "SLIME_DARK", "SLIME_CORE", "SLIME_FLAME",
                 "COLOR_BURN_OUTER", "COLOR_BURN_MID", "COLOR_BURN_CORE", "COLOR_BURN_SMOKE", "HOUND_DRAIN_COLOR"):
        need(is_rgb(g[name]), f"{name} must be an RGB color")
    for name in ("SLIME_FLAME_COUNT", "SLIME_DRAW_RADIUS_PX", "SLIME_DRIPS", "SLIME_BOUNCE_PARTICLES",
                 "SLIME_FIRE_FLAMES", "BURN_SMOKE_COUNT", "BURN_EMBER_COUNT", "PULSE_ARC_SUBDIV", "PULSE_GLOW_PX",
                 "PULSE_LINE_PX", "PULSE_CORE_PX", "PULSE_POINT_PX", "PULSE_CHARGE_STREAKS",
                 "PULSE_CROSSHAIR_WIDTH", "HOUND_DRAIN_PX"):
        need(is_int(g[name]) and g[name] > 0, f"{name} must be a positive integer")
    need(is_int(BURN_GLOW_ALPHA) and 0 <= BURN_GLOW_ALPHA <= 255, "BURN_GLOW_ALPHA must be 0..255")
    need(isinstance(PULSE_CHARGE_ORB_PX, tuple) and len(PULSE_CHARGE_ORB_PX) == 2
         and all(is_int(v) and v > 0 for v in PULSE_CHARGE_ORB_PX) and PULSE_CHARGE_ORB_PX[0] <= PULSE_CHARGE_ORB_PX[1],
         "PULSE_CHARGE_ORB_PX must be (min, max) positive ints")
    need(isinstance(CARRIER_BABY_POSE, (list, tuple)) and all(isinstance(row, (list, tuple)) and len(row) == 2
         and row[0] in ("body", "arm", "arm_l", "arm_r", "head") and isinstance(row[1], (list, tuple)) and len(row[1]) == 2
         and all(is_finite(n) and 0 <= n <= 1 for n in row[1]) for row in CARRIER_BABY_POSE),
         "CARRIER_BABY_POSE needs (part, normalized center) pairs")
    need(is_int(SLIME_MAX_BOUNCES) and SLIME_MAX_BOUNCES >= 0, "SLIME_MAX_BOUNCES must be a nonnegative integer")
    need(isinstance(SLIME_DAMAGE, (tuple, list)) and len(SLIME_DAMAGE) == 4
         and all(isinstance(row, (tuple, list)) and len(row) == 4 and all(is_finite(n) and n > 0 for n in row)
                 and list(row) == sorted(row) for row in SLIME_DAMAGE),
         "SLIME_DAMAGE needs four increasing bounce values per level")
    need(isinstance(SLIME_BURN_DPS, (tuple, list)) and len(SLIME_BURN_DPS) == 4 and SLIME_BURN_DPS[0] == 0
         and all(is_finite(n) and n > 0 for n in SLIME_BURN_DPS[1:]),
         "SLIME_BURN_DPS needs a direct hit and three bank strengths")
    need(is_int(PULSE_POINTS) and PULSE_POINTS >= 3 and PULSE_POINTS % 2 == 1,
         "PULSE_POINTS must be odd and at least three")
    need(isinstance(PULSE_WIDTH, (tuple, list)) and len(PULSE_WIDTH) == 2
         and all(is_finite(v) for v in PULSE_WIDTH) and 0 < PULSE_WIDTH[0] <= PULSE_WIDTH[1],
         "PULSE_WIDTH must widen from a positive initial width")
    need(is_finite(PULSE_RECALL_DAMAGE) and 0 < PULSE_RECALL_DAMAGE <= 1, "invalid pulse recall damage")
    need(isinstance(PULSE_CHARGE_STAGES, (tuple, list)) and len(PULSE_CHARGE_STAGES) == 2
         and all(isinstance(row, (tuple, list)) and len(row) == 3 and all(is_finite(v) and v > 0 for v in row)
                 and is_int(row[2]) for row in PULSE_CHARGE_STAGES)
         and PULSE_CHARGE_STAGES[0][0] < PULSE_CHARGE_STAGES[1][0], "invalid pulse charge stages")
    need(is_int(HOUND_MAX_LATCHED) and HOUND_MAX_LATCHED > 0 and isinstance(HOUND_LATCH_SLOW_BY_COUNT, (tuple, list))
         and len(HOUND_LATCH_SLOW_BY_COUNT) == HOUND_MAX_LATCHED and
         all(is_finite(n) and 0 <= n < 1 for n in HOUND_LATCH_SLOW_BY_COUNT),
         "hound latch slots need one fractional slow each")
    for name in ("SLIME_FLAME_SPEED", "SLIME_FLAME_SWAY", "SLIME_VISUAL_BLEND", "SLIME_DRIP_SPAN",
                 "SLIME_FIRE_GLOW_RADIUS", "SLIME_FIRE_TAIL_LEN", "DECAL_SLIME_RADIUS",
                 "BURN_GLOW_RADIUS", "BURN_SMOKE_PERIOD", "BURN_SMOKE_RISE",
                 "PULSE_ARC_DEPTH", "PULSE_MUZZLE_FORWARD", "PULSE_VISUAL_BLEND", "PULSE_MUZZLE_WIDTH",
                 "PULSE_CHARGE_GLOW_RADIUS", "PULSE_CHARGE_RING_RADIUS", "PULSE_CHARGE_RING_TIME",
                 "SLIME_SPEED", "SLIME_RADIUS", "SLIME_BURN_TIME", "SLIME_SPREAD_RADIUS", "PULSE_SPEED",
                 "PULSE_END_WAIT", "HOUND_DRAIN_FLASH", "HOUND_CIRCLE_RADIUS", "HOUND_DRAIN_INTERVAL", "POISON_TICK_DAMAGE", "POISON_TICK_INTERVAL", "POISON_DURATION",
                 "SPLASHER_PROJ_SPEED", "SPLASHER_RADIUS", "SPLASH_WALL_BACKOFF",
                 "POISON_BUBBLE_PERIOD", "POISON_BUBBLE_RADIUS_PX", "POISON_BUBBLE_RISE",
                 "POISON_BOIL_PERIOD", "POISON_DRIP_TIME", "POISON_DRIP_SPEED",
                 "POISON_DRIP_SPREAD", "POISON_DRIP_OFFSET", "POISON_DRIP_RADIUS_PX",
                 "SPLASH_RING_TIME", "SPLASH_SHARD_SPEED", "DECAL_SPLASH_RADIUS", "OVERLAY_SPLASH_TIME"):
        need(is_finite(g.get(name)) and g[name] > 0, f"{name} must be a finite number > 0")
    for name in ("POISON_BUBBLE_COUNT", "POISON_DRIP_COUNT", "SPLASH_SHARD_COUNT",
                 "SPLASH_RING_WIDTH_PX", "SPLASH_SHARD_LENGTH_PX", "SPLASH_DROP_RADIUS_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_finite(POISON_TICK_INTERVAL) and POISON_TICK_INTERVAL >= 0.05,
         "POISON_TICK_INTERVAL must be >= 0.05 s")
    need(is_finite(POISON_TICK_INTERVAL) and is_finite(POISON_DURATION) and POISON_TICK_INTERVAL <= POISON_DURATION,
         "POISON_TICK_INTERVAL must not be longer than POISON_DURATION")
    need(is_finite(SPLASH_WALL_BACKOFF) and SPLASH_WALL_BACKOFF < 0.5, "SPLASH_WALL_BACKOFF must be < 0.5 tiles")
    need(isinstance(POISON_BOIL_SPOTS, tuple) and len(POISON_BOIL_SPOTS) > 0
         and all(isinstance(s, tuple) and len(s) == 3 and is_finite(s[0]) and is_finite(s[1])
                 and is_finite(s[2]) and s[2] > 0 for s in POISON_BOIL_SPOTS),
         "POISON_BOIL_SPOTS must be a non-empty tuple of (x, y, base_px_r > 0)")
    need(isinstance(POISON_BOIL_PULSE_RANGE, tuple) and len(POISON_BOIL_PULSE_RANGE) == 2
         and all(is_finite(v) and v > 0 for v in POISON_BOIL_PULSE_RANGE)
         and POISON_BOIL_PULSE_RANGE[0] <= POISON_BOIL_PULSE_RANGE[1],
         "POISON_BOIL_PULSE_RANGE must be (min > 0, max >= min)")
    need(is_rgb(OVERLAY_SPLASH_COLOR), "OVERLAY_SPLASH_COLOR must be an (r, g, b) tuple")
    need(isinstance(DECAL_COLORS, dict) and "purple_splat" in DECAL_COLORS
         and all(is_rgb(c) for c in DECAL_COLORS.values()),
         "DECAL_COLORS must be a dict of RGB tuples including 'purple_splat'")
    # Bombers, Bats, Tank (slice 14)
    for name in ("BOMB_RADIUS", "ZIGZAG_FREQUENCY", "FUSE_FLASH_PERIOD", "BLAST_TIME", "BLAST_SMOKE_TIME"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("BOMB_FRIENDLY_DAMAGE", "BOMB_FRIENDLY_KNOCKBACK", "ZIGZAG_AMPLITUDE"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("BLAST_SMOKE_PUFFS", "BLAST_DEBRIS_COUNT"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    need(is_int(BLAST_SMOKE_ALPHA) and 0 <= BLAST_SMOKE_ALPHA <= 255, "BLAST_SMOKE_ALPHA must be 0-255")
    need(isinstance(BAT_KEYS, tuple) and all(k in ENEMIES for k in BAT_KEYS), "BAT_KEYS must be a tuple of ENEMIES keys")
    need(is_int(BAT_PACK_SIZE) and BAT_PACK_SIZE > 0, "BAT_PACK_SIZE must be a whole number > 0")
    need(is_num(BAT_PACK_GAP) and BAT_PACK_GAP >= 0, "BAT_PACK_GAP must be a number >= 0")
    for name in ("ENEMY_SHOT_LOOK", "ENEMY_SHOT_SIZE", "ENEMY_SHOT_RADIUS"):
        need(isinstance(g.get(name), dict) and set(g[name]) == set(ENEMY_SHOT_KINDS),
             f"{name} needs exactly the shot kinds: {', '.join(ENEMY_SHOT_KINDS)}")
    for kind in (ENEMY_SHOT_KINDS if isinstance(ENEMY_SHOT_KINDS, tuple) else ()):
        if isinstance(ENEMY_SHOT_LOOK, dict) and kind in ENEMY_SHOT_LOOK:
            need(isinstance(ENEMY_SHOT_LOOK[kind], str) and bool(ENEMY_SHOT_LOOK[kind]),
                 f"ENEMY_SHOT_LOOK[{kind!r}] must be a non-empty look key")
        if isinstance(ENEMY_SHOT_SIZE, dict) and kind in ENEMY_SHOT_SIZE:
            sz = ENEMY_SHOT_SIZE[kind]
            need(isinstance(sz, tuple) and len(sz) == 2 and all(is_finite(v) and v > 0 for v in sz),
                 f"ENEMY_SHOT_SIZE[{kind!r}] must be (length > 0, thickness > 0)")
        if isinstance(ENEMY_SHOT_RADIUS, dict) and kind in ENEMY_SHOT_RADIUS:
            need(is_finite(ENEMY_SHOT_RADIUS[kind]) and ENEMY_SHOT_RADIUS[kind] > 0,
                 f"ENEMY_SHOT_RADIUS[{kind!r}] must be a finite number > 0")
    need(isinstance(MAX_AMMO_SIZE, tuple) and len(MAX_AMMO_SIZE) == 2 and all(is_num(v) and v > 0 for v in MAX_AMMO_SIZE),
         "MAX_AMMO_SIZE must be (w, h) in tiles")
    need(isinstance(OVERLAY_CHEST_COLORS, dict) and set(OVERLAY_CHEST_COLORS) == {"active", "next", "locked"}
         and all(is_rgb(c) for c in OVERLAY_CHEST_COLORS.values()),
         "OVERLAY_CHEST_COLORS needs an (r, g, b) for active, next and locked")
    need(isinstance(OVERLAY_SPAWN_COLORS, dict)
         and set(OVERLAY_SPAWN_COLORS) == {"core", "extra", "eligible", "far", "unreachable"}
         and all(is_rgb(c) for c in OVERLAY_SPAWN_COLORS.values()),
         "OVERLAY_SPAWN_COLORS needs an (r, g, b) for core, extra, eligible, far and unreachable")
    for name in ("OVERLAY_FLOW_COLOR", "OVERLAY_FLOW_ROOT_COLOR", "OVERLAY_FLOW_TEXT_COLOR", "OVERLAY_AI_COLOR",
                 "OVERLAY_AI_RANGE_COLOR", "OVERLAY_AI_DIRECT_COLOR", "STANDIN_COLOR", "STANDIN_LABEL_COLOR",
                 "STANDIN_FACING_COLOR"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    # HUD, minimap, messages, menus & game flow (slice 9)
    for name in ("DEATH_SLOWMO_TIME", "DEATH_SLOWMO_SCALE", "DEATH_FADE_TO_BLACK", "END_TITLE_HOLD",
                 "MATCH_FADE_IN_TIME", "MENU_OPEN_TIME", "COIN_POPUP_MERGE_TIME", "COIN_POPUP_HOLD_TIME",
                 "COIN_POPUP_FADE_TIME", "ROUND_BANNER_TIME", "ANNOUNCEMENT_TIME", "HINT_TIME",
                 "MESSAGE_FADE_IN", "MESSAGE_FADE_OUT"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(MINIMAP_ZOOM) and 0.5 <= MINIMAP_ZOOM <= 20.0, "MINIMAP_ZOOM must be in [0.5, 20.0]")
    need(is_num(MENU_DIM) and 0 < MENU_DIM <= 1, "MENU_DIM must be in (0, 1]")
    need(is_num(DEATH_SLOWMO_SCALE) and 0 < DEATH_SLOWMO_SCALE <= 1, "DEATH_SLOWMO_SCALE must be in (0, 1]")
    for name in ("MENU_BORDER_PX", "MENU_ORNAMENT_PX", "MENU_PAD_PX", "MENU_BUTTON_GAP",
                 "FONT_SIZE_MENU_TITLE", "FONT_SIZE_MENU_BUTTON", "FONT_SIZE_STATS_VALUE",
                 "STATS_PANEL_WIDTH", "STATS_ROW_GAP", "MAIN_MENU_PANEL_WIDTH", "PAUSE_PANEL_WIDTH",
                 "FONT_SIZE_ROUND", "FONT_SIZE_COINS", "FONT_SIZE_COIN_GAIN", "COIN_ICON_RADIUS",
                 "HUD_HEART_SIZE", "HUD_HEART_GAP", "HUD_SHIELD_SIZE", "HUD_SHIELD_GAP", "HUD_ROW_GAP",
                 "HUD_MAX_HEARTS", "HUD_MAX_SHIELDS", "HUD_SLOT_GAP", "HUD_SLOT_BORDER_PX",
                 "HUD_RELOAD_BAR_H", "HUD_SLOT_KEY_FONT_SIZE", "MESSAGE_Y", "HINT_Y_OFFSET",
                 "HUD_HEAT_GAP", "FONT_SIZE_OVERHEAT", "SABER_LOW_KJ", "SABER_ARC_PX",
                 "HINT_MAX_WIDTH", "HINT_PAD_PX", "FONT_SIZE_BANNER", "FONT_SIZE_ANNOUNCE",
                 "MINIMAP_SIZE", "MINIMAP_ARROW_PX", "MINIMAP_ICON_PX", "FULLMAP_MARGIN",
                 "FULLMAP_ARROW_PX", "FULLMAP_ICON_PX", "FONT_SIZE_MINIMAP_ROOM", "FONT_SIZE_FULLMAP_ROOM"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("MENU_BG_ALPHA", "HUD_BOX_ALPHA", "HINT_BG_ALPHA", "MINIMAP_ALPHA", "FULLMAP_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    need(isinstance(HUD_SLOT_SIZE, tuple) and len(HUD_SLOT_SIZE) == 2
         and all(is_int(v) and v > 0 for v in HUD_SLOT_SIZE), "HUD_SLOT_SIZE must be (w, h) in px")
    need(isinstance(MINIMAP_ICON_COLORS, dict) and all(is_rgb(c) for c in MINIMAP_ICON_COLORS.values()),
         "MINIMAP_ICON_COLORS values must be (r, g, b) tuples")
    # Game feel & audio (slice 10)
    for name in ("CREATURE_HIT_POP_TIME", "SHAKE_HIT_TIME", "SHAKE_EXPLOSION_TIME", "SHAKE_BOSS_SLAM_TIME",
                 "SHAKE_FREQ", "HIT_PARTICLE_TIME", "HIT_PARTICLE_SPEED", "WALL_DUST_TIME", "WALL_DUST_SPEED",
                 "DECAL_TIME", "DECAL_FADE_TIME", "DECAL_HIT_RADIUS", "DECAL_KILL_RADIUS", "DECAL_BULLET_RADIUS",
                 "DECAL_EXPLOSION_RADIUS", "LOW_HP_THRESHOLD", "LOW_HP_BLINK_PERIOD", "LOW_HP_HEARTBEAT_INTERVAL"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("CREATURE_HIT_POP", "SHAKE_HIT_PX", "SHAKE_EXPLOSION_PX", "SHAKE_BOSS_SLAM_PX", "SHAKE_MAX_PX",
                 "AUDIO_COOLDOWN", "AUDIO_MUSIC_GAP"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    for name in ("PARTICLES_MAX", "HIT_PARTICLE_SIZE", "WALL_DUST_RADIUS", "DECAL_MAX", "LABEL_FONT_SIZE",
                 "AUDIO_CHANNELS", "AUDIO_MIXER_FREQ", "AUDIO_MIXER_BUFFER"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("HIT_PARTICLE_COUNT", "KILL_PARTICLE_COUNT", "WALL_DUST_COUNT",
                 "AUDIO_MUSIC_FADE_IN_MS", "AUDIO_MUSIC_FADE_OUT_MS"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    need(isinstance(g.get("AUDIO_MUSIC_ENABLED"), bool), "AUDIO_MUSIC_ENABLED must be True or False")
    for name in ("DECAL_ALPHA", "LOW_HP_BLINK_MIN_ALPHA", "LABEL_BG_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be a whole number 0-255")
    for name in ("AUDIO_MASTER_VOLUME", "AUDIO_SFX_VOLUME", "AUDIO_MUSIC_VOLUME"):
        need(is_num(g.get(name)) and 0 <= g[name] <= 1, f"{name} must be 0..1")
    need(isinstance(GUN_KICK, dict) and all(is_num(v) and v >= 0 for v in GUN_KICK.values()),
         "GUN_KICK values must be numbers >= 0")
    need(isinstance(GUN_KICK_ANGLE, dict) and all(is_num(v) for v in GUN_KICK_ANGLE.values()),
         "GUN_KICK_ANGLE values must be numbers (degrees)")
    need(isinstance(CREATURE_PARTICLE_FAMILY, dict) and all(isinstance(v, str) for v in CREATURE_PARTICLE_FAMILY.values()),
         "CREATURE_PARTICLE_FAMILY must map creature key -> family name")
    need(isinstance(PARTICLE_PALETTES, dict)
         and all(isinstance(v, tuple) and len(v) > 0 and all(is_rgb(c) for c in v) for v in PARTICLE_PALETTES.values()),
         "PARTICLE_PALETTES values must be non-empty tuples of (r, g, b)")
    need(isinstance(DECAL_COLORS, dict) and all(is_rgb(c) for c in DECAL_COLORS.values()),
         "DECAL_COLORS values must be (r, g, b) tuples")
    for k, fam in (CREATURE_PARTICLE_FAMILY.items() if isinstance(CREATURE_PARTICLE_FAMILY, dict) else ()):
        need(fam in PARTICLE_PALETTES, f"CREATURE_PARTICLE_FAMILY[{k!r}] names unknown palette {fam!r}")
        need(fam in DECAL_COLORS, f"CREATURE_PARTICLE_FAMILY[{k!r}] names unknown decal color {fam!r}")
    need(isinstance(AUDIO_KEY_COOLDOWNS, dict) and all(is_num(v) and v >= 0 for v in AUDIO_KEY_COOLDOWNS.values()),
         "AUDIO_KEY_COOLDOWNS values must be numbers >= 0")
    need(isinstance(AUDIO_KEY_VOLUMES, dict) and all(is_num(v) and 0 <= v <= 1 for v in AUDIO_KEY_VOLUMES.values()),
         "AUDIO_KEY_VOLUMES values must be 0..1")
    # Lucky chest (doc 06 §6). The pool must allow every option after the worst exclusions (doc 06 §1).
    need(is_int(CHEST_PRICE) and CHEST_PRICE > 0, "CHEST_PRICE must be a whole number > 0")
    for name in ("CHEST_MULT_NORMAL", "CHEST_MULT_ELIMINATE", "CHEST_MULT_PICK", "CHEST_MULT_EXACT"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("CHEST_ELIMINATE_COUNT", "CHEST_PICK_COUNT", "LUCKY_CHEST_USES_BEFORE_MOVE"):
        need(is_int(g.get(name)) and g[name] >= 1, f"{name} must be a whole number >= 1")
    need(is_int(CHEST_FIRST_MOVE_MAX_LOCKED_DOORS) and CHEST_FIRST_MOVE_MAX_LOCKED_DOORS >= 0,
         "CHEST_FIRST_MOVE_MAX_LOCKED_DOORS must be a whole number >= 0")
    need(is_num(CHEST_ROLL_TIME) and CHEST_ROLL_TIME >= 0, "CHEST_ROLL_TIME must be a number >= 0")
    need(is_num(CHEST_WEAPON_WAIT) and CHEST_WEAPON_WAIT > 0, "CHEST_WEAPON_WAIT must be a number > 0")
    need(is_num(CHEST_EXPIRE_FLICKER) and 0 <= CHEST_EXPIRE_FLICKER <= CHEST_WEAPON_WAIT,
         "CHEST_EXPIRE_FLICKER must be 0..CHEST_WEAPON_WAIT")
    need(isinstance(CHEST_NEVER, tuple) and isinstance(CHEST_START_ROOMS, tuple) and CHEST_START_ROOMS,
         "CHEST_NEVER and CHEST_START_ROOMS must be tuples (start rooms not empty)")
    for name in ("CHEST_CYCLE_STEP", "CHEST_FLICKER_PERIOD", "CHEST_ICON_BOB_PERIOD", "CHEST_CHAIN_TIME"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("CHEST_ICON_SIZE", "CHEST_OPTION_SIZE", "CHEST_CARD_SIZE", "CHEST_CARD_ICON"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c > 0 for c in v), f"{name} must be (w, h) > 0")
    need(is_int(CHEST_GRID_COLUMNS) and CHEST_GRID_COLUMNS >= 1, "CHEST_GRID_COLUMNS must be a whole number >= 1")
    need(len(CHEST_LOCKED_TINT) == 3 and all(is_int(c) and 0 <= c <= 255 for c in CHEST_LOCKED_TINT),
         "CHEST_LOCKED_TINT must be (r, g, b)")
    if not weapon_errors and isinstance(CHEST_NEVER, tuple):
        need(all(k in WEAPONS for k in CHEST_NEVER), "CHEST_NEVER names a weapon that isn't in WEAPONS")
    # Power & tasks (doc 07 §7, doc 08).
    need(is_int(POWER_PRICE) and POWER_PRICE >= 0, "POWER_PRICE must be a whole number >= 0")
    for name in ("POWER_TASK_OPTIONS", "POWER_ATTEMPTS", "TASK_INPUT_MAX_CHARS", "TASK_OFFER_TRIES",
                 "TASK_VALIDATE_INSTANCES", "TASK_ANSWER_LIMIT", "POWER_SPARK_COUNT", "DEV_TIMER_ECHO_MAX"):
        need(is_int(g.get(name)) and g[name] >= 1, f"{name} must be a whole number >= 1")
    need(isinstance(POWER_ROOMS, tuple) and len(POWER_ROOMS) >= 1 and all(isinstance(r, str) for r in POWER_ROOMS),
         "POWER_ROOMS must be a tuple of room names")
    need(isinstance(TASK_ORDER, tuple) and len(set(TASK_ORDER)) == len(TASK_ORDER), "TASK_ORDER must be a tuple, no repeats")
    errors.extend(check_tasks(TASKS))
    for name in ("POWER_LEVER_TIME", "POWER_BULB_GLOW_RADIUS", "POWER_SPARK_TIME", "POWER_SPARK_SPEED",
                 "POWER_SWITCH_SIZE", "TASK_FLASH_TIME", "TASK_MARK_PX", "TASK_INPUT_BOX_W", "TASK_CARET_PERIOD", "TIMING_STRIPE_PX", "TASK_HEART_PX"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(TIMING_BAR_MIN_JUMP) and TIMING_BAR_MIN_JUMP >= 0, "TIMING_BAR_MIN_JUMP must be a number >= 0")
    need(is_num(TASK_TIME_LOW) and 0 <= TASK_TIME_LOW <= 1, "TASK_TIME_LOW must be 0..1")
    for name in ("POWER_PANEL_SIZE", "POWER_CARD_SIZE", "TASK_TIME_BAR_SIZE", "TIMING_BAR_SIZE", "TIMING_MARKER_PX"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c > 0 for c in v), f"{name} must be (w, h) > 0")
    for name in ("POWER_HINT_MATCHES", "POWER_HINT_AFTER_ROUND", "AIM_SPOT_TRIES"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    for name in ("CLUE_REVEAL_DISTANCE", "CLUE_FADE_TIME", "CLUE_NOTE_SIZE", "CLUE_GLOW_RADIUS", "CLUE_PANEL_W",
                 "CLUE_FULLMAP_W", "FONT_SIZE_CLUE", "FONT_SIZE_CLUE_HEADER", "FONT_SIZE_CLUE_DEV",
                 "FONT_SIZE_RUMOR_DISMISS", "FONT_SIZE_SIGNAL_BANNER", "FONT_SIZE_SIGNAL_WORD", "SIGNAL_FLASH_HZ",
                 "AIM_TARGET_MIN_DRAW_PX"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("CLUE_PANEL_GAP", "CLUE_PANEL_PAD", "CLUE_PANEL_BOTTOM_CLEAR", "CLUE_FULLMAP_GAP", "CLUE_WRAP_INDENT", "AIM_MIN_JUMP"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    need(is_num(CLUE_START_ROOM_CHANCE) and 0 <= CLUE_START_ROOM_CHANCE <= 1, "CLUE_START_ROOM_CHANCE must be 0..1")
    need(isinstance(CLUE_START_ROOM, str), "CLUE_START_ROOM must be a room name")
    need(isinstance(CLUE_BRANCH_ROOMS, tuple) and len(CLUE_BRANCH_ROOMS) == 2
         and all(isinstance(r, str) for r in CLUE_BRANCH_ROOMS), "CLUE_BRANCH_ROOMS must be 2 room names")
    for name in ("CLUE_GLOW_ALPHA", "CLUE_PAPER_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be 0..255")
    for name in ("COLOR_CLUE_GLOW", "COLOR_CLUE_PAPER", "COLOR_CLUE_INK", "COLOR_CLUE_HEADER", "COLOR_AIM_ARENA",
                 "COLOR_AIM_TARGET", "COLOR_AIM_TARGET_RING", "COLOR_SIGNAL_ARROW_RULE", "COLOR_SIGNAL_WORD_RULE",
                 "COLOR_SIGNAL_ARROW", "COLOR_SIGNAL_WORD"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    for name in ("AIM_ARENA_SIZE", "SIGNAL_BANNER_SIZE", "SIGNAL_ARROW_SIZE"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c > 0 for c in v), f"{name} must be (w, h) > 0")
    need(isinstance(OVERLAY_CLUE_COLORS, dict) and set(OVERLAY_CLUE_COLORS) == {"active", "spot", "gone", "clear", "blocked"}
         and all(is_rgb(c) for c in OVERLAY_CLUE_COLORS.values()),
         "OVERLAY_CLUE_COLORS needs an (r, g, b) for active, spot, gone, clear and blocked")
    need(isinstance(POWER_BULBS, tuple) and all(isinstance(b, tuple) and len(b) == 2 and all(is_num(c) for c in b)
                                                for b in POWER_BULBS), "POWER_BULBS must be ((dx, dy), ...) in tiles")
    # Perks & side panels (doc 09 §6, doc 10 §1, doc 12 C3).
    need(isinstance(PERK_ORDER, tuple) and len(set(PERK_ORDER)) == len(PERK_ORDER) == 13,
         "PERK_ORDER must be the 13 perk keys of doc 09 §2, no repeats")
    if isinstance(PERK_ORDER, tuple):
        need(isinstance(PERK_PRICES, dict) and set(PERK_PRICES) == set(PERK_ORDER)
             and all(is_num(v) and v > 0 for v in PERK_PRICES.values()),
             "PERK_PRICES needs a multiplier > 0 for every key of PERK_ORDER")
        need(isinstance(PERK_COLORS, dict) and set(PERK_COLORS) == set(PERK_ORDER)
             and all(is_rgb(c) for c in PERK_COLORS.values()), "PERK_COLORS needs an (r, g, b) for every perk")
    for name in ("PERK_SLOTS", "PERK_PRICE_UNIT", "GOLDEN_BAG_SIZE", "GOLDEN_LUCKY_PER_BAG", "MORE_HP_BONUS",
                 "BOB_WALL_LENGTH", "BOB_PLANKS_PER_TILE", "SACRIFICE_SLOTS_REMOVED", "CREATURE_SLOW_WISPS",
                 "FONT_SIZE_SIDE_TITLE", "FONT_SIZE_SIDE_TEXT", "FONT_SIZE_SIDE_PRICE", "FONT_SIZE_SIDE_HINT",
                 "FONT_SIZE_GOLDEN_POPUP", "HUD_PERK_SIZE", "HUD_PERK_DASH"):
        need(is_int(g.get(name)) and g[name] >= 1, f"{name} must be a whole number >= 1")
    if is_int(GOLDEN_BAG_SIZE) and is_int(GOLDEN_LUCKY_PER_BAG):
        need(GOLDEN_LUCKY_PER_BAG <= GOLDEN_BAG_SIZE, "GOLDEN_LUCKY_PER_BAG can't be more than GOLDEN_BAG_SIZE")
    for name in ("QUICK_FIRE_RATE", "SLOW_BULLETS_TIME", "PLAYER_SHIELD_RECHARGE", "HEAVENS_TP_INVULN",
                 "FAST_HANDS_RELOAD_MULT", "FAST_HANDS_SWITCH_TIME", "SACRIFICE_DAMAGE_MULT", "BARRICADMAN_WINDUP",
                 "BARRICADMAN_INTERVAL", "BARRICADMAN_COIN_MULT", "BOB_WALL_TIME", "BOB_COOLDOWN",
                 "BOB_READY_RING_TIME", "BOB_BUILD_ANIM_TIME", "BOB_BLINK_TIME", "BOB_BLINK_PERIOD",
                 "BOB_POST_SIZE", "BOB_BREAK_REACH", "BOB_BREAK_ALIGN", "BOB_BOSS_SMASH_RANGE",
                 "TONIC_DRINK_TIME", "TONIC_PULSE_TIME", "TONIC_PULSE_RADIUS", "GOLDEN_FLASH_TIME",
                 "GOLDEN_FLASH_RADIUS", "GOLDEN_POPUP_TIME", "PERK_STATION_SIZE", "PERK_PLAQUE_SIZE",
                 "PERK_GLOW_RADIUS", "SIDE_PANEL_W", "SIDE_PANEL_ROW_H", "SIDE_PANEL_BUTTON_H",
                 "SIDE_PANEL_ICON_PX", "SIDE_PANEL_ROW_ICON_PX"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("SPEED_PERK_WALK", "SPEED_PERK_SPRINT", "GOLDEN_BONUS", "MENU_CLOSE_MARGIN", "BOB_WALL_DISTANCE",
                 "BOB_WALL_PATH_COST", "SIDE_PANEL_LEFT", "SIDE_PANEL_PAD", "SIDE_PANEL_ROW_GAP", "SIDE_PANEL_FADE_OUT",
                 "HUD_PERK_GAP", "GOLDEN_POPUP_RISE", "TONIC_ARM_LIFT"):
        need(is_num(g.get(name)) and g[name] >= 0, f"{name} must be a number >= 0")
    need(is_num(SLOW_BULLETS_AMOUNT) and 0 <= SLOW_BULLETS_AMOUNT < 1, "SLOW_BULLETS_AMOUNT must be 0..0.99")
    need(is_num(PERK_BOTTLE_DARK) and 0 <= PERK_BOTTLE_DARK <= 1, "PERK_BOTTLE_DARK must be 0..1")
    for name in ("PERK_GLOW_ALPHA", "HUD_PERK_EMPTY_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be 0..255")
    for name in ("COLOR_SIDE_ROW", "COLOR_SIDE_SELECTED", "COLOR_SIDE_PRICE", "COLOR_SIDE_WARN", "COLOR_HUD_PERK_EMPTY",
                 "COLOR_HUD_PERK_BOB_RING", "COLOR_BOB_POST", "COLOR_BOB_POST_CAP",
                 "COLOR_GOLDEN_FLASH", "PERK_COMING_SOON_TINT"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    need(isinstance(OVERLAY_BOB_COLORS, dict) and set(OVERLAY_BOB_COLORS) == {"wall", "gap", "blocked", "preview", "attacker"}
         and all(is_rgb(c) for c in OVERLAY_BOB_COLORS.values()),
         "OVERLAY_BOB_COLORS needs an (r, g, b) for wall, gap, blocked, preview and attacker")
    for name in ("PERK_BOTTLE_SIZE", "TONIC_BOTTLE_PX"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c > 0 for c in v), f"{name} must be (w, h) > 0")
    for name in ("PERK_BOTTLE_OFFSET", "PERK_PLAQUE_OFFSET"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) for c in v), f"{name} must be (dx, dy) in tiles")
    need(isinstance(OVERLAY_PERK_COLORS, dict) and set(OVERLAY_PERK_COLORS) == {"buy", "owned", "poor", "no_power", "soon", "open"}
         and all(is_rgb(c) for c in OVERLAY_PERK_COLORS.values()),
         "OVERLAY_PERK_COLORS needs an (r, g, b) for buy, owned, poor, no_power, soon and open")
    need(is_num(FAST_HANDS_SWITCH_TIME) and is_num(WEAPON_SWITCH_TIME) and FAST_HANDS_SWITCH_TIME <= WEAPON_SWITCH_TIME,
         "FAST_HANDS_SWITCH_TIME must be <= WEAPON_SWITCH_TIME")
    # Upgrades & the Upgrade Machine (doc 05 §6, doc 10 §2, doc 11 §4.5; slice 21).
    need(isinstance(UPGRADE_BASE_PRICES, tuple) and len(UPGRADE_BASE_PRICES) == 3
         and all(is_int(v) and v > 0 for v in UPGRADE_BASE_PRICES), "UPGRADE_BASE_PRICES must be 3 whole numbers > 0")
    need(isinstance(UPGRADE_DAMAGE_MULTS, tuple) and len(UPGRADE_DAMAGE_MULTS) == 3
         and all(is_num(v) and v >= 1 for v in UPGRADE_DAMAGE_MULTS), "UPGRADE_DAMAGE_MULTS must be 3 numbers >= 1")
    need(is_int(UPGRADE_PRICE_ROUND) and UPGRADE_PRICE_ROUND >= 1, "UPGRADE_PRICE_ROUND must be a whole number >= 1")
    need(isinstance(UPGRADE_PRICE_ADJUST, dict) and all(is_num(v) and -1 < v < 1 for v in UPGRADE_PRICE_ADJUST.values()),
         "UPGRADE_PRICE_ADJUST must be weapon -> adjustment between -1 and 1")
    if not weapon_errors and isinstance(UPGRADE_PRICE_ADJUST, dict):
        need(all(k in UPGRADE_PRICE_ADJUST for k in WEAPONS), "UPGRADE_PRICE_ADJUST needs every weapon of WEAPONS")
    need(is_num(DOT_TICK) and DOT_TICK > 0, "DOT_TICK must be a number > 0")
    need(is_num(PISTOL_DOUBLE_GAP) and 0 < PISTOL_DOUBLE_GAP < WEAPONS.get("pistol", {}).get("fire_interval", 1),
         "PISTOL_DOUBLE_GAP must be > 0 and shorter than the Pistol's fire_interval")
    for name in ("PISTOL_DOUBLE_DAMAGE", "KNIFE_SPEED_BONUS"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c >= 0 for c in v), f"{name} must be 2 numbers >= 0")
    for name in ("KNIFE_STAB_MULT", "KNIFE_STAB_COOLDOWN", "KNIFE_BLEED_DPS", "UPGRADE_MACHINE_SIZE",
                 "UPGRADE_SPARK_TIME", "UPGRADE_SPARK_SPEED", "UPGRADE_SQUARE_PX", "UPGRADE_ARROW_PX",
                 "HUD_UPGRADE_PIP_PX", "STUN_STAR_RADIUS", "STUN_STAR_PX", "BLEED_DRIP_EVERY", "BLEED_DRIP_TIME",
                 "KNIFE_STAB_FLASH_TIME", "KNIFE_STAB_LENGTH", "KNIFE_STAB_THRUST"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("UPGRADE_SPARKS", "STUN_STARS"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    # Slice 27: the Shotgun / Sniper / Rifle / Rainbow uniques (doc 05 §6.3-§6.5) and their looks.
    for name in ("SHOTGUN_STUN_TIME", "SNIPER_CRIT_MULT", "RIFLE_LONE_RADIUS", "RAINBOW_TRAIL_WIDTH",
                 "RAINBOW_TRAIL_TIME", "RAINBOW_SLOW_LINGER", "RAINBOW_SPEED_TIME", "CRIT_FLASH_TIME",
                 "CRIT_FLASH_RADIUS", "CRIT_POPUP_TIME", "CRIT_POPUP_RISE", "TRAIL_SPARKLE_SPACING",
                 "TRAIL_SPARKLE_SPEED", "TRAIL_FADE_TIME"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("SHOTGUN_STUN_MAX_PELLETS", "RAINBOW_TRAIL_EVERY", "FONT_SIZE_CRIT_POPUP", "TRAIL_SPARKLE_PX",
                 "TRAIL_LOOK_MAX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_num(SNIPER_CRIT_ZONE) and 0 < SNIPER_CRIT_ZONE <= 1, "SNIPER_CRIT_ZONE must be a fraction of the radius, "
                                                                  "0 < zone <= 1")
    need(is_num(RIFLE_LONE_BONUS) and is_num(RIFLE_LONE_PER_NEIGHBOR) and RIFLE_LONE_BONUS >= 0
         and RIFLE_LONE_PER_NEIGHBOR > 0, "RIFLE_LONE_BONUS must be >= 0 and RIFLE_LONE_PER_NEIGHBOR > 0")
    need(is_num(RAINBOW_SLOW) and 0 < RAINBOW_SLOW < 1, "RAINBOW_SLOW must be between 0 and 1")
    need(is_int(RAINBOW_SPEED_TRAIL_OFFSET) and is_int(RAINBOW_TRAIL_EVERY)
         and 0 < RAINBOW_SPEED_TRAIL_OFFSET < RAINBOW_TRAIL_EVERY,
         "RAINBOW_SPEED_TRAIL_OFFSET must be a whole number between 0 and RAINBOW_TRAIL_EVERY (the trails never share "
         "a burst)")
    need(isinstance(RAINBOW_SPEED_BONUS, tuple) and len(RAINBOW_SPEED_BONUS) == 2
         and all(is_num(c) and c >= 0 for c in RAINBOW_SPEED_BONUS), "RAINBOW_SPEED_BONUS must be 2 numbers >= 0")
    need(is_int(TRAIL_EDGE_ALPHA) and 0 <= TRAIL_EDGE_ALPHA <= 255, "TRAIL_EDGE_ALPHA must be 0..255")
    for name in ("COLOR_CRIT_FLASH", "COLOR_CRIT_POPUP", "COLOR_TRAIL_SLOW", "COLOR_TRAIL_SLOW_EDGE"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    need(isinstance(TRAIL_SPEED_COLORS, tuple) and TRAIL_SPEED_COLORS and all(is_rgb(c) for c in TRAIL_SPEED_COLORS),
         "TRAIL_SPEED_COLORS must be (r, g, b) tuples")
    # Slice 28: the Ray Gun / Laser / Hammer / Saber uniques (doc 05 §6.3-§6.5) and their looks.
    for name in ("RAY_REAR_INTERVAL", "LASER_HEAT_DAMAGE", "HAMMER_STUN_TIME", "SABER_BLOCK_WINDOW",
                 "SABER_REFLECT_MULT", "SABER_BLOCK_RADIUS", "SABER_PARRY_TIME", "SABER_PARRY_RADIUS",
                 "SABER_PARRY_SPREAD", "SABER_REFLECT_TIME", "LASER_HEAT_AURA_OFFSET"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(isinstance(RAY_REAR_DAMAGE, tuple) and len(RAY_REAR_DAMAGE) == 2
         and all(is_num(c) and c > 0 for c in RAY_REAR_DAMAGE) and RAY_REAR_DAMAGE[0] < RAY_REAR_DAMAGE[1],
         "RAY_REAR_DAMAGE must be 2 numbers > 0 with U2 < U3")
    for name in ("LASER_HEAT_SPEED", "LASER_HEAT_AURA_SPEED", "LASER_HEAT_AURA_PX"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c >= 0 for c in v),
             f"{name} must be 2 numbers >= 0")
    need(is_num(SABER_BLOCK_ARC) and 0 < SABER_BLOCK_ARC <= 360, "SABER_BLOCK_ARC must be 0..360 degrees")
    for name in ("SABER_BLOCK_ARC_PX", "SABER_PARRY_SPARK_PX", "SABER_REFLECT_GLOW_PX", "SABER_REFLECT_CORE_PX"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("SABER_PARRY_SPARKS", "LASER_HEAT_AURA_WISPS"):
        need(is_int(g.get(name)) and g[name] >= 0, f"{name} must be a whole number >= 0")
    for name in ("COLOR_SABER_BLOCK", "COLOR_SABER_BLOCK_CORE", "COLOR_SABER_REFLECT", "COLOR_SABER_REFLECT_CORE",
                 "COLOR_LASER_HEAT_AURA"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    uq_keys = ("slow", "speed", "crit", "lone", "lone_off", "rear", "hammer", "block", "block_idle")
    uqc = g.get("OVERLAY_UNIQUE_COLORS")
    need(isinstance(uqc, dict) and all(k in uqc and is_rgb(uqc[k]) for k in uq_keys),
         f"OVERLAY_UNIQUE_COLORS must map {', '.join(uq_keys)} to (r, g, b) tuples")
    for name in ("COLOR_UPGRADE_GAUGE", "COLOR_UPGRADE_SPARK", "COLOR_UPGRADE_BOUGHT", "COLOR_UPGRADE_CHECK",
                 "COLOR_UPGRADE_NEXT", "COLOR_UPGRADE_LOCKED", "COLOR_UPGRADE_MAX", "COLOR_HUD_UPGRADE_PIP",
                 "COLOR_HUD_UPGRADE_PIP_EMPTY", "COLOR_HUD_STAB_BAR", "COLOR_STUN_STAR", "COLOR_BLEED", "COLOR_KNIFE_STAB"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    need(isinstance(UPGRADE_BURNERS, tuple) and all(isinstance(b, tuple) and len(b) == 2 and all(is_num(c) for c in b)
                                                    for b in UPGRADE_BURNERS), "UPGRADE_BURNERS must be (dx, dy) tiles")
    need(isinstance(UPGRADE_BURNER_GLOW, tuple) and len(UPGRADE_BURNER_GLOW) == 3 and is_num(UPGRADE_BURNER_GLOW[0])
         and is_int(UPGRADE_BURNER_GLOW[1]) and 0 <= UPGRADE_BURNER_GLOW[1] <= 255 and is_rgb(UPGRADE_BURNER_GLOW[2]),
         "UPGRADE_BURNER_GLOW must be (radius tiles, alpha 0..255, (r, g, b))")
    for name, n in (("UPGRADE_BURNER_FLICKER", 2), ("UPGRADE_GAUGE", 3), ("UPGRADE_GAUGE_ANGLES", 2),
                    ("UPGRADE_ROW_ICON", 2)):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == n and all(is_num(c) for c in v), f"{name} must be {n} numbers")
    need(is_num(HUD_UPGRADE_PIP_GAP) and HUD_UPGRADE_PIP_GAP >= 0 and is_num(STUN_STAR_SPEED),
         "HUD_UPGRADE_PIP_GAP must be >= 0 and STUN_STAR_SPEED a number")
    # The Specialis Machine & Rota Fortunae (doc 10 §3-§6; slice 23).
    for name in ("AMMO_REFILL_PRICE", "DRAGONS_WRATH_PRICE", "GAMBLE_MIN_BET", "GAMBLE_BET_STEP", "GAMBLE_MAX_BET",
                 "GAMBLE_START_BET", "GAMBLE_HINT_AFTER_ROUND", "DRAGONS_WRATH_PER_ROUND", "WRATH_FLAMES",
                 "GAMBLE_PANEL_W", "GAMBLE_PANEL_WHEEL", "GAMBLE_WHEEL_SIDES", "SPECIALIS_CARD_H", "ROTA_CHOICE_H",
                 "ROTA_BET_BUTTON_W", "ROTA_PANEL_WHEEL", "FONT_SIZE_GAMBLE_RESULT"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    for name in ("DRAGONS_WRATH_RADIUS", "GAMBLE_SPIN_TIME", "GAMBLE_HINT_TIME", "GAMBLE_RESULT_TIME",
                 "GAMBLE_RESULT_FADE", "WRATH_RING_TIME", "WRATH_RING_FADE", "WRATH_RING_WIDTH", "WRATH_FLAME_LEN",
                 "SPECIALIS_MACHINE_SIZE", "ROTA_MACHINE_SIZE", "ROTA_WHEEL_RADIUS"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_int(GAMBLE_SPIN_TURNS) and GAMBLE_SPIN_TURNS >= 0, "GAMBLE_SPIN_TURNS must be a whole number >= 0")
    need(is_num(GAMBLE_LAND_SPREAD) and 0 <= GAMBLE_LAND_SPREAD < 0.5, "GAMBLE_LAND_SPREAD must be 0 .. < 0.5")
    if all(is_int(g.get(n)) for n in ("GAMBLE_MIN_BET", "GAMBLE_BET_STEP", "GAMBLE_MAX_BET")) and GAMBLE_BET_STEP > 0:
        need(GAMBLE_MIN_BET % GAMBLE_BET_STEP == 0 and GAMBLE_MAX_BET % GAMBLE_BET_STEP == 0
             and GAMBLE_MIN_BET <= GAMBLE_MAX_BET, "GAMBLE_MIN_BET / GAMBLE_MAX_BET must be steps of GAMBLE_BET_STEP, "
                                                   "min <= max")
    wheels_ok = (isinstance(GAMBLE_WHEELS, dict) and isinstance(GAMBLE_PAYOUTS, dict)
                 and set(GAMBLE_WHEELS) == {"even", "lopsided"} and set(GAMBLE_PAYOUTS) == set(GAMBLE_WHEELS))
    need(wheels_ok, "GAMBLE_WHEELS and GAMBLE_PAYOUTS must both have the wheels 'even' and 'lopsided'")
    if wheels_ok:
        for wheel, counts in GAMBLE_WHEELS.items():
            pays = GAMBLE_PAYOUTS[wheel]
            ok = (isinstance(counts, dict) and isinstance(pays, dict) and set(counts) == {"red", "black"}
                  and set(pays) == set(counts) and all(is_int(n) and n > 0 for n in counts.values())
                  and all(is_num(v) and v > 0 for v in pays.values()))
            need(ok, f"GAMBLE_WHEELS / GAMBLE_PAYOUTS[{wheel!r}] must give red and black: segments > 0, payout > 0")
            if not ok:
                continue
            total = sum(counts.values())
            for color, n in counts.items():          # fair odds (doc 10 §6): chance x payout = 1, or no load
                need(abs(n / total * pays[color] - 1.0) < 1e-9,
                     f"Rota Fortunae isn't fair: {wheel} {color} = {n}/{total} x {pays[color]:g} = "
                     f"{n / total * pays[color]:.4f} (must be 1)")
                if is_int(g.get("GAMBLE_BET_STEP")):
                    v = GAMBLE_BET_STEP * pays[color]
                    need(abs(v - round(v)) < 1e-9, f"GAMBLE_BET_STEP x {wheel} {color} payout must be whole coins")
    for name in ("SPECIALIS_EYE_GLOW", "SPECIALIS_URN_GLOW"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 3 and is_num(v[0]) and is_int(v[1]) and 0 <= v[1] <= 255
             and is_rgb(v[2]), f"{name} must be (radius tiles, alpha 0..255, (r, g, b))")
    need(isinstance(SPECIALIS_EYES, tuple) and all(isinstance(e, tuple) and len(e) == 2 and all(is_num(c) for c in e)
                                                   for e in SPECIALIS_EYES), "SPECIALIS_EYES must be (dx, dy) tiles")
    need(isinstance(SPECIALIS_GLOW_PULSE, tuple) and len(SPECIALIS_GLOW_PULSE) == 2
         and all(is_num(c) for c in SPECIALIS_GLOW_PULSE), "SPECIALIS_GLOW_PULSE must be 2 numbers")
    # Slices 33-34: Tech Charge & Robotic Boomerang (doc 05 §3, §6.3, §7; doc 12 B2, B7, C5).
    for name in ("C4_THROW_SPEED", "C4_THROW_RANGE", "C4_RADIUS", "C4_SELF_DAMAGE", "C4_SELF_PUSH_MULT",
                 "C4_INTERVAL_AFTER_BLAST", "C4_MINI_SCALE", "C4_MINI_RADIUS", "C4_SECOND_BLAST_DELAY",
                 "C4_HITBOX_RADIUS", "C4_MINI_DRAW_SCALE", "C4_THROW_ARC_HEIGHT", "C4_BLINK_PERIOD",
                 "C4_BLINK_FAST_PERIOD", "C4_LED_GLOW_RADIUS", "PLAYER_BLAST_TIME", "PLAYER_BLAST_SMOKE_TIME",
                 "BOOMERANG_THROW_INTERVAL", "BOOMERANG_CATCH_DELAY", "BOOMERANG_SPEED_OUT", "BOOMERANG_SPEED_BACK",
                 "BOOMERANG_HITBOX", "BOOMERANG_RADIUS", "BOOMERANG_SPIN_TIME", "BOOMERANG_VORTEX_TIME",
                 "BOOMERANG_SPIN_TICK", "BOOMERANG_SPIN_DAMAGE", "BOOMERANG_PULL_RADIUS", "BOOMERANG_PULL_SPEED",
                 "BOOMERANG_DRAW_SIZE", "BOOMERANG_SPIN_DEG_S", "BOOMERANG_SHRED_DEG_S", "BOOMERANG_GLOW_RADIUS",
                 "BOOMERANG_VORTEX_SWIRL_SPEED", "TECH_DETONATOR_GRIP"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    for name in ("C4_MAX_PLACED", "C4_U2_MAX_PLACED", "C4_LED_PX", "PLAYER_BLAST_SMOKE_PUFFS", "PLAYER_BLAST_SPARKS",
                 "HUD_C4_DOT_PX", "HUD_C4_DOT_GAP", "BOOMERANG_TRAIL_POINTS", "BOOMERANG_TRAIL_WIDTH_PX",
                 "BOOMERANG_SHRED_RING_PX", "BOOMERANG_VORTEX_ARCS"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_int(C4_MAX_PLACED) and is_int(C4_U2_MAX_PLACED) and C4_U2_MAX_PLACED > C4_MAX_PLACED,
         "C4_U2_MAX_PLACED must be greater than C4_MAX_PLACED")
    need(is_num(BOOMERANG_VORTEX_TIME) and is_num(BOOMERANG_SPIN_TIME) and BOOMERANG_VORTEX_TIME > BOOMERANG_SPIN_TIME,
         "BOOMERANG_VORTEX_TIME must be greater than BOOMERANG_SPIN_TIME")
    for name in ("PLAYER_BLAST_SMOKE_ALPHA", "BOOMERANG_HUD_DIM_ALPHA"):
        need(is_int(g.get(name)) and 0 <= g[name] <= 255, f"{name} must be 0..255")
    for name in ("C4_DRAW_SIZE", "TECH_DETONATOR_SIZE"):
        v = g.get(name)
        need(isinstance(v, tuple) and len(v) == 2 and all(is_num(c) and c > 0 for c in v),
             f"{name} must be (w, h) > 0 in tiles")
    need(is_rgb(BOOMERANG_PARKED_TINT), "BOOMERANG_PARKED_TINT must be an (r, g, b) tuple")
    # Slice 35: Hard perks (Energy Shield, Heaven's TP, +1 Weapon Slot, Sacrifice of Arms).
    for name in ("PLAYER_SHIELD_RECHARGE", "SHIELD_HOUND_BOUNCE", "HEAVENS_TP_INVULN", "SACRIFICE_DAMAGE_MULT",
                 "PLAYER_SHIELD_BUBBLE_SCALE", "PLAYER_SHIELD_FADE_IN", "PLAYER_SHIELD_RING_TIME",
                 "PLAYER_SHIELD_SHARD_SPEED", "HEAVENS_TP_FX_TIME", "HEAVENS_TP_RADIUS"):
        need(is_num(g.get(name)) and g[name] > 0, f"{name} must be a number > 0")
    need(is_num(SACRIFICE_DAMAGE_MULT) and SACRIFICE_DAMAGE_MULT > 1.0, "SACRIFICE_DAMAGE_MULT must be > 1")
    for name in ("SACRIFICE_SLOTS_REMOVED", "HUD_PERK_RING_WIDTH", "PLAYER_SHIELD_SHARDS", "HEAVENS_TP_SPARKLES"):
        need(is_int(g.get(name)) and g[name] > 0, f"{name} must be a whole number > 0")
    need(is_int(HUD_PERK_DIM_ALPHA) and 0 <= HUD_PERK_DIM_ALPHA <= 255, "HUD_PERK_DIM_ALPHA must be 0..255")
    for name in ("COLOR_HUD_PERK_RING_BG", "COLOR_HUD_PERK_SHIELD_RING", "COLOR_HEAVENS_TP", "COLOR_HEAVENS_TP_CORE"):
        need(is_rgb(g.get(name)), f"{name} must be an (r, g, b) tuple")
    for name in RESTART_ONLY + NEEDS_MAP_RELOAD:
        need(name in g, f"reload rules name unknown value {name!r}")
    need(isinstance(ROUNDS, dict) and len(ROUNDS) > 0,
         "ROUNDS not found (design/04-rounds-list.py, or rounds_list.py next to the exe)")
    errors.extend(check_bosses())
    return errors


ENEMY_KEYS = ("zombie", "poison_zombie", "carrier_zombie", "baby_zombie", "spider", "web_spider",
              "translucent_spider", "tank", "skeleton", "splasher", "bomb_skeleton", "volatile_bomber", "bat",
              "zigzag_bat", "hound")     # doc 03 §1: the 14 spawnable creatures + the Baby Zombie


def check_tasks(table):
    """TASKS rows (doc 08): every task has easy + hard with a time limit; the built tasks' values. Returns errors."""
    errors = []

    def num(v, low=0.0, strict=False):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        return ok and (v > low if strict else v >= low)

    def whole(v, low=1):
        return isinstance(v, int) and not isinstance(v, bool) and v >= low

    def rng(v, low=None):
        ok = isinstance(v, tuple) and len(v) == 2 and all(whole(x, -10 ** 6) for x in v) and v[0] <= v[1]
        return ok and (low is None or v[0] >= low)

    if not isinstance(table, dict):
        return ["TASKS must be a dict of task key -> {'easy': {...}, 'hard': {...}}"]
    for key, row in table.items():
        if key not in TASK_ORDER:
            errors.append(f"TASKS[{key!r}] isn't in TASK_ORDER")
        if not isinstance(row, dict) or set(row) != {"easy", "hard"}:
            errors.append(f"TASKS[{key!r}] must have exactly 'easy' and 'hard'")
            continue
        for diff, v in row.items():
            where = f"TASKS[{key!r}][{diff!r}]"
            built_in = key == "aim_test"            # its time limit is targets x target_life (doc 08 §4)
            if not isinstance(v, dict) or (not built_in and not num(v.get("time"), strict=True)):
                errors.append(f"{where} needs a 'time' > 0")
                continue
            if key == "quick_math":
                if not whole(v.get("questions")):
                    errors.append(f"{where}['questions'] must be a whole number >= 1")
                names = ("add", "sub", "mul") if diff == "easy" else ("mul_a", "mul_b", "mixed_a", "mixed_bc", "sub")
                for n in names:
                    if not rng(v.get(n), 0):
                        errors.append(f"{where}[{n!r}] must be (low, high) whole numbers >= 0, low <= high")
                if diff == "easy" and rng(v.get("sub"), 0) and v["sub"][1] <= v["sub"][0]:
                    errors.append(f"{where}['sub'] needs high > low (a > b)")
            elif key == "timing_bar":
                for n in ("hits", "hearts"):
                    if not whole(v.get(n)):
                        errors.append(f"{where}[{n!r}] must be a whole number >= 1")
                if not (num(v.get("zone_width"), strict=True) and v["zone_width"] < 1):
                    errors.append(f"{where}['zone_width'] must be a fraction of the bar, 0 < w < 1")
                if not num(v.get("marker_speed"), strict=True):
                    errors.append(f"{where}['marker_speed'] must be > 0 (bar widths / s)")
                if not num(v.get("speed_gain_per_hit")):
                    errors.append(f"{where}['speed_gain_per_hit'] must be >= 0")
            elif key == "aim_test":
                for n in ("targets", "hearts"):
                    if not whole(v.get(n)):
                        errors.append(f"{where}[{n!r}] must be a whole number >= 1")
                if not num(v.get("target_radius"), strict=True):
                    errors.append(f"{where}['target_radius'] must be > 0 (px)")
                elif 2 * v["target_radius"] >= min(AIM_ARENA_SIZE):
                    errors.append(f"{where}['target_radius'] must fit the arena (AIM_ARENA_SIZE)")
                if not num(v.get("target_life"), strict=True):
                    errors.append(f"{where}['target_life'] must be > 0 (s)")
            elif key == "signal_conflict":
                for n in ("prompts", "hearts"):
                    if not whole(v.get(n)):
                        errors.append(f"{where}[{n!r}] must be a whole number >= 1")
                if not rng(v.get("rule_switch_every"), 1):
                    errors.append(f"{where}['rule_switch_every'] must be (low, high) whole numbers >= 1")
                c = v.get("conflict_chance")
                if not (num(c) and c <= 1):
                    errors.append(f"{where}['conflict_chance'] must be 0..1")
                if not num(v.get("switch_grace")):
                    errors.append(f"{where}['switch_grace'] must be >= 0 (s)")
    return errors


def check_enemies(table):
    """ENEMIES rows (doc 03 §7). Every key of ENEMY_KEYS must be there. Returns error strings."""
    errors = []

    def num(v, low=0.0, strict=False):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        return ok and (v > low if strict else v >= low)

    if not isinstance(table, dict):
        return ["ENEMIES must be a dict of creature key -> stats"]
    missing_keys = [k for k in ENEMY_KEYS if k not in table]
    if missing_keys:
        errors.append(f"ENEMIES is missing {', '.join(missing_keys)} (every creature key exists from slice 5)")
    fields = ("hp", "speed", "damage", "armor_pierce", "attack_range", "windup", "cooldown", "kb_resist",
              "barricade_tiles", "hitbox", "plank_time", "coin_mult")
    for key, row in table.items():
        where = f"ENEMIES[{key!r}]"
        if not isinstance(row, dict):
            errors.append(f"{where} must be a dict of stats")
            continue
        missing = [f for f in fields if f not in row]
        if missing:
            errors.append(f"{where} is missing {', '.join(missing)}")
            continue
        for f in ("hp", "speed", "damage", "attack_range", "windup", "hitbox", "plank_time"):
            if not num(row[f], strict=True):
                errors.append(f"{where}['{f}'] must be a number > 0")
        if row["cooldown"] is not None and not num(row["cooldown"], strict=True):
            errors.append(f"{where}['cooldown'] must be None (no cooldown) or a number > 0")
        for f in ("armor_pierce", "kb_resist"):
            if not (num(row[f]) and row[f] <= 1):
                errors.append(f"{where}['{f}'] must be 0..1")
        if not num(row["coin_mult"]):
            errors.append(f"{where}['coin_mult'] must be a number >= 0")
        if row["barricade_tiles"] not in (1, 2) or isinstance(row["barricade_tiles"], bool):
            errors.append(f"{where}['barricade_tiles'] must be 1 or 2")
        elif num(row["hitbox"], strict=True) and row["hitbox"] >= row["barricade_tiles"]:
            errors.append(f"{where}['hitbox'] must be smaller than its barricade opening "
                          f"({row['barricade_tiles']} tiles, doc 03 §7 hitbox clearance)")
    return errors


UPGRADE_FIELDS = {"damage", "total", "magazine", "reserve", "heat_shots", "knockback", "battery", "unique", "double",
                  "speed_bonus", "stab", "pellets", "pierce", "fire_interval", "rear", "arc"}   # slice 27-28, 33 rows


def check_upgrades(key, w):
    """WEAPONS[key]["upgrades"] (doc 05 §6.2): 3 levels, each a dict of known fields; damage grows; magazines and totals
    are whole numbers; a gun's total is never below its magazine; heat guns change heat_shots, not ammo."""
    where = f"WEAPONS[{key!r}]['upgrades']"
    ups = w.get("upgrades")
    if not (isinstance(ups, tuple) and len(ups) == 3 and all(isinstance(u, dict) for u in ups)):
        return [f"{where} must be a tuple of 3 dicts (U1, U2, U3)"]
    errors = []
    level = dict(w)
    level["total"] = (w.get("magazine") or 0) + (w.get("reserve") or 0)
    last_damage = w["damage"]
    for i, u in enumerate(ups):
        at = f"{where}[{i}] (U{i + 1})"
        unknown = sorted(set(u) - UPGRADE_FIELDS)
        if unknown:
            errors.append(f"{at} has unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(UPGRADE_FIELDS))})")
        level.update(u)
        if not (isinstance(level["damage"], (int, float)) and level["damage"] >= last_damage):
            errors.append(f"{at}: damage must be a number >= the level before")
        last_damage = level["damage"]
        if i >= 1 and not isinstance(u.get("unique"), str):
            errors.append(f"{at} needs a 'unique' name (doc 05 §6.3)")
        if i == 0 and "unique" in u:
            errors.append(f"{at}: U1 is the general upgrade only (no 'unique')")
        ammo_kind = w.get("ammo", "mag")
        if w["type"] == "gun" and ammo_kind == "mag":
            for f in ("total", "magazine"):
                if not (isinstance(level[f], int) and not isinstance(level[f], bool) and level[f] >= 1):
                    errors.append(f"{at}: {f} must be a whole number >= 1")
            if isinstance(level["total"], int) and isinstance(level["magazine"], int) and level["total"] < level["magazine"]:
                errors.append(f"{at}: total ammo must be >= the magazine")
        elif w["type"] == "gun" and ammo_kind == "charges":
            if "total" in u or "magazine" in u:
                errors.append(f"{at}: charge weapons use 'reserve', not total / magazine")
            if not (isinstance(level["reserve"], int) and not isinstance(level["reserve"], bool) and level["reserve"] >= 1):
                errors.append(f"{at}: reserve charges must be a whole number >= 1")
        elif "total" in u or "magazine" in u or "reserve" in u:
            errors.append(f"{at}: only guns with a magazine or charges have total / magazine / reserve")
        if "heat_shots" in u and not (isinstance(u["heat_shots"], int) and u["heat_shots"] >= 1):
            errors.append(f"{at}: heat_shots must be a whole number >= 1")
        if "battery" in u and not (isinstance(u["battery"], int) and u["battery"] >= 1):
            errors.append(f"{at}: battery must be a whole number of kJ >= 1")
        if "pellets" in u and not (isinstance(u["pellets"], int) and u["pellets"] > w.get("pellets", 1)):
            errors.append(f"{at}: pellets must be a whole number above the base row's")
        if "pierce" in u and not (isinstance(u["pierce"], (int, float)) and u["pierce"] > w.get("pierce", 0)):
            errors.append(f"{at}: pierce must be above the base row's")
        if "fire_interval" in u and not (isinstance(u["fire_interval"], (int, float))
                                         and 0 < u["fire_interval"] < w.get("fire_interval", 0)):
            errors.append(f"{at}: fire_interval must be > 0 and faster than the base row's")
        if "rear" in u and not (isinstance(u["rear"], (int, float)) and not isinstance(u["rear"], bool) and u["rear"] > 0):
            errors.append(f"{at}: rear damage share must be a number > 0")
        if "arc" in u and not (isinstance(u["arc"], (int, float)) and not isinstance(u["arc"], bool)
                               and w.get("arc", 0) < u["arc"] <= 360):
            errors.append(f"{at}: arc must be > the base row's and <= 360 degrees")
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
            if w["shot"] not in ("hitscan", "pulse", "slime", "tech_charge", "boomerang"):
                errors.append(f"{where}['shot'] has unknown shot kind")
            if not num(w["fire_interval"], strict=True):
                errors.append(f"{where}['fire_interval'] must be a number > 0")
            ammo_kind = w.get("ammo", "mag")
            if ammo_kind not in ("mag", "heat", "charges", "none"):
                errors.append(f"{where}['ammo'] must be 'mag' (default), 'heat', 'charges' or 'none'")
            if ammo_kind == "heat":
                if w["magazine"] is not None or w["reserve"] is not None:
                    errors.append(f"{where}: a heat gun has magazine None and reserve None (no ammo, no reload)")
                if not (isinstance(w.get("heat_shots"), int) and not isinstance(w.get("heat_shots"), bool)
                        and w["heat_shots"] >= 1):
                    errors.append(f"{where}['heat_shots'] must be a whole number >= 1 (heat is stored as shots)")
                for field in ("cool_delay", "cool_rate", "overheat_lock"):
                    if not num(w.get(field), strict=field != "cool_delay"):
                        errors.append(f"{where}['{field}'] must be a number" + (" >= 0" if field == "cool_delay"
                                                                                 else " > 0"))
            elif ammo_kind == "charges":
                if w["magazine"] is not None:
                    errors.append(f"{where}: a charges gun has magazine None (no reload)")
                v = w["reserve"]
                if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
                    errors.append(f"{where}['reserve'] must be a whole number >= 1")
            elif ammo_kind == "none":
                if w["magazine"] is not None or w["reserve"] is not None:
                    errors.append(f"{where}: a no-ammo gun has magazine None and reserve None")
            else:
                for field in ("magazine", "reserve"):
                    v = w[field]
                    low = 1 if field == "magazine" else 0
                    if not (isinstance(v, int) and not isinstance(v, bool) and v >= low):
                        errors.append(f"{where}['{field}'] must be a whole number >= {low}")
            v = w["pierce"]
            if not (v == float("inf") or (isinstance(v, int) and not isinstance(v, bool) and v >= 0)):
                errors.append(f"{where}['pierce'] must be a whole number >= 0 or INF")
            for field in ("reload_time", "range"):
                if w[field] is not None and not num(w[field], strict=True):
                    errors.append(f"{where}['{field}'] must be None (the shared default) or a number > 0")
            if "pellets" in w or "spread_angle" in w:
                if not (isinstance(w.get("pellets"), int) and w["pellets"] >= 2):
                    errors.append(f"{where}['pellets'] must be a whole number >= 2 (with spread_angle)")
                if not (num(w.get("spread_angle"), strict=True) and w["spread_angle"] < 180):
                    errors.append(f"{where}['spread_angle'] must be 0..180 degrees (with pellets)")
            if "burst" in w or "burst_interval" in w:
                if not (isinstance(w.get("burst"), int) and w["burst"] >= 2):
                    errors.append(f"{where}['burst'] must be a whole number >= 2 (with burst_interval)")
                elif not num(w.get("burst_interval"), strict=True):
                    errors.append(f"{where}['burst_interval'] must be a number > 0 (with burst)")
                elif (w["burst"] - 1) * w["burst_interval"] >= w["fire_interval"]:
                    errors.append(f"{where}: a burst ((burst - 1) x burst_interval) must end before fire_interval")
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
            if "battery" in w:
                if not (isinstance(w["battery"], int) and not isinstance(w["battery"], bool) and w["battery"] >= 1):
                    errors.append(f"{where}['battery'] must be a whole number of kJ >= 1 (1 per swing)")
                for field in ("hilt_damage", "hilt_cooldown"):
                    if not num(w.get(field), strict=True):
                        errors.append(f"{where}['{field}'] must be a number > 0 (the empty-battery hilt bash)")
        errors.extend(check_upgrades(key, w))
    return errors


def check_bosses():
    """BOSSES (doc 04 §9.1), BOSS_RIGS and the "no spiders after round 10" rule. Returns error strings."""
    errors = []

    def need(cond, msg):
        if not cond:
            errors.append(msg)

    def num(v, low=0.0, strict=True):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        return ok and (v > low if strict else v >= low)

    def whole(v, low):
        return isinstance(v, int) and not isinstance(v, bool) and v >= low

    g = globals()
    for name in ("BOSS_LOCKIN_DEPTH", "BOSS_PHASE_INVULN", "BOSS_DROP_DISTANCE", "BOSS_DEATH_TIME",
                 "BOSS_GATE_RETRY_LOG", "HP_LOCK_FLASH_TIME", "BROOD_EGG_SIZE", "BROOD_BURST_TIME",
                 "BOSS_BAR_TRAIL_TIME"):
        need(num(g.get(name)), f"{name} must be a number > 0")
    need(num(BOSS_SEPARATION_SCALE, strict=False) and BOSS_SEPARATION_SCALE <= 1, "BOSS_SEPARATION_SCALE must be 0..1")
    for name in ("BOSS_FIELD_CLEARANCE", "BOSS_FIELD_ROOT_SEARCH", "NO_SPIDERS_AFTER", "QUEEN_THREAD_PX",
                 "QUEEN_SHADOW_STEPS", "BROOD_EGG_STEPS", "BROOD_BURST_SHARDS", "FONT_SIZE_BOSS_NAME", "BOSS_BAR_Y"):
        need(whole(g.get(name), 1), f"{name} must be a whole number >= 1")
    for name in ("QUEEN_SHADOW_ALPHA", "BOSS_BAR_ALPHA"):
        need(whole(g.get(name), 0) and g[name] <= 255, f"{name} must be a whole number 0-255")
    need(isinstance(BOSS_BAR_SIZE, tuple) and len(BOSS_BAR_SIZE) == 2 and all(whole(c, 1) for c in BOSS_BAR_SIZE),
         "BOSS_BAR_SIZE must be (w, h) px")
    need(isinstance(BROOD_EGG_GROW, tuple) and len(BROOD_EGG_GROW) == 2 and all(num(c) for c in BROOD_EGG_GROW),
         "BROOD_EGG_GROW must be (start scale, burst scale)")
    need(isinstance(QUEEN_SUMMON_GLOW, tuple) and len(QUEEN_SUMMON_GLOW) == 2 and num(QUEEN_SUMMON_GLOW[0]),
         "QUEEN_SUMMON_GLOW must be (radius tiles, (r, g, b))")
    need(isinstance(SPIDER_KEYS, tuple) and all(k in ENEMIES for k in SPIDER_KEYS), "SPIDER_KEYS must be creature keys")
    if not isinstance(BOSSES, dict):
        return errors + ["BOSSES must be a dict of boss key -> stats"]
    fields = {"hp", "damage_mult", "speed", "hitbox", "kb_resist", "coin_mult", "armor_pierce", "phases",
              "max_ammo_phase", "web", "bite", "keep", "hug", "ranged_brood", "strafe_flip", "brood", "land_at"}
    for key, b in BOSSES.items():
        where = f"BOSSES[{key!r}]"
        need(key in ROUND_BOSSES, f"{where}: not one of ROUND_BOSSES")
        if not (isinstance(b, dict) and set(b) == fields):
            errors.append(f"{where} needs exactly: {', '.join(sorted(fields))}")
            continue
        for f in ("hp", "damage_mult"):
            need(isinstance(b[f], dict) and set(b[f]) == {"easy", "hard"} and all(num(v) for v in b[f].values()),
                 f"{where}[{f!r}] must be easy / hard numbers > 0")
        for f in ("speed", "hitbox", "hug", "strafe_flip", "land_at"):
            need(num(b[f]), f"{where}[{f!r}] must be a number > 0")
        need(num(b["hitbox"]) and b["hitbox"] <= 2 * BOSS_FIELD_CLEARANCE - 1,
             f"{where}: hitbox must fit the big-body field's free box (<= {2 * BOSS_FIELD_CLEARANCE - 1} tiles)")
        need(num(b["land_at"]) and b["land_at"] < BOSS_PHASE_INVULN, f"{where}: land_at must be < BOSS_PHASE_INVULN")
        for f in ("kb_resist", "armor_pierce"):
            need(num(b[f], strict=False) and b[f] <= 1, f"{where}[{f!r}] must be 0..1")
        need(num(b["coin_mult"], strict=False), f"{where}['coin_mult'] must be a number >= 0")
        ph = b["phases"]
        need(isinstance(ph, tuple) and len(ph) >= 1 and ph[0] == 1.0 and all(num(v) for v in ph)
             and all(ph[i] > ph[i + 1] for i in range(len(ph) - 1)),
             f"{where}['phases'] must start at 1.0 and go down (HP fractions > 0)")
        need(whole(b["max_ammo_phase"], 1) and isinstance(ph, tuple) and b["max_ammo_phase"] <= len(ph),
             f"{where}['max_ammo_phase'] must be a phase number")
        web, bite = b["web"], b["bite"]
        web_fields = {"damage", "range", "cooldown", "windup", "speed", "max_dist", "slow", "slow_time"}
        need(isinstance(web, dict) and set(web) == web_fields and all(num(v) for v in web.values()) and web["slow"] <= 1,
             f"{where}['web'] needs {', '.join(sorted(web_fields))} (numbers > 0, slow up to 1)")
        need(isinstance(bite, dict) and set(bite) == {"damage", "range", "windup", "cooldown"}
             and all(num(v) for v in bite.values()), f"{where}['bite'] needs damage, range, windup, cooldown (> 0)")
        k = b["keep"]
        need(isinstance(k, tuple) and len(k) == 2 and all(num(v) for v in k) and k[0] < k[1],
             f"{where}['keep'] must be (near, far) tiles, near < far")
        need(whole(b["ranged_brood"], 0), f"{where}['ranged_brood'] must be a whole number >= 0")
        br = b["brood"]
        br_fields = {"ring", "ring_max", "min_player", "spacing", "egg_time", "egg_stagger"}
        if not (isinstance(br, dict) and set(br) == br_fields):
            errors.append(f"{where}['brood'] needs {', '.join(sorted(br_fields))}")
            continue
        r = br["ring"]
        need(isinstance(r, tuple) and len(r) == 2 and all(num(v) for v in r) and r[0] < r[1] <= br["ring_max"],
             f"{where}['brood']['ring'] must be (near, far) with far <= ring_max")
        for f in ("min_player", "spacing", "egg_time"):
            need(num(br[f]), f"{where}['brood'][{f!r}] must be a number > 0")
        need(num(br["egg_stagger"], strict=False), f"{where}['brood']['egg_stagger'] must be a number >= 0")
    rigs = g.get("BOSS_RIGS")
    need(isinstance(rigs, dict) and all(k in BOSSES for k in rigs), "BOSS_RIGS keys must be BOSSES keys")
    for key, rig in (rigs.items() if isinstance(rigs, dict) else ()):
        for f in ("abdomen", "head", "eyes", "leg", "egg", "shadow"):
            need(isinstance(rig.get(f), tuple) and len(rig[f]) == 2 and all(num(c) for c in rig[f]),
                 f"BOSS_RIGS[{key!r}][{f!r}] must be (length, width) > 0 in tiles")
        need(isinstance(rig.get("hips"), tuple) and len(rig["hips"]) == 4, f"BOSS_RIGS[{key!r}]['hips'] must be 4 points")
        need(isinstance(rig.get("leg_angles"), tuple) and len(rig["leg_angles"]) == 4,
             f"BOSS_RIGS[{key!r}]['leg_angles'] must be 4 degrees")
        need(whole(rig.get("pulse_steps"), 1), f"BOSS_RIGS[{key!r}]['pulse_steps'] must be a whole number >= 1")
        for f in ("stride", "stride_melee", "drop_height"):
            need(num(rig.get(f)), f"BOSS_RIGS[{key!r}][{f!r}] must be a number > 0")
    rounds = g.get("ROUNDS")
    if isinstance(rounds, dict):
        for n in sorted(k for k in rounds if isinstance(k, int)):
            rd = rounds[n]
            if n <= NO_SPIDERS_AFTER or not isinstance(rd, dict):
                continue
            tables = []
            for f in ("counts", "custom_waves", "boss_waves"):
                v = rd.get(f)
                if isinstance(v, dict):
                    for d in v.values():
                        tables += d if isinstance(d, list) else [d]
            bad = sorted({k for t in tables if isinstance(t, dict) for k, c in t.items() if k in SPIDER_KEYS and c})
            need(not bad, f"round {n}: spiders never spawn after round {NO_SPIDERS_AFTER} (doc 04 §9.1), "
                          f"but it names {', '.join(bad)} (use baby_zombie)")
    return errors
