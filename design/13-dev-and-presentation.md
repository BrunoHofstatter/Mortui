# Mortui — 13 · Dev & Presentation

> Covers: **test mode**: how it starts, the console, the command registry, scenarios, overlays, inspectors and panels, the event log, time control, reproducibility, hot reload, performance tools, automation, and a catalog of commands / overlays / scenarios per system.
> **Presentation mode** is planned **after the game is playable** (§15). This doc only keeps the hooks it needs.
> Dev values (log sizes, timescale limits…) live in `balance.py` → `DEV` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Goals & rules

Test mode has three jobs:
1. **Set up any situation fast** (round 15 with a Ray Gun U2 in the Library, 5 Hounds, the Round 10 boss at 50%).
2. **Show what's hidden** (timers, random choices, spawn decisions, hitboxes, coins per hit).
3. **Repeat it exactly** (same seed + same scenario = same state).

### Rules
- **Same functions.** Every command calls the game's own plain functions (`give_weapon`, `set_round`, `spawn`, `power_on`, `teleport`, `00-general-design.md` §3). Test mode never has its own copy of a rule.
- **Setting up is not testing.** `weapon raygun u2` only **prepares** a scene. To test the Upgrade Machine, you set up coins and power, then **really buy** at the machine. Commands skip the boring part; the feature itself is always tested through its real path.
- **Test mode never changes the game.** Overlays, panels and the inspector only **read**. They never use a random draw, never mark a clue or map icon as seen, never move anything.
- **Hidden in the final build.** Without the launch flag (§2) there is no console, no dev keys and no overlay. **Exception:** Presentation mode turns the dev layer on while it runs, and off again when it ends.
- **Every new feature ships with** (checklist for every slice, doc 14):
  1. its **commands** to set it up (§13),
  2. its **state** in the inspector or a panel,
  3. an **overlay** if it has geometry (ranges, areas, paths),
  4. its **log events**,
  5. a **scenario** if it has edge cases,
  6. a **load check** if it has data in `balance.py` or the map.

---

## 2. Starting test mode

### Launch flags
| Flag | Does |
|---|---|
| `--test` | Turns test mode on. Skips the main menu and starts an empty sandbox (§5.3) unless `--scenario` is given |
| `--scenario <id>` | Loads that scenario (§5) |
| `--seed <n>` | Overrides the scenario's seed |
| `--difficulty easy\|hard` | Overrides the scenario's difficulty |
| `--run <seconds>` `--shots <t1,t2…>` `--quit` `--hidden` `--smoke` | Automation (§11) |

- Only the flag turns it on (no secret key in the final build), so it can't be triggered by accident *(default)*.
- `python main.py --test --scenario r1_basic` is the normal edit → run → check loop.

### What's different in test mode
- A small **"TEST · seed 1042 · r1_basic"** watermark at the very top-center (gray, UI font), so screenshots are never confused with real play. Hidden by F10 (§6).
- **Separate save:** test mode never reads or writes `save.json` (`12-hud-menus-visuals.md` D5). It uses an in-memory save that starts from defaults each launch, so tests never burn the `POWER_HINT_MATCHES` counter, the hints already seen or a best round. Commands: `save show`, `save set <key> <value>`, `save reset`.
- **First-time hints** (C6) are **off** by default (`hints on` to test them).
- **Startup checks** run and print to the console: `check_map` (`mortui/mapdata.py`), the `balance.py` load checks (`04-rounds-and-difficulty.md` §8, `10-machines.md` §6), clue ids (`07-power-clues.md`), every perk station's perk exists, every scenario is valid (§5). Errors are shown, the game still starts.

---

## 3. Console

- **Opens with `~`** (the key under Esc, read by scancode) **or F1** (for keyboards where `~` is a dead key).
- A half-transparent panel over the **top half** of the screen. Shows the last lines of output and the input line.
- **The game freezes while it's open** *(default)*: you can't play while typing anyway. `console_freeze off` keeps the game running.
- **It takes all input.** WASD, E, 1/2/3, clicks… never reach the game while it's open. The key or click that closes it never fires a gun (`00-general-design.md` §3).
- **Help:** `help` lists commands, `help <command>` shows its arguments and an example. **Tab** completes commands, creature / weapon / perk keys, room names, scenario ids. **↑ / ↓** browse the history (kept between launches in `dev/console_history.txt`).
- **No free Python.** The console only runs registered commands (§4). That keeps every action on the same path the game, the scenarios and presentation use.

