"""Rota Fortunae, the gambling wheel (doc 10 §4-§5, doc 12 B5 / C1, doc 12b §6-§7). Pure module: no pygame.

The machine (Alchemy Lab, map object `rota_fortunae`, needs power) opens a non-pausing side panel (systems/sidepanel.py,
kind "rota"): choose a wheel (Even 6 red / 6 black, Lopsided 4 red / 8 black), a color (the panel shows its chance
and payout), the bet (steps of GAMBLE_BET_STEP, -/+ and Max = the lower of your coins rounded down to a step and
GAMBLE_MAX_BET, at least GAMBLE_MIN_BET), then Spin (E): the bet is paid, the menu closes and the wheel spins for
GAMBLE_SPIN_TIME on the GAME clock (moving and fighting go on). When it stops, a win pays bet x payout (reason
"gamble"), a loss keeps the bet. The result counts wherever the player is (`update` runs every game step).
One spin at a time: the menu can't be opened while the wheel spins ("The wheel is still spinning.").

The odds are perfectly fair: chance x payout = 1 for every wheel and color (balance load check + pytest). Pure random
(the `gamble` stream), no shuffle bag (doc 10 §4: a bag could be tracked).

The wheel's look is a pure function of the spin (`wheel_angle`), so the HUD wheel panel and the machine's sprite
show the same wheel, and the pointer always stops on the drawn segment.

The round-8 rumor (doc 10 §5): when round GAMBLE_HINT_AFTER_ROUND ends, "Some say you can gamble all your coins in
the lab..." in the message font, every match.

Plain functions: segments, chance, payout, max_bet, clamp_bet, set_wheel, set_color, toggle_color, change_bet,
set_bet, bet_max, spin, update, wheel_angle, landed_segment, round_ended, describe.
Commands: `gamble`, `gamble odds`, `gamble next <red|black|win|lose|off>`, `gamble spin [wheel] [color] [bet]`,
`rota wheel|color|bet|max|spin`.
"""

from __future__ import annotations

import math
from collections import deque

import balance

KIND = "rota_fortunae"
WHEELS = ("even", "lopsided")
COLORS = ("red", "black")
FORCES = ("red", "black", "win", "lose")


# ---- the wheels (pure) -------------------------------------------------------------------------------
def segments(wheel: str) -> list[str]:
    """The wheel's segments clockwise from its zero mark: the colors spread as evenly as they can be
    (Even: red, black, red, black...; Lopsided: red, black, black, red, black, black...)."""
    counts = balance.GAMBLE_WHEELS[wheel]
    total = sum(counts.values())
    order = sorted(counts, key=lambda c: (counts[c], COLORS.index(c) if c in COLORS else len(COLORS), c))
    out = [None] * total                                         # the rarest color is placed first (ties: red)
    for color in order[:-1]:
        n = counts[color]
        for i in range(n):
            j = (i * total) // n
            while out[j] is not None:
                j = (j + 1) % total
            out[j] = color
    for j in range(total):
        if out[j] is None:
            out[j] = order[-1]
    return out


def chance(wheel: str, color: str) -> float:
    counts = balance.GAMBLE_WHEELS[wheel]
    return counts.get(color, 0) / sum(counts.values())


def payout(wheel: str, color: str) -> float:
    """What a winning bet gives back, as bet x this (x2: a bet of 100 returns 200)."""
    return float(balance.GAMBLE_PAYOUTS[wheel][color])


def fair(wheel: str, color: str) -> float:
    """chance x payout: exactly 1 on a fair wheel (doc 10 §4)."""
    return chance(wheel, color) * payout(wheel, color)


