# Mortui — 01 · Player Core

> Covers: movement, sprint, health & regen, armor & defense, getting hit, melee slot & knife, weapon handling, controls, camera & screen.
> Every number in this document is a **balance value** that lives in `balance.py` (see [Balance values](#10-balance-values)). Values marked **TBD** are set during testing.
> *(default)* = small detail filled in during the design review, not explicitly decided. Change freely.

---

## 1. Starting state

At the start of a match the player has:
- **20 HP** (5 full hearts)
- **0 defense** (no armor)
- **Pistol** in weapon slot 1, weapon slot 2 empty. The pistol has **much more reserve ammo** than other guns (not unlimited). Exact numbers → weapons doc.
- **Knife** in the **melee slot** (separate from the weapon slots)
- Starting coins: **200** (`11-economy.md`)

---

## 2. Movement

| Rule | Decision |
|---|---|
| Input | WASD |
| Feel | **Snappy**: reaches full speed almost instantly and stops almost instantly. No sliding/ice feel. Acceleration and deceleration are separate values (`PLAYER_ACCEL_TIME`, `PLAYER_DECEL_TIME`), tuned after implementation |
| Opposite keys | W+S (or A+D) held together **cancel out** on that axis |
| Diagonals | Normalized: diagonal speed = straight speed |
| Walls | Player **slides along walls** when moving into them at an angle, never sticks |
| Speed | Faster than a basic zombie, slower than fast creatures (whether fast creatures beat walk or sprint speed → enemies doc) |
| Gun weight | None: every weapon moves at the same speed |
| Body blocking | Creatures are solid and **push** the player. Creatures also **block each other** (they don't stack on one spot). The player stays body-blocked while invulnerable. You can get surrounded and trapped |
| Facing | The character always faces the mouse cursor |
| Hitbox | A circle, slightly smaller than the sprite |

Speeds are measured in **tiles per second** so they stay correct if the tile size changes.
All movement uses **delta time**, so the game plays the same at any frame rate.

### Sprint
- **Hold Shift** to sprint (hold, not toggle).
- Sprint only counts **while moving**. Holding Shift while standing still is not sprinting (you can shoot).
- Works in **any direction**, including backwards while aiming the other way.
- Speed × **1.5**. **Unlimited**, no stamina.
- Speed bonuses (the Speed perk, some upgrades) are **added** to the walk and sprint multipliers, with separate walk / sprint values (`05-weapons.md` §2).
- While sprinting:
  - ❌ cannot shoot guns
  - ✅ can swing the melee weapon
  - ✅ can **start** a reload (R), and reloads keep going
- Holding fire with an **automatic** gun while sprinting: firing **resumes** as soon as sprint ends (Shift released or movement stops). Semi-automatic guns need a new click *(default)*.

---

## 3. Health & regen

- **5 hearts × 4 pieces = 20 HP.** The More HP perk adds hearts beyond 5, so the HUD must support more than 5 hearts.
  - Buying More HP **fills** the new hearts immediately.
  - Losing More HP (perk replaced) **lowers current HP to the new max** if it is above it.
- Each piece is ¼ of a heart. Visually, missing pieces look like **broken chunks**, not a heart cut into perfect quarters.
- HP is stored internally as a **decimal number** (armor creates fractional damage). The hearts display **rounds up** to the nearest ¼, so the player never sees empty hearts while still alive.
- HP below a tiny value (`DEATH_EPSILON`) counts as **0**. This prevents a leftover like 0.0000001 HP showing a ¼ heart.
- **HP reaches 0 → death → game over.**

### Regen
1. After **10 s** without taking damage, regen starts and the **first pulse happens right away** (at 10 s).
2. Then heals **4 HP** (1 full heart) every **1.5 s** until full. A pulse never goes above max HP.
3. Taking any damage resets the 10 s timer.

From almost dead to full (5 pulses at 10, 11.5, 13, 14.5, 16 s): **16 s**.

---

## 4. Armor & defense

### Display
- **5 shields × 4 pieces = 20 defense points** maximum, shown next to the hearts like Minecraft.

### Pieces
| Piece | Weak | Strong |
|---|---|---|
| Helmet | 2 | 4 |
| Chestplate | 4 | 6 |
| Leggings | 4 | 6 |
| Boots | 2 | 4 |
| **Full set** | **12** | **20** |

- Bought at armor stations around the map, any time (no power needed). Prices: weak 350 (small) / 700 (big), strong 1,100 / 1,450 (`11-economy.md` §4.4).
- Buying the strong version of a piece replaces the weak one.
- Armor never breaks.

### Defense formula: linear %
Each defense point blocks **3%** of incoming damage.

```
reduction    = min(defense × DEFENSE_PER_POINT, MAX_DAMAGE_REDUCTION)
final_damage = raw_damage × (1 − reduction)
```

| Defense | Reduction |
|---|---|
| 0 | 0% |
| 4 | 12% |
| 12 (full weak) | 36% |
| 20 (full strong) | 60% |

`MAX_DAMAGE_REDUCTION` (0.6) is a safety cap in case perks or upgrades add defense later.

**Proposed for the enemies doc:** an `armor_pierce` stat per creature (default 0; e.g. a boss with 0.5 ignores half your defense). It is applied **before** the cap:
```
effective_defense = defense × (1 − armor_pierce)
reduction         = min(effective_defense × DEFENSE_PER_POINT, MAX_DAMAGE_REDUCTION)
```

---

## 5. Getting hit

- Creatures have an attack **wind-up** (you can see it coming) and a **cooldown** after attacking. Exact values per creature → enemies doc.
- **One hit per frame:** if several attacks land in the same frame, only one counts: the one that deals the most damage after armor *(default)*.
- After taking a hit, the player is **invulnerable for 0.2 s**. Invulnerability blocks **both damage and knockback**. It does **not** stop body blocking or creatures pushing you.
- **Knockback:**
  - A push directed **away from the attacker's center**.
  - It is a velocity that **slows down over time** (`HIT_KNOCKBACK` start speed, `KNOCKBACK_DECAY`).
  - It collides with walls like normal movement (slides, never passes through).
  - `HIT_KNOCKBACK_MAX` caps the total knockback speed when a new hit lands (more than 0.2 s after the last one) while the previous push is still going.
- Being hit resets the regen timer.

---

## 6. Melee slot & knife

The player has one **melee slot**, separate from the weapon slots. It is **never empty**. It starts with the **knife**.
The 1–2 other melee weapons come from the **lucky chest** and **replace** whatever is in the melee slot. **The knife can be lost** this way, and the replaced weapon's upgrades are lost with it.

The rules below are for the knife. Other melee weapons follow the same rules with their own stats (weapons doc), except that the **Red Light Saber doesn't cancel wind-ups** and uses a battery (`05-weapons.md` §4).

| Rule | Decision |
|---|---|
| Equip | **Q** switches to the melee weapon. **Q again** returns to your last gun |
| Attack | **Left click** swings toward the aim direction. One swing per click (holding doesn't auto-swing) *(default)* |
| Hit timing | The hit lands after a **small delay** (`KNIFE_HIT_DELAY`), so the swing reads visually |
| Hit area | A **short arc** in front of the player. Can hit **several enemies** per swing, each enemy **at most once** per swing. Checked against the enemies' hitbox circles |
| Walls | The swing **does not go through walls**. It **does** reach through barricade gaps (see below) |
| Main purpose | **Knockback.** Low damage: it's a "get off me" tool |
| Knockback | Pushes enemies away from the player, **bosses included** |
| Cooldown | **2 s** between swings, counted from the swing. It **keeps counting while you hold a gun** (swing → swap to gun → wait 2 s → swap back → can swing right away) |
| Interrupt | A knife hit **cancels a creature's attack wind-up** (whether boss wind-ups can be cancelled → enemies doc) |
| Coins | Melee hits give coins |
| While sprinting | Allowed |
| Damage | Set in the weapons doc, alongside the guns |
| Upgrades | Can be upgraded at the upgrade machine (tree → weapons doc) |

### Melee and barricades
- Creatures **inside** a barricade (still breaking planks) **can** be hit: the hit deals damage, gives coins, and knocks them back deeper into the barricade.
- Once a creature **leaves** the barricade, it "falls down a step" and can **never go back in**.
- Guns still cannot shoot through the barricade gaps. Only melee reaches in.

---

## 7. Weapons handling (player side)

Full gun rules → weapons doc. What belongs to the player core:

- **Weapon switch time: 0.1 s** (0.01 s with the Fast Hands perk).
- Pressing **1/2/3** for an **empty slot** or for the **gun you already hold**: nothing happens.
- **Mouse wheel** cycles through **guns only** (not the melee slot) and skips empty slots. While holding the melee weapon, the wheel switches back to your last gun *(default)*.
- **Shooting:** left click. Automatic guns fire while held, semi-automatic guns fire once per click.

### Reloading
- Starts with **R**, or **automatically** when you click with an empty magazine (if you have reserve ammo).
- Once started, a reload **cannot be cancelled by shooting**.
- **A reload never stops.** Switching weapons (melee included), sprinting, repairing: it keeps going in the background and finishes on its own. Each gun has its **own reload timer**, so two guns can reload at the same time.
- A reload only ends early when something **fills the magazine** (Max Ammo, an upgrade, the ammo refill), or when the gun leaves your hands (replaced, or lost with a perk).
- Reloads **never start by themselves**: only R or clicking with an empty magazine, on the gun you're holding. Holstering an empty gun doesn't start its reload. So **reload-swap** (R, then swap) is a small skill.

### Gun cooldowns and swap spam
- A gun's **`fire_interval` keeps counting while it's holstered** (like the knife cooldown and the Laser's heat). Swapping back to a gun that's ready lets you fire it right away.
- This makes **swap spam** a high-skill strategy: alternating two guns fires each at its own rate, so you get about **both guns' DPS combined** (e.g. Sniper + Shotgun). Ammo is the limit.
- At 0.1 s per swap it pays off with slower guns (`fire_interval` above ~0.2 s: Sniper, Shotgun, Pulse, Ray Gun, Slime). With Fast Hands (0.01 s) it works with every gun (`09-perks.md` §3.10).

### Max Ammo pickup
- **Instantly** fills the magazine **and** reserve of **every** gun you own. Any running reload ends (the gun is already full).

---

## 8. Controls

| Action | Input |
|---|---|
| Move | W A S D |
| Aim | Mouse |
| Shoot / swing | Left click (hold for automatic guns) |
| Sprint | Hold Shift (only while moving) |
| Reload | R |
| Interact | E: hold to repair, press to buy / open / read |
| Weapon slots | 1 / 2 / 3 (3 only with the +1 Weapon Slot perk) |
| Melee weapon | Q (Q again → back to last gun) |
| Cycle guns | Mouse wheel (guns only) |
| Expand minimap | **Hold** Tab |
| Pause menu | Esc |
| Right click | Weapon-specific action, only for the weapon you're holding: Tech Charge detonate, plus some upgrades (Ray Gun rear shot, Pulse recall, Boomerang spin, Knife stab). See `05-weapons.md` §2 |
| F | Dispose the weapon waiting on the lucky chest (`06-lucky-chest.md`) |
| C | Toggle the clue panel (`07-power.md`) |
| T | Heaven's TP perk: teleport to the Music Room, one use (`09-perks.md`) |
| B | Bob the Builder? perk: build a plank wall (`09-perks.md`) |

### Interacting
- **Priority:** when several interactables are in range, E acts on the **closest** one. An on-screen prompt shows what will happen ("Hold E to repair", "Press E – Open door: 750").
- **Press actions** (buy, open, read) trigger **only on key-down**. Holding E never triggers a purchase.
- **Menus:** pausing menus (lucky chest, power task, pause) are centered. Station and machine menus don't pause and are side panels: you can move but not shoot, 1 / 2 / 3 / Q select inside the menu, Esc or walking away closes them (`10-machines.md` §1).
- **Repairing (hold E):**
  - When you start holding E on a barricade, you **lock onto that barricade** until you release E. Other interactables are ignored meanwhile.
  - You **can move and shoot** while repairing.
  - Moving out of range **stops** repairing. Progress on the current plank is **kept**, not reset.
  - You **cannot repair** while **any creature is inside** that barricade.
  - Coins are given per completed plank *(default)*.

---

## 9. Camera & screen

- **Camera** follows the player and leans slightly toward the mouse, so you see more in the aim direction.
  - The lean uses the mouse's offset from the **screen center** (not world position), so it doesn't feed back on itself *(default)*.
  - Smoothing is frame-rate independent.
  - Lean amount and smoothing are balance values, **tuned by testing**.
- **Internal surface:** the game draws to a fixed-size **16:9** surface, then scales it to the window / fullscreen with **black bars** if the window isn't 16:9. The exact internal resolution depends on the art style → visuals doc.
- **Aiming:** the mouse position is converted from window → internal surface (undo the bars and scaling) → world (add the camera position). Otherwise the character aims beside the cursor.
- **Target:** 60 FPS, delta-time based, with delta time capped (see general doc §3).

---

## 10. Balance values

All in `balance.py` → `PLAYER` section (and `KNIFE`, `CAMERA`). **TBD** values are set while testing.

| Name | Start value | Meaning |
|---|---|---|
| `PLAYER_MAX_HP` | 20 | Base max HP (5 hearts) |
| `DEATH_EPSILON` | 0.001 | HP below this counts as 0 |
| `REGEN_DELAY` | 10.0 s | Time without damage before the first pulse |
| `REGEN_AMOUNT` | 4 HP | HP healed per pulse |
| `REGEN_INTERVAL` | 1.5 s | Time between pulses |
| `PLAYER_SPEED` | TBD tiles/s | Base walk speed |
| `PLAYER_ACCEL_TIME` | ~0.05 s | Time to reach full speed (snappy) |
| `PLAYER_DECEL_TIME` | TBD | Time to stop (tweak after implementation) |
| `SPRINT_MULTIPLIER` | 1.5 | Sprint speed multiplier |
| `PLAYER_HITBOX_RADIUS` | TBD | Collision circle size (smaller than sprite) |
| `INVULN_TIME` | 0.2 s | Invulnerability after a hit (blocks damage and knockback) |
| `HIT_KNOCKBACK` | small, TBD | Start speed of the knockback push |
| `KNOCKBACK_DECAY` | TBD | How fast the push slows down |
| `HIT_KNOCKBACK_MAX` | TBD | Max knockback speed when pushes stack |
| `DEFENSE_PER_POINT` | 0.03 | Damage blocked per defense point |
| `MAX_DAMAGE_REDUCTION` | 0.60 | Safety cap on reduction |
| `ARMOR_WEAK` | helmet 2, chest 4, legs 4, boots 2 | Weak armor defense |
| `ARMOR_STRONG` | helmet 4, chest 6, legs 6, boots 4 | Strong armor defense |
| `WEAPON_SWITCH_TIME` | 0.1 s | Time to switch weapons |
| `KNIFE_COOLDOWN` | 2.0 s | Time between swings |
| `KNIFE_HIT_DELAY` | 0.10 s | Delay between click and hit |
| `KNIFE_ARC` | 90° | Width of the swing |
| `KNIFE_RANGE` | 1.6 tiles | Reach of the swing |
| `KNIFE_KNOCKBACK` | 3.0 tiles | How far enemies are pushed |
| `INTERACT_RADIUS` | TBD | How close you must be to interact |
| `CAMERA_LOOKAHEAD` | TBD | How much the camera leans toward the mouse |
| `CAMERA_SMOOTHING` | TBD | How smoothly the camera follows |

---

## 11. Open questions

None for the player core. Moved to the enemies doc:
- Are fast creatures faster than the player's walk speed or sprint speed?
- Can the knife cancel boss wind-ups?