### Grammar
```
verb [subcommand] [arguments] [key=value]      several commands:  cmd1 ; cmd2
```
- **Names:** creature, weapon and perk keys from `balance.py` (`zombie`, `raygun`, `fast_hands`). **Rooms:** any unique start of the name, any case (`lib`, `"master bedroom"`). **Map objects:** `#` + map object id (`#49` = the Library top perk station).
- **Set vs add:** `coins 5000` sets the balance, `coins +500` adds.
- **Checked first, then run:** a command with a bad argument does nothing and names the bad argument (`spawn hond 3` → *"Unknown creature 'hond'. Did you mean 'hound'?"*).
- Every command prints what it did (*"Gave Ray Gun U2 in slot 2"*).

---

## 4. Command registry

- Each system **registers its own commands** next to its code: name, arguments with types (for checking and Tab completion), a help line, and the function to call.
- The **same registry** is used by the console, scenarios (§5), dev keys, automation (§11) and later presentation scripts (§15). So a command written once works everywhere.

### Dev keys
| Key | Action |
|---|---|
| `~` / F1 | Console |
| F2 | Performance overlay (§10) |
| F3 | Hitboxes overlay |
| F4 | Panels on / off (§6.3) |
| F5 | Reload `balance.py` (§9) |
| F6 | Timescale: 1× → 0.25× → 0.1× → 1× |
| F7 | Freeze / unfreeze the game |
| F8 | Step one tick (while frozen) |
| F9 | Reset the scenario (§5) |
| F10 | **Hide all diagnostics** (overlays, panels, watermark): see exactly what the player sees |
| F12 | Screenshot (§11) |
| Middle click | Inspect what's under the cursor (§6.2) |
| Shift + middle click | Teleport there |

The game uses none of these keys. Each key is bound to a **command line**, kept in `dev/scenarios.py` → `DEV_KEYS`, so they're easy to change.

---

## 5. Scenarios

### 5.1 Format
Scenarios live in **`dev/scenarios.py`**: plain Python data (comments allowed, hot-reloadable, like `balance.py`). A scenario is a **short header + an ordered list of console commands**. No second format to keep in sync with the console.

```python
SCENARIOS = {
    "r1_basic": {
        "name": "Round 1 basics",
        "about": "Easy round 1 in the Music Room. First acceptance test (§5.4).",
        "difficulty": "easy",
        "seed": 1001,
        "setup": [
            "round 1",
        ],
    },
    "hounds5": {
        "name": "5 Latching Hounds",
        "about": "Latch cap, circling, closest pounce, center-origin shots.",
        "difficulty": "easy",
        "seed": 1002,
        "setup": [
            "tp music",
            "god",
            "weapon pistol",
            "spawn hound 5 at=ring:8",
        ],
        "overlays": ["ai", "hitboxes"],
    },
}
```

| Field | Meaning |
|---|---|
| `name`, `about` | Shown in `scenario list` |
| `difficulty`, `seed` | Used to build the match (needed before any command runs) |
| `setup` | Commands, run in order |
| `overlays` | Overlays turned on after loading *(optional)* |

- Use **map object ids** (`tp #49`) and **room names**, not raw tile coordinates, so scenarios survive map edits.
- **Rounds don't run on their own** in a scenario. Nothing spawns until a `round <n>` command starts a round through the real round start (§13.3). A scenario without `round` is a quiet sandbox.

### 5.2 Loading & reset
1. **A fresh match is built** from `difficulty` + `seed`, with the same `start_match()` the Play button uses (Part D, `12-hud-menus-visuals.md` D2). Nothing from the previous load survives: creatures, shots, pickups, decals, webs, Bob walls, chest rolls, Rota spins, boss locks, menus, timers, random streams, forced results.
2. **Every `setup` command is checked**, then they all run in order. If one is invalid, nothing runs and the error is shown.
3. `overlays` are turned on.

- **F9 / `scenario reset`** loads the same scenario again from scratch. Same seed + same setup = the same state every time.
- `scenario list`, `scenario load <id>`, `reload scenarios` (after editing the file).
- **LATER / NICE:** `scenario dump` prints the current loadout (weapons, upgrades, perks, armor, coins, doors, position) as `setup` lines, to paste into the file.

### 5.3 Sandbox
`--test` without a scenario loads **`sandbox`**: Easy, player in the Music Room, no rounds, power off, 200 coins. The default scenario for trying things by hand.

