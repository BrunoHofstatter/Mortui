# Mortui — 06 · Lucky Chest

> Covers: weapon pool, roll options & prices, the chest menu, roll flow (cycling, waiting, taking, disposing), and how the active chest moves.
> Weapon stats → [`05-weapons.md`](05-weapons.md). Chest spots → [`02-map-and-rooms.md`](02-map-and-rooms.md) §6. Real coin price → `11-economy.md`.
> Every number is a **balance value** in `balance.py` → `LUCKY_CHEST` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. Pool

- **12 weapons:** every gun except the Pistol (10) + **Hammer** + **Red Light Saber**. The **Pistol** and **Knife** are never in the pool.
- **No rarity:** every weapon in the pool has the same chance.
- **Never gives a weapon you already own** (guns in your slots and your melee weapon).
- **Hidden "no repeat" rule:** a **random** roll (Normal or Eliminate) can't give the **last weapon rolled at any chest**, whether you took it or not.
  - Hidden from the player: no UI, no text.
  - It does **not** apply when the player picks the weapon themselves (Pick and Exact). If you put it in your Pick list, it can come out.
  - "Last rolled" includes Pick and Exact results.
- The pool is never smaller than **8** (at most 3 chest guns + 1 chest melee owned), so after the exclusions there are always ≥ 4 weapons left even after eliminating 3. Code still guards with `min()` in case the weapon count changes.

---

## 2. Roll options

| Option | Price | What it does |
|---|---|---|
| **Normal roll** | 1× | Random weapon from the pool |
| **Eliminate** | 1.5× | Remove **3** weapons of your choice from the pool, then roll randomly |
| **Pick** | 2.5× | Choose **3** weapons; the roll is one of them at random |
| **Exact** | 4× | Choose the exact weapon |

