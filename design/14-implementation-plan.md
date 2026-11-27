# Mortui — 14 · Implementation plan

> How Mortui gets built, from an empty `main.py` to the submission `.exe`. The design docs (`00`–`13`, `12b`) are final input: this plan **never changes the design**. Real problems found in the design are listed at the end (§9), not fixed silently.
> **How to use it:** every slice is built in **its own thread**: *"Read `design/14-implementation-plan.md` and do slice N."* The thread reads §0–§3 and its own slice, builds it, the user plays and tests, fixes happen in the same thread, then it commits and updates the status line (§0).

---

## 0. Status

One line per slice. **Each thread reads this first and updates its own line last** (`☐` todo · `◐` in progress · `🔍` built, waiting for the user's check · `✅` done · `⏸` split / parked). If the user says to go on without checking, finish everything else (checks green, commit) and mark `🔍` with the "How to check" list in the notes; the user checks `🔍` slices later, in order, and fixes go in a new thread. Keep notes short; measured numbers (frame times, exe size) and known bugs go here too.

| # | Slice | Mark | Status | Date | Notes · known bugs |
|---|---|:-:|:-:|---|---|
| 0 | Foundations & build test | ★ | ✅ | 2026-11-25 | Reviewed by Neon + Astra, fixes applied. Checked by the user. Frame ~1.6–1.9 ms (headless, flying over the full map), startup ~1.5 s, exe folder 34.4 MB. Window: fractional scaling forced on through SDL (ctypes), min 320×180 |
| 1 | Console & commands | ★ | ✅ | 2026-11-25 | 120 pytest green, checked headless and by the user. Frame work ~2.3 ms headless; exe folder 34.5 MB, runs `--test` from another folder. Dev keys now in `dev/scenarios.py` (F4–F8); `cam follow` refuses until the player exists (slice 3); Oswald has no arrow glyphs (→ ✗ ↓ show as boxes): use `->` in on-screen text |
| 2 | Scenarios & automation | ★ | ✅ | 2026-11-25 | Checked by the user. `py -m dev.check` green (140 pytest, validate, smoke ~3.5 s for 2 scenarios). Scenario load (fresh match) ~0.2 s; exe 34.5 MB, smoke + shots + crash record work from another folder. Extra flag `--cmd "<line>"` (run a command after loading; used to test stuck pause owners and `crash`). `--hidden` with `--test` implies `--quit`. `reload map` keeps the view and overlays; F9 resets overlays to the scenario's |
| 3 | Player | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (183 pytest, validate incl. art check, smoke 6 scenarios). Frame ~3.6 ms headless (panels on), rig build 7 ms (1,152 cached surfaces), scenario load ~0.3 s. Hitbox r 0.6 (map's narrowest gaps are 2 tiles), walk 8 t/s. Clock gives each 4× sub-step its own time (`clock.now`). Extra test tools `walk` / `aim` (automation drives the player), `restart`. Default panel now `player` (`panel clock` for the clock). A dead-center hit on a convex tile corner stops you (correct, rare) |
| 4 | Pistol, knife & firing lane | ★ | ✅ | 2026-11-25 | Checked by the user. `py -m dev.check` green (215 pytest, validate incl. weapon/dummy art, smoke 9 scenarios). Frame ~1.2–2.2 ms headless (panels + hitboxes + shots on). Pistol burst 125.0 (10 hits / 1.80 s), 4 hits kill 100-HP dummy in 0.60 s (12.5 x4 = 50 coins), knife edge-to-edge reach 1.6 tiles + 3-tile knockback |
| 5 | Zombie & flow field | ★ | 🔍 | 2026-11-25 | Reviewed by Neon + Astra, fixes applied. `py -m dev.check` green (250 pytest, validate incl. zombie art + round creature keys, smoke 15 scenarios). **cap26** (26 Zombies, F10): frame 3.6–4.6 ms avg, worst 6.6 ms (headless, real frame boundaries); with panels + F2 on ~12 ms (the diagnostics cost). **perf_fullmap** (all doors, 24,806 tiles): one-shot BFS 9–11.5 ms, budgeted 9 frames x 3,000 tiles, worst 1.9 ms/frame; frame avg ~4 ms, update max ~3 ms. Exe 34.9 MB. Stand-ins cap their reach at STANDIN_MAX_REACH (ranged rows walk up). Creatures in reach hold (crowds ring). `door` = map-state only (buying: slice 8). How to check: `zombies` (kite round the piano, step back on the orange glow to dodge), `overlay flow` + `cam zoom 1.5`, `cap26` with F2, `lineup` + `anim windup all` |
| 6 | Barricades & repair | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (278 pytest, validate incl. 33 barricades + plank art, smoke 21 scenarios). cap26 + 4 creatures in closets: frame avg 3.7–4.6 ms, max 5.7 ms (headless, F10). Exe 35.0 MB, rebuilt (plank SVGs), runs `barricade` from another folder. Zombie: 4 planks x 1.2 s, out at 5.35 s. Readings in §9 #14–15 (doorway fights, repair timing). An opening a closer creature stands at is left to it (no squeezing past in the 2-deep closet). `killall` now spares closets (`killall closets` for all). Extra test tools `use on\|off` (hold E), `after <s> <cmd>` (timed scenario steps). How to check: `barricade` (Pistol shots stop at the planks, Q reaches in; kill it, hold E: 15 a plank), `closet_lab` (side by side on the 4-wide), `repair_blocked` (red "Can't repair now"), stand in an opening after `planks #16 break; spawn zombie at=closet:#16` |
| 7 | Rounds — **first playable** | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (316 pytest, validate incl. the round report: kill coins = doc 11 §2 on every non-boss round, boss shares 1,999.5 / 9,250 Easy pending; smoke 24 scenarios). **r1_basic** passes the acceptance test, identical after F9 (#15 Zombie: 4 planks, out at 8.35 s, 4 Pistol hits = 50 coins). **rounds_sim** (god + autokill, 4x, hidden): stand-in victory at 479 s game time, ~90 s real, `rounds expect won` at 540 s. **cap26** (Easy round 14 rushed, 26 alive + 34 held back, F10): frame avg 3.7–3.9 ms, max 5.6 ms. Exe 35.0 MB, rebuilt, runs r1_basic from another folder. Normal play (no `--test`) starts round 1 after the 3 s grace; placeholder "Round VII" under the title until slice 9. Wave starts accept a field rooted within SPAWN_FIELD_ROOT_SLACK (3) tiles of the player (a sprint over the full map outruns an exact root). Readings §9 #16–18 (HP rounding = Python `round`, hold-back release, `round <n>` mid-match). Bat packs / shields / Max Ammo logged "later". How to check: `r1_basic` (round panel: planned → queued → closet → alive → dead), `spawn_pick` (walk between rooms, watch the spawns overlay), `cap26` (held back), `plan 1..20`; then `py main.py` and play Easy rounds 1–3 for real |
| 8 | Doors, armor & room visibility | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (325 pytest, validate incl. 11 doors = 8,750 / 2 gates / 8 armor stations = 2,100 weak & 5,100 strong + 11 new SVGs; smoke 28 scenarios). **perf_fullmap** (all doors, 26 zombies, room darkness on, F10): frame avg 4.1–4.5 ms, work avg 3.0–3.4 ms, draw avg 2.1–2.4 ms. Exe 35.1 MB, rebuilt, runs `door_buy` from another folder. Doors swing away from the buyer (`DOOR_OPEN_TIME` 0.4 s) and stay open; Ballroom gates stay closed (`Locked`, slide animation ready for slice 22); darkness clips masks cleanly at negative map edges (checked at Alchemy Lab); `press` test command added for press-only E. How to check: `door_buy` (`coins 3000`, buy Music↔Dining for 675, walk & shoot through, stand in doorway), `door_spawn` (Dining barricades unreachable until door opens at 25 s, wave 3 picks #24), `doorway` (both rooms lit, Ballroom zombie hidden until `reveal on`), `armor_buy` (buy weak chestplate for 700, press again -> "Already wearing better", `coins 0` + `armor none` + E -> "Not enough coins", `damage 10` -> 8.8 in log) |
| 9 | HUD, game flow & minimal save | ★ | 🔍 | 2026-11-25 | Reviewed by Astra 6.2 high, all 12 findings applied. `py -m dev.check` green (338 pytest, validate incl. texts check, smoke 30 scenarios). **perf_fullmap** (all doors, 26 zombies, darkness + HUD + minimap, F10): frame avg 4.7–5.4 ms, work avg 3.45–4.06 ms, draw avg 2.51–2.98 ms. **rounds_sim** (4x, hidden): wins round 20 at 479.1 s -> gold Vicisti -> Stats screen (797 kills, 52,005 coins, 7:59, New best! XX), passes `rounds expect won` at 540 s; `save.json` untouched in test mode. Minimal `save.json` next to game (fallback APPDATA, merges best rounds, broken file -> defaults); `announced` icons kept separate from `seen`. Extra test tools: `screen death\|victory\|stats\|menu`, `announce`, `fullmap`, `seen announce`. How to check: `py main.py` -> Play Easy -> play until death (slow-mo + Mortuus es -> Stats) -> Play again; hold Tab (full map); Esc / E pause menu + Quit confirm; `hud_extremes`; `minimap_seen` + Tab |
| 10 | Game feel & sounds | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (338 pytest, validate incl. 79 registered sounds in `assets/sounds/`, smoke 31 scenarios). **crowd** (26 mixed creatures + continuous pistol fire, hit/death particles, floor decals, F10): frame avg 4.6–5.2 ms, work avg 3.37–3.81 ms, draw avg 2.45–2.87 ms. Exe 36.0 MB, rebuilt with `assets/sounds/` (844 KB, 79 wavs from `tools/make_sounds.py`), runs `crowd` from `%TEMP%` with `--hidden`. Real `audio.py` (32 channels, cooldown guard, volumes, mixer failure tolerated); screen shake (player hit, explosions, boss slams — never own shots), family hit/death particles & short-lived capped floor decals (`DECAL_MAX` 120, `DECAL_TIME` 10 s), wall dust + bullet scuffs, creature hit pop + stand-in knockback lean, per-weapon `GUN_KICK`, low-HP heart blink + heartbeat; commands `art`, `assets missing`, `labels`, `fx`. How to check: `py main.py` -> Play Easy rounds 1–3 with sound (`damage 15` for low-HP heart blink + heartbeat); `crowd` (readability on carpet, particles & decals, `fx shake\|particles off`); `lineup` (`labels on`, `art circle`, `art auto`, `assets missing`) |
| 11 | Prop tags & prop drawings | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (347 pytest, validate incl. props: 55 obstacle groups, 55 tagged, 31 kinds, 34 of 34 drawings; check_map 0 errors / 0 warnings; smoke 32 scenarios). Tags proposed by `tools/propose_props.py` from doc 02 §7 (harp = the east 3x3 on the stage, armchair = the west 3x3 in the turret), still to be checked by the user in the editor. Props baked into chunks (shadow + base block + SVG clipped to the tiles + room tint + tile-edge outline; mixed groups = low part `prop_<kind>_low`, tall part `prop_<kind>`): bake +~70–130 ms at match start (~250–320 ms total, exe cold ~580 ms), 0 ms per frame (perf_fullmap same as HEAD baseline, frame avg 6.9–7.8 ms on this machine today). Exe 36.1 MB, rebuilt, runs `tour` from another folder. Fixed an old editor crash (door/armor labels at zoom >= 6). Extra test tools: `tour props` (every prop group), `props:` log line. Garden props get the 30% moonlight tint (hedges drawn yellow-green to stay green). How to check: `tour` (11 rooms, 3 s each; `cam zoom 0.6` to see whole rooms) — can you tell `O` from `+` at a glance?; `tour props`; `overlay tiles`; `art circle` (plain blocks); `py map_editor.py` -> select a tag (O tool / click a green dot), move it, change its kind, save, `reload map` in the game; Copy a room and paste it in a new tab |
| 12 | Room look & lighting | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (357 pytest, validate incl. lights: 60 in 10 rooms (candle 23, chandelier 20, lamp 17), floors 11/11 rooms, 23 Alchemy channels; smoke 33 scenarios). Lights proposed by `tools/propose_lights.py` (Garden: none, moonlight + fireflies), still to be checked by the user in the editor (tool I). Floors: 14 materials in `FLOOR_MATERIALS` / `FLOOR_TEXTURES` (carpet inset from walls, runners, gravel around props, hide rugs, carved channels), baked into chunks (match start bake ~340–450 ms). Lighting = one cached 32-bit image: visibility x ambient (off 0.62/0.64/0.72 cool, on 0.80/0.76/0.70 warm, Garden moon 0.66/0.74/0.88 always) + light pools clipped to their room; additive halos (flicker), dust, fireflies, amber circuits; vignette. **perf_fullmap** (power off, F10): work avg 3.9–5.4 ms vs 3.9–4.9 ms at slice 11 HEAD (draw +~0.4 ms); during the 1.5 s power-on wave the image rebuilds every frame, +~0.5 ms. Exe 36.3 MB, rebuilt, runs `power_look` from another folder. Readings: candles burn at 45 % with the power off (`LIGHT_KINDS` off; not electric), chandeliers / lamps are dark; the wave starts from the player's room until the switch exists (slice 18 passes its room to the same `power_on`); a light must sit on floor or furniture of one room (not walls). Extra tools: `power` (state + room levels), `power on [room]`, `fx lights\|vignette\|mood`, `overlay lights`, `panel power`, light lines in `inspect`. How to check: `tour` (power on; `cam zoom 0.6`, then `power off` / `power on` in a few rooms: small but visible change, Garden moonlit and unchanged, Alchemy channels amber); `power_look` (doorway Dining/Garden, the wave at 2 s); `py map_editor.py` -> tool I, select a light, change its kind, move it, save, `reload map` |
| 13 | Spiders, Skeleton, Energy Shield, Max Ammo | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (414 pytest, validate incl. 45 required looks + 87 sounds, smoke 38 scenarios). Spider / Web Spider / Translucent Spider (SpiderRig: 8 legs in two alternating sets, see-through body with full-opacity eyes), Skeleton (range 8 + line of sight over `+`, one-hand wind-up with a glowing purple bone, 20 t/s non-homing bone, 20-tile flight; `skeleton_strafe`: strafing bones miss, standing still gets hit), enemy shots (`weapons/projectiles.py`, swept), player slow status (strongest wins; webs 35%, frost wisps), Energy Shield (combat.hit_creature: whole hit absorbed, 0 coins, no push / cancel, Shotgun `blast` hook, counts toward pierce; cyan bubble + pop), Max Ammo (carrier picked at round start in wave 2+, drop room-side / nearest floor, 30 s, blink 5 s, fills every gun, minimap icon, "Max Ammo!"). Rounds 3 / 5 / 6 play with only real creatures; Max Ammo dropped on 3, 6 (rounds_sim: 6 drops, victory at 480.8 s). Crowd + 10 new creatures: frame avg 7.1-7.9 ms. Fixed an old render bug: `set_alpha(None)` on a per-pixel-alpha surface turns its transparent parts into black boxes on the next blit (decal / plank fades, door glow, death fade): now `set_alpha(255)`. Extra tools: `spawn <key> [n] [shield] [maxammo]`, `drop maxammo [at=]`, `pickups [clear]`, `webs [clear]`, `slow <amount> [s]`, `enemyshots [clear]`. How to check: `spiders` (sprint vs walk, step on webs: slowed + wisps, translucent ones flash when hit); `skeletons` / `spawn skeleton 3` and strafe its bones, hide behind the piano; `shield_matrix` (first bullet: 0 coins, cyan pop; at 9 s knife a shielded Zombie mid-wind-up: no cancel); `max_ammo` (closet kill lands room-side, walk on it); `round 3`, `round 5` |
| 14 | Bombers, Bats & Tank | ★ | 🔍 | 2026-11-25 | `py -m dev.check` green (427 pytest, validate incl. 63 required looks + 89 sounds, smoke 44 scenarios). Bomb Skeleton / Volatile (fuse = the row's 0.3 s wind-up at 1.5 tiles edge to edge, keeps chasing in state `fuse`, knife cancels + knocks away, blast 2.5 tiles with line of sight through `systems/explosions.py`: player hit with armor pierce, creatures 25 x HP scale + 1.5-tile push, 0 coins, never into closets; killing a Bomb Skeleton defuses it, a Volatile explodes when killed; dev kills never explode), Bats / Zigzag Bats (flying field `world.flow_fly` on `+`-walkable tiles, built only while bats live, sharing the per-frame budget half / half; zigzag = sideways velocity on top, same forward speed, only in open space), bat packs (split evenly, whole pack per barricade, extra packs queue, BAT_PACK_GAP inside a pack, a pack counts as one for "never more barricades than creatures", held bats are packed again on release), Tank (limb rig drawn bigger, stats do the rest). Rounds 1-9 spawn no stand-ins (rounds_sim: 0; victory at 479.2 s, 52,005 coins as before). **bats_deadend_r13h** (Hard, Kitchen, cap 45, F10): frame avg 7.7-9.7 ms, max 17.7 ms; 3 packs per wave on 2 barricades, the third queued; at 45 s the held 45 are re-dealt from the Dining Room. **perf_fullmap** + 20 bats: frame avg 7.6-8.7 ms vs 6.3-7.2 ms without (flow max 3,000 tiles / frame). **stress150** (diagnostic): frame avg ~17 ms. Exe 36.5 MB, rebuilt, runs `bombers` from another folder. `bomber_knife`: one knife = one cancel; it comes back during the 2 s cooldown and the second fuse blows (by design). Extra tools: `overlay flowfly`, `anim fuse`, `ai` overlay shows the fuse + blast ring. How to check: `bombers` (knife a fusing one: cancelled; shoot a Volatile close: it blows); `bats` (they cross the tables, not walls; zigzag weave; `overlay flowfly`); `tank`; `round 8`; `bats_deadend_r13h` with F2 |
| 15 | Shotgun, Sniper, Rifle, Rainbow Rifle | ★ | 🔍 | 2026-11-26 | Built together with 16. `py -m dev.check` green (485 pytest, validate incl. 79 required looks + 112 sounds + weapon texts, smoke 51 scenarios). **lane_guns** (one mag each into a pinned infinite dummy): Pistol 125.0, Rifle 200.0, Rainbow 144.0 (doc 142, +1.4%), Shotgun 228.6 point-blank (48 hits in 6 blasts), Sniper 150.0, Ray Gun 100.0, Laser 188.3: all within 5% of doc 05 §5.2. **lane_shotgun** = the distance table (6 / 4 / 5 off-center / 4 / 2 / 0 pellets) measured from the shot origin (§9 #19). Shotgun: fixed 60° fan of 8, pellets resolved left to right against live creatures (overkill pass-through, the 5-pellet kill pays exactly 50), 0.15 push per pellet along the aim (§9 #20), one blast = one shield hit. Sniper pierce 1, a shield takes a pierce slot (`shield_guns`). Rainbow: 3-round bursts 0.06 s apart, 0.36 s burst to burst, stopped by sprint / empty mag / switching (§9 #21), 1.8 s reload. Duplicate `weapon X` refreshes X in its own slot (never two of one gun). Swap spam Sniper + Shotgun: ~320 DPS over 10 s. Lane bursts now count per shot (a blast = one shot); dummy panel lists one row per weapon. crowd + Shotgun spam: frame avg 6.9 ms (Pistol 6.1-6.6). Known: nanosvg renders horizontal gradients written `x2="1"` flat (last stop color); new SVGs use percentages, older props / pistol icon / Max Ammo still have it (left as they were checked). Extra tools: `aim angle <deg>`, `dummy ... origin=center`, `spawn ... tier=<n>`. How to check: `lane` with `weapon shotgun\|sniper\|rifle\|rainbow` (dummy panel bursts; Shotgun markers W); `lane_shotgun`; `swap_spam`, then by hand: `weapon sniper slot=1; weapon shotgun slot=2`, 1-click-2-click and the mouse wheel; `shield_guns` |
| 16 | Ray Gun, Laser Pistol, Hammer, Red Light Saber | ★ | 🔍 | 2026-11-26 | Built together with 15 (same checks). Ray Gun: unlimited range (stops at walls; capped at the map diagonal), pierce INF, red beam lingering 0.15 s; hits dummies past 30 tiles. Laser (`weapons/laser.py`, pure): heat stored as shots, 7th in a row overheats, 4.7 s lock while the bar drains, cools 50% of the bar / s after 0.4 s (also holstered), R does nothing, Max Ammo ignores it; HUD heat bar (7 segments white -> orange -> red, flashing red + OVERHEAT), crosshair ring fills during the lock. `laser_heat`: overheat at 1.4 s, fires again at 6.1 s (4.7 s), then three bursts of 6 with 2.2 s pauses never overheat. Hammer: 120°, 2.2 tiles, 5.0 push, 3 s, cancels fuses. Saber: 60 dmg, 0.6 s, 1 kJ per swing hit or miss, empty = hilt bash (15 dmg, 2 s, saber push), Max Ammo recharges, red trail, HUD "100 kJ" red at <= 20, "0 kJ – hilt"; never cancels a wind-up / fuse (`bomber_saber`: tier-3 bomber 90->30 HP keeps fusing and explodes; the Hammer cancels the next one). Melee lane: knife 7.5 / hammer 5.0 / saber 100.0 DPS (doc 05 §5.3). 24 new placeholder sounds (overheat / cooled / hilt included). Exe 36.8 MB, rebuilt, runs `lane_guns` from another folder. How to check: `lane` with `weapon ray_gun\|laser`, `melee hammer\|saber`; overheat the Laser (hold the trigger), switch away while hot and back; `battery 1` and swing twice (second = hilt, 2 s); `lane_melee`; `bombers` with `melee saber` / `melee hammer`; `bomber_saber` |
| 17 | Lucky chest | ★ | 🔍 | 2026-11-26 | `py -m dev.check` green (483 pytest incl. 27 chest tests, validate incl. chests: 7 spots in 7 rooms, first move from each start chest has 2 rooms, 82 required looks + 120 sounds, smoke 53 scenarios). `systems/chest.py` (pure): active chest from `setup` among Music / Dining / Trophy, pool = built weapons minus Pistol / Knife / owned (8 now), hidden no-repeat for Normal / Eliminate only (skipped if it would empty the pool), prices 700 / 1,050 / 1,750 / 2,800, small-pool guards (option disabled before payment; a refused roll keeps coins and uses), roll drawn at payment (`chest` stream), 3 s cycle / Exact instant, 20 s wait (flicker last 3 s, ring), E take (free slot, else the held gun; full + melee in hand = "Hold a gun to replace it."; melee replaces melee; comes full), F dispose (in range), expire; after the 3rd use is done it moves (first move: rooms <= 1 closed buyable door from the unlocked ones, gates no way through; later: any other room), announced + map icon via `visibility.announce`. Locked chest: "Where is the chest?" -> "The lucky chest is in the [Room]." Menu: `widgets.PausingMenu` (new shared base for centered pausing menus: dim, fade + glow, title, Esc / E close, number keys, mouse; state lives in the world, pause owner `chest`) + `ui/menus/chest.py` (4 options, grid with icon / name / line, owned grayed, Eliminate picks crossed red, Enter = Roll, Backspace = Back). Look: 3 SVGs (chest, open, chains), cycling icons and the floating weapon drawn after the lighting with a light outline (the icons are dark metal), chains drop / fall off on a move, locked chests gray on the maps. 8 sounds. Exe 37.1 MB, rebuilt, runs `chest_auto` from another folder. Extra tools: `chest open|close|roll|take|dispose|move|moves|rooms`, `chest menu <view> [weapons]`, `press f`, overlay `chest`, panel `chest`. How to check: `chest_cycle` (E at the chest: try all 4 options, E take, F dispose, let one expire = 20 s, watch it move + the announcement + Tab map; `coins 0` and E: red prices; walk to the Dining chest: "Where is the chest?"); `chest_auto` headless; `py main.py` and roll for real |
| 18 | Power switch & first tasks | ★ | 🔍 | 2026-11-26 | `py -m dev.check` green (509 pytest incl. 26 power tests, validate incl. power: 1 switch spot per candidate room, 1,000 instances of Quick Math / Timing Bar x Easy / Hard, 86 required looks + 128 sounds; smoke 56 scenarios). `systems/power.py` (pure): switch drawn from `setup` after the first chest (old seeds keep their chest), only it gets a map icon, the other spots are empty floor; power menu state in the world (pause owner `power`): offer of the built tasks (only 2 built -> both shown, 'new offer differs' skipped + logged, §9 #13), kept on close, Start pays 875 for 3 attempts, instructions with real numbers, Ready starts the task on the TASK clock (stops only under the pause menu / console), fail -> 'Failed – attempt X/3' + solution + Try again (a new instance), 3rd fail -> solution + Close -> 'Try again.' (§9 #22), refused without coins (red price, grayed Start), win -> menu closes, lever up + sparks + amber bulbs, lights flicker on from the switch room, 'The lights return.'. `tasks/` (pure): framework (LocalDraw / StreamDraw, time limit, hearts, typed answers), Quick Math, Timing Bar (marker = pure function of task time). `ui/menus/power.py` on `widgets.PausingMenu` (new `covered()`: a running task's Esc opens the pause menu over it). 2 SVGs, 8 sounds. perf_fullmap frame avg 6.8-7.2 ms (unchanged). Exe not rebuilt (no new asset type). Extra tools: `afterframes <n> <line>` (menu automation: the game clock is paused), `pause on|off`, `power open|close|start|ready|again`, `task type|enter|solve|space`, overlay `power`, `panel power` (menu, offer, payment, task), long `after` lines echo one summary on screen. How to check: `power_flow` (875 coins): E, close, E (same offer), Start, fail 3 times (Try again / Close -> 'Try again.'), E: refused, `coins +875`, pay again, win, watch the lights; Esc during a task = pause menu (`panel clock`: task clock stopped); `task_screens`; `task timing_bar hard`, `task quick_math`, `task answer on`; `power_auto` headless |
| 19 | Clue note & two more tasks | ★ | 🔍 | 2026-11-26 | `py -m dev.check` green (524 pytest incl. 15 clue/task tests, validate incl. clues: 93 clues / 31 per room / styles as doc 07 §4 / data file up to date / 35 spots / tallest panel M26 262 px corner & Tab map + 1,000 instances each of Aim Test & Signal Conflict x Easy / Hard, 85 required looks + 132 sounds; smoke 60 scenarios). `tools/extract_clues.py` -> `mortui/data/clues.py` (plain, capitalized first-letter, numbers-only `·`, acrostic lines). `systems/clue.py` (pure): branch (33% Music Room / 67% Dining + Trophy, first opened keeps its note and removes the other at once) + clue from switch room's pool drawn from `setup` after the switch; reveal <= 7 tiles + LOS (`#` and `O` block, `+` doesn't), 0.5 s fade in/out, no map icon, E picks up, C toggles panel (never pauses), shown next to Tab map; round-1 rumor in first 2 normal matches (`power_hint_matches` in `save.json`, test mode in-memory save never counts, dismissed with E / click eaten). `tasks/{aim_test,signal_conflict}.py` (Easy + Hard): 4 tasks now built so the full "never same 3" offer rule applies; 1 SVG (`clue_note`), 4 sounds. Exe 37.4 MB, rebuilt (`mortui/data/clues.py` + new assets), runs `clue_auto` from `%TEMP%`. Extra tools: `clue [<id>]`, `clue spot`, `clue give`, `clue panel`, `clue browse` (`<- / ->`), `hint reset`, `rumor [on|off]`, `task click`, `task dir`, `clue` overlay, `match` panel clue/rumor lines. How to check: `clue_branch` (buy Dining door -> Trophy note gone, hidden behind table at 5 tiles, walk east to fade in, E pick up, C toggle, Tab map); `clue browse` (flip all 93); solve one clue with the Tab map; `task aim_test hard`, `task signal_conflict`; `rumor_r1` (or 3 normal matches: rumor after round 1 in matches 1–2, gone in match 3) |
| 20 | Side panels & simple perks | ★ | 🔍 | 2026-11-26 | `py -m dev.check` green (541 pytest incl. 17 perk tests, validate incl. perks: 13 stations, one per perk, all in rooms, whole-coin prices; 101 required looks + 137 sounds; smoke 64 scenarios). `systems/sidepanel.py` (pure, state in `world.panel`): non-pausing side panel framework: E at a station opens it, 1 / 2 / 3 / Q select inside, E buys on key-down only (holding E from opening never buys; the E key's own press logic, so `press` does the same), Esc closes (the router eats it: a second Esc = pause menu), walking past INTERACT_RADIUS + MENU_CLOSE_MARGIN closes it (checked before E each step), no shooting / swinging while open (weapons.update), the mouse belongs to it (clicks / wheel eaten, system cursor shown). `systems/perks.py` (pure): 13 stations, 8 built (the other 5 say 'Coming soon' and don't sell), prices PERK_PRICES x 1,000, needs power ('Needs power' prompt + refusal), 'Owned', red price + grayed Buy; 3 slots + replace screen (choose the perk to give up; payment, removal and the new perk together; its effect ends at once); +1 Perk Slot always buyable, never on the replace screen. The 8: Quick Fire (fire_interval / 1.2, bursts burst-to-burst), Speed (+0.15 / +0.10 through `player.combine_speed`, caps), More HP (+8, fills the new hearts; losing it clamps HP), Golden Bullets (shuffle bag on the `perks` stream, 1 lucky in 10 kills, +100 x coin_mult, gold flash + '+100'), Slow Bullets (creature slows in `systems/status.py`, strongest wins, restarted per hit, not from enemy blasts / DoT, bosses immune), +1 Perk Slot, Fast Hands (reload x0.25, switch 0.01 s), Barricadman (0.5 s / 0.4 s, 30 coins a plank). Look: 14 SVGs (station cabinet + 13 perk badges), bottle drawn in the perk color (dark without power, glowing with it), plaque badge, HUD perk icons in buy order with dashed empty slots, tonic drink (gun down, bottle to the head) + color pulse, frost wisps on slowed creatures; 5 sounds. perf_fullmap unchanged vs HEAD on the same machine (work avg ~7.6-9.6 ms both). Exe not rebuilt (no new asset type). Extra tools: `perks`, `perk <key> [replace=]`, `perk remove <key|all>`, `perk buy|select <n>|close`, `golden`, `golden next`, `cooldowns reset` (hook list, nothing to reset until shield / Bob / stab / Wrath exist), overlay `perks`, `match` panel golden bag, `player` panel perks + repair, `weapons` panel intervals / reload + perk rows. How to check: `perk_shop` (power on, 20,000 coins: E at Quick Fire, walk while it's open, can't shoot, E buys; `tp #38`, `#58`, then `#45` -> replace screen, 2 + E; `tp #49` +1 Perk Slot, `tp #117`: no +1 Perk Slot row; walk away / Esc closes without buying; `tp #66` Coming soon; `power off` -> Needs power); `perk_golden`; `perk_slow`; `perk_auto` headless |
| 21 | Upgrade Machine | ★ | 🔍 | 2026-11-26 | `py -m dev.check` green (577 pytest incl. 36 upgrade tests, validate incl. upgrades: 1 machine in the Kitchen, 10 weapons x 3 levels, damage steps, prices = doc 11 §4.5, texts; 100 required looks + 142 sounds; smoke 68 scenarios). `weapons/upgrades.py` (pure): `WEAPONS[*]["upgrades"]` = 3 rows (general part: damage, total ammo / magazine, heat shots, knockback, battery; `unique` name), every weapon read through its EFFECTIVE stats (`wb.wstats`, never cached, so F5 works). `systems/machines.py` (pure): Upgrade Machine side panel (kind `upgrade` on the slice 20 framework): starts on the held weapon, 1 / 2 / Q pick, E buys the next square (refills that weapon, Laser heat to 0), bought squares clickable to read, MAX, red price + grayed Buy, Needs power, walk away closes; prices `economy.upgrade_price` (base x adjust, rounded to 25). Unbuilt uniques (16 of 20) sold with general-only text + `stand-in upgrade` log. Pistol U2 / U3: every shot a pair on the burst timer (0.05 s, 2nd bullet 50% / 100%, 2 ammo, 1 left = 1 shot). Knife U2 light feet (+0.10 / +0.07 while held), U3 stab (right click, click buffer, 120 dmg to the nearest creature in the knife arc, no push, 12 s cooldown hit or miss, red bar under the Q box, rig thrust) + bleed. `systems/status.py`: stun (restarts, cancels wind-up / fuse / plank hit, bosses + dummies immune; no source until slices 27-28) and damage over time (`world.dots`, DOT_TICK 0.5 s, strongest per kind, ticks pay coins, reach into closets, Golden Bullets counts them). Look: forge SVG (burners glow + gauge with power, sparks on buying), stun stars, bleed drips, HUD upgrade pips per weapon box, heat bar up to 10 segments; 5 sounds. **r6_package**: 4,968 coins buy roll + weak chestplate + 3 doors + weak helmet + power for real, 118 left. perf_fullmap work avg 6.8-7.5 ms (same as slice 20). Exe not rebuilt (no new asset type; the exe draws the machine as a labeled shape until the next rebuild). Readings §9 #23-24. Extra tools: `weapon <key> u0-u3`, `melee <key> u0-u3`, `upgrades`, `upgrade prices|buy|select|view|close`, `click right`, `stun`, `bleed`, `dots`, overlay `machines`, `cooldowns reset` (stab), weapons panel upgrade rows. How to check: `upgrade_shop` (E, buy Pistol U1-U3, Q + Knife U1-U3, click a bought square, walk away; `weapon rifle` + upgrade it: U2 / U3 general-only text; `coins 0`: red price; `power off`: Needs power), then shoot (pairs) and stab (right click) something; `knife_stab`; `r6_package` + `ledger`; `upgrade_auto` headless |
| 22 | Round 10 boss | ★ | 🔍 | 2026-11-26 | `py -m dev.check`: validate + smoke (76 scenarios) green; pytest 570 passed incl. 22 boss tests, the 35 failures are the uncommitted weapon tuning in `balance.py` (same list before this slice). Validate: bosses (gates round_10 / after_boss around the Ballroom, 3 barricades; big-body field 20,888 tiles joins all 11 rooms, the arena whole with the gates shut; brood fits within 8 tiles), round report: round 10 = doc 11 with the boss (4,766.5 / 6,732), 107 required looks + 151 sounds. `bosses/queen.py` (pure): the Queen on the basic creature (BOSSES stats fixed per difficulty, 4,000 / 5,000 HP, x1.2 damage Hard, armor pierce 0, kb_resist 0.9, hitbox 2.5), drop entrance (lands at 1.1 s with a shake) = phase 1's summon, HP lock via `clamp_damage` in combat.hit_creature (locked / invulnerable hits pay 0, gray shimmer + clink), summon 2 s, ranged mode with 3+ brood (keeps 6-9 tiles, strafes, web 0.45 s wind-up -> purple glob: 30% slow 2 s + cobweb where it lands), melee mode / no-hug bite (0.25 s, dodge rule), immune to stun / DoT / Slow Bullets / cancels; `brood_spots` (3-8 tiles, ring grows to 12, >= 5 from you, 2 apart). `systems/boss.py`: gates (round_10 opens when round 10 begins + message; lock-in at 3 tiles in slams both; boss dead -> round_10 opens, after_boss once the Library is unlocked), lock-in drop 10 tiles toward the middle, phases (egg sacs 1 s, the director's wave n, Max Ammo at phase 3), death drops untriggered waves, `heaven_closed` hook (+ 12b refusal text) for slice 35. Director boss mode (waves wait for phases, `allowed_rooms`, cap ignores brood + boss). `world/flowfield.BigBody`: clearance by bit-row erosion (19 ms full rebuild, also on door changes), rooted at the nearest valid tile, only while she lives. Look: QueenRig (5 SVG parts + eggs wobbling in the sac, thread + shadow drop, summon pulse + glow, web tilt / bite lunge, melee leg cycle, death curl + deflate), egg sacs swell / burst, boss bar (name, phase ticks, the lock line silver, HP trail, gray rim while she can't be hurt); 9 sounds. Fixed an old barricade bug: a 2nd 2-tile creature spawned where the 1st was heading in a 4-wide closet and both stuck (now it spawns at its own opening). rounds_sim: victory at 484 s, round 10 in 15 s. Fight frame avg ~8 ms (headless, busy PC); lock-in hitch ~50 ms once; QueenRig load 24 ms. Exe not rebuilt (no new asset type). Readings §9 #25-29. Extra tools: `boss start|enter|kill|expect`, `boss autoenter|aim`, `autokill noboss`, `anim drop|summon`, panel + overlay `boss`. How to check: `r10_gate` (walk in: gates slam, she drops), `r10_phase3` (summon, eggs, Max Ammo; shoot into the lock), `r10_fight` (no god: win it), `r10_auto` headless; after her death `door all` -> Library gate opens |
| 23 | Specialis & Rota Fortunae | ★ | 🔍 | 2026-11-26 | `py -m dev.check`: validate + smoke (80 scenarios) green; pytest 599 passed incl. 29 new (`test_machines_gamble.py`), the 35 failures are the same list as before this slice (the weapon tuning committed in `a`). Validate: machines (1 Specialis in the Ballroom, 1 Rota Fortunae in the Alchemy Lab, fair odds for all 4 bets, whole-coin payouts, texts), 109 required looks + 156 sounds; balance refuses to load an unfair wheel. `systems/machines.py` Specialis: side panel (1 Ammo refill 1,000 / 2 Dragon's Wrath 4,000, E buys, Needs power), refill = `fill_all` (grayed + "Ammo already full" when everything is full, Saber battery counts), Wrath kills every creature whose hitbox reaches 12 tiles (walls / closets / shields ignored, bosses + `boss_part` safe, dummies too), no coins, no Golden Bullets, no Volatile blast, counts as kills; 1 per round by round number ("Used this round"), "No creatures nearby" warning, `cooldowns reset` frees it; fire ring 0.7 s out to the radius. `systems/gamble.py` (pure): wheels spread evenly (Even R/B alternating, Lopsided R B B), bet steps of 10 / min 10 / Max = coins rounded down capped 3,000, Spin pays the bet, closes the menu, segment drawn on the `gamble` stream at payment, 3 s on the game clock, settles in `world.update` wherever you are (win = `gamble` income), one spin at a time ("The wheel is still spinning."), wheel angle a pure function (machine + HUD panel show the same spin, the pointer always stops on the drawn segment), round-8 rumor once per match for 8 s. UI: `ui/menus/specialis.py`, `ui/menus/rota.py` (wheel rows, Red / Black, odds "Chance 1/3 · pays x3", - bet + Max, Spin; keys 1 / 2 wheel, 3 color, -/+ and the mouse wheel bet, Q Max) + HUD wheel panel (left middle, "+600" gold / "-3,000" red in the UI font, fades). Look: 2 SVGs (bronze dragon + urn, eyes / urn glow with power; stone pedestal) + the wheel drawn with pygame.draw on it; 5 sounds. Frame ~7-9 ms during the Wrath ring with 13 creatures (headless, same as the slice 22 fight). Exe not rebuilt (no new asset type; the exe shows both machines as labeled shapes until the next rebuild). Readings §9 #30-31. Extra tools: `specialis`, `specialis select|buy`, `wrath targets`, `wrath now`, `gamble`, `gamble odds|next|spin|rumor`, `rota wheel|color|bet|max|spin`, `machines expect`, panel `machines`, overlay `machines` (Wrath radius + targets while its panel is open). How to check: `rota_shop` (spin both wheels, Max, E while spinning, walk out during a spin: it still pays; `gamble next win`), `specialis_shop` (ammo card grayed, `ammo 2 reserve=0` then refill; Wrath on the crowd: shields die, the 2 at 16 tiles live, buy again -> Used this round), `rumor_r8`, `machines_auto` headless |
| 24 | Main menu & settings | ★ | 🔍 | 2026-11-27 | `py -m dev.check`: validate + smoke (82 scenarios) green; pytest 607 passed incl. 8 new (`test_settings.py` + a parser test), the 35 failures are the same weapon-tuning list as before. Validate: settings (7 with labels + step-aligned defaults, 15 controls rows, music 1 menu + 10 match, enabled), 158 sounds. Main menu (`scenes/main_menu.py`, `ui/menus/main.py`) replaces the start screen: MORTUI over the dim Music Room (a world nobody plays in, normal renderer, power off, player hidden, camera sways `MENU_DRIFT_*`, `MENU_BG_DARKEN`, fades in), pages main (Play · Settings · Controls · Quit) / play (Easy · Hard · Back) / settings / controls (doc 00 §2 list); number keys, Enter, Esc / Backspace = back (does nothing on the main page). Settings page (`ui/menus/settings.py`, also in the pause menu: Resume · Settings · Quit match): 3 sliders (drag, wheel, Left / Right, 5% steps) + Display Window / Fullscreen, Hints, Screen shake, FPS counter; every change goes through `App.change_setting` (`settings set` and `save set` too): applied at once, saved only on a real change. Settings are `save.json` keys (`balance.SETTINGS`); an older save gains them, bad values fall back / clamp. Fullscreen = SDL desktop fullscreen on the same 1280x720 surface (1366x768 here, clean both ways). Hints off drops `hint` messages (the hints themselves are slice 43). FPS counter left of the minimap. Music on (`AUDIO_MUSIC_ENABLED`): menu loop on the menu, match tracks in a match, volumes live. Menu open ~0.5 s (the background bakes only the 9 chunks the drift can show, ~180 ms; full map ~480 ms); menu frame ~4.5 ms headless. Fixed an old parser gap: free-text commands now take known `key=value` options before the text (`announce kind=hint ...`). Exe 82.5 MB (music bundled), rebuilt, runs `settings_flow` from `%TEMP%`, menu music plays. 1 sound (`ui_slider`). Extra tools: `menu [page]`, `settings`, `settings set|reset|expect`, `fullscreen`, `pause settings`, panel `settings`. How to check: `py main.py` -> Settings: drag the volumes (hear the tick / music), Fullscreen, FPS on, quit, start again (still set); Controls; Play -> Easy, Esc -> Settings -> Back; `music next` in `--test`; beat your best round -> "New best!"; `settings_flow`, `main_menu` |
| 25 | Presentation mode | ★ | 🔍 | 2026-11-27 | Design agreed in the talk (§6 slice 25: part list -> slide list -> slide, no fixed order, PageDown / PageUp + ◀ ▶ buttons, Backspace reload, Esc back, nothing on screen, buddha on every slide, no scripts). `py -m dev.check`: validate (presentation: 7 parts, 36 slides OK) + smoke (115 runs = 79 scenarios + 36 slides; slides run by frame count since a task slide pauses on purpose) green; pytest 616 passed incl. 10 new (`test_presentation.py`), 36 failures = the same 35 weapon-tuning list + `test_shotgun_point_blank_burst_matches_doc_229`, broken by the uncommitted Shotgun `fire_interval` 0.70 -> 0.80 in `balance.py` (not this slice, left uncommitted). `dev/presentation.py` (PARTS + ALWAYS), `core/presentation.py` (pure parse / slide -> scenario), `scenes/presentation.py` (controller: start / stop, in-memory save, dev layer created hidden outside test mode and removed on leaving, SlideControls layer under console + dev keys), main menu pages `present` / `slides` (even columns of 7 max), `clue showcase <room>` (a note with its own text on every spot; 13 in the Dining Room), `power on instant=on`, app-level `later <frames> <line>` (survives scene changes), scenario `present_flow`, panel `presentation`, `--presentation`. Checked headless in source and in the exe (edited part name next to Mortui.exe shows; exe folder 82.5 MB); normal-mode script: dev layer only while presenting, gone after. **How to check:** main menu -> Presentation; open parts out of order, PageDown / PageUp and the ◀ ▶ buttons, Backspace, Esc up to the main menu; play a slide (you never die); then Play: no console (~). In `dist/Mortui/dev/presentation.py` rename a slide, restart the exe, see it. |
| 26 | Class build (submission 1) | ★ | ☐ | | |
| 27 | Upgrades A: Shotgun, Sniper, Rifle, Rainbow | | 🔍 | 2026-11-27 | Row expanded into the template (§6, under the table). `py -m dev.check`: validate (new `uniques` check: 8 built, each on its weapon, U2 rows change what they promise, trail schedule, lone 45 / 30 / 15 / 0 %) + smoke (84 scenarios + 36 slides) green; pytest 647 passed incl. 31 new (`test_uniques_a.py`), the 36 failures are the same weapon-tuning list as before (2 slice 21 tests moved their stand-in example from the Rifle to the Ray Gun). `weapons/uniques.py` (pure): Shotgun U2 10 pellets (data, 1.5 push) / U3 glancing stun (1-2 LANDED pellets, survives -> 0.6 s; shields, kills, bosses, dummies: no); Sniper U2 pierce 3 (data) / U3 headshot (ray within 0.35 r of the center -> x2, each pierced creature on its own, white-gold spark + CRIT, no crit through a shield); Rifle U2 0.12 s (doc x0.8 of the tuned 0.15, §9 #34) / U3 lone target (+45 % -15 % per other creature within 3 tiles center to center, §9 #32); Rainbow U2 / U3 trails (bursts counted per gun, every 4th slow, offset 2 speed, along the burst's first bullet, 1 tile, 3 s; slow 30 % + 0.25 s linger, strongest counts, bosses immune; speed +0.25 / +0.20 for 2 s, restarted while touching, §9 #33). Hit log lines carry a note (CRIT / lone target). Looks: `render/uniques.py` (frost-white / rainbow shimmer, crit spark + pop-up), 3 sounds. Extra tools: `uniques`, `uniques expect`, `trails [clear]`, `trail slow|speed [len]`, overlay `uniques`, weapons-panel unique lines, player-panel boost. Exe not rebuilt (no new asset type). **Open question:** the speed trail starts at your feet, so firing it always gives the boost (§9 #33). **How to check:** `uniques_a` (headless, all 8), `uniques_look` (the looks); by hand `lane` + `weapon sniper u3` (center a dummy: CRIT), `weapon shotgun u3` + `spawn zombie` a few tiles off (graze it: stars), `weapon rifle u3` + `overlay uniques` (lone dummy vs crowd), `weapon rainbow u3` (hold fire; walk onto the rainbow trail: faster; zombies on the white one: slower); `upgrade_shop` with `weapon shotgun`: the real texts. |
| 28 | Upgrades B: Ray Gun, Laser, Hammer, Saber | | ◐ | 2026-11-27 | In progress |
| 29 | Poison Zombie & Splasher | | ☐ | | |
| 30 | Carrier / Baby & Latching Hound | | ☐ | | |
| 31 | Pulse Cannon | | ☐ | | |
| 32 | Slime Gun | | ☐ | | |
| 33 | Tech Charge | | ☐ | | |
| 34 | Robotic Boomerang | | ☐ | | |
| 35 | Hard perks | | ☐ | | |
| 36 | Bob the Builder? | | ☐ | | |
| 37 | Tasks A: Code Lock, Color Sequence | | ☐ | | |
| 38 | Tasks B: Box Count, Typing | | ☐ | | |
| 39 | Task C: Integral | | ☐ | | |
| 40 | Task D: Relay Logic | | ☐ | | |
| 41 | Round 20 blob A: hunt & attacks | | ☐ | | |
| 42 | Round 20 blob B: split, fuse & victory | | ☐ | | |
| 43 | Menus & hints polish | | ☐ | | |
| 44 | Feature freeze & final submission build | ◆ | ☐ | | |
| 45 | Final art & sound (phase 7) | | ☐ | | |

- **★ = needed for the class presentation** (slices 0–26). Slice 26 is a complete, submittable build: if the deadline comes early, it is the submission.
- **◆ = the real final submission** once there is time: slice 44 needs at least slices 29, 30, 41 and 42, so the game is the full designed game, won by killing the blob, on both difficulties.
- The rest is nice-to-have. Order rules for them → the **Needs** column in §6.

---

## 1. Working rules (every thread)

### Start of a slice
1. Read `CLAUDE.md`, §0 (status), §1–§3 of this plan, and **your slice** (§5–§6). Read only the design-doc sections your slice lists under **Read**, not every doc.
2. If a slice you depend on is not ✅, or lists a blocking bug, tell the user before starting.
3. **Nice-to-have slices (27–45) are written short.** Your first commit expands your row into the full template of §5 (files, balance, test mode, pytest, done when, how to check), right under the table. Then build.
4. If the slice looks bigger than the size rule below, split it **before coding**: write `N b` under it in §6 and add a status line.
5. Set your status line to ◐ and commit it with the first code commit.

### While building
- Follow `CLAUDE.md` (its content → §8).
- **Small commits straight on `main`**, one or more per working step, each leaving the game runnable. Message: `slice N: <what>`.
- **Placeholders are part of the slice:** the SVGs, part rigs, `pygame.draw` effects, `audio.play` hooks and placeholder sounds for what the slice adds are made in the slice. No separate sprite step until slice 45.
- **The feature checklist** (doc 13 §1) for everything you add: its **commands**, its **state** in a panel / inspector, an **overlay** if it has geometry, its **log events**, a **scenario** for edge cases, a **load check** for its data (and the matching check in `dev/validate.py`).
- **Content registries:** creatures, weapons, upgrades, perks, tasks and bosses are registered by key. Anything not built yet uses its **stand-in** (§2.6), so the game stays playable and nothing references missing code.
- **Texts** come from `mortui/data/texts.py` (12b), never typed into UI code.

### End of a slice ("done when")
1. **Checks green:** slice 0 → `py -m pytest -q` + the exe test; from slice 2 on → `py -m dev.check` (pytest + `dev.validate` + `--smoke`); slice 1 → pytest + a manual console check.
2. The slice's **Done when** list is all true, checked by the thread with automation (`--run … --shots … --quit --hidden`) where possible. **Look at the screenshots.**
3. The user has played the **How to check** list and is happy (or the problems are written as known bugs).
4. If the slice added an asset type, a library or a data file: **rebuild the exe** (`py tools/build_exe.py`) and launch it once.
5. Update the status line (✅, date, notes, measured numbers, known bugs) and commit.

### Sizing
A slice touches **1–3 systems**, about **1,000–2,000 new lines**, and has **one main scenario**.

---

## 2. Architecture

### 2.1 Who talks to whom

```
main.py ── flags ──► App (window, loop, dt cap, timescale, scene stack, pause owners)
                       │
                       ├── Scenes: Start / MainMenu · Match · Stats · Presentation (slice 25)
                       │
                       └── Match
                            ├── World ............ pure state: map state, doors, entities, wallet,
                            │                      round state, clocks, rng streams, perks, power…
                            ├── Systems .......... logic only, no drawing. Plain functions:
                            │                      give_weapon, set_round, spawn, power_on,
                            │                      teleport, open_door, buy_perk, …
                            ├── Events ........... world.emit("hit", …) ─► Effects, Audio,
                            │                      Dev log / coin ledger, Stats   (one way)
                            ├── Renderer ......... reads World only: chunks, entities via the look
                            │                      chain, effects, lighting + room darkness
                            ├── UI ............... HUD, prompts, messages, menus. Reads World,
                            │                      calls system functions, never edits state
                            ├── Commands ......... registry + scenario loader (always present:
                            │                      scenarios, presentation and test mode use it)
                            └── Dev layer ........ console, dev keys, overlays, panels, inspector,
                                                   watermark, automation: on with --test, and
                                                   while Presentation mode runs (§9 #8)
balance.py ◄── read by everything as balance.X (hot reload swaps values in place)
```

- **Systems never import** the renderer, UI, audio or pygame drawing. They change World state and emit events.
- **Every way in is the same function.** Keyboard input, menus, console commands, scenarios and presentation scripts all call the same system functions (doc 00 §3, doc 13 §1).
- **Events are one-way.** Renderer effects (tracers, particles, shake), `audio.play`, the event log, the coin ledger and the match stats subscribe to events. They never change gameplay.
- **Objects describe themselves:** `look` (asset key), `state` (`idle`, `walk`, `windup`, `attack`, `hurt`, `dying`…), `state_time`, `facing`, position, hitbox radius, `debug_info()`.
- **Audio from day one:** `mortui/audio.py` exists from slice 1 as a silent stub (`audio.play(key)` does nothing when the sound is missing). Every slice registers its sound keys; real placeholder sounds arrive in slice 10.

### 2.2 Loop, clocks, input
- **Variable `dt`**, capped at `balance.DT_CAP` (0.05 s). Paused time is dropped. Timescale > 1 splits a frame into several sub-steps, each under the cap.
- **Automation runs a fixed step** (1/60 s per tick, no real time), so *same seed + same scenario + same commands = the same result*, positions included (§9 #3). `--run` and `--shots` count **game time** (doc 13 §11); every automated run also has a **tick budget**, and if it runs out (e.g. a pause owner never closes) it fails and prints the scenario and the pause owner.
- **Game clock** stops when any **pause owner** is active (`menu`, `chest`, `power`, `console`, `freeze`, `pause`). The **task clock** runs only while a power task is active and not under the pause menu.
- **Input router:** one place decides who gets each event (console > pausing menu > side panel > game). Closing a screen **eats** that click / key (doc 00 §3). Gameplay keys are read on key-down where the design says "press".

### 2.3 Map state, window & drawing
- **Map state** (`world/mapstate.py`) is built from `MapData` and keeps a **dynamic tile kind** per tile, because doors, gates and plank rows are `#` in the map file:
  - **Door / gate footprint:** closed = solid wall for everything; open = floor for walking, shots, line of sight and flow fields, and counts as both rooms (`MapData.rooms_at`).
  - **Plank row:** always blocks the player and every shot. A creature inside the closet may cross a plank tile only once its planks there are broken, and only outward (one-way exit).
  - **Closet tiles** (`.` in the file): creature-only space, part of their barricade's room.
  - Every change bumps a **map revision** number (flow fields and caches check it).
- **Tile → rooms table**, built at load: floor tiles → their room; `O` / `+` tiles → the room they sit in (flood from the floor); wall tiles → every room they touch; door / gate tiles → both rooms; plank and closet tiles → their barricade's room (`object_room`). Visibility, creature hiding, `room` and "seen" icons all use this table, never the raw letter.
- **Window:** `pygame.display.set_mode((1280, 720), pygame.SCALED | pygame.RESIZABLE)`: SDL letterboxes, scales on the GPU and maps the mouse back to 1280×720. The `window <w> <h>` command resizes through `pygame._sdl2.video.Window.from_display_module().size` (calling `set_mode` again would change the logical size). **Fallback** if SCALED misbehaves on a PC: draw to a 1280×720 surface and scale it ourselves (`render/screen.py`, mouse conversion in the same file). Mouse → world = internal position + camera.
- Windows DPI: call `SetProcessDpiAwareness` (ctypes) before `set_mode`.
- **Map chunks:** baked once into **32 × 32-tile chunks (640 × 640 px)**, a `VISUALS` value. Floors, walls, tints, props and the **floor under door, gate and plank footprints** are baked; doors, gates, planks and anything that changes are drawn **as objects on top**, never re-baked during play. Only chunks on screen are drawn.
- **Entities:** sorted by layer, drawn with `fblits`. Rotations cached per asset in **5° steps**; part rigs quantize their angles too.
- **Room darkness + lighting:** per-room masks come from the tile → rooms table (so walls, furniture and closets are lit with their room). Each frame, the per-room light values for the tiles in view are written into a small **32-bit** surface at tile resolution, smooth-scaled to the screen (`smoothscale` needs 24 / 32-bit surfaces), the light glows are added, and the result is multiplied (`BLEND_MULT`). Fades just change the per-room value.
- **Text cache:** a rendered text is kept until its value changes.

### 2.4 Assets: the look chain
`render/assets.py` resolves a `look` key to an image: **`assets/png/<key>.png` → `assets/svg/<key>.svg` (rasterized with `pygame.image.load_sized_svg` at the size from its hitbox × `VISUALS` scale) → a labeled shape**. Everything is loaded and `convert_alpha()`ed at load time, never during play. The `art` command forces one step. If SVG loading fails inside the exe, `tools/rasterize_svgs.py` pre-renders every SVG to PNG at build time (risk R3).

### 2.5 Balance & data files
- `balance.py`, `dev/scenarios.py` and `dev/presentation.py` are loaded **from file by path** (`core/loader.py`), and the loader puts `balance` into `sys.modules` **before any `mortui` import**. Hot reload loads the new file **on the side**, runs its load checks, and only then **copies its values into the same module object**, so every `import balance` sees the new values. Refresh hooks then run (doc 13 §9).
- **In the exe** these files sit **next to `Mortui.exe` as plain `.py` files** and are **excluded from the frozen bundle** (`--exclude-module balance --exclude-module dev`), so the copies next to the exe are the ones used. Balance values and presentation parts can be edited the night before without rebuilding (tested in slices 0, 25 and 26).
- **Rounds:** `design/04-rounds-list.py` stays the source of truth (doc 04 §8). `balance.py` loads `ROUNDS` from that file by path (in the exe: a copy named `rounds_list.py` next to the exe, made by the build). `dev.validate` checks the copy equals the source.
- **Clues and texts:** `tools/extract_clues.py` turns `07-power-clues.md` into `mortui/data/clues.py` (id, room, style, text, display rule); `dev.validate` checks ids and counts (93, 31 per room). `mortui/data/texts.py` holds the 12b texts, started in slice 6 and grown by each slice that shows text.

### 2.6 Content registries & stand-ins
So that **the game is playable at the end of every slice**:
- **Creatures:** every key in `balance.ENEMIES` exists from slice 5. A creature without its own behavior uses the **stand-in**: the basic melee chaser with **its own stats** (HP, speed, damage, hitbox, plank time, coin mult) and a labeled shape. So all 20 rounds can be played from slice 7, and each creature slice makes one more creature correct.
- **Boss rounds before their boss exists:** round 10 plays its `counts` as 4 normal waves and round 20 plays its `custom_waves` as 4 normal waves, both using `balance.STANDIN_BOSS_WAVE_INTERVAL` because their real `wave_interval` is `None`. Round 10's gate stays shut. **Killing everything in round 20 wins** (the victory screen exists from slice 9). A log line says `stand-in boss`. Round 20 keeps this stand-in ending on the normal play path until slice 42 switches to the real one.
- **Weapons:** the chest only offers weapons that are built. It opens in slice 17 when **8 chest weapons** exist, and still guards small pools: the no-repeat rule is skipped if it would empty the pool, Eliminate / Pick are disabled (before payment) when the pool is too small for them, and a refused roll never takes coins or a use.
- **Upgrades:** every weapon gets its general upgrades in slice 21. A U2 / U3 whose unique effect isn't built yet is still sold (the general damage steps are what keep hits-per-kill against the HP tiers), but it shows **general-upgrade-only text** ("Hits harder, bigger magazine.") instead of the 12b line, and logs `stand-in upgrade`.
- **Tasks:** the power menu offers only built tasks. With fewer than 4 built, the "new offer differs" rule (doc 07 §5) is skipped and logged.
- **Perks:** stations of unbuilt perks show *"Coming soon"* and are not sold.

### 2.7 Flow fields (the hard performance part)
A plain BFS over the whole unlocked mansion (~24.8k tiles) costs **~19 ms** in pure Python on this PC (measured by the Neon review), so a full rebuild can never happen inside one frame.
- **Ground field:** one arrow per tile (doc 00 §3), over **unlocked, walkable** tiles only, from the player's tile. Precomputed **flat neighbor array** (ints), BFS with a `deque`.
- **Budgeted and double-buffered:** the rebuild runs as a resumable job with a **node budget per frame** (`FLOW_NODES_PER_FRAME`, start ~3,000 ≈ 2 ms). Creatures use the last **finished** field. A rebuild is never aborted; while one runs, at most **one** newer request waits (the latest player tile). Each finished field is tagged with its **root tile and map revision**.
- **Close range:** a creature within `FLOW_DIRECT_RADIUS` tiles of the player with a clear walking line steers **straight at the player**, so a field a few frames old is never visible up close.
- **Wave selection** needs current walking distances (doc 04 §3.2): a wave start (and a held-back release) **waits** until a field with the current root and revision is finished (a few frames).
- **Bob wall (slice 36):** wall tiles cost `BOB_WALL_PATH_COST`, so the creature field becomes a **Dial's bucket queue**. **Spawn eligibility still uses plain walking distance** (doc 04 §3.1): while a wall exists, a second plain field is built for wave starts only.
- **Flying field (slice 14):** the same with `+` walkable; only built while bats are alive; shares the per-frame budget.
- **Big-body field (bosses, slices 22 and 41):** a **clearance map** (Chebyshev distance to the nearest blocked tile) is built at load and on door changes. The boss field uses only tiles with **clearance ≥ 2** (a 3 × 3 free box, which still keeps all 11 rooms and the 3-wide Alchemy tunnel connected) and is **rooted at the nearest clearance-valid tile to the player**, so it never goes empty when the player hugs a wall. Only built while a boss is alive.
- **Measured on the full map:** scenario `perf_fullmap` (`door all`, the player teleported around) and the `bench flow` command log real wall-clock times (update, flow build, frame) to the log file, with diagnostics hidden. Repeated when flying and boss fields arrive.
- **If it still doesn't fit:** the 2 × 2 coarse grid outside a per-tile window around the player (doc 00 §3 allows 2 × 2 after profiling). numpy doesn't speed up a BFS, so it isn't the fallback.

### 2.8 Random streams, save, paths, output
- `core/rng.py`: the 8 named streams of doc 13 §8 from `zlib.crc32(f"{seed}:{name}")`. Never the global `random`. Candidates sorted by stable id before drawing. Forced results live in the same module.
- `core/save.py`: `save.json` next to the exe (fallback `%APPDATA%/Mortui/` if that folder is read-only); test and presentation mode use an in-memory save. Started in slice 9 (best round, power hint counter), grown in slice 24 (settings, hints seen).
- `core/paths.py`: the one place that knows where files are (source run, PyInstaller `sys._MEIPASS`, exe folder).
- **No console in the exe:** a windowed exe has `sys.stdout` / `sys.stderr` = `None`, so `main.py` redirects them to `dev/logs/stdout.log` (or `os.devnull`) before anything prints.
- **Headless:** `--hidden` sets `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy`; `audio.py` survives a failed `pygame.mixer.init()`.

---

## 3. Folder structure

```
main.py                   entry point, launch flags
balance.py                every number: PLAYER, KNIFE, CAMERA, ARMOR, WEAPONS, ENEMIES, ROUNDS (loaded from
                          design/04-rounds-list.py), SPAWN, SCALING, BARRICADES, MAP, FLOW, ECONOMY,
                          LUCKY_CHEST, POWER, TASKS, PERKS, MACHINES, BOSSES, VISUALS, AUDIO, DEV + load checks
CLAUDE.md                 rules for every thread (§8)
requirements.txt          pygame-ce   ·   requirements-dev.txt: pytest, pyinstaller
map_editor.py             (existing) + prop tags (slice 11) + light objects (slice 12)
mortui/
  mapdata.py              (existing) + prop and light object types
  app.py                  window, loop, scene stack
  audio.py                silent stub from slice 1, real sounds from slice 10
  core/                   clock.py rng.py events.py commands.py scenarios.py input.py loader.py save.py paths.py
  world/                  world.py mapstate.py flowfield.py spatial.py physics.py visibility.py
  systems/                player.py combat.py status.py economy.py doors.py barricades.py rounds.py
                          spawner.py pickups.py chest.py power.py clue.py perks.py machines.py gamble.py
                          interact.py
  weapons/                base.py hitscan.py melee.py projectiles.py + one file per special weapon
  creatures/              base.py standin.py dummy.py + one file per family (zombie, spider, skeleton,
                          bomber, bat, tank, splasher, hound)
  bosses/                 queen.py blob.py
  tasks/                  base.py + one file per task (pure generator + its screen)
  data/                   clues.py (generated) texts.py
  render/                 screen.py camera.py assets.py mapbake.py lighting.py rigs.py effects.py renderer.py
  ui/                     widgets.py hud.py minimap.py prompts.py messages.py panels.py
                          menus/ (start, chest, power, perk, upgrade, specialis, rota, pause, settings, main)
  scenes/                 start.py match.py stats.py presentation.py main_menu.py
  devmode/                console.py overlays.py panels.py inspector.py automation.py bugrecord.py
dev/                      scenarios.py (SCENARIOS + DEV_KEYS) presentation.py (parts) validate.py check.py
                          logs/ screens/ console_history.txt (git-ignored)
tests/                    pytest, pure logic only (no window)
tools/                    build_exe.py extract_clues.py rasterize_svgs.py make_sounds.py
                          propose_props.py propose_lights.py
assets/                   svg/ png/ fonts/ sounds/ music/
maps/                     (existing)
```

`dev/` stays where doc 13 §16 puts it. Test-mode **code** lives in `mortui/devmode/`; `dev/` holds data files and scripts.

**Pure modules** (no pygame import, so pytest runs fast): `systems/combat.py` (hit, armor, coins), `systems/economy.py` (prices), `systems/rounds.py` + `spawner.py` (wave split, selection, dealing, the director's state machine), `systems/chest.py` (pool, odds, moves), `systems/gamble.py`, `systems/perks.py` (golden bag, speed caps), `world/flowfield.py`, every `tasks/*` generator, `balance.py` checks.

---

## 4. Test mode first

Test mode is there **before the first enemy**, so every later slice can be checked headlessly by the thread and by hand by the user:
- **Slice 0:** `--test` flag, `sandbox` (an empty match in the Music Room), F5 balance reload, the watermark, pytest set up, the exe.
- **Slice 1:** command registry, console, event bus + log file, clocks and pause owners, freeze / step / timescale / `spike`, rng streams, `clock` panel, `reload balance|map|assets`.
- **Slice 2:** scenarios + F9, F10, F12, automation (`--run --shots --quit --hidden --smoke` with tick budgets), bug record, startup checks, `tiles` / `objects` overlays, `dev/validate.py`, **`dev/check.py`** (the one command every slice ends with from here on).
- **From slice 3 on:** every slice adds its own commands, panel lines, overlays, log events, scenarios and validate checks (doc 13 §13–§14 say which).
- **Slice 7** reaches the first acceptance test, `r1_basic` (doc 13 §5.4).

`py -m dev.check` runs, in order: `py -m pytest -q`, `py -m dev.validate`, `py main.py --test --smoke --hidden`. Exit code 0 = green.

---

## 5. Slice template

Each slice lists:
- **Read:** the design sections it needs (nothing else).
- **Adds:** what gets built (placeholders included).
- **Files:** main files touched.
- **Balance:** `balance.py` sections added or filled.
- **Test mode:** commands, panels, overlays, scenarios.
- **pytest:** the pure-logic tests it adds (and `dev.validate` checks).
- **Done when:** what must be true (checked by the thread).
- **How to check (user):** what the user does by playing.

---

## 6. Slices

### Slice 0 ★ — Foundations & build test
- **Read:** doc 00 §3, §18; doc 12 A2, A8, B6 (room tints); doc 13 §2, §16; this plan §2–§3, §8.
- **Adds:** `CLAUDE.md` (§8); `requirements*.txt`; install `pytest` and `pyinstaller` with `py -m pip install -r requirements-dev.txt`; `.gitignore` (`dist/`, `build/`, `dev/logs/`, `dev/screens/`, `dev/console_history.txt`, `save.json`); `main.py` + `app.py` (SCALED window 1280×720, DPI awareness, loop, dt cap, FPS counter, stdout guard); `core/loader.py` (balance by path into `sys.modules`, F5 reload with checks); `core/paths.py`; `world/mapstate.py` (first version: tile kinds, door footprints closed); `render/mapbake.py` (32 × 32-tile chunks: floor tinted per room, dark walls, `O` darker, `+` lighter, floor under door / plank footprints); free camera (WASD / arrows in the sandbox); `render/assets.py` with the look chain and one test SVG; the three fonts in `assets/fonts/`; `tools/build_exe.py` (PyInstaller **onedir**, windowed, `balance` and `dev` excluded, copies `balance.py`, `dev/`, `maps/`, `assets/` and `rounds_list.py` next to the exe). Status block (§0) in use.
- **Files:** `main.py`, `mortui/app.py`, `mortui/core/{loader,paths}.py`, `mortui/world/mapstate.py`, `mortui/render/{screen,mapbake,assets,camera}.py`, `balance.py`, `tools/build_exe.py`, `CLAUDE.md`, `tests/test_balance_loads.py`.
- **Balance:** `VISUALS` (tile px, chunk tiles, room tints), `CAMERA`, `DEV` (`DT_CAP`, values of doc 13 §17).
- **Test mode:** `--test` → sandbox; watermark; F5.
- **pytest:** balance loads; the map loads and `check_map` returns no errors; a broken balance file is refused and the old values stay.
- **Done when:** the mansion is drawn and scrolls at 60 FPS; window resize keeps 16:9 with bars; F5 picks up a changed camera speed at once, and a broken `balance.py` shows an error and keeps the old values; **`dist/Mortui/Mortui.exe` starts from another folder** and shows the map, the SVG and a font; **editing `balance.py` next to the exe changes the exe's camera speed** without rebuilding.
- **How to check:** `py main.py --test`, fly around the mansion, resize the window; change the camera speed in `balance.py`, press F5; put a typo in `balance.py`, press F5, read the error; double-click `dist/Mortui/Mortui.exe`.

### Slice 1 ★ — Console & commands
- **Read:** doc 13 §1, §3, §4, §6.4, §7, §8, §9, §17.
- **Adds:** command registry (typed args, help, Tab completion, "did you mean", `cmd1 ; cmd2`, `key=value`, set vs add); console (`~` by scancode / F1, top half, history file, takes all input, pauses the game, `console_freeze off`); dev keys bound to command lines; event bus + on-screen log tail + log file (`dev/logs/<date>_<time>_<scenario>.log`); game / task clocks and pause owners; freeze, step, timescale (F6 presets, sub-steps), `spike`; rng streams module + forced results + `rng log`; `clock` panel; `reload balance|map|assets`; `cam free|zoom|follow`; `window <w> <h>`; silent `audio.py` stub.
- **Files:** `mortui/core/{commands,events,clock,rng,input}.py`, `mortui/devmode/{console,panels}.py`, `mortui/audio.py`.
- **Balance:** `DEV`.
- **Test mode:** everything above.
- **pytest:** command parsing (args, `;`, `key=value`, bad args name the bad part, "did you mean"); rng streams stable across runs (crc32, sorted candidates); timescale sub-steps never exceed the cap; pause owners stop the game clock but not the task clock.
- **Done when:** every command of doc 13 §7 and §9 works; a typo names the bad part; the click that closes the console never reaches the game.
- **How to check:** open the console, try `help`, `cam zoom 0.5`, `freeze`, F8, F6, `timescale 0.25`, `window 1000 700`; type a wrong command and read the error.

### Slice 2 ★ — Scenarios & automation
- **Read:** doc 13 §2, §5, §10, §11, §12, §16.
- **Adds:** scenarios (`dev/scenarios.py`, checked then run, load = fresh match, F9 reset, `scenario list|load|reset`, `reload scenarios`, `overlays` field); `sandbox` as the default; startup checks (map, balance, scenarios); F10 hide-all; F12 + `--shots`; `--run --quit --hidden --smoke` with exit codes and **tick budgets**; bug record on crash and `bug`; overlays `tiles`, `objects`; test save + `save show|set|reset`; `dev/validate.py` (map check + balance checks) and **`dev/check.py`**.
- **Files:** `mortui/core/scenarios.py`, `mortui/devmode/{automation,bugrecord,overlays}.py`, `dev/{scenarios,validate,check}.py`.
- **Balance:** `DEV`.
- **Test mode:** everything above; scenario `sandbox`.
- **pytest:** a scenario with one bad line runs nothing; same seed + same setup → same rng draws.
- **Done when:** `py main.py --test --run 2 --shots 1 --quit --hidden` writes `dev/screens/sandbox_1.0.png` and exits 0; a forced crash writes a bug record and exits 1; a scenario stuck on a pause owner fails its tick budget with a clear message; `py -m dev.check` is green.
- **How to check:** `py main.py --test --scenario sandbox`, F9, F10, F12; run `py -m dev.check` and read the result.

### Slice 3 ★ — Player
- **Read:** doc 01 (all); doc 12 B1; doc 13 §13.1.
- **Adds:** player movement (accel / decel, normalized diagonals, opposite keys cancel), wall sliding (circle vs map state), sprint, aim at the mouse, camera lean + smoothing; HP (decimal), `DEATH_EPSILON`, regen, armor formula with `armor_pierce`, one hit per frame, invulnerability, knockback with decay and max; death → a plain "Mortuus es" screen with *Restart*; player SVG parts (body, head, arms) + idle / walk / sprint / hurt in code.
- **Files:** `systems/player.py`, `systems/combat.py` (damage-to-player part), `world/physics.py`, `render/rigs.py`, `assets/svg/player_*.svg`.
- **Balance:** `PLAYER`, `ARMOR`, `CAMERA`.
- **Test mode:** `god`, `buddha`, `hp`, `heal`, `damage <n> [pierce=x]`, `armor`, `noclip`, `notarget`, `tp`, Shift+middle click, `room`; `player` panel (exact HP and displayed hearts); `hitboxes` overlay; mouse positions in the panel.
- **pytest:** armor formula table (doc 01 §4), pierce before the cap, regen pulse timing (10 / 11.5 / 13 …), one-hit-per-frame keeps the biggest, `DEATH_EPSILON`, heart display rounding.
- **Done when:** sliding along walls never sticks or tunnels at 4× timescale; `damage 6` → the `player` panel shows 14 HP and 3½ hearts; regen starts at exactly 10 s; `spike 2` doesn't push the player through a wall.
- **How to check:** walk and sprint round the Music Room furniture; `damage 6`, wait for regen; `armor strong`, `damage 10` and read the log line; `tp lib`.

### Slice 4 ★ — Pistol, knife & firing lane
- **Read:** doc 01 §6–§7; doc 05 §2, §4, §5.1, §5.3 (Pistol, Knife), §7; doc 11 §1.1; doc 12 B2 (Pistol, Knife, shots); doc 13 §6.4, §13.5.
- **Adds:** the **shared "shot hits creature" function** (damage, coins = 0.5 × HP removed × coin_mult, overkill pays nothing, knockback with kb_resist, log line); wallet + **coin ledger**; hitscan rays (segment vs circle, stop at `#` / `O`, pass `+`, center origin, 30-tile range); Pistol (auto, magazine, reserve, reload rules: never stops, own timer per gun, R / empty click), click buffer; Knife (Q, arc, hit delay, 2 s cooldown counting while holstered, knockback); slots 1 / 2 + Q + switch time; `dummy` target + **firing lane** panel; tracers, muzzle flash, hit spark; pistol + knife SVGs (icon + held); minimal ammo text and crosshair.
- **Files:** `weapons/{base,hitscan,melee}.py`, `systems/{combat,economy}.py`, `creatures/dummy.py`, `devmode/panels.py`.
- **Balance:** `WEAPONS` (pistol, knife, globals of doc 05 §7), `ECONOMY` (`COINS_PER_HP`, `STARTING_COINS`).
- **Test mode:** `weapon`, `melee`, `ammo`, `infammo`, `dummy`, `coins`; `weapons` + `dummy` panels; `shots` overlay; scenario `lane` (pistol / knife part).
- **pytest:** coin rule (4 hits = 12.5 × 4 = 50, overkill), click buffer timing, reload continues while holstered, fire interval counts while holstered.
- **Done when:** 4 pistol hits kill a 100-HP dummy and the ledger shows 12.5 ×4; the knife arc never reaches through a wall; reload keeps going after a swap; the lane's **burst** number (measured from shot timestamps during uninterrupted fire on an infinite-HP dummy) matches doc 05 §5.2 for the Pistol (125), and the knife matches doc 05 §5.3.
- **How to check:** `lane`: empty a magazine, R, swap to the knife and back; read the lane panel.

### Slice 5 ★ — Zombie & flow field
- **Read:** doc 03 §1, §2 (Zombie), §4, §5, §7; doc 12 B3 (shared rules, Zombie); doc 13 §6.1 (`flow`, `ai`), §10, §13.4; this plan §2.7.
- **Adds:** ground flow field as in §2.7 (neighbor arrays, budgeted double-buffered rebuild, root + revision tags, close-range direct steering); spatial hash; creature base (state machine, `look`, wind-up / attack / cooldown, dodge rule with `MELEE_HIT_LENIENCY`, edge-to-edge ranges, knockback, body blocking + soft separation); the **Zombie** with its part rig (body, head, arms; arms bob; wind-up white / orange flash); **all 15 creature keys registered with the stand-in** (§2.6); F2 performance overlay; inspector (middle click); `bench flow`.
- **Files:** `world/{flowfield,spatial}.py`, `creatures/{base,standin,zombie}.py`, `devmode/{overlays,inspector}.py`.
- **Balance:** `ENEMIES` (all 15 stat rows of doc 03 §7, so stand-ins work), combat constants, `FLOW` (`FLOW_NODES_PER_FRAME`, `FLOW_DIRECT_RADIUS`).
- **Test mode:** `spawn <type> [n] [at=…]`, `ai off|on`, `kill`, `killall`, `anim`; overlays `flow`, `ai`; F2; `profile`; scenarios `cap26` (26 zombies via `spawn`), **`perf_fullmap`** (all doors open in map state, the player teleported along a route, wall-clock times logged).
- **pytest:** flow field on small hand-made grids (1-tile gaps, closed doors block, distances, a budgeted build gives the same field as a one-shot build), spatial hash returns all neighbors in range.
- **Done when:** zombies follow you round furniture; dodging by stepping back works; **`cap26` keeps 60 FPS** in the Music Room; **`perf_fullmap` logs the full-map field build** time per frame and it stays under the frame budget (write the numbers in the status notes).
- **How to check:** `spawn zombie 10 at=ring:8`, kite them round the piano; `overlay flow`; `cap26` with F2.

### Slice 6 ★ — Barricades & repair
- **Read:** doc 00 §4 (Barricades); doc 02 §4; doc 03 §5 (Barricade rules); doc 12 B5 (Barricade); doc 12b §4, §7; doc 13 §13.3 (`planks`).
- **Adds:** barricade state from `barricade_parts()` (planks per tile, closet slots, occupants); spawning **inside** a closet; plank breaking (closest tile first, then the fastest opening, `plank_time`), 2-tile / 1-tile openings, side by side on 4-wide, the one-way exit through map state (§2.3); guns blocked by plank rows, melee reaches in (knockback deeper); **hold-E repair** (lock-on, wind-up, interval, coins, blocked while occupied, keeps progress); plank SVG states (intact, cracking, fallen) + wood bits; interaction prompt (basic, bottom-center); `mortui/data/texts.py` started (prompts, refusals).
- **Files:** `systems/{barricades,interact}.py`, `world/mapstate.py`, `ui/prompts.py`, `mortui/data/texts.py`.
- **Balance:** `BARRICADES`.
- **Test mode:** `planks`, `spawn … at=closet:#id|front:#id`; barricade inspect info; `objects` overlay shows plank / closet / front tiles.
- **pytest:** plank choice order, opening rules per creature size, one-way exit, repair blocked while occupied, repair coins.
- **Done when:** a zombie spawned in a closet breaks exactly 4 planks and steps out, and can't walk back in; the pistol can't hit it inside, the knife can; repair pays 15 per plank and stops when a creature enters.
- **How to check:** `spawn zombie at=closet:#<id>` in the Music Room; knife it inside; let it out, kill it, hold E to repair.

### Slice 7 ★ — Rounds: first playable
- **Read:** doc 04 §1–§5, §8, §10, §11; `design/04-rounds-list.py`; doc 11 §2; doc 13 §5.4, §12, §13.3.
- **Adds:** `balance.ROUNDS` loaded from `design/04-rounds-list.py` (+ `SCALING_TIERS`, `SPAWN`, round globals, `STANDIN_BOSS_WAVE_INTERVAL`) with **all load checks** of doc 04 §8; the round director (3 s grace, waves, timer / early start, round end rule incl. closets, 10 s break, leave-one-alive); wave planning (`counts` split with the fitting rule, `custom_waves`); eligibility (walking distance ≤ 60 from a current field, fallback 3); selection (3 core + weighted extras, 6 max, never more than creatures); dealing (shuffle with the `spawn` stream, laps, closest first); per-barricade queues, `spawn_interval`, closet slots, `MAX_ALIVE` hold-back and re-dealing; tiers + Easy / Hard; **stand-ins** for every creature not built and for both bosses (§2.6). Bat packs, shields and Max Ammo are logged as "later" until slices 13–14. **Round report** in `dev.validate` (every round expanded per difficulty, kill coins vs doc 11 §2).
- **Files:** `systems/{rounds,spawner}.py`, `balance.py`, `dev/validate.py`.
- **Balance:** `ROUNDS`, `SPAWN`, `SCALING`.
- **Test mode:** `round`, `rounds pause|resume`, `nextwave`, `skipbreak`, `endround`, `maxalive`, `plan [n]`, **`autokill on|off`** (every creature that leaves its closet is killed through the real damage path; a test tool, not a bot); `round` panel; `spawns` overlay; scenarios **`r1_basic`**, `cap26` (now through a real round), `rounds_sim` (`god`, `autokill on`, `round 1`).
- **pytest:** wave split examples of doc 04 §2 (10 over 3 → 3,3,4; 11 over 3 → 3,4,4; a single Tank in the middle wave); selection (core, weights, ties by id); dealing (3 → 1 each, 4 → closest gets 2); every round passes the load checks; HP rounding per tier; **a director simulation** (pure, with a fake world that kills each spawned creature) runs all 20 rounds on Easy and Hard to the round-20 win, checking every transition.
- **Done when:** **the first acceptance test passes** (doc 13 §5.4), identically after F9; `plan 1..20` prints every round on both difficulties; `rounds_sim` reaches the stand-in victory at 4× timescale in a hidden run (tick budget) without errors; the round report's kill coins match doc 11 §2.
- **How to check:** `r1_basic` and watch the round panel; then play Easy rounds 1–3 for real.

### Slice 8 ★ — Doors, armor & room visibility
- **Read:** doc 02 §3, §6 (armor), §8; doc 12 A7, B5 (Door, Ballroom gate, Armor stand); doc 12b §4, §7; doc 11 §4.1, §4.4.
- **Adds:** doors (tier prices, buy with E, open from either side, stay open, open animation, map state turns the footprint into floor, unlock room → barricades eligible, new map revision → flow rebuild); gates as closed walls (opening logic in slice 22); the **tile → rooms table** (§2.3); room visibility (visible = current + open neighbors, locked neighbor = very dark tease, else dark; creatures hidden in dark rooms by their tile's rooms, closet occupants by their barricade's room; fades); armor stations (8, prices from points + strong tax, strong replaces weak, "Already wearing better"); interaction priority (closest), press-only E, refusals ("Not enough coins").
- **Files:** `systems/doors.py`, `systems/economy.py` (armor prices), `world/{mapstate,visibility}.py`, `render/lighting.py` (darkness part, 32-bit surfaces), `ui/prompts.py`.
- **Balance:** `MAP` (door prices), `ARMOR` prices, `VISUALS` (`ROOM_FADE_TIME`, darkness levels).
- **Test mode:** `door`, `gate`, `reveal`, `seen`; `rooms` overlay.
- **pytest:** armor prices (doc 11 §4.4 table), door price by tier, tile → rooms table (a wall between two rooms belongs to both, a closet to its barricade's room).
- **Done when:** on the real Music↔Dining door: before buying, you can't walk, shoot or see through it and Dining barricades never spawn; after buying, all three work and Dining barricades join the spawn list; standing in the doorway shows both rooms; furniture and walls are lit with their room; a closed neighbor is a dark tease.
- **How to check:** `coins 3000`, buy the Dining door, walk through; buy the weak chestplate, `damage 10`, read the log.

### Slice 9 ★ — HUD, game flow & minimal save
- **Read:** doc 12 C1, C2, C5, C6, D2, D3, D5; doc 02 §8; doc 06 §5 (moving chest icon); doc 12b §6.
- **Adds:** HUD: round numeral (Roman, title font), coins + merged gains, hearts (broken chunks, up to 7) and shields, weapon boxes + ammo text + holstered reload bar, crosshair ring (reload / melee cooldown), minimap (top-right, north-up, arrow, room name, tints, locked gray, seen icons), Tab full map, message queue (round banner, announcements, refusals); **"seen" tracking** (on screen in a visible room) kept separate from **announced positions** (the moving chest, slice 17), so the map can show an announced icon in an unseen room; basic flow: a **start screen** (Play Easy · Play Hard · Quit) → match → death or **victory** ("Mortuus es" / gold "Vicisti") → stats (round, kills, coins earned / spent, time, favorite weapon) → Play again; pause menu (Resume · Quit match); **minimal `save.json`** (best round per difficulty, power hint counter).
- **Files:** `ui/{hud,minimap,messages,widgets}.py`, `ui/menus/{start,pause}.py`, `scenes/{start,match,stats}.py`, `core/save.py`.
- **Balance:** `VISUALS` (HUD sizes, fonts, `COIN_POPUP_MERGE_TIME`, `ROUND_BANNER_TIME`, death values).
- **Test mode:** `screen death|victory|stats|menu`; scenario `hud_extremes` (the parts that exist).
- **pytest:** Roman numerals 1–20; save round-trip; a broken save gives defaults.
- **Done when:** a full match can be started without `--test`, lost, restarted, and (with `rounds_sim`) won; the minimap never shows a station that wasn't on screen in a visible room; test mode never touches `save.json`.
- **How to check:** `py main.py` → Play Easy → play until you die → Play again; hold Tab.

### Slice 10 ★ — Game feel & sounds
- **Read:** doc 00 §14–§16; doc 12 B7, C2 (low HP), D6; doc 13 §13.12.
- **Adds:** real `audio.py` (channels, volumes, missing sound = silent + `assets missing`, mixer failure tolerated); `tools/make_sounds.py` (offline placeholder `.wav` files from `wave` + `math`: shots, swings, planks, door, coins, bell, groans, hits, heartbeat) for what exists; screen shake (explosions, player hit), creature hit flash, knockback lean, death fade, short-lived decals with a cap, hit particles per family, gun kick, low-HP heart blink + heartbeat; `labels`, `art`, `fx`; scenarios `lineup`, `crowd` (with what exists).
- **Files:** `mortui/audio.py`, `render/effects.py`, `tools/make_sounds.py`, `assets/sounds/*`.
- **Balance:** `VISUALS` (shake, kick, particles, decals), `AUDIO` (volumes).
- **Test mode:** `fx`, `art`, `labels`, `assets missing`; `lineup`, `crowd`.
- **pytest:** none new (visual and audio).
- **Done when:** every event that exists plays a sound or is listed by `assets missing`; `crowd` holds 60 FPS with particles on; `--hidden` runs still pass with no audio device.
- **How to check:** play rounds 1–3 with sound; `crowd` — can you still read the zombies on the carpet?

### Slice 11 ★ — Prop tags & prop drawings
- **Read:** doc 00 §4 (prop tags), §15; doc 02 §5, §7; doc 12 A3, B6 (Props).
- **Adds:** a `prop` object type in `mapdata.py` (kind + one tile). **Group rule:** the group is the 4-connected set of `O` **and** `+` tiles from the tagged tile (so the piano body + keyboard, the fountain basin + statue and the bed headboard + mattress are one prop; each tile keeps its own `O` / `+` behavior). `check_map` warns about a tag off an obstacle, two tags in one group, and untagged groups; `object_room` works for props. Prop tagging in `map_editor.py` (built on, not rewritten; `copy_room` keeps working). A script proposes tags for the props of doc 02 §7 into `maps/mansion_final.json`; the user checks them in the editor. Prop drawings baked into chunks (one SVG or draw function per kind; plain block in the room's furniture color for untagged groups); tall vs low look (outline, shadow size).
- **Files:** `mortui/mapdata.py`, `map_editor.py`, `maps/mansion_final.json`, `render/mapbake.py`, `assets/svg/prop_*.svg`, `tools/propose_props.py`.
- **Balance:** `VISUALS` (prop shadows).
- **Test mode:** `tiles` overlay shows tags and untagged groups; `tour` command + scenario.
- **pytest:** prop group flood fill (mixed `O` / `+` stays one group); `check_map` warnings.
- **Done when:** every room in `tour` has its props drawn and `O` vs `+` can be told apart at a glance; `check_map` still has 0 errors; the editor opens, saves and reloads tags; `copy_room` still works.
- **How to check:** `tour` through all 11 rooms; open `map_editor.py`, move a tag, save, `reload map` in the game.

### Slice 12 ★ — Room look & lighting
- **Read:** doc 12 A4–A6, B6 (Room tints, floors), B7 (Mood details).
- **Adds:** floor materials per room; base lighting: power-off level, Garden moonlight (not affected by power), vignette, light glows; a **`light` object type** in `mapdata.py` + editor (kind: chandelier / lamp / candle, §9 #9), proposed per room by script and checked by the user; dynamic power-on overlays (lit lights, the Alchemy Lab's amber circuits drawn on top of the chunks, not baked); mood details (dust in lamp light, candle flicker, Garden fireflies); `power on|off` switches the look only for now (the real power arrives in slice 18).
- **Files:** `render/{mapbake,lighting}.py`, `mortui/mapdata.py`, `map_editor.py`, `maps/mansion_final.json`, `tools/propose_lights.py`.
- **Balance:** `VISUALS` (light levels, vignette, mood particles).
- **Test mode:** `power on|off` (look only for now); scenario `tour` (power on / off).
- **pytest:** lights load and belong to a room.
- **Done when:** `tour` shows every room's floor and tint, the Garden is moonlit, and toggling the look between off and on is visible but small (doc 12 A6); `perf_fullmap` frame time is still within budget with lighting on.
- **How to check:** `tour` with `power off`, then `power on`.

### Slice 13 ★ — Spiders, Skeleton, Energy Shield, Max Ammo
- **Read:** doc 03 §2 (Spiders, Skeleton), §3, §5; doc 04 §6, §7; doc 05 §2 (Energy Shield); doc 12 B3 (Spiders, Skeleton), B5 (Max Ammo, Cobweb).
- **Adds:** Spider, Web Spider (web patches slow the player), Translucent Spider (alpha + flash on hit); Skeleton (follows the field until in range **and** in line of sight, wind-up, fast non-homing bone, 20-tile flight, purple shot); enemy projectile system; player slow status (strongest wins); **Energy Shield modifier** (per-round count, random owners, absorbs one hit, shotgun rule hook, 0 coins, blocks knockback / interrupt, cyan bubble); **Max Ammo** (carrier choice, drop rules, 30 s, blink, pickup fills every gun, minimap icon, "Max Ammo!").
- **Files:** `creatures/{spider,skeleton}.py`, `weapons/projectiles.py` (enemy part), `systems/{status,pickups}.py`.
- **Balance:** `ENEMIES` constants (webs, translucent, projectile speeds), `MAX_AMMO`.
- **Test mode:** `spawn … shield`, `spawn … maxammo`; scenario `shield_matrix` (pistol part).
- **pytest / validate:** shield owner choice respects eligibility and counts; Max Ammo carrier never a Bat / Bomber / dropped Baby and always wave 2+.
- **Done when:** rounds **3, 5 and 6** play with only real creatures; a shielded zombie takes one free hit and pays 0 for it; Max Ammo drops on rounds 3 and 6.
- **How to check:** `round 3`, `round 5`; `shield_matrix`; `spawn skeleton 3` and strafe its shots.

### Slice 14 ★ — Bombers, Bats & Tank
- **Read:** doc 03 §2 (Bombers, Bats, Tank); doc 04 §3.3 (bat packs); doc 12 B3 (these creatures), B7 (enemy explosions).
- **Adds:** Bomb Skeleton + Volatile (trigger range, 0.3 s fuse while chasing, knife cancels, blast with line of sight, friendly damage + knockback, Volatile death blast); Bat + Zigzag Bat (flying field §2.7, pass over `+`, zigzag offset, 1-tile exit); **bat packs** (split, whole pack per barricade, queueing, `BAT_PACK_GAP`); Tank (rig, armor pierce, heavy knockback resistance, fast planks). Rounds 1–9 now use only real creatures.
- **Files:** `creatures/{bomber,bat,tank}.py`, `world/flowfield.py` (flying), `systems/spawner.py` (packs).
- **Balance:** `ENEMIES` (bomb, zigzag), `SPAWN` (`BAT_PACK_SIZE`, `BAT_PACK_GAP`).
- **Test mode:** `flow fly` overlay; scenarios `bombers` (knife part; Hammer and Saber join in slice 16), `bats_deadend_r13h`, `stress150`; `lineup` grows.
- **pytest:** bat pack split (20 → 10+10, 23 → 8+8+7), packs queue when there are more packs than barricades.
- **Done when:** the knife cancels a fuse; bats cross tables but not walls; **`bats_deadend_r13h` (cap 45) keeps 60 FPS** and `perf_fullmap` with bats stays in budget (numbers in the notes).
- **How to check:** `bombers`; `round 8`; `bats_deadend_r13h` with F2.

### Slice 15 ★ — Shotgun, Sniper, Rifle, Rainbow Rifle
- **Read:** doc 05 §2, §5 (these 4 guns); doc 01 §7 (slots, wheel); doc 12 B2.
- **Adds:** mouse-wheel cycling and the full slot / swap rules; Shotgun (fixed fan, per-pellet knockback, overkill pass-through, shield rule), Sniper (pierce 1, shield counts toward pierce), Rifle, Rainbow Rifle (burst, stop on sprint / empty, longer reload); icons + held sprites + shot looks.
- **Files:** `weapons/hitscan.py`, `systems/player.py` (slots), `ui/hud.py`.
- **Balance:** `WEAPONS` (4 guns).
- **Test mode:** `lane` grows (dummies at 1.2 / 1.8 / 2.7 / 5 / 8 tiles, a line of 5, a crowd).
- **pytest:** shotgun pass-through order, pierce cap with shields, rainbow burst timing.
- **Done when:** each gun's lane **burst** number matches doc 05 §5.2 within 5%, and the shotgun distance table (doc 05 §5.2) holds.
- **How to check:** `lane` with each gun; swap spam Sniper + Shotgun.

### Slice 16 ★ — Ray Gun, Laser Pistol, Hammer, Red Light Saber
- **Read:** doc 05 §3 (Ray, Laser), §4, §5 (these weapons); doc 12 B2, C5 (heat bar, kJ).
- **Adds:** Ray Gun (unlimited range + pierce, beam look), Laser Pistol (heat in shots, cool delay / rate, overheat lock, cools while holstered, heat bar HUD), Hammer, Red Light Saber (battery in kJ, hilt bash when empty, no wind-up cancel, Max Ammo recharges); icons, held sprites, shot looks.
- **Files:** `weapons/{hitscan,melee,laser}.py`, `ui/hud.py`.
- **Balance:** `WEAPONS` (4 weapons).
- **Test mode:** `heat`, `battery`; `lane` and `bombers` grow.
- **pytest:** laser heat (7th shot overheats, stored as shots), saber battery and hilt fallback.
- **Done when:** lane **burst** numbers match doc 05 §5.2 (laser 189 over its 7 shots; overheat checked separately) and melee matches §5.3; the Saber doesn't cancel a fuse.
- **How to check:** `lane` with each weapon; overheat the laser; `battery 1` and swing twice.

### Slice 17 ★ — Lucky chest
- **Read:** doc 06 (all); doc 12 B5 (Lucky chest), C4; doc 12b §4, §7.
- **Adds:** pausing centered menu framework (C4 look, dim, fade, mouse + number keys, Esc / E close); the chest (active chest at start, locked-chest message, 4 options with prices and greyed weapons, Eliminate / Pick / Exact selection grid, roll in the world: 3 s cycle / Exact instant, 20 s wait with ring + flicker, E take / F dispose, take rules incl. "Hold a gun to replace it", uses, the move rules incl. first move ≤ 1 locked door, move message + **announced** map icon); small-pool guards (§2.6).
- **Files:** `systems/chest.py`, `ui/menus/chest.py`, `ui/widgets.py`.
- **Balance:** `LUCKY_CHEST`.
- **Test mode:** `chest active|uses|next|last|expire`; scenario `chest_cycle`.
- **pytest:** pool exclusions (owned, last rolled for random rolls only), Eliminate / Pick / Exact odds, small-pool guards (a refused roll keeps coins and uses), first-move room set (doc 06 §5 example).
- **Done when:** every option works and pays the right price; a rolled weapon expires after 20 s; the chest moves after 3 uses to a legal room and its icon shows there even if that room is unseen, while other stations in that room stay hidden.
- **How to check:** `chest_cycle`: try all 4 options, take, dispose, let one expire, watch it move.

### Slice 18 ★ — Power switch & first tasks
- **Read:** doc 07 §1, §5, §6; doc 08 §1–§3, §6; doc 12 A6 (power-on), B5 (Power switch); doc 12b §6.
- **Adds:** power room chosen with the `setup` stream (other spots empty floor); power menu (pausing: offer of 3 kept until paid, pay on Start, 3 attempts, Try again, close after the 3rd failure, new offer never the same 3); task framework (instruction screen with real numbers, Ready, task clock, time bar, hearts, attempt X/3, solution on fail, Esc → pause menu freezes the task clock); tasks **Quick Math** and **Timing Bar** (Easy + Hard; the offer shows what is built, §2.6); power on: lights flicker on room by room from the switch (~1.5 s), message, sound; the power state later slices read.
- **Files:** `systems/power.py`, `tasks/{base,quick_math,timing_bar}.py`, `ui/menus/power.py`, `render/lighting.py`.
- **Balance:** `POWER`, `TASKS` (these 2).
- **Test mode:** `power on|off|flicker|room|offer|attempts`, `task <name> [easy|hard] [seed=n]`, `task answer on|off`, `task win|fail`; scenario `power_flow`; `match` panel (power part).
- **pytest / validate:** each generator × 1,000 per difficulty (answers whole, within limits) in `dev.validate`; offer rule (never the same 3, tested with 4 fake tasks).
- **Done when:** paying, failing 3 times, being refused a second payment without coins, getting coins and paying again, and winning all work as doc 07 §5 says; the task clock stops under the pause menu.
- **How to check:** `power_flow` (875 coins): open the menu, close it (same offer), start, fail three times; try again (refused), `coins +875`, pay again, win, watch the lights.

### Slice 19 ★ — Clue note & two more tasks
- **Read:** doc 07 §2–§4; doc 07-power-clues (header + one room); doc 02 §6 (Clue notes); doc 08 §4, §11; doc 12 B5 (Clue note), C1; doc 12b §5–§6.
- **Adds:** `tools/extract_clues.py` → `mortui/data/clues.py` (93 clues, display rules: capitalized first-letter sentences, numbers only); clue placement (33% Music Room / 67% Dining or Trophy, the other note disappears when the first of the two rooms opens); reveal within 7 tiles + line of sight (`#` and `O` block), fade in / out, E picks up, clue panel (C toggles, header with the 3 rooms), clue next to the Tab map; the **round-1 rumor** (first 2 matches, counter in `save.json`, dismissed with E / click); tasks **Aim Test** and **Signal Conflict** (Easy + Hard), so the full offer rule now applies.
- **Files:** `systems/clue.py`, `tools/extract_clues.py`, `mortui/data/clues.py`, `ui/{hud,minimap}.py`, `tasks/{aim_test,signal_conflict}.py`.
- **Balance:** `POWER` (clue values), `TASKS` (these 2).
- **Test mode:** `clue <id>`, `clue spot`, `clue give`, `clue browse`, `hint reset`; `clue` overlay; scenario `clue_branch`.
- **pytest / validate:** extractor finds 31 clues per room with unique ids; branch rule (Dining first → Trophy note gone); Aim Test and Signal Conflict generators × 1,000.
- **Done when:** `clue browse` shows all 93 readable in the real panel (no overflow); the note is invisible behind a bookshelf at 5 tiles; the rumor shows in the first 2 normal matches across relaunches and not in the 3rd, and test-mode matches don't count.
- **How to check:** `clue_branch`; `clue browse`; solve one clue with the Tab map; `task aim_test hard`, `task signal_conflict`; start three normal matches.

### Slice 20 ★ — Side panels & simple perks
- **Read:** doc 09 §1–§3 (Quick Fire, Speed, More HP, Golden Bullets, Slow Bullets, +1 Perk Slot, Fast Hands, Barricadman), §5; doc 05 §2 (Slow, Speed bonuses); doc 10 §1; doc 12 B5 (Perk station), B7 (buying a perk), C3; doc 12b §3.
- **Adds:** non-pausing side-panel framework (left side, move but not shoot, 1 / 2 / 3 / Q select inside, E buys on key-down, walking away + margin closes, Esc closes); perk stations (needs power, owned, price red, "Coming soon" for unbuilt perks); 3 slots + replace screen; the 8 simple perks; creature **slow** in `systems/status.py` (strongest wins; stun and damage over time come in slice 21); speed bonus system with caps; HUD perk icons in buy order; tonic drink animation.
- **Files:** `systems/{perks,status}.py`, `ui/panels.py`, `ui/menus/perk.py`, `assets/svg/perk_*.svg`.
- **Balance:** `PERKS`.
- **Test mode:** `perk <key>`, `perk remove`, `golden next`, `cooldowns reset`; `match` panel (Golden bag).
- **pytest:** golden shuffle bag (exactly 1 lucky in every 10 kills, bonus × coin_mult), Quick Fire interval division, speed caps, slows don't stack, +1 Perk Slot can't be replaced.
- **Done when:** each of the 8 perks visibly does its thing in the `player` / `weapons` panels; walking away closes the panel without buying.
- **How to check:** `power on`, `coins 20000`, buy each perk; fill the slots and replace one.

### Slice 21 ★ — Upgrade Machine
- **Read:** doc 05 §2 (status effects), §6.1–§6.2, §6.3 (Pistol, Knife), §6.5; doc 10 §2; doc 11 §4.5; doc 12 B5 (Upgrade Machine); doc 12b §2.
- **Adds:** Upgrade Machine side panel (weapon list with keys, 3-square track with arrows, bought / next / locked, MAX), prices per weapon (base × mult, rounded to 25), buying refills the weapon; **general upgrades for every weapon** (data-driven from the tables); stun and damage over time in `systems/status.py`; Pistol U2 / U3 (double barrel) and Knife U2 / U3 (light feet, stab + bleed); upgrade texts, with general-only text for unbuilt uniques (§2.6).
- **Files:** `systems/{machines,status}.py`, `ui/menus/upgrade.py`, `weapons/*` (upgrade hooks), `mortui/data/texts.py`.
- **Balance:** `WEAPONS[*]["upgrades"]`, `UPGRADE_*`, `MACHINES`.
- **Test mode:** `weapon <key> u0-u3`, `melee <key> u0-u3`; scenario `r6_package`.
- **pytest:** upgrade price table (doc 11 §4.5), damage steps (×1.34 / 1.67 / 2.00 rounded up), an upgraded pistol keeps 4 hits per zombie on each Easy tier, stun restarts instead of stacking, DoT ticks pay coins.
- **Done when:** `r6_package` can buy 3 doors + power + 1 roll + 2 weak armor for real; Pistol U3 fires 2 full bullets per shot; an unbuilt unique shows general-only text.
- **How to check:** `r6_package`; then `coins 10000` and upgrade the Pistol and Knife to U3 at the Kitchen.

### Slice 22 ★ — Round 10 boss
- **Read:** doc 04 §9 (hooks), §9.1; doc 02 §3 (gates); doc 12 B4 (Spider Queen), B5 (gate); doc 13 §13.11; doc 12b §6; this plan §2.7 (big-body field).
- **Adds:** gates (`round_10` opens at round 10 start with the message; `after_boss` rule); waiting until the player is 3 tiles in; lock-in (both gates slam); the **Spider Queen**: drop entrance, 4 phases with HP lock + 2 s invulnerable summon, brood spawn spots (rules of §9.1) with egg sacs, `allowed_rooms = {"b"}` for barricades, web shot (slow + web patch) and bite, ranged / melee mode by brood count, no-hug bite, Max Ammo at phase 3, boss health bar, gray shimmer under the HP lock; boss death (gates rule, brood stays); no spiders after round 10; clearance map + big-body field; "Heaven is closed" hook for slice 35; boss `armor_pierce` from `balance` (§9 #6).
- **Files:** `bosses/queen.py`, `systems/{rounds,doors}.py`, `world/flowfield.py` (big body), `ui/hud.py` (boss bar).
- **Balance:** `BOSSES` (queen), round 10 values.
- **Test mode:** `boss phase|hp|attack`; `boss` panel and overlay; scenarios `r10_gate`, `r10_phase3`.
- **pytest:** HP lock (damage can't skip a phase line), brood spot rules on a small grid, big-body field never empty with the player flush against a wall or pillar.
- **Done when:** round 10 can be won on Easy with the built weapons; the queen never wedges between the pillars; the Library gate stays shut while the Library is locked.
- **How to check:** `r10_gate` (walk in, gates close); `r10_phase3`; `round 10` with a decent loadout.

### Slice 23 ★ — Specialis Machine & Rota Fortunae
- **Read:** doc 10 §3–§5; doc 12 B5 (Specialis, Rota), C1; doc 12b §6–§7.
- **Adds:** Specialis panel (Ammo refill: every gun, saber battery, charges; Dragon's Wrath: kills within 12 tiles incl. closets, ignores shields, no coins, not bosses, 1 per round, fire ring); Rota Fortunae panel (wheel, color, bet steps / Max, Spin pays and closes), corner wheel panel + spinning machine sprite, result pop-up, one spin at a time, result counts anywhere; fair-odds load check; the **round-8 rumor**.
- **Files:** `systems/{machines,gamble}.py`, `ui/menus/{specialis,rota}.py`.
- **Balance:** `MACHINES`.
- **Test mode:** `gamble next`, `cooldowns reset`.
- **pytest / validate:** fair odds (chance × payout = 1 for every wheel / color), Max bet (coins rounded down to 10, capped), Wrath target list (hitbox touching the radius, closets included, bosses excluded).
- **Done when:** a spin pays out while you're in another room; Wrath can't be bought twice in a round; the round-8 rumor shows when round 8 ends.
- **How to check:** `power on`, `coins 10000`, `tp alchemy`, spin both wheels; `gate all open`, `tp ballroom`, buy Wrath near a crowd.
- **Built (scenarios):** `rota_shop`, `specialis_shop`, `rumor_r8`, `machines_auto` (headless, `machines expect` fails the run).

### Slice 24 ★ — Main menu & settings
- **Read:** doc 12 D1, D4, D5; doc 00 §14 (menus).
- **Adds:** main menu replacing the start screen (title, Play → Easy / Hard, Settings, Controls, Quit (slice 25 adds Presentation); background: the dim Music Room view with a slow drift, using the normal renderer); settings (3 volumes, window / fullscreen, hints, shake, FPS) applied at once and saved; controls page; pause menu gets Settings; "New best!" on the stats screen; `save.json` grows (settings, hints seen); **enables the pre-staged background music**.
- **Music setup (already in place):**
  - 11 tracks live in `assets/music/`: `menu-map.mp3` (menu loop) and `track1-*.mp3` … `track10-*.mp3` (shuffled match playlist).
  - `mortui/audio.py` already has `MusicPlayer` (shuffled no-repeat bag, `AUDIO_MUSIC_GAP = 8.0` s quiet gap between match tracks, soft fade-in/fade-out, full volume while paused, silent fade-out on Death / Victory / Stats), wired into `App` (`open_start_menu`, `start_match`, `open_stats`, `frame`), `MatchScene.begin_ending`, `audio.refresh`, and `music` console commands.
  - **What Slice 24 finishes:** flip `AUDIO_MUSIC_ENABLED = True` in `balance.py` (and tune `AUDIO_MUSIC_VOLUME` default if needed); wire the Settings volume sliders (Master / Music / Effects) to `audio.set_volumes(master=..., sfx=..., music=...)` at startup and on every change; have the new `MainMenuScene` / `App.open_start_menu()` keep calling `audio.set_music_mode("menu")`; rebuild the exe (`py tools/build_exe.py`) so `assets/music/` is bundled and verify playback in the exe.
- **Files:** `scenes/main_menu.py`, `ui/menus/{settings,main}.py`, `core/save.py`, `balance.py`.
- **Balance:** `VISUALS` (menu values), `AUDIO_MUSIC_ENABLED = True`.
- **Test mode:** `save show|set|reset`, `screen menu`, `music [on|off|next|play|stop|vol|list]`.
- **pytest:** save round-trip with settings; older saves gain the new fields.
- **Done when:** settings survive a restart; fullscreen toggles cleanly; menu music loops on the main menu, match tracks rotate with an 8 s gap, and the Master / Music / Effects sliders update live volume.
- **How to check:** change the volume and fullscreen, quit, start again; listen on the main menu and in a match (`music next` to test rotation); beat your best round and see "New best!".
- **Built (scenarios):** `main_menu`, `settings_flow` (headless: `settings expect` fails the run). Extra tools: `menu [main|play|settings|controls]`, `settings`, `settings set|reset|expect`, `fullscreen [on|off]`, `pause settings`, panel `settings`.

### Slice 25 ★ — Presentation mode (discuss first, then build)
- **Start with a talk, not code.** This is the last slice before the class presentation. The thread first asks the user what they want to show, in what form, and how they want to move between parts, using doc 00 §17 and doc 13 §15 as **ideas only**, plus the scenarios that exist by now (`dev/scenarios.py`). It writes the agreed design into this slice's section, the user confirms, and only then it builds.
- **Fixed by the plan:** the presentation uses the same scenarios, commands and dev layer as test mode (§2.1, §9 #8), so it needs no new game code; the parts live in an editable file next to the exe (`dev/presentation.py`, loaded by path like `balance.py`, §2.5), so the talk can be changed the night before without rebuilding; god mode + fixed seed per part; an in-memory save; started from the main menu, plus `--presentation` for rehearsing.
- **Not fixed:** the parts, their order (there may be no fixed order at all, e.g. a part picker), the keys, captions, scripts and the look. Decided in the talk.
- **Agreed in the talk (2026-11-27):**
  - **No fixed order, two levels of choosing.** Main menu → **Presentation** → the **part list** → click a part → its **slide list** → click a slide → the slide plays. Parts and slides are plain text buttons in the main-menu look (no icons, no images), over the same dim drifting Music Room. Esc / Back goes up one level (slide → slide list → part list → main menu).
  - **Inside a slide:** PageDown / PageUp (what clickers send) and two small clickable ◀ ▶ buttons in a top corner go to the next / previous slide of the part (a click on them never fires); Backspace reloads the slide; Esc goes back to the slide list (the menu pauses; no pause menu or settings while presenting). Arrow keys stay movement.
  - **On screen:** nothing but the game and the ◀ ▶ buttons: no captions, no chapter tag, every diagnostic hidden (F10 state). The test console (`~`) stays available for live fixes.
  - **Slides:** every slide loads from scratch with a fixed seed and **buddha mode** (HP never drops below 1); no timed scripts, the setup only places things, then you play live. One group of creatures per slide.
  - **Parts and slides** (only built content; unbuilt creatures and perks are added to the file once they exist):
    - **Rounds:** Round 1 · Round 3 with coins (doors, armor, lucky chest) · Round 6 with the doc 11 coins · Round 9 (every built creature mixed; the later rounds are mostly stand-ins) · Hard round 13 in the Kitchen (bat packs).
    - **Creatures:** Zombies (+ shielded) · Spiders (3 kinds) · Skeletons · Bomb + Volatile Skeletons · Bats + Zigzag Bats · Tanks · the lineup of every built creature.
    - **Weapons** (a few creatures + one set): Pistol / Shotgun / Knife · Sniper / Ray Gun / Hammer · Rifle / Rainbow Rifle / Red Light Saber · upgraded Pistol U3 / Laser Pistol / Knife U3.
    - **Perks** (one slide each, something that shows it): Quick Fire · Speed · More HP · Golden Bullets · Slow Bullets · +1 Perk Slot · Fast Hands (Rainbow Rifle + Pistol) · Barricadman.
    - **Power:** notes on **every Dining Room clue spot**, each with a random text (`clue showcase dining`, a test tool: a real match has one note) · switch → task → lights on · one slide per built task (Timing Bar, Aim Test, Quick Math, Signal Conflict) · a room with the power off · the same room with it on.
    - **Machines:** Upgrade Machine · Dragon's Wrath next to a crowd · Rota Fortunae.
    - **Boss:** Round 10, the Brood Mother (a slot for the round 20 blob later).
  - **Data file:** `dev/presentation.py`: `PARTS` (part name + slides), each slide a name + difficulty + seed + setup lines (optionally a base `scenario` from `dev/scenarios.py` whose setup runs first), plus `ALWAYS` (lines every slide ends with: `buddha on`). Loaded by path at startup (and `reload presentation`); next to the exe it is the copy used.
  - **Outside test mode** Presentation turns the dev layer on while it runs (all hidden) and swaps in an in-memory save (keeping your settings); leaving to the main menu removes both, so normal Play never has it (§9 #8). `--presentation` starts on the part list (works with `--test`).
- **Files:** `core/presentation.py` (pure: parse + checks + slide → scenario), `scenes/presentation.py` (the controller: start / stop, slides, ◀ ▶ layer, commands, panel), `ui/menus/main.py` (part / slide pages), `systems/clue.py` (`clue showcase`), `dev/presentation.py`, `app.py`, `main.py`.
- **Test mode:** `present` (state), `present start|stop`, `present list`, `present part <n>`, `present slide <part> <n>`, `present next|prev|reset|menu`, `reload presentation`, `clue showcase <room>`, panel `presentation`; scenario `present_flow` (headless checks with `present expect`); `--smoke` also loads every slide.
- **pytest:** parsing (bad entries left out with a named problem, ids, ALWAYS appended, base scenario first), next / prev clamping, clue showcase (one note per spot, distinct texts, picking one leaves the rest).
- **Done when:** what was agreed works from the main menu and in the exe; editing `dev/presentation.py` next to `Mortui.exe` shows up after a restart; every slide loads from scratch with no leftovers from the slide before; leaving the presentation leaves no dev layer in normal play.
- **How to check:** start Presentation from the main menu; open parts in a different order than written, go through their slides with PageDown / PageUp and the ◀ ▶ buttons, Backspace, Esc back to the lists; play a slide (buddha: you never die); Quit to the main menu and Play: no console. In the exe: change a slide name in `dist/Mortui/dev/presentation.py`, restart, see it.

### Slice 26 ★ — Class build (submission 1)
- **Read:** doc 00 §17–§19; this plan §7 (R3).
- **Adds:** final `tools/build_exe.py` (onedir, icon, version, windowed, test mode only with `--test`), a short `README.txt` (how to start, controls), zip of `dist/Mortui/`; the presentation from slice 25 working in the exe; test on **another Windows PC (or a clean virtual machine) without Python**; fix path / font / SVG / save / audio issues; the user rehearses and records the **backup video**.
- **Done when:** the zip unpacks and runs on the other PC: a full match (won by the stand-in round 20 if the blob isn't built), the presentation, settings saved; the status notes list the exe size and anything odd.
- **How to check:** copy the zip to the other PC, play a round, run the whole presentation.

### Slices 27–45 (nice-to-have)

Short rows. The first commit of each expands its row into the full template (§1). Each still ends with `dev.check`, its scenario and its status line.

| # | Slice | Needs | Read | Adds | Scenario / check |
|---|---|---|---|---|---|
| 27 | Upgrades A | 21 | doc 05 §6.3–§6.5 | Unique U2 / U3: Shotgun (+2 pellets, glancing stun), Sniper (pierce 3, headshot crit + "CRIT"), Rifle (faster, lone target), Rainbow (slow / speed trails) | `lane` at `u2` / `u3`; pytest: crit zone, lone-target bonus |
| 28 | Upgrades B | 21 | doc 05 §6.3–§6.5 | Ray Gun (rear shot), Laser (heat damage, heat speed), Hammer (360°, stun), Saber (block, reflect) | `lane`; reflect a Skeleton bone |
| 29 | Poison Zombie & Splasher | 13 | doc 03 §2, §4; doc 12 B3 | Poison (DoT on the player, regen reset, no i-frames, refresh), Splasher (14-tile flask, splash on wall / max range, player only) | rounds 11 and 14 |
| 30 | Carrier / Baby & Hound | 13 | doc 03 §2; doc 12 B3 | Carrier drops a Baby (cap-free, 1-tile exit, no shield); Hound (pounce, latch cap 3, drain, slow by count, circling, re-latch cooldown, knife detaches) | `hounds5`, `closet_lab`; rounds 15–17 |
| 31 | Pulse Cannon | 21 | doc 05 §3, §6 | Swept projectiles; 7 points cut by walls, widening, pierce cap, charge U2, recall U3 | `lane`; pytest: point cut-off |
| 32 | Slime Gun | 31 | doc 05 §3, §6 | Bounces, damage per bounce, fire U2, spreading fire U3 | `lane`; pytest: bounce damage table |
| 33 | Tech Charge | 31 | doc 05 §3, §6 | Throw, land, right-click detonate, LOS blast, self-damage, chain Volatile, mini charge U2, double blast U3, removal when replaced | `lane`, `shield_matrix` |
| 34 | Robotic Boomerang | 31 | doc 05 §3, §6 | Throw / park / recall through walls, throw & catch timing, spin U2, vortex U3, removal when replaced | `lane` |
| 35 | Hard perks | 20, 33, 34 | doc 09 §3.4, §3.8, §3.9, §3.11 | Energy Shield (player bubble, recharge ring), Heaven's TP (T, invuln, "Heaven is closed"), +1 Weapon Slot (slot 3, highest-slot loss), Sacrifice of Arms (gun choice, ×1.5, 3 → 1 case) | `slot_swap` (full version needs 33 and 34) |
| 36 | Bob the Builder? | 20 | doc 09 §3.13; doc 04 §3.1 | Wall placement (snap, stop at walls, gaps), planks, weighted field + plain distance for spawns (§2.7), blocks shots and bats, **same opening as at barricades** (1 tile / 2 planks for 1-tile creatures, 4 planks for the others; §9 #5), bosses break it in one hit, no coins, 20 s life, 45 s cooldown | `bob_corridor`; pytest: placement on hand-made grids |
| 37 | Tasks A | 19 | doc 08 §8, §9 | Color Sequence (patterns + tones, idle warning), Code Lock (Wordle hints, digit strip) | `task <name> hard`; 1,000-instance validate |
| 38 | Tasks B | 19 | doc 08 §7, §10 | Box Count, Typing (30 sentences, charge bar) + `typing browse` | same |
| 39 | Task C | 19 | doc 08 §5 | Integral (∫ drawing with limits, whole answers, double integral on Hard) | same |
| 40 | Task D | 19 | doc 08 §12 | Relay Logic (layered gates, columns without crossings, TEST, lit wires) | same; pytest: re-roll rules |
| 41 | Round 20 blob A | 22 | doc 04 §9.2; doc 12 B4 | Boss spot choice, ooze entrance, hunt on the big-body field, Line / Explosion / Pull (walking path) + parry, attack rules and fallbacks. **The normal round 20 keeps its stand-in ending**; the blob is reached through `r20_tunnel` only | `r20_tunnel` |
| 42 | Round 20 blob B | 41 | doc 04 §9.2 | Split 1 at 75% (HP lock), split 2 at 25% (no HP lock, 10 s rule, skipping it allowed), 16 mini-blobs (3 kinds), crawl + fuse, kill-only fused HP, projected HP bar, event-started waves, **real victory** (everything dies with the blob, queued waves cleared). Switches round 20 to the real boss | `r20_split`: kill in the 10 s window, kill all 16 minis; win the game |
| 43 | Menus & hints polish | 24 | doc 12 C6, D1; doc 12b §5 | Living main-menu background (zombie shambling past), first-time hints (once per save, setting) + `hints on|off`, `hud_extremes` complete, `text browse` | `hud_extremes`, fresh save |
| 44 ◆ | Feature freeze & final submission build | 29, 30, 41, 42 (+ whatever else is done) | doc 11 §3; doc 13 §14 | `r18_build`, balance pass on both difficulties (round report vs doc 11 §2), final presentation parts, final exe on another PC or a clean VM, won by killing the blob on Easy and Hard | full Easy and Hard runs |
| 45 | Final art & sound | 26 | doc 00 §15–§16 | Model comparison on the 3 test assets in game, style lock, art pipeline script, PNG swaps in batches, final SFX (`15-audio.md`; music tracks already staged in `assets/music/` and enabled in slice 24) | `art png` vs `art svg`, `lineup`, `crowd` |

If the deadline is close, a good order toward the full game (slice 44) is: **30 → 29 → 41 → 42 → 37 → 38 → 27 → 28 → 31 → 32 → 33 → 34 → 35 → 36 → 39 → 40 → 43**. The presentation needs none of them.

### Slice 27 — Upgrades A: Shotgun, Sniper, Rifle, Rainbow Rifle (expanded)
- **Needs:** slice 21 (🔍: upgrade levels, `systems/status.py` stun, `weapons/upgrades.BUILT_UNIQUES`).
- **Read:** doc 05 §2 (status effects, pierce), §6.3–§6.5; doc 12 B7 (Sniper crit, Rainbow trails); doc 12b §2.
- **Adds:** the 8 unique effects of these four guns (they leave `BUILT_UNIQUES`' stand-in list, so the Upgrade Machine shows their 12b texts):
  - **Shotgun U2 +2 pellets:** 10 pellets in the same fan (data: `pellets` in the U2 row; 10 × 0.15 = 1.5 tiles of push). **U3 glancing stun:** a creature that survives a blast after **1–2** of its pellets landed (shield-absorbed pellets don't count) is stunned `SHOTGUN_STUN_TIME` through `status.stun` (bosses / dummies immune).
  - **Sniper U2 pierce 3** (data). **U3 headshot:** a hit whose ray passes within `SNIPER_CRIT_ZONE` × the creature's radius of its center deals × `SNIPER_CRIT_MULT`; each pierced creature is checked on its own; no extra coins beyond the HP removed; a shield-absorbed hit is no crit. White-gold spark + **"CRIT"** pop-up + its own sound.
  - **Rifle U2 faster fire** (data: `fire_interval` × 0.8 of the base, doc 0.10 → 0.08; the base is tuned to 0.15, so 0.12). **U3 lone target:** damage × (1 + max(0, `RIFLE_LONE_BONUS` − `RIFLE_LONE_PER_NEIGHBOR` × n)), n = other living creatures (not in a closet) whose center is within `RIFLE_LONE_RADIUS` of the target's center.
  - **Rainbow U2 slow trail:** bursts are counted per gun; every `RAINBOW_TRAIL_EVERY`th burst lays a trail along its first bullet's ray (from the player to where it stopped: first hit, wall or range), `RAINBOW_TRAIL_WIDTH` wide, `RAINBOW_TRAIL_TIME` long; creatures touching it are slowed `RAINBOW_SLOW` (status slows: strongest counts, bosses immune). **U3 speed trail:** a second trail on the bursts `RAINBOW_SPEED_TRAIL_OFFSET` after the slow ones; touching it gives the player `RAINBOW_SPEED_BONUS` (walk / sprint) for `RAINBOW_SPEED_TIME`, restarted by touching it again; adds up with the other speed bonuses (caps apply).
  - Looks: slow trail = frost-white shimmer, speed trail = rainbow shimmer (pygame.draw, sparkles after the lighting), CRIT spark + pop-up. Sounds: `sniper_crit`, `rainbow_trail`, `speed_trail_on` (glancing stun uses `creature_stun`).
- **Files:** `weapons/uniques.py` (pure: crit test, lone bonus, glancing count, trail schedule + trails, speed boost), `weapons/{base,hitscan}.py` (hooks), `systems/combat.py` (hit note in the log line), `systems/player.py` (speed bonus), `render/uniques.py`, `devmode/{overlays,panels,checks}.py`, `scenes/match.py` (sounds), `tools/make_sounds.py`, `mortui/data/texts.py`, `dev/scenarios.py`.
- **Balance:** `SNIPER_CRIT_ZONE`, `SNIPER_CRIT_MULT`, `RIFLE_LONE_*`, `RAINBOW_TRAIL_*`, `RAINBOW_SPEED_TRAIL_OFFSET`, `RAINBOW_SLOW`, `RAINBOW_SLOW_LINGER`, `RAINBOW_SPEED_BONUS`, `RAINBOW_SPEED_TIME`, `SHOTGUN_STUN_MAX_PELLETS`, `SHOTGUN_STUN_TIME`, the U2 / U3 rows of `WEAPONS`; `VISUALS` for the trail / crit looks.
- **Test mode:** `uniques` (built uniques + the held gun's unique state: bursts and the next trail, crits, lone bonus on the aimed creature), `uniques expect <what>` (automation fails otherwise), `trails [clear]`, `trail slow|speed` (test tool: lay one along the aim through the same function), weapons panel lines (bursts / next trail / crits / lone bonus), player panel speed-trail line, overlay `uniques` (trails with kind + time left, the crit zone on every creature while a Sniper U3 is held, the 3-tile lone-target ring on the aimed creature while a Rifle U3 is held), log events (`crit`, `trail`, `glancing stun`, `speed trail`). Scenario `uniques_a` (headless, `uniques expect`); by hand: `lane` + `weapon shotgun|sniper|rifle|rainbow u2|u3`.
- **pytest / validate:** crit zone (inside / just outside 0.35 r, pierced creatures each on their own), lone-target bonus (0 / 1 / 2 / 3+ neighbors, closets and the dead don't count), glancing rule (1–2 landed pellets stun, 3+ don't, a kill doesn't, an absorbed blast doesn't), trail schedule (every 4th burst slow, offset 2 speed), trail touch geometry, slow trail slows 30% (no stacking, bosses immune), speed trail +0.25 / +0.20 restarts, Shotgun U2 10 pellets / 1.5 push, Sniper U2 hits 4; validate: every built unique belongs to a weapon, the U2 data rows really change what they promise, shared values in range.
- **Done when:** in `uniques_a` every check passes: Shotgun U2 fires 10 pellets, U3 stuns a grazed Zombie and not a point-blank one; Sniper U2 pierces 4, U3 crits a centered shot (× 2, "CRIT") and not an off-center one; Rifle U2 fires every 0.12 s, U3 hits a lone Zombie for +45 % and a crowded one for less; Rainbow U2 lays a slow trail on the 4th burst that slows a Zombie, U3 a speed trail on the 2nd / 6th that speeds you up; the Upgrade Machine shows the real 12b texts for all 8.
- **How to check:** `lane`, then `weapon sniper u3` (aim at the line of 5, center a dummy: CRIT), `weapon shotgun u3` + `spawn zombie` a few tiles away (graze it: stars), `weapon rifle u3` (the lone dummy vs the crowd, `overlay uniques`), `weapon rainbow u3` (hold fire, walk onto the rainbow trail: faster; zombies on the white one: slower). `uniques_a` plays it all by itself.

### Slice 28 — Upgrades B: Ray Gun, Laser Pistol, Hammer, Red Light Saber (expanded)
- **Needs:** slice 21 (🔍: upgrade levels, `systems/status.py` stun, `weapons/upgrades.BUILT_UNIQUES`) and slice 27 (🔍: `weapons/uniques.py`, `render/uniques.py`, `uniques` overlay / commands).
- **Read:** doc 05 §2 (status effects, pierce, right click), §4 (Saber battery / hilt bash), §6.3–§6.5; doc 12 B2 / B7; doc 12b §2.
- **Adds:** the remaining 8 unique effects of the built weapons (all 20/20 uniques of the 10 built weapons leave `BUILT_UNIQUES`' stand-in list, so the Upgrade Machine shows their real 12b texts):
  - **Ray Gun U2 Rear shot (`rear_shot`) & U3 (`rear_full`):** right click (`press_alt`, click buffer) while holding the Ray Gun fires a ray **straight behind you** (`facing + pi`) with unlimited range (stops at walls / `O`) and unlimited pierce, using 1 ammo (blocked by sprinting / reloading / switching; empty mag reloads or clicks dry). Own fire interval `RAY_REAR_INTERVAL` (0.5 s, affected by Quick Fire), independent of left click. Damage share `RAY_REAR_DAMAGE` (U2 50%, U3 100%, stored in the U2 / U3 rows as `"rear"`). Emits normal `"shot"` event with `rear=True` along the rear angle + hit note.
  - **Laser Pistol U2 Heat damage (`heat_damage`):** damage × (1 + `LASER_HEAT_DAMAGE` × heat fraction), reading the gun's heat fraction before the shot adds +1 heat (0% at cold, +45% at 90% heat). **U3 Heat speed (`heat_speed`):** while holding the Laser Pistol, up to `LASER_HEAT_SPEED` (+0.15 walk / +0.10 sprint) scaled by heat fraction (half at 50% heat), via `weapons.speed_bonuses` (caps apply; you hold either Knife U2 or Laser U3, never both).
  - **Hammer U2 Full swing (`full_swing`):** `arc` 120° → **360°** in the U2 row (data); knockback points straight away from the player (`melee.resolve`). **U3 Stun (`stun`):** every creature hit that survives (and wasn't shielded) is stunned `HAMMER_STUN_TIME` (1.0 s) through `status.stun` (bosses / dummies immune).
  - **Red Light Saber U2 Block (`block`):** for `SABER_BLOCK_WINDOW` (0.2 s) after each powered Saber swing lands (not a hilt bash; ends if you switch away or replace the Saber), incoming **projectiles** (Skeleton bone, Spider Queen web glob — no slow, no cobweb patch) and **melee hits** (creature strikes, Queen bite) from the **front `SABER_BLOCK_ARC` (90°)** around `p.facing` are blocked (0 damage, no push, no hurt i-frames, no regen reset; explosions and flank/rear hits are not blocked). **U3 Reflect (`reflect`):** whatever is blocked deals `SABER_REFLECT_MULT` (2×) saber damage to whoever sent it, instantly, through `combat.hit_creature` (coins, shields and boss HP locks apply; if the sender is already dead, nothing happens).
  - Looks: smooth 360° Hammer sweep (`render/effects.py`), Saber guard arc during the block window + parry sparks on block + crimson-white reflect beam back to the sender, subtle Laser heat aura while `heat_speed` runs (`render/uniques.py`). Sounds: `ray_gun_rear`, `saber_block`, `saber_reflect` (Hammer stun uses `creature_stun`).
- **Files:** `weapons/uniques.py`, `weapons/{base,hitscan,melee,projectiles,upgrades}.py`, `systems/{combat,player,explosions}.py`, `creatures/base.py`, `bosses/queen.py`, `render/{uniques,effects}.py`, `devmode/{overlays,panels,checks}.py`, `scenes/match.py`, `tools/make_sounds.py`, `balance.py`, `dev/scenarios.py`, `tests/{test_uniques_b,test_upgrades}.py`.
- **Balance:** `RAY_REAR_DAMAGE`, `RAY_REAR_INTERVAL`, `LASER_HEAT_DAMAGE`, `LASER_HEAT_SPEED`, `HAMMER_STUN_TIME`, `SABER_BLOCK_WINDOW`, `SABER_BLOCK_ARC`, `SABER_REFLECT_MULT`, U2 / U3 row data (`"rear"`, `"arc": 360`), `UPGRADE_FIELDS`, `VISUALS` for block arc / parry flash / reflect beam / heat aura, `OVERLAY_UNIQUE_COLORS` (`"rear"`, `"block"`, `"hammer"`), load checks.
- **Test mode:** `uniques` (shows melee unique state and Slice 28 match counts too: `rear_shots`, `hammer_stuns`, `blocks`, `reflects`), `uniques expect` extended (`rear <n>`, `hammer_stuns <n>`, `blocks <n>`, `reflects <n>`, `block on|off`, `speed_walk <x>`, `speed_sprint <x>`), weapons panel unique lines for guns and melee (Ray Gun rear timer, Laser heat dmg/speed, Hammer 360°/stun, Saber block/reflect), overlay `uniques` (Ray Gun rear line, Hammer 360° reach ring, Saber front 90° block sector), log events (`rear`, `block`, `reflect`, `stun`). Scenarios `uniques_b` (headless, `uniques expect`) and `uniques_b_look`.
- **pytest / validate:** `tests/test_uniques_b.py` (Ray Gun rear U2 50% / U3 100%, independent interval, ammo / sprint / reload guards; Laser U2 heat damage at 0% / 50% / 90%, U3 heat speed only while held, caps; Hammer U2 360° + away knockback + wall check, U3 1.0 s stun, shield / kill / boss / dummy immunity; Saber U2 block window timing, hilt bash no block, switch cancels, front 90° vs side / rear, Skeleton bone + Queen web no slow / cobweb, explosion not blocked, U3 reflect 2× saber damage, dead sender no-op, shield absorbs reflect). `dev/validate.py` (`check_uniques`) verifies all 16 uniques in `uniques.BUILT` (20/20 total) and Hammer U2 `arc` / Ray Gun `rear` / Laser / Saber values.
- **Done when:** `py -m dev.check` green; in `uniques_b` every check passes (Ray Gun rear U2 50% / U3 100% + independent of left click; Laser U2 +45% at 90% heat & U3 faster walk/sprint with heat; Hammer U2 hits behind you & U3 stuns 1.0 s; Saber U2 blocks a Skeleton bone & front melee hit and doesn't block from behind, U3 reflects a Skeleton bone for 2× saber damage killing it, dead sender does nothing); Upgrade Machine shows the real 12b texts for all 20/20 uniques of the 10 built weapons.
- **How to check:** `lane` + `weapon ray_gun u2|u3` (right click fires behind while left click fires ahead), `weapon laser u3` (shoot to build heat, watch damage and movement speed grow), `melee hammer u3` + `spawn zombie` behind you (360° push + stun stars), `melee saber u3` + `spawn skeleton` (swing just before the bone arrives -> blocked + red reflect beam); `upgrade_shop` with Ray Gun / Laser / Hammer / Saber; `uniques_b` and `uniques_b_look`.

---

## 7. Biggest risks

| # | Risk | What the plan does |
|---|---|---|
| R1 | **Flow field cost**: a full BFS is ~19 ms in pure Python; two to three fields with bats and bosses | Budgeted, double-buffered rebuilds with root + revision tags, close-range direct steering, wave starts wait for a current field (§2.7). **Measured on the full map in slice 5** (`perf_fullmap`, wall-clock log) and again in slices 12, 14 and 22. Fallback: 2 × 2 coarse grid outside a per-tile window |
| R2 | **Drawing cost**: up to 45 creatures made of parts, effects, lighting and room darkness | Chunked map, `fblits`, 5° rotation cache, quantized rig angles, darkness at tile resolution in a 32-bit surface smooth-scaled once, particle counts in `VISUALS`. Stress checks in slices 5 (`cap26`), 10 (`crowd`), 12 (`perf_fullmap` + lighting), 15 (`bats_deadend_r13h`); `stress150` for diagnosis |
| R3 | **The build**: PyInstaller with Python 3.14, the SVG loader, fonts, paths, external `.py` data files, no stdout | **Exe in slice 0**, with `balance` / `dev` excluded and loaded from next to the exe, the stdout guard, rebuilt whenever an asset type or data file is added; real test on another PC in slice 26. Onedir (fewer antivirus false alarms) zipped. One `paths.py`. If SVGs fail inside the exe, `tools/rasterize_svgs.py`. Last fallback: `requirements.txt` + `py main.py` (doc 00 §18) |
| R4 | **Scope**: 15 creatures, 2 bosses, 14 weapons × 3 upgrades, 10 tasks, 13 perks, 3 machines, menus | Presentation-critical slices first; **stand-ins** keep all 20 rounds and both difficulties playable from slice 7; everything is data in `balance.py`; slice 26 is a full submittable build before any nice-to-have |
| R5 | **The user can't read code**: bugs must be found without debugging | pytest + `dev.validate` + `--smoke` every slice, a director simulation through all 20 rounds, automation screenshots checked by the thread, bug record with seed + commands, readable errors, status notes for known bugs |
| R6 | **Thread drift** (each slice starts fresh) | `CLAUDE.md`, the status block, per-slice **Read** lists, **Needs** for the nice-to-haves, one shared registry, stand-ins as the only way to reference missing content |
| R7 | **pygame limits**: SVG features, Windows DPI, window drag freeze, `~` as a dead key, `smoothscale` formats, no audio device | SVGs only with plain shapes and gradients (doc 12 A3); DPI awareness; `dt` cap + dropped pause time + `spike` test; F1 next to `~`; 24 / 32-bit surfaces for `smoothscale`; dummy SDL drivers under `--hidden` |
| R8 | **Big bosses wedging** on 1-tile paths | Clearance map (Chebyshev ≥ 2) + big-body field rooted at the nearest valid tile (§2.7); `r10_phase3`, `r20_tunnel` test it |
| R9 | **Determinism**: variable `dt` makes positions differ between runs | Automation runs a fixed step (§2.2); random choices come from streams, so they repeat even in real play |

---

## 8. `CLAUDE.md` (created in slice 0)

The file the threads read automatically. Slice 0 writes it with this content (it may be tightened later, never loosened):

```markdown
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
```

---

## 9. Design problems found

Listed, not changed. The user decides; until then the plan uses the reading in *italics*.

**Decided by the user (2026-11-25):** #1, #2, #5, #6, #8, #9. The decisions are written into the design docs (03 §Armor pierce, 05 Pistol U2, 09 §3.7 and §3.13, 12 light sources, 13 §1), so slice threads get them from the docs.

| # | Problem | Where | Plan's reading until decided |
|---|---|---|---|
| 1 | **+1 Perk Slot with full slots:** the normal rule opens the replace screen, but this perk adds the slot it needs (net zero), so replacing would leave an empty slot | doc 09 §1, §3.7 | **Decided:** it can always be bought, even with 3 perks; no replace screen |
| 2 | **Pistol U2 "each click fires 2 bullets"**, but the Pistol is automatic, not semi-auto | doc 05 §5.1, §6.3 | **Decided:** each automatic shot is a 2-bullet pair (2 ammo); with 1 bullet left, only 1 fires |
| 3 | "Same seed + same scenario = the same state" can't hold for positions with variable `dt` | doc 13 §1, §8.3 | *True for random choices always; for everything in automation (fixed step)* |
| 4 | Rounds 10 and 20 have `wave_interval: None` (their waves follow the boss), so they have no timing before their boss exists | doc 04 §8 | *Stand-in rounds use `STANDIN_BOSS_WAVE_INTERVAL`; the round list itself is never edited* |
| 5 | **Bob's wall opening:** doc 09 says creatures break a 2-tile opening (4 planks) in the wall, while at barricades 1-tile creatures need only 1 tile. Intended? | doc 09 §3.13 vs doc 03 §5 | **Decided:** same as barricades: 1-tile creatures break 1 tile (2 planks), the others 2 tiles (4 planks); doc 09 updated |
| 6 | **Boss `armor_pierce`** is promised in doc 03 §4 but no number is given for either boss; blob speeds, windups, mini-blob hitboxes are TBD | doc 03 §4, doc 04 §9 | **Decided:** bosses have no armor pierce (`armor_pierce` 0); doc 03 updated. Blob numbers still TBD, filled in slice 41 |
| 7 | The brief asks for a "coarse flow field"; doc 00 §3 says one arrow per tile and a 2×2 grid only if profiling needs it. Doc 03 §5 says "BFS", but Bob's wall needs weighted costs | brief §3, doc 00 §3, doc 03 §5, doc 09 §3.13 | *Per tile; weighted (Dial's) only while a Bob wall exists, with plain distance kept for spawns (§2.7)* |
| 8 | **Test mode is "hidden in the final build"** (no console without the flag), but the presentation is started from the main menu of the final build and its "behind the scenes" part shows the test console and overlays | doc 13 §1 vs doc 00 §17 | **Decided:** Normal Play never has the dev layer; Presentation mode turns it on while it runs |
| 9 | **Light sources** (chandeliers, lamps, candles) are described, but the map has no positions for them | doc 12 A6, B7 | **Decided:** a `light` map object, proposed per room by script and checked by the user in the editor (slice 12) |
| 10 | Round 10 brood wording: "the brood does not die with it" (must be killed) and later "the brood dies with its queen" | doc 04 §9.1 | *No conflict in the rules: the second sentence means spiders never spawn again after round 10. Worth rewording* |
| 11 | Small text slips: 12b's door prompt example says 750 (prices are 500 / 675 / 875 / 1,175); 00 says "15 spawnable", 03 says "14 + Baby"; 00 §3 still says the map is ~11k × 6.5k px (30 px tiles; it's 7,480 × 4,360 at 20 px); 12b says "Iron Helmet" but no doc names the armor pieces | docs 00, 03, 12b | *Prompts use the real price; armor names go in `data/texts.py` as "Iron …" (weak) / "Steel …" (strong)* |
| 12 | "Can you buy a weak piece while owning the strong one?" is still open in doc 00, but 12b already answers it ("Already wearing better") | doc 00 open questions | *Not allowed* |
| 13 | The power offer rule ("never the same 3") needs at least 4 tasks | doc 07 §5 | *Slices 18–19 build 4 tasks; in between, the rule is skipped and logged* |
| 14 | **A player standing in a barricade's open opening** blocks the creature inside: it can't step out, and nothing says it may attack from there, so it would be stuck and harmless (an exploit) | doc 00 §4, doc 03 §5 | *Slice 6: once its opening is open, a creature inside acts like one outside (walks out, and strikes a player in reach). Behind intact planks it never attacks* |
| 15 | **Repair timing and "keeps progress":** does the first plank come back at the end of the 1.5 s wind-up or one interval later? Is a half-done plank kept when you step away? | doc 00 §4, doc 02 §4 | *First plank at wind-up + interval (2.3 s); repaired planks stay, the plank in progress and the wind-up start over on the next lock (also after a creature blocked it)* |
| 16 | **HP rounding:** doc 04 §4 writes `round(base_hp × hp_mult)`. Python's `round` sends exact halves to the even number (45 × 2.5 = 112.5 → 112, 65 × 2.5 → 162), and doc 11 §2's income table was computed that way (Hard round 16 is 7,525 only with it) | doc 04 §4, doc 11 §2 | *Python's `round` exactly as written (`roundplan.scaled_hp`); half-up would add 12.5 coins to Hard round 16* |
| 17 | **Held back over the cap:** doc 04 §3.4 says creatures over the cap are held back and dealt again when released, but not how many are released at once or which first | doc 04 §3.4 | *When a creature's turn comes at its barricade and the cap is full, it (and the rest of that barricade's queue) is held back. Released first-in first-out, as many as `cap − alive − still queued`, dealt from the barricades near the player at that moment* |
| 18 | **`round <n>` mid-match** (doc 13 §13.3: "grace or break timer") | doc 13 §13.3 | *The grace (3 s) if no round has begun yet in this match, else the break (10 s); creatures of the old round that haven't spawned are dropped (logged), living ones stay and must die before the new round can end* |
| 19 | **Shotgun distance table:** doc 05 §5.2 says "distances edge to edge", but its pellet counts only hold when measured from the **shot origin (the player's center, doc 05 §2) to the Zombie's edge**; from the player's edge, 1.2 tiles gives 4-5 pellets, not 6+ | doc 05 §2, §5.2 | *Measured from the shot origin: `dummy ... origin=center` places the lane markers that way; with it every row holds (6 / 4, 5 off-center / 4 / 2 / 0)* |
| 20 | **Shotgun knockback direction:** "0.15 per pellet, max 1.2 for all 8" only adds up if every pellet pushes the same way | doc 05 §2 | *Every pellet pushes along the aim (not along its own fan angle), so 8 pellets = exactly 1.2 tiles* |
| 21 | **Rainbow burst while the trigger is released:** doc 05 says sprint or an empty magazine stop a burst, nothing about letting go | doc 05 §2 | *A started burst finishes (3 bullets) when you let go; switching weapons also stops it (the gun leaves your hands)* |
| 22 | **The 3rd failure:** doc 07 §5 says the menu closes after the 3rd failure, doc 08 §1 says a failure shows the correct answer first | doc 07 §5, doc 08 §1 | *The failure screen shows the solution with a Close button (Esc / E / Enter too); closing it unpauses and says "Try again."; the payment is already used up, so the next E draws a new offer* |
| 23 | **Knife / Hammer damage steps:** doc 05 §6.1 says damage steps are base x 1.34 / 1.67 / 2.00 **rounded up**, but its table writes 20 / 25 / 30 for the 15-damage melee weapons (rounded up would be 21 / 26 / 30) | doc 05 §6.1 vs §6.2 | *The table values (20 / 25 / 30), stored as data; every other row follows the round-up rule (validate + pytest check it)* |
| 24 | **Knife U3 stab details:** who it hits, a miss, bosses and wind-ups aren't spelled out | doc 05 §6.3 | *The NEAREST creature in the knife's own arc and reach (a wall stops it, closets reachable); a miss still uses the 12 s cooldown (like a swing); it cancels a wind-up like any knife hit; "never on bosses" = bosses never bleed (the stab itself still hits them); an Energy Shield takes the stab whole and nothing bleeds* |
| 25 | **Round 10 timing and lock-in:** "at round 10 the gate opens", "3 tiles inside the Ballroom floor" | doc 04 §9.1, doc 02 §3 | *The `round_10` gate opens when round 10 BEGINS (after the break, right after the "Round X" banner, then the gates message). Lock-in = the player's center on pure Ballroom floor and at least BOSS_LOCKIN_DEPTH (3) tiles from every gate footprint; a gate something stands in waits a step* |
| 26 | **Where she drops, and phase 1's brood** | doc 04 §9.1, doc 12 B4 | *BOSS_DROP_DISTANCE (10) tiles from the player toward the Ballroom's middle, on the nearest big-body-valid tile; phase 1's egg sacs appear at lock-in (they hatch while she lands). Brood ring / player / spacing distances are tile centers; eggs hatch after egg_time (1 s) + 0.08 s per egg* |
| 27 | **The brood "ignores MAX_ALIVE"** | doc 04 §9.1 | *The alive cap counts only normal creatures: the brood and the boss neither count toward it nor wait for it; the round still ends only when everything (boss and brood too) is dead* |
| 28 | **Numbers the doc leaves open** (web wind-up / speed / flight range, bite reach / cooldown, knockback resistance, strafe timing) | doc 04 §9.1 | *Guesses in `balance.BOSSES` (web wind-up 0.45 s, 13 t/s, flies 13 tiles; bite reach 1.3 edge to edge, 0.9 s cooldown; kb_resist 0.9). "Keeps 6-9 tiles", "range 10" and "within 2.5" are edge to edge, like every creature range* |
| 29 | **Hits during a summon, and a boss killed early** | doc 04 §9.1, doc 12 B4 | *A summon's invulnerable hits pay 0 and shimmer gray like HP-lock hits. If the boss dies before every phase started (only possible with dev kills), the waves of the phases that never started are dropped so the round can end; `boss phase n` skips the earlier phases' brood and waves (test tool)* |
| 30 | **Dragon's Wrath "1 per round"** and what its kills do | doc 10 §3 | *The round NUMBER it was bought in is kept: a new round frees it (buying it in the break counts for the coming round, the director already shows that number). Its kills are not hits: a Volatile killed by it doesn't explode, Max Ammo carriers still drop, they count as kills (stats, round end) but never for a weapon or Golden Bullets* |
| 31 | **Rota Fortunae details** the doc leaves open | doc 10 §4-§5, doc 12 C1 | *The bet is paid as spending ("Coins spent"), a win comes back as `gamble` income. Max with fewer than 10 coins keeps the minimum bet (red price, grayed Spin). The spin runs on the game clock, so a pausing menu (chest, power, Esc) holds it; side panels don't. The HUD wheel panel hides while any side panel is open (they share the left side); its result still counts. The panel keeps the wheel / color / bet between openings. The round-8 rumor shows once per match for GAMBLE_HINT_TIME (8 s) in the rumor style, not held until dismissed like the round-1 one (it is flavor)* |
| 32 | **Rifle U3 "within 3 tiles"** and who counts as a neighbor | doc 05 §6.3, §6.5 | *Center to center (the target's center to the other creature's center, ≤ `RIFLE_LONE_RADIUS`); dead creatures and creatures still inside a closet don't count; everything else does (lane dummies too, so the lane can show it). Each hit counts its own neighbors at the moment it lands* |
| 33 | **Rainbow trails: which path, and the speed trail at your feet** | doc 05 §6.4 | *Bursts are counted per gun (a new / replaced gun starts at 0; a burst stopped after its first bullet still counts). The trail follows the trail burst's FIRST bullet, from the player's center to where that bullet stopped (first hit, wall or range). A trail starts where you fired, so the player touches a fresh speed trail at once and the boost starts the moment it is laid (as written; it runs while you touch it + `RAINBOW_SPEED_TIME`). The slow trail slows lane dummies too; bosses are immune like every slow* |
| 34 | **Rifle U2 with the tuned base:** doc 05 writes 0.10 → 0.08; the base was tuned to 0.15 | doc 05 §6.3 | *The same step (× 0.8): 0.12 s, written in the U2 row* |
| 35 | **Shotgun U3 "hit by 1-2 pellets"** with an Energy Shield | doc 05 §2, §6.3 | *Only pellets that LANDED count (a shield takes the whole blast, so a shielded creature is never stunned by it); a creature killed by the blast isn't stunned; bosses and dummies are immune (status.stun)* |

---

## 10. Where the drafts disagreed

Three drafts were written independently (Claude, Neon, Astra; `design/scratch/`). What was picked:

| Topic | Claude | Neon | Astra | Picked & why |
|---|---|---|---|---|
| **Slice size** | ~39 small slices | 17 big slices (all 15 creatures in one, all 13 perks in one) | 19 big slices (slice 1 = test mode + build + whole first round) | **Small.** The brief asks for slices that fit one thread including testing and fixes; a 15-creature slice would run out of context. Their groupings were kept as the *order* of themes |
| **Build test** | Slice 0 | Slice 2 | Slice 1 | **Slice 0.** It costs little and the risk (3.14 + SVG + fonts in an exe) is the one that can kill the submission late. Astra's "rebuild when a new asset type comes in" was added |
| **Order of the middle** | Creatures → chest + weapons → power → perks → upgrade → boss | Doors → all weapons → all creatures → power → perks → machines → bosses | Feel → explore → waves → creatures → weapons → chest → power → stations → boss | **Claude's order**, because it follows the presentation's parts and keeps each slice playable; **Neon's point** that the chest needs enough weapons moved the weapons before the chest |
| **Unique upgrades** | With the Upgrade Machine | All U2 / U3 nice-to-have | With each weapon | **Mix:** general upgrades for all + Pistol / Knife uniques are ★ (enough to show upgrades in class); the other uniques are nice-to-have, moving-weapon uniques come with their weapon |
| **First tasks** | Quick Math, Timing Bar, Aim Test, Code Lock | + Color Sequence, Signal Conflict | + Integral | **Quick Math, Timing Bar, Aim Test, Signal Conflict:** the four with the least UI, and 4 is the minimum for the offer rule |
| **Menus & save** | Late, nice-to-have | ★ | ★ (with submission) | **★ but basic**: a start screen + minimal save early (slice 9), the main menu and settings in slice 24; the living background and hints are polish (43) |
| **Round 20 blob** | Nice-to-have | ★ | Needed for the full submission | **Nice-to-have for the class build, required for the final submission (◆ 44)**: the stand-in round 20 keeps the class build winnable |
| **Moving weapons, hard perks, late creatures** | Nice-to-have | ★ | ★ | **Nice-to-have**, same reason; stand-ins and the chest's built-only pool keep the game whole |
| **Prop tags** | Early (game feel) | Nice-to-have, late | With exploring | **★ (slice 11)**: the "shoot over it?" rule (doc 12 B6) and the room props are what make the mansion readable in class |
| **Game feel** | Right after first playable | Late | Slice 2 | **Slice 10**, right after the HUD: the roadmap (doc 00 §19) asks for it after the core combat slice |
| **Stand-ins for unbuilt content** | Yes | No | "Activate rounds as their creatures arrive" | **Stand-ins**: they're what makes "playable at the end of every slice" true with small slices |
| **SVG in the exe fails** | Fallback to source run | Rasterize SVG → PNG at build time | – | **Neon's rasterize step** first, the source run last |
| **Window scaling** | SDL `SCALED` | Manual letterbox | Manual letterbox | **`SCALED` with a manual fallback**: less code and GPU scaling; the fallback is one file |

---

## 11. Review (applied and rejected)

Two new delegates (Neon, Astra) reviewed the first version of this plan (`design/scratch/14-review-*.md`). Applied:
- **Flow field cost** (Neon 1, Astra 9, 12): a full BFS is ~19 ms, so rebuilds are budgeted and double-buffered, tagged with root + revision, wave starts wait for a current field, close range steers directly, performance is measured on the full map; numpy dropped as a fallback (§2.7).
- **Doors, gates and planks are `#` tiles; furniture, walls and closets have no room letter** (Astra 5, Neon 2): map state with dynamic tile kinds and a tile → rooms table (§2.3).
- **Exe traps** (Neon 3, Astra 20): `balance` / `dev` excluded from the bundle and loaded from next to the exe, stdout guard, presentation parts tested editable in the exe.
- **Presentation needs the dev layer** (Neon 3) and **presentation mode earlier** (Astra 3): commands and scenarios are always present, Presentation turns the dev layer on (§9 #8), presentation mode moved earlier with each ★ slice appending its part. **Later reversed by the user:** presentation mode is designed with the user and built last, in slice 25, just before the class build (doc 13 §15 already said "later").
- **The chest with 3 weapons** (Neon 4, Astra 7): 8 chest weapons are built first (slices 15–16), plus small-pool guards.
- **Big-body field** (Neon 5): Chebyshev clearance ≥ 2, rooted at the nearest valid tile.
- **Slices too big** (Neon 6, Astra 13): the old slice 1 split in two (1, 2), props split from lighting (11, 12), each moving weapon and the heavy tasks get their own slice; nice-to-have rows got **Needs** and are expanded to the full template by their first commit; mixed `O` / `+` props are one group.
- **Stand-in bosses** (Neon 7, Astra 2, 6): `STANDIN_BOSS_WAVE_INTERVAL`, victory screen in slice 9, a pure director simulation + `autokill` replace the uncheckable "long run", round 20 keeps its stand-in until slice 42, only split 1 has an HP lock.
- **Smaller fixes:** 640 px chunks (Neon 8); general-only text for unbuilt uniques (Neon 9); dependency slips: slow status with Slow Bullets, round-8 rumor with Rota, round 4's bombers, `bombers` growing with the Saber, `slot_swap` needing 33–34 (Neon 10, Astra 15); unassigned commands and files, light objects, Alchemy circuits as a dynamic overlay, headless audio, generated placeholder sounds (Neon 11); slice 0's own checks, the B6 read, slice 3's check through the panel, validate checks per slice (Neon 12, Astra 10); the rounds file stays the source of truth (Astra 4); a final ◆ submission gate after the real blob, tested on another PC / VM (Astra 1); smoothscale needs 32-bit surfaces (Astra 11); lane checks use burst numbers (Astra 14); `power_flow` coins (Astra 15); the power hint counter needs the minimal save (Astra 16); the audio stub from slice 1 (Astra 17); Bob's wall opening follows the barricade rule (user decision, §9 #5) and bosses break it in one hit (Astra 18); seen vs announced chest icon (Astra 19).

Rejected or changed:
- **Astra 8 (lock unbuilt U2 / U3 tiers):** not taken. Locking them would also lock their general damage steps, and those are what keep hits-per-kill on track against the HP tiers (doc 05 §6.1). Neon's version (sell them with general-only text) keeps the balance and stays honest.
- **Neon 1 ("local window + room-portal graph" as the fallback):** only the part allowed by doc 00 §3 was kept (2 × 2 coarse grid outside a per-tile window); a portal graph would be a new pathfinding design.
- **Neon 4 (build all 8 chest weapons in one slice):** split over two slices (16, 17) to respect the size rule.
