# Mortui — 05 · Weapons

> Covers: weapon list, global gun rules (shot types, range, accuracy, pierce, coins, reload, fire rate, knockback), status effects (stun, slow, damage over time, speed bonuses), special rules for the unusual guns, melee weapons, the stat sheet and the upgrades.
> **Upgrades** (§6) are sized against the hidden HP scaling in [`04-rounds-and-difficulty.md`](04-rounds-and-difficulty.md) §4. Upgrade **prices** → `11-economy.md`.
> **Perk effects** on weapons (Quick Fire, Slow Bullets, Golden Bullets, Fast Hands, Sacrifice of Arms) → [`09-perks.md`](09-perks.md).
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
| **Red Light Saber** | **The damage melee.** Much more damage, fast swings, little knockback, **no wind-up cancel**. Limited by a **battery** (a fixed number of swings, §4) |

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
- If an upgrade raises damage per hit, the gun earns **less per kill** (intended, already in the general doc). **Upgrades never change `coins_per_hit`.** **Exception: the Slime Gun**, whose coins grow together with its bounce damage (§3).
- **Damage over time** (bleed, burn) pays **0.5 × each tick's damage** (`DOT_COINS_PER_DAMAGE`), not the weapon's coins per hit. That way a creature killed by a bleed or burn pays about the same as any other kill.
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
- **Reloads never stop** (switching, sprinting…), and gun cooldowns keep counting while holstered. Full rules and swap spam → `01-player-core.md` §7.

### Fire rate
- One parameter, **`fire_interval`** = minimum seconds **from the start of one shot to the start of the next** (start-to-start).
  - **Automatic:** fires every `fire_interval` while held.
  - **Semi-auto:** `fire_interval` is the **max click rate**.
- **Click buffer (semi-auto):** a click up to **`CLICK_BUFFER` (0.1 s)** before the gun is ready is remembered and fires as soon as it is ready, so clicks never feel eaten.
- **Rainbow Rifle** also has **`burst_interval`**: the gap between the 3 bullets inside a burst. Its `fire_interval` is measured **from the start of one burst to the start of the next** (0.36 s = 3 bullets over 0.12 s, then a 0.24 s pause). Sprinting or an empty magazine **stops the burst** mid-way.

### Right click
Unused by default. It's only used by the **Tech Charge** (detonate) and by some upgrades: **Ray Gun U2** (rear shot), **Pulse Cannon U3** (recall), **Boomerang U2** (spin), **Knife U3** (stab). Always only for the weapon you're holding.

### Status effects (shared rules)
Used by upgrades (§6). One system each, so every source behaves the same.

| Effect | Rule |
|---|---|
| **Stun** | The creature can't move or attack, and its current wind-up is cancelled. A new stun **restarts** the timer (doesn't add up). **Bosses are immune.** Energy Shields absorb the stunning hit like any hit |
| **Slow** | Slows from different sources **don't stack: the strongest one counts** (e.g. Rainbow slow trail vs the Slow Bullets perk) |
| **Damage over time** (bleed, burn) | Ticks every **0.5 s** (`DOT_TICK`). A new one of the same kind **restarts** the timer; if two differ, the stronger counts. Ticks pay coins at 0.5 × damage (see Coins) |
| **Speed bonuses** | Written as **additions** to the speed multiplier, with separate **walk** and **sprint** values (walk = 1.0, sprint = 1.5). Bonuses from different sources **add up**, except **Knife U2 and Laser U3**, where only the bigger counts (you can only hold one of them anyway). **Caps: walk 1.8×, sprint 2.2×** (`SPEED_CAP_WALK`, `SPEED_CAP_SPRINT`). The caps are only safety values for testing, not meant to be reached. The Speed perk adds its own walk / sprint values (`09-perks.md`) |

