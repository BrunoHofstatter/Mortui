# Mortui — Implementation Plan Review (Neon)

Ranked list of concrete problems in `design/14-implementation-plan.md`, most important first.

---

### 1. Flow-field performance plan fails on the full map, Slice 4 measures only 6% of it, and the `numpy` fallback is invalid
- **Problem:** A bare flat-array Python `deque` BFS over all 24,806 walkable tiles of `maps/mansion_final` already takes ~19 ms on this machine (before flow vectors, dynamic doors, Dial's bucket queue, or flying/big-body fields), exceeding the `< 6 ms` budget and a 16.7 ms frame. Worse, Slice 4 profiles `cap26` when doors don't exist yet (Music Room only = 1,519 tiles, ~1.1 ms), and the first fallback (`numpy`) does not accelerate sequential BFS or Dial's queue.
- **Where:** §2.7 (Flow fields), Slice 4 (Done when), §7 R1 (mirrors doc 00 §3).
- **Why it matters:** Slice 4 will report a false green light (~1 ms), hiding a severe frame-rate cliff until late game (all 11 rooms unlocked + Bats flying field + boss big-body field = 35–50 ms per player tile change). Time-slicing "over 2–3 frames" still burns 8–15 ms/frame on pathfinding alone, blowing 60 FPS during heavy rounds (`bats_deadend_r13h`, `r18_build`), and reaching for `numpy` wastes a slice on a dead end.
- **Fix:** (1) In Slice 4, add a full-map BFS benchmark (all doors open, ~24.8k tiles) to pytest / F2 testing instead of relying on Music-Room-only `cap26`. (2) Replace "over 2–3 frames" with a **fixed per-frame node/time budget** (e.g., ~2,500 tiles or 2 ms/frame) plus double-buffering (never abort an in-progress rebuild; queue at most 1 pending rebuild when the player moves). (3) Replace the `numpy` fallback with a **local 1×1 tile window around the player + 2×2 coarse grid (or room-portal graph) outside it** if profiling still lags.

---

### 2. Room darkness masks and creature visibility black out furniture/walls and hide creatures inside barricades
- **Problem:** In `maps/mansion_final.txt`, barricade closet tiles are `'.'` (empty space), barricade planks and doors are `'#'`, and furniture tiles are `'O'`/`'+'` — none have room letters (`a`–`k`), so `MapData.rooms_at()` returns `set()` for all of them. Building the tile-resolution darkness map from room floor tiles and checking creature visibility via `rooms_at()` blacks out furniture/walls and makes creatures inside barricades invisible.
- **Where:** §2.3 (Room darkness + lighting), Slice 7 (Doors, armor & room visibility); conflicts with `maps/mansion_final.txt`, `mortui/mapdata.py`, and doc 12 §A7.
- **Why it matters:** Every piece of furniture (`O`/`+`), wall (`#`), and barricade closet will render as a pitch-black cutout inside a lit room (with `smoothscale` bleeding dark halos ~10 px onto adjacent floors). Worse, creatures breaking planks inside a barricade closet sit on `'.'` tiles and will vanish completely, breaking melee-through-barricade combat and visual readability from Slice 7 onward.
- **Fix:** At map load, build each room's visibility mask from: (1) its `a`–`k` floor tiles, (2) enclosed/adjacent `O` and `+` obstacle tiles, (3) bordering `#` wall tiles and open door/gate tiles, and (4) the plank + closet tiles of barricades with `object_room(b) == room`. For creature visibility, use the barricade's room while a creature is inside a closet instead of `rooms_at(x, y)`.

---

### 3. PyInstaller exe will silently ignore external `balance.py`/`dev/` edits, crash on `--windowed` stdout, and conflict with `--test only` for Presentation mode
- **Problem:** Three build/architecture traps collide in the `.exe`: (1) `import balance` causes PyInstaller to freeze `balance.py` inside the exe so edits to the external copy next to `Mortui.exe` are ignored; (2) `--windowed` ("no console window") sets `sys.stdout`/`sys.stderr` to `None` on Windows, crashing `print()` in startup checks / `--test` / `--smoke`; (3) §2.1 puts commands, scenarios, and overlays under `Dev (--test only)`, yet Presentation mode runs **without `--test`** from the main menu and needs scenarios, commands, the `flow` overlay, `art` toggle, and behind-the-scenes console (doc 00 §17).
- **Where:** §2.1, §2.5, Slice 0, Slice 22, Slice 23, §7 R3 (conflicts with doc 00 §17, doc 13 §1 & §15).
- **Why it matters:** Editing `balance.py` or `dev/presentation.py` the night before the class presentation will silently do nothing in `Mortui.exe`; launching `Mortui.exe --test` or printing warnings can crash on `NoneType.write`; and gating `mortui/devmode/*` on `--test` will break Presentation mode in the shipped exe.
- **Fix:** (1) In `tools/build_exe.py`, exclude `balance` and `dev` (`--exclude-module balance --exclude-module dev`), bootstrap `balance.py` into `sys.modules["balance"]` from `paths.exe_dir()` in `main.py` before any `mortui.*` import, and test editing `balance.py` next to `Mortui.exe` in Slice 0's Done when. (2) At startup, if `sys.stdout is None` or `sys.stderr is None`, redirect them to a log file (or `os.devnull`). (3) In §2.1, separate shared engine hooks (`core/commands.py`, scenario loader, overlay renderer, `art` mode — active in both `--test` and Presentation) from test-mode-only UI/keys (F1–F12 hotkeys, watermark, in-memory save).

---

### 4. Lucky Chest in Slice 13 breaks with only 3 built chest weapons
- **Problem:** Slice 13 builds the Lucky Chest when only 3 chest weapons exist (Shotgun, Sniper, Rifle; Pistol and Knife aren't in the pool), yet its Done when and How to check require all 4 options (Normal, Eliminate 3, Pick 3, Exact) to work and test taking/disposing across 3 uses.
- **Where:** Slice 13 (Lucky chest + Shotgun, Sniper, Rifle), §2.6 (Stand-ins); conflicts with doc 06 §1–§3.
- **Why it matters:** With 3 weapons in the pool, **Eliminate 3** leaves 0 weapons to roll. Once the player owns 1 chest gun, only 2 remain so **Pick 3** and **Eliminate 3** cannot select 3 weapons; once 2 guns are owned, only 1 remains so the hidden "no repeat" rule empties the pool on Normal roll. The UI and roll logic will either dead-end or crash during Slice 13's own check.
- **Fix:** Build the 8 ★ chest weapons before the Lucky Chest (e.g., build Shotgun/Sniper/Rifle + Rainbow/Ray Gun/Laser/Hammer/Saber first, tested in `lane`, then build the Lucky Chest + centered menu framework when all 8 weapons exist). Still document explicit small-pool guards (skip no-repeat when `len(pool) <= 1`; clamp/disable Eliminate and Pick when `len(pool) <= 3`) for late-game edge cases with `+1 Weapon Slot`.

---

### 5. Big-body boss flow field stalls whenever the player hugs a wall or obstacle
- **Problem:** Limiting the big-body BFS to tiles with clearance ≥ 2 and starting from the player's tile produces an empty flow field whenever the player stands on a `clearance == 1` tile (adjacent to any wall, pillar, or furniture). The plan also omits the clearance metric (Manhattan vs Chebyshev).
- **Where:** §2.7 (Big-body field), Slice 19 (Round 10 boss), Slice 34 (Round 20 blob).
- **Why it matters:** Players constantly hug walls and pillars while kiting in the Ballroom or Alchemy Lab; an empty BFS freezes the Spider Queen and Cobalt Cell in place. Using Manhattan clearance ≥ 2 also leaves diagonal pinch points where a 2.5-tile circle still wedges, whereas Chebyshev clearance ≥ 2 (3×3 walkable neighborhood) fits a 2.5-tile boss cleanly and keeps all 11 rooms including the 3-wide Alchemy tunnel connected (verified on `mansion_final`).
- **Fix:** Specify **Chebyshev clearance ≥ 2** (3×3 walkable box) for the clearance map, and seed the big-body BFS from the **nearest `clearance >= 2` tile** to the player (or expand out from the player's tile until reaching `clearance >= 2`, then restrict to `clearance >= 2`). Add a pytest test in Slice 19 with the player flush against a wall/pillar.

---

### 6. Multiple slices are too large for one AI thread (especially Slices 1 and 10) and Slice 10 omits map-editor/prop-group edge cases
- **Problem:** Several slices pack far more than §1's limit ("1–3 systems, 1,000–2,000 lines") into a single thread: Slice 1 builds ~15 subsystems across 18+ files; Slice 10 modifies `mapdata.py` + the 2,075-line `map_editor.py`, auto-tags 55 props in `mansion_final.json`, draws ~25 prop kinds + 11 floor materials, AND builds base lighting/`BLEND_MULT` + `tour`; Slices 13, 28, 29, and 33 each combine multiple heavy UI/gameplay systems. In addition, `mansion_final.txt` has 3 mixed `O`+`+` touching props (Piano, Fountain, Canopy Bed), and `map_editor.py`'s `copy_room()` uses `object_room()` which returns `None` on `O`/`+` tiles.
- **Where:** §6 — Slices 1, 10, 13, 28, 29, 33; `mortui/mapdata.py` and `map_editor.py`.
- **Why it matters:** Oversized slices run out of context before user playtesting and bug fixes finish, leaving broken foundations in Slices 1 and 10. Without specifying whether prop flood-fill merges or splits `O` and `+` (for Piano/Fountain/Bed) and updating `object_room()` for `prop`, Slice 10 will mis-draw those 3 centerpiece props and break `copy_room()` in the editor.
- **Fix:** Split up front:
  - **Slice 1 → 1a** (clocks, pause owners, input router, RNG, event bus, command registry, console) and **1b** (scenarios, F9/F10/F12, automation `--run/--shots/--smoke/--hidden`, bug record, overlays/panels, `reload map/assets`, `dev.validate`, `dev.check`).
  - **Slice 10 → 10a** (`prop` object in `mapdata.py` including `object_room()` support for `O`/`+` tiles, `map_editor.py` UI, explicit rule for the 3 mixed `O`/`+` props, tagging `mansion_final.json`, prop drawings) and **10b** (11 floor materials, base lighting + `BLEND_MULT` lightmap, Alchemy circuits, `tour`).
  - Split Slice 13 (per item #4), and split Slices 28, 29, and 33 (one complex weapon or 1–2 tasks per slice).

---

### 7. Stand-in boss rounds crash on `wave_interval: None`, Victory ("Vicisti") is missing from the ★ build, and Slice 6's rounds 1–20 check is untestable as written
- **Problem:** (1) In `04-rounds-list.py`, Rounds 10 and 20 have `'wave_interval': None`, yet §2.6 runs stand-in Round 10 as normal waves and stand-in Round 20 *"on a timer"* without defining a fallback interval. (2) §2.6 says killing everything on Round 20 wins, yet Slice 8 only builds Death → Stats (`screen death|stats|menu`) and defers Victory (*"Vicisti"*) to nice-to-have Slice 35. (3) Slice 6's Done when says *"rounds 1–20 run to the end with stand-ins at 4× timescale without errors (`--smoke` + a long `--run`)"*, which cannot happen because `--run` does not kill enemies.
- **Where:** §2.6, Slice 6 (Done when), Slice 8 (Adds, Test mode), Slice 35; conflicts with `04-rounds-list.py`, doc 12 §D2, doc 13 §13.13.
- **Why it matters:** Playing to Round 10 (before Slice 19) or Round 20 (before Slice 34) crashes with `TypeError` comparing `None` to elapsed time; beating Round 20 in Submission Build 1 (Slice 23 ★) has no Victory screen; and the Slice 6 thread cannot actually execute its stated Done-when check.
- **Fix:** (1) Add `balance.STANDIN_BOSS_WAVE_INTERVAL` (e.g., `20.0`) used when a stand-in boss round has `wave_interval is None`. (2) Move Victory (*"Vicisti"*, same screen as Death with gold title per doc 12 §D2) and `screen victory` into **Slice 8 ★**. (3) Change Slice 6's rounds 1–20 check to a **pytest simulation** stepping the real round director/spawner through all 20 rounds on Easy & Hard, plus `--smoke` on `r1_basic` and `cap26`.

---

### 8. Map chunk size `512 × 512 px = 25.6 tiles` is not tile-aligned
- **Problem:** At 20 px per tile (doc 12 §A2), a 512×512 px chunk spans 25.6 × 25.6 tiles, splitting tiles across chunk edges.
- **Where:** §2.3 (Window & drawing), Slice 0.
- **Why it matters:** Every 26th tile straddles two chunks (up to four at corners), breaking simple `tx // chunk_tiles` indexing, complicating prop/shadow/floor baking, and risking sub-pixel seams when `cam zoom` scales chunks.
- **Fix:** Make chunk size an integer multiple of 20 px — e.g., **32 × 32 tiles = 640 × 640 px** (or 25 × 25 tiles = 500 × 500 px) — configured in `balance.VISUALS`.

---

### 9. Unbuilt U2/U3 upgrades in Submission Build 1 (★) display fake unique effects and charge full price
- **Problem:** Slice 18 builds the Upgrade Machine and `12b §2` upgrade descriptions for all weapons, while deferring the unique U2/U3 effects of 8 of the 10 ★ weapons (Shotgun, Sniper, Rifle, Rainbow, Ray Gun, Laser, Hammer, Saber) to nice-to-have Slices 24–25.
- **Where:** §2.6 (Stand-ins), Slice 18 (Upgrade Machine), Slices 24–25; conflicts with doc 10 §2, doc 12b §2.
- **Why it matters:** In Submission Build 1 (Slice 23 ★), a player or teacher upgrading any lucky-chest weapon reads a real description (*"Headshots..."*, *"Rear shot..."*), pays up to 3,775 coins, and gets only the general stat bump while the advertised unique ability does nothing.
- **Fix:** Have the Upgrade Machine check whether a weapon's U2/U3 unique handler is registered; if not, display **general-upgrade-only text** (e.g., *"Hits harder, bigger magazine."*) instead of the unbuilt `12b §2` line and log `stand-in upgrade`. (Alternatively, promote Slices 24–25 to ★ if upgraded chest weapons are showcased in class.)

---

### 10. Slice dependency and ordering errors across Slices 11, 12, 16, 17–18, and the alternate order on line 492
- **Problem:** Five cross-slice dependency slips:
  1. **Slice 17** implements **Slow Bullets** (enemy slow using doc 05 §2's shared rule), but **Slice 18** is where the shared creature status system (`systems/status.py`) is built.
  2. **Slice 16** implements the **Round 8 Rota Fortunae rumor** (doc 10 §5, also missing from Slice 16's Read list) four slices before Rota Fortunae exists (Slice 20).
  3. **Slice 11**'s Done when claims *"rounds 3–6 play with real creatures"*, but Round 4 spawns `bomb_skeleton` (Slice 12).
  4. **Slice 12**'s `bombers` scenario (doc 13 §14) tests Knife, Hammer, and Red Light Saber, but Hammer and Saber aren't built until Slice 14.
  5. **Line 492**'s tight-deadline order schedules **Slice 30** (`Hard perks`, scenario `slot_swap`) before **Slices 28–29**, even though `slot_swap` (doc 13 §14) requires Tech Charge and Boomerang from Slice 29.
- **Where:** Slices 11, 12, 14, 16, 17, 18, 20, 30, and §6 line 492 (vs `04-rounds-list.py`, doc 05 §2, doc 10 §5, doc 13 §14).
- **Why it matters:** Slice 17 has to invent a throwaway enemy slow that Slice 18 rewrites; Slices 16–19 tell players to gamble in an empty Alchemy Lab; Slice 11/12/30 Done-when checks fail against unbuilt content.
- **Fix:** Add enemy slow to `systems/status.py` in **Slice 17** (extend with stun/DoT in Slice 18); move the Round 8 rumor to **Slice 20** (with `doc 10 §5` in its Read list); fix Slice 11's Done when to exclude Round 4's stand-in bomber and note expanding `bombers` in Slice 14; put `28–29` before `30` in line 492 (or explicitly trim `slot_swap` until Slice 29).

---

### 11. Required commands, data files, lighting sources, and headless audio setup are unassigned to any slice
- **Problem:** Several design-required pieces are listed in §3 or the design docs but never assigned to a slice:
  - **Commands:** `reload map` (promised by Slice 0 for Slice 1 and required in Slice 10's How to check), `reload assets` (doc 13 §9), `window <w> <h>` (doc 13 §13.12 — note that with `pygame.SCALED`, calling `set_mode((w, h), SCALED)` changes logical resolution instead of window size; it requires `pygame._sdl2.video.Window.from_display_module().size = (w, h)`), `typing browse` (doc 13 §13.9), `hints on|off` (doc 13 §13.13).
  - **Files & scenarios:** `mortui/data/texts.py` (never created in any slice, so threads will hardcode `12b` strings and break `text browse` in Slice 36), `tools/income_report.py` (listed in §3 and referenced in Slice 37, never created), and `stress150` (doc 13 §14, referenced in R2).
  - **Lighting data:** Slice 10 draws lamps, candles, chandeliers (doc 12 §A6/§B7) and Alchemy Lab's power-on glowing amber floor circuits (doc 12 §B6, `tour`), but `maps/mansion_final.json` has **no light-source objects**, and static-baked chunks can't turn Alchemy circuits on when power flips.
  - **Headless audio & placeholder SFX:** Slice 9 adds `audio.py` and `assets/sounds/*` without setting `SDL_AUDIODRIVER=dummy` under `--hidden` (or guarding `pygame.mixer.init()` failures) and without saying how an AI thread produces placeholder `.wav` files offline.
- **Where:** §3, Slices 1, 5/7, 6, 9, 10, 12, 33, 36, 37 (vs doc 12 §A6/§B6/§B7, doc 13 §9, §12, §13, §14).
- **Why it matters:** Threads only read their own slice, so unassigned commands/files get skipped, `12b` strings scatter across UI code, Slice 10 has to guess where lights go, and `dev.check --hidden` can fail on systems without an audio device.
- **Fix:** Assign every item to a specific slice (`reload map`/`reload assets`/`window` via SDL2 Window API → Slice 1b; `mortui/data/texts.py` → Slice 5 or 7; `income_report` / round-coin report in `dev/validate.py` → Slice 6; `stress150` → Slice 12; `typing browse` → Slice 33; `hints on|off` → Slice 36). In Slice 10b, define light-source placement (e.g., per-room/prop light coordinates in `balance.VISUALS` or a `light` object in `mapdata.py`) and draw Alchemy Lab's glowing circuits as a dynamic power-on overlay. In Slice 9, set `SDL_AUDIODRIVER=dummy` under `--hidden`, tolerate mixer init failure, and include a tiny offline Python `wave`+`math` script to generate placeholder `.wav` files.

---

### 12. Workflow contradictions in Slices 0–2 and missing `dev/validate.py` updates
- **Problem:** (1) §1 requires `py -m dev.check` to be green at the end of every slice, but `dev/check.py`, `dev/validate.py`, and `--smoke` don't exist until Slice 1. (2) Slice 0 puts room tints from `doc 12 B6` into `balance.VISUALS`, but `doc 12 B6` is omitted from Slice 0's Read list (while §1 tells threads to read only listed sections). (3) Slice 2's Done when checks *"`damage 6` → hearts show the right quarter"*, but the hearts HUD isn't built until Slice 8. (4) Slices 6, 15, 16, and 20 never mention adding their checks (round/economy report, 93-clue check, 1,000-instance task generator checks, fair-odds check) to `dev/validate.py` as required by doc 13 §12.
- **Where:** §1 (End of a slice), Slices 0, 2, 6, 15, 16, 20 (vs doc 13 §12).
- **Why it matters:** Slice 0 threads hit a contradictory instruction on day 1 and miss the tint table; Slice 2's check fails or forces premature HUD work; and `dev/validate.py` stays skeletal instead of catching bad edits to rounds, clues, tasks, and wheel odds on every `dev.check`.
- **Fix:** Note in §1/Slice 0 that Slice 0 verifies with `py -m pytest -q` + exe test (`dev.check` starts in Slice 1); add `doc 12 B6` to Slice 0's Read list; reword Slice 2's Done when to *"the `player` panel shows the right quarter-hearts"*; and explicitly add `dev/validate.py` extensions to Slices 6, 15, 16, and 20.
