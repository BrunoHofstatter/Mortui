# Mortui — Implementation Plan (Rough Draft)

> **Workflow:** One AI thread builds one slice straight on `main` (small commits). Each slice ships its own placeholder SVGs, audio hooks, test commands, and `pytest` tests, then updates its status line. The user tests by playing or running test commands. Stopping after any slice leaves a working game.
>
> **Setup:** Windows, run Python with `py` (Python 3.14.0 + `pygame-ce` 2.5.8 installed). Install `pytest` in Slice 1 and `pyinstaller` in Slice 2 (`numpy` only if profiling requires it).

---

## 1. Architecture (Who Talks to Whom)

Strict one-way flow: **logic never draws**, and the renderer/UI never change gameplay directly.

```
main.py (60 FPS loop, 1280×720 internal surface, letterbox scaling, capped dt <= 0.05 s)
  ├── balance.py          All numbers + VISUALS + DEV + load checks (import balance; hot reload)
  ├── save.py             save.json (in-memory dummy save in --test)
  ├── audio.py            audio.play("name") hooks (missing sound = silent)
  └── scenes/             MainMenu, MatchScene, Pause, Stats, Presentation
        └── MatchScene
              ├── World (pure logic + plain state functions)
              │     ├── Clock (game_time pauses; task_clock runs separately)
              │     ├── RNG (8 seeded streams via zlib.crc32; no global random)
              │     ├── MapState (wraps mortui/mapdata.py + doors, barricades, flow fields)
              │     ├── SpatialHash (collisions & crowd separation)
              │     └── Systems (player, weapons, projectiles, enemies, bosses, rounds,
              │                  barricades, chest, power/clues/tasks, perks, machines, economy)
              ├── Renderer (reads World; draws map chunks, room masks, sprites, FX, lightmap)
              │     └── AssetBank (PNG -> load_sized_svg -> labeled circle; 5° rot & text cache)
              ├── UI (HUD, minimap/Tab map, centered pausing menus, left non-pausing panels)
              └── DevHarness (--test only: command registry, console, overlays, panels, logger)
```

**Rules locked into `CLAUDE.md` (Slice 1):**
- **Objects expose state only:** `look`, `state`, `state_time`, `facing`, position, hitbox, `debug_info()`.
- **Shared plain functions:** `World` exposes `give_weapon()`, `set_round()`, `spawn()`, `power_on()`, `teleport()`, etc. Real play, test mode, and presentation mode all call them.
- **Hot reload safety:** always `import balance` and read `balance.X`. Reload loads on the side, runs load checks, swaps on success, and calls refresh hooks on live objects.
- **Input hygiene:** convert mouse window → 1280×720 surface → world; closing a menu/console swallows that click/key so it never fires a gun.
- **Keep existing code:** build on `mortui/mapdata.py` and `map_editor.py`; never rewrite them.

---

## 2. Folder Structure

```
Mortui/
├── main.py                  Entry point & CLI flags (--test, --scenario, --smoke, --hidden...)
├── balance.py               All gameplay, visual, and dev numbers + load checks
├── CLAUDE.md                Coding rules & per-slice checklist (created in Slice 1)
├── map_editor.py            Existing map editor (prop tags added in Slice 16)
├── maps/                    mansion_final.{txt,json}
├── mortui/
│   ├── mapdata.py           Existing map loader & check_map()
│   ├── clock.py, rng.py, audio.py, save.py, world.py, flowfield.py, spatial.py
│   ├── systems/             player, weapons, projectiles, enemies, bosses, rounds,
│   │                        barricades, chest, power, tasks, perks, machines, economy
│   ├── render/              assets, chunks, visibility, lighting, world_renderer, fx
│   ├── ui/                  hud, minimap, menus, side_panels, task_ui, texts
│   └── scenes/              menu, match, stats, presentation
├── dev/                     registry, console, overlays, panels, logger, scenarios, validate
│                            (dev/logs/, dev/screens/, console_history.txt git-ignored)
├── assets/                  fonts/ (.ttf), svg/, png/ (drop-in swaps), audio/{sfx,music}/
├── tests/                   pytest unit tests for pure logic
└── build/                   PyInstaller .spec and build script
```

---

## 3. Test Mode First (Slices 1–2)

