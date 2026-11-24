# Mortui — 11 · Economy

> Covers: how coins are earned (the coin rule, repairs, extras), expected income per round, the milestones the prices are built on, every price in the game, and the economy balance values.
> Income numbers come from a script over `04-rounds-list.py` (creature counts × scaled HP × the coin rule). Re-run it whenever rounds change.
> Every number is a **balance value** in `balance.py` → `ECONOMY` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Earning coins

### 1.1 The coin rule
> **Every hit pays 0.5 coins per HP it actually removes** (`COINS_PER_HP` = 0.5), × the creature's `coin_mult`.

- A Zombie (100 HP on round 1) pays **50 coins**, whatever kills it.
- A normal hit shows the same coins every time (Pistol +12.5, Rifle +10). **The killing hit only pays for the HP that was left**, so overkill pays nothing extra.
- **Upgrades, perks and crits raise coins per hit together with damage** (an upgraded Pistol hit pays 17). So a kill always pays the same: upgrading never costs income, and Sacrifice of Arms or a Sniper crit don't pay extra either.
- **Every weapon earns the same per kill.** There are no per-weapon coin values any more (the Sniper / Tech Charge 65 override is gone).
- Pierce, explosions and Shotgun pellets pay **per creature hit**, by the same rule. Pierce only collects the coins faster.
- **Damage over time** (bleed, burn) follows the same rule.
- **Pays 0:** Energy Shield hits (they remove no HP), kills by Dragon's Wrath, damage from Bomb Skeleton explosions to other creatures (only the player's damage pays).
- **`coin_mult`:** Bats and Zigzag Bats 0.4, everything else 1.0. **Bosses 1.0**: the Round 10 boss pays about **2,000** (Easy) / 2,500 (Hard), the Round 20 boss about **9,250** / 11,500 (mini-blob hits pay for the HP they remove too).
- Coins are stored as a **decimal number** and the HUD shows them **rounded down** *(default)*. Pop-ups show the rounded value.

**Why this rule** (analysis done for this doc):
- With fixed coins per hit, one-shot weapons paid per creature, not per HP: the Sniper paid **5×** too much on a Bat and **3×** on a Hound, but too little on a Tank. No single value could fix both.
- Upgrades didn't raise coins per hit, so a player upgrading on time earned about **40% less** over a match than one who never upgraded. The intended path was punished.
- With this rule, **income per round is almost one fixed number**, which makes the economy easy to plan.

### 1.2 Other income
| Source | Value |
|---|---|
| **Starting coins** | **200** |
| **Repairing** | **15 coins per plank** (`BARRICADE_REPAIR_COINS`), flat all game. Barricadman ×2 = 30 |
| **Golden Bullets** | **+100** × `coin_mult` per lucky kill (1 in every 10 kills) |
| **Rota Fortunae** | 0 on average (fair odds) |

### 1.3 Repairs
Planks only break again after you repair them, so repair income depends on how much the player repairs. Model (Easy), assuming each used barricade loses 4 planks:

