"""Power: the switch, the power menu, its tasks and power on (doc 07 §1, §5, §6; doc 08 §1; doc 12 A6, B5).
Pure module: no pygame.

The switch (doc 07 §1): the map has one `power_switch` spot in each of POWER_ROOMS; one is chosen per match
(`setup` stream, after the first chest) and the others are empty floor. Matches start with the power off.

The power menu (doc 07 §5) is a centered, pausing menu (pause owner "power"). Its state lives here, so the E key,
the menu (ui/menus/power.py), commands and scenarios all go through the same plain functions:
    open_menu / close_menu   E at the switch; Esc / E close (never while a task runs: Esc there = the pause menu)
    select / start           pick one of the offered tasks; Start PAYS (POWER_PRICE) for POWER_ATTEMPTS attempts
    ready                    the instruction screen's Ready: the task clock starts (clock.task_active)
    update(world)            every frame (the game clock is paused): the task's time limit on the task clock
    type_char / backspace / submit / press / release / click / press_dir   task input, with the task time
    finish(world, result)    `task win|fail`
    try_again                after a failure with attempts left: a NEW instance of the same task, no cost
The offer: POWER_TASK_OPTIONS built tasks (`tasks` stream). Closing before Start keeps it (reopening shows the
same tasks); a new offer is drawn only after a payment ran out (3rd failure), and it is never the exact same
set as the one before (tasks/base.draw_offer; with too few tasks built the rule is skipped and logged).
Success: the menu closes, the power comes on from the switch room. 3rd failure: the solution shows, then the
menu closes with "Try again." and the next try pays again.

Power on (doc 07 §6, doc 12 A6): `power_on` starts the light wave: every room's lights flicker on in turn,
spreading from the switch room through the door graph (world/lights.py), over POWER_ON_FLICKER_TIME. The
renderer reads `room_level` (0 off .. 1 on). Outdoor rooms (the Garden's moonlight) ignore it. Perk stations and
machines read `world.power.on` (slices 20-23). `power_off` is a test tool (doc 13 §13.8).

Practice (`task <name>`, doc 13 §13.9): the same menu and task, no cost, attempts not counted, success doesn't
turn the power on.
"""

from __future__ import annotations

import math

import balance
from mortui.tasks import base as tasks_base
from mortui.world import lights as lights_mod

PHASES = ("offer", "instructions", "running", "failed", "won")


class PowerState:
    def __init__(self):
        self.on = False
        self.since: float | None = None          # game time the last wave started (None = no wave: instant)
        self.origin: str | None = None           # room letter the wave started from
        self.hops: dict[str, int] = {}
        self.delays: dict[str, float] = {}       # room -> s after `since` its flicker starts
        self.waves = 0                           # how many power-on waves ran (panel)
        self.switches: dict[int, object] = {}    # every power_switch spot by id
        self.switch: int | None = None           # the chosen one (the others are empty floor)
        self.pulled_at: float | None = None      # game time the lever went up (the look)
        # the menu
        self.menu_open = False
        self.phase = "offer"
        self.offer: tuple[str, ...] | None = None
        self.last_offer: tuple[str, ...] | None = None
        self.offers = 0
        self.selected: str | None = None
        self.paid = False                        # a payment with attempts left
        self.payments = 0
        self.attempts = 0                        # attempts used of the current payment (failures)
        self.exhausted = False                   # the 3rd failure: closing the menu says "Try again."
        self.task_key: str | None = None
        self.task: tasks_base.Task | None = None
        self.task_difficulty: str | None = None
        self.practice = False
        self.practice_seed: int | None = None
        self.show_answer = False                 # `task answer on`
        self.flash: tuple[str, float] | None = None   # ("good" | "bad", task time) for the task screen
        self.history: list[str] = []

    def debug_info(self) -> dict:
        info = {"on": self.on, "switch": f"#{self.switch}", "menu": "open" if self.menu_open else "closed",
                "phase": self.phase, "offer": ", ".join(self.offer or ()) or "-",
                "paid": self.paid, "attempts": f"{self.attempts}/{balance.POWER_ATTEMPTS}"}
        if self.practice:
            info["practice"] = self.task_key
        return info


