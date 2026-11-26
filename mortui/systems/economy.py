"""Economy: the wallet, the coin ledger and the coin rule (doc 11 §1). Pure module: no pygame.

The coin rule: every hit pays COINS_PER_HP per HP it actually REMOVES, x the creature's coin_mult. The
killing hit only pays for the HP that was left, so overkill pays nothing extra (`hit_coins`).

Coins are a decimal number; the HUD shows them rounded down (`shown`).

Every change goes through `add` / `spend` / `set_coins` and lands in the ledger with its reason and the
exact balance after it (doc 13 §6.4). Dev grants are marked `dev`, so they never mix with income.
Reasons: hit (damage income), repair (slice 6), golden (slice 20), gamble (slice 23), buy, dev.
Prices: doors by tier and armor by points + strong tax (slice 8, doc 11 §4.1, §4.4); later slices add theirs.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import balance

REASONS = ("hit", "repair", "golden", "gamble", "buy", "dev")


@dataclass(frozen=True)
class Entry:
    time: float
    amount: float              # + income, - spending
    reason: str                # one of REASONS
    source: str                # "pistol -> dummy#3", "door #49", "coins command"...
    balance: float             # exact coins after this change


class Wallet:
    def __init__(self, coins: float = 0.0):
        self.coins = float(coins)
        self.ledger: deque[Entry] = deque(maxlen=balance.LEDGER_KEEP)
        self.totals: dict[str, float] = {r: 0.0 for r in REASONS}     # summed by reason (round summary, slice 7)
        self.earned = 0.0          # income (everything but dev and buy)
        self.spent = 0.0

    def debug_info(self) -> dict:
        return {"coins": round(self.coins, 3), "shown": shown(self.coins), "earned": round(self.earned, 3),
                "spent": round(self.spent, 3), "ledger lines": len(self.ledger)}


# ---- pure rules (pytest) -------------------------------------------------------------------------
def hit_coins(hp_before: float, damage: float, coin_mult: float = 1.0) -> tuple[float, float]:
    """(hp removed, coins) for one hit. Overkill pays nothing: removed = min(damage, hp left).
    An infinite-HP target (the lane dummy) loses the full damage every hit."""
    removed = max(0.0, min(damage, hp_before))
    return removed, removed * balance.COINS_PER_HP * coin_mult


def door_price(tier) -> int:
    """Door price by the tier the map stores (0-3): balance.DOOR_PRICE_TIER_<n>."""
    try:
        t = int(tier)
    except (TypeError, ValueError):
        raise ValueError(f"bad door tier {tier!r}") from None
    if not 0 <= t <= 3:
        raise ValueError(f"bad door tier {tier!r} (0-3)")
    return getattr(balance, f"DOOR_PRICE_TIER_{t}")


def armor_points(piece: str, tier: str) -> int:
    """Defense points of one piece at a tier ('weak' / 'strong')."""
    table = {"weak": balance.ARMOR_WEAK, "strong": balance.ARMOR_STRONG}.get(tier)
    if table is None or piece not in table:
        raise ValueError(f"bad armor {piece} {tier}")
    return table[piece]


def armor_price(piece: str, tier: str) -> int:
    """Every point costs ARMOR_PRICE_PER_POINT; a strong piece adds ARMOR_STRONG_TAX (doc 11 §4.4)."""
    price = armor_points(piece, tier) * balance.ARMOR_PRICE_PER_POINT
    return price + (balance.ARMOR_STRONG_TAX if tier == "strong" else 0)


def upgrade_price(key: str, tier: int) -> int:
    """Upgrade `tier` (1..3) of weapon `key` (doc 11 §4.5): UPGRADE_BASE_PRICES[tier] x (1 + the weapon's
    adjustment), rounded to UPGRADE_PRICE_ROUND (Pistol U2: 2,700 x 0.8 = 2,160 -> 2,150)."""
    raw = balance.UPGRADE_BASE_PRICES[tier - 1] * (1.0 + balance.UPGRADE_PRICE_ADJUST.get(key, 0.0))
    step = balance.UPGRADE_PRICE_ROUND
    return int(round(raw / step) * step)


def shown(coins: float) -> int:
    """What the HUD shows: rounded down (doc 11 §1.1). Float noise (49.9999999) is not a coin lost."""
    return math.floor(coins + 1e-9)


# ---- changes -------------------------------------------------------------------------------------
def _record(world, amount: float, reason: str, source: str) -> Entry:
    w = world.wallet
    if reason not in REASONS:
        raise ValueError(f"unknown coin reason {reason!r}")
    if w.ledger.maxlen != balance.LEDGER_KEEP:                # F5 changed the size
        w.ledger = deque(w.ledger, maxlen=balance.LEDGER_KEEP)
    w.coins += amount
    if abs(w.coins) < 1e-9:
        w.coins = 0.0
    w.totals[reason] = w.totals.get(reason, 0.0) + amount
    if reason == "buy":
        w.spent -= amount
    elif reason != "dev":
        w.earned += amount
    entry = Entry(world.time, amount, reason, source, w.coins)
    w.ledger.append(entry)
    world.emit("coins", f"{amount:+g} {reason} ({source}) -> {w.coins:g}", amount=amount, reason=reason,
               source=source, coins=w.coins)
    return entry


def add(world, amount: float, reason: str, source: str = "") -> Entry | None:
    """Income (or a dev grant). 0 coins records nothing (an Energy Shield hit pays 0)."""
    if amount == 0:
        return None
    return _record(world, amount, reason, source)


def can_afford(world, price: float) -> bool:
    return world.wallet.coins + 1e-9 >= price


def spend(world, price: float, source: str) -> bool:
    """Pay `price` for `source`. False (and nothing changes) if the coins aren't there."""
    if price < 0:
        raise ValueError("a price can't be negative")
    if not can_afford(world, price):
        return False
    if price:
        _record(world, -price, "buy", source)
    return True


def set_coins(world, value: float, source: str = "coins command") -> None:
    """Dev: set the balance (logged as `dev`)."""
    _record(world, max(0.0, value) - world.wallet.coins, "dev", source)


# ---- commands (doc 13 §13.1) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import AMOUNT, Arg, CommandError

    def coins(ctx, value=None):
        world = ctx.require_world()
        w = world.wallet
        if value is not None:
            want = value.apply(w.coins)
            if want < 0:
                raise CommandError(f"Coins can't go below 0 (asked for {want:g}).")
            set_coins(world, want)
        return f"Coins {w.coins:g} (shown {shown(w.coins)}). Earned {w.earned:g}, spent {w.spent:g}."

    def ledger(ctx, n=None):
        world = ctx.require_world()
        rows = list(world.wallet.ledger)[-(int(n) if n else balance.DEV_LOG_TAIL * 2):]
        if not rows:
            return "The ledger is empty."
        out = [f"[{e.time:8.3f}] {e.amount:+g} {e.reason:<6} {e.source} -> {e.balance:g}" for e in rows]
        totals = ", ".join(f"{r} {v:+g}" for r, v in world.wallet.totals.items() if v)
        return out + [f"totals: {totals or '-'}"]

    reg.add("coins", coins, args=[Arg("value", AMOUNT, optional=True, help="set, or +n / -n to add (logged as dev)")],
            help="show / set coins", example="coins +500")
    reg.add("ledger", ledger, args=[Arg("n", "int", optional=True, help="lines (default 16)")],
            help="the last coin changes with their reason and exact balance")