- With buffs, sprinting can be faster than Hounds (1.65×) and Bomb Skeletons (1.55×). That's intended: it's earned. Unbuffed sprint stays slower than both.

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
- The bar holds **`heat_shots`** = **7** shots (upgrades raise it to 8 / 9 / 10). Heat is stored as **shots, not percent**, so there are no rounding errors (9 × 11.1% = 99.9% would never overheat). Each shot adds 1; the **7th** shot in a row overheats. After **`cool_delay`** (0.4 s) without firing, heat drops by **`cool_rate`** = 50% **of the bar** per second.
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
- **Max charges out:** **1** (U2 raises it to 2, §6). While the max is out, the hand shows a **detonator**: left click does nothing, **right click detonates all** placed charges at once.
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
  - **Exception: the Saber does not cancel wind-ups or Bomb Skeleton fuses.** A hit that kills still kills (a base Saber hit one-shots a round-1 Bomb Skeleton). A hit that doesn't kill a fusing bomber lets it explode.
- **Reach must be ≥ 1.5 tiles** for every melee weapon (Bomb Skeleton trigger range, [`03-enemies.md`](03-enemies.md)).
- The Hammer's longer cooldown is a known weakness against Hounds and Bomb Skeletons. That's its trade-off for more knockback and reach.
- Per-weapon values: `damage`, `knockback`, `arc`, `reach`, `cooldown`, `hit_delay`, `coins_per_hit` (Saber also `battery`).

### Red Light Saber — battery
- The battery is the saber's **durability**: a fixed pool of energy, shown on the HUD as **kJ** (e.g. "100 kJ"). **Each swing costs 1 kJ** (hit or miss). **No reload**, no magazine.
- Base **100 kJ** (100 swings). Upgrades raise the maximum (§6). Upgrading refills it.
- **Max Ammo** and the Specialis **ammo refill** recharge it to full, like a gun's ammo.
- **Empty battery = hilt bash:** the saber still swings, with **knife damage (15)**, the saber's knockback (0.75) and the **knife cooldown (2.0 s)**. The melee slot is never useless.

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
| Shotgun | Semi | 20 × 8 pellets (160) | 0.70 | 6 | 48 (42) | 1.2 | 8 | – | 0.15 per pellet (max 1.2) | 10 per pellet | Fixed **60°** fan; overkill pellets pass through (§2) |
| Sniper | Semi | 150 | 1.00 | 5 | 40 (35) | 1.2 | 30 | 1 | 0 | **65** | |
| Ray Gun | Semi | 50 | 0.50 | 12 | 60 (48) | 1.2 | ∞ (walls) | ∞ | 0 | 25 | |
| Pulse Cannon | Semi | 60 | 0.70 | 6 | 48 (42) | 1.2 | 8 | cap 6 | 2.5 | 30 | Speed 15 t/s, width 1.5 → 8 tiles, 7 points |
| Laser Pistol | Auto | 34 | 0.18 | – | ∞ | – | 30 | – | 0 | 17 | `heat_shots` 7, `cool_delay` 0.4 s, `cool_rate` 50% of the bar/s, `overheat_lock` 4.7 s |
| Slime Gun | Semi | 30 / 55 / 75 / 90 (bounces 0 / 1 / 2 / 3+) | 0.40 | 8 | 80 (72) | 1.2 | 50 travel | – | 0 | 15 / 27.5 / 37.5 / 45 | Speed 18 t/s, max 10 bounces |
| Tech Charge | Throw + detonate | 150, radius 3 | 0.5 **after detonation** | – | 20 charges | – | 20 throw | area | 2.0 (also pushes the player) | **65** | Throw speed 20 t/s, `self_damage` 8 HP, max 1 placed, must land before detonating |
| Robotic Boomerang | Throw / recall | 40 | `throw_interval` 0.6 (throw to throw) | – | ∞ | – | 12 throw | ∞ | 0.5 | 20 | `catch_delay` 0.1 s, out 16 t/s, back 20 t/s, hitbox 0.6 tiles |

### 5.2 Derived numbers (vs a 100 HP Zombie)