- `×` = **`CHEST_PRICE`**, one **fixed** price for the whole match (doesn't grow per roll or per round): **700**, so Eliminate 1,050, Pick 1,750, Exact 2,800 (`11-economy.md`).
- Eliminate and Pick counts are **separate balance values** (both 3 to start).
- **Why the prices work:** in expectation every option costs about the same; the expensive ones pay to **remove luck**, not for a better deal. Example with ~9 weapons left: getting *any of your 3 favorites* costs ~3× with Normal or Eliminate, 2.5× guaranteed with Pick. Getting *one specific weapon* costs ~9× with Normal, ~7.5× with Pick, **4×** with Exact. So Exact is the efficient way to get one specific weapon; if testing shows players only ever use Exact, raise it to 5×.

---

## 3. Chest menu

- Press **E** at the active chest → the menu opens **centered** and **the game pauses** (pausing menus are centered, non-pausing ones are side panels: `10-machines.md` §1).
- Shows the 4 options with their prices. Options you **can't afford** are greyed out.
- **Eliminate / Pick:** a grid of all 12 pool weapons. Weapons you **own are greyed out** and can't be selected. Select **exactly 3**, then press **Roll**.
- **Exact:** the same grid, select **1**, press **Roll**.
- Each weapon shows its **icon, name and a one-line description**. **No stats or numbers** in the match (a stats page may exist outside matches, e.g. in the main menu).
- **Close** with **Esc** or **E**. Closing without rolling costs nothing.
- Pressing **Roll** pays, **closes the menu and unpauses**. The roll then plays out in the world.
- The menu can't be opened while the chest is **rolling** or a rolled weapon is **waiting** (§4).
- Mouse controls the menu.

### Weapon descriptions (drafts)
| Weapon | Description |
|---|---|
| Shotgun | Devastating up close. Useless at range. |
| Sniper | One shot, one kill. Pierces through two. |
| Rifle | Fast, steady fire. Hungry for ammo. |
| Rainbow Rifle | Colorful three-round bursts. A huge magazine. |
| Pulse Cannon | A widening wave that shoves the horde back. |
| Ray Gun | A beam that pierces everything in its path. |
| Laser Pistol | Never runs dry. Don't let it overheat. |
| Slime Gun | Weak straight on. Bounce it off the walls. |
| Tech Charge | Throw, then right click. Keep your distance. |
| Robotic Boomerang | Throw it, call it back. Hits both ways. |
| Hammer | Slow, wide swings that send them flying. |
| Red Light Saber | Cuts deep. Barely pushes. |

---

## 4. Roll flow

1. **Rolling:** weapon icons **cycle above the chest for 3 s** (`CHEST_ROLL_TIME`). The game is running; you are exposed.
   - **Exact** skips the cycling: the weapon **appears instantly** with a sound.
2. **Waiting:** the rolled weapon floats on the chest for **20 s** (`CHEST_WEAPON_WAIT`), long enough to run off and come back if creatures are close. It **flickers during the last 3 s** *(default)*. Then it disappears (no refund).
3. While it waits, the prompt shows:
   - **"Press E – Take [weapon]"**
   - **"Press F – Dispose"**: throws the weapon away immediately (no refund) and frees the chest for a new roll. Works only in interact range.
4. **Taking:**
   - **Gun, free slot:** goes into the free slot.
   - **Gun, slots full:** **replaces the gun you are holding**; that gun's upgrades are lost.
   - **Gun, slots full, holding melee:** can't take it. Message: *"Hold a gun to replace it."*
   - **Melee weapon:** replaces your melee weapon (the knife at first); its upgrades are lost.
   - The new weapon comes **full** (magazine + reserve).
   - Replacing the Tech Charge or Boomerang while charges are placed or the boomerang is out makes those objects **disappear** (`05-weapons.md`).
   - Rolling a melee weapon when you wanted a gun: just dispose it or let it expire.

---

## 5. Location & moving

### Chests
- **7 chest spots:** Music Room, Dining Room, Trophy Room, Reception Hall, Garden, Taxidermy Room, Master Bedroom (`02-map-and-rooms.md` §6).
- Only **1 chest is active**. Interacting with a locked chest shows: *"The lucky chest is in the [Room]."*
- **Match start:** the active chest is random among **Music Room, Dining Room, Trophy Room**.

### Moving
- Every roll counts as **1 use**, any option. After **3 uses** (`LUCKY_CHEST_USES_BEFORE_MOVE`), the chest moves once the 3rd weapon is **taken, disposed or expired**.
- It always moves to a chest in **another room**.
- **First move (gentle early game):** it can only go to a chest room that is **at most 1 locked door away**:
  - any room that is **already unlocked**, or
  - any room that needs **just one more buyable door** opened from an unlocked room.
  - Ballroom gates don't count as doors.
  - *Example:* chest in Trophy Room, Music ↔ Dining opened (so Music, Dining, Trophy are unlocked). Possible: **Music, Dining, Reception Hall, Garden**.
  - This set is never empty (from any start chest at least one other start-pool room qualifies).
- **Later moves:** fully random among the chests in other rooms (locked rooms allowed).
- **When it moves:** a message shows where it went (*"The lucky chest moved to the Garden"*), and its icon appears on the minimap and full map there, **even if you haven't seen that chest yet**.

---

## 6. Balance values

| Name | Start value | Meaning |
|---|---|---|
| `CHEST_PRICE` | 700 | Base price (×1), fixed for the match |
| `CHEST_MULT_NORMAL` | 1.0 | Normal roll price multiplier |
| `CHEST_MULT_ELIMINATE` | 1.5 | Eliminate price multiplier |
| `CHEST_MULT_PICK` | 2.5 | Pick price multiplier |
| `CHEST_MULT_EXACT` | 4.0 | Exact price multiplier |
| `CHEST_ELIMINATE_COUNT` | 3 | Weapons removed with Eliminate |
| `CHEST_PICK_COUNT` | 3 | Weapons chosen with Pick |
| `CHEST_ROLL_TIME` | 3 s | Cycling animation length (not for Exact) |
| `CHEST_WEAPON_WAIT` | 20 s | Time the rolled weapon waits on the chest |
| `CHEST_EXPIRE_FLICKER` | 3 s | Flicker before the weapon disappears |
| `LUCKY_CHEST_USES_BEFORE_MOVE` | 3 | Uses before the active chest moves |
| `CHEST_FIRST_MOVE_MAX_LOCKED_DOORS` | 1 | First move: max locked doors between the unlocked area and the new chest |

---

## 7. Open questions

- None for now. Possible tweak: apply the "at most 1 locked door away" rule to **every** move, not just the first (late game it becomes fully random by itself once most rooms are open).
