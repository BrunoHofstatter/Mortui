# Mortui — Brief for the implementation plan (doc 14)

> Start here in a new thread: **"Read `design/14-brief.md` and follow it."**
> Wait until `13-dev-and-presentation.md` is finished before starting.

---

## 1. Goal

Write **`design/14-implementation-plan.md`**: how Mortui gets built, from an empty `main.py` to the submission `.exe`. Every design doc (`00`–`13`, `12b`) is final input; the plan doesn't change the design. If it finds a real problem in the design, it lists it at the end instead of silently changing it.

---

## 2. Process

1. **Read everything:** all docs in `design/` (`00-general-design.md` first, then `01`–`13`, `12b`), plus the existing code (`mortui/mapdata.py`, `map_editor.py`, `maps/`).
2. **My rough draft:** write it to `design/scratch/14-draft-claude.md` (shape in §4) **before** reading any other draft.
3. **Two independent drafts** at the same time, as delegates (`delegate_task`, call `orchestrator_capabilities` first):
   - **Neon**, high effort → `design/scratch/14-draft-neon.md`
   - **Astra 6.2**, high effort → `design/scratch/14-draft-astra.md`
   - Each gets **this brief** (§3 and §4) and reads the docs and code itself. **Neither sees any other draft.**
   - If one of the models isn't available, say so to the user. Don't swap in another model without asking.
4. **The real plan:** compare the 3 drafts, take the best ideas, decide where they disagree, and write `design/14-implementation-plan.md`. At the end, a short **"Where the drafts disagreed"** section says what was picked and why.
5. **Review:** two **new** delegates (Neon high, Astra 6.2 high), each reading the plan + the docs + the code. Each returns a **ranked list of concrete problems** (what's wrong, why, a fix), not a rewrite. Format in §5.
6. **Fix:** apply what holds up, note what was rejected and why, and tell the user it's done (with a short summary of the plan).

---

## 3. Fixed constraints and preferences

**Tech (decided in the docs):**
- **pygame-ce**, Python 3.14. Internal surface **1280×720**, scaled to the window. 60 FPS, delta time.
- **`balance.py`** holds every number (hot reload). Visual numbers in its `VISUALS` section.
- **Logic never draws.** Objects expose `look`, `state`, `state_time`, `facing`. The renderer picks PNG → SVG placeholder → labeled shape. Audio through hooks (`audio.play("...")`).
- **Placeholders first:** recognizable SVGs (`pygame.image.load_sized_svg`) and `pygame.draw` effects, swappable for PNGs later.
- **Performance rules** (`00-general-design.md` §3 and §18): coarse flow field, map chunk surfaces, spatial hash, cached rotations and text, `fblits`, lightmap with `BLEND_MULT`, per-room visibility masks.
- **Test mode is built first**, and every feature ships with its test command / scenario (`13-dev-and-presentation.md`).
- **Existing code stays:** `mortui/mapdata.py` (map loading) and `map_editor.py` are built on, not rewritten.

**The user's preferences:**
- **The user doesn't write code.** AI writes all of it; the user plays, tests and decides. So every step must end in **something the user can run and check by playing** (or with a test-mode command), with a short "how to check it" list.
- **Deadline unknown.** Order the work so the game is **playable at the end of every slice**: stopping at any point still leaves a working game. Mark which slices are **needed for the class presentation** and which are nice-to-have.
- **Automated tests: yes**, `pytest` for pure logic (damage and armor, economy, spawning and waves, flow field, chest odds, Rota Fortunae payouts…), on top of test mode.
- **Submission: a runnable `.exe`** (PyInstaller or similar). Test the build early (a tiny build test in the first week, as the roadmap says), not only at the end.
- **Git: everything straight on `main`.** Small commits, one or more per working step.
- **Workflow: one thread per slice.** Each slice is built in its own new thread ("Read `design/14-implementation-plan.md` and do slice N"): build it, the user plays and tests, fixes happen in that same thread, then commit and mark it done. So the plan needs:
  - **Slices sized for one thread** (buildable, testable and fixable without running out of context).
  - **A status line per slice** (done / notes / known bugs) that each thread updates at the end, so the next thread knows where things stand.
  - **A `CLAUDE.md`** created in the first slice with the coding rules (logic never draws, numbers in `balance.py`, every feature ships with a test command, performance rules), so every thread follows them automatically.
  - **Placeholders made inside each slice**, together with its code (no separate sprite step). Final art comes after the game works (roadmap step 7).

---

## 4. What a draft contains (rough, ~2 pages)

1. **Architecture:** the main modules and who talks to whom (game loop, scenes, world/systems, renderer, audio, UI, test mode, balance).
2. **Folder structure.**
3. **Slices in order:** each one a short name, what it adds, and how the user checks it. Mark presentation-critical ones.
4. **Test mode first:** what the very first slices build so testing works from day one.
5. **Biggest risks** (performance, scope, pygame limits, the build) and how the plan handles them.

The final plan goes further: per slice, the files touched, the balance sections, the test commands, the pytest tests, and a "done when" list.

---

## 5. Review format

A ranked list, most important first. Each item:
- **Problem:** what's wrong or missing (one or two sentences).
- **Where:** section of the plan (and the design doc it conflicts with, if any).
- **Why it matters:** what would go wrong during the build.
- **Fix:** a concrete change.

Only real problems. No rewrites, no style notes.