| Player | Planks per round | At 15 coins |
|---|---|---|
| **Lazy** (only in the 10 s break, ~2 barricades) | ~8 | ~120 |
| **Active** (also half their room's barricades after each wave) | ~26–38 | ~390–570 |
| **Max** (their room's barricades after every wave) | ~44–68 | ~660–1,020 |

Repair income compared to kill income, **active** player: rounds 1–5 **+56%**, 6–10 +21%, 11–15 +13%, 16–20 +8%.

- **Strong early on purpose:** repairing is hard and annoying, so it's the way to get ahead early. An active repairer reaches the round 6 package about **1–2 rounds early**.
- Milestones (§3) are built on **kill coins only**, so a player who barely repairs still hits them.

---

## 2. Income per round

Kill coins only (no starting coins, repairs or Golden Bullets).

| Round | Easy | Easy total | Hard | Hard total |
|---|---:|---:|---:|---:|
| 1 | 450 | 450 | 720 | 720 |
| 2 | 600 | 1,050 | 900 | 1,620 |
| 3 | 698 | 1,748 | 1,056 | 2,676 |
| 4 | 585 | 2,332 | 927 | 3,603 |
| 5 | 990 | 3,322 | 1,464 | 5,067 |
| 6 | 1,446 | 4,768 | 2,224 | 7,291 |
| 7 | 1,279 | 6,048 | 2,084 | 9,375 |
| 8 | 1,268 | 7,315 | 2,000 | 11,375 |
| 9 | 1,890 | 9,205 | 2,948 | 14,323 |
| 10 *(boss)* | 4,766 | 13,971 | 6,732 | 21,055 |
| 11 | 2,904 | 16,875 | 4,350 | 25,405 |
| 12 | 2,850 | 19,725 | 4,110 | 29,515 |
| 13 | 2,676 | 22,401 | 3,960 | 33,475 |
| 14 | 4,138 | 26,539 | 5,900 | 39,375 |
| 15 | 4,840 | 31,379 | 6,960 | 46,335 |
| 16 | 4,580 | 35,959 | 7,525 | 53,860 |
| 17 | 4,785 | 40,744 | 7,378 | 61,238 |
| 18 | 7,575 | 48,319 | 11,526 | 72,764 |
| 19 | 7,600 | 55,919 | 11,371 | 84,136 |
| 20 *(boss)* | 10,835 | 66,754 | 14,354 | 98,489 |

- **Prices are set on Easy.** Hard earns about **1.5×** with the same prices, so Hard players reach every milestone about 1–3 rounds early. Intended (`00-general-design.md` §2).
- Small losses not counted: Bombers that blow themselves up and Dragon's Wrath kills pay nothing (about −5%).

---

## 3. Milestones

The prices are built from two milestones (Easy, kill coins only):

**Round 6 — power.** By the end of round 6 the player can afford:
- the **3 doors** to a power room (every power room is 2 × Tier 1 + 1 × Tier 2 away): 2,225
- the **power** (3 attempts): 875
- **1 chest roll**: 700
- **2 weak armor pieces** (a big + a small one): 1,050
- **Total 4,850**, against 4,968 (income + starting coins) ✅

**Round 18 — the full build.** By the end of round 18, about **92%** of the income buys:
- **every door** (11): 8,750
- the **power**: 875
- **16 armor points** (2 strong + 2 weak pieces): 3,600
- **5 chest rolls**: 3,500
- **3 perks at 1×**: 3,000
- **2 ammo refills**: 2,000
- **3 weapons fully upgraded** (base price): 23,400
- **Total 45,125 = 93%** of 48,319 ✅ (the rest: rerolls, Dragon's Wrath, gambling; repairs come on top)

**Timing check** (no middle milestones needed): U1 is affordable around **round 7–8** (HP step at 6), U2 around **round 11–12** (step at 11), and the three U3s about one per round in **rounds 16–18** (step at 16).

---

## 4. Prices

### 4.1 Doors
Ratios **0.75 / 1 / 1.3 / 1.75** of the Tier 1 price.

| Tier | Doors | Price |
|---|---|---:|
| Tier 0 | Dining Room ↔ Kitchen | **500** |
| Tier 1 | Music ↔ Dining, Music ↔ Trophy, Dining ↔ Garden, Trophy ↔ Reception | **675** |
| Tier 2 | Garden ↔ Library, Reception ↔ Library, Garden ↔ Master Bedroom, Master Bedroom ↔ Taxidermy, Reception ↔ Taxidermy | **875** |
| Tier 3 | Taxidermy ↔ Alchemy Lab | **1,175** |

All 11 doors: **8,750**.

### 4.2 Power
- **875**, paid on Start, covers 3 attempts. Paying again after 3 failed attempts costs the **same 875**.

### 4.3 Lucky chest
| Option | Multiplier | Price |
|---|---|---:|
| Normal | 1× | **700** |
| Eliminate | 1.5× | **1,050** |
| Pick | 2.5× | **1,750** |
| Exact | 4× | **2,800** |

Fixed for the whole match (`06-lucky-chest.md`).

### 4.4 Armor
**Rule:** combos with the same defense points cost the same (e.g. 2 strong small + 2 weak big = 2 strong big + 2 weak small). So every point costs the same (**175**), and strong pieces add a **flat tax of 400** per piece. On average strong armor costs about **1.46×** per point.

| Piece | Weak | Strong |
|---|---:|---:|
| Helmet (small) | 2 pts → **350** | 4 pts → **1,100** |
| Chestplate (big) | 4 pts → **700** | 6 pts → **1,450** |
| Leggings (big) | 4 pts → **700** | 6 pts → **1,450** |
| Boots (small) | 2 pts → **350** | 4 pts → **1,100** |
| **Full set** | 12 pts → **2,100** | 20 pts → **5,100** |

Check: 2 strong small + 2 weak big = 2,200 + 1,400 = **3,600** = 2 strong big + 2 weak small = 2,900 + 700. Buying a strong piece replaces the weak one; the weak one isn't refunded.

### 4.5 Weapon upgrades
Base **U1 1,500 · U2 2,700 · U3 3,600** (ratios **1 : 1.8 : 2.4**; U1 ≈ 2 chest rolls). Each weapon has a small adjustment for how good its upgrades are (the Pistol and Knife are cheaper because everyone starts with them). Rounded to 25.

| Weapon | Adjustment | U1 | U2 | U3 | Total |
|---|---:|---:|---:|---:|---:|
| Pistol | −20% | 1,200 | 2,150 | 2,875 | 6,225 |
| Knife | −20% | 1,200 | 2,150 | 2,875 | 6,225 |
| Rainbow Rifle | −10% | 1,350 | 2,425 | 3,250 | 7,025 |
| Red Light Saber | −10% | 1,350 | 2,425 | 3,250 | 7,025 |
| Rifle | −5% | 1,425 | 2,575 | 3,425 | 7,425 |
| Shotgun | −5% | 1,425 | 2,575 | 3,425 | 7,425 |
| Sniper | 0 | 1,500 | 2,700 | 3,600 | 7,800 |
| Pulse Cannon | 0 | 1,500 | 2,700 | 3,600 | 7,800 |
| Laser Pistol | 0 | 1,500 | 2,700 | 3,600 | 7,800 |
| Robotic Boomerang | 0 | 1,500 | 2,700 | 3,600 | 7,800 |
| Ray Gun | +5% | 1,575 | 2,825 | 3,775 | 8,175 |
| Slime Gun | +5% | 1,575 | 2,825 | 3,775 | 8,175 |
| Hammer | +5% | 1,575 | 2,825 | 3,775 | 8,175 |
| Tech Charge | +10% | 1,650 | 2,975 | 3,950 | 8,575 |

- The Laser and Boomerang stay at 0 even with infinite ammo: every upgrade also **refills ammo** (worth about an ammo refill for other guns), which is worth nothing to them. The two effects cancel out.

### 4.6 Perks
1× = **1,000** (1.5 chest rolls), the Quick Fire price.

| Perk | × | Price |
|---|---:|---:|
| +1 Perk Slot | 0.4 | **400** |
| Slow Bullets | 0.75 | **750** |
| Heaven's TP (each purchase) | 0.75 | **750** |
| Barricadman | 0.8 | **800** |
| Quick Fire | 1 | **1,000** |
| Speed | 1 | **1,000** |
| Fast Hands | 1 | **1,000** |
| Golden Bullets | 1.3 | **1,300** |
| More HP | 1.5 | **1,500** |
| Bob the Builder? | 1.5 | **1,500** |
| +1 Weapon Slot | 1.75 | **1,750** |
| Energy Shield | 2 | **2,000** |
| Sacrifice of Arms | 2 | **2,000** |

- **Golden Bullets** earns about **220–440 coins per round** on Easy from round 6 on (1 in 10 kills lucky at +100, Bats 40), so bought at round 6 it pays for itself by the end of **round 10** on Easy (round 9 on Hard), about 4–5 rounds.

### 4.7 Specialis Machine & Rota Fortunae
| Thing | Price |
|---|---:|
| Ammo refill | **1,000** |
| Dragon's Wrath | **4,000** (1 per round) |
| Rota Fortunae max bet | **3,000** per spin (min 10, steps of 10) |

---

## 5. Balance values

All in `balance.py` → `ECONOMY` section (some live in their own section, noted).

| Name | Start value | Meaning |
|---|---|---|
| `COINS_PER_HP` | 0.5 | Coins per point of HP a hit removes (all weapons, damage over time included) |
| `STARTING_COINS` | 200 | Coins at match start |
| `BARRICADE_REPAIR_COINS` | 15 | Coins per repaired plank |
| `BOSS_COIN_MULT` | 1.0 | `coin_mult` of both bosses |
| `DOOR_PRICE_TIER_0..3` | 500 / 675 / 875 / 1,175 | Door prices (map section) |
| `POWER_PRICE` | 875 | Power, 3 attempts (power section) |
| `CHEST_PRICE` | 700 | Normal roll (chest section; options are multipliers) |
| `ARMOR_PRICE_PER_POINT` | 175 | Price per defense point |
| `ARMOR_STRONG_TAX` | 400 | Flat extra per strong piece |
| `UPGRADE_BASE_PRICES` | 1,500 / 2,700 / 3,600 | U1 / U2 / U3 before the weapon adjustment |
| `UPGRADE_PRICE_MULT` | per weapon (§4.5) | Weapon adjustment (0.8 … 1.1) |
| `PRICE_ROUNDING` | 25 | Computed prices round to this |
| `PERK_PRICE_UNIT` | 1,000 | Price of 1× (perks section) |
| `GOLDEN_BONUS` | 100 | Coins per lucky kill (perks section) |
| `AMMO_REFILL_PRICE` | 1,000 | Specialis ammo refill (machines section) |
| `DRAGONS_WRATH_PRICE` | 4,000 | Specialis Dragon's Wrath (machines section) |
| `GAMBLE_MAX_BET` | 3,000 | Biggest bet per spin (machines section) |

---

## 6. Notes for testing

- Everything here is built on the income script. If rounds change, re-run it and check the two milestones.
- **Repairs** are deliberately strong early (an active repairer gets ahead by 1–2 rounds). If players power-rush too fast, lower the repair coins first.
- **Barricadman** doubles repair coins: worth watching, but like every perk it only comes after the power (about round 6), when repairs are already a smaller share of income, so it should be fine.
- Watch whether late-game coins pile up with nothing to buy. The sinks are rerolls, Dragon's Wrath, ammo refills and gambling.
