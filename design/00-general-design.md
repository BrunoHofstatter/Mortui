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
| Pausing | Only the **power task**, the **lucky chest menu** and the Esc pause menu pause the game. All other menus and screens (perks, machines, clues, expanded minimap) do **not** pause |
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

Coins per hit are the same on both difficulties. But since Hard mode enemies have more HP (more hits per kill) and there are more of them, **Hard mode earns more coins** in total. This is intended: a harder game lets you buy more.

---

## 3. Balance file & debug mode

- **No numbers in the game code.** Every tweakable value (HP, regen, speeds, damage, prices, coin values, timers, radii…) lives in one master file: **`balance.py`**, grouped into sections (player, armor, weapons, enemies, rounds, economy, perks, machines, tasks).
- It's a Python file so values can have comments and are imported directly.
- **Hot reload:** a debug key reloads `balance.py` while the game runs.
- **Debug mode** (off in the final game) with cheat keys: give coins, skip to round X, turn power on, spawn a specific creature, etc.

### Coding rules
- **Hot reload:** always use `import balance` and then `balance.X`. Never `from balance import X`, which won't update on reload. Objects that copy a value at creation (e.g. max HP, hitbox radius) need a way to refresh it after a reload.
- **One game clock:** every gameplay timer (cooldowns, regen, invulnerability, reloads, spawns, pickup despawn) uses an accumulated **game time** that stops while paused. Never use `pygame.time.get_ticks()` for gameplay. Power task timers use their own clock.
- **Cap delta time** (around 0.05 s). On Windows, dragging the window freezes pygame, and the huge delta time afterwards would push things through walls. Also drop the paused time when unpausing.
- **Input after closing a screen:** the click or key that closes a screen (e.g. finishing the aim test) must not also fire a gun.
- **Mouse → world:** convert the window mouse position to internal-surface coordinates (undo black bars and scaling), then to world coordinates (add the camera position).
- **Pathfinding:** with many small tiles and many creatures, A* for every creature will lag. Use one **flow field** from the player (one BFS over the tile grid, recomputed when the player changes tile) that all creatures follow, and cap the number of creatures alive at once.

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
- **Max Ammo drop:** on rounds **3, 6, 9, 11, 13, 16, 19**, one creature from wave 2 or later carries it (never Bats, Bomb Skeletons, Babies or bosses). It lasts **30 s** (blinks the last 5 s), even through the break.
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
  - **Coins per hit** value (see Economy).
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
1. Max Ammo drop (rounds 3, 6, 9, 11, 13, 16, 19)
2. Upgrading the gun (refills that gun)
3. Getting a new gun (comes full)
4. Specialis machine (refills all guns, power required)

---

## 8. Economy

### Earning coins
- **Hitting enemies:** each weapon has its own coins-per-hit value. A sniper pays a lot per hit; a shotgun pays little per pellet. Roughly, weapons should earn similar coins **per kill**.
  - If an upgrade raises a gun's **damage per hit**, it needs fewer hits per kill, so it earns less per kill. **This is intended.** Fire rate alone doesn't change coins per kill.
  - Knife / melee hits also give coins.
- **Repairing barricades.**

### Spending coins
- Doors
- Lucky chest rolls
- Armor
- Turning on the power (and paying again after 3 failed attempts)
- Perks *(power)*
- Weapon upgrades *(power)*
- Ammo refill and Dragon's Wrath *(power)*

All prices **TBD**, stored in `balance.py` and tuned by playtesting.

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
- One **fixed** base price for the whole match (value → economy doc).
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
- One-time purchases. Prices are relative to Quick Fire (1×); real prices → economy doc.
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
- Pay coins to upgrade the weapon you are holding (guns and melee weapons).
- Each weapon has **3 upgrades in a fixed order** (U1 → U2 → U3), matching the 3 HP steps of the hidden scaling (rounds 6, 11, 16):
  - **U1:** general upgrade (usually damage + total ammo).
  - **U2:** general upgrade + a unique effect.
  - **U3:** general upgrade + a second unique effect.
- Damage steps match the Easy HP multipliers (×1.34 / 1.67 / 2.00), so an upgraded gun keeps its round-1 hits per kill. Full list → `05-weapons.md` §6.
- Upgrading refills that gun's ammo.
- Upgrades are lost if the weapon is replaced.

### Specialis machine
- **Ammo refill:** pay to refill all ammo of all your guns.
- **Dragon's Wrath:** pay to kill every creature within a radius around you (radius **TBD**). It goes off **immediately on purchase**.
  - Limit **1 per round**.
  - Does **not** damage bosses.
  - Very expensive.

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

## 14. HUD

Shows at least:
- Health (hearts) and defense (shields)
- Weapons (slots, current weapon, magazine / reserve ammo; a heat bar for the Laser Pistol)
- Perks
- Coins
- Round number
- Minimap (expandable)
- Interaction prompt ("Hold E to repair", "Press E – Open door: 750")

Details **TBD**.

---

## Open questions

- Can you buy the weak armor piece if you already own the strong one? (Probably not — no reason to.)
- **Dragon's Wrath:** it goes off **on purchase** (decided). Still open: do its kills give coins? Does it kill creatures inside barricades?
- **Bosses:** looks (art step) and the Round 20 win screen. Boss coin multiplier is 1.0 for now → check in the economy doc.

---

## Part documents

| # | File | Covers | Status |
|---|---|---|---|
| 01 | [`01-player-core.md`](01-player-core.md) | Movement, sprint, health & regen, armor, getting hit, melee slot & knife, weapon handling, controls, camera | ✅ Written & reviewed |
| 02 | [`02-map-and-rooms.md`](02-map-and-rooms.md) | Layout, room names, doors, barricades, spawn rule, placement of everything | ✅ Written |
| 03 | [`03-enemies.md`](03-enemies.md) | Creature types, variants, Energy Shield, AI & pathfinding, base stats | ✅ Written |
| 04 | [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) | Bosses (R10 & R20), enemy counts, scaling, breaks, shield rules, Max Ammo timing | ✅ Rules, 20 rounds and both bosses written (tune by playtesting) |
| 05 | [`05-weapons.md`](05-weapons.md) | Gun & melee list, stats, ammo, coins per hit, upgrade trees | ✅ Written (stats & upgrades; prices → economy; Neon review pending) |
| 06 | [`06-lucky-chest.md`](06-lucky-chest.md) | Pool, roll tiers, menu, roll flow, moving | ✅ Written |
| 07 | [`07-power.md`](07-power.md) + [`07-power-clues.md`](07-power-clues.md) | Candidate rooms, clues, activation flow | ✅ Written (93 clues final) |
| 08 | [`08-power-tasks.md`](08-power-tasks.md) | All tasks, easy & hard versions | ✅ Written (timers to tune by testing) |
| 09 | [`09-perks.md`](09-perks.md) | Perk list and effects | ✅ Written (prices → economy) |
| 10 | `10-machines.md` | Upgrade machine, Specialis machine | |
| 11 | `11-economy.md` | All prices and coin values | |
| 12 | `12-hud-menus-visuals.md` | HUD, menus, art style, resolution | |
