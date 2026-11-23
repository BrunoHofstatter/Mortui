# Mortui — 08 · Power tasks

> Covers: the rules every power task shares, and the 10 tasks with their Easy / Hard values, instruction texts and how to generate them.
> When and how tasks are offered, paid for and retried → [`07-power.md`](07-power.md) §5.
> Every number is a **balance value** in `balance.py` → `TASKS` section. *(default)* = small detail filled in for completeness; change freely. Timers are starting guesses, to be tuned by playtesting.

---

## 1. Shared rules

### Flow of one attempt
1. The power menu offers **3 tasks**. Each shows its **name** and **one-line description** (§2).
2. After **Start** (paid), the **instruction screen** shows the task's rules with the real numbers filled in, plus a **Ready** button.
3. The task's clock starts when **Ready** is pressed. The click on Ready doesn't count as input to the task.
4. The attempt ends in **success** or **failure**:
   - **Success:** the power turns on (`07-power.md` §6).
   - **Failure:** "Failed – attempt X/3". It shows the **correct answer / solution** when the task has one, then **Try again** (attempts 1–2) or closes (attempt 3).
5. **Try again** generates a **new random instance** of the same task (new numbers, new sequence, new code…).

### Every task
- **Same mechanic on both difficulties.** Hard only changes values (counts, speeds, sizes, times). Each task has an `easy` and a `hard` value set in `balance.py`, e.g. `TASKS["math"]["hard"]["questions"]`.
- **Has a time limit**, so it always ends. Some tasks have a single overall timer; others have small built-in timers (time to answer, time between clicks).
- **Runs on its own clock**, which only runs while the task is active. **Esc** opens the normal pause menu and freezes it.
- **On screen during the task:** time left (bar), attempt X/3, and hearts if the task has them.
- **Hearts:** a mistake costs 1 heart; losing the **last** heart fails the attempt. Hearts reset on every attempt.
- **Colors are never the only signal.** Use colors that color-blind players can tell apart and **add a pattern or symbol** (stripes, dots, ✓ / ~ / ✗, labels). Applies to every task.
- **Typed answers:** whole numbers. Digits, a **minus** sign (answers can be negative), **Backspace**, **Enter** to submit. Enter on an empty field does nothing. Typing only, no on-screen keypad.

---

## 2. Task list

| # | Task | Input | Offer description |
|---|---|---|---|
| 1 | Quick Math | Keyboard (numbers) | Mental math against the clock. |
| 2 | Aim Test | Mouse | Click the targets before they fade. |
| 3 | Integral | Keyboard (numbers) | Solve one integral. Whole-number answer. |
| 4 | Timing Bar | Space | Hit Space while the marker is in the green. |
| 5 | Box Count | Keyboard (numbers) | Watch the cubes fall. Count one box. |
| 6 | Color Sequence | Mouse | Watch the lights. Repeat the sequence. |
| 7 | Code Lock | Keyboard (numbers) | Crack the code in 7 guesses. |
| 8 | Typing | Keyboard | Type three strange sentences. Fast and clean. |
| 9 | Signal Conflict | Arrow keys / WASD | Arrow or word? Follow the rule. |
| 10 | Relay Logic | Mouse | Flip the switches to light the right lamps. |

---

## 3. Quick Math

**How it plays:** one question at a time, typed answer, Enter. A correct answer moves to the next question.
**Fail:** a wrong answer, or the timer runs out. **On fail:** shows the question and its correct answer.

**Generation**
- **Easy** (random type each question):
  - `a + b`, a and b 10–99.
  - `a − b`, a and b 10–99, a > b.
  - `a × b`, a and b 2–9.
- **Hard** (random type each question):
  - `a × b`, a 12–99, b 3–9.
  - `a + b × c` or `a − b × c`, a 10–99, b and c 2–9. Normal order of operations; negative answers possible.
  - `a − b` with b allowed to be larger than a.

| Value | Easy | Hard |
|---|---|---|
| `questions` | 5 | 6 |
| `time` | 30 s | 35 s |

**Instruction:** *"Answer {questions} questions in {time} seconds. One wrong answer and it's over."*

---

## 4. Aim Test

**How it plays:** targets appear **one at a time** at random spots in the panel and **shrink** until they disappear. Clicking a target hits it and the next one appears right away.
**Fail:** out of hearts. A target that disappears unclicked costs **1 heart**; clicking empty space costs nothing *(default)*. The time limit is built in (targets × lifetime). **On fail:** nothing extra.