# ---- the switch -------------------------------------------------------------------------------------
def choose_switch(world) -> None:
    """At match start: one switch spot among the POWER_ROOMS ones (`setup` stream)."""
    ps = world.power
    data = world.map.data
    ps.switches = {o.id: o for o in sorted(data.objects, key=lambda o: o.id) if o.type == "power_switch"}
    cands = [sid for sid, o in ps.switches.items() if data.room_name(data.object_room(o) or "") in balance.POWER_ROOMS]
    if not cands:
        cands = sorted(ps.switches)
    if not cands:
        world.emit("power", "no power switch on this map", what="no_switch")
        return
    ps.switch = world.rng.choice("setup", "power room", cands, key=lambda i: i)
    world.emit("power", f"power switch: #{ps.switch} ({switch_room_name(world)}); the other spots are empty floor",
               what="switch", switch=ps.switch, room=switch_room_name(world))


def switch_obj(world):
    ps = world.power
    return ps.switches.get(ps.switch) if ps.switch is not None else None


def switch_room(world) -> str | None:
    obj = switch_obj(world)
    return world.map.data.object_room(obj) if obj is not None else None


def switch_room_name(world) -> str:
    r = switch_room(world)
    return world.map.data.room_name(r) if r else "-"


def distance(obj, x: float, y: float) -> float:
    rx, ry, w, h = obj.rect
    return math.hypot(max(rx - x, 0.0, x - (rx + w)), max(ry - y, 0.0, y - (ry + h)))


def set_switch(world, sid: int, source: str = "power room") -> None:
    """Test tool (`power room`): the switch moves to another spot; the menu state starts over."""
    ps = world.power
    if ps.menu_open:
        _close(world, source)
    old = ps.switch
    ps.switch = sid
    _reset_menu(ps)
    world.visibility.set_power_switch(world, sid, old)
    if getattr(world, "clue", None) is not None:
        from mortui.systems import clue
        clue.on_switch_moved(world)               # the clue points to the new room (same number)
    world.emit("power", f"power switch moved #{old} -> #{sid} ({switch_room_name(world)}) [{source}]",
               what="switch", switch=sid, room=switch_room_name(world))


def _reset_menu(ps: PowerState) -> None:
    ps.phase = "offer"
    ps.offer = None
    ps.selected = None
    ps.paid = False
    ps.attempts = 0
    ps.exhausted = False
    ps.task_key = None
    ps.task = None
    ps.practice = False
    ps.flash = None


# ---- the look ----------------------------------------------------------------------------------------
def room_level(ps: PowerState, room: str | None, now: float) -> float:
    """The power look of a room's lights and ambient light, 0 (off) .. 1 (on), flickering during the wave."""
    if not ps.on:
        return 0.0
    if ps.since is None or room is None:
        return 1.0
    return lights_mod.flicker_level(now - ps.since - ps.delays.get(room, 0.0))


def wave_done(ps: PowerState, now: float) -> bool:
    if not ps.on or ps.since is None:
        return True
    return now - ps.since >= max(ps.delays.values(), default=0.0) + balance.POWER_ON_ROOM_FLICKER


def _origin(world, room: str | None) -> str | None:
    if room is not None:
        return room
    sw = switch_room(world)
    if sw is not None:
        return sw
    p = world.player
    if p is not None:
        here = world.visibility.here or world.map.rooms_at(int(p.x), int(p.y))
        if here:
            return sorted(here)[0]
    return None


def power_on(world, room: str | None = None, wave: bool = True, source: str = "switch") -> None:
    """The power comes on: the lever goes up, the lights flicker on from `room` (default: the switch room) unless
    wave=False (instant, e.g. a scenario that starts powered), the announcement and its sound. Any open power
    menu closes. Turning it on again replays the wave."""
    ps = world.power
    data = world.map.data
    if ps.menu_open:
        _close(world, source)
    ps.origin = _origin(world, room)
    ps.hops = lights_mod.room_hops(data, ps.origin)
    ps.delays = lights_mod.wave_delays(ps.hops)
    was_on = ps.on
    ps.on = True
    ps.since = world.time if wave else None
    ps.pulled_at = world.time if wave else None
    _reset_menu(ps)
    if wave:
        ps.waves += 1
    order = sorted(ps.hops, key=lambda r: (ps.hops[r], r))
    world.emit("power", f"power on ({source}): lights {'flicker on from ' + data.room_name(ps.origin) if wave else 'on'}"
                        f"{', then ' + ', '.join(data.room_name(r) for r in order[1:]) if wave and len(order) > 1 else ''}",
               what="on", origin=ps.origin, wave=wave, source=source, switch=ps.switch)
    if wave and not was_on:
        from mortui.data import texts
        world.emit("announce", texts.ANNOUNCEMENTS["power_on"], key="power_on")


