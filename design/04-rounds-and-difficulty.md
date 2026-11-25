# Mortui — 04 · Rounds & Difficulty

> Covers: round flow, waves, how spawns pick and fill barricades, hidden HP / damage scaling, Easy vs Hard, Energy Shield count, Max Ammo, the round template used in `balance.py`, and Round 1.
> Creatures and their base stats → [`03-enemies.md`](03-enemies.md). Barricades and the map → [`02-map-and-rooms.md`](02-map-and-rooms.md) §4. Bosses → §9.
> Every number is a **balance value** in `balance.py` → `ROUNDS` / `SPAWN` / `SCALING` sections. *(default)* = small detail filled in for completeness; change freely. Rounds 2–20 are written by the designer (draft: [`04-rounds-list.py`](04-rounds-list.py)).

---

## 1. Round flow

```
match start ─ 3 s grace ─► Round 1: wave 1 … wave N ─► all creatures dead ─► 10 s break ─► Round 2 …
```

- **Grace at match start:** `ROUND_START_DELAY` = **3 s** before Round 1's first wave.
- **Break between rounds:** `ROUND_BREAK_TIME` = **10 s**, for every round (tune by playtesting).
  - It starts when the round ends. It lines up with regen (first +4 HP after 10 s without damage).
- **A round ends** when every wave has spawned **and** no creature is alive. That includes creatures still inside closets, dropped Baby Zombies and the boss.
  - **Round 20** ends (and the game is won) when the boss dies; everything else dies with it (§9.2).
- **Barricades are not repaired between rounds.** Broken planks stay broken until the player repairs them.
- **Leaving one creature alive** after the last wave is allowed (classic CoD strategy): the next **round** doesn't start until it dies. It doesn't stall waves inside a round: those still start on the timer or the early start (§2).

---

## 2. Waves

Each round is split into **waves**. A round either gives **total counts** that the game splits into waves (normal case), or lists every wave by hand with **`custom_waves`** (special rounds).

### Splitting totals into waves (`counts`)
- `waves` = number of waves. Either one number, or one per difficulty (`{"easy": 3, "hard": 4}`).
- **Each creature type is spread evenly** across the waves. A single Tank lands in the middle wave; 2 Tanks land in waves spread apart (e.g. 2 and 4 of 5).
  - Stride rule: creature `i` of a type with count `c` goes to wave `int((i + 0.5) × W / c)` (0-based).
- **Leftovers go to the last waves**, so rounds build up. Example: 10 zombies over 3 waves = 3, 3, 4.
  - **Wave sizes are fixed first:** total ÷ waves, rounded down; the remainder adds 1 to each of the **last** waves (10 over 3 → 3, 3, 4; 11 over 3 → 3, 4, 4).
  - **Then the stride split is fitted to those sizes.** The stride alone can put the extra creature in the middle (10 over 3 gives 3, 4, 3). While a wave has more creatures than its size, move one creature of that wave's **most common type** to the **latest** wave that has fewer than its size. Moving the most common type keeps rare creatures (a single Tank) where the stride put them. Ties between types: the order in `counts`.

### Hand-written waves (`custom_waves`)
- A list of waves per difficulty. Each wave is a dict of `creature: count`.
- When present it **replaces** `counts` and `waves` (number of waves = length of the list). A round must have **exactly one** of `counts` or `custom_waves`.
- Use it when **order matters**: introducing a new creature in the last wave, themed rush rounds, boss rounds.
- Example → §8.

### When the next wave starts
Whichever comes first:
1. **Timer:** `wave_interval` seconds after the **previous wave started**.
2. **Early start:** the previous waves have **fully spawned** (nothing queued or held back) **and** at most `WAVE_EARLY_THRESHOLD` = **1** creature is alive. The next wave then starts after `WAVE_EARLY_DELAY` = **1.5 s**.

Wave 1 starts at the start of the round.

---

## 3. Spawning

### 3.1 Which barricades can spawn (eligibility)
- **Walking distance**, not straight-line distance. `dist` = the ground flow field's BFS distance from the player to the barricade's **front tiles** (the floor tiles just outside its plank row, one per tile of width). The **smallest** distance counts. It's the plain walking distance in tiles: Bob's wall cost (`09-perks.md` §3.13) changes the creatures' paths, not `dist`.
  - Closed doors are walls in the flow field, so a barricade in a locked room is never reachable. **"Room is unlocked" comes for free.**
  - This stops spawns leaking through walls. Example: standing at the top of the Ballroom never spawns Garden creatures; standing in the Taxidermy Room with its Library and Master Bedroom doors closed never spawns from the Master Bedroom.