Burst DPS = damage ÷ `fire_interval`. Sustained DPS includes reloads (or heat / flight time).

**Sustained DPS is for one-gun play.** Reloads keep going in the background, so a player with 2 guns who empties one, presses R and swaps never waits: their sustained DPS is about the **burst DPS**, limited only by ammo. Swap spam can go higher (both guns' DPS combined, `01-player-core.md` §7).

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

| Weapon | Damage | Knockback (tiles) | Arc | Reach (tiles) | Cooldown | `hit_delay` | Coins/hit | DPS | Limit |
|---|---|---|---|---|---|---|---|---|---|
| Knife | 15 | 3.0 | 90° | 1.6 | 2.0 s | 0.10 s | 7.5 | 7.5 | – |
| Hammer | 15 | **5.0** | **120°** | **2.2** | 3.0 s | 0.15 s | 7.5 | 5 | – |
| Red Light Saber | **60** | 0.75 | 90° | 1.6 | **0.6 s** | **0.05 s** | 30 | **100** | Battery **100 kJ** (100 swings). Empty: 15 dmg, 2.0 s cooldown |

- Knife and Hammer `hit_delay`s are shorter than a Bomb Skeleton fuse, so both can cancel it. The Saber can't cancel (§4) but one-shots a round-1 Bomb Skeleton.
- Saber: kills a Zombie in 2 swings, but its weak push leaves the creature in your face between swings, and nothing cancels their attacks. Hammer: the pushing tool (5.0 vs 0.75). Hammer knockback 5.0 should be checked in tight rooms.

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
| Red Light Saber | Real melee damage (100 DPS, hits the whole arc) | Limited battery, almost no push, no wind-up cancel |

### 5.5 Notes
- **HP scaling (Part 04) moves every breakpoint.** Hit counts above are round 1 only. The general upgrades (§6) bring them back to these values on Easy.
- **Energy Shields punish slow, heavy shots** (Sniper, Shotgun, Tech Charge, Pulse) and barely matter to fast guns. Intended counter (Part 04 caps shields at ~40% of eligible creatures).
- **Infinite-ammo damage:** Boomerang ~133 up close, Laser ~62. The Boomerang is the strongest, which is fine since it's high skill and risky, but watch it in testing.

### Per-gun fields
`damage`, `fire_mode`, `fire_interval` (+ `burst_interval`), `magazine`, `reserve`, `reload_time` (default shared), `range`, `pellets` + `spread_angle`, `pierce`, `knockback`, `coins_per_hit`, `projectile_speed` (moving objects), plus each special gun's own values (§3) and an `upgrades` list of 3 entries (§6).

---

## 6. Upgrades

### 6.1 Structure
- Every weapon (all 14, Pistol and Knife included) has **3 upgrades in a fixed order**: **U1 → U2 → U3**. One path, no choices. Bought at the Upgrade Machine (power required) for the weapon you're holding. Prices → `11-economy.md`.
- They match the 3 HP steps of the hidden scaling (rounds 6, 11, 16, `04-rounds-and-difficulty.md` §4):
  - **U1 = general upgrade only.**
  - **U2 = general upgrade + unique effect A.**
  - **U3 = general upgrade + unique effect B** (A stays).
- **General upgrade** for most guns: **damage at every step**, **total ammo at U1 and U3**, **magazine at U2**. Weapons without normal ammo have their own (table below).
- **Damage steps = the Easy HP multipliers:** base × **1.34 / 1.67 / 2.00**, **rounded up** to a whole number. A gun upgraded on time keeps its round-1 hits per Zombie on Easy at every tier (Hard stays about 1.2× tougher, like round 1). The unique effects are the real power gain.
- Upgrading **refills** that weapon's ammo (or battery). Upgrades are lost when the weapon is replaced. `coins_per_hit` never changes.

### 6.2 General upgrades

| Weapon | Damage: base / U1 / U2 / U3 | Magazine (at U2) | Total ammo: base / U1 / U3 |
|---|---|---|---|
| Pistol | 25 / 34 / 42 / 50 | 10 → **16** (even, for the 2-bullet bursts) | 300 / 400 / 500 |
| Rifle | 20 / 27 / 34 / 40 | 30 → 40 | 200 / 300 / 400 |
| Rainbow Rifle | 17 / 23 / 29 / 34 | 60 → 75 | 360 / 450 / 540 |
| Shotgun (per pellet) | 20 / 27 / 34 / 40 | 6 → 8 | 48 / 60 / 72 |
| Sniper | 150 / 201 / 251 / 300 | 5 → 7 | 40 / 50 / 60 |
| Ray Gun | 50 / 67 / 84 / 100 | 12 → 16 | 60 / 80 / 100 |
| Pulse Cannon | 60 / 81 / 101 / 120 | 6 → 8 | 48 / 60 / 72 |
| Slime, direct | 30 / 41 / 51 / 60 | 8 → 10 | 80 / 100 / 120 |
| Slime, 1 bounce | 55 / 74 / 92 / 110 | | |
| Slime, 2 bounces | 75 / 101 / 126 / 150 | | |
| Slime, 3+ bounces | 90 / 121 / 151 / 180 | | |

Slime coins per hit stay at 0.5 × the **base** bounce damage (15 / 27.5 / 37.5 / 45).

| Weapon | General upgrade: base / U1 / U2 / U3 |
|---|---|
| Laser Pistol | Damage 34 / 46 / 57 / 68 · `heat_shots` **7 / 8 / 9 / 10** |
| Tech Charge | Damage 150 / 201 / 251 / 300 · Charges 20 / 25 / 30 / 35 |
| Robotic Boomerang | Damage 40 / 54 / 67 / 80 |
| Knife | Damage 15 / 20 / 25 / 30 · Knockback 3.0 / 3.3 / 3.6 / 3.9 (+0.3 each) |
| Hammer | Damage 15 / 20 / 25 / 30 · Knockback 5.0 / 5.4 / 5.8 / 6.2 (+0.4 each) |
| Red Light Saber | Damage 60 / 81 / 101 / 120 · Battery **100 / 130 / 160 / 200 kJ** |

### 6.3 Unique upgrades

| Weapon | U2 | U3 |
|---|---|---|
| **Pistol** | **Double barrel:** each click fires 2 bullets, 0.05 s apart *(default)*. The 2nd deals **50%** damage. Uses 2 ammo | The 2nd bullet deals **full** damage |
| **Rifle** | **Faster fire:** `fire_interval` 0.10 → **0.08** | **Lone target:** **+45%** damage, **−15% per other creature** within **3 tiles** of the target (3+ neighbors = no bonus) |
| **Rainbow Rifle** | **Slow trail:** every **4th** burst leaves a trail | **Speed trail:** a second trail every 4th burst, **offset by 2 bursts** from the slow trail |
| **Shotgun** | **+2 pellets:** 8 → **10** in the same 60° fan (6.7° apart; max knockback per blast 1.5) | **Glancing stun:** a creature that survives being hit by **1–2 pellets** of one blast is **stunned 0.6 s** |
| **Sniper** | **Pierce 3** (hits 4 creatures) | **Headshot crit** (below) |
| **Ray Gun** | **Rear shot:** right click fires a ray **straight behind you** for **50%** damage. Own `fire_interval` 0.5 s (independent of left click). Uses 1 ammo | Rear shot deals **full** damage |
| **Pulse Cannon** | **Charge:** hold left click, release to fire (stages below) | **Recall:** right click sends the wave back (below) |
| **Laser Pistol** | **Heat damage:** damage × (1 + **0.5** × heat fraction). +45% at 90% heat | **Heat speed:** while holding it, up to **+0.15 walk / +0.10 sprint**, scaled by heat fraction (half at 50% heat) |
| **Slime Gun** | **Fire:** hits after bouncing set the creature on fire (below) | **Spreading fire:** a burning creature ignites creatures within **1 tile**, at the same burn strength. **Spread fire doesn't spread again** |
| **Tech Charge** | **Mini charge:** **2 charges out** at once. The 2nd throw is a **mini charge**: 50% damage, 50% self-damage (4 HP), radius 2 *(default)*. Uses 1 charge of ammo. Right click blows up every landed charge | **Double blast:** each charge (mini included) **explodes twice**. 2nd right click allowed ≥ **0.5 s** after the 1st *(default)*. Self-damage can hit both times. Next throw 0.5 s after the **last** blast |
| **Robotic Boomerang** | **Spin:** right click while it's **parked** makes it spin for **1.5 s**. Each creature it touches takes **40% damage every 0.25 s**. **One spin per throw.** Recalling stops the spin | **Vortex:** the spin lasts **2.5 s** and **pulls creatures within 3 tiles** toward it at **3 tiles/s** (`kb_resist` reduces it; bosses aren't pulled) |
| **Knife** | **Light feet:** while holding the knife, **+0.10 walk / +0.07 sprint** | **Stab:** right click. **4× knife damage**, one creature, no knockback, **12 s cooldown** (separate from the swing). Then a **bleed of 30 damage/s until it dies** (ticks of 15 every 0.5 s). Never on bosses |
| **Hammer** | **Full swing:** arc 120° → **360°**. Knockback points straight away from you | **Stun:** every creature hit is **stunned 1.0 s** (bosses immune) |
| **Red Light Saber** | **Block:** for **0.2 s** after each swing lands, **projectiles and melee hits** coming from the **front 90°** are blocked | **Reflect:** whatever is blocked deals **2× saber damage** to whoever sent it, instantly. If the sender is already dead, nothing happens |