### 5.4 First acceptance test
The first playable slice (doc 14) is **done** when `r1_basic` works like this, and does the same after F9:
- A Zombie from wave 1 spawns in a closet, picks the plank closest to the player, breaks **4 planks** and steps out.
- **4 Pistol hits** kill it, and the coin ledger shows exactly **12.5 + 12.5 + 12.5 + 12.5 = 50** coins.
- The round panel shows it as planned → queued → in closet → alive → dead.

This one test touches the round director, the map, the flow field, the AI, combat, coins, the renderer and both clocks.

---

## 6. Seeing hidden things

### 6.1 Overlays
Drawn in the world by the **renderer only** (logic never draws, `00-general-design.md` §3). Each one can be on or off by itself: `overlay <name> [on|off]`, `overlay list`, `overlay clear`. **F10 hides them all.**

| Overlay | Shows | From |
|---|---|---|
| `hitboxes` (F3) | Real collision circles of the player, creatures, bosses, projectiles; interact radius | Day 1 |
| `tiles` | `#` / `O` / `+` tiles marked, prop tags and untagged obstacle groups | Day 1 |
| `objects` | Map objects with their `#id`, footprint, barricade plank row / closet / front tiles | Day 1 |
| `flow` | Ground flow field: arrows, walking distance, Bob wall cost. `flow fly`: the Bats' field | Day 1 (fly with Bats) |
| `spawns` | Per barricade: walking distance, status (core / extra / fallback / too far / unreachable / filtered by `allowed_rooms`), chosen this wave, queue, closet slots, planks per tile | Day 1 |
| `ai` | Per creature: state tag, target, wind-up timer, **attack range + `MELEE_HIT_LENIENCY` ring** during wind-ups, line of sight for ranged, Max Ammo carrier, shield | Day 1 (grows per creature) |
| `shots` | Each shot's trace kept ~2 s (`DEV_SHOT_TRACE_TIME`): rays, pellets with hit order, swept paths, melee arcs, explosion radius + line-of-sight lines, Pulse points, Sniper crit zone | With each weapon |
| `rooms` | Room(s) under the player, visible rooms, fade values, which map icons are seen | With room visibility |
| `clue` | Clue spot(s), reveal radius (7 tiles) and the line-of-sight test | With the clue |
| `bob` | Where B would build right now: wall tiles, gaps, blocked tiles | With Bob |
| `boss` | HP lock line, invulnerability, brood spawn ring, attack shapes before they fire, the pull's path | With each boss |

`reveal` (§13.2) is not an overlay: it turns the room darkness off, so it changes what's drawn on purpose.

### 6.2 Inspector
- **Middle click** a creature, the player, a pickup, a shot or a map object, or `inspect <player|#id|nearest <type>>`.
- A small panel follows the target and lists its state: every game object has a `debug_info()` that returns its fields (the system decides which). Examples → §13.
- Pinned until you inspect something else or press middle click on empty floor.

### 6.3 Panels
Text blocks on the **left side** of the screen (F4 shows / hides them all). `panel <name> [on|off]`.

| Panel | Shows |
|---|---|
| `round` | Round / wave, tier multipliers (HP, damage), next-wave timer and why the next wave will start (timer / early start), creatures **planned / queued per barricade / held back by the cap / in closets / alive / dead**, `alive / MAX_ALIVE`, cap-free creatures, **what's keeping the round from ending**, break timer |
| `player` | Exact HP (decimals) and displayed hearts, regen timer and next pulse, invulnerability, knockback, statuses (poison, drain, slows with source, the strongest wins), **walk / sprint speed with every bonus and the caps**, defense and armor pierce of the last hit, interact target |
| `weapons` | Every owned weapon, held or not: slot, upgrades, magazine / reserve, reload timer, fire timer, swap timer, click buffer, burst index, plus heat / lock, battery, charges out, boomerang state, stab cooldown |
| `match` | Seed, difficulty, power room, clue id + spot(s) + state, task offer and attempts, active chest + uses + last rolled weapon, Golden Bullets bag (kill n / 10, lucky slot), Dragon's Wrath used, forced results waiting |
| `boss` | Phase, HP lock, invulnerability, mode (queen: ranged / melee + brood count), attack cooldowns, last 2 attacks, split / crawl / fuse timers, projected fused HP |
| `clock` | Real frame time, capped `dt`, game time, task clock, timescale, **who is pausing** (menu, chest, power task, console, freeze) |
| `dummy` | Firing-lane numbers (§13.5) |