def power_off(world) -> None:
    """Test tool: the lights go off at once, the switch is usable again (doc 13 §13.8)."""
    ps = world.power
    if ps.menu_open:
        _close(world, "power off")
    ps.on = False
    ps.since = None
    ps.pulled_at = None
    _reset_menu(ps)
    world.emit("power", "power off (test): lights off, the switch works again", what="off")


# ---- the menu ------------------------------------------------------------------------------------------
def can_use(world, p) -> bool:
    ps = world.power
    return not ps.on and ps.switch is not None and p is not None and not p.dead


def new_offer(world, source: str = "draw") -> tuple[str, ...]:
    ps = world.power
    built = tasks_base.built()
    offer, skipped = tasks_base.draw_offer(built, ps.last_offer, balance.POWER_TASK_OPTIONS,
                                           tasks_base.StreamDraw(world.rng))
    ps.offer = offer
    ps.offers += 1
    ps.selected = offer[0] if len(offer) == 1 else None
    note = ""
    if skipped:
        note = f" (only {len(built)} task(s) built: the 'new offer differs' rule is skipped)"
    world.emit("power", f"offer #{ps.offers}: {', '.join(offer)}{note}", what="offer", offer=list(offer),
               rule_skipped=skipped, source=source)
    return offer


def open_menu(world, p, source: str = "E") -> bool:
    """E at the switch (power off): the menu opens, the game pauses. The offer is kept until paid."""
    ps = world.power
    if ps.menu_open or not can_use(world, p):
        return False
    if not ps.paid and ps.offer is None:
        new_offer(world)
    if not ps.paid:
        ps.phase = "offer"
    ps.menu_open = True
    world.clock.pause("power")
    world.emit("power", f"menu open ({source}): {ps.phase}, offer {', '.join(ps.offer or ())}"
                        + (f", attempt {ps.attempts + 1}/{balance.POWER_ATTEMPTS}" if ps.paid else ""),
               what="menu_open", phase=ps.phase)
    return True


def close_menu(world, source: str = "close") -> bool:
    """Esc / E / Close. Never while a task runs (Esc there opens the pause menu instead)."""
    ps = world.power
    if not ps.menu_open or ps.phase == "running":
        return False
    _close(world, source)
    return True


def _close(world, source: str) -> None:
    ps = world.power
    ps.menu_open = False
    world.clock.task_active = False
    world.clock.resume("power")
    if ps.practice:
        ps.practice = False
        ps.task = None
        ps.task_key = None
        ps.phase = "offer"
        if not ps.paid:
            ps.selected = None
    if ps.phase == "running" and ps.task is not None:     # forced close (power on / off, a new match)
        ps.task = None
        ps.phase = "instructions" if ps.paid else "offer"
    world.emit("power", f"menu closed ({source})", what="menu_close")
    if ps.exhausted:
        ps.exhausted = False
        ps.phase = "offer"
        ps.task = None
        from mortui.data import texts
        world.emit("announce", texts.ANNOUNCEMENTS["power_retry"], key="power_retry")


def select(world, key: str) -> bool:
    ps = world.power
    if not ps.menu_open or ps.phase != "offer" or key not in (ps.offer or ()):
        return False
    ps.selected = key
    return True