| Value | Easy | Hard |
|---|---|---|
| `targets` | 12 | 15 |
| `target_radius` | 28 px *(default)* | 18 px *(default)* |
| `target_life` | 1.5 s | 1.0 s |
| `hearts` | 4 | 2 |

*(px = internal-surface pixels; resolution → visuals doc.)*

**Instruction:** *"Click {targets} targets before they fade away. You can miss {hearts − 1}."*

---

## 5. Integral

**How it plays:** **1 problem**, typed whole-number answer, Enter. Drawn with a proper ∫ sign and small limits. Paper is fine.
**Fail:** wrong answer, or the timer runs out. **On fail:** shows the correct answer.

**Generation** (re-roll until the answer is a **whole number** and within the size limit):
- **Easy:** single integral ∫ₐᵇ (c₂x² + c₁x + c₀) dx.
  - a 0–2, b from a+1 to 3.
  - c₂ 0–3, c₁ 0–4, c₀ 0–5, with at least 2 terms that aren't 0.
- **Hard:** double integral over a rectangle, ∫꜀ᵈ ∫ₐᵇ f(x, y) dx dy.
  - f is 2–3 terms picked from `k`, `k·x`, `k·y`, `k·x·y`, `k·x²`, `k·y²`.
  - k from −3 to 4, never 0.
  - All limits 0–3, lower < upper.

| Value | Easy | Hard |
|---|---|---|
| `time` | 60 s | 90 s |
| `max_answer` | 60 | 150 (absolute value) |

**Instruction:** *"Solve the integral and type the answer. It's always a whole number. You have {time} seconds."*

---

## 6. Timing Bar

**How it plays:** a marker moves back and forth along a horizontal bar. Press **Space** while it's inside the **green zone** (also striped). After each hit, the zone jumps to a new random spot. On Hard the marker also gets faster after each hit.
**Fail:** out of hearts (Space outside the zone costs **1 heart**), or the timer runs out. Holding Space counts once. **On fail:** nothing extra.

| Value | Easy | Hard |
|---|---|---|
| `hits` | 5 | 6 |
| `zone_width` | 15 % of the bar | 9 % of the bar |
| `marker_speed` | 1.0 bar widths / s | 1.4 bar widths / s |
| `speed_gain_per_hit` | 0 % | +10 % |
| `hearts` | 3 | 2 |
| `time` | 20 s | 20 s |

**Instruction:** *"Press SPACE when the marker is in the green zone. {hits} hits needed. Missing costs a heart."*

---

## 7. Box Count

**How it plays:**
- **3 boxes** labelled **1 2 3**, open at the top. Each **drop** sends a group of cubes falling into **one random box**.
- After the round's last drop, the boxes close and the question appears: *"How many cubes fell into box 2?"* The box is random and the player can't know which one in advance. **0 is a valid answer.**
- The boxes are emptied at the start of every round.
- **5 rounds**, and each round has more drops than the last.

**Fail:** out of hearts. A wrong answer, or no answer within `answer_time`, costs **1 heart**, and the round is **redone** with new drops. The time limit is built in (drops + answer time). **On fail:** shows the correct count.

| Value | Easy | Hard |
|---|---|---|
| `rounds` | 5 | 5 |
| `drops_per_round` | 4, 5, 6, 7, 8 | 5, 6, 7, 8, 9 |
| `cubes_per_drop` | 1–2 | 1–3 |
| `drop_interval` | 0.6 s | 0.4 s |
| `answer_time` | 8 s | 8 s |
| `hearts` | 2 | 2 |

**Instruction:** *"Cubes will fall into 3 boxes. Keep count — at the end you'll be asked about one of them. {rounds} rounds, you can miss once."*

---

## 8. Color Sequence

**How it plays:**
- **4 big squares** (2×2). Each has its own color, **pattern** (solid, stripes, dots, checks) and **tone**.
- The game plays a sequence by lighting squares; then the player clicks them back in the same order. Each click lights the square and plays its tone.
- The sequence is **the same one, growing** each round. Clicks during playback are ignored.

**Idle limit:** after playback ends, or after the last click, the player has **3 s** to click.
- **Warning:** at 1.5 s left, the board's border **flashes red** and a ring around it **shrinks** to show the time running out.