- A barricade is **eligible** when `dist ≤ SPAWN_PATH_RADIUS` = **60 walking tiles**.
- **Fallback:** if none is eligible, the `SPAWN_FALLBACK_COUNT` = **3** closest **reachable** barricades are used.
- Barricades can spawn whether their planks are intact or broken *(default)*.
- **Override hook:** the spawner takes an optional `allowed_rooms` set that filters the eligible list (for the Round 10 Ballroom lock-in, §9).

### 3.2 Which barricades a wave uses (selection)
Chosen **again at the start of every wave**, from the player's position at that moment.

1. Sort eligible barricades by `dist` (equal `dist`: lower map object id first, so the order is always the same).
2. **Core:** the `SPAWN_CORE_COUNT` = **3** closest always spawn.
3. **Extra:** up to `SPAWN_MAX_BARRICADES` = **6** in total. The remaining slots (up to 3) are drawn at random, without repeats, from the other eligible barricades.
   - **Slight lean toward closer ones:** weight = `1 + SPAWN_CLOSE_BONUS × (1 − dist / SPAWN_PATH_RADIUS)`, with `SPAWN_CLOSE_BONUS` = **0.5**. The closest is at most **1.5×** as likely as one at the 60-tile edge.
4. **Never more barricades than creatures in the wave.** Number used = `min(SPAWN_MAX_BARRICADES, creatures in wave, eligible barricades)`. With fewer creatures than core slots, the closest ones are used.

In practice the 3 core barricades are almost always the player's room. In dead-end rooms (Kitchen, Alchemy Lab — 2 barricades each) the third one is usually in the next room, so creatures also come through the door.

### 3.3 Spreading creatures (dealing)
0. **Bat packs first:** a wave's Bats and Zigzag Bats are grouped into **packs** of up to `BAT_PACK_SIZE` = **10**, split evenly (20 → 10 + 10, 23 → 8 + 8 + 7). Each pack goes **whole** to one barricade, one pack per barricade, closest first. **More packs than chosen barricades** (e.g. Hard Round 13 in a dead end with only 2 barricades in range): the extra packs go to the chosen barricades again, closest first, and **queue**: a pack starts coming out only after the previous pack at that barricade is out. Inside a pack, bats come out `BAT_PACK_GAP` = **0.15 s** apart instead of `spawn_interval` (closet slots still apply). A swarm comes out of one hole, but a big wave still comes from 2–3 directions.
1. **Shuffle** the wave's other creatures, so a given type doesn't always come from the same barricade.
2. **Deal them like cards:** one per chosen barricade, **closest first**, then another lap if there are more creatures than barricades.
   - Example: 3 creatures, 3 barricades → exactly 1 each. 4 creatures, 3 barricades → the closest gets 2.

### 3.4 Spawn timing at each barricade
- Each barricade has its **own queue**. Creatures dealt to **different barricades** spawn at the **same moment**.
- Two creatures at the **same** barricade spawn at least `spawn_interval` seconds apart (set per round).
- **Closet space:** a closet has 1 slot per tile of width. A normal creature (2-tile opening) takes **2 slots**, a small one (1-tile opening: Bats, Bomb Skeletons, Hound) takes **1**. So a 2-wide holds 1 normal or 2 small, and a 4-wide holds 2 normal. A creature waits in the queue while there isn't room. *(default)*
- **Alive cap:** `MAX_ALIVE` = **26** normal creatures alive at once (closets included). Over the cap, creatures are **held back**.
  - A round can raise or lower it with `max_alive` (swarm rounds, the hardest rounds). Keep it around **≤ 45**: crowd separation must use a tile grid, not a check of every pair, to stay fast in pygame.
  - Held-back creatures are **dealt again when released**, using the barricade selection from that moment, so they don't pop out of a barricade the player left long ago. *(default)*
  - **Dropped Baby Zombies, bosses, the Round 10 brood and mini-blobs always spawn**, even over the cap. They still count as alive, so they hold the others back.
- **Repairing:** a creature spawning into the barricade the player is repairing stops the repair (repair is blocked while a closet is occupied). Plank progress is kept.
- **Stragglers** never despawn (`02-map-and-rooms.md` §4).

---

## 4. Hidden scaling