def start(world, p, key: str | None = None, source: str = "menu") -> tuple[bool, str]:
    """Start: pays POWER_PRICE for POWER_ATTEMPTS attempts at the selected task, then its instruction screen.
    Refused (no coins, nothing selected): nothing is taken, the offer stays."""
    from mortui.systems import economy, interact
    ps = world.power
    if not ps.menu_open or ps.phase != "offer":
        return False, f"the power menu isn't on its offer ({'closed' if not ps.menu_open else ps.phase})"
    key = key or ps.selected
    if key is None or key not in (ps.offer or ()):
        return False, f"pick one of the offered tasks ({', '.join(ps.offer or ())})"
    cost = balance.POWER_PRICE
    if world.wallet.coins + 1e-9 < cost or not economy.spend(world, cost, "power"):
        interact.refuse(world, "no_coins", price=cost)
        world.emit("power", f"start refused: not enough coins ({economy.shown(world.wallet.coins)} < {cost})",
                   what="refused")
        return False, f"not enough coins ({economy.shown(world.wallet.coins)} < {cost})"
    world.interact.refusal = None                # an older "Not enough coins" is stale now
    ps.selected = key
    ps.task_key = key
    ps.paid = True
    ps.payments += 1
    ps.attempts = 0
    world.emit("buy", f"power task {key} for {cost} coins ({balance.POWER_ATTEMPTS} attempts)", what="power",
               price=cost, task=key)
    _new_instance(world)
    return True, f"paid {cost}: {key}"


def _new_instance(world) -> None:
    ps = world.power
    diff = ps.task_difficulty if ps.practice and ps.task_difficulty else world.difficulty
    draw = tasks_base.LocalDraw(ps.practice_seed) if ps.practice and ps.practice_seed is not None else \
        tasks_base.StreamDraw(world.rng)
    if ps.practice and ps.practice_seed is not None:
        ps.practice_seed += 1                    # Try again: a new instance, still repeatable
    ps.task = tasks_base.make(ps.task_key, diff, draw)
    ps.phase = "instructions"
    ps.flash = None
    world.clock.task_active = False
    world.emit("power", f"{'practice ' if ps.practice else ''}task {ps.task_key} ({diff}) instructions: "
                        f"{ps.task.instruction()}", what="instructions", task=ps.task_key)


def ready(world, source: str = "menu") -> bool:
    """Ready: the task starts on the task clock (the click on Ready is not task input)."""
    ps = world.power
    if not ps.menu_open or ps.phase != "instructions" or ps.task is None:
        return False
    ps.phase = "running"
    clock = world.clock
    clock.task_active = True
    ps.task.start(clock.task_time)
    world.emit("power", f"task {ps.task_key} started (task clock {clock.task_time:.2f} s, "
                        f"{ps.task.time_limit:g} s)", what="ready", task=ps.task_key)
    return True


def task_time(world) -> float:
    return world.clock.task_time


def update(world) -> None:
    """Every frame, also while the game is paused: the running task's timers on the task clock."""
    ps = world.power
    if ps.phase != "running" or ps.task is None:
        return
    before = ps.task.mistakes
    ps.task.update(task_time(world))
    if ps.task.mistakes > before:                # a heart lost to a timer (an Aim Test target faded)
        _after_input(world, False)
        return
    if ps.task.result is not None:
        _finish(world, "time" if ps.task.why == "time" else "task")


def _after_input(world, good: bool | None) -> None:
    ps = world.power
    if good is not None:
        ps.flash = ("good" if good else "bad", task_time(world))
        world.emit("power", f"task input: {'good' if good else 'mistake'}", what="task_input", good=good,
                   task=ps.task_key)
    if ps.task is not None and ps.task.result is not None:
        _finish(world, "task")


def _running(world):
    ps = world.power
    return ps.task if ps.phase == "running" and ps.task is not None and ps.task.running else None


def type_char(world, ch: str) -> None:
    t = _running(world)
    if t is not None and hasattr(t, "type_char"):
        t.type_char(ch)


def backspace(world) -> None:
    t = _running(world)
    if t is not None and hasattr(t, "backspace"):
        t.backspace()


def submit(world) -> bool | None:
    t = _running(world)
    if t is None or not hasattr(t, "submit"):
        return None
    good = t.submit(task_time(world))
    _after_input(world, good)
    return good


def press(world) -> bool | None:
    """Space (Timing Bar)."""
    t = _running(world)
    if t is None or not hasattr(t, "press"):
        return None
    good = t.press(task_time(world))
    _after_input(world, good)
    return good


def click(world, x: float, y: float) -> bool | None:
    """A left click in the task's arena (Aim Test), arena px."""
    t = _running(world)
    if t is None or not hasattr(t, "click"):
        return None
    good = t.click(x, y, task_time(world))
    _after_input(world, good)
    return good


