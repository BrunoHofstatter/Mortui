# Mortui — 04 · Rounds & Difficulty

> Covers: round flow, waves, how spawns pick and fill barricades, hidden HP / damage scaling, Easy vs Hard, Energy Shield count, Max Ammo, the round template used in `balance.py`, and Round 1.
> Creatures and their base stats → [`03-enemies.md`](03-enemies.md). Barricades and the map → [`02-map-and-rooms.md`](02-map-and-rooms.md) §4. Bosses → §9 (not designed yet).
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
  - Round 20's win rule is still open (§9).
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
  - Rule for leftovers: after the stride split, if wave sizes differ by more than 1, move creatures from the earliest big waves to the latest small ones. *(default)*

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
- **Walking distance**, not straight-line distance. `dist` = the ground flow field's BFS distance from the player to the barricade's **front tile** (the floor tile just outside its plank row).
  - Closed doors are walls in the flow field, so a barricade in a locked room is never reachable. **"Room is unlocked" comes for free.**
  - This stops spawns leaking through walls. Example: standing at the top of the Ballroom never spawns Garden creatures; standing in the Taxidermy Room with its Library and Master Bedroom doors closed never spawns from the Master Bedroom.
- A barricade is **eligible** when `dist ≤ SPAWN_PATH_RADIUS` = **60 walking tiles**.
- **Fallback:** if none is eligible, the `SPAWN_FALLBACK_COUNT` = **3** closest **reachable** barricades are used.
- Barricades can spawn whether their planks are intact or broken *(default)*.
- **Override hook:** the spawner takes an optional `allowed_rooms` set that filters the eligible list (for the Round 10 Ballroom lock-in, §9).

### 3.2 Which barricades a wave uses (selection)
Chosen **again at the start of every wave**, from the player's position at that moment.

1. Sort eligible barricades by `dist`.
2. **Core:** the `SPAWN_CORE_COUNT` = **3** closest always spawn.
3. **Extra:** up to `SPAWN_MAX_BARRICADES` = **6** in total. The remaining slots (up to 3) are drawn at random, without repeats, from the other eligible barricades.
   - **Slight lean toward closer ones:** weight = `1 + SPAWN_CLOSE_BONUS × (1 − dist / SPAWN_PATH_RADIUS)`, with `SPAWN_CLOSE_BONUS` = **0.5**. The closest is at most **1.5×** as likely as one at the 60-tile edge.
4. **Never more barricades than creatures in the wave.** Number used = `min(SPAWN_MAX_BARRICADES, creatures in wave, eligible barricades)`. With fewer creatures than core slots, the closest ones are used.

In practice the 3 core barricades are almost always the player's room. In dead-end rooms (Kitchen, Alchemy Lab — 2 barricades each) the third one is usually in the next room, so creatures also come through the door.

### 3.3 Spreading creatures (dealing)
1. **Shuffle** the wave's creatures, so a given type doesn't always come from the same barricade.
2. **Deal them like cards:** one per chosen barricade, **closest first**, then another lap if there are more creatures than barricades.
   - Example: 3 creatures, 3 barricades → exactly 1 each. 4 creatures, 3 barricades → the closest gets 2.

### 3.4 Spawn timing at each barricade
- Each barricade has its **own queue**. Creatures dealt to **different barricades** spawn at the **same moment**.
- Two creatures at the **same** barricade spawn at least `spawn_interval` seconds apart (set per round).
- **Closet space:** a closet has 1 slot per tile of width. A normal creature (2-tile opening) takes **2 slots**, a small one (1-tile opening: Bats, Bomb Skeletons, Hound) takes **1**. So a 2-wide holds 1 normal or 2 small, and a 4-wide holds 2 normal. A creature waits in the queue while there isn't room. *(default)*
- **Alive cap:** `MAX_ALIVE` = **26** normal creatures alive at once (closets included). Over the cap, creatures are **held back**.
  - Held-back creatures are **dealt again when released**, using the barricade selection from that moment, so they don't pop out of a barricade the player left long ago. *(default)*
  - **Dropped Baby Zombies and bosses always spawn**, even over the cap. They still count as alive, so they hold the others back.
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
- **Not scaled:** speed, attack ranges, wind-ups, knockback resistance, plank break time, coins per hit, `armor_pierce`.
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
- Coins per hit are the same; Hard earns more in total (`00-general-design.md` §2).