def max_bet(coins: float) -> int:
    """Max (doc 10 §4): the lower of your coins rounded DOWN to a bet step and GAMBLE_MAX_BET. Below the minimum bet
    it is 0 (nothing can be bet)."""
    step = balance.GAMBLE_BET_STEP
    top = min(balance.GAMBLE_MAX_BET, int(math.floor(coins + 1e-9) // step) * step)
    return top if top >= balance.GAMBLE_MIN_BET else 0


def clamp_bet(bet: int) -> int:
    """A bet on the step grid, between the minimum and the maximum bet (not limited by the coins: a bet you can't
    afford shows its price red)."""
    step = balance.GAMBLE_BET_STEP
    bet = int(bet) // step * step
    return max(balance.GAMBLE_MIN_BET, min(balance.GAMBLE_MAX_BET, bet))


def landed_segment(wheel: str, angle: float) -> int:
    """The segment under the pointer (top) when the wheel is turned `angle` degrees clockwise."""
    n = len(segments(wheel))
    a = (-angle) % 360.0
    return min(n - 1, int(a / (360.0 / n)))


def target_angle(wheel: str, segment: int, offset: float) -> float:
    """A wheel angle (0..360) that puts `segment` under the pointer, `offset` (-0.5..0.5 of a segment) off its
    middle."""
    n = len(segments(wheel))
    return (-(segment + 0.5 + offset) * 360.0 / n) % 360.0


def ease(x: float) -> float:
    """The spin slows down to a stop (cubic ease-out)."""
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


class Spin:
    """One spin: its bet, the segment drawn when it was paid, and where the wheel turns from and to."""
    __slots__ = ("id", "wheel", "color", "bet", "started", "ends", "segment", "landed", "won", "paid_back", "profit",
                 "settled", "settled_at", "start_angle", "end_angle", "forced")

    def __init__(self, sid: int, wheel: str, color: str, bet: int, started: float, segment: int, start_angle: float,
                 offset: float, forced: str = ""):
        self.id = sid
        self.wheel, self.color, self.bet = wheel, color, int(bet)
        self.started = started
        self.ends = started + balance.GAMBLE_SPIN_TIME
        self.segment = segment
        self.landed = segments(wheel)[segment]
        self.won = self.landed == color
        self.paid_back = bet * payout(wheel, color) if self.won else 0.0
        self.profit = self.paid_back - bet
        self.settled = False
        self.settled_at: float | None = None
        self.start_angle = start_angle % 360.0
        turns = max(0, int(balance.GAMBLE_SPIN_TURNS))
        stop = target_angle(wheel, segment, offset)
        self.end_angle = self.start_angle + turns * 360.0 + (stop - self.start_angle) % 360.0
        self.forced = forced

    def angle(self, now: float) -> float:
        t = balance.GAMBLE_SPIN_TIME
        k = 1.0 if t <= 0 else ease((now - self.started) / t)
        return self.start_angle + (self.end_angle - self.start_angle) * k

    def left(self, now: float) -> float:
        return max(0.0, self.ends - now)

    def debug_info(self, now: float) -> str:
        state = (f"spinning {self.left(now):.1f} s" if not self.settled else
                 f"{'won' if self.won else 'lost'} {self.profit:+g}")
        return (f"#{self.id} {self.wheel} {self.color} bet {self.bet} -> {self.landed} (segment {self.segment})"
                f" · {state}" + (f" · forced {self.forced}" if self.forced else ""))


class GambleState:
    """The panel's choices (kept between openings), the spin in progress and the last result."""

    def __init__(self):
        self.wheel = WHEELS[0]
        self.color = COLORS[0]
        self.bet = clamp_bet(balance.GAMBLE_START_BET)
        self.spin: Spin | None = None            # the current / last spin (the HUD panel shows it until it fades)
        self.angles = {w: 0.0 for w in WHEELS}   # where each wheel rests (the machine shows the one last bet on)
        self.shown_wheel = WHEELS[0]             # the wheel the machine's sprite shows
        self.force_next = ""                     # `gamble next <red|black|win|lose>`
        self.spins = 0
        self.wins = 0
        self.net = 0.0                           # coins won minus coins lost, this match
        self.history: deque = deque(maxlen=8)    # finished spins (panel)
        self.rumor_shown = False                 # the round-8 rumor (once per match)

    def spinning(self) -> bool:
        return self.spin is not None and not self.spin.settled

    def debug_info(self, now: float) -> dict:
        return {"rota": f"{self.wheel} · {self.color} · bet {self.bet} (max {balance.GAMBLE_MAX_BET:,})",
                "spin": self.spin.debug_info(now) if self.spin is not None else "-",
                "rota total": f"{self.spins} spins, {self.wins} won, net {self.net:+g}"
                + (f" · next forced {self.force_next}" if self.force_next else "")}


# ---- the machine -------------------------------------------------------------------------------------
def machine(world):
    for _mid, obj in sorted(world.rota_machines.items()):
        return obj
    return None


def wheel_angle(world, wheel: str | None = None) -> float:
    """The wheel's angle now (degrees clockwise): turning during a spin, else where it rests."""
    gs = world.gamble
    sp = gs.spin
    wheel = wheel or gs.shown_wheel
    if sp is not None and sp.wheel == wheel and not sp.settled:
        return sp.angle(world.time)
    return gs.angles.get(wheel, 0.0)


# ---- the panel's choices -----------------------------------------------------------------------------
def set_wheel(world, wheel: str) -> bool:
    gs = world.gamble
    if wheel not in WHEELS:
        return False
    if gs.wheel != wheel:
        gs.wheel = wheel
        gs.shown_wheel = wheel
        world.emit("gamble", f"Rota Fortunae: {wheel} wheel ({describe_choice(wheel, gs.color)})", what="wheel",
                   wheel=wheel)
    return True


def set_color(world, color: str) -> bool:
    gs = world.gamble
    if color not in COLORS:
        return False
    if gs.color != color:
        gs.color = color
        world.emit("gamble", f"Rota Fortunae: bet on {color} ({describe_choice(gs.wheel, color)})", what="color",
                   color=color)
    return True


def toggle_color(world) -> str:
    gs = world.gamble
    set_color(world, COLORS[(COLORS.index(gs.color) + 1) % len(COLORS)])
    return gs.color


def set_bet(world, bet: int, source: str = "") -> int:
    gs = world.gamble
    new = clamp_bet(bet)
    if new != gs.bet:
        gs.bet = new
        world.emit("gamble", f"Rota Fortunae: bet {new}" + (f" ({source})" if source else ""), what="bet", bet=new)
    return gs.bet


def change_bet(world, steps: int) -> int:
    """-/+ (and the mouse wheel): the bet moves by GAMBLE_BET_STEP per step."""
    return set_bet(world, world.gamble.bet + steps * balance.GAMBLE_BET_STEP, f"{steps:+d} step")


def bet_max(world) -> int:
    """Max: the lower of your coins (rounded down to a step) and the max bet; with less than the minimum bet the bet
    stays at the minimum (shown red)."""
    top = max_bet(world.wallet.coins)
    return set_bet(world, top if top else balance.GAMBLE_MIN_BET, "Max")


def describe_choice(wheel: str, color: str) -> str:
    return f"{chance(wheel, color):.0%} chance, pays x{payout(wheel, color):g}"


def spin_state(world) -> str:
    """"spinning", "no_power", "poor" (red price, grayed Spin) or "spin"."""
    from mortui.systems import economy
    gs = world.gamble
    if gs.spinning():
        return "spinning"
    if not world.power.on:
        return "no_power"
    return "spin" if economy.can_afford(world, gs.bet) else "poor"


def _draw_segment(world, wheel: str, color: str) -> tuple[int, str]:
    """The landing segment, drawn from the `gamble` stream when the bet is paid (a forced `gamble next` picks a
    matching segment from the same stream)."""
    gs = world.gamble
    segs = segments(wheel)
    force, gs.force_next = gs.force_next, ""
    if force:
        want = {"win": color, "lose": next(c for c in COLORS if c != color)}.get(force, force)
        options = [i for i, c in enumerate(segs) if c == want]
        if options:
            return world.rng.choice("gamble", "rota_forced", options, key=lambda i: i), force
    return world.rng.randint("gamble", "rota_segment", 0, len(segs) - 1), ""


def spin(world, p, source: str = "E") -> bool:
    """Spin (E / the Spin button / `rota spin`): pay the bet, close the menu, start the wheel. True if it spun."""
    from mortui.systems import economy, interact, sidepanel
    gs = world.gamble
    if p is None or p.dead:
        return False
    st = spin_state(world)
    if st == "spinning":
        interact.refuse(world, "wheel_spinning")
        return False
    if st == "no_power":
        interact.refuse(world, "needs_power")
        return False
    bet = clamp_bet(gs.bet)
    wheel, color = gs.wheel, gs.color
    if st == "poor" or not economy.spend(world, bet, f"Rota Fortunae bet {bet} on {color} ({wheel})"):
        interact.refuse(world, "no_coins", price=bet)
        return False
    seg, forced = _draw_segment(world, wheel, color)
    offset = world.rng.uniform("cosmetic", "rota_offset", -balance.GAMBLE_LAND_SPREAD, balance.GAMBLE_LAND_SPREAD)
    gs.spins += 1
    gs.shown_wheel = wheel
    gs.spin = Spin(gs.spins, wheel, color, bet, world.time, seg, gs.angles[wheel], offset, forced)
    obj = machine(world)
    world.emit("gamble", f"Rota Fortunae spin #{gs.spins}: {bet} on {color} ({wheel}, {describe_choice(wheel, color)})"
                         f" ({source})" + (f" [forced {forced}]" if forced else ""),
               what="spin", wheel=wheel, color=color, bet=bet, spin=gs.spins, machine=None if obj is None else obj.id)
    if world.panel.open and world.panel.kind == "rota":
        sidepanel.close(world, "spin")
    return True


def update(world) -> None:
    """Every game step: a spin whose time is up settles: the result counts wherever the player is."""
    from mortui.systems import economy
    gs = world.gamble
    sp = gs.spin
    if sp is None or sp.settled or world.time < sp.ends - balance.TIME_EPSILON:
        return
    sp.settled = True
    sp.settled_at = world.time
    gs.angles[sp.wheel] = sp.end_angle % 360.0
    if sp.won:
        gs.wins += 1
        economy.add(world, sp.paid_back, "gamble", f"Rota Fortunae win: {sp.bet} x{payout(sp.wheel, sp.color):g}")
    gs.net += sp.profit
    gs.history.append((sp.id, sp.wheel, sp.color, sp.bet, sp.landed, sp.profit))
    world.emit("gamble", f"Rota Fortunae #{sp.id} landed on {sp.landed}: {'won' if sp.won else 'lost'} "
                         f"{sp.profit:+g} (bet {sp.bet} on {sp.color})",
               what="result", won=sp.won, profit=sp.profit, landed=sp.landed, bet=sp.bet, spin=sp.id)


def result_alpha(world) -> float:
    """The HUD wheel panel: 1 while spinning and while the result shows, then it fades (0 = hidden)."""
    sp = world.gamble.spin
    if sp is None:
        return 0.0
    if not sp.settled:
        return 1.0
    since = world.time - (sp.settled_at if sp.settled_at is not None else sp.ends)
    hold, fade = balance.GAMBLE_RESULT_TIME, balance.GAMBLE_RESULT_FADE
    if since <= hold:
        return 1.0
    if fade <= 0 or since >= hold + fade:
        return 0.0
    return 1.0 - (since - hold) / fade


def prompt_for(world, p, mid: int) -> tuple[str, str, dict]:
    if not world.power.on:
        return "machine_no_power", "prompt", {}
    if world.gamble.spinning():
        return "rota_spinning", "prompt", {}
    return "rota", "prompt", {}


# ---- the side panel (systems/sidepanel.py asks these) ------------------------------------------------------
# 1 / 2: the Even / Lopsided wheel · 3: the other color · Q: Max bet · -/+ or the mouse wheel: the bet · E: Spin
def panel_choices(world, p) -> list:
    return ["even", "lopsided", "color", "max"]


def panel_select(world, p, index: int) -> str | None:
    if index in (0, 1):
        set_wheel(world, WHEELS[index])
        return WHEELS[index]
    if index == 2:
        return toggle_color(world)
    if index == 3:
        bet_max(world)
        return "max"
    return None


def panel_confirm(world, p) -> bool:
    return spin(world, p)


# ---- the round-8 rumor (doc 10 §5) ------------------------------------------------------------------------
def round_ended(world, round_no: int) -> bool:
    gs = world.gamble
    if round_no != balance.GAMBLE_HINT_AFTER_ROUND or gs.rumor_shown:
        return False
    show_rumor(world, f"round {round_no} ended")
    return True


def show_rumor(world, source: str = "dev") -> None:
    world.gamble.rumor_shown = True
    world.emit("announce", f"rumor round 8 ({source})", msg_kind="rumor", key="rumor_r8", tag="rumor_r8",
               duration=balance.GAMBLE_HINT_TIME)


def describe(world) -> list[str]:
    gs = world.gamble
    obj = machine(world)
    lines = [f"Rota Fortunae #{obj.id if obj else '-'} ({'power on' if world.power.on else 'needs power'}): "
             f"{gs.wheel} wheel, {gs.color} ({describe_choice(gs.wheel, gs.color)}), bet {gs.bet}, "
             f"Max now {max_bet(world.wallet.coins)}",
             f"  spin: {gs.spin.debug_info(world.time) if gs.spin is not None else '-'}",
             f"  {gs.spins} spins, {gs.wins} won, net {gs.net:+g}" + (f", next forced {gs.force_next}" if gs.force_next
                                                                     else "")]
    for sid, wheel, color, bet, landed, profit in gs.history:
        lines.append(f"  #{sid} {wheel} {color} {bet} -> {landed} {profit:+g}")
    return lines


# ---- commands ------------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, Arg, CommandError

    def need_world(ctx):
        world = ctx.require_world()
        if world.player is None:
            raise CommandError("No player.")
        return world, world.player

    def need_panel(world):
        if not (world.panel.open and world.panel.kind == "rota"):
            raise CommandError("The Rota Fortunae panel isn't open (E at the wheel in the Alchemy Lab opens it).")

    def show(ctx):
        world, _p = need_world(ctx)
        return describe(world)

    def odds(ctx):
        lines = ["Rota Fortunae odds (doc 10 §4): chance x payout = 1 on every bet"]
        for w in WHEELS:
            segs = segments(w)
            lines.append(f"  {w}: {' '.join(s[0].upper() for s in segs)}")
            for c in COLORS:
                lines.append(f"    {c:<5} chance {chance(w, c):.4f} x pays {payout(w, c):g} = {fair(w, c):.4f}")
        return lines

    def nxt(ctx, what):
        world, _p = need_world(ctx)
        world.gamble.force_next = "" if what == "off" else what
        world.emit("rng", f"forced gamble/rota next = {what} (gamble next)")
        return f"The next spin: {what}." if what != "off" else "No forced spin."

    def spin_cmd(ctx, wheel=None, color=None, bet=None):
        world, p = need_world(ctx)
        if wheel:
            set_wheel(world, wheel)
        if color:
            set_color(world, color)
        if bet is not None:
            set_bet(world, int(bet), "command")
        ok = spin(world, p, "command")
        gs = world.gamble
        return (f"Spinning: {gs.spin.debug_info(world.time)}" if ok else
                f"Not spun ({spin_state(world)}).")

    def rota_wheel(ctx, wheel):
        world, _p = need_world(ctx)
        need_panel(world)
        set_wheel(world, wheel)
        return f"Wheel: {wheel} ({describe_choice(wheel, world.gamble.color)})."

    def rota_color(ctx, color):
        world, _p = need_world(ctx)
        need_panel(world)
        set_color(world, color)
        return f"Color: {color} ({describe_choice(world.gamble.wheel, color)})."

    def rota_bet(ctx, amount):
        world, _p = need_world(ctx)
        need_panel(world)
        a = amount.strip()
        if a[:1] in "+-" and a[1:].isdigit():
            change_bet(world, int(a) // balance.GAMBLE_BET_STEP if abs(int(a)) >= balance.GAMBLE_BET_STEP
                       else (1 if a[0] == "+" else -1))
        elif a.isdigit():
            set_bet(world, int(a), "command")
        else:
            raise CommandError("A bet: 250, +10 or -10.")
        return f"Bet {world.gamble.bet}."

    def rota_max(ctx):
        world, _p = need_world(ctx)
        need_panel(world)
        return f"Max bet: {bet_max(world)}."

    def rota_spin(ctx):
        world, p = need_world(ctx)
        need_panel(world)
        from mortui.systems import sidepanel
        ok = sidepanel.confirm(world, p)
        return "Spin pressed: " + ("spinning." if ok else f"refused ({spin_state(world)}).")

    def rumor8(ctx):
        world, _p = need_world(ctx)
        show_rumor(world, "command")
        return "Round-8 rumor shown."

    from mortui.core.commands import REST
    reg.add("gamble", show, help="Rota Fortunae: the panel's choices, the spin, results this match")
    reg.add("gamble odds", odds, help="both wheels' segments, chances and payouts (the fair-odds check)")
    reg.add("gamble next", nxt, args=[Arg("what", CHOICE, choices=list(FORCES) + ["off"])],
            help="test tool: force the next spin's color (red / black) or result (win / lose)", example="gamble next win")
    reg.add("gamble spin", spin_cmd, args=[Arg("wheel", CHOICE, optional=True, choices=list(WHEELS)),
                                           Arg("color", CHOICE, optional=True, choices=list(COLORS)),
                                           Arg("bet", "int", optional=True)],
            help="test tool: spin from anywhere (pays, refuses like Spin does)", example="gamble spin lopsided red 300")
    reg.add("gamble rumor", rumor8, help="test tool: show the round-8 rumor now")
    reg.add("rota wheel", rota_wheel, args=[Arg("wheel", CHOICE, choices=list(WHEELS))],
            help="1 / 2 inside the Rota Fortunae panel (the wheel)", example="rota wheel lopsided")
    reg.add("rota color", rota_color, args=[Arg("color", CHOICE, choices=list(COLORS))],
            help="3 inside the Rota Fortunae panel (the color)", example="rota color black")
    reg.add("rota bet", rota_bet, args=[Arg("amount", REST, help="a bet, or +n / -n")],
            help="-/+ inside the Rota Fortunae panel (the bet, steps of 10)", example="rota bet 300")
    reg.add("rota max", rota_max, help="Q / Max inside the Rota Fortunae panel")
    reg.add("rota spin", rota_spin, help="E / Spin inside the Rota Fortunae panel")