### 6.4 Details

**Rainbow trails**
- A trail runs along the burst's path, from where you fired to where the burst ended (first hit or max range). Width **1 tile**, lasts **3 s**.
- **Slow trail:** creatures crossing it are slowed **30%**. Doesn't stack with other slows (§2).
- **Speed trail:** touching it gives **+0.25 walk / +0.20 sprint for 2 s**. Touching it again restarts the 2 s. Set higher than the other speed bonuses because it's harder to get.

**Sniper headshot crit**
- A hit is a **crit** when the shot passes within **35% of the creature's radius** from its center (`SNIPER_CRIT_ZONE` = 0.35) → **2× damage** (`SNIPER_CRIT_MULT` = 2.0).
- Free to compute: the hit test already measures the ray's distance to the center.
- **Each pierced creature is checked on its own**, so lining up centers is the skill shot.
- **Clear feedback:** a distinct flash, sound and damage number. No extra coins (coins are per hit).

**Pulse Cannon charge (U2)** — base range is 8 tiles.

| Stage | Hold time | Range | Pierce cap |
|---|---|---|---|
| 0 (tap) | – | 8 | 6 |
| 1 | 0.5 s | 11 | 5 |
| 2 | 1.0 s | 14 | 4 |

**Pulse Cannon recall (U3)**
- Right click (while holding the Pulse Cannon) sends the current wave **back toward where it was fired from**, at the same speed. It **keeps its width** at that moment and **stops at the firing point**.
- Return trip: **50% damage**, **0 knockback** (a push would throw creatures at you), and the **pierce count resets**, so it can hit creatures a second time. Points cut off by walls stay dead.
- **One recall per shot.** With U3 the wave **waits 0.5 s at the end of its range** before vanishing *(default)*, so you can recall it after it stops.

