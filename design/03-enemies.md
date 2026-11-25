# Mortui — 03 · Enemies

> Covers: normal creature roster, variants & special mechanics, Energy Shield modifier, combat & dodging rules, barricade behavior, AI & pathfinding, and base balance values.
> **Bosses** (Round 10 & Round 20), hidden per-round stat scaling, spawn schedules, Energy Shield appearance rules, and Hard mode multipliers are designed together in [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md).
> Every number below is a starting **balance value** in `balance.py` (see [§7 Balance values](#7-balance-values)), meant to be tuned directly during playtesting.
> *(default)* = small detail filled in for completeness; change freely.

---

## 1. Roster overview

Rather than duplicating stat-only "Tier 2 / Tier 3" copies, raw enemy **HP and damage scale automatically across rounds** (hidden scaling → Part 04). Every creature in the roster exists because it plays differently.

Three creatures (**Tank**, **Splasher**, **Latching Hound**) are **original monsters** — their final names and designs are left for the art step.

| Role | Creatures | Barricade opening | Energy Shield eligible? |
|---|---|---|---|
| **Basic** | **Zombie**, **Poison Zombie**, **Carrier Zombie** *(drops **Baby Zombie**)* | 2 tiles *(Baby: 1 tile)* | Yes *(Baby: no)* |
| **Fast** | **Spider**, **Web Spider**, **Translucent Spider** | 2 tiles | Yes |
| **Tank** | **Original Monster #1 (Tank)** | 2 tiles *(looks bigger)* | Yes |
| **Mid-Range** | **Skeleton** | 2 tiles | Yes |
| **Long-Range** | **Original Monster #2 (Splasher)** | 2 tiles | Yes |
| **Hazard** | **Bomb Skeleton**, **Volatile Bomb Skeleton** | 1 tile | No |
| **Swarm** | **Bat**, **Zigzag Bat** | 1 tile | No |
| **Stalker** | **Original Monster #3 (Latching Hound)** | 1 tile | No |

Total: **14 spawnable normal creatures** + **Baby Zombie** (spawned on Carrier death, and also placeable directly in rounds → `04-rounds-and-difficulty.md` §8) + **Energy Shield** global modifier.

---

## 2. Creature mechanics & variants

### Zombies (Basic)
- **Zombie:** The backbone of every wave. Slower than the player's walk speed; dangerous primarily when crowds corner and body-block you.
- **Poison Zombie:** Deals lighter direct hit damage and applies **poison** (damage over time).
  - Poison ticks reset the player's 10 s health regen timer, making even light poison dangerous.
  - Repeat hits **refresh** the poison duration rather than stacking tick damage.
  - Poison ticks do **not** trigger the 0.2 s invulnerability or knockback (see [§4](#4-combat-speed--visual-feedback)).
- **Carrier Zombie → Baby Zombie:** A zombie carrying a **Baby Zombie** above it.
  - When the Carrier dies, the **Baby Zombie** drops onto its position and immediately chases the player.
  - Baby Zombie is fast (Spider speed), low HP, tiny hitbox, and needs only **1 tile (2 planks)** to exit if the Carrier is killed inside a barricade with the knife.
  - The round does **not** end until all dropped Baby Zombies are also dead.

### Spiders (Fast)
- **Spider:** Faster than player walk, slower than sprint. Forces you to stop shooting and sprint, or burn your knife cooldown.
- **Web Spider:** Leaves a **cobweb trail** behind it as it moves. Web patches **slow the player** while standing on them and **decay over time**. Webs affect **only the player**, never other creatures.
- **Translucent Spider:** Drawn **semi-transparent**, hard to spot **with or without power** (the power-on brightness change is small, `12-hud-menus-visuals.md` §A5). Briefly **flashes fully visible** when it takes damage.

### Tank — Original Monster #1
- Very slow, very high HP, heavy damage with `armor_pierce`, **high knockback resistance**, and breaks barricade planks much faster than normal creatures.
- **Visual vs. physical size:** Drawn larger than normal enemies, but uses the **same collision hitbox and 2-tile barricade footprint** as normal creatures — so it never stalls on 2-wide barricades or narrow furniture paths.

### Ranged — Skeleton & Splasher
Both ranged enemies move at the same speed as a normal Zombie and share the same aiming model:
- **Fast, non-homing shots:** They fire a fast projectile aimed at **where the player was when the shot released** (no predictive leading). You don't lazily weave around slow bullets — instead, **strafing sideways** causes shots to miss, while standing still or running straight toward/away from them gets you hit.
- **Projectile travel:** Both projectiles fly until they hit the player, a wall (`#`) or a solid obstacle (`O`), or until they have travelled **`PROJ_MAX_DISTANCE` (20 tiles)**. They pass over low obstacles (`+`).
- **Point-blank:** Ranged creatures have **no melee attack**. If the player is right next to them, they **keep shooting**.
- **Skeleton (Mid-Range, 8 tiles):** Fires a fast straight projectile (e.g., thrown bone / arrow). It simply disappears when it hits something or reaches max distance.
- **Original Monster #2 (Long-Range Splasher, 14 tiles):** Throws a fast projectile that **splashes in a small circle (1.5-tile radius)** when it hits the player, a wall or a solid obstacle, **and also when it reaches max distance** (like a thrown flask). The splash hurts **only the player**, never other creatures.
- **On-screen rule:** Max ranges (14 tiles) stay inside the visible screen (64 × 36 tiles), so the player is never shot by something they can't see.

### Hazards — Bomb Skeletons
- Small skeletons running at the player with a lit bomb. **1-tile (2-plank) barricade opening**, **slightly faster than player sprint** (`1.55×`), low HP so you can shoot them down in a panic.
- **Fuse on contact:** When it gets within **1.5 tiles** of the player (trigger range, edge to edge), the bomb starts a **`0.3 s` flashing fuse** before exploding. The blast has a **2.5-tile radius**. It **keeps chasing** at normal speed during the fuse and explodes wherever it is when the fuse ends, so walking away doesn't beat it (the knife does).
- **Knife counter:** A **knife hit cancels the fuse** and knocks the bomber away.
  - **Requirement for Part 05:** knife reach must be **≥ 1.5 tiles**, otherwise the player can't reach a bomber during its fuse.
- **Bomb Skeleton:** Explodes **only** if its fuse finishes. Killing it before detonation defuses it safely (no explosion).
- **Volatile Bomb Skeleton** *(slight visual difference)*: Explodes **both** if its fuse finishes **and** when killed — punishing players who kill it too close.
- **Explosion damage:** Heavy damage (with `armor_pierce`) to the player; also deals **small damage + knockback to nearby creatures**.

### Swarm — Bats
- **Bat:** Tiny, very low HP, spawns in packs. Faster than Zombies, slightly slower than Spiders.
- **Zigzag Bat** *(slight visual difference)*: Same forward speed, but weaves side-to-side in a **zigzag path** to dodge shots.
- **Flying:** Both Bat types **pass over low obstacles (`+`)**. They are still blocked by walls (`#`) and solid obstacles (`O`).
- **Barricades:** Need only **1 tile (2 planks)** to squeeze out.
- **Coins:** Reduced `coin_multiplier` (`0.4`) so swarm packs don't inflate the economy. *(Bats are the only creatures with a reduced coin multiplier.)*

### Stalker — Original Monster #3 (Latching Hound)
- A fast, dog-like original monster. **1-tile (2-plank) barricade opening**, low HP, **faster than Spiders and faster than player sprint** (`1.65×`).
- **Latch mechanic:** On contact, it **latches onto the player**:
  - It stays **pressed against the player's body**, on the side where it reached them, and **moves with the player** (it doesn't rotate with aim).
  - It **drains HP** every tick: **0.5 HP per 0.5 s** (1 HP/s per hound). Ticks give no i-frames or knockback and reset the 10 s regen timer.
  - It **slows the player** by a total that depends on how many hounds are latched: **1 → 20%, 2 → 30%, 3 → 35%** (`HOUND_LATCH_SLOW_BY_COUNT`). It doesn't stack beyond that.
- **Max 3 latched at once** (`HOUND_MAX_LATCHED`). Extra hounds **circle the player at about 4 tiles** (`HOUND_CIRCLE_RADIUS`) and **never attack** while circling. When a slot frees up, the **closest** circling hound pounces.
- **Getting it off:**
  - **Knife:** a swing hits every latched hound inside its arc. A hit **detaches** it (knockback + knife damage). With 3 latched, the player may need to turn to reach them all.
  - **Guns:** aim at it and shoot. It only detaches once **killed**.
  - **Bullet origin rule:** player bullets are checked for hits **starting from the player's center**, so a hound pressed against the player is hit even though the gun barrel sticks out past it. Player bullets **never hurt the player**.
- After being knocked off, a hound waits **`cooldown`** before it can latch again.
- Excluded from the Energy Shield modifier; keeps a normal `1.0` coin multiplier.

---

## 3. Global modifier: Energy Shield

A glowing **field shield** that can spawn around normal creatures (exact round timing and spawn chance → Part 04).

| Rule | Decision |
|---|---|
| Eligible creatures | All spawnable normal creatures **except** Bats, Zigzag Bats, Bomb Skeletons, Volatile Bomb Skeletons, Latching Hound (#3) and Baby Zombie (1-tile creatures never have shields; a Carrier's shield isn't passed to its Baby). |
| Damage absorbed | Absorbs **1 hit of infinite damage** (completely blocks even a massive sniper shot) |
| Shotguns | Absorbs the **entire trigger pull** (all pellets fired by that single shot are blocked by the shield) |
| Coins | Breaking the shield gives **0 coins** |
| Knockback & interrupt | Absorbs **knockback** and **blocks knife wind-up cancel** on the shield-breaking hit *(1 hit breaks the shield; nothing else gets through)* |

---

## 4. Combat, speed & visual feedback

### Speed hierarchy
Resolves the open question from [`01-player-core.md`](01-player-core.md): **player sprint (`1.5×`) is faster than most normal enemies, but NOT all of them.**

```
Tank (0.55×) < Zombies & Ranged (0.75×) < Player Walk (1.00×) < Bats (1.05×)
  < Spiders & Baby Zombie (1.25×) < Player Sprint (1.50×)
  < Bomb Skeletons (1.55×) < Latching Hound (1.65×)
```

Sprint reliably escapes Zombies, Spiders, and crowds (at the cost of not shooting), while Bomb Skeletons and Latching Hounds force you to actually shoot or use the knife.

### Melee attacks & dodging
- Every attack has a visible **wind-up** and a **cooldown**.
- **Melee hits can be dodged:** at the end of a creature's melee wind-up, the hit lands **only if the player is still within `attack_range + 0.3` tiles** (`MELEE_HIT_LENIENCY`).
- **All ranges are measured edge to edge** (between hitbox circles), not center to center.
- **Knife cancel:** a knife hit cancels an active enemy wind-up (including a Bomb Skeleton's `0.3 s` fuse), **unless** absorbed by an Energy Shield. Same for the Hammer; the **Red Light Saber can't cancel** (`05-weapons.md` §4). Stuns from upgrades also cancel wind-ups.

### Armor pierce
Adopts the formula from [`01-player-core.md`](01-player-core.md):
```
effective_defense = defense × (1 − armor_pierce)
reduction         = min(effective_defense × DEFENSE_PER_POINT, MAX_DAMAGE_REDUCTION)
final_damage      = raw_damage × (1 − reduction)
```
Default `armor_pierce` is `0.0`. Higher values sit on Tanks, Splashers, explosions and Latching Hounds so full 60% armor stays valuable without making late rounds trivial. Bosses have **no** armor pierce (`armor_pierce` 0).

### Status & drain ticks
Periodic damage from **Poison** and **Latching Hound drain**:
- Applies armor/armor_pierce normally *(default)*.
- **Resets** the player's 10 s health regen timer.
- Does **not** grant the 0.2 s invulnerability window or apply knockback (preventing status ticks from accidentally giving free invulnerability against regular attacks).

### Health bars, body blocking & coins
- **Health bars:** shown on **bosses only**. Normal enemies show no HP bars or damage numbers.
- **Body blocking:** creatures are solid against the player and apply soft separation to each other so they surround rather than stacking on one spot.
- **Coins:** each hit pays **0.5 coins per HP it removes** (no kill bonus, `11-economy.md` §1). Only **Bats** and **Zigzag Bats** have a reduced `coin_multiplier`; all other enemies (including Baby Zombie and Latching Hound) use `1.0`.

---

## 5. Barricades, AI & pathfinding

### Barricade rules
- **Opening required:**
  - **2 tiles (4 planks):** Zombies, Spiders, Tank, Skeleton, Splasher.
  - **1 tile (2 planks):** Bats, Zigzag Bats, Bomb Skeletons, Volatile Bomb Skeletons, Latching Hound, and Baby Zombie (if spawned inside a barricade).
- **Smart plank targeting:** When a creature begins breaking a barricade, it chooses the plank/tile **closest to the player first**. After that, it **commits to finishing the fastest valid opening** (breaking the remaining plank on that tile, and for 2-tile creatures, breaking an adjacent tile next to it) rather than chasing the player back and forth across a 3- or 4-wide barricade.
- **One-way exit:** Once a creature leaves a barricade, it drops out and can **never go back in**.

### Pathfinding & AI
- **Ground flow field:** One BFS flow field over the tile grid from the player's tile (recomputed when the player changes tile), shared by all ground creatures. Combined with soft local separation steering so crowds spread naturally. **Bob's wall** planks count as walkable but expensive (`BOB_WALL_PATH_COST`, `09-perks.md` §3.13): creatures go around if that's shorter, otherwise they walk up to the wall and break it.
- **Flying flow field (Bats):** A second lightweight flow field (or passability layer) where low obstacles (`+`) are walkable, while walls (`#`) and solid obstacles (`O`) remain blocked. Zigzag Bats add a perpendicular sine-wave offset when moving in open space.
- **Locked doors:** Creatures never path through locked doors.
- **Ranged positioning:** Skeletons and Splashers follow the flow field until they are within `attack_range` **and** have a clear line of sight (no `#` walls or `O` solid obstacles blocking them), at which point they stop, wind up, and fire. They have no melee and keep shooting even at point-blank range.
- **Targets:** Creatures only target the player (never each other, aside from Bomb Skeleton explosion splash).

---

## 6. Bosses

The **Round 10 Boss** (Ballroom arena fight) and **Round 20 Boss** (Mansion-wide hunt) — including their attack patterns, entrance animations, knife-interrupt rules, what pushes the player into the Ballroom on Round 10, and the Round 20 win condition — are designed together with round pacing in [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md).

---

## 7. Balance values

All values live in `balance.py` → `ENEMIES` section.

> **Note on HP scale:** Enemy HP has **no relation to Player HP (`20`)**, and neither enemy HP nor gun damage is shown as numbers in-game. Only the **ratios** between creatures (and against gun damage in Part 05) matter. Basic Zombie = `100` is just an easy percentage baseline to tune from.

### Base creature stats (Round 1 — before hidden scaling)

| Creature | `hp` | `speed` (× walk) | `damage` | `armor_pierce` | `attack_range` (tiles, edge to edge) | `windup` / `cooldown` (s) | `kb_resist` | `barricade_tiles` / `hitbox` (diameter, tiles) | `plank_time` (s/plank) | `coin_mult` |
|---|---|---|---|---|---|---|---|---|---|---|
| **Zombie** | 100 | 0.75 | 4.0 | 0.00 | 1.3 | 0.35 / 1.0 | 0.00 | 2 / 1.6 | 1.2 | 1.0 |
| **Poison Zombie** | 100 | 0.75 | 2.5 | 0.00 | 1.3 | 0.35 / 1.0 | 0.00 | 2 / 1.6 | 1.2 | 1.0 |
| **Carrier Zombie** | 120 | 0.70 | 4.0 | 0.00 | 1.3 | 0.35 / 1.0 | 0.15 | 2 / 1.6 | 1.2 | 1.0 |
| **Baby Zombie** | 60 | 1.25 | 2.5 | 0.00 | 1.0 | 0.20 / 0.7 | 0.00 | 1 / 0.85 | 1.0 | 1.0 |
| **Spider** | 65 | 1.25 | 3.0 | 0.00 | 1.2 | 0.25 / 0.8 | 0.10 | 2 / 1.5 | 1.2 | 1.0 |
| **Web Spider** | 65 | 1.20 | 3.0 | 0.00 | 1.2 | 0.25 / 0.8 | 0.10 | 2 / 1.5 | 1.2 | 1.0 |
| **Translucent Spider** | 55 | 1.25 | 3.0 | 0.00 | 1.2 | 0.25 / 0.8 | 0.10 | 2 / 1.5 | 1.2 | 1.0 |
| **Tank (#1)** | 300 | 0.55 | 8.0 | 0.30 | 1.8 | 0.65 / 1.6 | 0.75 | 2 / 1.6 | 0.5 | 1.0 |
| **Skeleton** | 80 | 0.75 | 3.5 | 0.00 | 8.0 | 0.40 / 1.4 | 0.00 | 2 / 1.5 | 1.2 | 1.0 |
| **Splasher (#2)** | 90 | 0.75 | 4.5 | 0.20 | 14.0 | 0.55 / 2.0 | 0.00 | 2 / 1.6 | 1.2 | 1.0 |
| **Bomb Skeleton** | 45 | 1.55 | 9.0 | 0.35 | 1.5 *(trigger)* | 0.30 *(fuse)* / — | 0.00 | 1 / 0.85 | 0.9 | 1.0 |
| **Volatile Bomber** | 45 | 1.55 | 9.0 | 0.35 | 1.5 *(trigger)* | 0.30 *(fuse)* / — | 0.00 | 1 / 0.85 | 0.9 | 1.0 |
| **Bat** | 25 | 1.05 | 1.5 | 0.00 | 1.0 | 0.20 / 0.9 | 0.00 | 1 / 0.7 | 1.0 | 0.4 |
| **Zigzag Bat** | 25 | 1.05 | 1.5 | 0.00 | 1.0 | 0.20 / 0.9 | 0.00 | 1 / 0.7 | 1.0 | 0.4 |
| **Latching Hound (#3)** | 45 | 1.65 | 0.5 *(per drain tick)* | 0.25 | 1.2 *(pounce)* | 0.15 *(pounce)* / 1.5 *(re-latch after knocked off)* | 0.10 | 1 / 0.85 | 1.0 | 1.0 |

**Hitbox clearance:** every hitbox is smaller than its barricade opening, so collision never snags on plank edges: 2-tile creatures are ≤ 1.6 (0.4 spare), 1-tile creatures 0.85 (0.15 spare), Bats 0.7.

### Combat & special-effect constants

| Name | Start value | Meaning |
|---|---|---|
| `MELEE_HIT_LENIENCY` | 0.3 tiles | Extra distance buffer at end of melee wind-up before a hit misses |
| `POISON_TICK_DAMAGE` | 1.0 | Damage per poison tick |
| `POISON_TICK_INTERVAL` | 1.0 s | Time between poison ticks |
| `POISON_DURATION` | 4.0 s | Duration of poison (refreshed on re-hit) |
| `WEB_DROP_INTERVAL` | 0.6 s | How often Web Spider drops a cobweb patch while moving |
| `WEB_DURATION` | 5.0 s | Lifetime of a cobweb patch before decaying |
| `WEB_SLOW_FACTOR` | 0.35 | Player movement reduction (35%) while standing on a web |
| `TRANSLUCENT_ALPHA` | 0.35 | Default opacity of Translucent Spider |
| `TRANSLUCENT_FLASH_TIME` | 0.35 s | Duration it flashes to 100% opacity when damaged |
| `SKELETON_PROJ_SPEED` | TBD tiles/s | Projectile speed (fast, non-homing) |
| `SPLASHER_PROJ_SPEED` | TBD tiles/s | Splash projectile speed (fast, non-homing) |
| `PROJ_MAX_DISTANCE` | 20 tiles | Max travel of Skeleton & Splasher projectiles (Splasher splashes there) |
| `SPLASHER_RADIUS` | 1.5 tiles | Splash damage radius (player only) |
| `BOMB_FUSE_TIME` | 0.3 s | Flashing fuse duration on contact before detonation |
| `BOMB_RADIUS` | 2.5 tiles | Explosion radius |
| `BOMB_FRIENDLY_DAMAGE` | 25 | Flat damage dealt to nearby creatures (scaled with enemy HP scale) |
| `BOMB_FRIENDLY_KNOCKBACK` | TBD | Knockback applied to nearby creatures on explosion |
| `ZIGZAG_AMPLITUDE` | 2.5 tiles | Side-to-side weave width of Zigzag Bat |
| `ZIGZAG_FREQUENCY` | TBD Hz | Weave frequency of Zigzag Bat |
| `HOUND_LATCH_SLOW_BY_COUNT` | [0.20, 0.30, 0.35] | Total player slow with 1 / 2 / 3 hounds latched (not stacking) |
| `HOUND_MAX_LATCHED` | 3 | Max hounds latched at once |
| `HOUND_CIRCLE_RADIUS` | 4.0 tiles | Distance at which extra hounds circle the player (they never attack while circling) |
| `HOUND_DRAIN_DAMAGE` | 0.5 | Damage per drain tick while attached |
| `HOUND_DRAIN_INTERVAL` | 0.5 s | Time between drain ticks while attached |

---

## 8. Open questions / deferred

None for normal enemies.

- **Decided in Part 04 (`04-rounds-and-difficulty.md`):** Round 10 & Round 20 boss designs, knife vs. boss attacks, Round 10 Ballroom entry, Round 20 win condition, hidden per-round HP/damage scaling, round introduction schedule, Energy Shield spawn rules, Hard mode multipliers.
- **Visual designs** for every creature → `12-hud-menus-visuals.md` §B3 (Tank = "Taxidermy Chimera", Splasher = "Apothecary"). **Final names** for Original Monsters #1–#3 are picked once their visuals are final; until then they're called Tank, Splasher and Latching Hound.