**Stepped, not smooth:** the multipliers change only at rounds **6, 11 and 16**, so hits-to-kill stay the same for 5 rounds at a time. Each round names its `tier`; the numbers live in one global table:

| Tier | Rounds | Easy HP | Easy damage | Hard HP | Hard damage |
|---|---|---|---|---|---|
| 1 | 1–5 | 1.00 | 1.00 | 1.20 | 1.25 |
| 2 | 6–10 | 1.34 | 1.15 | 1.60 | 1.40 |
| 3 | 11–15 | 1.67 | 1.30 | 2.00 | 1.60 |
| 4 | 16–20 | 2.00 | 1.50 | 2.50 | 1.80 |

### What scales
- **HP:** `max_hp = round(base_hp × hp_mult)`, always a whole number.
  - Avoid tier values where a common creature's HP **exactly equals** a gun's damage (e.g. 1.5× gives a 150 HP Zombie against the 150-damage Sniper). Tiny decimal errors would then decide whether it one-shots. Death check: `hp <= 0`.
- **Damage:** `damage = base_damage × dmg_mult`. Also scales:
  - **Poison tick** (`POISON_TICK_DAMAGE`) and **Hound drain** (`HOUND_DRAIN_DAMAGE`) — otherwise 60% armor makes them pointless late.
  - Splasher splash and Bomb Skeleton explosions (they are the creature's `damage`).
- **Bomb explosion damage to other creatures** (`BOMB_FRIENDLY_DAMAGE`) scales with **`hp_mult`** (as in `03-enemies.md`).
- **Not scaled:** speed, attack ranges, wind-ups, knockback resistance, plank break time, coins per HP (0.5), `armor_pierce`.
- **Bosses** have their own stats (§9).

### Sanity check (Tier 4)
- **Easy, damage ×1.5:** a Zombie needs 4 hits to kill an unarmored player, 9 through full strong armor. A Tank or Bomber needs 3 through full armor.
- **Hard, damage ×1.8:** 2 Bomber blasts just fail to kill a player in full strong armor. **Don't go above ~1.8**, or bursts of normal creatures start killing players unfairly.
- **Pistol hits per Zombie, Easy:** 4 → 6 → 7 → 8 across the tiers. Upgrade trees (`05-weapons.md`) are sized against this table.

---

## 5. Easy vs Hard

- **Same rounds, same creatures, same introduction rounds.** Hard never brings a creature earlier; it just has more of them.
- **Each round has its own Easy and Hard counts.** Guideline: Hard has about **+25–35%** creatures. Not 2×, because count and HP multiply together and ammo is limited before the power is on.
- **HP and damage:** Hard columns of §4.
- **Energy Shields:** each round has an Easy and a Hard **count**. Guideline: Hard a bit higher, and never more than ~40% of the round's eligible creatures. More wrecks the Sniper, Shotgun, Tech Charge and Pulse Cannon.
- **Power tasks:** Hard versions (`08-power-tasks.md`).
- Coins per HP are the same; Hard earns more in total (more creatures, more HP) (`00-general-design.md` §2).

---

## 6. Energy Shield count

- `shield_count` is a **per-round** number (one for Easy, one for Hard): exactly that many creatures get a shield.
- **Who gets them is random.** At round start, pick that many creatures at random among the round's **eligible** directly-spawned creatures (`03-enemies.md` §3: everything except Bats, Zigzag Bats, Bomb Skeletons, Volatile Bombers, the Hound and Baby Zombies — 1-tile creatures never have shields).
- Every playthrough of a round has the same number of shields, so rounds are easy to balance.
- `shield_count` can't be more than the round's eligible creatures (checked at load, §8).
- Dropped Baby Zombies never get a shield. Bosses → §9.

---

## 7. Max Ammo

- On rounds with `"max_ammo": True` (planned: **3, 6, 9, 13, 16, 19**; none on round 11, on purpose), exactly **one** creature carries it.
- **Picking the carrier** at round start, from the round's spawn list:
  - Only creatures in **wave 2 or later** (in a 1-wave round: the second half of it), so it doesn't drop while guns are still full.
  - **Never:** Bats, Zigzag Bats (they die over `+` furniture the player can't reach), Bomb Skeletons, Volatile Bombers (they blow themselves up), dropped Baby Zombies, bosses.
  - A round with `max_ammo` must contain at least one valid carrier (checked at load, §8).
- **Drop:** where the carrier dies.
  - Inside a barricade → on the room-side floor in front of it.
  - On a tile the player can't walk on → the nearest walkable floor tile.
- **On the ground:** `MAX_AMMO_DURATION` = **30 s**, blinking for the last `MAX_AMMO_BLINK_TIME` = **5 s**. The timer keeps running through the break between rounds.
- **Visibility:** a short HUD message ("Max Ammo!") when it drops, and a minimap icon while it's on the floor.
- **Effect** (`01-player-core.md` §7): fills magazine and reserve of every gun, Tech Charge included (back to full charges). The Laser Pistol and Boomerang have no ammo, so it does nothing for them.

---

## 8. Round template

### Global values
```python
# --- ROUNDS ---
ROUND_START_DELAY = 3.0       # s before Round 1's first wave
ROUND_BREAK_TIME = 10.0       # s between rounds
WAVE_EARLY_THRESHOLD = 1      # next wave starts early when alive <= this (and nothing left to spawn)
WAVE_EARLY_DELAY = 1.5        # s pause before that early start
MAX_ALIVE = 26                # normal creatures alive at once (Babies and bosses ignore the cap)

# --- SPAWN ---
SPAWN_PATH_RADIUS = 60        # walking tiles (flow-field distance) for a barricade to be eligible
SPAWN_FALLBACK_COUNT = 3      # closest reachable barricades used if none is eligible
SPAWN_CORE_COUNT = 3          # closest barricades that always spawn
SPAWN_MAX_BARRICADES = 6      # barricades used per wave at most
SPAWN_CLOSE_BONUS = 0.5       # closest barricade is up to 1.5x as likely for the extra slots

# --- MAX AMMO ---
MAX_AMMO_DURATION = 30.0
MAX_AMMO_BLINK_TIME = 5.0

# --- SCALING ---
SCALING_TIERS = {
    1: {"easy": {"hp": 1.00, "dmg": 1.00}, "hard": {"hp": 1.20, "dmg": 1.25}},  # R1-5
    2: {"easy": {"hp": 1.34, "dmg": 1.15}, "hard": {"hp": 1.60, "dmg": 1.40}},  # R6-10
    3: {"easy": {"hp": 1.67, "dmg": 1.30}, "hard": {"hp": 2.00, "dmg": 1.60}},  # R11-15
    4: {"easy": {"hp": 2.00, "dmg": 1.50}, "hard": {"hp": 2.50, "dmg": 1.80}},  # R16-20
}
```

### One round
The real 20 rounds are in [`04-rounds-list.py`](04-rounds-list.py), the **source of truth** for round values (this doc shows the format).
```python
ROUNDS = {
  1: {
    "tier": 1,                     # 1..4 -> SCALING_TIERS
    "waves": 3,                    # or {"easy": 3, "hard": 4}
    "wave_interval": 12.0,         # max s between wave starts
    "spawn_interval": 0.5,         # s between spawns at the SAME barricade
    "shield_count": {"easy": 0, "hard": 0},
    "max_ammo": False,
    "boss": None,                  # None | boss key, e.g. "spider_queen"
    "counts": {"easy": {"zombie": 9}, "hard": {"zombie": 12}},
    # "max_alive": 35,             # optional, overrides MAX_ALIVE for this round
  },
  # 2: {...}, ... 20: {...}
}
```

| Field | Type | Meaning |
|---|---|---|
| `tier` | 1–4 | Row of `SCALING_TIERS` |
| `waves` | int or `{"easy", "hard"}` | Number of waves for `counts` (not used with `custom_waves`) |
| `wave_interval` | seconds | Max time from one wave's start to the next (§2) |
| `spawn_interval` | seconds | Gap between spawns at the same barricade (§3.4) |
| `shield_count` | `{"easy", "hard"}`, whole numbers | Creatures with an Energy Shield (§6) |
| `max_ammo` | bool | One creature carries Max Ammo (§7) |
| `boss` | `None` or boss key | Boss of this round (§9) |
| `boss_waves` | `{"easy": [...], "hard": [...]}` | Boss rounds only: creatures spawned around the boss, one dict per boss phase (§9). The round's `counts` are split over the same phases and come from the barricades. `wave_interval` is `None` (phases follow the boss's HP) |
| `counts` | `{"easy": {...}, "hard": {...}}` | Total creatures per type; leave out types with 0 |
| `custom_waves` | `{"easy": [...], "hard": [...]}` | Hand-written waves instead of `counts` + `waves` |
| `max_alive` | int, optional | Overrides `MAX_ALIVE` for this round (§3.4) |

### `custom_waves` example
```python
  7: {
    "tier": 2,
    "wave_interval": 10.0,
    "spawn_interval": 0.5,
    "shield_count": {"easy": 1, "hard": 2},
    "max_ammo": False,
    "boss": None,
    "custom_waves": {
      "easy": [
        {"zombie": 4},
        {"zombie": 3, "spider": 2},
        {"zombie": 2, "tank": 1},      # the new creature only shows up in the last wave
      ],
      "hard": [
        {"zombie": 5},
        {"zombie": 4, "spider": 3},
        {"zombie": 3, "spider": 1, "tank": 1},
      ],
    },
  },
```
Easy and Hard may have a different number of waves.

### Creature keys
`zombie`, `poison_zombie`, `carrier_zombie`, `baby_zombie`, `spider`, `web_spider`, `translucent_spider`, `tank`, `skeleton`, `splasher`, `bomb_skeleton`, `volatile_bomber`, `bat`, `zigzag_bat`, `hound`.
(`baby_zombie` can be written in rounds like any creature. Babies **dropped** by Carriers are extra and never count in a round's numbers.)

### Checked when `balance.py` loads (and on hot reload)
- All 20 rounds exist.
- Each round has exactly one of `counts` / `custom_waves`. With `counts`, `waves` is present and ≥ 1. With `custom_waves`, there is no `waves` field.
- Every creature key is in the list above (catches typos).
- A `max_ammo` round has at least one valid carrier in wave 2 or later.
- `shield_count` is between 0 and the round's eligible creatures. `tier` is 1–4.
- `"spider_queen"` rounds have `boss_waves` with 4 entries and `waves` = 4. `"bloblous_blob"` rounds have `custom_waves` with 4 waves per difficulty and `wave_interval` = `None`.
- `wave_interval` is `None` only on boss rounds.

---

## 9. Bosses

### Hooks
- `boss` and `boss_waves` fields in the round template (§8). Bosses ignore `MAX_ALIVE`, never carry the round's Max Ammo, and don't use barricades.
- `allowed_rooms` filter on spawn eligibility (§3.1).
- One `is_round_complete()` check: Round 20 is complete when the boss dies (§9.2).

### 9.1 Round 10 — the spider boss (`"spider_queen"`, working name)

A big **spider-like** creature with its own look (not just a scaled-up Spider). Its brood are the 3 spider types.

**Start**
- Message along the lines of *"The gates have fallen. The Ballroom awaits."* No arrows or markers *(for now)*.
- Only the **Music Room ↔ Ballroom** gate opens.
- **Nothing spawns until the player enters.** The round simply waits (stalling earns nothing).

**Lock-in**
- When the player is `BOSS_LOCKIN_DEPTH` = **3 tiles** inside the Ballroom floor, **both gates close** and the fight starts (phase 1).
- **Entrance:** the queen drops from the ceiling on a thread. This is the phase 1 summon, so she is invulnerable for those 2 s.
- Barricade spawns are limited to the Ballroom (`allowed_rooms = {"b"}`, its 3 barricades).

**Phases** (4, at **100 / 75 / 50 / 25%** HP)
- Each phase spawns:
  - its **brood** around the boss (`boss_waves[phase]`), and
  - that phase's share of the round's `counts` from the Ballroom barricades (split like normal waves, §2).
- Phase 1 starts at lock-in. The others start when the boss's HP reaches their line.
- **HP lock:** damage can't take the boss below the next phase line until that phase has started, so phases can't be skipped or stacked.
- **Summon:** when a phase starts, the boss is **invulnerable for `BOSS_PHASE_INVULN` = 2 s** while it summons (roar, egg sacs).
- `wave_interval` is `None`: phases follow HP only.

**Brood spawn spots**
- Walkable Ballroom floor only (no walls, obstacles or closets).
- **3–8 tiles from the boss** and **at least 5 tiles from the player**, at least 2 tiles apart. If the boss is cornered, the ring grows up to 12 tiles.
- An egg sac bursts for **~1 s** before each spider becomes active.
- The brood **ignores `MAX_ALIVE`**; barricade creatures still obey it.

**Max Ammo**
- When **phase 3 (50%)** starts, the boss drops **one Max Ammo** at its position (nearest walkable tile). Normal pickup rules (§7).
- This is separate from the round's `max_ammo` flag, which stays `False`.

**Boss dies**
- The **Music Room gate opens**. The Library gate opens only if the Library is unlocked; otherwise it opens when the Library is bought later. No free room.
- **The brood does not die with it.** Everything already triggered keeps spawning and must be killed. The round ends when every creature is dead (§1).

**Body & combat**
- Collision **~2.5 tiles** wide even if the art is bigger, so it doesn't wedge between the 4×4 pillars.
- Ground only: it walks around waist-high `+` furniture like other ground creatures.
- High **knockback resistance**. **No melee weapon can cancel her attacks**, and she's immune to stuns (`05-weapons.md` §2).
- **Specialis machine** works during the fight if the power is on *(default)*. Dragon's Wrath doesn't hurt the boss.

**After Round 10**
- **Spiders never spawn again** (Spider, Web Spider, Translucent Spider): the brood dies with its queen. Rounds 11–20 use **`baby_zombie`** in their role.

**Attacks & behavior** (the same in every phase)

| Attack | How it works | Damage (Easy) |
|---|---|---|
| **Web shot** | Ranged. Aimed where the player is at release (dodge by strafing, like Skeleton shots). Range ~10 tiles, one shot every ~1.5 s. On a hit it **slows the player 30% for 2 s**. Where it lands it leaves a **web patch** (same as the Web Spider's webs). The slows don't stack: the strongest one counts | 3 |
| **Bite** | Melee, **quick**: ~0.25 s windup, like a spider bite (normal dodge rule, `MELEE_HIT_LENIENCY`) | 6 |

- **Ranged mode** while **3 or more** of her brood are alive: she keeps **~6–9 tiles** away, strafes and shoots.
- **Melee mode** when **fewer than 3** brood are alive: she chases the player and bites.
- **No safe hugging:** if the player is within **~2.5 tiles**, she bites even in ranged mode.
- Only her brood counts for the mode, not barricade creatures.

**Stats**

| | Easy | Hard |
|---|---|---|
| HP | **4 000** | **5 000** |
| Web shot / Bite | 3 / 6 | ×1.2 *(default)* |
| Speed | 1.2× walk (like the Web Spider: faster than walking, slower than sprint) | same |
| Coin multiplier | 1.0 (kept, `11-economy.md`) | same |

- Boss stats are fixed per difficulty; they don't use `SCALING_TIERS`.
- No Energy Shield.
- Round 10 total ≈ 9.8k HP on Easy (13.9k Hard) with brood and barricade creatures, about 2.3× Round 9. Each phase is 1 000 HP of boss on Easy.

**Still to design:** look (art step).

### 9.2 Round 20 — the blob (`"bloblous_blob"`)

A big blob that **hunts the player around the mansion**. No lock-in: the player can run, and normal creatures keep coming from the barricades.

**Spawn**
- 2–3 hand-placed **boss spots** per room (map editor object **Boss spot**, key X). The game picks one at random in the **player's room or a room one door away**, only in unlocked rooms, at least `BLOB_SPAWN_MIN_DIST` = **10 walking tiles** from the player. If none fits, the closest spot that is far enough.
- It oozes up from the floor for **~2 s** (invulnerable) *(default)*.

**Win rule**
- **Killing the blob wins the game.** Every other creature (barricade creatures, mini-blobs) dies with it. Barricade creatures can be ignored.
- Win screen → later.

**Barricade waves**
- Round 20 uses `custom_waves` with **4 waves**, started by **boss events** instead of a timer (`wave_interval` = `None`):
  1. the blob appears,
  2. split 1 (75%),
  3. the fuse after split 1,
  4. split 2.
- If the blob dies first, the remaining waves never come.

**Body & movement**
- Ground only, follows the ground flow field, **unlocked rooms only**. Speed about a Zombie's (`0.75×`) *(default)*.
- Collision **2.5 tiles** wide (`BLOB_COLLISION_SIZE`); the sprite is drawn bigger. So it never snags in 3-wide passages (the Alchemy Lab dogleg) or 5-wide doors.
- High knockback resistance. **No melee weapon can cancel its attacks**, and it's immune to stuns. No shield, no Max Ammo drop.

**Mode 1 — attacks**

| Attack | When | How it works | Damage (Easy) |
|---|---|---|---|
| **Explosion** | Player within **4 tiles** | A ring shows on the floor, then a blob burst around the boss, radius ~3.5 tiles *(default)*. Windup **≥ 1.1 s**, so sprinting out after a pull works | 20 |
| **Line** | **4–12 tiles**, line of sight | Aimed where the player is at release (dodge by strafing, like Skeleton shots). A thick line grows up to **12 tiles** or until a wall / solid obstacle, passes over `+`, stays **~1.5 s**, then pulls back. Touching it hurts, and it hits again every **0.5 s** while you stay in it (`BLOB_LINE_HIT_INTERVAL`), so up to 3 hits per line | 25 |
| **Pull** | Out of sight, or farther than 12 tiles but within reach | About **0.6 s** warning (the blob tenses, sound). A thin tendril follows the **walking path** around walls, faster than sprint, up to **35 tiles** of path. Drags the player along that path to **~2.5 tiles** from the boss | 5 |
| *(walk)* | Farther than the pull can reach | Walks toward the player | – |

- **Parrying the pull:** a melee swing (any melee weapon) whose arc touches the tendril tip in the last **~0.3 s** before it reaches the player cuts it. Swinging too early puts the melee on cooldown, and the pull lands.
- Each attack has its own cooldown, and the blob **never uses the same attack 3 times in a row**. Pull cooldown ~8 s *(default)*.
- **Fallbacks, so it never freezes:** if that rule blocks the Line, it uses the **Pull** instead (when the Pull is ready). If **no attack is allowed** (on cooldown or blocked), it **walks toward the player**. Walking isn't an attack.
- While being pulled the player can't move but can shoot *(default)*.
- All attacks only hurt the player.

**Mode 2 — the split**
- **Split 1** at **75%** HP. The HP lock from §9.1 applies: it can't drop below 75% before splitting.
- **Split 2** at **25%** HP, but only after at least `BLOB_MIN_MODE1_TIME` = **10 s** of mode 1 since the last fuse. If it fused back already below 25%, it splits when those 10 s are up. So the two splits never happen back to back.
- **Splitting:** the blob is invulnerable for **2 s**, then bursts into **16 mini-blobs**. Each has `HP at the split ÷ 16`.
- The mode lasts `BLOB_SPLIT_TIME` = **20 s**. Then the survivors crawl back to where it split for up to **3 s** (still killable: a last chance), then fuse. Fusing takes **2 s** (invulnerable). Back to mode 1.
- **Fused HP = alive mini-blobs ÷ 16 × HP at the split.** Damage on a mini-blob that doesn't die is lost. Only kills count.
- **Every mini-blob dies → the blob dies** (the player wins).
- **Health bar** during the split shows the HP it will come back with, dropping one step per kill.
- Mini-blobs ignore `MAX_ALIVE`, never have shields, don't use barricades, and are ground creatures.

| Mini-blob | Count | Attack | Range | Damage (Easy) |
|---|---|---|---|---|
| **Hopper** | 8 | Jump | ~1.5 tiles | 7 |
| **Leaper** | 5 | Jump | ~3.5 tiles | 5 |
| **Tendril** | 3 | Pulls itself to the player with a tendril, then hits | **7 tiles** | 3 |

- Each type has its own look, so players learn them. Long windup (~0.7 s), long cooldown (2–3 s) *(default)*.
- Longer range → less damage, because it's harder to avoid.

**Stats**

| | Easy | Hard |
|---|---|---|
| HP | **18 500** | **23 000** |
| Line / Explosion / Pull | 25 / 20 / 5 | ×1.2 *(default)* |
| Hopper / Leaper / Tendril | 7 / 5 / 3 | ×1.2 *(default)* |

- Boss stats are fixed per difficulty; they don't use `SCALING_TIERS`.
- Mini-blob HP: split 1 = ~867 each on Easy / ~1,078 Hard (about 1.4 Tier 4 Tanks); split 2 = ~289 / ~359 (about 1.4 Tier 4 Zombies).
- **Skipping split 2 is allowed.** Split 2 has no HP lock, so a player who kills most mini-blobs in split 1 and has strong burst damage can kill the blob in the 10 s before split 2. That's a reward for very good play. The HP was raised from 14,000 / 17,500 so that it really takes that.

**Still to design:** look, exact speeds and windups, win screen.

---

## 10. Round 1 (reference round)

| | Easy | Hard |
|---|---|---|
| Creatures | 9 Zombies | 12 Zombies |
| Waves | 3 × 3 | 3 × 4 |
| Per wave in the Music Room (3 barricades) | 1 per barricade | 1 per barricade, the closest gets 2 |
| HP / damage | ×1.00 / ×1.00 (Zombie 100 HP, 4 dmg) | ×1.20 / ×1.25 (Zombie 120 HP, 5 dmg) |
| Pistol hits per Zombie | 4 | 5 |

- `wave_interval` 12 s, `spawn_interval` 0.5 s, no shields, no Max Ammo, no boss.
- A Zombie needs 4 planks × 1.2 s ≈ 5 s to get out, so each wave arrives roughly as the previous one reaches the player. Later waves reuse the barricades the first wave already broke and walk straight out, unless the player repaired them in between. Round 1 teaches that repairing matters.

---

## 11. Balance values

| Name | Start value | Meaning |
|---|---|---|
| `ROUND_START_DELAY` | 3.0 s | Grace before Round 1 |
| `ROUND_BREAK_TIME` | 10.0 s | Break between rounds |
| `WAVE_EARLY_THRESHOLD` | 1 | Alive creatures at or below which the next wave starts early |
| `WAVE_EARLY_DELAY` | 1.5 s | Pause before an early wave |
| `MAX_ALIVE` | 26 | Normal creatures alive at once |
| `SPAWN_PATH_RADIUS` | 60 tiles | Walking distance for a barricade to be eligible |
| `SPAWN_FALLBACK_COUNT` | 3 | Closest reachable barricades if none is eligible |
| `SPAWN_CORE_COUNT` | 3 | Closest barricades that always spawn |
| `SPAWN_MAX_BARRICADES` | 6 | Barricades used per wave at most |
| `SPAWN_CLOSE_BONUS` | 0.5 | Lean toward closer barricades for the extra slots |
| `MAX_AMMO_DURATION` | 30.0 s | Max Ammo lifetime on the ground |
| `MAX_AMMO_BLINK_TIME` | 5.0 s | Blinks during the last N seconds |
| `SCALING_TIERS` | §4 table | HP / damage multipliers per tier and difficulty |
| `ROUNDS` | §8 | The 20 rounds |
| `BOSS_LOCKIN_DEPTH` | 3 tiles | How far into the Ballroom the player must be for the Round 10 lock-in |
| `BOSS_PHASE_INVULN` | 2.0 s | Boss invulnerability while summoning a phase |
| `BROOD_SPAWN_DIST` | 3–8 tiles (up to 12) | Brood distance from the boss |
| `BROOD_MIN_PLAYER_DIST` | 5 tiles | Brood never spawns closer than this to the player |
| `BROOD_SPAWN_GAP` | 2 tiles | Minimum distance between brood spawns |
| `BROOD_TELEGRAPH` | 1.0 s | Egg sac burst before a brood spider becomes active |
| `BAT_PACK_SIZE` | 10 | Max bats in one pack (§3.3) |
| `BAT_PACK_GAP` | 0.15 s | Gap between bats of a pack at their barricade |
| `BLOB_SPAWN_MIN_DIST` | 10 tiles | Round 20 boss spawns at least this far (walking) from the player |
| `BLOB_PULL_RANGE` | 35 tiles | Max path length of the pull tendril |
| `BLOB_LINE_HIT_INTERVAL` | 0.5 s | While touching the line, time between its hits |
| `BLOB_COLLISION_SIZE` | 2.5 tiles | Collision width (sprite is bigger) |
| `BLOB_PULL_TO` | 2.5 tiles | Distance from the boss the pull leaves the player at |
| `BLOB_PARRY_WINDOW` | 0.3 s | Melee swing window that cuts the pull |
| `BLOB_SPLIT_COUNT` | 16 (8 / 5 / 3) | Mini-blobs per split (Hopper / Leaper / Tendril) |
| `BLOB_SPLIT_TIME` | 20 s | Length of a split |
| `BLOB_FUSE_CRAWL` | 3 s | Max time survivors crawl back before fusing |
| `BLOB_MIN_MODE1_TIME` | 10 s | Mode 1 time after a fuse before the next split |

---

## 12. Open questions

- Boss looks (art step). Round 20: exact speeds and windups, win screen.
- Boss coin multiplier stays 1.0 (`11-economy.md`): the Round 10 boss pays about 2,000 on Easy.
- Rounds 2–20: written by the designer; check-in after Round 10.
- Coins per round: computed by a script from this round list (`11-economy.md` §2). Re-run it when rounds change.
