# Mortui — 09 · Perks

> Covers: perk slots and buying rules, every perk's effect, relative prices, and the perk balance values.
> Weapon rules the perks touch (fire rate, reload, status effects, speed bonuses) → [`05-weapons.md`](05-weapons.md) §2. Player rules (HP, regen, weapon switch) → [`01-player-core.md`](01-player-core.md).
> **Prices** are written relative to Quick Fire (**1× = 1,000 coins**, `11-economy.md` §4.6).
> **Station placement** (which room holds which perk) → §5.
> Every number is a **balance value** in `balance.py` → `PERKS` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Rules

- Perks need **power**. They are bought at **perk stations**; each station sells **one fixed perk**.
- **One-time purchases.** You can't buy a perk you already own (the station shows *"Owned"*). A possible later addition: buying a perk again, at a new price, upgrades it.
- **3 perk slots.** Buying a perk with full slots opens a screen where you choose which perk to replace. The replaced perk's effect ends at once.
- The station menu and the replace screen are **non-pausing side panels**: you can move but not shoot, and walking away closes them (`10-machines.md` §1).
- **One-use perks** (Heaven's TP) disappear when used, which frees their slot. They can be bought again.
- **+1 Perk Slot can never be replaced** (§3.7).
- When something takes away a weapon slot, the gun in the **highest slot** disappears with its upgrades (and its running reload). If you're holding it, you switch to slot 1. The replace screen warns you first: *"You'll lose your Ray Gun (U2)."* Sacrifice of Arms is the exception: buying it lets you **choose** the gun (§3.11).

---

## 2. Perk list and prices

| # | Perk | Effect (short) | Price | Coins |
|---|---|---|---|---|
| 1 | **Quick Fire** | Fire rate ×1.2 | **1×** | **1,000** |
| 2 | **Speed** | +0.15 walk / +0.10 sprint | 1× | **1,000** |
| 3 | **More HP** | +2 hearts (20 → 28 HP) | 1.5× | **1,500** |
| 4 | **+1 Weapon Slot** | A third gun slot | 1.75× | **1,750** |
| 5 | **Golden Bullets** | 1 kill in every 10 is lucky: +100 coins | 1.3× | **1,300** |
| 6 | **Slow Bullets** | Hits slow creatures 30% for 1.5 s | 0.75× | **750** |
| 7 | **+1 Perk Slot** | Joke perk: gives a slot, takes a slot | 0.4× | **400** |
| 8 | **Energy Shield** | A bubble that blocks 1 hit, back 20 s after it breaks | 2× | **2,000** |
| 9 | **Heaven's TP** | One use: T teleports you to the Music Room | 0.75× | **750** |
| 10 | **Fast Hands** | Reloads ×0.25, weapon swap 0.01 s | 1× | **1,000** |
| 11 | **Sacrifice of Arms** | −1 weapon slot, all your damage ×1.5 | 2× | **2,000** |
| 12 | **Barricadman** | Much faster repairs, 2× coins per plank | 0.8× | **800** |
| 13 | **Bob the Builder?** | B builds a temporary 9-tile plank wall | 1.5× | **1,500** |

Sorted by price: +1 Perk Slot 0.4× · Slow Bullets, Heaven's TP 0.75× · Barricadman 0.8× · Quick Fire, Speed, Fast Hands 1× · Golden Bullets 1.3× · More HP, Bob the Builder? 1.5× · +1 Weapon Slot 1.75× · Energy Shield, Sacrifice of Arms 2×.

---

## 3. Perks in detail

### 3.1 Quick Fire — 1×
- Every gun's **`fire_interval` ÷ 1.2** (`QUICK_FIRE_RATE`): exactly **20% more shots per second**. Example: Pistol 0.20 → 0.167 s.
- **Also applies to:** the Rainbow Rifle's burst-to-burst interval (`burst_interval` inside a burst stays the same *(default)*), the Boomerang's `throw_interval`, the Tech Charge's delay after a detonation, the Ray Gun rear shot interval, the Rifle U2 interval.
- **Doesn't apply to:** reloads, melee cooldowns (including the Knife stab), the Pulse charge time, the Boomerang `catch_delay`, Laser heat (same heat per shot, so it overheats sooner; cooling unchanged).
- About **+20% DPS** and **+20% coins per second**; ammo also goes 20% faster. Reloads never stop and continue in the background (`01-player-core.md` §7), so two-gun players get close to the full +20% even with reloads.

### 3.2 Speed — 1×
- **+0.15 walk / +0.10 sprint**, added to the speed multiplier like every other speed bonus (`05-weapons.md` §2): walk 1.0 → **1.15**, sprint 1.5 → **1.60**.
- The walk part is bigger on purpose: walking is the combat speed (you can't shoot while sprinting).
- Stacks with Knife U2 / Laser U3 and the Rainbow speed trail. Worst case (Speed + Knife U2 + trail) = 1.50 walk / 1.87 sprint, under the caps (1.8 / 2.2).

### 3.3 More HP — 1.5×
- **+2 hearts (+8 HP): 20 → 28 HP.** The HUD shows 7 hearts.
- Buying it **fills** the new hearts. Losing it lowers current HP to 20 if it's above (`01-player-core.md` §3).
- Regen is unchanged (4 HP per pulse), so a full refill takes 2 pulses longer.

### 3.4 +1 Weapon Slot — 1.75×
- Adds **slot 3** (key **3**, and the mouse wheel cycles through it).
- **Losing it:** the gun in slot 3 **disappears, no pity**, with its upgrades. If you're holding it, you switch to slot 1. The replace screen names the gun first.
- More than coverage: a third gun is a whole extra **ammo pool**, and a third gun for swap spam (`01-player-core.md` §7).

### 3.5 Golden Bullets — 1.3×
- Doesn't change coins per hit. Instead some **kills are lucky**: the killing shot flashes **gold**, with its own sound and a pop-up with the real bonus (**"+100"**, **"+40"** on a Bat).
- **Lucky kills, not lucky hits.** Every creature dies exactly once, so every gun gets the same bonus (lucky *hits* would favor the Shotgun's 8 pellets, the Rainbow Rifle and piercing guns).
- **Shuffle bag, not a random chance:** the game takes the **next 10 kills** (`GOLDEN_BAG_SIZE`) and picks **1** of them (`GOLDEN_LUCKY_PER_BAG`) at random to be lucky. When the 10 kills are used, a new bag starts. So it's fair: never two bad streaks in a row.
- **Bonus: +100 coins** (`GOLDEN_BONUS`) **× the creature's `coin_mult`**, so a lucky Bat pays 40 and swarms can't be farmed.
- **Every kill by the player counts:** any weapon, explosions, bleed and burn. Bosses count as one kill.
- The bag carries over between rounds. Buying the perk starts a fresh bag.
- About **220–440 coins per round** on Easy from round 6 on (less on swarm rounds, since a lucky Bat pays 40), so bought at round 6 it **pays for itself in about 4–5 rounds** (`11-economy.md` §4.6).
- An economy perk: the later you buy it, the less it earns.

### 3.6 Slow Bullets — 0.75×
- Every hit **slows the creature 30% for 1.5 s** (`SLOW_BULLETS_AMOUNT`, `SLOW_BULLETS_TIME`). Each new hit **restarts** the timer.
- **Any weapon:** guns, shotgun pellets, melee, explosions, the Boomerang. Damage-over-time ticks don't apply it *(default)*.
- **Bosses are immune.**
- Uses the shared slow rule (`05-weapons.md` §2): **the strongest slow counts**, so it overlaps with the Rainbow U2 slow trail (also 30%).
- Less niche than it looks: most guns need 3–5 hits per kill, so the creature coming at you is slowed the whole time it takes to kill it. With pierce (Ray Gun, Pulse, Boomerang) it slows whole lines. Good against Bombers and Hounds.

### 3.7 +1 Perk Slot — 0.4×
- Gives **+1 perk slot**, but it **takes up a slot itself**: net zero. A joke / bait perk, cheap on purpose.
- **It can never be replaced.** It doesn't appear in the replace screen, so once bought it stays for the whole match. (Otherwise replacing it would leave 4 perks in 3 slots.)
- **It can always be bought, even with all 3 slots full.** No replace screen: it adds the slot it takes.
- The station's description doesn't warn you *(default)*. That's the joke.

### 3.8 Energy Shield — 2×
- Your own version of the creatures' Energy Shield: a **bubble that absorbs 1 hit of any size** (a boss attack, a Bomber blast, anything).
- Comes back **20 s after it breaks** (`PLAYER_SHIELD_RECHARGE`). Starts full when bought.
- **What counts as a hit:** any attack, projectile, splash or explosion, including your own Tech Charge / C4 self-damage. The **hit that would poison you** or a **Hound pounce** is blocked too: no poison, and the hound bounces off (like a knife detach, no damage; its re-latch cooldown starts).
- **Not a hit:** ticks of poison or Hound drain that were **already on you** go around the shield, so they can't waste it.
- A blocked hit **isn't damage**: it doesn't reset the regen timer. It does give the normal 0.2 s invulnerability, and it blocks that hit's knockback.
- The "one hit per frame" rule (`01-player-core.md` §5) means the shield eats the biggest hit of that frame.
- Gets better as enemy damage scales up (Hard ×1.8 late), which suits an expensive perk.
- HUD: a visible bubble around the player, and a recharge ring next to the perk icon.

### 3.9 Heaven's TP — 0.75×
- **One use.** Press **T** to teleport **instantly** to the Music Room (the player's start point). The perk then disappears and frees its slot; it can be bought again.
- **On arrival:** **1 s of invulnerability** (`HEAVENS_TP_INVULN`, blocks damage and knockback), and latched Hounds fall off.
- **Can't be used during the Round 10 boss fight** (from the gates closing until the boss dies). Pressing T shows *"Heaven is closed."* *(default)*.
- Everything else keeps going: reloads, placed Tech Charges stay where they are, cooldowns. A repair in progress stops (you left its range).
- The Music Room has 3 barricades, so it's an escape to a **known spot**, not to safety.
- Its real cost: while you hold it for an emergency, it takes up a perk slot.

### 3.10 Fast Hands — 1×
- **Reloads take ×0.25 of their time** (`FAST_HANDS_RELOAD_MULT`): 1.2 s → **0.3 s**, Rainbow 1.8 s → **0.45 s**. Stored as a multiplier so it follows if reload times change.
- **Weapon swap 0.1 s → 0.01 s** (`FAST_HANDS_SWITCH_TIME`), basically instant (one frame at 60 fps is 0.017 s).
- **Swap spam with any gun:** at 0.1 s, swap spam only pays off with slower guns (`fire_interval` above ~0.2 s: Sniper, Shotgun, Pulse, Ray Gun, Slime). At 0.01 s it works with **every** gun, fast ones too (e.g. Rifle + Pistol ≈ 200 + 125 DPS). See `01-player-core.md` §7.
- The reload part matters most for one-gun players (great with Sacrifice of Arms) and when both guns are empty at once.
- The Laser, Tech Charge, Boomerang and Saber have no reload, so they only get the faster swap. It doesn't shorten the Laser's overheat lock (that punishment is on purpose).
- **Test note:** with an automatic gun, holding fire while spinning the mouse wheel might make swap spam *too* easy. If so, raise `FAST_HANDS_SWITCH_TIME` (e.g. 0.03–0.05 s) or the price.

### 3.11 Sacrifice of Arms — 2×
- **−1 weapon slot. All your damage ×1.5** (`SACRIFICE_DAMAGE_MULT`): guns, melee, explosions, bleed and burn, the Saber reflect, everything.
- **Coins don't go up.** Coins come from the HP a hit removes (`11-economy.md` §1), so a kill pays the same as always. You kill faster, which only collects the coins sooner.
- Your one gun's ammo lasts about 1.5× longer (fewer bullets per kill), which partly makes up for losing the second gun's ammo.
- **Buying it with 2 guns:** a screen asks which gun to give up (its upgrades are lost). Cancelling cancels the purchase. With 1 gun, you just lose the empty slot.
- **With +1 Weapon Slot:** 3 − 1 = **2 guns at ×1.5 damage**, using 2 perk slots. Allowed. If +1 Weapon Slot is lost later, the gun in the highest slot disappears (§1).
- **Buying it by replacing +1 Weapon Slot** takes 2 slots at once (3 → 1). With 3 guns, the screen asks which **one gun to keep**; the other two are lost. Rare, no extra warning.
- Can't take you below 1 gun slot.
- **Losing it:** the slot comes back **empty**.
- Your own self-damage (Tech Charge, C4) is **not** multiplied.

### 3.12 Barricadman — 0.8×
- **Repair wind-up 1.5 s → 0.5 s**, **1 plank every 0.8 s → 0.4 s**, and **2× coins per plank** (`BARRICADMAN_WINDUP`, `BARRICADMAN_INTERVAL`, `BARRICADMAN_COIN_MULT`).
- Can't be farmed: planks only break when creatures break them, and you still can't repair while a creature is in the closet.
- An economy perk that rewards playing near barricades; it competes with Golden Bullets.

### 3.13 Bob the Builder? — 1.5×
*(The name has the question mark.)* Press **B** to build a plank wall in front of you. The only perk that changes the map.

- **Shape:** **9 × 1 tiles** (`BOB_WALL_LENGTH`), centered **2 tiles in front of you** (`BOB_WALL_DISTANCE`), crosswise to your aim. Corridors are 9 wide, so one wall exactly seals a corridor. It snaps to the tile grid, **horizontal or vertical** (whichever is closer to crosswise) *(default)*.
- **Placement never fails:**
  - From the center outward, the wall **stops at the first wall or obstacle** on each side, so it fits flared corridors and doorways and never jumps through walls.
  - Tiles with a creature (or the player) on them are left as **gaps**.
  - It can't be built on barricade plank rows, closets, stations, machines or the chest; those tiles count as blocked.
- **Planks:** **2 per tile** like a barricade (18 in total). **Pathing:** the flow field treats wall planks as **walkable but expensive** (`BOB_WALL_PATH_COST` = 20 extra tiles per plank tile). If a way around is shorter, creatures take it. Otherwise their path goes through the wall: they walk up to it and break the **same opening as at a barricade** (1 tile / 2 planks for 1-tile creatures, 2 tiles / 4 planks for the others), using their normal `plank_time`, like a barricade. One Zombie takes about 4.8 s, a Tank about 2 s; several attackers are faster. Flow fields update when the wall appears and when planks break.
- **Solid:** it counts as a solid obstacle, so it **blocks Bats** too (they break planks like everyone else), and it **blocks shots both ways**: Skeleton and Splasher shots, and yours.
- **Lasts 20 s** (`BOB_WALL_TIME`), then crumbles. **45 s cooldown** counted from when you build it (`BOB_COOLDOWN`). HUD shows the cooldown next to the perk icon.
- **No coins:** breaking it gives creatures nothing, and you can't repair it.
- **Bosses** break it in one hit. It works in the Round 10 arena as cover against the spider broods.

---

## 4. Controls added by perks

| Key | Perk | Action |
|---|---|---|
| **3** | +1 Weapon Slot | Select slot 3 |
| **T** | Heaven's TP | Teleport to the Music Room (one use) |
| **B** | Bob the Builder? | Build the plank wall |

---

## 5. Station placement

13 stations, one fixed perk each. The rule of thumb: **the more complex the perk, the farther from the start**, and some perks fit their room (Energy Shield and Heaven's TP in the Alchemy Lab, Sacrifice of Arms in the Taxidermy Room). Rooms with 2 stations have them on opposite sides.

| Room | Doors from start | Station | Perk | Map object id |
|---|---:|---|---|---:|
| Music Room | 0 | – | **Quick Fire** | 30 |
| Dining Room | 1 | – | **Barricadman** | 31 |
| Trophy Room | 1 | – | **Speed** | 38 |
| Reception Hall | 2 | right | **Slow Bullets** | 117 |
| Reception Hall | 2 | left | **Golden Bullets** | 45 |
| Garden | 2 | right | **More HP** | 58 |
| Garden | 2 | left | **+1 Weapon Slot** | 57 |
| Taxidermy Room | 3 | – | **Sacrifice of Arms** | 66 |
| Library | 3 | top | **+1 Perk Slot** | 49 |
| Library | 3 | bottom | **Bob the Builder?** | 116 |
| Master Bedroom | 3 | – | **Fast Hands** | 65 |
| Alchemy Lab | 4 | top | **Energy Shield** | 119 |
| Alchemy Lab | 4 | bottom | **Heaven's TP** | 118 |

- The Kitchen (Upgrade Machine) and the Ballroom (Specialis Machine) have no perk station.
- The station's `perk` field in `maps/mansion_final.json` holds the perk's id.

---

## 6. Balance values

All in `balance.py` → `PERKS` section. Prices are multipliers of `PERK_PRICE_UNIT` (the Quick Fire price, set in `11-economy.md`).

| Name | Start value | Meaning |
|---|---|---|
| `PERK_SLOTS` | 3 | Base perk slots |
| `PERK_PRICE_UNIT` | 1,000 | Real price of 1× (Quick Fire) |
| `PERK_PRICES` | see §2 | Price multiplier per perk |
| `QUICK_FIRE_RATE` | 1.2 | `fire_interval` is divided by this |
| `SPEED_PERK_WALK` | +0.15 | Walk speed bonus |
| `SPEED_PERK_SPRINT` | +0.10 | Sprint speed bonus |
| `MORE_HP_BONUS` | 8 HP | +2 hearts |
| `GOLDEN_BAG_SIZE` | 10 | Kills per shuffle bag |
| `GOLDEN_LUCKY_PER_BAG` | 1 | Lucky kills per bag |
| `GOLDEN_BONUS` | 100 | Coins per lucky kill (× `coin_mult`) |
| `SLOW_BULLETS_AMOUNT` | 0.30 | Slow strength (30%) |
| `SLOW_BULLETS_TIME` | 1.5 s | Slow duration, restarted by each hit |
| `PLAYER_SHIELD_RECHARGE` | 20 s | Time from the shield breaking to coming back |
| `HEAVENS_TP_INVULN` | 1.0 s | Invulnerability after teleporting |
| `FAST_HANDS_RELOAD_MULT` | 0.25 | Reload time multiplier |
| `FAST_HANDS_SWITCH_TIME` | 0.01 s | Weapon switch time with the perk |
| `SACRIFICE_DAMAGE_MULT` | 1.5 | Damage multiplier |
| `SACRIFICE_SLOTS_REMOVED` | 1 | Weapon slots taken away |
| `BARRICADMAN_WINDUP` | 0.5 s | Repair wind-up |
| `BARRICADMAN_INTERVAL` | 0.4 s | Time per repaired plank |
| `BARRICADMAN_COIN_MULT` | 2.0 | Coins per plank multiplier |
| `BOB_WALL_LENGTH` | 9 tiles | Wall length |
| `BOB_WALL_DISTANCE` | 2 tiles | Distance from the player to the wall's center line |
| `BOB_PLANKS_PER_TILE` | 2 | Planks per wall tile |
| `BOB_WALL_TIME` | 20 s | How long the wall lasts |
| `BOB_COOLDOWN` | 45 s | Time between walls, counted from building |
| `BOB_WALL_PATH_COST` | 20 tiles | Extra path cost of a wall plank tile in the flow field |

---

## 7. Open questions

- **Perk upgrades** (buying a perk again for an upgrade) — maybe later.
