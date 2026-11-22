# Mortui — 05 · Weapons

> Covers: weapon list, global gun rules (shot types, range, accuracy, pierce, coins, reload, fire rate, knockback), special rules for the unusual guns, melee weapons, and the stat sheet.
> **Upgrade trees** are designed **after Part 04 (rounds)**, because upgrades exist to keep weapons up with the hidden HP scaling decided there.
> **Perk effects** on weapons (Quick Fire, Slow Bullets, Golden Bullets) → `09-perks.md`.
> Every number is a **balance value** in `balance.py` → `WEAPONS` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Weapon list

### Guns (10)
| # | Gun | Fire mode | Shot type | Identity |
|---|---|---|---|---|
| 1 | **Pistol** | Automatic | Instant | Starting gun. Mid in everything, very large reserve. **Not in the lucky chest** |
| 2 | **Shotgun** | Semi-auto | Instant (pellets) | Fixed pellet fan, small magazine, strong up close |
| 3 | **Sniper** | Semi-auto | Instant | High damage, **pierce 1** (hits up to 2 creatures) |
| 4 | **Rifle** | Automatic | Instant | Low damage, 30-round magazine |
| 5 | **Rainbow Rifle** | Automatic, **3-round burst** | Instant | Fast bursts repeating while held, big magazine, lower damage than the Rifle |
| 6 | **Pulse Cannon** | Semi-auto *(default)* | Moving wave | Slow wave that widens as it travels; flat damage to everything it touches; pierce cap |
| 7 | **Ray Gun** | Semi-auto *(default)* | Instant ray | Unlimited range (stops at walls), **unlimited pierce**, less damage than the Sniper |
| 8 | **Laser Pistol** | Automatic | Instant | **Infinite ammo** via **overheat** instead of magazine/reload |
| 9 | **Slime Gun** *(high skill)* | Semi-auto *(default)* | Bouncing projectile | Weak direct hits; bounces raise damage **and coins** (the first bounce most) |
| 10 | **Tech Charge** ("C4", electronic theme) *(high skill)* | Throw + remote detonate | Thrown object | Throw, then right click to detonate. **Hurts the player too** |
| 11 | **Robotic Boomerang** *(high skill)* | Throw / recall | Moving object | Click to throw, click to recall (returns through walls), unlimited pierce, **no ammo** |

*(11 entries: Pistol + 10 lucky-chest guns.)*

### Melee (3)
| Weapon | Identity |
|---|---|
| **Knife** | Starting melee. Low damage, knockback tool. **Not in the lucky chest** |
| **Hammer** | Same damage as the knife, **more knockback**, **longer reach**, **longer cooldown** |
| **Red Light Saber** | **More damage**, **less knockback**. The damage-focused melee option |

### Lucky chest pool
All guns **except the Pistol**, plus the **Hammer** and **Red Light Saber** = **12 weapons**. **No rarity**: every weapon has the same chance.

**Design goal:** no weapon is clearly better in general. **Every weapon is the best at something** (single target, crowds, safety, skill ceiling…), so players can use what they like. The high-skill guns are allowed to be the strongest **when played perfectly**.

---

## 2. Global gun rules

### Shot types
- **Instant hit** (hitscan): Pistol, Shotgun pellets, Sniper, Rifle, Rainbow Rifle, Ray Gun, Laser Pistol. Drawn with a **short tracer line** so the shot is visible. Instant hits can't tunnel through thin walls or tiny Bats.
- **Moving objects:** Pulse Cannon, Slime Gun, Tech Charge, Robotic Boomerang. Collision is checked with **swept** tests (segment vs circle) so fast objects don't skip through things when `dt` is large.
- Both types go through **one shared "shot hits creature" function**, so coins, Energy Shields, pierce and knockback behave the same everywhere.
- **Origin:** every shot starts at the **player's center** (so a latched Hound pressed against the player is always hittable). Player shots **never hurt the player** (the Tech Charge explosion is the one exception, §3).
- **Terrain:** walls (`#`) and solid obstacles (`O`) block shots; shots pass over low obstacles (`+`).
- **Barricades:** guns and explosives **never hurt creatures still inside a barricade**. Only melee reaches in.

