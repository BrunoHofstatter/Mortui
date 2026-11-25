"""Dev data: dev keys (doc 13 §4). Scenarios (SCENARIOS) arrive in slice 2.

Loaded by path (mortui/core/loader.py), like balance.py. In the exe it sits next to Mortui.exe as plain
text, so key bindings can be changed without rebuilding. `reload scenarios` reads it again.

DEV_KEYS: key name -> command line (any console command line, `;` allowed).
Key names are pygame / SDL key names ("F5", "Page Up", "K"); add "shift+" / "ctrl+" / "alt+" in front
for a modifier. `~` and F1 always open the console and can't be rebound.
Keys of later slices (added with their features): F2 performance, F3 hitboxes, F9 reset the scenario,
F10 hide all diagnostics, F12 screenshot.
"""

DEV_KEYS = {
    "F4": "panels",                 # panels on / off
    "F5": "reload balance",
    "F6": "timescale next",         # 1x -> 0.25x -> 0.1x -> 1x
    "F7": "freeze",
    "F8": "step",                   # one tick while frozen
}
