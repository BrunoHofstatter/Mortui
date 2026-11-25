# Mortui — 14 · Implementation plan — rough draft (Claude)

> Written before reading any other draft. Rough, ~2 pages.

Environment found: `py` = Python 3.14.0, pygame-ce 2.5.8. **Not installed yet:** numpy, pytest, PyInstaller. The map (`maps/mansion_final`) passes `check_map` with 0 issues; it already has 32 boss spots, 35 clue spots, all 33 barricades. **Prop tags are not in the editor yet.**

---

## 1. Architecture

```
main.py ─► App (window, loop, dt cap, timescale, scene stack, pause owners)
             │
             ├─ Scenes: MainMenu · Match · Stats · (Presentation = Match + part list)
             │
             └─ Match
                 ├─ World (pure state): tilemap, doors, entities, wallet, round state, rng streams, clocks
                 ├─ Systems (logic, no pygame drawing): player, weapons, creatures/AI, barricades,
                 │    rounds+spawner, economy, doors, chest, power+clue, tasks, perks, machines, bosses
                 ├─ Events bus  ──► renderer effects · audio · dev log/ledger   (one-way)
                 ├─ Renderer (reads World only): map chunks, entities via look→asset chain, effects,
                 │    lighting+room darkness, HUD, menus
                 ├─ UI (menus/panels): read World, call system functions, never change state directly
                 └─ Dev (only with --test): console, command registry, scenarios, overlays, panels,
                      inspector, automation
```

Rules that make it work:
- **Systems expose plain functions** (`give_weapon`, `set_round`, `spawn`, `power_on`, `teleport`, `open_door`…). Real input, UI, console commands, scenarios and presentation scripts all call these.
- **Events are the only way logic "talks out"**: `world.emit("hit", ...)`. Renderer effects, `audio.play`, the event log and the coin ledger all subscribe. Logic never imports render/audio.
- **Command registry**: each system registers its own commands in the same file (`@command("coins", args=...)`).
- **Pure modules** (no pygame import) for everything pytest checks: damage/armor, coin rule, wave split, dealing, spawn selection, scaling, chest pool, gamble odds, golden bag, prices, task generators, flow field on a small grid, round-list load checks.
- **Clocks**: `GameClock` (stops when paused/frozen), `TaskClock` (power tasks only). Pause = a set of owners (`menu`, `chest`, `power`, `console`, `freeze`); game time runs only when it's empty.
- **Loop**: variable `dt`, capped at 0.05 s; timescale >1 splits into sub-steps. **Automation (`--run`) uses a fixed 1/60 s step** so "same seed + same scenario = same result" really holds.
- **Window**: `pygame.display.set_mode((1280, 720), SCALED | RESIZABLE)` — SDL does the black bars, the GPU scaling and the mouse → internal conversion. Fallback (if SCALED misbehaves): manual scale of the internal surface. Fullscreen via `toggle_fullscreen()`.
- **`balance.py` and `dev/scenarios.py` are loaded from file** (`importlib` spec from path) and reloaded **into the same module object** after the checks pass, so `import balance; balance.X` stays valid everywhere. In the .exe they sit **next to the exe as plain files** → editable the night before the presentation.
- **Content flags**: weapons, creatures, tasks, perks each have an "implemented" behavior registry. Unbuilt creatures spawn as a **stand-in** (basic chaser with their own stats and a labeled shape), the chest pool only holds built weapons, the power menu only offers built tasks. So **all 20 rounds are playable from the first rounds slice**, and every slice only makes things more correct.

## 2. Folder structure