Test mode ships from day one and grows with every feature:
- **Slice 1:** `--test` flag, `dev/registry.py` (typed args + Tab completion), `~`/F1 console, dev keys (F2 perf graph, F3 hitboxes, F4 panels, F5 hot reload, F6 timescale, F7 freeze, F8 step, F9 reset, F10 hide diagnostics, F12 screenshot, middle-click inspect, Shift+middle-click teleport), event logger, headless flags (`--run`, `--shots`, `--quit`, `--hidden`, `--smoke`), `dev/validate.py`, and `pytest`.
- **Slice 2:** Day-1 acceptance bar (`13-dev-and-presentation.md` §5.4): `r1_basic` & `cap26` scenarios, `round`/`player`/`weapons`/`clock` panels, `flow`/`spawns`/`ai` overlays, and coin ledger.

---

## 4. Slices in Order

**`[Presentation]`** = needed for the class demo & runnable `.exe`. **`[Nice-to-have]`** = extra depth/polish if time permits.

### Slice 1 `[Presentation]` — Foundation, Map Chunks, Player Movement & Test Harness
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** `CLAUDE.md`, `balance.py` skeleton, `main.py` (1280×720 scaling, capped `dt`), `clock.py`, `rng.py`, `audio.py`, `assets.py` (PNG→SVG→circle + 5° rotation & text caches + bundled Google Fonts), 32×32 map chunks of `mansion_final`, player SVG parts + WASD/sprint/wall-slide/camera lookahead, test console + dev keys + `sandbox` + `tiles`/`objects`/`hitboxes` overlays + `dev/validate.py` + `pytest`.
- **Check:** Run `py main.py --test`. Walk/sprint around Music Room, slide on walls, resize window and check aim, open `~`/F1 (`tp lib`, `noclip`, `overlay hitboxes`, F5 reload, F2 perf). Run `py -m pytest` and `py -m dev.validate`.

### Slice 2 `[Presentation]` — Core Combat Loop (Round 1) + Week-1 Tiny `.exe` Test
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Per-tile ground flow field (unlocked tiles, rebuilt on tile change), spatial hash, barricades (planks, breaking, hold-E repair, closet slots), basic Zombie (parts, wind-up/dodge/knockback), Pistol & Knife (hitscan, melee arc into closets, background reload), player HP/hearts/regen/i-frames/death, coins (`0.5/HP` + 15/plank), round director, minimal HUD + crosshair, `r1_basic` & `cap26` scenarios, `flow`/`spawns`/`ai` overlays, coin ledger, pytest (armor, coins, wave split, flow field). **Plus tiny PyInstaller `.exe` build test** to verify Python 3.14 + pygame-ce + SVGs + fonts.
- **Check:** Run `r1_basic`: Zombie breaks 4 planks, 4 Pistol hits kill it, ledger shows `12.5 × 4 = 50`, F9 repeats identically. Repair planks, knife inside a closet, check `cap26` hits 60 FPS (F2+F10). Double-click the tiny `.exe`.

### Slice 3 `[Presentation]` — Doors, Room Visibility, Lighting, Minimap & Armor
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Buyable doors (Tiers 0–3, unlock rooms), Ballroom gates (locked), per-room darkness masks + fade (`MapData.rooms_at`), dim lighting + Garden moonlight + vignette + low-res `BLEND_MULT` lightmap, minimap + Tab full map + "seen" icon discovery, 8 Armor stations (weak/strong, HUD shields), `door`/`gate`/`reveal`/`rooms` commands.
- **Check:** `coins 3000`, buy doors, watch rooms fade in and color on Tab map, verify locked rooms hide icons, buy armor and verify `damage 10` reduction in log.

### Slice 4 `[Presentation]` — Lucky Chest & Core Weapons (Hitscan + Melee)
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Lucky Chest (7 spots, centered pausing menu with 4 tiers, 3 s cycle, 20 s wait, E take / F dispose, hidden no-repeat, 3-use move + first-move rule), 6 hitscan guns (Shotgun w/ overkill pass-through, Sniper, Rifle, Rainbow Rifle, Ray Gun, Laser Pistol overheat), Hammer & Red Light Saber (battery), weapon SVGs/tracers, `dummy` firing lane + `lane`/`chest_cycle` scenarios, pytest for chest pool & shotgun pass-through.
- **Check:** Run `chest_cycle` (test all 4 tiers, dispose, moving) and `lane` (test every gun, Laser overheat, Saber battery, swap spam).