### 6.4 Event log
- Every system writes **events**: `hit`, `hurt`, `kill`, `coins`, `buy`, `spawn`, `round`, `rng`, `cmd`, `error`.
- **On screen:** the last ~8 lines (`DEV_LOG_TAIL`) on the left side, under the panels *(default)*, `log on|off`, `log filter <kinds>`.
- **File:** every event goes to `dev/logs/<date>_<time>_<scenario>.log`.
- A hit line holds the whole calculation: *"pistol → zombie#17: 25 dmg, hp 100→75, coins +12.5 (×1.0)"*. A hit on the player: *"zombie#17 → player: raw 4.0 ×1.15 tier, pierce 0, defense 8 (24%), final 3.50, hp 20→16.5"*.
- **Coin ledger:** every change with its reason and the exact decimal balance. Dev grants are marked `dev` so they never get mixed up with income.
- **Round summary** when a round ends: kills, coins by source (kills / repairs / Golden Bullets / gambling) next to the expected kill coins of `11-economy.md` §2, damage taken, time.

---

## 7. Time control

- `freeze` (F7): the **game clock stops** (`00-general-design.md` §3). The renderer, overlays, panels, console and camera keep working.
- `step [n]` (F8): while frozen, advances **n ticks** of `DEV_STEP_TIME` (1/60 s).
- `timescale <x>` (F6 cycles 1 / 0.25 / 0.1): multiplies `dt`, from `DEV_TIMESCALE_MIN` 0.05 to `DEV_TIMESCALE_MAX` 4. **Above 1×** the frame is split into several steps, each under the `dt` cap (0.05 s), so fast-forward never pushes things through walls.
- `timescale <x> tasks`: the power task clock too (normally untouched, so task timing tests stay real).
- `spike <seconds>`: fakes one long frame (like dragging the window on Windows) to check the `dt` cap and that paused time is dropped.

---

## 8. Reproducibility

### 8.1 Random streams
The game never uses the global `random` module. Each system has its **own stream**, all made from the **match seed**:

| Stream | Used for |
|---|---|
| `setup` | Power room, clue branch + spot + clue text, first active chest |
| `spawn` | Extra barricades, shuffle and dealing, shield owners, Max Ammo carrier, brood spots, blob spot |
| `chest` | Rolls and moves |
| `tasks` | Task offers, every task instance |
| `perks` | Golden Bullets bags |
| `gamble` | Rota Fortunae spins |
| `ai` | Small AI choices (Zigzag phase, who circles where) |
| `cosmetic` | Particles, decals, idle animations, menu background. **Never** used by gameplay |

- Each stream's seed = a **stable hash** of `(match seed, stream name)`, e.g. `zlib.crc32`. **Not Python's `hash()`**: it changes every launch for strings.
- **Stable order:** sort candidates by a stable id before drawing from them. Never draw from a `set` or depend on its order (string sets change order between launches too).
- So an extra particle, an extra shot or an inspector never shifts the next chest roll.

### 8.2 Forcing results
- Commands like `chest next shotgun`, `gamble next red`, `golden next`, `power offer`, `clue <id>` **force the next result** of a stream.
- Only **legal** results: `chest next pistol` fails (*"Pistol isn't in the pool"*), `chest next` of a weapon you own fails. So forcing never hides a broken pool.
- Every forced result is logged (`rng` event) and shown in the `match` panel until used.
- `rng log on`: logs every draw (stream, what for, candidates, result).

### 8.3 What a seed can and can't repeat
- Same seed + same scenario + same player actions = the same random choices.
- **Player input is not recorded** (cut, §14): to repeat an encounter exactly, make a scenario for it.
- **Bug record:** on a crash, or with the `bug` command, the game writes `dev/logs/bug_<time>.txt` with the seed, scenario, difficulty, file hashes of `balance.py` and the map, every command run since loading, and the last 200 log lines (`DEV_BUG_LOG_LINES`).

---

## 9. Hot reload

### `reload balance` (F5)
1. The new `balance.py` is loaded **on the side** and its load checks run (round rules, fair odds…).
2. **Error** (syntax or a failed check): the **old values stay**, the console shows the error and the line. Nothing breaks.
3. **OK:** the new values replace the old ones, then **refresh hooks** run on objects that copied a value at creation (`00-general-design.md` §3).
4. The console prints a short summary of what changed and what needs a reset.

| What | After a reload |
|---|---|
| Prices, speeds, timers, damage, ranges, visual values | Used at once |
| Max HP (player, creatures) | Updated, **keeping the HP fraction** *(default)* |
| Hitboxes, weapon stats, magazine size | Updated; ammo clamped to the new magazine |
| Rounds | Used from the **next wave plan**. A wave already dealt stays (reset the scenario to test new spawn rules) |
| Active power task, chest roll in progress, Rota spin | Keep their values until they end |
| Room tints, prop drawing (baked into map chunks) | Need `reload map` |