```
main.py                 entry, launch flags
balance.py              every number (sections PLAYER, WEAPONS, ENEMIES, ROUNDS, …, VISUALS, DEV)
requirements.txt        pygame-ce, numpy (if needed); dev: pytest, pyinstaller
mortui/
  mapdata.py            (existing) + prop tag object
  app.py  scenes/       main_menu.py match.py stats.py
  core/                 clock.py rng.py events.py commands.py input.py save.py paths.py loader.py
  world/                world.py tilemap.py flowfield.py spatial.py physics.py visibility.py
  systems/              player.py combat.py (shared hit fn, armor) status.py economy.py doors.py
                        barricades.py rounds.py spawner.py pickups.py chest.py power.py clue.py
                        perks.py machines.py gamble.py interact.py
  weapons/              guns.py hitscan.py projectiles.py melee.py specials/ (laser, slime, c4, boomerang, pulse)
  creatures/            base.py zombie.py spider.py skeleton.py bomber.py bat.py hound.py tank.py splasher.py
  bosses/               queen.py blob.py
  tasks/                base.py + one file per task (generator pure, screen separate)
  render/               renderer.py camera.py assets.py mapbake.py lighting.py rigs.py effects.py
  ui/                   widgets.py hud.py minimap.py prompts.py messages.py menus/ (chest, power, side panels, pause, settings)
  audio.py
  devmode/              console.py overlays.py panels.py inspector.py automation.py bugrecord.py
  data/                 clues.py (generated from 07-power-clues.md), texts.py (from 12b)
dev/                    scenarios.py validate.py check.py logs/ screens/   (per doc 13 §16)
tests/                  pytest, pure logic only
assets/                 svg/ png/ fonts/ sounds/
tools/                  build_exe.py  extract_clues.py  income_report.py
maps/                   (existing)
```

## 3. Workflow: one thread per slice

- Each slice = one new thread: *"Read `design/14-implementation-plan.md` and do slice N."* Build → user plays and tests → fixes in the same thread → commit → update the slice's **status line**.
- **Size rule:** a slice touches ~1–3 systems, ~1,000–2,000 new lines, and has **one main scenario**. If a thread runs long, split the slice and write the rest as "N b" in the plan.
- **Status block at the top of the plan** (one line per slice): `N · name · ☐ todo / ◐ in progress / ✅ done · date · notes · known bugs`. Each thread updates its own line last, and reads all lines first.
- **`CLAUDE.md` (slice 0):** coding rules (logic never draws, `import balance` + `balance.X`, every number in `balance.py`, one game clock, rng streams only, every feature ships with commands/panel/overlay/log/scenario/load check, performance rules, placeholders inside the slice), how to run (`py main.py --test …`, `py -m dev.check`), the "end of slice" checklist, git rules (straight on `main`, small commits).
- **Placeholders inside the slice:** each slice draws the SVGs/rigs and placeholder sounds for what it adds. No separate art slice until phase 7.
- **End of every slice:** `py -m dev.check` green (pytest + `dev.validate` + `--smoke`), a "how to check" list for the user, commits, status line.

## 4. Slices (★ = needed for the class presentation)