### Slice 5 `[Presentation]` — Special Projectile Weapons
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Swept projectiles + Pulse Cannon (7-point widening wave cut by walls), Slime Gun (10 bounces, bounce-scaled damage/coins), Tech Charge (throw, right-click detonate, LOS blast, self-damage), Robotic Boomerang (throw, park, recall through walls), `shots` overlay, pytest for bounces/self-damage/timing.
- **Check:** Give all 4 weapons in `lane`, turn on `overlay shots`, bank Slime shots, test C4 behind a pillar vs close up, recall Boomerang through walls.

### Slice 6 `[Presentation]` — All 15 Normal Creatures, Shields, Max Ammo & 20 Rounds
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Full `04-rounds-list.py`, stepped scaling (R6/11/16), Energy Shields, Max Ammo drops, and remaining creatures: Poison/Carrier/Baby Zombies, Spider/Web/Translucent Spiders, Tank, Skeleton & Splasher (projectiles + LOS), Bomb & Volatile Skeletons (0.3 s fuse + knife cancel), Bat & Zigzag Bat (flying flow field over `+`, bat packs), Latching Hound (cap 3, slow, circling). Scenarios: `closet_lab`, `hounds5`, `bombers`, `shield_matrix`, `bats_deadend_r13h`, `lineup`, `crowd`.
- **Check:** Run `lineup` & `crowd` (carpet readability), `hounds5`, `bombers`, `shield_matrix`, `closet_lab`, and `bats_deadend_r13h` (check F2 FPS at cap 45).

