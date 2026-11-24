# Mortui — 10 · Machines

> Covers: how machine and station menus work (pausing vs non-pausing), the Upgrade Machine, the Specialis Machine (Ammo refill, Dragon's Wrath), the Rota Fortunae gambling wheel, and the round 8 message.
> Upgrade contents → [`05-weapons.md`](05-weapons.md) §6. Machine locations → [`02-map-and-rooms.md`](02-map-and-rooms.md) §6. **All prices** → `11-economy.md`.
> Every number is a **balance value** in `balance.py` → `MACHINES` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Menus: pausing vs non-pausing

Every menu is one of two kinds, and **where it sits on screen tells the player which kind it is**:

| Kind | Menus | Position | Game |
|---|---|---|---|
| **Pausing** | Lucky chest menu, power task, Esc pause menu | **Centered** | Paused |
| **Non-pausing** | Perk stations (incl. the replace screen), Upgrade Machine, Specialis Machine, Rota Fortunae | **Side panel (left side of the screen)** | Keeps running |

Pausing menus are the big ones with many choices (the chest is a main feature). Everything else is quick and happens while the round goes on.

**Non-pausing menu rules (all of them):**
- Opened with **E** at the station or machine.
- **You can move (WASD), but you can't shoot or swing**: the mouse belongs to the menu. The character keeps facing the mouse.
- **Leaving range closes it:** interact range **+1 tile** (`MENU_CLOSE_MARGIN`), so it doesn't flicker shut at the edge.
- **1 / 2 / 3 / Q select things inside the menu** (e.g. weapons in the upgrade menu) instead of switching weapons.
- **E buys** the selected thing, on key-down only (holding E from opening the menu never buys, `01-player-core.md` §8). A Buy button does the same.
- **Esc** closes the menu. A second Esc opens the pause menu.
- Taking damage **doesn't close** it. Reloads, cooldowns and everything else keep going.
- Things you can't afford show their price in **red** and a grayed-out Buy button.

---

## 2. Upgrade Machine (Kitchen, power required)

### Menu
- **Weapon list:** your guns and your melee weapon, each with its key (**1 / 2 / 3 / Q**) and how many upgrades it has. The menu **starts on the weapon you're holding**. Click or press the key to choose another, so you can upgrade any weapon you own, not only the one in your hands.
- **The upgrade track:** **3 squares with arrows between them** (U1 → U2 → U3):
  - **Bought** upgrades: filled in with a check mark. They can still be selected to read what they do.
  - **Next** upgrade: shows its **description** and **price**.
  - **Upgrades after the next one:** **locked**, grayed out, with a lock icon and no description.
  - All 3 bought: the track shows **MAX**.
- **Buying:** Buy button or E. The square becomes "bought" and the next one unlocks and shows its description.
- Upgrades are in a fixed order (`05-weapons.md` §6), so there's no choice to make, only "buy the next one".

### Effects of buying
- **Refills that weapon:** magazine + reserve (a running reload ends), the Saber battery, the Tech Charge charges. The Laser's heat resets to 0 *(default)*.
- Upgrades are **lost if the weapon is replaced**.

### Descriptions
- Short, player-facing text for every upgrade (two lines at most), written from `05-weapons.md` §6. Example: *"Rear shot: right click fires a shot behind you at half damage."*
- The texts are drafted later (with the HUD / menus doc).

### Prices (→ `11-economy.md`)
- **Same tier, similar price for every weapon.** One base price per tier, with only small per-weapon adjustments.
- **U1 is clearly the cheapest:** base **U1 1,500 · U2 2,700 · U3 3,600** (1 : 1.8 : 2.4), adjusted per weapon from −20% (Pistol, Knife) to +10% (Tech Charge). Full table → `11-economy.md` §4.5.
- Each tier should be affordable around the round its HP step starts (rounds **6, 11, 16**, `04-rounds-and-difficulty.md` §4).

---

## 3. Specialis Machine (Ballroom, power required)

The Ballroom opens at round 10, so the Specialis Machine is the reward for beating the Round 10 boss. It also works **during** that fight if the power is on.

### Menu
- **Two cards:** Ammo refill and Dragon's Wrath. Selecting a card shows its description and price; Buy / E buys it.
- **Ammo refill** is grayed out when all your ammo is already full.
- **Dragon's Wrath** shows *"Used this round"* after its one use. If no creature is in range, the card warns *"No creatures nearby"* (you can still buy it) *(default)*.

### Ammo refill
- Fills the **magazine and reserve of every gun** you own (a running reload ends), the **Saber battery** and the **Tech Charge charges**. The Laser and Boomerang have no ammo.
- Same as a Max Ammo drop, but bought.

### Dragon's Wrath
- **Kills every creature within 12 tiles** of you (`DRAGONS_WRATH_RADIUS`), at once, **on purchase**. A creature counts if any part of its hitbox is inside the radius.
- **Walls don't block it**, and it **kills creatures inside barricades** too (otherwise they'd walk out right after).
- **It kills, it doesn't deal damage:** Energy Shields don't stop it.
- **No coins** for its kills, and they don't count for Golden Bullets. They **do count** toward finishing the round.
- **Doesn't affect bosses.** The Round 20 mini-blobs count as part of the boss and are also safe. The Round 10 spider broods are normal creatures and die.
- Creatures that haven't spawned yet still come later.
- **Limit: 1 per round** (`DRAGONS_WRATH_PER_ROUND`). The counter resets when a new round starts.
- **Price: 4,000.**
- Visual: a ring of dragon fire bursting out from the player to the full radius.

