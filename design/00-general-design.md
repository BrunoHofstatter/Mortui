# Mortui — General Design

> Overview of the whole game. Each part gets its own detailed document (see [Part documents](#part-documents)).
> Anything marked **TBD** is decided in that part's document. Anything marked *(assumed)* was not explicitly confirmed yet.

---

## 1. Concept

**Mortui** is a 2D top-down wave-survival shooter made in **pygame**, inspired by Call of Duty Zombies.

**Setting:** an old mansion — red carpets, grand rooms, faded luxury.

The player starts in a single room with a pistol and a knife. Each round, creatures spawn inside barricaded closets in the walls, break through the planks and chase the player. The player earns coins by hitting enemies and repairing barricades, and spends them to open new rooms, roll for weapons, buy armor, turn on the power, and — once the power is on — buy perks, upgrade weapons and use the Specialis machine.

- **Win:** survive round 20 (final boss round).
- **Lose:** the player dies. Death = game over (no lives, no revives).

---

## 2. Core rules

Details → [`01-player-core.md`](01-player-core.md).

| Topic | Decision |
|---|---|
| View | Top-down 2D |
| Movement | WASD, snappy, normalized diagonals, slide along walls. Faster than basic zombies, slower than fast creatures. Creatures body-block and push the player, and block each other |
| Sprint | Hold Shift while moving, any direction, ×1.5 speed, unlimited, can't shoot (can melee and reload) |
| Health | 5 hearts × 4 pieces = 20 HP. Regen: after 10 s without damage, +4 HP right away, then every 1.5 s |
| Defense | 5 shields × 4 pieces = 20 points max, from armor. Each point blocks 3% damage (max 60%) |
| Getting hit | 0.2 s invulnerability after a hit (blocks damage and knockback). Knockback = a push away from the attacker that slows down |
| Death | Game over |
| Rounds | 20 rounds total. Boss rounds at **10** and **20** |
| Difficulty | Chosen at the start: **Easy** or **Hard** |
| Pausing | Only the **power task**, the **lucky chest menu** and the Esc pause menu pause the game, and they are **centered**. All other menus and screens (perks, machines, clues, expanded minimap) do **not** pause; station and machine menus are **side panels** where you can move but not shoot (`10-machines.md` §1) |
| Screen | Game draws to a fixed 16:9 internal surface, scaled to the window. Exact resolution → visuals doc. 60 FPS, delta time |

### Controls
| Action | Input |
|---|---|
| Move | W A S D |
| Aim | Mouse |
| Shoot / swing | Left click (hold for automatic guns) |
| Sprint | Hold Shift |
| Reload | R |
| Interact | E (hold to repair, press to buy / open / read) |
| Weapon slots | 1 / 2 / 3 |
| Melee weapon | Q (Q again → back to last gun) |
| Cycle guns | Mouse wheel (guns only, not melee) |
| Expand minimap | Hold Tab |
| Detonate Tech Charge / weapon right-click actions | Right click (only for the weapon you're holding: Tech Charge detonate, and some upgrades) |
| Dispose rolled weapon | F (at the lucky chest, while a rolled weapon waits) |
| Clue panel | C (toggle, after picking up the clue note) |
| Perk keys | T (Heaven's TP), B (Bob the Builder?), only with those perks (`09-perks.md` §4) |
| Pause menu | Esc |

### Difficulty
Hard mode changes:
- Enemy health (higher)
- Number of enemies (more)
- Enemy damage (higher)
- Energy Shield count (higher per round)
- Power task difficulty (harder versions)

Same creatures and introduction rounds on both; Hard just has more of them. Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §5.

Coins per HP are the same on both difficulties. But since Hard mode enemies have more HP and there are more of them, **Hard mode earns more coins** in total (about 1.5×). This is intended: a harder game lets you buy more.

---

## 3. Balance file, dev tools & coding rules

- **No numbers in the game code.** Every tweakable value (HP, regen, speeds, damage, prices, coin values, timers, radii…) lives in one master file: **`balance.py`**, grouped into sections (player, armor, weapons, enemies, rounds, economy, perks, machines, tasks).
- It's a Python file so values can have comments and are imported directly.
- **Hot reload:** a dev key reloads `balance.py` while the game runs.
- **Test mode** and **presentation mode** replace the old "debug mode" idea → [§17](#17-dev-modes-test--presentation).

### Coding rules
- **Hot reload:** always use `import balance` and then `balance.X`. Never `from balance import X`, which won't update on reload. Objects that copy a value at creation (e.g. max HP, hitbox radius) need a way to refresh it after a reload.
- **One game clock:** every gameplay timer (cooldowns, regen, invulnerability, reloads, spawns, pickup despawn) uses an accumulated **game time** that stops while paused. Never use `pygame.time.get_ticks()` for gameplay. Power task timers use their own clock.
- **Cap delta time** (around 0.05 s). On Windows, dragging the window freezes pygame, and the huge delta time afterwards would push things through walls. Also drop the paused time when unpausing.
- **Input after closing a screen:** the click or key that closes a screen (e.g. finishing the aim test) must not also fire a gun.
- **Mouse → world:** convert the window mouse position to internal-surface coordinates (undo black bars and scaling), then to world coordinates (add the camera position).
- **Pathfinding:** with many small tiles and many creatures, A* for every creature will lag. Use one **flow field** from the player that all creatures follow, and cap the number of creatures alive at once. A full BFS over ~25k tiles in pure Python can take 10–30 ms, so: run it **per tile** (one arrow per tile, so 1-tile gaps for small creatures work), only over **unlocked, walkable** tiles, and only when the player changes tile. Use numpy if it's too slow; a 2×2 coarse grid only if profiling still shows lag.
- **Logic never draws.** Game objects only describe themselves (`look`, `state`, `state_time`, `facing`, position). A separate **renderer** turns that into pixels, and an **audio** module turns events into sounds. This is what makes placeholder art, art swaps, a later port and presentation mode easy (§15, §16, §18).
- **Every system exposes plain functions** (`give_weapon(...)`, `set_round(...)`, `spawn(...)`, `power_on()`, `teleport(...)`). The real game, test mode and presentation mode all call the same functions (§17). **Every new feature ships with its test command.**
- **Performance rules** (pygame-ce, from day 1):
  - Pre-render the static map into **chunk surfaces** once (the full map is ~11k × 6.5k px, too big for one surface) and only draw the chunks on screen.
  - **Spatial hash grid** for collisions (creature ↔ creature, shot ↔ creature). Never check every pair.
  - `convert()` / `convert_alpha()` every image on load. Batch sprite drawing with `fblits()`.
  - **Cache** sprite rotations (e.g. every 5°) and rendered text (re-render only when the value changes). Never load or rasterize images during gameplay.
  - Power off/on lighting: a pre-made overlay or a low-res lightmap with `BLEND_MULT`, never per-pixel Python loops.
  - Profile with `cProfile` and the FPS / frame-time overlay in test mode.

---

## 4. Map & rooms

Details → [`02-map-and-rooms.md`](02-map-and-rooms.md).

- **One floor only**, everything on one plane, no stairs.
- Built on a **tile grid** with **small tiles / many tiles** for detail. Exact tile size **TBD**. Tiles are a logic grid only — the visuals will not look like squares.
- **11 rooms**, each with a name.
- The game starts in one room. Other rooms are unlocked by paying coins to open **doors** (tiered prices; can be opened from either side).
- Once opened, a door stays open.
- **Scale:** the grid is tied to the player, not the screen. Player ≈ 2 tiles wide, walls 1 tile thick, doors 5 tiles wide, Ballroom gates 7 wide, barricades 2–4 wide (set per barricade), standard corridors 9 tiles wide (plus a 3-wide narrow secret tunnel to the Alchemy Lab). The screen shows 64 × 36 tiles (camera zoom, a balance value; 30 px tiles at 1920×1080, 20 px at 1280×720).
- **Starting room** fits on one screen when the player stands in the middle (57 × 33 tiles), and shows 3 barricades and 2 doors (plus 1 Ballroom gate). The Music Room is the size reference for normal rooms; the Ballroom is the biggest room.
- **Loops:** most rooms form interconnected loops for kiting creatures around furniture and between rooms; **Kitchen** and **Alchemy Lab** are the 2 intentional dead-end rooms.
- **Map files:** `maps/mansion_final.txt` is a plain text grid, one character per tile (`.` empty, `#` wall, `O` obstacle that blocks bullets, `+` obstacle bullets pass over, `a`–`z` floor of that room). `maps/mansion_final.json` holds room names and objects (doors, barricades, stations…). Both are edited with the custom pygame editor `map_editor.py`; the shared loading code is `mortui/mapdata.py`.
- **Prop tags** *(to add to the editor)*: obstacles are only `O` / `+` tiles right now, so nothing says "this group is the piano". A prop tag = a kind (`piano`, `harp`, `bookshelf`…) + one tile of the group, saved in the JSON. The game finds the whole connected group from that tile, so the tag always matches the tiles. Each kind gets its own drawing (§15). The prop list comes from the room descriptions in `02-map-and-rooms.md` §7.
- **Library:** the project uses **pygame-ce** (community edition, same `import pygame`), because the original pygame has no build for Python 3.14.

### Minimap
- **Square**, top-right corner, centered on the player, **never rotates** (north is up).
- The player is an **arrow** pointing where they aim.
- The current room's name is shown under the minimap.
- **Hold Tab** to show the full map as a semi-transparent overlay. The game keeps running.
- The whole layout is visible from the start; **locked rooms are grayed out but named** (so clues make sense).
- **No enemies** are shown.
- **Symbols** for the lucky chest, perk stations, armor stations, machines and the power switch appear only **after the player has seen them**.

### Barricades
- Closets in the walls covered by planks with gaps between them. Barricades are **2–4 tiles wide**, and each tile has its own planks (**2 per tile**).
- **Breaking through:** creatures break planks **one at a time**, tile by tile. A creature needs a **2-tile-wide opening** to get out, so it must break **4 planks**. Wider barricades let **more creatures through at once** (4 wide = 2 side by side).
- Creatures spawn **inside** barricades, break the planks with **melee attacks**, then come out and chase the player.
- Once a creature **leaves** a barricade it "falls down a step" and can **never go back in**.
- **No shooting through the gaps** — neither the player nor creatures.
- **Melee can reach in:** the knife (and other melee weapons) can hit creatures still inside the barricade: deals damage, gives coins, and knocks them back deeper.
- **Active spawn rule:** a barricade can spawn if its **walking distance** (flow-field distance) from the player is ≤ **60 tiles**. Locked rooms are unreachable, so they never spawn. If none qualifies, the **3 closest reachable** barricades are used.
  - Each wave: the **3 closest** always spawn, plus up to 3 more picked at random (slight lean toward closer ones), **6 max**. Creatures are dealt one per barricade, closest first. Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §3.
- **Stragglers:** creatures that end up far away simply keep following the player across the map. No despawning.
- **Repairing:** hold E near a broken barricade. After a **1.5 s** wind-up it repairs **one plank every 0.8 s** and pays coins per plank (both times → balance file).
  - Wider barricades have more planks, so they take longer to fix and pay more in total.
  - You **cannot repair** while **any creature is inside** that barricade. This prevents repair farming (including knocking a creature back with the knife to repair).
  - Holding E locks onto that barricade. You can move and shoot while repairing. Leaving range stops the repair but keeps plank progress.
  - No per-round cap on repair coins.

### Things placed on the map
- Player start
- Doors (with prices) and the Ballroom gates (open at round 10)
- Barricades
- Power switch candidate rooms (power is in one of them, chosen randomly each match)
- Clue notes (fixed spots in the starting room and second-tier rooms)
- Lucky chest spots (most rooms have one)
- Perk stations
- Upgrade machine
- Specialis machine
- Armor stations (8)

---

## 5. Enemies

Details → [`03-enemies.md`](03-enemies.md). Bosses & scaling → `04-rounds-and-difficulty.md`.

- **15 spawnable normal creatures** (Baby Zombie can be placed in rounds too, besides being dropped by Carrier Zombies): Zombies (basic, Poison, Carrier), Spiders (fast, Web trail, Translucent), Tank *(original #1)*, Ranged (Skeleton mid-range, Splasher *original #2* long-range), Bomb Skeletons (normal & Volatile), Bats (normal & Zigzag, fly over `+`), and Latching Hound *(original #3, faster than sprint, latches & drains; max 3 latched, extras circle the player)*.
- **Ranged:** Skeleton 8 tiles, Splasher 14 tiles (always inside the visible screen). Shots fly up to 20 tiles; the Splasher's splash hurts only the player.
- **Energy Shield modifier:** spawns on eligible enemies (excludes Bats, Bomb Skeletons, Latching Hound); absorbs 1 hit of infinite damage (entire trigger pull for shotguns), gives 0 coins, blocks knockback and knife interrupt.
- All normal creatures spawn **inside barricades** (2 tiles / 4 planks for normal, 1 tile / 2 planks for tiny/small), break planks by melee (closest tile first, then fastest opening), and pursue the player via shared flow fields.
- Attacks have a visible **wind-up** and **cooldown**. Melee hits can be dodged (must be within range + 0.3 tiles at end of wind-up). Knife hits cancel wind-ups (and the Bomb Skeleton's 0.3 s fuse) unless blocked by an Energy Shield.
- **`armor_pierce` stat:** lets heavy enemies, explosions, hounds, and bosses ignore part of the player's armor. Health bars show on **bosses only**.
- **Bosses** are the only creatures that don't use barricades. Each has its own entrance animation.
  - **Round 10 boss:** a big **spider-like** creature in the **Ballroom**. A message announces it and the Music Room gate opens; nothing spawns until the player walks in. Inside, both gates close until the boss dies. 4 phases (100 / 75 / 50 / 25% HP), each summoning a spider brood around the boss plus creatures from the Ballroom barricades; phases can't be skipped. Drops a Max Ammo at 50%. After round 10 the Ballroom stays open for good, and **spiders never spawn again** (Baby Zombies take their role). Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §9.
  - **Round 20 boss:** a big **blob** that spawns **close to the player** (no fixed room) and hunts them; no lock-in. Attacks with a line, an explosion and a path-following pull (parried with a timed melee swing). At 75% and 25% it splits into 16 mini-blobs for 20 s; only kills lower the HP it fuses back with. **Killing it wins the game.** Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §9.2.
- Boss rounds also include normal creatures spawning from barricades.
- Exact boss designs & round flow → rounds doc (`04-rounds-and-difficulty.md`).

---

## 6. Rounds

Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md).

- **3 s** grace before Round 1, **10 s** break between rounds. A round ends when every creature is dead (closets and dropped Babies included). Broken planks stay broken between rounds.
- Each round is split into **waves** (usually 3–5). A round gives total counts that the game spreads evenly over the waves, or lists each wave by hand (`custom_waves`). The next wave starts after the round's `wave_interval`, or early when ≤ 1 creature is left.
- **Spawn timing:** different barricades spawn at the same moment; the same barricade waits `spawn_interval` between spawns. At most **26** normal creatures alive at once.
- **Hidden scaling is stepped:** HP and damage change only at rounds **6, 11, 16** (Easy HP ×1 / 1.34 / 1.67 / 2, damage ×1 / 1.15 / 1.3 / 1.5; Hard is higher).
- **Energy Shield:** each round sets an exact **shield count** (Easy and Hard); who gets them is random.
- **Max Ammo drop:** on rounds **3, 6, 9, 13, 16, 19**, one creature from wave 2 or later carries it (never Bats, Bomb Skeletons, dropped Babies or bosses). It lasts **30 s** (blinks the last 5 s), even through the break.
  - Picking it up **instantly** fills the magazine and reserve of **every** gun.
  - If the carrier dies **inside a barricade**, the pickup appears on the room-side floor in front of that barricade.

---

## 7. Weapons

- The player has **2 weapon slots**. The starting **pistol** takes one, so there is one free slot at the start.
- The pistol has **much more reserve ammo** than other guns (not unlimited), because there is no way to buy ammo before the power is on.
- The **+1 weapon slot** perk adds a third slot.
- Every gun has:
  - **Magazine size** (e.g. pistol = 10) and a **fast reload**. Reloading should never feel annoying.
  - **Reserve ammo** (total ammo).
  - An **upgrade tree** (see Upgrade machine).
- **Weapon switch time:** 0.1 s.
- **Reloads never stop.** Switching weapons (melee included), sprinting, repairing: the reload keeps going in the background and finishes on its own. Each gun has its own reload timer, so two guns can reload at once. A reload only ends early when something fills the magazine (Max Ammo, an upgrade, the ammo refill), or the gun leaves your hands.
- **Gun cooldowns (`fire_interval`) keep counting while holstered**, like the knife cooldown. This makes **swap spam** (alternating guns to combine their fire rates) a high-skill strategy (`01-player-core.md` §7).
- No gun weight — all weapons move at the same speed.

Details → [`05-weapons.md`](05-weapons.md).
- **Guns:** Pistol (start), Shotgun, Sniper, Rifle, Rainbow Rifle, Pulse Cannon, Ray Gun, Laser Pistol (infinite ammo via overheat), and 3 high-skill guns: Slime Gun (bounces raise damage & coins), Tech Charge (throw + right-click detonate, hurts the player), Robotic Boomerang (throw / recall through walls, no ammo).
- **Global rules:** instant hits for normal guns, moving objects for Pulse / Slime / Charge / Boomerang; shots start at the player's center; 100% accuracy (shotgun = fixed pellet fan); no damage falloff; max range 30 tiles by default; pierce has no damage loss; full-magazine reloads with a shared default time; one `fire_interval` for auto and semi-auto (with a 0.1 s click buffer).
- **Guns and explosives never hurt creatures inside a barricade** — only melee reaches in.
- **Stat sheet** (§5) and **upgrades** (§6) written in the weapons doc (starting values, tweak in `balance.py`).

### Knife & melee weapons
- The player has a **melee slot**, separate from the weapon slots and never empty. It starts with the **knife**. **Q** equips it, left click swings.
- Low damage, **knockback** is its main purpose. Hits several enemies in a short arc. **2 s** cooldown. Stats for all 3 melee weapons → `05-weapons.md` §5.3.
- Gives coins, hits and knocks back bosses, works while sprinting, cancels enemy wind-ups.
- Can be upgraded at the upgrade machine.
- **2 other melee weapons** come from the lucky chest and **replace** the current melee weapon: **Hammer** (more knockback & reach, longer cooldown) and **Red Light Saber** (the damage melee: much more damage, fast swings, little knockback, no wind-up cancel, limited by a **battery** of 100 swings that Max Ammo recharges). **The knife can be lost** this way.

### Ways to refill ammo
There is intentionally **no** way to buy ammo before the power is on.
1. Max Ammo drop (rounds 3, 6, 9, 13, 16, 19)
2. Upgrading the gun (refills that gun)
3. Getting a new gun (comes full)
4. Specialis machine (refills all guns, power required)

---

## 8. Economy

### Earning coins
- **Hitting enemies:** every hit pays **0.5 coins per HP it removes** (overkill pays nothing). So every weapon, upgraded or not, earns the same per kill: a round-1 Zombie = 50 coins. Melee and damage over time too. Bats ×0.4.
- **Repairing barricades:** 15 coins per plank (strong early on purpose).
- **Starting coins:** 200.
- **Golden Bullets** lucky kills (+100) and **Rota Fortunae** (fair, 0 on average).

### Spending coins
- Doors
- Lucky chest rolls
- Armor
- Turning on the power (and paying again after 3 failed attempts)
- Perks *(power)*
- Weapon upgrades *(power)*
- Ammo refill and Dragon's Wrath *(power)*

Main prices (full list, income per round and the milestones → [`11-economy.md`](11-economy.md)):

| Thing | Price |
|---|---|
| Doors (Tier 0 / 1 / 2 / 3) | 500 / 675 / 875 / 1,175 |
| Power (3 attempts) | 875 |
| Lucky chest (Normal / Eliminate / Pick / Exact) | 700 / 1,050 / 1,750 / 2,800 |
| Armor, weak (small / big) | 350 / 700 |
| Armor, strong (small / big) | 1,100 / 1,450 |
| Upgrades U1 / U2 / U3 (base; −20% … +10% per weapon) | 1,500 / 2,700 / 3,600 |
| Perks (1× = Quick Fire) | 1,000 (400 … 2,000) |
| Ammo refill / Dragon's Wrath | 1,000 / 4,000 |
| Rota Fortunae max bet | 3,000 |

Built so that on Easy you can afford **the power + 3 doors + 1 roll + 2 weak armor by round 6**, and **all doors, 3 fully upgraded weapons, 16 armor points, 3 perks, 5 rolls and 2 ammo refills by round 18**. Tuned by playtesting.

---

## 9. Lucky chest

Roll for a random weapon (guns and melee weapons). It **never gives a weapon you already own**.

### Location
- **7 rooms** have a **chest**. The chests never move, but only **one chest is active** at a time; the others are locked.
- After the active chest is used **3 times** (balance value), the active status moves to a chest in **another room** (never the same room). It **can** move to a locked room (the first move: at most 1 locked door away).
- At the start of a match, the active chest is in the starting room or a room one door away.
- Interacting with a locked chest shows where the active one is: *"The lucky chest is in Room X."*

| Price | Option |
|---|---|
| 1× | Normal roll (random) |
| 1.5× | Eliminate 3 weapons, then roll |
| 2.5× | Pick 3 weapons, roll among them |
| 4× | Exact weapon |

- **Pool:** 12 weapons (all guns except the Pistol, plus Hammer & Red Light Saber), no rarity. A hidden rule stops random rolls from repeating the last weapon rolled.
- **The chest menu pauses the game.** Pressing Roll pays, closes the menu and unpauses; weapons cycle for 3 s (Exact appears instantly), then the weapon waits **20 s**: **E** to take, **F** to dispose.
- **Gun:** if you have a free slot, it goes there. If your slots are full, it **replaces the gun you are holding**, and that gun's upgrades are lost.
  - If your slots are full and you are holding the **melee weapon**, you can't take the gun. The chest shows a message: "Hold a gun to replace it".
- **Melee weapon:** replaces the current melee weapon (the knife at first). Its upgrades are lost.
- One **fixed** base price for the whole match: **700** (Eliminate 1,050, Pick 1,750, Exact 2,800).
- The first move goes to a room at most 1 locked door away; later moves are random. A message says where it moved.

Details → [`06-lucky-chest.md`](06-lucky-chest.md).

---

## 10. Power

The match starts with **power off**. Power unlocks perks, the Upgrade machine and the Specialis machine.

### Finding it
- The power switch is in a **random room**, chosen each match from **3 candidate rooms**: **Library**, **Taxidermy Room**, and **Master Bedroom** (the 2 unchosen spots are empty floor).
- Players are told the 3 candidate rooms (a message after round 1 in their first 2 matches, and the clue panel header).
- **1 clue note** spawns per match (33% chance in the Music Room, 67% chance in whichever of Dining Room or Trophy Room the player opens first). It is **invisible until you're within 7 tiles with line of sight**. **E** picks it up; the clue stays in a side panel (**C** toggles it) and next to the Tab map. The game does not pause.
- Each candidate room has its own pool of **31 hand-written clues** in 9 styles (directions, riddles, letter puzzles, geometry), all solvable from the map.

### Activating it
1. Interact with the switch: the menu opens and the game **pauses**.
2. Choose **1 of 3** offered tasks and press Start; **the coins are paid on Start**.
3. You get **3 attempts at the same task** without leaving the menu. If all 3 fail, the menu closes and you must pay again (the new offer is never the exact same 3 tasks).
4. No leave button: every task has a time limit. Usable any time, mid-round included.

Details → [`07-power.md`](07-power.md).

### Tasks
- **10 tasks**: Quick Math, Aim Test, Integral, Timing Bar, Box Count, Color Sequence, Code Lock, Typing, Signal Conflict, Relay Logic.
- Each has an **Easy** and a **Hard** version (same mechanic, different values), matching the match difficulty.
- Instruction screen + Ready button before the clock starts. Every task has a time limit; many use hearts (a mistake costs one).
- Try again always generates a new instance. On fail, the correct answer / solution is shown.
- Typed answers are always **whole numbers** (can be negative).

Details → [`08-power-tasks.md`](08-power-tasks.md).

### Power on
- The map visibly gets **brighter** to show the power is on.

---

## 11. Perks *(power required)*

- Bought at perk stations around the map.
- **3 perk slots.** If you buy a perk with full slots, you choose which one to replace.
- One-time purchases. Prices are relative to Quick Fire (1× = 1,000 coins, `11-economy.md`).
- **13 perks** (full rules → [`09-perks.md`](09-perks.md)):
  - **Quick Fire** (1×) — fire rate ×1.2
  - **Speed** (1×) — +0.15 walk / +0.10 sprint
  - **More HP** (1.5×) — +2 hearts
  - **+1 Weapon Slot** (1.75×) — a third gun; losing the perk loses that gun
  - **Golden Bullets** (1.3×) — 1 kill in every 10 is lucky: +100 coins (shuffle bag)
  - **Slow Bullets** (0.75×) — hits slow creatures 30% for 1.5 s (not bosses)
  - **+1 Perk Slot** (0.4×) — joke/bait perk: gives a slot but takes a slot itself (net zero), and can never be replaced
  - **Energy Shield** (2×) — a bubble that blocks 1 hit, back 20 s after it breaks
  - **Heaven's TP** (0.75×) — one use: T teleports you to the Music Room
  - **Fast Hands** (1×) — reloads ×0.25, weapon swap 0.01 s
  - **Sacrifice of Arms** (2×) — −1 weapon slot, all your damage ×1.5
  - **Barricadman** (0.8×) — faster repairs, 2× coins per plank
  - **Bob the Builder?** (1.5×) — B builds a temporary 9-tile plank wall
- **13 stations**, one fixed perk each; the more complex the perk, the farther from the start (Alchemy Lab: Energy Shield + Heaven's TP). Placement → `09-perks.md` §5.

---

## 12. Machines *(power required)*

### Upgrade machine
- Pay coins to upgrade **any weapon you own** (guns and melee). The menu starts on the weapon you're holding; 1 / 2 / 3 / Q pick another. It shows 3 squares (U1 → U2 → U3): bought ones checked, the next one with its description and price, later ones locked (`10-machines.md` §2).
- Each weapon has **3 upgrades in a fixed order** (U1 → U2 → U3), matching the 3 HP steps of the hidden scaling (rounds 6, 11, 16):
  - **U1:** general upgrade (usually damage + total ammo).
  - **U2:** general upgrade + a unique effect.
  - **U3:** general upgrade + a second unique effect.
- Damage steps match the Easy HP multipliers (×1.34 / 1.67 / 2.00), so an upgraded gun keeps its round-1 hits per kill. Full list → `05-weapons.md` §6.
- Upgrading refills that gun's ammo.
- Upgrades are lost if the weapon is replaced.

### Specialis machine
- **Ammo refill:** pay to refill all ammo of all your guns.
- **Dragon's Wrath:** pay to kill every creature within **12 tiles** of you. It goes off **immediately on purchase**.
  - Limit **1 per round**.
  - Walls don't block it, and it kills creatures **inside barricades**.
  - **No coins** for its kills.
  - Does **not** affect bosses (or the Round 20 mini-blobs).
  - Very expensive.

### Rota Fortunae *(Alchemy Lab)*
- A gambling wheel with **perfectly fair odds**. Two wheels: **Even** (6 red / 6 black, ×2) and **Lopsided** (4 red / 8 black: black ×1.5, red ×3).
- Pick a wheel, a color and a bet, then Spin. The menu closes and the wheel spins in a HUD corner (~3 s, no pause).
- Only limit: a **max bet of 3,000 per spin**.
- When round 8 ends: *"Some say you can gamble all your coins in the lab..."*
- Details → [`10-machines.md`](10-machines.md) §4.

---

## 13. Armor

| Piece | Weak | Strong |
|---|---|---|
| Helmet | 2 | 4 |
| Chestplate | 4 | 6 |
| Leggings | 4 | 6 |
| Boots | 2 | 4 |
| **Full set** | **12** | **20** |

- Sold at 8 armor stations around the map.
- Armor only gives **defense**: each point blocks 3% of damage (full strong set = 60%).
- Can be bought **at any time** (no power needed).
- Buying the strong version of a piece **replaces** the weak one.
- Armor **never breaks**.

---

## 14. HUD, menus & game feel

Details → `12-hud-menus-visuals.md`.

### HUD
Shows at least:
- Health (hearts) and defense (shields)
- Weapons (slots, current weapon, magazine / reserve ammo; a heat bar for the Laser Pistol, battery for the Red Light Saber)
- Perks
- Coins
- Round number
- Minimap (expandable)
- Interaction prompt ("Hold E to repair", "Press E – Open door: 750")

### Menus & game flow
- **Main menu:** Play (Easy / Hard), Presentation, Settings, Controls, Quit. Background: a dark, slowly moving view of the mansion.
- **Settings:** volume (master / music / effects), window or fullscreen, hints, screen shake, FPS counter. No key remapping.
- **Pause menu** (Esc): resume, settings, quit match.
- **Death:** slow-motion, fade to dark, *"Mortuus es"*. **Victory** after the Round 20 boss, no endless mode.
- **Stats screen** (game over & victory): round reached, kills, coins earned and spent, time, favorite weapon. Play again / Main menu.
- **Local save file** (`save.json`): settings, best round per difficulty, the `POWER_HINT_MATCHES` counter (`07-power.md` §2), hints already seen. No mid-match saves.

### Game feel
Code-only feedback, no art needed, so it's built **during implementation** and stays when real art arrives:
- Small screen shake (explosions, boss slams, getting hit), hit flash on creatures, small knockback pop. No hit pause.
- Muzzle flash, shot tracers, gun recoil kick on the held weapon.
- No damage numbers: only "CRIT", the `+100` lucky kill and coin gains. Plank break bits, death effects.
- Clear wind-up tells, low-HP warning (hearts blink + heartbeat, no screen tint).
- Exact list and strength → `12-hud-menus-visuals.md`. Strength values live in `balance.py` like everything else.

---

## 15. Visuals & art plan

Details → `12-hud-menus-visuals.md`.

### Placeholder-first, but recognizable
The whole game is built and playtested with **simple but recognizable art** first: not colored circles, but simple shapes you can tell apart (a zombie looks like a zombie, the piano like a piano). With AI writing the drawing code, this costs about the same as circles, and it lets us test whether 14 creature types are readable in a crowd.
- **SVG files** for things: player, creatures, props, stations, machines, chests, weapons, HUD icons. pygame-ce loads them directly (`pygame.image.load_sized_svg`). They're readable in a browser and swappable for PNGs later.
- **`pygame.draw` in code** for effects that change every frame: shots, rays, the pulse wave, wind-up flashes, shields, particles.
- **The map:** floor tinted per room, dark walls, `O` solid, `+` lighter and half-transparent (you can see you can shoot over it), props drawn per prop tag (§4).

### Rules
- **Fallback chain per look:** real art (PNG) → placeholder SVG → labeled circle. A new creature with no drawing yet still shows up, so art never blocks testing. Dropping one PNG into `assets/` swaps just that look.
- **Size comes from the hitbox** in `balance.py`. A test-mode key draws the real hitboxes on top, so art never lies about collisions.
- **Silhouette and color first, detail never** (a basic creature is ~60 px on screen). Test: can you tell what it is while 20 of them move at once?
- **Neutral lighting** in all art (no baked shadows), so power off/on lighting is done by code.
- **Limit time per look:** one prompt, one fix-up pass, move on. Polish is the final art phase.

### Animation
- **Code-driven**, not frame sheets: rotation toward aim, walk bob / sway, squash & stretch, hit flash, knockback lean.
- **Creatures are built from parts** (body, head, arms… one SVG each) and the code moves them: arms swing while walking, lift during the wind-up. The same setup works with real art later.
- The **held weapon is a separate sprite** on top of the player (with recoil), so weapons never multiply the player's frames.
- 2–3 drawn keyframes only where they really help the silhouette (bat wings, spider legs, Bomb Skeleton fuse).
- Code states (`idle`, `walk`, `windup`, `attack`, `hurt`, `dying`) exist from day 1, so animation is only a renderer job.

### Final art (last phase)
- Compare models (GPT image, Google image) on the **same 3 test assets**: the player, a basic zombie, and a piece of the Music Room with the piano, inside the running game.
- Pick a style: keep the flat vector look, a painted / hand-inked top-down style, or pixel art. Consistency across 50+ assets matters more than any single image: lock a master style prompt and always pass 2–3 approved assets as references.
- A Python pipeline script (background removal, cropping, resizing to hitbox, palette matching) keeps everything consistent. Claude writes and checks it; Claude can also judge consistency by looking at generated images, but doesn't generate raster images itself.

---

## 16. Audio

Details → `15-audio.md` (later).
- **Audio hooks from day 1:** game code calls `audio.play("pistol_shot")` on events; a missing sound is silent. Same idea as the art fallback.
- Cheap placeholder sound effects (jsfxr, free packs like Kenney) can go in during the game-feel work. Sound is a big part of how hits feel.
- Needed (rough): every gun, melee swings, plank break / repair, door open, coins, creature sounds per family, bomb fuse beep, hound pounce, boss entrances & attacks, power on, round start / end sting, chest roll, wheel spin, UI clicks, 1–2 ambient music tracks.
- Final sounds and music: last phase, together with final art.

---

## 17. Dev modes: test & presentation

Details → `13-dev-and-presentation.md`. Both are built on the same state functions (§3), so presentation mode is almost free once test mode exists.

### Test mode
Built **first**, alongside the first playable slice, and grown with every feature. Only on with the `--test` launch flag. Full design → `13-dev-and-presentation.md`.
- **Console** (`~` or F1): `coins 5000`, `round 15`, `spawn hound 3`, `spawn zombie shield`, `weapon raygun u2`, `perk speed`, `armor strong`, `power on`, `tp lib`, `door all`, `god`, `noclip`, `timescale 0.25`, `killall`, `freeze`, `task integral hard` (practice). Only registered commands, no free Python.
- **Scenarios:** a header (seed, difficulty) + a list of console commands in `dev/scenarios.py`, always loaded into a fresh match. F9 resets. Examples: *"5 Latching Hounds"*, *"Round 10 phase 3"*, *"150-creature stress test"*.
- **Overlays, inspector, panels and an event log** (with a coin ledger) show what normal play hides. They only read: they never change the game.
- **Separate random streams** from one seed, so a bug can be repeated exactly. Separate test save, so tests never touch `save.json`.
- Freeze, frame step, timescale. Safe hot reload of `balance.py`, assets, map and scenarios.
- **Automation:** run a scenario, take screenshots, quit, so results can be checked without playing by hand.

### Presentation mode
For presenting the game in class. **Designed with the user right before the class presentation** (plan slice 25); everything below is a first idea, not a spec, and the parts don't need a fixed order. "Playable slides": an ordered list of **parts**, each one a scenario + a caption, and optionally a short script (camera pan, spawn a horde, open a menu). After that, you play live.
- **→ / PageDown** next part, **← / PageUp** previous, **Backspace** resets the current part. Clickers send these keys.
- Small chapter tag on screen (*"Part 3/9 · Enemies"*), can be hidden.
- **God mode on by default**, fixed seed, so nothing goes wrong mid-sentence.
- Parts live in an editable data file, so the talk can be reordered the night before.
- Available from the main menu in the final build.
- Draft parts: title → movement & combat → barricades & repair → doors & coins → lucky chest → clue + power task + lights on → perks & upgrades → enemy lineup → Rota Fortunae → round 10 boss → behind the scenes (map editor, `balance.py`, flow field overlay, test console, placeholder ↔ art toggle).
- **Backup:** record a video of the full presentation in case the laptop or projector fails.

---

## 18. Tech, performance & build

Details → `14-implementation-plan.md`.
- **pygame-ce** for the whole school project (required by the teacher). It runs this game at 60 FPS if the performance rules (§3) are followed; the code structure matters much more than the language.
- **Build & submission:** decide how the teacher runs it (`.exe` via PyInstaller, or `requirements.txt` + `python main.py`). **Test a tiny build in the first week** (pygame-ce + Python 3.14 + SVG loading inside an exe can be fiddly), then the real build at the end.
- **Porting later** *(optional, after the class)*: it would be a rewrite, not a conversion. Best target if ever: **Godot 4** (GPU, lighting, shaders, particles, easy exports; GDScript is close to Python). Keeping data (`balance.py`, map files, clues) and logic separate from rendering keeps that door open. Not before the school version is finished.

---

## 19. Roadmap

| # | Phase | What |
|---|---|---|
| 1 | **Economy** | `11-economy.md`: all prices and coin values |
| 2 | **HUD, menus, visuals & game feel** | `12-hud-menus-visuals.md`: HUD layout, menus & game flow, save file, resolution, placeholder art **rules and style** (palette, shapes per creature family, parts structure, prop list), game-feel list. *Designing* the look, not drawing every SVG yet |
| 3 | **Dev & presentation modes** | `13-dev-and-presentation.md`: console commands, scenario format, overlays, presentation part format + first draft of the parts |
| 4 | **Implementation plan** | `14-implementation-plan.md`: architecture, folder structure, game states, vertical slices in order, performance plan, build plan |
| 5 | **Implementation** | Slice by slice. Each slice brings its own **placeholder SVGs + code animation**, its **test commands**, and its **audio hooks**. Tiny build test in week 1. Game feel pass after the core combat slice |
| 6 | **Feature freeze & submission build** | Everything playable start to finish, both difficulties. Real build, tested on another PC. Presentation parts finalized and rehearsed, backup video |
| 7 | **Sound, music & final art** | Model comparison inside the running game, style decision, asset pipeline, sounds & music. Can start earlier if there's time to spare, since the fallback system lets it go in piece by piece |

Deadline for the class presentation / submission: **TBD** (decides how much time phase 7 gets).

---

## Open questions

- Can you buy the weak armor piece if you already own the strong one? (Probably not — no reason to.)
- **Bosses:** looks (art step) and the Round 20 win screen.

---

## Part documents

| # | File | Covers | Status |
|---|---|---|---|
| 01 | [`01-player-core.md`](01-player-core.md) | Movement, sprint, health & regen, armor, getting hit, melee slot & knife, weapon handling, controls, camera | ✅ Written & reviewed |
| 02 | [`02-map-and-rooms.md`](02-map-and-rooms.md) | Layout, room names, doors, barricades, spawn rule, placement of everything | ✅ Written |
| 03 | [`03-enemies.md`](03-enemies.md) | Creature types, variants, Energy Shield, AI & pathfinding, base stats | ✅ Written |
| 04 | [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) | Bosses (R10 & R20), enemy counts, scaling, breaks, shield rules, Max Ammo timing | ✅ Rules, 20 rounds and both bosses written (tune by playtesting) |
| 05 | [`05-weapons.md`](05-weapons.md) | Gun & melee list, stats, ammo, coins, upgrades | ✅ Written (stats & upgrades; Neon review pending) |
| 06 | [`06-lucky-chest.md`](06-lucky-chest.md) | Pool, roll tiers, menu, roll flow, moving | ✅ Written |
| 07 | [`07-power.md`](07-power.md) + [`07-power-clues.md`](07-power-clues.md) | Candidate rooms, clues, activation flow | ✅ Written (93 clues final) |
| 08 | [`08-power-tasks.md`](08-power-tasks.md) | All tasks, easy & hard versions | ✅ Written (timers to tune by testing) |
| 09 | [`09-perks.md`](09-perks.md) | Perk list and effects | ✅ Written |
| 10 | [`10-machines.md`](10-machines.md) | Menu rules, Upgrade machine, Specialis machine, Rota Fortunae | ✅ Written |
| 11 | [`11-economy.md`](11-economy.md) | All prices and coin values | ✅ Written (tune by playtesting) |
| 12 | `12-hud-menus-visuals.md` | HUD, menus & game flow, save file, resolution, placeholder art rules, animation parts, game feel | |
| 12b | `12b-texts.md` | All in-match texts: upgrade & perk descriptions, prompts, hints, announcements, refusals | |
| 13 | [`13-dev-and-presentation.md`](13-dev-and-presentation.md) | Test mode (console, scenarios, overlays), presentation mode (parts, controls) | ✅ Test mode written; presentation after the game is playable |
| 14 | `14-implementation-plan.md` | Architecture, folder structure, vertical slices, performance, build & submission | |
| 15 | `15-audio.md` | Sound list, music, sources | Later (final phase) |
