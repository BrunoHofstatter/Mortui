"""Armor stations (doc 02 §6, doc 11 §4.4, doc 12 B5, doc 12b §4, §7). Pure module: no pygame.

8 fixed stands, one per piece x tier (map objects `armor_station`, props piece + tier). E (press) buys the
piece: price = points x ARMOR_PRICE_PER_POINT (+ ARMOR_STRONG_TAX for strong). A strong piece replaces the
weak one (no refund). A piece you already wear at that tier or better can't be bought ("Already wearing
better"); not enough coins -> "Not enough coins". The player's armor changes through player.set_armor, the
same function the `armor` command uses.
"""

from __future__ import annotations

import math

from mortui.systems import economy

TIER_RANK = {"none": 0, "weak": 1, "strong": 2}


def stations(state) -> dict[int, object]:
    """Armor station objects by id (built once per match)."""
    return {o.id: o for o in sorted(state.data.objects, key=lambda o: o.id) if o.type == "armor_station"}


def distance(obj, x: float, y: float) -> float:
    rx, ry, w, h = obj.rect
    return math.hypot(max(rx - x, 0.0, x - (rx + w)), max(ry - y, 0.0, y - (ry + h)))


def owns_better(p, piece: str, tier: str) -> bool:
    """Already wearing this piece at this tier or better."""
    return TIER_RANK.get(p.armor.get(piece, "none"), 0) >= TIER_RANK[tier]


def buy(world, p, station_id: int) -> bool:
    """E on a stand: pay and put the piece on. Refusals: already wearing better, not enough coins."""
    from mortui.systems import interact
    from mortui.systems import player as player_sys
    obj = world.armor_stations.get(station_id)
    if obj is None or p is None or p.dead:
        return False
    piece, tier = obj.props["piece"], obj.props["tier"]
    if owns_better(p, piece, tier):
        interact.refuse(world, "armor_better", piece=piece, tier=tier)
        return False
    cost = economy.armor_price(piece, tier)
    if not economy.spend(world, cost, f"armor #{station_id} {tier} {piece}"):
        interact.refuse(world, "no_coins", price=cost)
        return False
    old = p.armor[piece]
    player_sys.set_armor(world, p, piece, tier)
    world.emit("buy", f"{tier} {piece} for {cost} coins at #{station_id}"
                      + (f" (replaces {old}, no refund)" if old != "none" else ""),
               what="armor", station=station_id, piece=piece, tier=tier, price=cost, replaced=old)
    return True