---

## 6. Energy Shield count

- `shield_count` is a **per-round** number (one for Easy, one for Hard): exactly that many creatures get a shield.
- **Who gets them is random.** At round start, pick that many creatures at random among the round's **eligible** directly-spawned creatures (`03-enemies.md` §3: everything except Bats, Zigzag Bats, Bomb Skeletons, Volatile Bombers and the Hound).
- Every playthrough of a round has the same number of shields, so rounds are easy to balance.
- `shield_count` can't be more than the round's eligible creatures (checked at load, §8).
- Dropped Baby Zombies never get a shield. Bosses → §9.

---

## 7. Max Ammo

- On rounds with `"max_ammo": True` (planned: **3, 6, 9, 11, 13, 16, 19**), exactly **one** creature carries it.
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
```python
ROUNDS = {
  1: {
    "tier": 1,                     # 1..4 -> SCALING_TIERS
    "waves": 3,                    # or {"easy": 3, "hard": 4}
    "wave_interval": 10.0,         # max s between wave starts
    "spawn_interval": 0.5,         # s between spawns at the SAME barricade
    "shield_count": {"easy": 0, "hard": 0},
    "max_ammo": False,
    "boss": None,                  # None | boss key, e.g. "giant_spider"
    "counts": {"easy": {"zombie": 9}, "hard": {"zombie": 12}},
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
- Each round has exactly one of `counts` / `custom_waves`. With `counts`, `waves` is present and ≥ 1.
- Every creature key is in the list above (catches typos).
- A `max_ammo` round has at least one valid carrier in wave 2 or later.
- `shield_count` is between 0 and the round's eligible creatures. `tier` is 1–4.
- A round with `boss` has `boss_waves`, one entry per phase, and its `waves` equals the number of phases.

---

## 9. Bosses (not designed yet)

Only the hooks exist so far, so the spawner doesn't need rewriting later:
- `boss` and `boss_waves` fields in the round template (§8). Bosses ignore `MAX_ALIVE`, never carry Max Ammo, and don't use barricades.
- `allowed_rooms` filter on spawn eligibility (§3.1), for the Round 10 Ballroom lock-in.
- One `is_round_complete()` check, so Round 20 can pick its win rule.

Still to design:
- **Round 10 boss** (Ballroom arena): a big **spider-like** creature (unique look). 4 phases at 100 / 75 / 50 / 25% HP; each phase spawns its themed brood around the boss (`boss_waves`: spiders → + web spiders → + translucent → web + translucent) plus that phase's share of `counts` from the 3 Ballroom barricades. Round start message along the lines of *"The gates have fallen. The Ballroom awaits."*; entering closes the gates until the boss dies. Still to design: attacks, entrance, stats, and the edge-case rules.
- **Round 10 gates:** what happens to the Library ↔ Ballroom gate if the Library is still locked, and whether spawns during the lock-in use only Ballroom barricades (`allowed_rooms = {"b"}`).
- **Round 20 boss** (mansion hunt): concept, attacks, entrance. **Win rule:** boss death, or boss + every creature.
- **Knife vs boss wind-ups:** can the knife cancel them?
- **Boss stats on Hard** and Energy Shield on bosses.

---

## 10. Round 1 (reference round)

| | Easy | Hard |
|---|---|---|
| Creatures | 9 Zombies | 12 Zombies |
| Waves | 3 × 3 | 3 × 4 |
| Per wave in the Music Room (3 barricades) | 1 per barricade | 1 per barricade, the closest gets 2 |
| HP / damage | ×1.00 / ×1.00 (Zombie 100 HP, 4 dmg) | ×1.20 / ×1.25 (Zombie 120 HP, 5 dmg) |
| Pistol hits per Zombie | 4 | 5 |

- `wave_interval` 10 s, `spawn_interval` 0.5 s, no shields, no Max Ammo, no boss.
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

---

## 12. Open questions

- Everything in §9 (bosses).
- Rounds 2–20: written by the designer; check-in after Round 10.
- Coins per round: once rounds are written, a small script sums the expected coins per round (count × HP × coins per hit) so prices in `11-economy.md` match real income.