### Other reloads
- `reload assets`: art and fonts. Clears the rotation and text caches.
- `reload map`: map files again, re-bakes chunks, masks and flow fields. Then resets the scenario (objects may have moved).
- `reload scenarios`: `dev/scenarios.py` and `DEV_KEYS`.

---

## 10. Performance

- **F2 performance overlay** (right side, under the minimap and clue panel *(default)*):
  - FPS and a **frame-time graph** of the last 5 s with a 16.7 ms line; average and worst frame.
  - Time per part: update / render, then **flow field build** (+ tiles visited, builds per second), collisions (spatial-hash candidates), AI, map chunks drawn, entities, lighting, particles, HUD.
  - Counts: creatures alive / drawn, projectiles, particles, decals, cached rotations, cached texts.
- The player's **FPS counter** setting (D4) is a different, simple number. The overlay is test mode only.
- `profile <seconds>`: runs `cProfile` that long and saves the top 30 functions to `dev/logs/profile_<time>.txt`.
- **Always measure with F10 on** (diagnostics hidden), since overlays cost time too.
- Stress scenarios → §14 (`r1_basic`, `cap26`, `bats_deadend_r13h` at cap 45, `stress150`).

---

## 11. Automation

So Claude (and you) can run the game and check results **without playing by hand**.

| Flag | Does |
|---|---|
| `--run <s>` | Runs the scenario for that many seconds of game time |
| `--shots <t1,t2,…>` | Saves a screenshot at each game time (PNG of the 1280×720 surface) to `dev/screens/` |
| `--quit` | Quits after `--run`. Exit code **0** if no error, **1** if an exception or a failed check happened |
| `--hidden` | No window (SDL dummy driver). Screenshots still work, since the game draws to its own surface |
| `--smoke` | Loads **every** scenario, runs each for 3 s at 4× timescale, prints a pass / fail list |

- Example: `python main.py --test --scenario lineup --run 2 --shots 2 --quit --hidden` → `dev/screens/lineup_2.0.png`.
- **F12** saves a screenshot by hand.
- The log file (§6.4) is written in all cases, so results can be read after the run.

---

## 12. Checks outside the game

Some things are tested better without running pygame. They live in **`dev/validate.py`** (`python -m dev.validate`):
- the map check and the `balance.py` load checks,
- **round report:** every round expanded into waves (per type, per difficulty), shield owners possible, Max Ammo carriers possible, kill coins per round compared with `11-economy.md` §2,
- clue ids and display rules,
- **task generators:** 1,000 instances of every task, Easy and Hard: always finishes, answers whole numbers within limits, Relay Logic circuits valid, Code Lock hints correct.

Unit tests of pure logic (armor formula, coin rule, wave split, dealing, Code Lock hints…) use **pytest** → `14-implementation-plan.md`.

---

## 13. Catalog per system

Each system's commands, what you can inspect, and its scenarios. **Day 1** = from the first playable slice; the rest comes **with its feature**. New commands are added here as the game grows.

### 13.1 Player (day 1)
| Command | Does |
|---|---|
| `god` | You take no damage (hits are still logged) |
| `buddha` | HP can't go below 1 (for low-HP effects and regen) |
| `hp <n>` / `heal` | Set HP / fill it |
| `damage <n> [pierce=x]` | A fake hit through the real damage path (armor, invulnerability, regen reset) |
| `armor <none\|weak\|strong>` / `armor <piece> <tier>` | Set armor |
| `noclip` | Walk through walls and obstacles |
| `notarget` | Creatures ignore you |
| `tp <room\|#id\|x y>` / Shift + middle click | Teleport (to the nearest free floor tile) |
| `coins <n>` / `coins +<n>` | Set / add coins (logged as `dev`) |
| `walk <dx> <dy> [sprint]` / `walk stop` | Test tool: hold a move direction (automation drives the player without keys) |
| `aim <x> <y>` / `aim mouse` | Test tool: face a tile point instead of the mouse |
| `room` | The room(s) under the player |
| `restart` | Restart the match (test mode: the scenario again, like F9); the death screen's Restart calls the same |

Inspect: the `player` panel (§6.3), plus the **mouse position** in window / internal surface / world coordinates (black-bar bugs).

