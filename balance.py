"""Mortui — every tweakable number in the game.

Rules (CLAUDE.md, doc 00 §3):
- Game code always does `import balance` and reads `balance.X`. Never `from balance import X`.
- This file is loaded by path (mortui/core/loader.py). F5 in test mode reloads it: the new file is
  loaded on the side, `load_checks()` runs, and only if it passes are the values copied in.
- In the exe this file sits next to Mortui.exe as plain text, so it can be edited without rebuilding.
- Keep it plain Python: builtins and `os` only (the exe has no extra modules for this file).

Sections: VISUALS · CAMERA · MAP · ROUNDS · DEV · SAVE · load checks.
More sections (PLAYER, KNIFE, ARMOR, WEAPONS, ENEMIES, ...) arrive with their slices.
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
OVERLAY_LABEL_ALPHA = 170               # 0-255, dark box behind object labels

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
CAMERA_ZOOM_MIN = 0.25          # `cam zoom` limits (test mode: zoom out to see a whole flow field)
CAMERA_ZOOM_MAX = 2.0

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
DEV_PANELS_DEFAULT = ("clock",) # panels shown at start (F4 hides / shows them all)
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
                 "TEST_MARKER_TILES", "DEV_LOG_TAIL", "DEV_BUG_LOG_LINES", "DEV_RELOAD_SHOW_NAMES",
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
    need(isinstance(TEST_MARKER_LOOK, str) and TEST_MARKER_LOOK, "TEST_MARKER_LOOK must be a look key")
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
    for name in RESTART_ONLY + NEEDS_MAP_RELOAD:
        need(name in g, f"reload rules name unknown value {name!r}")
    need(isinstance(ROUNDS, dict) and len(ROUNDS) > 0,
         "ROUNDS not found (design/04-rounds-list.py, or rounds_list.py next to the exe)")
    return errors
