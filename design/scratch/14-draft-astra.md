# Mortui · implementation plan draft

## Architecture and folders

| Location | Responsibility |
|---|---|
| `main.py`, `mortui/game.py`, `mortui/scenes/` | pygame-ce loop at 60 FPS. Scenes route input through menu, match, task, pause and results. Cap delta time, discard paused time and consume closing clicks. One gameplay clock stops on pause. Tasks have their own clock, also frozen by Esc. |
| `maps/`, `mortui/mapdata.py`, `map_editor.py` | Load `maps/mansion_final.txt` and its JSON through `MapData.load`. The 374 × 218 mansion passes `check_map`. Reuse `barricade_parts()` for spawns and `rooms_at()` for thresholds. Open doors and broken planks belong to match state. |
| `mortui/world.py`, `mortui/systems/` | One match owns entities, clocks and separate seeded random streams. Player input, test commands and presentation scripts call the same functions for spawning, damage and purchases. Events feed stats, the coin ledger and `audio.play("pistol_shot")`. Missing sounds are silent. |
| `mortui/render/`, `mortui/ui/`, `assets/` | Logic never draws. Entities expose position, `look`, `state`, `state_time` and `facing`. Renderer tries PNG → recognizable SVG via `pygame.image.load_sized_svg` → labeled shape. Animate parts and draw effects with pygame. Scale 1280 × 720 to the window and undo letterboxing before aiming. |
| `balance.py`, `dev/`, `tests/` | Every tuning number lives in balance, including `VISUALS`. Read `balance.X`. F5 validates before swapping and refreshes copied values. `dev/scenarios.py` holds commands and key bindings. `dev/validate.py` checks content. pytest checks logic without a window. |

## Playable slices

Open one thread with “Read `design/14-implementation-plan.md` and do slice N.” The AI builds the slice on main with its SVGs, effects, audio hooks and test commands. The player tries the check and decides. Fix issues in the same thread, make small commits on main and update its status cell. Keep completed encounters replayable as the campaign grows.

**C** = class demo. **G** = additional work required for full submission. **N** = nice to have after freeze. For a named scenario, run `py main.py --test --scenario NAME`. F1 opens the console. F9 creates a fresh match with the same seed. Use commands to prepare a situation, then test it with real controls.

