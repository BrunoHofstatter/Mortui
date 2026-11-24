# Mortui — 07 · Power

> Covers: where the power switch can be, how players learn about it, the clue note (spawn, reveal, pick-up, reading), the clue styles, the activation flow (task menu, attempts, payment) and what power on does.
> The tasks themselves → [`08-power-tasks.md`](08-power-tasks.md). Clue texts → [`07-power-clues.md`](07-power-clues.md). Switch & clue spots → [`02-map-and-rooms.md`](02-map-and-rooms.md) §6. Price → `11-economy.md`.
> Every number is a **balance value** in `balance.py` → `POWER` section. *(default)* = small detail filled in for completeness; change freely.

---

## 1. The switch

- The match starts with **power off**.
- **3 candidate rooms:** **Library**, **Taxidermy Room**, **Master Bedroom** (all 3 doors from the start). One is chosen at random each match; the other 2 spots are **empty floor**.
- Usable **any time**, mid-round included.
- **Pacing goal** (rough, for the economy doc): an efficient but realistic run gets the power on around **round 6**, an unlucky one around **round 7**. "Realistic" = 1–2 lucky chest rolls, maybe one armor piece, and only the doors needed to reach the switch (3, or 4 with bad luck).

## 2. Telling players about the candidates

- In a player's **first 2 matches** (`POWER_HINT_MATCHES`), when **round 1 ends** a message appears:
  *"They say the power can only be in the Library, the Taxidermy Room or the Master Bedroom. Someone left a note about it somewhere near the start."*
  - It **does not disappear on its own**: the player dismisses it (E or click).
  - The match counter is saved in the player's local settings file.
- The **clue panel** (§3) always starts with a header line naming the 3 rooms, so the candidates are never forgotten.
- So **every clue only has to pick 1 of 3 rooms.**

---

## 3. The clue note

### Spawn
- **1 note per match**, with **1 clue text** picked at random from the pool of the room that really has the switch.
- Placement rule unchanged (`02-map-and-rooms.md` §6): 33% a random spot in the Music Room, 67% a spot in whichever of Dining Room / Trophy Room the player opens first.

### Reveal
- The note is **invisible** until the player is within **7 tiles** (`CLUE_REVEAL_DISTANCE`) **and** has line of sight to it.
  - Walls (`#`) and tall obstacles (`O`) block the view; low obstacles (`+`) don't (same as bullets).
- It **fades in** (`CLUE_FADE_TIME` 0.5 s *(default)*) and **fades out** again if the player leaves range or loses sight without picking it up.
- **No map icon**, ever.

### Pick-up & reading
- **E** picks it up. The note **leaves the floor** and the clue opens in a **small panel at the side of the screen**.
- **C** toggles the panel open/closed for the rest of the match.
- While **Tab** is held, the clue is also shown **next to the full map** (most clues are solved by looking at the map).
- Reading **never pauses** the game.

---

## 4. Clue styles

Every clue must be solvable with in-game info only: room names on the Tab map, compass directions (north-up), which rooms share doors, and what each room is. Clues never refer to "here" (the note can be in 3 rooms), and there are **no red herrings**. All clues are in **English**.

| Style | Per room | What it is |
|---|---|---|
| Walking route | 4 | A route from a named room that takes a bit of thought |
| Door connections | 4 | Which rooms it shares doors with, how many doors, dead ends |
| Position chain | 6 | A deliberately confusing chain of relative positions ("west of the room above the room left of…") |
| Riddle | 8 | Describes the room (purpose, contents, who used it, mood) without naming it |
| Anagram | 1 | Scrambled words that are clearly the focus of the sentence, without saying "anagram" |
| First-letter sentence | 2 | The first letter of each word spells the room's name |
| Acrostic | 2 | The first letter of each line spells a word tied to the room |
| Numbers | 2 | A=1…Z=26; one spells the room name, one a word tied to it |
| Geometry | 2 | Circles, triangles, squares, mirrors, midpoints — checked against the real map |
| **Total** | **31** | **93 clues** for the 3 rooms |

---

## 5. Activation flow

1. Press **E** at the switch → the **power menu** opens and the **game pauses**.
2. **3 tasks** (`POWER_TASK_OPTIONS`) are offered at random from the task pool (version matching the match difficulty, [`08-power-tasks.md`](08-power-tasks.md)).
3. Click a task to select it, then press **Start**. **The coins are paid on Start.** Closing the menu before Start (Esc / E) costs nothing, and **keeps the offer**: reopening shows the **same 3 tasks**. A new offer is only drawn after you've paid (after a 3rd failure), so closing and reopening can't fish for an easy task.
4. **Success:** the menu closes, the game unpauses, and a message says the power is on.
5. **Failure:** the menu stays open (still paused) and shows *"Failed – attempt 1/3"* with a **Try again** button (same task, no cost).
6. After the **3rd failure** (`POWER_ATTEMPTS`), the menu closes, the game unpauses and a message says *"Try again"*. The next try means interacting again and **paying again**.
7. A new offer is never the **exact same 3 tasks** as the previous offer (up to 2 may repeat).

- **No invulnerability or push** when the menu closes. The game was paused the whole time, so starting the power with creatures close is the player's own risk.
- **Leaving a task:** there is **no leave button**. Every task has its own **time limit** ([`08-power-tasks.md`](08-power-tasks.md)), so it always ends. **Esc** during a task opens the normal pause menu (settings, quit match), which also freezes the task's clock.

---

## 6. Power on

- The map visibly gets **brighter**, a **message** and **sound** play.
- Perk stations, the Upgrade Machine and the Specialis Machine start working.
- Nothing else happens (no drop, no creature surge).

---

## 7. Balance values

| Name | Start value | Meaning |
|---|---|---|
| `POWER_PRICE` | 875 | Fixed price, paid on Start, covers 3 attempts |
| `POWER_TASK_OPTIONS` | 3 | Tasks offered per payment |
| `POWER_ATTEMPTS` | 3 | Attempts per payment |
| `POWER_HINT_MATCHES` | 2 | Matches that show the candidate-rooms message |
| `POWER_HINT_AFTER_ROUND` | 1 | Round after which the message appears |
| `CLUE_REVEAL_DISTANCE` | 7 tiles | Distance at which the note becomes visible (with line of sight) |
| `CLUE_FADE_TIME` | 0.5 s | Fade in / fade out time |
| `CLUE_START_ROOM_CHANCE` | 0.33 | Chance the note spawns in the Music Room (`02-map-and-rooms.md`) |

---

## 8. Open questions

- None. Possible later addition: a leave option in tasks, if testing shows players get stuck.