### Range
- One global **`GUN_MAX_RANGE` = 30 tiles** (about the screen edge), so no gun hits creatures far off-screen.
- Per-gun overrides: **Ray Gun** unlimited (stops at walls), **Pulse Cannon** shorter, **Tech Charge** 20-tile throw, **Boomerang** its own throw range, **Slime Gun** = total travel distance.

### Accuracy
- **100% accurate**, every gun. No random spread.
- **Shotgun** fires a **fixed pellet pattern**: the same fan every shot (`pellets`, `spread_angle`, pellets evenly spaced).
- **Shotgun overkill pass-through:** pellets are resolved one at a time. A pellet whose creature is **already dead** from earlier pellets of the same blast **keeps flying** as if the corpse weren't there and can hit the creature behind. So a point-blank blast never wastes pellets (or pays overkill coins) on one zombie.
- **Rainbow Rifle** burst bullets all fly straight along the aim.
- **No damage falloff** with distance.

### Pierce
- **Pierce = the shot deals damage and keeps going, unaffected.** No damage loss per creature.
- Piercing guns: **Sniper** (cap 1 → max 2 creatures), **Pulse Cannon** (cap X; after X creatures the wave disappears even if it has range left), **Ray Gun** (no cap), **Boomerang** (no cap).
- **Energy Shield vs pierce:** the shield absorbs that one hit (0 damage, 0 coins), the shot **keeps going**, and the shield hit **counts toward the pierce cap**.

### Energy Shield
- One hit = one bullet / pellet / creature-touch.
- **Exception: the Shotgun.** One shotgun blast breaks the shield and **all** its pellets are absorbed.
- No other gun has a special shield rule. (Tech Charge blast = 1 hit per creature in the radius.)