### Slice 7 `[Presentation]` — Power Switch, 93 Clues & Core 5 Power Tasks
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Random power switch (3 candidate rooms), 93 clues (`07-power-clues.md`) + 33%/67% branch + 7-tile LOS fade + `C`/Tab clue panel + Round 1 rumor, centered power menu (3 offers, 875 coins, 3 attempts, offer kept on close), room-by-room power-on flicker + Alchemy circuit glow, first **5 tasks** (Quick Math, Aim Test, Timing Bar, Color Sequence, Signal Conflict, Easy/Hard), `task` practice command, `power_flow`/`clue_branch`, pytest for clues & task generators.
- **Check:** Run `clue_branch` (verify other room's clue vanishes, reveal/pickup/read). Run `power_flow` and practice all 5 tasks; confirm lights spread on win.

### Slice 8 `[Presentation]` — All 13 Perks & Side-Panel UI Framework
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Reusable left non-pausing side panel (WASD move, no shoot, 1/2/3/Q select, walk-away close), all 13 perk stations + replace screen + Sacrifice gun picker, all perk mechanics (incl. Golden Bullets shuffle bag, Energy Shield bubble, Heaven's TP, Bob's wall w/ weighted flow field), HUD perk icons & cooldown rings, `slot_swap`/`bob_corridor`, pytest for shuffle bag, speed caps & weighted pathing.
- **Check:** Run `bob_corridor` (B builds wall; Zombies detour or break planks; Bats/shots blocked) and `slot_swap` (full slots, Sacrifice, T teleport).

### Slice 9 `[Presentation]` — Machines (Upgrade U1, Specialis & Rota Fortunae)
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Upgrade Machine (Kitchen; U1→U2→U3 side panel, U1 stat upgrades + refill working for all 14 weapons), Specialis Machine (Ballroom; Ammo Refill + Dragon's Wrath 12-tile ring), Rota Fortunae (Alchemy Lab; Even/Lopsided fair wheels, world + HUD spin, Round 8 rumor), fair-odds load check + pytest.
- **Check:** Buy U1 upgrades in Kitchen (verify damage/ammo on `dummy`), test Ammo Refill & Dragon's Wrath in Ballroom, spin Rota Fortunae while moving.

### Slice 10 `[Presentation]` — Round 10 Boss (Brood Mother) & Ballroom Lock-in
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** R10 Music Room gate open, 3-tile Ballroom lock-in (both gates close, `"Heaven is closed."`), Brood Mother SVG parts + drop entrance, 4 HP-locked phases, egg-sac broods, Max Ammo at 50%, ranged/melee mode at 3 brood, boss HP bar, Library gate post-boss rule & no spiders after R10. Scenarios: `r10_gate`, `r10_phase3`.
- **Check:** Run `r10_gate` (verify wait, lock-in, T blocked, Library gate rule) and `r10_phase3` (HP lock, Max Ammo, gates reopen on kill).

### Slice 11 `[Presentation]` — Round 20 Boss (Cobalt Cell) & Win Condition
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Boss spot spawn (≥10 tiles away, unlocked rooms), Cobalt Cell visuals + ooze entrance, Line / Explosion / path-following Pull + 0.3 s melee parry, no-3-in-a-row rule, 75%/25% splits into 16 mini-blobs (Hopper/Leaper/Tendril), 20 s split + 3 s crawl + 2 s fuse + projected HP bar + 10 s gap (skip split 2 allowed), victory on death. Scenarios: `r20_tunnel`, `r20_split`.
- **Check:** Run `r20_tunnel` (Blob fits 3-wide dogleg; parry Pull with Q + click) and `r20_split` (kills reduce fused HP; killing boss/all minis wins).

### Slice 12 `[Presentation]` — Menus, Game Flow, Save File, Game Feel & Placeholder SFX
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Main menu (live mansion background), Easy/Hard select, Pause, Settings (volume, fullscreen, hints, shake, FPS), Controls, `save.json`, Death slow-mo ("Mortuus es") / Victory ("Vicisti") / Stats screen, first-time hints & message queue (`12b-texts.md`), game-feel pass (shake, hit particles, short decals, dust/candles/fireflies), placeholder SFX via `audio.py`. Scenarios: `hud_extremes`, `r6_package`, `r18_build`.
- **Check:** Run without `--test`, play Main Menu → Easy → die → Stats → Play Again, verify Settings save, check `hud_extremes`, run `py main.py --test --smoke --hidden`.

### Slice 13 `[Presentation]` — Presentation Mode & Final Submission `.exe` Build
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** `dev/presentation.py` (editable slide list using scenarios + captions + camera/wait scripts, →/←/Backspace clicker keys, god mode, Main Menu entry), final PyInstaller `.spec` bundling maps/assets/fonts/slides, clean-folder `.exe` check (no `--test` keys exposed).
- **Check:** Copy `.exe` to a clean folder (or another PC), step through all slides with arrow keys, then play a normal match.

---
*Slices 14–17 add full depth & final polish after the game is complete and submittable.*

### Slice 14 `[Nice-to-have]` — Unique Weapon Upgrades (U2 & U3 for All 14 Weapons)
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Shared stun/slow/DoT system and all 28 U2/U3 effects (`05-weapons.md` §6.3: double barrel, lone target, rainbow trails, glancing stun, Sniper CRIT, rear ray, Pulse charge/recall, Laser heat scaling, Slime spreading fire, C4 mini/double blast, Boomerang spin/vortex, Knife bleed stab, Hammer 360/stun, Saber block/reflect).
- **Check:** Equip each weapon at `u2`/`u3` in `lane` and test right-click actions, CRITs, trails, fire spread, and Saber reflect.

### Slice 15 `[Nice-to-have]` — Remaining 5 Power Tasks
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Integral (∫ rendering, Easy single / Hard double), Box Count, Code Lock (Wordle hints + 0–9 strip), Typing (30 sentences, draining bar), Relay Logic (non-crossing gates + TEST), plus 1,000-run stress check in `dev/validate.py`.
- **Check:** Run `task <name> easy/hard` for each of the 5 tasks and run `py -m dev.validate`.

### Slice 16 `[Nice-to-have]` — Prop Tags in Map Editor & Room Furniture Art
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Prop-tag editing/loading in `mortui/mapdata.py` & `map_editor.py`, tag `maps/mansion_final.json` per `02-map-and-rooms.md` §7, bake prop SVGs into map chunks (`tour` scenario).
- **Check:** Edit/save tags in `map_editor.py`, then run `tour` and step through all 11 rooms.

### Slice 17 `[Nice-to-have]` — Final Art, Music & Sound Polish
`Status: [ ] todo | Notes: — | Known bugs: —`
- **Adds:** Compare AI image models on 3 test assets in-game (player, zombie, Music Room + piano), batch PNG resize/palette script, drop-in PNGs in `assets/png/`, final SFX & music (`15-audio.md`).
- **Check:** Toggle `art png` / `art svg`, run `assets missing`, play full Easy & Hard matches.

---

## 5. Biggest Risks & Mitigations

- **Flow-field lag (374×218 grid, ~25k floor tiles):** Run BFS only over **unlocked** walkable tiles, only when player changes tile (or door/Bob wall changes), using flat arrays + `deque` (Dial's bucket queue for Bob's wall). Measure in F2 from Slice 2; move to `numpy` or 2×2 coarse grid only if build time exceeds ~4 ms.
- **FPS drops at 45 alive (Round 13):** Spatial hash from Slice 2; 32×32 map chunks, per-room masks, low-res `BLEND_MULT` lightmap, 5° rotation cache, text cache, and `fblits()` from Slice 1. Benchmark `cap26` and `bats_deadend_r13h` with F10 on.
- **PyInstaller + Python 3.14 + `load_sized_svg`:** Test a tiny `.exe` in **Slice 2**, use one `resource_path()` helper for all assets, and if SVG DLLs fail in PyInstaller, add a build-time SVG→PNG rasterize script in `build/`.
- **Scope vs unknown deadline:** Slices 1–13 reach a complete, winnable, packaged `.exe` (with 5 power tasks and U1 upgrades) before spending threads on U2/U3, the other 5 tasks, prop tags, and final art.
- **Fresh-thread drift:** `CLAUDE.md` enforces rules automatically; slice status lines pass context; `pytest`, `dev/validate.py`, and `--smoke --hidden` catch regressions fast.
- **2.5-tile bosses snagging on furniture:** A 1-tile flow field routes through 1–2 tile gaps. Test early in `r10_gate`/`r20_tunnel` and add a clearance check for bosses if any gap catches them.

---

## 6. Design Problems Found

Small gaps/conflicts left untouched in this plan for the user to decide:

1. **`+1 Perk Slot` when all 3 slots are full (`09-perks.md` §1 & §3.7):** Normal rules open the replace screen when slots are full, which would force deleting an owned perk to buy a net-zero joke perk. Clarify whether `+1 Perk Slot` bypasses replacement (filling the new 4th slot directly) or still forces replacing a perk.
2. **Pistol U2 Double Barrel vs Automatic fire (`05-weapons.md` §1 & §6.3):** Pistol is Automatic (`0.20 s`), while U2 says *"each click fires 2 bullets, 0.05 s apart."* Clarify if holding fire shoots 2-round bursts every `0.20 s` and what happens with 1 bullet left in the mag.
3. **Bob's wall opening size for 1-tile creatures (`09-perks.md` §3.13 vs `03-enemies.md` §5):** `09-perks.md` says creatures break a 2-tile (4-plank) opening in Bob's wall (Bats included), whereas on barricades 1-tile creatures (Bats, Bombers, Hounds, Babies) only need 1 tile (2 planks).
4. **Boss `armor_pierce` & Round 20 timings missing (`04-rounds-and-difficulty.md` §9.1–9.2):** `03-enemies.md` §4 mentions boss `armor_pierce`, but neither boss specifies a number; Round 20 attack cooldowns/speeds and mini-blob speeds/hitboxes are also TBD.
5. **Boss clearance vs 1-tile flow field (`04-rounds-and-difficulty.md` §9.2):** Round 20 Blob is 2.5 tiles wide, while the ground flow field is per-tile; any 1–2 tile furniture gap could wedge the Blob unless boss pathing checks clearance.
6. **Armor names & buying weak over strong (`00-general-design.md` Open Questions, `12b-texts.md` §4):** `12b-texts.md` shows *"Iron Helmet"* while earlier docs only say Weak/Strong; `00-general-design.md` leaves "buy weak while owning strong" open even though `12b-texts.md` already writes *"Already wearing better"*.
7. **Stale pixel size in `00-general-design.md` §3:** Says `~11k × 6.5k px` (30 px/tile), whereas `12-hud-menus-visuals.md` A2 locked 20 px/tile (`7,480 × 4,360 px`). Chunk surfaces are still needed either way.
