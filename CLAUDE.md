# Mortui — rules for every thread

## Start here
- The plan is design/14-implementation-plan.md. Read §0 (status), §1–§3 and your slice. Read only the design
  sections your slice lists. Nice-to-have slices: expand your row into the full template first.
  Update your status line at the end.
- Python is `py` (3.14). Run the game: `py main.py` · test mode: `py main.py --test [--scenario <id>]`
  · checks: `py -m dev.check` (slices 0–1: `py -m pytest -q`) · exe: `py tools/build_exe.py`.
- Headless check: `py main.py --test --scenario <id> --run <s> --shots <t> --quit --hidden` (look at the PNGs).

## Code rules
- Logic never draws. Systems change World state and emit events; renderer, UI, audio and the dev log only read.
- Objects expose look, state, state_time, facing, position, hitbox, debug_info().
- No numbers in code: every value lives in balance.py (visual ones in VISUALS). Always `import balance` and read
  `balance.X`, never `from balance import X`. Values copied at creation need a refresh hook.
- No player-facing text in code: it comes from mortui/data/texts.py (12b).
- One game clock (stops when paused); power tasks use the task clock. Never pygame.time.get_ticks() for gameplay.
- No global `random`: use the named rng streams. Sort candidates by a stable id before drawing.
- Every action goes through the system's plain function; input, menus, commands, scenarios and presentation call
  the same one. Test mode never has its own copy of a rule.
- Every feature ships with: commands, panel / inspector state, an overlay if it has geometry, log events, a scenario
  for edge cases, a load check + dev/validate.py check for its data, audio.play hooks. Pure logic gets pytest tests
  (no pygame in pure modules).
- Doors, gates and plank rows are `#` in the map file: always ask world/mapstate.py what a tile is now.
  Room membership comes from the tile → rooms table, never the raw tile letter.
- Content not built yet uses its stand-in (plan §2.6). Never reference missing code.
- Placeholders are made in the same slice: SVGs (plain shapes, fills, strokes, gradients; no filters, masks, text;
  write gradient coordinates as percentages: nanosvg draws `x2="1"` horizontal gradients flat),
  part rigs moved by code, pygame.draw effects, placeholder sounds from tools/make_sounds.py.

## Performance rules
- Map in pre-baked 32×32-tile chunks; draw only chunks on screen. Changes are drawn on top, never re-baked in play.
- Spatial hash for creature/creature and shot/creature checks. Never all pairs.
- convert()/convert_alpha() on load; never load or rasterize during play. fblits for sprites.
- Cache rotations (5° steps) and rendered text. Lighting and room darkness through 32-bit BLEND_MULT overlays,
  never per-pixel Python loops.
- Flow fields: per tile, budgeted per frame, double-buffered, tagged with root tile + map revision.
  Check F2 / perf_fullmap after anything that adds creatures, fields or effects.

## Build
- balance.py, dev/ and rounds_list.py live next to Mortui.exe and are excluded from the frozen bundle.
- The exe has no stdout: never rely on print; use the event log.

## Git
- Straight on main, small commits, each one runnable. Message: `slice N: <what>`.
- Never commit dev/logs, dev/screens, save.json, dist/, build/.

## End of slice
checks green · Done-when list true · user checked it · exe rebuilt if a new asset type / data file came in ·
status line updated · committed.