### Coins
- **Reference value:** dealing **100 damage** (one unscaled Zombie) ≈ **50 coins**. So `coins_per_hit = damage × 0.5` for every gun. Real coin values → `11-economy.md`; this is only the ratio.
- **Overrides:** **Sniper** and **Tech Charge** pay **65** per hit, not 75 (150 × 0.5). They one-shot early creatures, so 75 would overpay per kill until HP scaling catches up. 65 is the compromise (it still doesn't underpay much against Tanks and bosses).
- Each gun defines **coins per hit per creature**. **No cap.** A piercing shot pays once for every creature it hits.
- Pierce does **not** raise the total coins of a round: each creature still takes the same number of hits to die. It only collects them faster and with less ammo. So piercing guns keep normal coin values.
- If an upgrade raises damage per hit, the gun earns **less per kill** (intended, already in the general doc). **Exception: the Slime Gun**, whose coins grow together with its bounce damage (§3).
- Creature `coin_mult` still applies (Bats 0.4).

### Knockback
- Every gun has a **`knockback`** value (most are **0**). Creature `kb_resist` reduces it. Energy Shields absorb it.
- **Unit:** knockback is written as **total push distance in tiles** on a creature with `kb_resist` 0. Code turns it into a start speed plus a decay (same push model as the player's, `01-player-core.md` §5), so the push slows down and looks smooth.
- **Shotgun:** knockback is **per pellet that hits** (0.15 each, max 1.2 for all 8). A blast that barely clips a creature hardly moves it.

### Ammo & reload
- Each gun has a **magazine** and the **reserve it comes with when fresh** (new guns come full).
- **Full-magazine reload** (the whole magazine at once, never shell by shell).
- Each gun has a **`reload_time`** that **defaults to one shared value** (`RELOAD_TIME_DEFAULT` = **1.2 s**); a gun overrides it only if needed (Rainbow Rifle 1.8 s).
- Exceptions: **Tech Charge** has no reload (each throw takes one charge from reserve), **Boomerang** has no ammo, **Laser Pistol** uses overheat.

### Fire rate
- One parameter, **`fire_interval`** = minimum seconds **from the start of one shot to the start of the next** (start-to-start).
  - **Automatic:** fires every `fire_interval` while held.
  - **Semi-auto:** `fire_interval` is the **max click rate**.
- **Click buffer (semi-auto):** a click up to **`CLICK_BUFFER` (0.1 s)** before the gun is ready is remembered and fires as soon as it is ready, so clicks never feel eaten.
- **Rainbow Rifle** also has **`burst_interval`**: the gap between the 3 bullets inside a burst. Its `fire_interval` is measured **from the start of one burst to the start of the next** (0.36 s = 3 bullets over 0.12 s, then a 0.24 s pause). Sprinting or an empty magazine **stops the burst** mid-way.

---

## 3. Special gun rules

### Pulse Cannon
- In code, the wave is a **line segment** across the aim direction that moves forward and **widens** as it travels, until it reaches its range and disappears. Visually it looks like the arc of an expanding ring.
- The segment is made of **~7 points** (`PULSE_POINTS`). **Each point dies on its own** when it hits a wall or `O`, so the wave gets "cut" by corners and door frames instead of passing through them or vanishing completely.
- Hits **each creature once**, for the same flat damage. After **pierce cap X** creatures (shield hits included), the whole wave disappears.

### Ray Gun
- Instant ray, **unlimited range**, stops at walls and `O`, **unlimited pierce**.

### Laser Pistol — overheat
- No magazine, no reserve, no reload. **R does nothing.** The HUD shows a **heat bar** instead of ammo. Max Ammo doesn't affect it.
- Each shot adds **`heat_per_shot`** (15% → the **7th** shot in a row overheats). After **`cool_delay`** (0.4 s) without firing, heat drops by **`cool_rate`** (50%) per second.
- Reaching **100% heat = overheat:** the gun is **locked for a fixed `overheat_lock` (4.7 s)** while the bar drains to 0 on screen; then it fires again from 0 heat.
- **Overheating is punished on purpose:** managing heat (bursts of 6) gives about **62 DPS**, overheating every time about **40 DPS**. The way out of an overheat is switching to your other weapon.
- Heat keeps cooling while the gun is holstered (like the knife cooldown).

### Slime Gun
- Fires a slime ball that **bounces off walls (`#`) and `O`** and passes over `+`.
- **Max 10 bounces**; the next wall hit pops it.
- Disappears when it **hits a creature** (no pierce), after its 10 bounces, or when its **total travel distance** reaches its max range.
- **Damage and coins per hit are written by hand** for bounce counts **0–3** (4 values each). From bounce 3 on they stay at the bounce-3 value.
- The **first bounce is the big reward** (30 → 55 damage, 4 hits → 2 hits on a Zombie). Extra bounces add less each; they matter more as HP scales. The direct hit stays deliberately bad.
- **No self-damage:** a slime ball bouncing back into the player passes through harmlessly.

### Tech Charge ("C4")
- **Left click** throws a charge toward the **mouse point**. It stops at the click point, at a wall or `O`, or after **20 tiles**. It passes over `+` and over creatures (doesn't stop on them).
- **Ammo:** a charge count like a normal gun's reserve. **No reload** — each throw uses one charge.
- **Max charges out:** **1** (an upgrade can raise it to 2). While the max is out, the hand shows a **detonator**: left click does nothing, **right click detonates all** placed charges at once.
- A charge can only be detonated **once it has landed** (no mid-air blasts). Right click while it's still flying does nothing.
- **Throw rate:** the next throw is possible **0.5 s after the detonation** (`fire_interval` counts from the blast, not from the throw).
- **Detonating requires holding the Tech Charge.** Switching weapons leaves placed charges where they are.
- **Explosion:**
  - Hits every creature in `radius` once (Energy Shield absorbs it as 1 hit; knockback value applies).
  - **Blocked by walls (`#`) and `O`:** one line-of-sight check from the blast center to each creature's center (and to the player). Hide behind a pillar and you're safe.
  - **Hurts the player:** **`self_damage` = 8 HP** (2 hearts, on the player HP scale, not the creature damage value). Armor reduces it, and normal invulnerability and one-hit-per-frame rules apply. Its **knockback also pushes the player** away from the blast.
  - Killing a Volatile Bomb Skeleton with it triggers that creature's own explosion (chain).
  - Doesn't hurt creatures still inside barricades.

### Robotic Boomerang
- **Click** to throw. It flies its **throw range**, stops early at a wall or `O` (never at creatures), then **stops spinning and turns off** — it does no damage while parked.
- **Click again** to recall it at any time, even mid-flight. On the way back it **flies straight to the player through everything** (walls included) and is caught on contact.
- Hits **each creature at most once on the way out and once on the way back** (unlimited pierce).
- **No ammo.** It's limited by its flight time and by two timing rules:
  - **`throw_interval` = 0.6 s**, counted **from throw to throw** (like `fire_interval`). This stops point-blank throw-recall spam.
  - **`catch_delay` = 0.1 s**: you can never throw sooner than this after catching it.
  - Result: short trips hit the 0.6 s limit (about **133 DPS** within ~4.4 tiles); long trips only wait 0.1 s, so long throws aren't punished (about 55 DPS at 12 tiles, which is just travel time).
- **Switching weapons:** it finishes what it was doing. An outbound boomerang flies on and parks; a returning one comes back and is caught.

### Losing a thrown weapon
If the Tech Charge or Boomerang is **replaced at the lucky chest** while charges are placed or the boomerang is out, those objects **disappear**.

---

## 4. Melee weapons

- The **Hammer** and **Red Light Saber** follow **every knife rule** in [`01-player-core.md`](01-player-core.md) §6: melee slot, Q to equip, arc hit, hits several creatures once per swing, reaches into barricades, cancels wind-ups and Bomb Skeleton fuses, knocks back bosses, works while sprinting, gives coins.
- **Reach must be ≥ 1.5 tiles** for every melee weapon (Bomb Skeleton trigger range, [`03-enemies.md`](03-enemies.md)).
- The Hammer's longer cooldown is a known weakness against Hounds and Bomb Skeletons. That's its trade-off for more knockback and reach.
- Per-weapon values: `damage`, `knockback`, `arc`, `reach`, `cooldown`, `hit_delay`, `coins_per_hit`.

---

## 5. Stat sheet

Starting values, all in `balance.py` → `WEAPONS`; tweak freely while testing.
Assumptions: Zombie = **100 HP** (round 1, before hidden HP scaling), player walk speed ≈ 8 tiles/s, `fire_interval` start-to-start, knockback in tiles (§2). Coin values like 12.5 are ratios; `11-economy.md` picks the integer scale.

### Measure: SZK (standard zombie kills)
How many unscaled Zombies (100 HP) a gun can kill with its full fresh ammo. Used to compare guns, not shown in game.

### 5.1 Guns

| Gun | Mode | Damage | `fire_interval` | Mag | Total (reserve) | Reload | Range | Pierce | Knockback | Coins/hit | Special |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Pistol | Auto | 25 | 0.20 | 10 | 300 (290) | 1.2 | 30 | – | 0 | 12.5 | Starting gun |
| Rifle | Auto | 20 | 0.10 | 30 | 200 (170) | 1.2 | 30 | – | 0 | 10 | |
| Rainbow Rifle | Auto, 3-burst | 17 | 0.36 per burst | 60 | 360 (300) | **1.8** | 30 | – | 0 | 8.5 | `burst_interval` 0.06 |
| Shotgun | Semi | 20 × 8 pellets (160) | 0.70 | 6 | 48 (42) | 1.2 | 10 | – | 0.15 per pellet (max 1.2) | 10 per pellet | Fixed **60°** fan; overkill pellets pass through (§2) |
| Sniper | Semi | 150 | 1.00 | 5 | 40 (35) | 1.2 | 30 | 1 | 0 | **65** | |
| Ray Gun | Semi | 50 | 0.50 | 12 | 60 (48) | 1.2 | ∞ (walls) | ∞ | 0 | 25 | |
| Pulse Cannon | Semi | 60 | 0.70 | 6 | 48 (42) | 1.2 | 12 | cap 6 | 2.5 | 30 | Speed 15 t/s, width 1.5 → 8 tiles, 7 points |
| Laser Pistol | Auto | 34 | 0.18 | – | ∞ | – | 30 | – | 0 | 17 | `heat_per_shot` 15%, `cool_delay` 0.4 s, `cool_rate` 50%/s, `overheat_lock` 4.7 s |
| Slime Gun | Semi | 30 / 55 / 75 / 90 (bounces 0 / 1 / 2 / 3+) | 0.40 | 8 | 80 (72) | 1.2 | 50 travel | – | 0 | 15 / 27.5 / 37.5 / 45 | Speed 18 t/s, max 10 bounces |
| Tech Charge | Throw + detonate | 150, radius 3 | 0.5 **after detonation** | – | 20 charges | – | 20 throw | area | 2.0 (also pushes the player) | **65** | Throw speed 20 t/s, `self_damage` 8 HP, max 1 placed, must land before detonating |
| Robotic Boomerang | Throw / recall | 40 | `throw_interval` 0.6 (throw to throw) | – | ∞ | – | 12 throw | ∞ | 0.5 | 20 | `catch_delay` 0.1 s, out 16 t/s, back 20 t/s, hitbox 0.6 tiles |

### 5.2 Derived numbers (vs a 100 HP Zombie)

Burst DPS = damage ÷ `fire_interval`. Sustained DPS includes reloads (or heat / flight time).

| Gun | Hits to kill | Time to kill | Burst DPS | Sustained DPS | Seconds per mag | SZK (one at a time) | SZK (crowd) |
|---|---|---|---|---|---|---|---|
| Pistol | 4 | 0.60 s | 125 | 78 | 2.0 | **75** | 75 |
| Rifle | 5 | 0.40 s | **200** | 143 | 3.0 | 40 | 40 |
| Rainbow Rifle | 6 (2 bursts) | 0.48 s | 142 | 113 | **7.2** | 60 | 60 |
| Shotgun (point-blank) | 1 blast | instant | **229** | **178** | 4.2 | 48 | ~65 (pass-through) |
| Sniper | 1 | instant | 150 | 121 | 5.0 | 40 | ~60 (1.5 per shot) |
| Ray Gun | 2 | 0.50 s | 100 | 83 | 6.0 | 30 | ~120 (4 per line), 300 (10 per line) |
| Pulse Cannon | 2 | 0.70 s | 86 | 67 | 4.2 | 24 | ~72 (3 per wave), 144 at cap |
| Laser Pistol | 3 | 0.36 s | 189 (7 shots) | ~62 managed / ~40 overheating | 7 shots per heat bar | ∞ | ∞ |
| Slime, direct | 4 | 1.20 s | 75 | 55 | 3.2 | 20 | 20 |
| Slime, 1 bounce | 2 | 0.40 s | 137 | 100 | 3.2 | 40 | 40 |
| Slime, 2 bounces | 2 | 0.40 s | 187 | 136 | 3.2 | 40 | 40 |
| Slime, 3+ bounces | 2 | 0.40 s | 225 | 164 | 3.2 | 40 | 40 |
| Tech Charge | 1 | ~0.8 s (throw + detonate) | ~180 | ~180 | – | 20 | ~80 (4 per blast) |
| Boomerang, target ≤ 4.4 tiles | 3 | ~0.65 s | 133 | 133 | – | ∞ | ∞ |
| Boomerang, target 6 tiles | 3 | ~1.15 s | 103 | 103 | – | ∞ | ∞ |
| Boomerang, target 12 tiles | 3 | ~2.2 s | 55 | 55 | – | ∞ | ∞ |

**Shotgun by distance** (60° fan → 8.6° between pellets; Zombie hitbox 1.6 tiles; distances edge to edge):

| Distance | Pellets on one Zombie | Damage | Result |
|---|---|---|---|
| ≤ ~1.2 tiles | 6+ | 120+ | One-shot even aiming dead center |
| ~1.8 tiles | 5 (aimed slightly off-center) | 100 | One-shot only with good aim |
| ~2.7 tiles | 4 | 80 | 2 blasts |
| ~5 tiles | 2 | 40 | Poor |
| 8+ tiles | 0–1 | 0–20 | Useless |

*(8 pellets is an even number, so a dead-center aim puts the Zombie **between** the middle two pellets. 9 pellets would give a center pellet; change it if aiming feels odd.)*

### 5.3 Melee

| Weapon | Damage | Knockback (tiles) | Arc | Reach (tiles) | Cooldown | `hit_delay` | Coins/hit | DPS |
|---|---|---|---|---|---|---|---|---|
| Knife | 15 | 3.0 | 90° | 1.6 | 2.0 s | 0.10 s | 7.5 | 7.5 |
| Hammer | 15 | **5.0** | **120°** | **2.2** | 3.0 s | 0.15 s | 7.5 | 5 |
| Red Light Saber | **60** | 0.75 | 90° | 1.6 | **1.0 s** | **0.05 s** | 30 | **60** |

- Every `hit_delay` is shorter than a Bomb Skeleton fuse, so all three can cancel it.
- Saber: kills a Zombie in 2 swings, but its weak push leaves the creature in your face between swings. Hammer: the pushing tool (5.0 vs 0.75). Hammer knockback 5.0 should be checked in tight rooms.

### 5.4 What each weapon is best at

| Weapon | Best at | Weakness |
|---|---|---|
| Pistol | Most finite ammo (75 SZK) | Lowest sustained DPS of the normal guns |
| Rifle | Highest automatic single-target DPS | Burns ammo: 200 rounds = 20 s of trigger time |
| Rainbow Rifle | Least reloading (7.2 s per mag), good endurance | Lower damage per bullet |
| Shotgun | Point-blank burst (highest DPS in the game) | Useless past ~3 tiles; you must let them get close |
| Sniper | One-shots, pierce, survives HP scaling longest | Slow; Energy Shields waste a whole shot |
| Ray Gun | Lines of creatures at any distance | Weak single target |
| Pulse Cannon | Wide crowds + big push ("get them off me") | Lowest single-target DPS of the ammo guns |
| Laser Pistol | Never runs out; strong short bursts | Weakest sustained damage; overheating is harsh |
| Slime Gun | Strong with a single bounce, best per-shot single target with banks | Bad direct hits |
| Tech Charge | Biggest crowd damage, traps | Self-damage, slow cycle |
| Robotic Boomerang | Infinite, hits lines out and back, strong up close | Close range is risky; weak at long range |
| Knife | Free push tool | Tiny damage |
| Hammer | Biggest push and reach | Long cooldown (bad vs Hounds, bombers) |
| Red Light Saber | Real melee damage (60 DPS, infinite) | Almost no push |

### 5.5 Notes
- **HP scaling (Part 04) moves every breakpoint.** Hit counts above are round 1 only; upgrades will be sized against the scaling curve.
- **Energy Shields punish slow, heavy shots** (Sniper, Shotgun, Tech Charge, Pulse) and barely matter to fast guns. Intended counter; keep it in mind when setting shield frequency in Part 04.
- **Infinite-ammo damage:** Boomerang ~133 up close, Laser ~62, Saber 60. The Boomerang is the strongest, which is fine since it's high skill and risky, but watch it in testing.

### Per-gun fields
`damage`, `fire_mode`, `fire_interval` (+ `burst_interval`), `magazine`, `reserve`, `reload_time` (default shared), `range`, `pellets` + `spread_angle`, `pierce`, `knockback`, `coins_per_hit`, `projectile_speed` (moving objects), plus each special gun's own values (§3).

---

## 6. Upgrade trees

**TBD** — after Part 04 (rounds), so upgrades can be sized against the HP scaling. Each weapon has 6 upgrades (A / B, then AA / AB or BA / BB), max 2 per weapon.

---

## 7. Balance values (global)

| Name | Start value | Meaning |
|---|---|---|
| `GUN_MAX_RANGE` | 30 tiles | Default max range of instant-hit shots |
| `RELOAD_TIME_DEFAULT` | 1.2 s | Shared reload time, overridable per gun |
| `CLICK_BUFFER` | 0.1 s | How early a semi-auto click is remembered |
| `COINS_PER_DAMAGE_REF` | 0.5 | Ratio for setting `coins_per_hit` (100 dmg ≈ 50 coins) |
| `PULSE_POINTS` | 7 | Points making up the Pulse Cannon wave |
| `SLIME_MAX_BOUNCES` | 10 | Bounces before the slime ball pops |
| `C4_THROW_RANGE` | 20 tiles | Max throw distance |
| `C4_SELF_DAMAGE` | 8 HP | Damage to the player from their own Tech Charge |
| `C4_MAX_PLACED` | 1 | Charges out at once (upgrade → 2) |
| `C4_INTERVAL_AFTER_BLAST` | 0.5 s | Wait after detonation before the next throw |
| `LASER_OVERHEAT_LOCK` | 4.7 s | Lock time after overheating |
| `BOOMERANG_THROW_INTERVAL` | 0.6 s | Min time from throw to throw |
| `BOOMERANG_CATCH_DELAY` | 0.1 s | Min time from catch to next throw |

Per-gun values are in §5.

---

## 8. Open questions

- **+1 Weapon Slot perk replaced:** what happens to the third gun? (→ perks doc, or decide here)