def press_dir(world, direction: str) -> bool | None:
    """An arrow key / WASD (Signal Conflict)."""
    t = _running(world)
    if t is None or not hasattr(t, "press_dir"):
        return None
    good = t.press_dir(direction, task_time(world))
    _after_input(world, good)
    return good


def solve_step(world) -> str | None:
    """Automation: the right input for the running task's current step (a typed answer, a click on the
    target's center, the right direction). None if the running task has no such step."""
    t = _running(world)
    if t is None:
        return None
    now = task_time(world)
    if hasattr(t, "q_answer"):
        t.answer(t.q_answer, now)
        _after_input(world, True)
        return f"answered {t.q_answer}"
    if hasattr(t, "click"):
        x, y = t.pos
        got = click(world, x, y)
        return f"clicked {x:.0f},{y:.0f}: {'hit' if got else 'missed (it had faded)'}"
    if hasattr(t, "press_dir"):
        from mortui.tasks import signal_conflict
        d = signal_conflict.answer(t.prompt)
        got = press_dir(world, d)
        return f"pressed {d}: " + {None: "ignored (rule-switch grace)", True: "right", False: "wrong"}[got]
    return None


def release(world) -> None:
    t = _running(world)
    if t is not None and hasattr(t, "release"):
        t.release()


def finish(world, result: str, source: str = "task win|fail") -> bool:
    """End the running attempt now (test tool)."""
    t = _running(world)
    if t is None:
        return False
    now = task_time(world)
    if result == "win":
        t.win(now)
    else:
        t.fail(source, now)
    _finish(world, source)
    return True


def _finish(world, source: str) -> None:
    ps = world.power
    task = ps.task
    world.clock.task_active = False
    took = task.elapsed(task_time(world))
    if task.result == "win":
        world.emit("power", f"{'practice ' if ps.practice else ''}task {ps.task_key} WON in {took:.2f} s ({source})",
                   what="win", task=ps.task_key, practice=ps.practice)
        ps.history.append(f"{ps.task_key}: win")
        if ps.practice:
            ps.phase = "won"
            return
        ps.last_offer = ps.offer
        power_on(world, source=f"task {ps.task_key}")
        return
    sol = task.solution()
    world.emit("power", f"{'practice ' if ps.practice else ''}task {ps.task_key} FAILED ({task.why}) after "
                        f"{took:.2f} s" + (f"; solution {sol}" if sol else ""), what="fail", task=ps.task_key,
               why=task.why, practice=ps.practice)
    ps.history.append(f"{ps.task_key}: fail ({task.why})")
    ps.phase = "failed"
    if ps.practice:
        return
    ps.attempts += 1
    if ps.attempts >= balance.POWER_ATTEMPTS:
        ps.paid = False
        ps.exhausted = True
        ps.last_offer = ps.offer
        ps.offer = None
        ps.selected = None
        world.emit("power", f"attempts used up ({ps.attempts}/{balance.POWER_ATTEMPTS}): the next try pays again "
                            "with a new offer", what="exhausted")


def try_again(world, source: str = "menu") -> bool:
    """After a failure with attempts left: a new instance of the same task (no cost)."""
    ps = world.power
    if not ps.menu_open or ps.phase not in ("failed", "won") or ps.task_key is None:
        return False
    if not ps.practice and (not ps.paid or ps.attempts >= balance.POWER_ATTEMPTS):
        return False
    _new_instance(world)
    return True


def practice(world, key: str, difficulty: str | None = None, seed: int | None = None) -> None:
    """`task <name>`: the task in the real menu, no cost, attempts not counted, the power stays as it is."""
    ps = world.power
    if ps.menu_open:
        if ps.phase == "running":
            finish(world, "fail", "practice replaced it")
        _close(world, "practice")
    if ps.paid:
        raise ValueError("a paid power attempt is in progress (finish it first)")
    ps.practice = True
    ps.task_key = key
    ps.task_difficulty = difficulty or world.difficulty
    ps.practice_seed = seed
    ps.menu_open = True
    world.clock.pause("power")
    _new_instance(world)


