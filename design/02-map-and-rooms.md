# Mortui — 02 · Map & Rooms

> Covers: mansion layout, scale, room list & connections, doors & gates, barricades & spawn rules, obstacles & room artwork descriptions, placement of everything, and minimap / full map.
> Every number in this document is a **balance value** that lives in `balance.py` (see [Balance values](#10-balance-values)). Values marked **TBD** are set during testing or in a later doc.
> *(default)* = small detail filled in during the design review, not explicitly decided. Change freely.

---

## 1. Overview & scale

- **Setting:** an old, faded-luxury mansion on **one floor** (no stairs or portals).
- **Map files:** `maps/mansion_final.txt` (tile grid) and `maps/mansion_final.json` (rooms and objects), edited with `map_editor.py` and loaded via `mortui/mapdata.py`.
- **Grid size:** **374 × 218 tiles** (24,737 walkable floor tiles across 11 rooms).

| Element | Size (tiles) | Notes |
|---|---|---|
| Player | ~2 × 2 | Reference unit for the whole grid |
| Wall (`#`) | 1 thick | Solid |
| Standard corridors | 9 wide | Keeps 5-wide doors centered with 2-tile jambs; flared 45° transitions on Dining ↔ Music, Trophy ↔ Music, and Master Bedroom ↔ Taxidermy |
| Alchemy secret tunnel | 3 wide | Narrow Z-dogleg passage from Taxidermy Room, widening to 5 tiles at the door frame |
| Door | 5 × 1 | Buyable with coins |
| Ballroom gate | 7 × 1 | Music Room gate opens at round 10; Library gate once the Library is unlocked |
| Barricade | 2–4 × 3 | 1-tile plank row in the wall + 2-tile-deep closet behind it |
| Screen (camera view) | 64 × 36 | 16:9 (30 px/tile at 1920×1080, 20 px/tile at 1280×720) |
| Starting room (Music Room) | 57 × 33 | Fits on a single screen when standing near the center |

---

## 2. Room list & connection graph

The mansion has **11 named rooms** arranged around a central East–West axis (**Library ↔ Ballroom ↔ Music Room**). Most rooms form interconnected kiting loops; only **Kitchen** and **Alchemy Lab** are intentional dead ends.

Visual flowchart → [`02-room-flow.html`](02-room-flow.html).

| Letter | Room | Distance from start | Floor tiles | Role |
|---|---|---|---:|---|
| `a` | **Music Room** | Start (0 doors) | 1,519 | Starting room, fits on 1 screen |
| `b` | **Ballroom** | Round 10 gates | 3,913 | Largest room; Round 10 boss arena & Specialis Machine |
| `c` | **Dining Room** | 1 door | 2,184 | NE banquet hall; connects to Kitchen & Garden |
| `d` | **Kitchen** | 2 doors | 987 | NE dead end; holds the Upgrade Machine |
| `e` | **Trophy Room** | 1 door | 2,317 | SE gallery; connects to Reception Hall |
| `f` | **Reception Hall** | 2 doors | 2,926 | Grand southern foyer; links Trophy, Library & Taxidermy |
| `g` | **Library** | 3 doors | 2,381 | West reading hall; power switch candidate & west Ballroom gate |
| `h` | **Garden** | 2 doors | 2,856 | Northern courtyard; links Dining, Library & Master Bedroom |
| `i` | **Taxidermy Room** | 3 doors | 2,284 | SW gallery; power switch candidate & entry to Alchemy tunnel |
| `j` | **Master Bedroom** | 3 doors | 2,195 | NW suite; power switch candidate |
| `k` | **Alchemy Lab** | 4 doors | 1,174 | Far-west dead-end circular tower; 2 strong armor pieces, 2 perks & Rota Fortunae |

---

## 3. Doors & Ballroom gates

### Buyable doors (11)
- Doors are **5 tiles wide** and stay **open permanently** once purchased.
- Every door can be opened from **either side** (for example, opening `Garden ↔ Dining Room` from the Garden side if you looped around the south wing).
- Opening **any** door connected to a locked room **unlocks that room** (its barricades become eligible to spawn and the room lights up on the full map).
- Doors use **tiered prices**: Tier 0 **500**, Tier 1 **675**, Tier 2 **875**, Tier 3 **1,175** (`11-economy.md` §4.1). The map file stores only each door's **tier** (map editor: *Price tier*); the prices live in `balance.py`, so hot reload changes them:

| Tier | Doors | Count |
|---|---|---:|
| **Tier 0** *(cheapest)* | Dining Room ↔ Kitchen | 1 |
| **Tier 1** *(standard)* | Music Room ↔ Dining Room, Music Room ↔ Trophy Room, Dining Room ↔ Garden, Trophy Room ↔ Reception Hall | 4 |
| **Tier 2** *(deep / power wing)* | Garden ↔ Library, Reception Hall ↔ Library, Garden ↔ Master Bedroom, Master Bedroom ↔ Taxidermy Room, Reception Hall ↔ Taxidermy Room | 5 |
| **Tier 3** *(most expensive)* | Taxidermy Room ↔ Alchemy Lab | 1 |

### Ballroom gates (2)
- Located at **Music Room ↔ Ballroom** and **Library ↔ Ballroom** (both **7 tiles wide**).
- Cannot be bought with coins. At **Round 10** the **Music Room** gate opens; both close behind the player during the boss fight and reopen when the boss dies.
- The **Library** gate opens only once the **Round 10 boss is dead** and the Library is unlocked (bought through another door), so Round 10 never gives a free room or a second way into the boss fight. Details → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §9.
- In the map file each gate has an **`opens`** rule (map editor: *Opens*): `round_10` (Music Room gate) or `after_boss` (Library gate: boss dead **and** both rooms it connects unlocked).

---

## 4. Barricades & spawn rules

### Layout & counts
The map has **33 barricades** across all 11 rooms (widths 2, 3, or 4). Larger rooms generally have more barricades and/or wider plank totals; **Kitchen** and **Alchemy Lab** have 2 each.

| Room | Barricades | Widths | Total plank tiles | Total planks |
|---|---:|---|---:|---:|
| Music Room *(start)* | 3 | `3, 3, 2` | 8 | 16 |
| Ballroom | 3 | `4, 4, 3` | 11 | 22 |
| Dining Room | 3 | `4, 4, 2` | 10 | 20 |
| Kitchen | 2 | `3, 3` | 6 | 12 |
| Trophy Room | 3 | `4, 3, 2` | 9 | 18 |
| Reception Hall | 3 | `4, 4, 4` | 12 | 24 |
| Library | 3 | `3, 3, 3` | 9 | 18 |
| Garden | 4 | `4, 3, 3, 2` | 12 | 24 |
| Taxidermy Room | 4 | `3, 3, 2, 2` | 10 | 20 |
| Master Bedroom | 3 | `3, 3, 3` | 9 | 18 |
| Alchemy Lab | 2 | `3, 3` | 6 | 12 |

### Plank & traversal rules
- Every barricade starts **fully planked** at match start *(default)*. Broken planks **stay broken between rounds** until repaired.
- Each tile of width holds **2 planks** (2-wide = 4 planks, 3-wide = 6 planks, 4-wide = 8 planks).
- Creatures spawn inside the 2-tile-deep closet behind the wall, break planks **one at a time, tile by tile**, and need a **2-tile-wide clear opening** (4 broken planks on two adjacent tiles) to step out.
- **Width effect:** a **4-wide** barricade lets **2 creatures** break and climb through **side by side**; 2-wide and 3-wide barricades let 1 creature through at a time.
- Once a creature exits a barricade, it drops down a step and can **never go back inside**.
- **Combat through gaps:** guns **cannot shoot** through barricades in either direction. **Melee** (knife / melee weapons) **can** reach in to hit and knock back creatures still inside.

### Repairing
- Hold **E** near a broken barricade to lock onto it.
- After **`BARRICADE_REPAIR_WINDUP` (1.5 s)**, repairs **1 plank every `BARRICADE_REPAIR_INTERVAL` (0.8 s)** and awards coins per completed plank.
- You can **move and shoot** while repairing. Leaving range stops the repair while **keeping current plank progress**.
- **Blocked while occupied:** you cannot repair if **any creature is currently inside** that barricade's closet.
- **No per-round cap** on repair coins.

### Active spawn rule
A barricade is eligible to spawn creatures when its **walking distance** from the player is ≤ **`SPAWN_PATH_RADIUS`** (60 tiles).
- Walking distance = the ground flow field's BFS distance to the barricade's **front tiles** (the floor tiles just outside its plank row; a 4-wide barricade has 4). The **smallest** one counts. Closed doors block the flow field, so barricades in locked rooms are never reachable (the "room is unlocked" rule comes for free), and spawns never leak through walls.
- **Fallback:** if none is eligible, the **`SPAWN_FALLBACK_COUNT`** (3) closest **reachable** barricades are used, so rounds never stall.
- Which eligible barricades each wave uses (3 closest always + up to 3 random, 6 max) and how creatures are dealt → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §3.
- Barricades can spawn regardless of whether their planks are intact or already broken *(default)*.
- **Stragglers:** enemies never despawn; distant enemies keep following the flow field toward the player.

---

## 5. Obstacles & collision rules

Two obstacle tile types exist in the grid:

| Tile | Type | Walking | Bullets | Player & enemy melee | Examples |
|---|---|---|---|---|---|
| `O` | **Solid (tall)** | Blocked | **Blocked** | **Blocked** | Pillars, bookshelves, statues, pianos, wardrobes, ovens, specimen pedestals |
| `+` | **Low (waist-high)** | Blocked | **Passes over** | **Blocked** | Tables, benches, hedges, glass cases, fountain basin, bed mattress, desks |

Neither the player nor enemies can land melee attacks across a `+` obstacle—they must move around it. Only projectiles pass over `+`.

---

## 6. Placement of stations, machines, chests, power & clues

All positions are authored directly in `maps/mansion_final.json`.

### Overview by room

| Room | Lucky Chest | Power Switch candidate | Clue Note spots | Perk Stations | Armor Stations (fixed) | Special Machine |
|---|:---:|:---:|---:|---:|---|---|
| **Music Room** *(start)* | ✅ *(start pool)* | — | 14 | 1 | Weak Chestplate | — |
| **Ballroom** | — | — | — | — | — | **Specialis Machine** |
| **Dining Room** | ✅ *(start pool)* | — | 13 | 1 | Weak Helmet *(or Boots)* | — |
| **Kitchen** | — | — | — | — | — | **Upgrade Machine** |
| **Trophy Room** | ✅ *(start pool)* | — | 8 | 1 | Weak Boots *(or Helmet)* | — |
| **Reception Hall** | ✅ | — | — | 2 | Weak Leggings | — |
| **Library** | — | ✅ | — | 2 | — | — |
| **Garden** | ✅ | — | — | 2 | — | — |
| **Taxidermy Room** | ✅ | ✅ | — | 1 | Strong Helmet | — |
| **Master Bedroom** | ✅ | ✅ | — | 1 | Strong Boots | — |
| **Alchemy Lab** | — | — | — | 2 | Strong Chestplate, Strong Leggings | **Rota Fortunae** |
| **Total** | **7** | **3** | **35** | **13** | **8** | **3** |

### Lucky Chests (7 spots)
- Only **1 chest is active** at a time; the other 6 are locked (interacting with a locked chest tells you which room holds the active one).
- **Match start:** the first active chest is chosen **at random** among **Music Room**, **Dining Room**, or **Trophy Room** (independent of the clue note rule).
- After **`LUCKY_CHEST_USES_BEFORE_MOVE` (3)** rolls, active status moves to a chest in **another room**. The **first move** only goes to a room at most 1 locked door away; later moves are fully random (locked rooms allowed). Details → [`06-lucky-chest.md`](06-lucky-chest.md) §5.

### Power Switch (3 candidate rooms)
- Candidate rooms: **Library**, **Taxidermy Room**, and **Master Bedroom** (all 3 doors away from start).
- At match start, **1** of the 3 rooms is chosen at random to hold the real power switch.
- The **2 unchosen spots** render as **empty floor** (nothing drawn or interactable).

### Clue Notes (35 spots → 1 active note per match)
- Exactly **1 clue note** spawns per match, pointing to that match's active power switch room.
- **Placement rule:**
  1. Roll against **`CLUE_START_ROOM_CHANCE` (0.33 = 33% Music Room / 67% second opened room)**.
  2. If **Music Room** wins → pick 1 of the 14 Music Room spots at random and place the clue there.
  3. If **second room** wins → roll 1 candidate spot in **Dining Room** (from 13) and 1 in **Trophy Room** (from 8). Whichever of those two rooms the player unlocks **first** keeps its clue note, and the clue in the other room **immediately disappears**.
- The note is invisible until the player is within 7 tiles with line of sight, and **E picks it up** (it leaves the floor; the clue stays in a side panel). Details → [`07-power.md`](07-power.md) §3.

### Perk Stations (13 fixed spots)
- Every station has a **fixed perk** assigned to it (not randomized), one per perk.
- Music Room: Quick Fire · Dining Room: Barricadman · Trophy Room: Speed · Reception Hall: Slow Bullets (right), Golden Bullets (left) · Garden: More HP (right), +1 Weapon Slot (left) · Taxidermy Room: Sacrifice of Arms · Library: +1 Perk Slot (top), Bob the Builder? (bottom) · Master Bedroom: Fast Hands · Alchemy Lab: Energy Shield (top), Heaven's TP (bottom).
- Full table with map object ids → [`09-perks.md`](09-perks.md) §5.

### Armor Stations (8 fixed spots)
- One fixed station per piece × tier, with the **Weak set** in early rooms (0–2 doors) and the **Strong set** in deep rooms (3–4 doors):
  - **Weak Helmet** — Dining Room *(interchangeable with Trophy Room's Weak Boots if desired)*
  - **Weak Chestplate** — Music Room
  - **Weak Leggings** — Reception Hall
  - **Weak Boots** — Trophy Room *(interchangeable with Dining Room's Weak Helmet if desired)*
  - **Strong Helmet** — Taxidermy Room
  - **Strong Chestplate** — Alchemy Lab
  - **Strong Leggings** — Alchemy Lab
  - **Strong Boots** — Master Bedroom

### Machines (3 fixed spots, power required)
- **Upgrade Machine:** **Kitchen** (2-door dead end; rewards pushing into the east service wing).
- **Specialis Machine:** **Ballroom** (unlocked at Round 10; rewards surviving the Round 10 boss).
- **Rota Fortunae** (gambling wheel): **Alchemy Lab** (the far dead end; gambling there during a round is risky). Placed in `maps/mansion_final.json` (object id 120). Details → `10-machines.md` §4.

---

## 7. Room interiors & artwork reference

Descriptions of every room's architecture and placed obstacles (`O` = tall/solid, `+` = waist-high/shoot-over) in `maps/mansion_final.txt`, written as a direct reference for future art & prop sprites.

### `a` · Music Room *(Start — curved east acoustic stage)*
- **East stage (NE):** **Grand piano** — tall lacquered piano body (`O`, 5×5) with a low keyboard & bench (`+`, 2×3) on its west side.
- **East stage (SE):** **Standing harp / tall cello cabinet** (`O`, 3×3).
- **South-east:** **Antique gramophone cabinet** (`O`, 3×3).
- **West side:** **Conductor's podium** (`+`, 3×3, NW) and **violin & sheet-music table** (`+`, 6×3, SW).

### `b` · Ballroom *(Central horizontal ellipse — Boss Arena)*
- **Four corners of dance floor:** **4 grand marble colonnade pillars** (`O`, 4×4 each) framing a huge open central floor for boss movement.
- **North & south arcs:** **2 long champagne / refreshment banquet credenzas** (`+`, 11×2 each).

### `c` · Dining Room *(NE banquet hall with flared south corridor)*
- **Center:** **Massive royal banquet dining table** (`+`, 28×5) set with silverware and candelabras—shoot across while kiting around.
- **North-west & north-east:** **2 tall mahogany china cabinets / hutch sideboards** (`O`, 6×2 each).

### `d` · Kitchen *(East service wing with curved eastern hearth bay)*
- **Center (staggered):** **2 chef's galley prep counters & copper-pot tables** (`+`, 8×3 upper-west and `+`, 8×3 lower-east) forming an S-curve walkway.
- **South-west corner:** **Heavy cast-iron range & chimney hood** (`O`, 4×4).

### `e` · Trophy Room *(SE gallery with east trophy bay & flared north corridor)*
- **Centerline (west & east):** **2 tall suits of knight armor / hunting trophy statues** on marble plinths (`O`, 4×4 each).
- **East trophy bay:** **Grand gilded honor monolith / prized trophy pedestal** (`O`, 3×4).
- **Four gallery flanks (NW, NE, SW, SE):** **4 waist-high glass trophy & relic display cases** (`+`, 6×2 each).

### `f` · Reception Hall *(Grand terraced southern entrance foyer)*
- **Center-south:** **Grand concierge / reception check-in desk** (`+`, 14×3) facing the front entrance porch.
- **Upper gallery:** **4 symmetrical marble promenade columns** (`O`, 3×3 each) lining the red-carpet hall.
- **Stepped southern wings (SW & SE):** **2 low velvet waiting sofas / luggage benches** (`+`, 6×2 each).

### `g` · Library *(Tall west reading hall with chamfered west bay)*
- **North & south halves:** **4 floor-to-ceiling oak bookshelf stacks** (`O`, 3×10 each) in parallel aisles, leaving a clear central east–west avenue into the Ballroom gate.
- **West reading bay:** **Long oak scholar's study table** (`+`, 4×11).

### `h` · Garden *(Northern courtyard with semicircular north gazebo & Ballroom-hugging south curve)*
- **Center:** **Carved stone fountain** — octagonal waist-high water basin (`+`, 14×6) surrounding a **central stone statue spout** (`O`, 4×2).
- **East & west garden paths:** **4 trimmed waist-high boxwood hedge rows** (`+`, 10×2 each).
- **North gazebo entrance:** **2 tall stone gazebo columns / cypress topiaries** (`O`, 3×3 each) flanking the approach to the north alcove.

### `i` · Taxidermy Room *(SW stepped gallery with flared north corridor & secret Alchemy tunnel)*
- **Center:** **Giant mounted grizzly bear / stag centerpiece diorama** on a timber pedestal (`O`, 6×5).
- **South-west & south-east:** **2 taxidermist's prep workbenches / low specimen glass tables** (`+`, 7×2 each).
- **North-west:** **Low specimen preparation rack / crate bench** (`+`, 2×6).

### `j` · Master Bedroom *(NW private suite with semicircular corner turret & flared south corridor)*
- **West-center:** **West-facing four-poster canopy bed** — tall carved mahogany headboard (`O`, 2×9) with a wide plush mattress (`+`, 7×9).
- **East side:** **Tall ornate dressing armoire / parlor privacy screen** (`O`, 3×7).
- **NW semicircular turret:** **Plush reading armchair** (`+`, 3×3) and **round parlor tea / vanity table** (`+`, 3×3).

### `k` · Alchemy Lab *(Secluded circular ritual tower past the narrow 3-wide Z-dogleg tunnel)*
- **Center:** **Alchemist's potion-brewing workbench** (`+`, 4×6).
- **Ritual triangle (NW, SW, East-center):** **3 tall copper distillation columns / arcane crystal monoliths** (`O`, 3×3 each).

---

## 8. Minimap & full map (`Tab`)

### Corner minimap
- **Square**, top-right corner, centered on the player, **north-up (never rotates)**.
- Player shown as an **arrow** pointing in the aim direction.
- Current **room name** displayed underneath.
- **No enemies** are shown.
- **Doors, gates, and barricades are not drawn as icons** on the minimap.

### Full map overlay (Hold `Tab`)
- Semi-transparent overlay showing the whole mansion; **the game does not pause**.
- All **11 rooms** are visible and **named from the start** (so power clues make sense immediately).
- **Locked rooms** are **grayed out**; unlocked rooms show in full color/brightness.
- **Symbol discovery ("seen"):** icons for **lucky chests**, **perk stations**, **armor stations**, **machines**, and the **power switch** appear on both the minimap and full map **once the object has come onto the player's screen (camera view) inside a room the player can see** (`12-hud-menus-visuals.md` §A7). An object in a dark room on screen (e.g. a locked room behind a closed door, or a room next door across the empty space) is **not** seen yet, so the minimap never gives away the power switch. Exception: a moving lucky chest shows its icon right away (`06-lucky-chest.md` §5).

---

## 9. Lighting & power state

- Matches start with **power off** (dimmer mansion lighting).
- Activating the power switch visibly **brightens the map** and enables perk stations, the Upgrade Machine, and the Specialis Machine. Exact lighting style → visuals doc (`12-hud-menus-visuals.md`).

---

## 10. Balance values

All in `balance.py` → `MAP` / `BARRICADES` / `SPAWN` sections.

| Name | Start value | Meaning |
|---|---|---|
| `SCREEN_TILES` | `(64, 36)` | Visible tile grid on the 16:9 internal surface |
| `DOOR_PRICE_TIER_0` | 500 | Kitchen door price |
| `DOOR_PRICE_TIER_1` | 675 | Dining, Trophy, Garden, Reception outer-ring doors |
| `DOOR_PRICE_TIER_2` | 875 | Doors into Library, Master Bedroom, Taxidermy Room |
| `DOOR_PRICE_TIER_3` | 1,175 | Alchemy Lab door price |
| `BARRICADE_PLANKS_PER_TILE` | 2 | Planks per tile of barricade width |
| `BARRICADE_REPAIR_WINDUP` | 1.5 s | Hold-E wind-up before the first plank is repaired |
| `BARRICADE_REPAIR_INTERVAL` | 0.8 s | Time between each repaired plank |
| `BARRICADE_REPAIR_COINS` | 15 | Coins earned per repaired plank (`11-economy.md`) |
| `SPAWN_PATH_RADIUS` | 60 tiles | Max walking distance from the player for a barricade to spawn |
| `SPAWN_FALLBACK_COUNT` | 3 | Closest reachable barricades used if none is eligible |

Other spawn values (`SPAWN_CORE_COUNT`, `SPAWN_MAX_BARRICADES`, `SPAWN_CLOSE_BONUS`, `MAX_ALIVE`) → [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §11.
| `CLUE_START_ROOM_CHANCE` | 0.33 | Chance (33%) the clue spawns in Music Room instead of the 2nd opened room |
| `LUCKY_CHEST_USES_BEFORE_MOVE` | 3 | Uses before the active chest moves to another room |

---

## 11. Open questions / deferred items

- **Exact Dining vs. Trophy weak armor assignment** (Helmet vs. Boots — currently Dining = Weak Helmet, Trophy = Weak Boots, easy to swap in `mansion_final.json`).