### 13.2 Map & visibility (day 1)
| Command | Does |
|---|---|
| `door <#id\|"a-b"\|all> [open\|close]` | Open or close doors (closing is test only) |
| `gate <music\|library\|all> [open\|close]` | Ballroom gates |
| `reveal [on\|off]` | No room darkness |
| `seen <all\|none>` | All map icons seen / none |
| `room` | Prints the room(s) under the player (`MapData.rooms_at()`) |
| `cam free` / `cam zoom <x>` / `cam follow` | Free camera, zoom out (stragglers, a whole flow field) |

Overlays: `tiles`, `objects`, `flow`, `rooms`.

### 13.3 Rounds & spawning (day 1)
| Command | Does |
|---|---|
| `round <n>` | Starts round n through the **real round start** (tier, wave plan, shields, carrier, grace or break timer) |
| `rounds pause\|resume` | Stops / restarts the round director |
| `nextwave` | Starts the next wave now |
| `skipbreak` | Ends the break between rounds |
| `endround` | Kills everything, clears the queues, ends the round normally |
| `killall [closets]` | Kills creatures outside (and in closets) |
| `maxalive <n>` | Overrides the alive cap |
| `plan [n]` | Prints round n's expanded wave plan without playing it |
| `planks <#id\|room\|all> <n\|break\|full>` | Set barricade planks |

Inspect: `round` panel, `spawns` overlay; a barricade shows its planks per tile, closet slots, occupants, repair lock, repair progress.

### 13.4 Creatures (day 1, grows per creature)
| Command | Does |
|---|---|
| `spawn <type> [n] [shield] [maxammo] [at=cursor\|closet:#id\|front:#id\|ring:<r>]` | Spawn creatures (default: at the cursor) |
| `ai off\|on` | Creatures stand still |
| `kill <id\|type>` | Kill some |
| `anim <state> [all]` | Force an animation state on the inspected / all creatures (art checks) |

Inspect a creature: type, HP / max, tier, state + time in it, target, wind-up / cooldown, edge-to-edge distance to the player, statuses, shield, carrier, knockback resistance, where it came from (barricade, wave). Overlay: `ai`.

### 13.5 Weapons (day 1 for the Pistol and Knife)
| Command | Does |
|---|---|
| `weapon <key> [u0-u3] [slot=n]` | Give a gun |
| `melee <knife\|hammer\|saber> [u0-u3]` | Set the melee weapon |
| `ammo <full\|empty\|n>` / `infammo` | Ammo |
| `heat <shots\|overheat>` / `battery <n>` | Laser heat / Saber battery |
| `dummy [hp=<n>\|inf] [as=<type>] [tier=<n>]` | A target that doesn't move or attack |

- **Firing lane:** dummies count damage. The `dummy` panel shows DPS over 3 s and 10 s, hits to kill, time to kill, ammo used and coins paid. Checks `05-weapons.md` §5.2, swap spam, Quick Fire's +20%, and that an upgraded gun keeps its hits per kill at each tier.
- Inspect: `weapons` panel, `shots` overlay.

### 13.6 Economy
- Coin ledger and round summary (§6.4). Shopping scenarios `r6_package` and `r18_build` (§14) check the milestones of `11-economy.md` §3 with real purchases.

### 13.7 Lucky chest
| Command | Does |
|---|---|
| `chest active <room>` | Move the active chest |
| `chest uses <n>` | Set its use count |
| `chest next <weapon>` | Force the next roll (legal results only) |
| `chest last <weapon>` | Set the hidden "last rolled" weapon |
| `chest expire` | The waiting weapon expires now |

Inspect the chest: pool after exclusions (and why each one is out), last rolled, uses, state timers, possible next rooms.

### 13.8 Power & clue
| Command | Does |
|---|---|
| `power on\|off` | Power on through the real power-on. **Off is test only** (lights and machines off; perks you own stay) |
| `power flicker` | Replay the power-on light wave |
| `power room <library\|taxidermy\|master>` | Move the switch (best in a scenario, before anything else) |
| `power offer <t1> <t2> <t3>` / `power attempts <n>` | Force the task offer / attempts used |
| `clue <id>` / `clue spot <#id>` | Force the clue text / spot |
| `clue give` | Pick the clue up |
| `clue browse` | Shows every clue (all 93) in the real panel and next to the Tab map, ← / → to flip |
| `hint reset` | Reset the power-hint counter in the test save |

Inspect: `match` panel, `clue` overlay.