**Slime fire (U2 / U3)**

| Bounces before the hit | 0 | 1 | 2 | 3+ |
|---|---|---|---|---|
| Burn (damage/s, for 3 s) | – | 10 | 15 | 20 |

Burn uses the shared damage-over-time rules (§2).

### 6.5 Upgrade balance values
All per weapon in `WEAPONS[...]["upgrades"]`; the shared ones:

| Name | Start value | Meaning |
|---|---|---|
| `UPGRADE_DAMAGE_MULTS` | 1.34 / 1.67 / 2.00 | Damage step per upgrade (rounded up), matches Easy HP tiers |
| `SNIPER_CRIT_ZONE` | 0.35 | Fraction of the creature radius that counts as a headshot |
| `SNIPER_CRIT_MULT` | 2.0 | Headshot damage multiplier |
| `RIFLE_LONE_BONUS` / `RIFLE_LONE_PER_NEIGHBOR` / `RIFLE_LONE_RADIUS` | +45% / −15% / 3 tiles | Rifle U3 |
| `RAINBOW_TRAIL_EVERY` | 4 bursts | Trail frequency (speed trail offset 2) |
| `RAINBOW_TRAIL_WIDTH` / `RAINBOW_TRAIL_TIME` | 1 tile / 3 s | Trail size and lifetime |
| `RAINBOW_SLOW` | 30% | Slow trail strength |
| `RAINBOW_SPEED_BONUS` | +0.25 walk / +0.20 sprint, 2 s | Speed trail buff |
| `SHOTGUN_STUN_MAX_PELLETS` / `SHOTGUN_STUN_TIME` | 2 / 0.6 s | Shotgun U3 |
| `HAMMER_STUN_TIME` | 1.0 s | Hammer U3 |
| `KNIFE_SPEED_BONUS` | +0.10 walk / +0.07 sprint | Knife U2 |
| `KNIFE_STAB_MULT` / `KNIFE_STAB_COOLDOWN` / `KNIFE_BLEED_DPS` | 4× / 12 s / 30 | Knife U3 |
| `LASER_HEAT_DAMAGE` | +0.5 × heat | Laser U2 |
| `LASER_HEAT_SPEED` | +0.15 walk / +0.10 sprint at full heat | Laser U3 |
| `PULSE_CHARGE_STAGES` | see table | Pulse U2 |
| `PULSE_RECALL_DAMAGE` / `PULSE_END_WAIT` | 50% / 0.5 s | Pulse U3 |
| `SLIME_BURN_DPS` / `SLIME_BURN_TIME` / `SLIME_SPREAD_RADIUS` | 10 / 15 / 20, 3 s, 1 tile | Slime U2 / U3 |
| `C4_MINI_SCALE` / `C4_MINI_RADIUS` / `C4_SECOND_BLAST_DELAY` | 50% / 2 tiles / 0.5 s | Tech Charge U2 / U3 |
| `BOOMERANG_SPIN_TIME` / `_TICK` / `_DAMAGE` | 1.5 s (U3 2.5 s) / 0.25 s / 40% | Boomerang U2 |
| `BOOMERANG_PULL_RADIUS` / `_SPEED` | 3 tiles / 3 tiles/s | Boomerang U3 |
| `SABER_BLOCK_WINDOW` / `SABER_BLOCK_ARC` / `SABER_REFLECT_MULT` | 0.2 s / 90° / 2× | Saber U2 / U3 |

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
| `SABER_BATTERY` | 100 kJ | Saber swings before empty (1 kJ per swing) |
| `DOT_TICK` | 0.5 s | Tick interval for bleed and burn |
| `DOT_COINS_PER_DAMAGE` | 0.5 | Coins per point of damage-over-time damage |
| `SPEED_CAP_WALK` | 1.8× | Safety cap on walk speed from all bonuses |
| `SPEED_CAP_SPRINT` | 2.2× | Safety cap on sprint speed from all bonuses |

Per-gun values are in §5, upgrade values in §6.

---

## 8. Open questions

- **Upgrade prices** → `11-economy.md`. Note for it: upgraded guns earn about the same coins per kill all game (hits per kill stay the same), so income doesn't grow with HP for players who upgrade on time.
- **Neon review** of the upgrade numbers (designer will run it).
