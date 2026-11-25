"""Mortui — every tweakable number in the game.

Rules (CLAUDE.md, doc 00 §3):
- Game code always does `import balance` and reads `balance.X`. Never `from balance import X`.
- This file is loaded by path (mortui/core/loader.py). F5 in test mode reloads it: the new file is
  loaded on the side, `load_checks()` runs, and only if it passes are the values copied in.
- In the exe this file sits next to Mortui.exe as plain text, so it can be edited without rebuilding.
- Keep it plain Python: builtins and `os` only (the exe has no extra modules for this file).

Sections: VISUALS · CAMERA · MAP · ROUNDS · DEV · load checks.
More sections (PLAYER, KNIFE, ARMOR, WEAPONS, ENEMIES, ...) arrive with their slices.
"""

import os

# ==================================================================================================
# VISUALS  (doc 12 A2, A8, B6)
# ==================================================================================================
SCREEN_W = 1280                 # internal surface width (px)
SCREEN_H = 720                  # internal surface height (px)
WINDOW_SCALING = "sdl"          # "sdl" = pygame.SCALED (GPU letterbox) · "manual" = fallback (render/screen.py)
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

# Look chain (render/assets.py): SVGs are rasterized at hitbox size x this
SVG_SCALE = 1.0
SHAPE_FALLBACK_COLOR = (200, 0, 200)    # labeled shape when a look has no PNG/SVG (loud on purpose)

# Slice 0 test marker: the test SVG drawn at the player start
TEST_MARKER_LOOK = "test_marker"
TEST_MARKER_TILES = 2

# ==================================================================================================
# CAMERA  (doc 01 §9)
# ==================================================================================================
CAMERA_FREE_SPEED = 40.0        # tiles / s, free camera in the sandbox (WASD / arrows)
CAMERA_FREE_FAST_MULT = 3.0     # x speed while Shift is held
CAMERA_LOOKAHEAD = 0.15         # TBD (slice 3): lean toward the mouse, fraction of its offset from center
CAMERA_SMOOTHING = 8.0          # TBD (slice 3): follow speed, 1/s (frame-rate independent)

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
DEV_MESSAGE_TIME = 6.0          # s a dev message (e.g. the F5 result) stays on screen
DEV_FPS_SMOOTHING = 0.1         # FPS counter: weight of the newest frame


# ==================================================================================================
# Load checks — run at start and on every reload. Return a list of error strings (empty = OK).
# ==================================================================================================
def load_checks():
    errors = []

    def need(cond, msg):
        if not cond:
            errors.append(msg)

    need(SCREEN_W > 0 and SCREEN_H > 0 and SCREEN_W * 9 == SCREEN_H * 16, "SCREEN_W x SCREEN_H must be 16:9")
    need(WINDOW_SCALING in ("sdl", "manual"), "WINDOW_SCALING must be 'sdl' or 'manual'")
    need(FPS_CAP > 0, "FPS_CAP must be > 0")
    need(TILE_PX > 0, "TILE_PX must be > 0")
    need(CHUNK_TILES > 0, "CHUNK_TILES must be > 0")
    need(0 <= ROOM_TINT_STRENGTH <= 1, "ROOM_TINT_STRENGTH must be 0..1")
    for name, s in ROOM_TINT_STRENGTH_OVERRIDE.items():
        need(0 <= s <= 1, f"ROOM_TINT_STRENGTH_OVERRIDE[{name!r}] must be 0..1")
        need(name in ROOM_TINTS, f"ROOM_TINT_STRENGTH_OVERRIDE names unknown room {name!r}")
    for name, rgb in ROOM_TINTS.items():
        need(len(rgb) == 3 and all(0 <= c <= 255 for c in rgb), f"ROOM_TINTS[{name!r}] is not an RGB color")
    need(set(FONT_FILES) == {"title", "message", "ui"}, "FONT_FILES needs exactly title, message, ui")
    need(0 <= OBSTACLE_TALL_DARKEN <= 1 and 0 <= OBSTACLE_LOW_LIGHTEN <= 1, "obstacle shading must be 0..1")
    need(SVG_SCALE > 0, "SVG_SCALE must be > 0")
    need(CAMERA_FREE_SPEED > 0, "CAMERA_FREE_SPEED must be > 0")
    need(CAMERA_FREE_FAST_MULT >= 1, "CAMERA_FREE_FAST_MULT must be >= 1")
    need(0 < DT_CAP <= 0.25, "DT_CAP must be in (0, 0.25]")
    need(0 < DEV_TIMESCALE_MIN <= 1 <= DEV_TIMESCALE_MAX, "timescale limits must surround 1")
    need(isinstance(ROUNDS, dict) and len(ROUNDS) > 0,
         "ROUNDS not found (design/04-rounds-list.py, or rounds_list.py next to the exe)")
    return errors