### 13.9 Power tasks
| Command | Does |
|---|---|
| `task <name> [easy\|hard] [seed=n]` | Opens a task directly as **practice**: no cost, success doesn't turn the power on |
| `task answer on\|off` | Shows the solution while playing (integral answer, code, box counts, a working switch setting) |
| `task win\|fail` | Ends the current attempt |
| `typing browse` | Shows every typing sentence |

### 13.10 Perks & machines
| Command | Does |
|---|---|
| `perk <key>` / `perk remove <key\|all>` | Add / remove perks (removing works on +1 Perk Slot too, test only) |
| `cooldowns reset` | Shield recharge, Bob, stab, Wrath "used this round" |
| `golden next` | The next kill is lucky |
| `gamble next <red\|black>` | Force the next Rota result |

Inspect: perk slots, shield recharge, Bob cooldown, Golden Bullets bag (`match` panel). Overlay: `bob`.

### 13.11 Bosses
| Command | Does |
|---|---|
| `boss phase <n>` | Queen: jump to phase n through its real start (summon, brood, Max Ammo at 3) |
| `boss hp <percent>` | Set boss HP (respecting the HP lock) |
| `boss attack <web\|bite\|line\|explosion\|pull>` | Force the next attack |
| `boss split` / `boss fuse` | Blob: split now / fuse now |
| `boss spot <#id>` | Blob: spawn on that boss spot |

Inspect: `boss` panel and overlay.

### 13.12 Visuals & text
| Command | Does |
|---|---|
| `art <auto\|png\|svg\|circle>` | Force one step of the art fallback chain |
| `assets missing` | Lists looks drawn with a fallback and sounds that were asked for but don't exist |
| `labels on\|off` | Names above creatures |
| `tour` | Teleports through all 11 rooms (→ next room) |
| `window <w> <h>` | Resize the window (black-bar tests) |
| `fx shake\|particles on\|off` | Game-feel effects on / off |
| `text browse <clues\|typing\|upgrades\|perks\|prompts>` | Shows long texts in their real panels and fonts |

### 13.13 Game flow (Part D)
| Command | Does |
|---|---|
| `screen <death\|victory\|stats\|menu>` | Shows that screen with the current match's stats |
| `save show` / `save set <key> <value>` / `save reset` | The test save (§2) |
| `hints on\|off` | First-time hints |

---

## 14. Scenarios (first draft)

Each is added when its feature exists. **Day 1** marked ★.

| Id | Setup | Checks |
|---|---|---|
| `sandbox` ★ | Music Room, no rounds, power off, 200 coins | Default for trying things |
| `r1_basic` ★ | Easy round 1 | The first acceptance test (§5.4) |
| `cap26` ★ | A round with 26 alive | Frame time at the normal cap |
| `lane` | Dummies at 1.2 / 1.8 / 2.7 / 5 / 8 tiles, a line of 5, a crowd | Weapon numbers, Shotgun pass-through, pierce, Sniper crit |
| `closet_lab` | A 4-wide barricade with a Max Ammo Carrier, a Tank and a Bomb Skeleton inside | Guns can't hit inside, melee can; Baby's 1-tile exit; Max Ammo lands room-side; repair locked while occupied; 2 side by side |
| `hounds5` | 5 Hounds, Pistol, Knife (+ Energy Shield variant) | Latch cap 3, slows, circling, closest pounces, center-origin shots, shield bounce |
| `bombers` | Bomb + Volatile Skeletons, Knife / Hammer / Saber | Fuse cancel, Volatile death blast, Saber doesn't cancel |
| `shield_matrix` | Shielded Zombie / Tank in front of normal ones; Sniper, Shotgun, Tech Charge, Dragon's Wrath | Shotgun blast absorbed whole, pierce counts the shield, 0 coins, Wrath ignores shields |
| `bats_deadend_r13h` | Hard round 13 in the Kitchen | Bat packs queuing on 2 barricades, cap 45, held creatures re-dealt when you leave |
| `stress150` | 150 creatures (`maxalive 150`), diagnostic only | Frame time, flow field, collisions |
| `r6_package` | Round 6 Easy, the coins of `11-economy.md` §2 | Buy 3 doors + power + 1 roll + 2 weak armor for real |
| `r18_build` | Round 18 Easy, the full build | Late-game feel, HUD full |
| `slot_swap` | Full slots, +1 Weapon Slot, Sacrifice of Arms station, chest with a gun waiting, Tech Charge placed, Boomerang out | "Hold a gun", 3 → 1 slots, placed objects removed, highest slot lost |
| `bob_corridor` | Bob the Builder? in a 9-wide corridor, a doorway and the Alchemy tunnel; Zombies, Bats, a Tank | Placement, gaps, detour vs break, Bats blocked, shots blocked |
| `chest_cycle` | Active chest, 3 uses | Take / dispose / expire, first move rule, no-repeat rule |
| `clue_branch` | Clue on the Dining / Trophy branch | The clue in the other room disappears; reveal and fade |
| `power_flow` | At the switch with 875 coins | Offer kept on close, 3 attempts, new offer differs |
| `r10_gate` | Round 10 start (Library locked / unlocked variants) | Nothing spawns before 3 tiles in, gates close, "Heaven is closed", Library gate rule |
| `r10_phase3` | Queen at the 50% line | HP lock, summon, Max Ammo drop, ranged ↔ melee at 3 brood |
| `r20_tunnel` | Blob near the Alchemy tunnel | 2.5-tile body in the 3-wide dogleg, pull path, parry timing |
| `r20_split` | Blob at 75% | Split, kills lower the fused HP, crawl, fuse, 10 s before split 2, skip split 2, win cleanup |
| `lineup` | Every creature in a row on the red carpet, labels on | Silhouettes, `anim` states, power off / on |
| `crowd` | 20–30 mixed creatures moving, god | Readability on the carpet (`12-hud-menus-visuals.md` §A4) |
| `hud_extremes` | 7 hearts, full armor, 4 perk icons with rings, 3 guns + melee, huge coins, Round XVIII, boss bar, clue panel, announcement + refusal | HUD overlaps, Roman numerals, long values |
| `tour` | Power on, `tour` | Room tints, lighting, Garden moonlight, Alchemy circuits, `O` / `+` shadows |