| Slice | What it adds | How to check it | Done / notes / known bugs |
|---|---|---|---|
| 1 · C · First round | Write `CLAUDE.md` with these coding, performance and test rules. First commit a walkable `--test` sandbox, registered commands, in-memory test save, F2/F3, F5 and F9. In week one install pytest and PyInstaller with `py -m pip`. Package the real map, one SVG and a font. Then connect one real round with closets, ground flow, Zombie, Pistol, knife and retry. | Launch the exe from another folder. In `r1_basic`, watch planned → queued → closet → alive → dead. One Zombie breaks four planks. Four pistol hits pay 12.5 each, totaling 50. Repeat after F9. | Open / — / — |
| 2 · C · Combat feel | Sprint, sliding, crowd separation, knockback, regen, background reloads, repair, hit feedback, freeze and frame step. | Try repairing an occupied closet, then an empty one. Each restored plank pays 15. Switch to knife while reloading. | Open / — / — |
| 3 · C · Explore | Doors, armor, room masks, minimap and live Tab map. Extend the existing editor with prop tags for connected furniture tiles. | Buy a door, stand in its threshold and hold Tab. Check both rooms and buy armor before power. | Open / — / — |
| 4 · C · Waves | Bring all 20 entries from `04-rounds-list.py` into balance. Add both difficulty plans, spawn queues, caps, shields, Max Ammo and breaks. Activate rounds as their creatures arrive. | Play rounds 1–2. Compare `plan 1` on Easy and Hard. Watch the last queued creature hold the round open. | Open / — / — |
| 5 · C · Early enemies | Three spiders, Tank, Skeleton and Bomb Skeleton. | Play round 7. Interrupt a fuse with the knife and dodge a Skeleton shot. | Open / — / — |
| 6 · C · Late enemies | Bat packs and flying field, Poison and Carrier Zombies, Babies, Splasher, Volatile Bomber and Hound. | In `bats_deadend_r13h`, watch packs queue. In `hounds5`, only three latch. | Open / — / — |
| 7 · C · Aim and melee | Hitscan guns, three melee weapons, their U1–U3 effects and dummy lane. | In `lane`, compare Shotgun pellets, Sniper pierce and Laser heat. Repeat with upgrades. | Open / — / — |
| 8 · C · Moving weapons | Pulse, Slime, Tech Charge and Boomerang, including upgrades and replacement cleanup. | Bounce Slime, recall through a wall and detonate a charge near yourself in `lane`. | Open / — / — |
| 9 · C · Chest | Four roll options, exclusions, replacement, disposal, timeout and moves. | In `chest_cycle`, pay, take a weapon, then dispose of the next. Verify the roll continues in live play. | Open / — / — |
| 10 · C · Power | All 93 clues, lighting, paid offer and retries. Start with Quick Math, Aim Test, Timing Bar and Integral on Easy and Hard. | Run `clue_branch` and `power_flow`. Reopen the same unpaid offer, fail three attempts, then win a paid task and see the lights change. | Open / — / — |
| 11 · C · Stations | Shared live side panels, passive perks, replacement and Kitchen upgrades. | Buy Quick Fire and a weapon upgrade. Check coins and ammo. Walk away with the panel open. | Open / — / — |
| 12 · C · Specialis and Rota | Ammo refill, Dragon’s Wrath, both wheels and live spin display. | Force the next color, place a real bet and walk away. Check the payout. Try buying Wrath twice in one round. | Open / — / — |
| 13 · C · Ballroom | Queen entrance, gates, four HP phases, brood, attacks and aftermath. | Play `r10_gate` and `r10_phase3`. Collect the halfway ammo and check the gate to a still-locked Library. | Open / — / — |
| 14 · C · Class build | Menu launches editable presentation parts with scenario, caption and optional script. Fixed seed and god mode. | Rehearse next, previous and reset with the clicker and Backspace on the class PC. Record and play the backup video. | Open / — / — |
| 15 · G · Task set | Box Count, Color Sequence, Code Lock, Typing, Signal Conflict and Relay Logic. Validate 1,000 instances per task and difficulty. | Play the six in practice and at the switch. Pause a timer with Esc and check the solution after failure. | Open / — / — |
| 16 · G · Perk interactions | Finish all 13 perks, including slot loss, shield, teleport and Bob’s breakable walls. | In `slot_swap`, choose the surviving gun. In `bob_corridor`, watch creatures detour or break boards. | Open / — / — |
| 17 · G · Final boss | Blob spawn, event-driven waves, pull/parry, splits, kill-based fusion and victory. | Parry in `r20_tunnel`. Wound one mini-blob and kill another in `r20_split`. Check fused HP and finish the fight. | Open / — / — |
| 18 · G · Submission | Finish HUD, texts from 12b, settings, controls, results and local save. Check round 6/18 shopping milestones. Freeze and package assets and licenses. | Play Easy and Hard through victory. On another Windows PC without Python, launch the exe, restart, verify settings/best round and rehearse Presentation. | Open / — / — |
| 19 · N · Final art and sound | Compare player, Zombie and piano-room samples in game. Swap approved PNGs, sounds and music in batches. | Toggle SVG/PNG in `lineup` and `crowd`. Check silhouettes and listen for wind-ups. | Open / — / — |

## Performance and regression checks

Bake map chunks and per-room visibility masks. Draw visible chunks, batch converted sprites with `fblits`, cache rotations and text, and blend a low-resolution lightmap with `BLEND_MULT`. A spatial hash narrows collision checks. All ground creatures share a field over reachable tiles, rebuilt when the player changes tile or passability changes. Profile `cap26` and the 45-creature bat round against 16.7 ms with diagnostics hidden. Use `stress150` to find bottlenecks and try NumPy only if field builds dominate.

Each feature adds inspectable state, log events, an overlay for geometry and a repeatable scenario for edge cases. Grow headless smoke runs, screenshots and safe map/asset reloads alongside them. Run `py -m pytest` and `py -m dev.validate` each slice. Cover damage/armor, overkill coins, flow through gaps, wave counts and dealing, chest odds and both Rota payouts. Rebuild the exe when introducing a new asset type so loading and packaging failures surface early.

## Design problems found

- The brief calls for a coarse field. Doc 00 §3 starts at one arrow per tile and permits 2 × 2 after profiling. Test one-tile openings and the Alchemy dogleg before adopting a coarser grid.
- Doc 03 §5 calls for BFS, but doc 09 gives Bob’s planks an extra movement cost. Steering needs weighted distances. Spawn selection still needs plain walking distance under doc 04 §3.1.
- Doc 04 §9.1 says the Queen’s surviving brood must be cleared, then says the brood dies with her. Confirm the intended behavior before signing off slice 13.