**Fail:** out of hearts. A wrong click or the idle limit costs **1 heart**; the **full sequence of that round is played again** and the round is redone. **On fail:** highlights the square that should have been next.

| Value | Easy | Hard |
|---|---|---|
| `lengths` | 4, 6, 8, 10 | 4, 7, 10, 13 |
| `flash_time` | 0.5 s | 0.35 s |
| `flash_gap` | 0.15 s *(default)* | 0.1 s *(default)* |
| `idle_limit` | 3 s | 3 s |
| `idle_warning` | 1.5 s | 1.5 s |
| `hearts` | 2 | 2 |

**Instruction:** *"Watch the squares light up, then click them in the same order. The sequence grows every round. Don't wait more than {idle_limit} seconds between clicks."*

---

## 9. Code Lock

**How it plays:** guess the hidden code by typing digits, then **Enter** (only when every slot is filled). After each guess, every digit gets a hint:

| Hint | Meaning | Look |
|---|---|---|
| ✓ | Right digit, right spot | Green + solid |
| ~ | Digit is in the code, wrong spot | Yellow + stripes |
| ✗ | Digit isn't in the code (or not that many times) | Gray + no fill |

- **Repeated digits** use the Wordle rule: exact matches are marked first; then each remaining digit gets ~ only as many times as it's still left in the code.
- Any guess is allowed, including repeated digits on Easy.
- A **0–9 digit strip** under the guesses shows the best-known hint for each digit (like Wordle's keyboard).

**Fail:** 7 wrong guesses, or the timer runs out. **On fail:** shows the code.

| Value | Easy | Hard |
|---|---|---|
| `digits` | 4 | 5 |
| `repeats_allowed` | No | Yes |
| `guesses` | 7 | 7 |
| `time` | 90 s (tune by testing) | 120 s (tune by testing) |

**Instruction:** *"Find the {digits}-digit code in {guesses} guesses. ✓ right spot · ~ wrong spot · ✗ not in the code."* (Hard adds: *"Digits can repeat."*)

---

## 10. Typing

**How it plays:**
- **3 sentences** from the pool (§10.1), one at a time, no repeats within a task. The current character is underlined; typed characters turn bright.
- Capital letters are ignored, and there's no punctuation.
- **A wrong key** doesn't move forward: the character flashes red and the **charge bar loses a chunk**.
- **One charge bar for all 3 sentences.** It drains in real time (1 s per s); a fast sentence leaves more for the next.

**Fail:** the bar empties. **On fail:** nothing extra.

**Where the numbers come from:**
- Average typing speed is about **40 WPM**, and 1 "word" = 5 characters, so that's about 3.3 characters per second.
- The sentences average **~51 characters**, so one takes **~15 s**.
- Plus about **1 mistake per sentence** (2 s) gives **17 s per sentence on Easy**. Hard gives 14 s.

| Value | Easy | Hard |
|---|---|---|
| `sentences` | 3 | 3 |
| `bar_time` | 51 s (3 × 17) | 42 s (3 × 14) |
| `mistake_cost` | 2 s | 2 s |

**Instruction:** *"Type the 3 sentences before the bar runs out. Wrong keys drain it."*

### 10.1 Sentence pool
**Rules:** lowercase, no punctuation, 9–12 short words, **45–55 characters** including spaces. Strange is good; hard words aren't.

- `the moon ate my left shoe and asked for more soup`
- `a quiet goat sold the piano to a very old cloud`
- `my soup is singing again so please hide the spoons`
- `the stairs keep counting me when i walk down at night`
- `seven crows signed the lease and moved into the attic`
- `the butler swallowed a clock and now he ticks at noon`
- `do not feed the curtains after the candles go out`
- `a cold hand waved from the soup but nobody waved back`
- `the piano bites only on tuesdays so we play on friday`
- `grandma knits with fog and the sweaters never stay dry`
- `the mirror asked my name and then it kept it forever`
- `every door in this house hums the same sad little song`
- `the dead cook still burns the toast and we eat it`
- `a bat wearing a top hat bowed to me and flew south`
- `my shadow went to bed early and left me in the dark`
- `the garden gnome is late again and his hat is on fire`
- `we buried the old radio but it still plays at dawn`
- `the cat owns three keys and none of them open a door`
- `a spoon fell up the chimney and never came back down`
- `the portrait winks at every guest who forgets his hat`
- `twelve teeth were found in the jam and none were mine`
- `the bathtub is full of letters from a very angry duck`
- `the clock struck thirteen and the walls began to clap`
- `someone ate the stairs so we live on the roof now`
- `the bear in the hall wants his coat back by morning`
- `please do not tell the candles what the dark said`
- `the fish in the painting has been staring at my soup`
- `my left boot is full of rain and it is not raining`
- `the ghost lost a sock and now he haunts the laundry`
- `an old rat rang the bell and asked for the manager`

---

## 11. Signal Conflict

**How it plays:**
- Each prompt shows a big **arrow** (← ↑ → ↓) with a **direction word** written on it (LEFT / UP / RIGHT / DOWN).
- A **banner** above says which one counts: **FOLLOW THE ARROW** or **READ THE WORD**. Press the matching **arrow key** (WASD works too).
- Most prompts are **conflicting** (arrow and word disagree).
- **Rule switch:** the banner changes color, flashes, and input is ignored for a moment so a reflex press doesn't cost a heart.
- A correct press goes straight to the next prompt.

```
        ┌──────────────────────┐
        │   FOLLOW THE ARROW   │
        └──────────────────────┘
                 ◄━━━━━━
                   UP              → correct key: LEFT
   prompts 7/16      ♥ ♥ ♥        ▓▓▓▓▓▓▓░░░ time
```

**Fail:** out of hearts (a wrong key costs **1 heart** and moves on to the next prompt), or the timer runs out. **On fail:** shows the rule and the correct direction for the last prompt.

| Value | Easy | Hard |
|---|---|---|
| `prompts` | 16 | 24 |
| `rule_switch_every` | 4–6 prompts | 2–3 prompts |
| `conflict_chance` | 55 % | 85 % |
| `switch_grace` | 0.35 s *(default)* | 0.35 s *(default)* |
| `hearts` | 3 | 2 |
| `time` | 30 s | 30 s |

**Instruction:** *"Press the direction the banner tells you: the ARROW's direction or the WORD's. The rule changes — watch the banner."*

---

## 12. Relay Logic

**How it plays:**
- **Switches** on the left (click to flip ON/OFF) feed **AND / OR / NOT** gates. The gates feed **lamps** on the right, each marked **must be ON** or **must be OFF**.
- Wires are **not** lit while flipping. Press **TEST** to send power through: every wire lights up to show its real state.
- If every lamp matches, the circuit is solved and the next one appears. Otherwise you lose **1 heart** and keep trying; the lit wires show you what happened.
- Hearts are shared across the circuits.
- **Any** switch setting that lights the lamps correctly counts.

```
 SWITCHES        GATES                     LAMPS
 [ 1 ]━━━┓
         ┣━[ AND ]━━━┓
 [ 0 ]━━━┛           ┣━━[ OR ]━━━━━━━━━━  ( ● )  must be ON
 [ 1 ]━━[ NOT ]━━━━━━┛
 [ 0 ]━━━━━━━━━━━━━━━━━━[ NOT ]━━━━━━━━━  ( ○ )  must be OFF
        [ TEST ]      circuit 1/2      ♥ ♥ ♥ ♥      ▓▓▓▓▓░░ time
```

**Generation:**
1. Pick a random hidden switch setting.
2. Build gates in layers from left to right (AND and OR take 2 inputs, NOT takes 1; inputs come from switches or the previous layer).
3. Run the hidden setting through to get each lamp's target.
4. **Re-roll** if the all-OFF starting setting already solves it, or if any lamp doesn't depend on any switch.

**Drawing:** lay gates out in columns so wires don't cross *(code detail)*.

**Fail:** out of hearts, or the timer runs out. **On fail:** shows a working switch setting with the wires lit.

| Value | Easy | Hard |
|---|---|---|
| `switches` | 4 | 6 |
| `lamps` | 2 | 3 |
| `gate_layers` | 2 | 3 |
| `circuits` | 2 | 2 |
| `hearts` | 4 | 2 |
| `time` | 50 s | 60 s |

**Instruction:** *"Flip the switches so every lamp matches its label, then press TEST. AND = both on · OR = at least one on · NOT = flips it. A wrong test costs a heart."*

---

## 13. Open questions

- All timers are guesses until playtesting, especially Code Lock and Integral.
- Possible later tasks (cut for now): Conduit Rotate, Spark Slide, Breaker Scan.