---

## 15. Presentation mode (later)

Planned **after the game is playable**, when it's clear what to show, and **designed together with the user** first (plan slice 25). No fixed order of parts is assumed. Draft ideas stay in `00-general-design.md` §17.
What test mode already gives it, so nothing has to be rebuilt:
- A presentation part = **a scenario id + a caption + an optional script**. Scripts are lists of the same commands (§4), plus a few presentation-only ones (camera pan, wait).
- Scenarios load **from scratch** (§5.2), so → / ← / Backspace between parts are clean.
- **God mode and a fixed seed** come from the scenario.
- The renderer already supports a **camera override** (`cam`, §13.2) and switching the **art fallback** (`art`, §13.12) for the "behind the scenes" part.
- F10's "hide all diagnostics" is the base of the presentation view.

---

## 16. Folder

```
dev/
  scenarios.py        scenarios + DEV_KEYS (§5)
  validate.py         checks outside the game (§12)
  logs/               event logs, bug records, profiles (git-ignored)
  screens/            screenshots (git-ignored)
  console_history.txt (git-ignored)
```

---

## 17. Dev values

All in `balance.py` → `DEV` section.

| Name | Start value | Meaning |
|---|---|---|
| `DEV_STEP_TIME` | 1/60 s | One step while frozen (F8) |
| `DEV_TIMESCALE_MIN` / `_MAX` | 0.05 / 4.0 | Timescale limits |
| `DEV_TIMESCALE_PRESETS` | 1, 0.25, 0.1 | F6 cycle |
| `DEV_LOG_TAIL` | 8 lines | Event log lines on screen |
| `DEV_BUG_LOG_LINES` | 200 | Log lines in a bug record |
| `DEV_SHOT_TRACE_TIME` | 2.0 s | How long the `shots` overlay keeps a trace |
| `DEV_PERF_GRAPH_TIME` | 5 s | Length of the frame-time graph |
| `DEV_SMOKE_TIME` | 3 s | Game time per scenario in `--smoke` |

---

## 18. Left out on purpose

| Not doing | Why |
|---|---|
| Recording and replaying input, rewind, save states | Needs a fixed time step everywhere; seed + scenario cover bug repeats |
| A sliders screen for `balance.py` | Editing the file + F5 is faster and keeps comments |
| In-game map editing | `map_editor.py` exists; `reload map` is enough |
| Free Python or a scripting language in the console | Would skip the shared functions and break the presentation reuse |
| A bot that plays whole matches, a new economy simulator | Too big for the gain; the round report (§12), the ledger and the shopping scenarios cover it |
| Pure logic tests inside pygame | pytest (doc 14) |
| One scenario for every combination | Parameters (`spawn … at=`, `dummy …`) cover the rest |

---

## 19. Open questions

- None. Presentation mode → after the game is playable (§15).