def attempt_number(ps: PowerState) -> int:
    """The attempt shown on screen (1..POWER_ATTEMPTS)."""
    return min(balance.POWER_ATTEMPTS, ps.attempts + (0 if ps.phase == "failed" else 1))


def describe(world) -> list[str]:
    ps = world.power
    data = world.map.data
    lines = [f"Power {'on' if ps.on else 'off'}; switch #{ps.switch} in the {switch_room_name(world)} "
             f"(spots: {', '.join(f'#{s} {data.room_name(data.object_room(o))}' for s, o in ps.switches.items())})."]
    lines.append(f"  menu {'open' if ps.menu_open else 'closed'} · {ps.phase} · offer {', '.join(ps.offer or ()) or '-'}"
                 f" (last {', '.join(ps.last_offer or ()) or '-'}) · paid {ps.paid} · attempts {ps.attempts}/"
                 f"{balance.POWER_ATTEMPTS} · payments {ps.payments}")
    if ps.task is not None:
        info = ps.task.debug_info(task_time(world))
        lines.append("  task: " + " · ".join(f"{k} {v}" for k, v in info.items()))
    if ps.since is not None:
        lines.append(f"  last wave from {data.room_name(ps.origin)} at {ps.since:.2f} s")
    return lines


# ---- commands (doc 13 §13.8-§13.9) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, FLOAT, INT, ONOFF, REST, STR, Arg, CommandError

    def _room(world, name):
        if name is None:
            return None
        data = world.map.data
        want = name.strip().strip('"').lower()
        hits = [r for r in sorted(data.rooms) if data.room_name(r).lower().startswith(want) or r == want]
        if not hits:
            raise CommandError(f"No room called {name!r}.")
        return hits[0]

    def need_world(ctx):
        world = ctx.require_world()
        if world.power.switch is None:
            raise CommandError("This map has no power switch.")
        return world

    def power_show(ctx):
        world = ctx.require_world()
        ps = world.power
        lines = describe(world)
        if ps.on:
            now = world.time
            lines.append("  rooms: " + ", ".join(f"{world.map.data.room_name(r)} {room_level(ps, r, now):.2f}"
                                                 for r in sorted(world.map.data.rooms)))
        return lines

    def power_on_cmd(ctx, room=None, instant=None):
        world = ctx.require_world()
        quick = instant == "on"
        power_on(world, _room(world, room), wave=not quick, source="power on (dev)")
        ps = world.power
        if quick:
            return "Power on at once (no light wave, no message): a slide or scenario that starts powered."
        return (f"Power on: the lights flicker on from {world.map.data.room_name(ps.origin)} over "
                f"{balance.POWER_ON_FLICKER_TIME:g} s.")

    def power_off_cmd(ctx):
        power_off(ctx.require_world())
        return "Power off (test): lights off, the switch works again."

    def power_flicker(ctx):
        world = ctx.require_world()
        ps = world.power
        power_on(world, ps.origin if ps.on else None, source="power flicker (dev)")
        return f"Replaying the power-on light wave from {world.map.data.room_name(world.power.origin)}."

    def power_room(ctx, where):
        world = need_world(ctx)
        data = world.map.data
        want = where.strip().strip('"').lower()
        hits = [s for s, o in world.power.switches.items()
                if data.room_name(data.object_room(o)).lower().startswith(want)]
        if not hits:
            names = ", ".join(data.room_name(data.object_room(o)) for o in world.power.switches.values())
            raise CommandError(f"No switch spot in a room called {where!r} ({names}).")
        set_switch(world, hits[0])
        return f"Power switch: #{hits[0]} in the {switch_room_name(world)}."

    def task_keys_ok(text):
        keys = [k.strip().lower() for k in text.replace(",", " ").split()]
        built = tasks_base.built()
        if keys == ["all"]:
            return None
        bad = [k for k in keys if k not in built]
        if bad:
            return f"not built: {', '.join(bad)} (built: {', '.join(built)})"
        if not keys or len(set(keys)) != len(keys):
            return "different task keys (or all)"
        return None

    def power_offer(ctx, tasks):
        world = need_world(ctx)
        ps = world.power
        if ps.paid:
            raise CommandError("A payment is running: the offer changes after it (or 'power off').")
        keys = [k.strip().lower() for k in tasks.replace(",", " ").split()]
        if keys == ["all"]:
            keys = list(tasks_base.built())          # every built task (the presentation's task slides)
        ps.offer = tuple(sorted(keys, key=tasks_base._order))
        ps.selected = ps.offer[0] if len(ps.offer) == 1 else None
        if ps.menu_open:
            ps.phase = "offer"
        world.emit("power", f"offer forced: {', '.join(ps.offer)}", what="offer", offer=list(ps.offer), source="dev")
        return f"Power offer: {', '.join(ps.offer)}."

    def power_attempts(ctx, n):
        world = need_world(ctx)
        ps = world.power
        ps.attempts = n
        world.emit("power", f"attempts used set to {n} (dev)", what="dev")
        return f"Attempts used {n}/{balance.POWER_ATTEMPTS}" + ("" if ps.paid else " (nothing paid yet)") + "."

    def power_open(ctx):
        world = need_world(ctx)
        if not open_menu(world, world.player, "command"):
            raise CommandError("The power menu can't open (power on, or it's already open).")
        return f"Power menu open (paused): {world.power.phase}."

    def power_close(ctx):
        world = need_world(ctx)
        if not close_menu(world, "command"):
            raise CommandError("Nothing to close (the menu is closed, or a task is running: 'task win|fail').")
        return "Power menu closed."

    def power_start(ctx, task=None):
        world = need_world(ctx)
        ok, what = start(world, world.player, task.lower() if task else None, "command")
        if not ok:
            raise CommandError(f"Start refused: {what}.")
        return f"Started: {what}. Instructions: {world.power.task.instruction()}"

    def power_ready(ctx):
        world = need_world(ctx)
        if not ready(world, "command"):
            raise CommandError(f"Not on the instruction screen (menu {world.power.phase}).")
        return f"Task {world.power.task_key} running ({world.power.task.time_limit:g} s on the task clock)."

    def power_again(ctx):
        world = need_world(ctx)
        if not try_again(world, "command"):
            raise CommandError("No 'Try again' now.")
        return f"Try again: a new {world.power.task_key}."

    def task_open(ctx, name, difficulty=None, seed=None):
        world = ctx.require_world()
        key = name.lower()
        if key not in tasks_base.built():
            from mortui.data import texts
            raise CommandError(f"{texts.TASK_NAMES.get(key, key)} isn't built yet (built: "
                               f"{', '.join(tasks_base.built())}).")
        try:
            practice(world, key, difficulty, seed)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return (f"Practice {key} ({world.power.task_difficulty}{', seed ' + str(seed) if seed is not None else ''}): "
                f"no cost, the power stays {'on' if world.power.on else 'off'}. Ready starts it.")

    def task_answer(ctx, state):
        world = ctx.require_world()
        world.power.show_answer = state == "on"
        hint = world.power.task.answer_hint() if world.power.task is not None else None
        return f"Task answer {'shown' if world.power.show_answer else 'hidden'}" + (f" (now: {hint})." if hint else ".")

    def task_end(ctx, result):
        world = ctx.require_world()
        if not finish(world, result, f"task {result} (dev)"):
            raise CommandError("No task is running.")
        return f"Task {result}. Menu: {world.power.phase if world.power.menu_open else 'closed'}."

    def task_type(ctx, text):
        world = ctx.require_world()
        if _running(world) is None:
            raise CommandError("No task is running.")
        for ch in text.strip():
            type_char(world, ch)
        return f"Typed '{text.strip()}'."

    def task_enter(ctx):
        world = ctx.require_world()
        if _running(world) is None:
            raise CommandError("No task is running.")
        got = submit(world)
        return {None: "Enter: nothing (empty field).", True: "Enter: correct.", False: "Enter: wrong."}[got]

    def task_solve(ctx):
        """The right input for the running task's current step (automation)."""
        world = ctx.require_world()
        got = solve_step(world)
        if got is None:
            raise CommandError("No task with a step to solve is running (Timing Bar: 'task space' in the zone).")
        return f"Solve: {got}."

    def task_click(ctx, x, y):
        world = ctx.require_world()
        t = _running(world)
        if t is None or not hasattr(t, "click"):
            raise CommandError("No clicking task (Aim Test) is running.")
        got = click(world, x, y)
        return f"Click at {x:g},{y:g} (arena px): " + ("hit." if got else "empty space (costs nothing).")

    def task_dir(ctx, direction):
        world = ctx.require_world()
        t = _running(world)
        if t is None or not hasattr(t, "press_dir"):
            raise CommandError("No direction task (Signal Conflict) is running.")
        got = press_dir(world, direction)
        return f"{direction}: " + {None: "ignored (rule-switch grace).", True: "right.", False: "wrong (a heart)."}[got]

    def task_space(ctx):
        world = ctx.require_world()
        if _running(world) is None:
            raise CommandError("No task is running.")
        got = press(world)
        release(world)
        return {None: "Space: ignored.", True: "Space: hit.", False: "Space: miss (a heart)."}[got]

    def seed_ok(v):
        return None if v >= 0 else "must be 0 or more"

    def att_ok(v):
        return None if 0 <= v < balance.POWER_ATTEMPTS else f"must be 0..{balance.POWER_ATTEMPTS - 1}"

    reg.add("power", power_show, help="power state, the switch, the menu, offer, attempts, the task; room levels")
    reg.add("power on", power_on_cmd,
            args=[Arg("room", STR, optional=True, help="the room the wave starts from (default: the switch room)")],
            options=[Arg("instant", ONOFF, help="on: lights on at once, no wave and no message (slides, setups)")],
            help="power on through the real power-on (lights from the switch, message, sound)", example="power on")
    reg.add("power off", power_off_cmd, help="test only: lights off, the switch works again (doc 13 §13.8)")
    reg.add("power flicker", power_flicker, help="replay the power-on light wave")
    reg.add("power room", power_room, args=[Arg("where", REST, help="library | taxidermy | master")],
            help="move the switch to the spot in that room (best in a scenario's setup)", example="power room library")
    reg.add("power offer", power_offer, args=[Arg("tasks", REST, check=task_keys_ok,
                                                   help="built task keys, or all (every built task)")],
            help="force the task offer (before paying)", example="power offer quick_math timing_bar")
    reg.add("power attempts", power_attempts, args=[Arg("n", INT, check=att_ok)],
            help="set the attempts used of the current payment", example="power attempts 2")
    reg.add("power open", power_open, help="test tool: open the power menu from anywhere (E at the switch)")
    reg.add("power close", power_close, help="close the power menu (Esc / E)")
    reg.add("power start", power_start, args=[Arg("task", STR, optional=True, help="an offered task (default: selected)")],
            help="pay and start a task (the menu's Start)", example="power start quick_math")
    reg.add("power ready", power_ready, help="the instruction screen's Ready (the task clock starts)")
    reg.add("power again", power_again, help="the failure screen's Try again")
    reg.add("task", task_open,
            args=[Arg("name", CHOICE, choices=list(balance.TASK_ORDER), what="task"),
                  Arg("difficulty", CHOICE, optional=True, choices=list(tasks_base.DIFFICULTIES))],
            options=[Arg("seed", INT, check=seed_ok, help="a repeatable instance")],
            help="practice a task in the real menu: no cost, success doesn't turn the power on",
            example="task timing_bar hard seed=3")
    reg.add("task answer", task_answer, args=[Arg("state", ONOFF)], help="show the solution while playing")
    reg.add("task win", lambda ctx: task_end(ctx, "win"), help="end the running attempt as a success")
    reg.add("task fail", lambda ctx: task_end(ctx, "fail"), help="end the running attempt as a failure")
    reg.add("task type", task_type, args=[Arg("text", REST)], help="type into a typed-answer task",
            example="task type -12")
    reg.add("task enter", task_enter, help="Enter (submit the typed answer)")
    reg.add("task solve", task_solve, help="the right input for the current step: answer, click the target, the "
                                           "right direction (automation)")
    reg.add("task click", task_click, args=[Arg("x", FLOAT, help="arena px from the left"),
                                            Arg("y", FLOAT, help="arena px from the top")],
            help="a left click in the Aim Test arena", example="task click 320 115")
    reg.add("task dir", task_dir, args=[Arg("direction", CHOICE, choices=["left", "up", "right", "down"])],
            help="an arrow key / WASD (Signal Conflict)", example="task dir left")
    reg.add("task space", task_space, help="press Space once (Timing Bar)")