| # | Slice | Adds | How the user checks |
|---|---|---|---|
| 0 ★ | **Foundations + build test** | `CLAUDE.md`, `requirements.txt`, window SCALED 1280×720, loop + dt cap, clocks, `balance.py` loader + F5, map baked into chunks (tinted floor, walls, `O`/`+`), free camera, one SVG + one TTF; `tools/build_exe.py` → `dist/Mortui/Mortui.exe`; pytest set up | `py main.py --test`, fly over the mansion; the .exe shows the same; edit a tint, F5 |
| 1 ★ | **Test mode core** | Launch flags, registry, console (`~`/F1, help, Tab, history), scenarios + `sandbox`, watermark, event log file, freeze/step/timescale/`spike`, F12, `--run/--shots/--quit/--hidden/--smoke`, bug record, `clock` panel, overlays `tiles`/`objects` | Console commands work; the hidden run writes a PNG and exit code 0 |
| 2 ★ | **Player** | Movement, sprint, wall slide, camera lean, mouse aim, player SVG rig; HP, armor formula, invuln, knockback, regen, death (simple); `tp`, `noclip`, `god`, `damage`, `armor`, `hp`; `player` panel, `hitboxes` | Walk the Music Room; `damage 6` → regen after 10 s; `tp lib` |
| 3 ★ | **Pistol, knife, dummy** | Shared hit function, coin rule + ledger, pistol (auto, mag, reload rules, click buffer), knife (arc, delay, cooldown, knockback), `dummy` + firing lane panel, tracers/muzzle flash, `shots` overlay | `lane`: 4 hits = 50 coins in the ledger; knife pushes the dummy |
| 4 ★ | **Zombie + flow field** | Flow field (neighbor arrays, time-sliced), spatial hash, separation, Zombie (parts rig, wind-up/dodge/cooldown), `spawn`, `ai off`, `killall`; overlays `flow`, `ai`; F2 perf overlay | `spawn zombie 10 at=ring:8`, kite them; `cap26` holds 60 FPS |
| 5 ★ | **Barricades + repair** | Planks, closets, breaking (closest tile, fastest opening), exit rule, melee into closets, guns blocked, hold-E repair + coins; plank SVGs + bits; `planks` | `spawn zombie at=closet:#id`, watch 4 planks break; repair pays 15/plank |
| 6 ★ | **Rounds** = first playable | Director (grace, waves, early start, break, end rule), eligibility/selection/dealing, queues, closet slots, cap, tiers, Hard, **all 20 rounds with stand-ins**, load checks; `round` panel, `spawns` overlay | **`r1_basic` acceptance test** (doc 13 §5.4); play Easy rounds 1–3 |
| 7 ★ | **Doors, armor, visibility** | Doors (prompt, buy, open), room unlock, room darkness masks + fades, armor stations, interaction priority + prompts + refusals | Buy Music↔Dining, the room lights up and spawns; buy a weak helmet |
| 8 ★ | **HUD + game flow** | Hearts/shields, weapon box + ammo, coins + merge, Roman round, minimap + Tab + seen icons, message queue, crosshair ring; Play Easy/Hard → death → stats → again; pause menu | Play a full run to death; Tab map |
| 9 ★ | **Feel + props** | Prop tags in `map_editor.py` + `mapdata.py`, prop drawing, drop shadows, shake, hit flash, death fade, decals, audio hooks + placeholder sounds, `art`, `labels`, `lineup`, `crowd` | `lineup`, `crowd`; rounds 1–3 with sound |
| 10 ★ | **Spiders + Skeleton + shields** | Spider, Web Spider (webs), Translucent, Skeleton (shots, LOS, positioning); Energy Shield modifier; Max Ammo | `shield_matrix` (pistol part), rounds 3–6 |
| 11 ★ | **Bombers + Bats** | Bomb + Volatile (fuse, knife cancel, blast), Bat + Zigzag (fly field, packs, `+` pass-over) | `bombers`, `bats_deadend_r13h`; rounds 7–9 |
| 12 ★ | **Lucky chest + 3 guns** | Chest (pausing menu, 4 options, roll/wait/take/dispose, move rule, messages), slots + wheel + swap rules; Shotgun, Sniper, Rifle | `chest_cycle`, `lane` |
| 13 ★ | **More weapons** | Rainbow, Ray Gun, Laser (heat), Hammer, Saber (battery) | `lane`, `bombers` with Saber |
| 14 ★ | **Power + clue** | Switch (random room), power menu (offer kept, attempts, pay on Start), task framework + Quick Math + Timing Bar + Code Lock + Aim Test, clue (reveal/LOS/fade, C panel, Tab), lighting off/on + flicker wave | `power_flow`, `clue_branch`, `task code_lock hard` |
| 15 ★ | **Perks** | Side-panel framework, stations, replace screen, Quick Fire, Speed, More HP, Fast Hands, Slow Bullets, Golden Bullets, Barricadman, +1 Perk Slot; HUD perk icons | Buy each perk, check its panel line |
| 16 ★ | **Upgrade Machine** | Menu + track, general upgrades for all built weapons, unique U2/U3 of built weapons | `r6_package`; Pistol to U3 |
| 17 ★ | **Round 10 boss** | Gates, lock-in, Queen (phases, HP lock, brood, web/bite, modes), Max Ammo at 50% | `r10_gate`, `r10_phase3`; beat round 10 |
| 18 ★ | **Specialis + Rota** | Ammo refill, Dragon's Wrath, Rota Fortunae + round 8 rumor | buy each; `gamble next red` |
| 19 ★ | **Presentation mode** | Parts file, →/←/Backspace, chapter tag, god + seed, `cam pan`/`wait`, main-menu entry | Click through every part |
| 20 ★ | **Submission build 1** | Real exe, other-PC test, save path fallback, README; backup video | The exe runs on a PC without Python |
| 21 | Tank + Splasher + Poison | | rounds 11–15 |
| 22 | Carrier/Baby + Hound | latch, circle | `hounds5`, `closet_lab` |
| 23 | Pulse + Slime | + upgrades | `lane` |
| 24 | Tech Charge + Boomerang | + upgrades | `lane`, `shield_matrix` |
| 25 | Hard perks | Energy Shield, Heaven's TP, Sacrifice, +1 Weapon Slot | `slot_swap` |
| 26 | Bob the Builder? | wall, flow cost (Dial's) | `bob_corridor` |
| 27 | Last 6 tasks | Integral, Box Count, Color Seq, Typing, Signal Conflict, Relay Logic | `dev.validate` 1,000 instances |
| 28 | Round 20 blob (a + b) | mode 1 + pull/parry; split/fuse + victory | `r20_tunnel`, `r20_split` |
| 29 | Full menus & save | Main menu background, settings, controls, first-time hints, `save.json` | relaunch keeps settings |
| 30 | Freeze → final build | Balance pass, Easy + Hard end to end, final exe | full runs |
| 31 | Art & sound (phase 7) | Model comparison, pipeline, PNG swaps | `art png` vs `art svg` |

## 5. Test mode first

Slice 0 already starts with `--test` (sandbox, watermark, F5). Slice 1 is mostly test mode: the registry, the console, scenarios, the log file and automation exist **before** the first enemy, so Claude can check every later slice headlessly (`--run … --shots … --quit --hidden`, exit code) and the user gets a scenario per feature. Each later slice adds its own commands, panel lines, overlays, log events, scenario and load check (doc 13 §1 checklist). `dev/check.py` = one command that runs pytest + `dev.validate` + `--smoke`.

## 6. Biggest risks

| Risk | Plan |
|---|---|
| **Flow field cost** (~24.7k tiles, rebuilt when the player changes tile, ~8×/s at walk) | Precompute a flat neighbor array once; BFS over ints; rebuild only on tile change; **time-slice** the rebuild over 2–3 frames (creatures use the old field meanwhile); Bob wall = Dial's bucket queue only while a wall exists; measure in slice 2 with F2; numpy if still slow, 2×2 coarse last |
| **Draw cost** (45 creatures × part rigs, lighting, darkness) | Rotation cache per part at 5° steps, angles quantized; room darkness from a **tile-resolution mask** (374×218) cut to the view and smoothscaled → one `BLEND_MULT`; measure `stress150` from slice 3 |
| **Scope** (15 creatures, 2 bosses, 14 weapons × 3 upgrades, 10 tasks, 13 perks) | Presentation-critical first; stand-ins keep all 20 rounds playable; data-driven stats; nice-to-haves after the first submission build |
| **Build** (PyInstaller + 3.14 + SVG + fonts) | Build test in slice 0; onedir (fewer antivirus problems), zip it; resource paths through one `paths.py` (`sys._MEIPASS` / exe dir); rebuild every few slices; fallback: `requirements.txt + py main.py` |
| **pygame limits** (SVG features, DPI, window drag) | SVGs without filters/text (doc 12 A3); DPI-aware hint on Windows; dt cap + drop paused time |
| **User can't debug code** | pytest + smoke + automation screenshots run by Claude every slice; bug record file on crash; checks print readable errors |
| **Two sources of truth** (rounds in `04-rounds-list.py`, clues/texts in md) | Copy once into `balance.py` / generated `data/` files; the md/py stay as docs (see below) |

## Design problems found
1. **Rounds source of truth:** doc 04 says `04-rounds-list.py` is the source of truth, but the game reads `balance.py`. After slice 3, `balance.py` `ROUNDS` should be the source and `04-rounds-list.py` a pointer (doc change needed).
2. **Clue / text data** live only in markdown. The game needs them as data: a generated `mortui/data/clues.py` (script checks every id). Doc 07-clues stays the human source.
3. **Determinism vs variable dt:** doc 13 promises same seed + scenario = same state; with variable `dt` that only holds for random choices, not positions. Plan: automation runs a fixed step (no doc change, but worth stating in 13).
4. **12b door prompt example says 750**, but door prices are 500/675/875/1,175 (cosmetic).
5. **Creature count:** 00 says "15 spawnable", 03 says "14 + Baby" (cosmetic).
6. **Power offer rule needs ≥ 4 tasks** ("never the exact same 3"): fine with 10, but with partial content the rule must relax (plan detail, not a design change).