---

## 4. Rota Fortunae (Alchemy Lab, power required)

A gambling machine: bet coins on a wheel, win more or lose them. **The odds are perfectly fair**: every bet pays back exactly what you put in, on average. No house edge, unlike a real casino.

### The two wheels

| Wheel | Segments | Bet | Chance | Pays (bet ×) |
|---|---|---|---|---|
| **Even wheel** | 6 red, 6 black | Red or Black | 1/2 | **×2** |
| **Lopsided wheel** | 4 red, 8 black | Black | 2/3 | **×1.5** |
| | | Red | 1/3 | **×3** |

- Fair check: ½ × 2 = ⅔ × 1.5 = ⅓ × 3 = **1**.
- "Pays ×2" means a winning bet of 100 gives back **200** (+100 profit). A losing bet is gone.
- The odds and payouts are **printed on the machine**.
- **Pure random**, no shuffle bag. A shuffle bag would make results predictable, and players could track them to bet only when a win is due.

### Menu (non-pausing side panel, §1)
1. Choose a **wheel** (Even / Lopsided).
2. Choose a **color**. The menu shows the chance and payout for that choice.
3. Set the **bet**: in steps of **10** (`GAMBLE_BET_STEP`, so ×1.5 always gives whole coins), with −/+ buttons and a **Max** button (= the lower of your coins and the max bet). Minimum bet 10 (`GAMBLE_MIN_BET`).
4. Press **Spin**: the bet is paid and **the menu closes**.

### The spin
- A **medium wheel panel** appears in a **corner of the HUD** (not covering the middle of the screen; exact corner → HUD doc), big enough to see it spin and where it stops. The machine's sprite in the world spins too.
- The spin takes about **3 s** (`GAMBLE_SPIN_TIME`). The game doesn't pause: you can move and fight meanwhile.
- When it stops, the panel shows the **color it landed on** and the **result**: **"+100"** in gold or **"−200"** in red. Then it fades out.
- The result counts **even if you walk away** or are in another menu.
- **One spin at a time:** the menu can't be opened while the wheel is spinning.

### The limit: max bet per spin
- **`GAMBLE_MAX_BET` = 3,000** is the **only limit**. No limit on how often you play.
- Why that's enough: with fair odds, no strategy wins on average, so playing a lot can't be abused. The only danger is **big swings** (one lucky ×3 on a huge bet skipping the economy), and the max bet stops that.
- The spin time is a natural brake too: the Alchemy Lab is a dead end with 2 barricades, so gambling during a round is risky.

---

## 5. Round 8 message

- When **round 8 ends**, a message appears, in the same style as the power hint (`07-power.md`):
  *"Some say you can gamble all your coins in the lab..."*
- Shown **every match** *(default)* (unlike the power hint, which only shows in a player's first 2 matches). It's flavor and a hint at Rota Fortunae.
- `GAMBLE_HINT_AFTER_ROUND` = 8.

---

## 6. Balance values

All in `balance.py` → `MACHINES` section (prices in the economy section).

| Name | Start value | Meaning |
|---|---|---|
| `MENU_CLOSE_MARGIN` | 1 tile | Extra distance past interact range before a non-pausing menu closes |
| `UPGRADE_PRICES` | `11-economy.md` §4.5 | Price per weapon per tier |
| `AMMO_REFILL_PRICE` | 1,000 | Specialis ammo refill price |
| `DRAGONS_WRATH_PRICE` | 4,000 | Very expensive |
| `DRAGONS_WRATH_RADIUS` | 12 tiles | Kill radius |
| `DRAGONS_WRATH_PER_ROUND` | 1 | Uses per round |
| `GAMBLE_WHEELS` | even: 6 red / 6 black; lopsided: 4 red / 8 black | Wheel segments |
| `GAMBLE_PAYOUTS` | even ×2 / ×2; lopsided black ×1.5, red ×3 | Payout per bet |
| `GAMBLE_MIN_BET` | 10 | Smallest bet |
| `GAMBLE_BET_STEP` | 10 | Bets go up and down by this |
| `GAMBLE_MAX_BET` | 3,000 | Biggest bet per spin |
| `GAMBLE_SPIN_TIME` | 3.0 s | How long the wheel spins |
| `GAMBLE_HINT_AFTER_ROUND` | 8 | Round after which the gambling message appears |

**Load check:** for every wheel and color, chance × payout must equal **1** (fair odds), otherwise `balance.py` refuses to load.

---

## 7. Open questions

- **Rota Fortunae's spot** in the Alchemy Lab (`maps/mansion_final.json`).
- **Upgrade description texts** for all 14 weapons (with the HUD / menus doc).
