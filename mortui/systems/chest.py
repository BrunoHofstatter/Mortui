"""The lucky chest (doc 06, doc 12 B5, doc 13 §13.7). Pure module: no pygame.

7 chest spots (map objects `lucky_chest`), ONE active. At match start it is drawn (`setup` stream) among the
chests in CHEST_START_ROOMS. Plain functions; the E / F keys (systems/interact.py), the chest menu
(ui/menus/chest.py), commands and scenarios all call these:
    open_menu / close_menu   the centered, pausing menu (pause owner "chest"); never while rolling / waiting
    roll(world, p, option, chosen)   pay, draw, close the menu: the roll plays out in the world
    take / dispose / expire  the waiting weapon (taken, thrown away, or gone after CHEST_WEAPON_WAIT)
    move(world)              after LUCKY_CHEST_USES_BEFORE_MOVE uses, once the last weapon is done
    update(world)            once per game step: rolling -> waiting -> expired

Pool (doc 06 §1): every BUILT weapon but CHEST_NEVER (Pistol, Knife), never one you own (guns in your slots and
your melee weapon). A RANDOM roll (Normal, Eliminate) also never gives the last weapon rolled at any chest
(hidden), unless that would leave nothing. Pick / Exact ignore that rule; "last rolled" includes them.
Small-pool guards (plan §2.6): an option the pool can't serve is disabled before payment; a refused roll never
takes coins or a use.

Options and prices: Normal 1x, Eliminate 1.5x (remove CHEST_ELIMINATE_COUNT, roll the rest), Pick 2.5x (choose
CHEST_PICK_COUNT, one of them), Exact 4x (that one, instantly). x = CHEST_PRICE, fixed for the match.

Moving (doc 06 §5): always to a chest in another room. The FIRST move only goes to a room at most
CHEST_FIRST_MOVE_MAX_LOCKED_DOORS closed buyable doors away from the unlocked rooms (gates don't count);
later moves are fully random. The new room is announced and its icon shows on the maps even if unseen
(world.visibility.announce): other stations there stay hidden.
"""

from __future__ import annotations

import heapq
import math

import balance

OPTIONS = ("normal", "eliminate", "pick", "exact")
PHASES = ("idle", "rolling", "waiting")
_MULT = {"normal": "CHEST_MULT_NORMAL", "eliminate": "CHEST_MULT_ELIMINATE", "pick": "CHEST_MULT_PICK",
         "exact": "CHEST_MULT_EXACT"}


class ChestState:
    """The active chest and its roll. Every timer is a game time."""

    def __init__(self, active: int | None):
        self.active = active
        self.uses = 0                       # rolls at this chest (any option)
        self.moves = 0                      # moves so far (the first one is gentle)
        self.phase = "idle"
        self.option: str | None = None      # the roll in progress
        self.chosen: tuple[str, ...] = ()
        self.weapon: str | None = None      # rolled (drawn at payment; shown once the cycling ends)
        self.roll_start = 0.0
        self.ready_at = 0.0                 # cycling ends -> waiting
        self.expire_at = 0.0
        self.last_rolled: str | None = None
        self.menu_open = False
        self.moved_from: tuple[int, float] | None = None   # (old chest id, game time) for the chain look
        self.moved_to_at = -1.0             # game time the active chest last changed (chains fall off)
        self.rolls = 0                      # rolls this match
        self.history: list[str] = []        # "normal -> rifle (taken)" ...

    def debug_info(self, now: float) -> dict:
        info = {"active": f"#{self.active}", "phase": self.phase, "uses": f"{self.uses}/"
                f"{balance.LUCKY_CHEST_USES_BEFORE_MOVE}", "moves": self.moves,
                "last rolled": self.last_rolled or "-", "menu": "open" if self.menu_open else "closed"}
        if self.phase == "rolling":
            info["roll"] = f"{self.option} -> {self.weapon} (shows in {max(0.0, self.ready_at - now):.2f} s)"
        elif self.phase == "waiting":
            info["waiting"] = f"{self.weapon}, expires in {max(0.0, self.expire_at - now):.2f} s"
        return info


# ---- map -------------------------------------------------------------------------------------------
def chests(state) -> dict[int, object]:
    """Lucky chest objects by id (sorted)."""
    return {o.id: o for o in sorted(state.data.objects, key=lambda o: o.id) if o.type == "lucky_chest"}


def room_of(world, cid: int) -> str | None:
    obj = world.chests.get(cid)
    return world.map.data.object_room(obj) if obj is not None else None


def room_name(world, cid: int) -> str:
    r = room_of(world, cid)
    return world.map.data.room_name(r) if r else "-"


def distance(obj, x: float, y: float) -> float:
    rx, ry, w, h = obj.rect
    return math.hypot(max(rx - x, 0.0, x - (rx + w)), max(ry - y, 0.0, y - (ry + h)))


def create(world) -> ChestState:
    """The active chest at match start: one of the chests in CHEST_START_ROOMS (`setup` stream)."""
    data = world.map.data
    start = [cid for cid, obj in world.chests.items()
             if data.room_name(data.object_room(obj) or "") in balance.CHEST_START_ROOMS]
    if not start:
        start = sorted(world.chests)
    if not start:
        return ChestState(None)
    cid = world.rng.choice("setup", "chest", start, key=lambda i: i)
    world.emit("chest", f"lucky chest active: #{cid} ({room_name(world, cid)})", what="start", chest=cid)
    return ChestState(cid)


# ---- pool & prices (pytest) ----------------------------------------------------------------------
def pool_all() -> list[str]:
    """Every built chest weapon, in WEAPONS order (the menu grid)."""
    return [k for k in balance.WEAPONS if k not in balance.CHEST_NEVER]


def owned(p) -> set[str]:
    lo = p.weapons
    return {g.key for _i, g in lo.guns()} | {lo.melee.key}


def pool(p) -> list[str]:
    """The pool after the owned weapons are removed (Pick / Exact choose from it)."""
    have = owned(p)
    return [k for k in pool_all() if k not in have]


def exclusions(st: ChestState, p) -> dict[str, str]:
    """Why each built weapon is out of a random roll right now (inspector / panel)."""
    have = owned(p)
    out = {k: "never in the pool" for k in balance.WEAPONS if k in balance.CHEST_NEVER}
    for k in pool_all():
        if k in have:
            out[k] = "owned"
        elif k == st.last_rolled:
            out[k] = "last rolled (random rolls only)"
    return out


def price(option: str) -> int:
    return round(balance.CHEST_PRICE * getattr(balance, _MULT[option]))


def needs(option: str) -> int:
    """How many weapons the option's grid wants selected (0 = no grid)."""
    return {"normal": 0, "eliminate": balance.CHEST_ELIMINATE_COUNT, "pick": balance.CHEST_PICK_COUNT,
            "exact": 1}[option]


def option_problem(p, option: str) -> str | None:
    """Small-pool guard (plan §2.6): why the option can't be used with this pool (None = it can)."""
    n = len(pool(p))
    if option == "eliminate":
        k = balance.CHEST_ELIMINATE_COUNT
        return None if n > k else f"only {n} weapons in the pool: Eliminate needs more than {k}"
    if option == "pick":
        k = balance.CHEST_PICK_COUNT
        return None if n >= k else f"only {n} weapons in the pool: Pick needs {k}"
    return None if n >= 1 else "the pool is empty"


def choice_problem(p, option: str, chosen) -> str | None:
    """Is this selection legal for the option? (exactly needs(option) distinct pool weapons)"""
    if option not in OPTIONS:
        return f"unknown option {option!r} ({', '.join(OPTIONS)})"
    bad = option_problem(p, option)
    if bad:
        return bad
    chosen = list(chosen)
    want = needs(option)
    if len(chosen) != want or len(set(chosen)) != len(chosen):
        return f"{option} needs exactly {want} different weapon(s), got {len(chosen)}" if want else \
            "a Normal roll takes no weapons"
    have = owned(p)
    for k in chosen:
        if k not in pool_all():
            return f"{k} isn't in the pool"
        if k in have:
            return f"{k} is owned"
    return None


def candidates(st: ChestState, p, option: str, chosen) -> list[str]:
    """What the roll can give (sorted). Random rolls drop the last rolled weapon unless that empties them."""
    if option in ("pick", "exact"):
        return sorted(chosen)
    out = [k for k in pool(p) if k not in set(chosen)]
    no_repeat = [k for k in out if k != st.last_rolled]
    return sorted(no_repeat if no_repeat else out)


def odds(st: ChestState, p, option: str, chosen=()) -> dict[str, float]:
    """Chance of each weapon for this roll (pytest / panel). Uniform: no rarity."""
    got = candidates(st, p, option, chosen)
    return {k: 1.0 / len(got) for k in got} if got else {}


# ---- the menu ------------------------------------------------------------------------------------
def open_menu(world, p, source: str = "E") -> bool:
    """E on the idle active chest: the menu opens, the game pauses."""
    st = world.chest
    if st.menu_open or p is None or p.dead or st.active is None:
        return False
    if st.phase != "idle":
        return False
    st.menu_open = True
    world.clock.pause("chest")
    world.emit("chest", f"menu open at #{st.active} ({source})", what="menu_open", chest=st.active)
    return True


def close_menu(world, source: str = "close") -> bool:
    st = world.chest
    if not st.menu_open:
        return False
    st.menu_open = False
    world.clock.resume("chest")
    world.emit("chest", f"menu closed ({source})", what="menu_close", chest=st.active)
    return True


# ---- rolling -------------------------------------------------------------------------------------
def roll(world, p, option: str, chosen=(), source: str = "menu") -> tuple[bool, str]:
    """Pay and roll. Refused (no coins, a roll already running, a bad selection): nothing is taken.
    Returns (ok, what happened)."""
    from mortui.systems import economy, interact
    st = world.chest
    if st.active is None:
        return False, "no active chest on this map"
    if p is None or p.dead:
        return False, "no living player"
    if st.phase != "idle":
        return False, f"the chest is {st.phase}"
    chosen = tuple(chosen)
    bad = choice_problem(p, option, chosen)
    if bad:
        world.emit("chest", f"roll refused: {bad}", what="refused", option=option, why=bad)
        return False, bad
    cost = price(option)
    if world.wallet.coins + 1e-9 < cost:
        interact.refuse(world, "no_coins", price=cost)
        return False, f"not enough coins ({economy.shown(world.wallet.coins)} < {cost})"
    got = candidates(st, p, option, chosen)
    if not got:                                  # guarded above; never take coins for an empty draw
        return False, "nothing to roll"
    if not economy.spend(world, cost, f"lucky chest {option}"):
        interact.refuse(world, "no_coins", price=cost)
        return False, "not enough coins"
    weapon = got[0] if option == "exact" else world.rng.choice("chest", "roll", got, key=lambda k: k)
    now = world.time
    st.phase = "rolling"
    st.option, st.chosen, st.weapon = option, chosen, weapon
    st.roll_start = now
    st.ready_at = now if option == "exact" else now + balance.CHEST_ROLL_TIME
    st.expire_at = st.ready_at + balance.CHEST_WEAPON_WAIT
    st.last_rolled = weapon
    st.uses += 1
    st.rolls += 1
    world.emit("buy", f"lucky chest {option} for {cost} coins", what="chest", option=option, price=cost,
               chest=st.active)
    extra = f" from [{', '.join(chosen)}]" if chosen else ""
    world.emit("chest", f"roll #{st.rolls} {option}{extra} at #{st.active} -> {weapon} (use {st.uses}/"
                        f"{balance.LUCKY_CHEST_USES_BEFORE_MOVE}; candidates {', '.join(got)})",
               what="roll", option=option, weapon=weapon, chest=st.active, instant=option == "exact")
    close_menu(world, "rolled")
    if option == "exact":
        _ready(world)
    return True, f"{option} -> {weapon}"


def _ready(world) -> None:
    st = world.chest
    st.phase = "waiting"
    world.emit("chest", f"{st.weapon} waits on #{st.active} for {balance.CHEST_WEAPON_WAIT:g} s", what="ready",
               weapon=st.weapon, chest=st.active)


def update(world) -> None:
    """Once per game step: the cycling ends, a waiting weapon expires."""
    st = world.chest
    now = world.time + balance.TIME_EPSILON
    if st.phase == "rolling" and now >= st.ready_at:
        _ready(world)
    if st.phase == "waiting" and now >= st.expire_at:
        expire(world, "time")


def take(world, p) -> bool:
    """E while a weapon waits: gun -> a free slot, else replaces the gun in your hands (its upgrades are lost);
    full slots while holding melee -> "Hold a gun to replace it." Melee -> replaces your melee weapon.
    The new weapon comes full."""
    from mortui.systems import interact
    from mortui.weapons import base as weapons
    st = world.chest
    if st.phase != "waiting" or p is None or p.dead:
        return False
    key = st.weapon
    lo = p.weapons
    if balance.WEAPONS[key]["type"] == "melee":
        old = lo.melee.key
        weapons.set_melee(world, p, key)
        replaced = old
    else:
        free = [i for i, g in enumerate(lo.slots) if g is None]
        mine = [i for i, g in enumerate(lo.slots) if g is not None and g.key == key]
        if not free and not mine and lo.held == weapons.MELEE:
            interact.refuse(world, "hold_gun")
            return False
        slot = mine[0] if mine else (free[0] if free else lo.held)
        old_gun = lo.slots[slot]
        replaced = old_gun.key if old_gun is not None else None
        weapons.give_gun(world, p, key, slot)
    world.emit("chest", f"took {key} from #{st.active}" + (f" (replaces {replaced})" if replaced else ""),
               what="take", weapon=key, chest=st.active, replaced=replaced)
    _done(world, "taken")
    return True


def dispose(world, p, source: str = "F") -> bool:
    """F while a weapon waits (in interact range): thrown away, no refund; the chest is free again."""
    st = world.chest
    if st.phase != "waiting" or p is None or p.dead:
        return False
    world.emit("chest", f"disposed {st.weapon} at #{st.active} ({source})", what="dispose", weapon=st.weapon,
               chest=st.active)
    _done(world, "disposed")
    return True


def expire(world, source: str = "time") -> bool:
    """The waiting weapon is gone (no refund). `chest expire` calls this too."""
    st = world.chest
    if st.phase not in ("waiting", "rolling"):
        return False
    world.emit("chest", f"{st.weapon} expired on #{st.active} ({source})", what="expire", weapon=st.weapon,
               chest=st.active)
    _done(world, "expired")
    return True


def _done(world, how: str) -> None:
    st = world.chest
    st.history.append(f"{st.option} -> {st.weapon} ({how})")
    st.phase = "idle"
    st.option, st.chosen, st.weapon = None, (), None
    if st.uses >= balance.LUCKY_CHEST_USES_BEFORE_MOVE:
        move(world)


# ---- moving --------------------------------------------------------------------------------------
def door_distance(world) -> dict[str, int]:
    """Closed buyable doors between the unlocked rooms and every room (gates don't count: a closed gate is no
    way through). Unlocked rooms are 0."""
    state = world.map
    data = state.data
    dist = {r: 0 for r in world.unlocked}
    edges: dict[str, list[tuple[str, int]]] = {}
    for did in sorted(state.doors):
        obj = state.doors[did]
        rooms = [r for r in data.door_rooms(obj) if r]
        if len(rooms) != 2:
            continue
        if state.door_open[did]:
            cost = 0
        elif obj.type == "door":
            cost = 1
        else:
            continue
        a, b = rooms
        edges.setdefault(a, []).append((b, cost))
        edges.setdefault(b, []).append((a, cost))
    heap = [(0, r) for r in sorted(dist)]
    while heap:
        d, r = heapq.heappop(heap)
        if d > dist.get(r, 1 << 30):
            continue
        for nb, cost in edges.get(r, ()):
            nd = d + cost
            if nd < dist.get(nb, 1 << 30):
                dist[nb] = nd
                heapq.heappush(heap, (nd, nb))
    return dist


def move_candidates(world) -> tuple[list[int], str]:
    """Chest ids the next move may go to, and the rule used."""
    st = world.chest
    here = room_of(world, st.active) if st.active is not None else None
    others = [cid for cid in sorted(world.chests) if room_of(world, cid) != here]
    if st.moves > 0:
        return others, "later move: any other room"
    dist = door_distance(world)
    k = balance.CHEST_FIRST_MOVE_MAX_LOCKED_DOORS
    near = [cid for cid in others if dist.get(room_of(world, cid), 1 << 30) <= k]
    if not near:
        return others, f"first move: no room within {k} locked door(s), any other room"
    return near, f"first move: at most {k} locked door(s) away"


def move(world, to: int | None = None, source: str = "uses") -> int | None:
    """The active chest moves (uses reset). `to` = a chest id (test tool), else drawn by the move rule."""
    st = world.chest
    if st.active is None:
        return None
    old = st.active
    if to is None:
        cands, rule = move_candidates(world)
        if not cands:
            world.emit("chest", "the chest can't move: no other chest room", what="move_none")
            return None
        to = world.rng.choice("chest", "move", cands, key=lambda i: i)
        counted = True
    else:
        rule = source
        counted = False
    st.active = to
    st.uses = 0
    if counted:
        st.moves += 1
    st.moved_from = (old, world.time)
    st.moved_to_at = world.time
    name = room_name(world, to)
    world.emit("chest", f"lucky chest moved #{old} ({room_name(world, old)}) -> #{to} ({name}) [{rule}]",
               what="move", chest=to, old=old, room=name)
    vis = world.visibility
    vis.clear_announced(world, old)
    vis.announce(world, to)
    world.emit("announce", texts_moved(name), key="chest_moved", args={"room": name})
    return to


def texts_moved(room: str) -> str:
    from mortui.data import texts
    return texts.fill(texts.ANNOUNCEMENTS["chest_moved"], {"room": room})


# ---- describe ------------------------------------------------------------------------------------
def describe(world, p) -> list[str]:
    st = world.chest
    lines = [f"Lucky chest #{st.active} in the {room_name(world, st.active)}: {st.phase}, uses {st.uses}/"
             f"{balance.LUCKY_CHEST_USES_BEFORE_MOVE}, moves {st.moves}, last rolled {st.last_rolled or '-'}."]
    if st.phase == "rolling":
        lines.append(f"  rolling {st.option} -> {st.weapon}, shows in {max(0.0, st.ready_at - world.time):.2f} s")
    elif st.phase == "waiting":
        lines.append(f"  {st.weapon} waits, expires in {max(0.0, st.expire_at - world.time):.2f} s")
    if p is not None:
        lines.append(f"  pool: {', '.join(pool(p)) or '-'}")
        ex = exclusions(st, p)
        lines.append("  out: " + ", ".join(f"{k} ({why})" for k, why in ex.items()))
        lines.append("  prices: " + ", ".join(f"{o} {price(o)}" + (" (disabled)" if option_problem(p, o) else "")
                                              for o in OPTIONS))
    cands, rule = move_candidates(world)
    lines.append(f"  next move ({rule}): " + ", ".join(f"#{c} {room_name(world, c)}" for c in cands))
    return lines


# ---- commands (doc 13 §13.7) ---------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, INT, REST, STR, Arg, CommandError

    def player_of(ctx):
        world = ctx.require_world()
        p = world.player
        if p is None:
            raise CommandError("No player in this match.")
        if world.chest.active is None:
            raise CommandError("This map has no lucky chest.")
        return world, p

    def find_chest(world, text: str) -> int:
        from mortui.systems import player as player_sys
        t = text.strip().strip('"')
        if t.startswith("#") or t.isdigit():
            cid = int(t.lstrip("#"))
            if cid not in world.chests:
                raise CommandError(f"#{cid} isn't a lucky chest ({', '.join(f'#{c}' for c in world.chests)}).")
            return cid
        data = world.map.data
        names = sorted({data.room_name(room_of(world, c)) for c in world.chests})
        name = player_sys._match_room(names, t)
        return next(c for c in sorted(world.chests) if room_name(world, c) == name)

    def weapon_key(text: str) -> str:
        k = text.strip().lower()
        if k not in balance.WEAPONS:
            raise CommandError(f"Unknown weapon {text!r} (built: {', '.join(balance.WEAPONS)}).")
        return k

    def show(ctx):
        world, p = player_of(ctx)
        return describe(world, p)

    def active(ctx, where):
        world, _p = player_of(ctx)
        if world.chest.phase != "idle":
            raise CommandError(f"The chest is {world.chest.phase}: 'chest expire' first.")
        cid = find_chest(world, where)
        if cid == world.chest.active:
            return f"#{cid} ({room_name(world, cid)}) is already the active chest."
        move(world, to=cid, source="chest active (dev, not a counted move)")
        return f"Active chest: #{cid} in the {room_name(world, cid)} (uses 0; moves still {world.chest.moves})."

    def uses(ctx, n):
        world, _p = player_of(ctx)
        world.chest.uses = n
        world.emit("chest", f"uses set to {n} (dev)", what="dev")
        return f"Chest uses {n}/{balance.LUCKY_CHEST_USES_BEFORE_MOVE}."

    def moves(ctx, n):
        world, _p = player_of(ctx)
        world.chest.moves = n
        return f"Chest moves {n} (0 = the next move is the gentle first one)."

    def nxt(ctx, weapon):
        world, p = player_of(ctx)
        k = weapon_key(weapon)
        if k not in pool_all():
            raise CommandError(f"{texts_name(k)} isn't in the pool.")
        if k in owned(p):
            raise CommandError(f"You own the {texts_name(k)}: it can't come out.")
        if k == world.chest.last_rolled:
            raise CommandError(f"{texts_name(k)} was the last roll: a random roll can't give it "
                               "('chest last none' first).")
        world.rng.force("chest", "roll", k)
        return f"The next random roll gives the {texts_name(k)} (if it is a candidate)."

    def last(ctx, weapon):
        world, _p = player_of(ctx)
        k = None if weapon.strip().lower() in ("none", "-") else weapon_key(weapon)
        world.chest.last_rolled = k
        return f"Last rolled: {k or '-'}."

    def exp(ctx):
        world, _p = player_of(ctx)
        if not expire(world, "chest expire (dev)"):
            raise CommandError("No weapon is rolling or waiting.")
        return f"Expired. {describe(world, world.player)[0]}"

    def open_(ctx):
        world, p = player_of(ctx)
        if not open_menu(world, p, source="command"):
            raise CommandError(f"The menu can't open now (chest {world.chest.phase}, menu "
                               f"{'open' if world.chest.menu_open else 'closed'}).")
        return "Chest menu open (the game is paused): click / number keys, Esc or E closes."

    def close_(ctx):
        world, _p = player_of(ctx)
        return "Chest menu closed." if close_menu(world, "command") else "The chest menu wasn't open."

    def roll_(ctx, option, weapons=""):
        world, p = player_of(ctx)
        chosen = [weapon_key(w) for w in weapons.replace(",", " ").split()] if weapons.strip() else []
        ok, what = roll(world, p, option, chosen, source="command")
        if not ok:
            raise CommandError(f"Roll refused: {what} (no coins or use taken).")
        return f"Rolled {what} for {price(option)} coins. {describe(world, p)[0]}"

    def take_(ctx):
        world, p = player_of(ctx)
        if not take(world, p):
            raise CommandError("Nothing taken (no weapon waiting, or 'Hold a gun to replace it').")
        return f"Taken. {describe(world, p)[0]}"

    def dispose_(ctx):
        world, p = player_of(ctx)
        if not dispose(world, p, "command"):
            raise CommandError("No weapon is waiting.")
        return f"Disposed. {describe(world, p)[0]}"

    def move_(ctx, where=None):
        world, _p = player_of(ctx)
        if world.chest.phase != "idle":
            raise CommandError(f"The chest is {world.chest.phase}: 'chest expire' first.")
        cid = move(world, None if where is None else find_chest(world, where), source="chest move (dev)")
        if cid is None:
            raise CommandError("The chest can't move.")
        return f"Moved to #{cid} in the {room_name(world, cid)} (moves {world.chest.moves})."

    def rooms(ctx):
        world, _p = player_of(ctx)
        cands, rule = move_candidates(world)
        dist = door_distance(world)
        lines = [f"Next move ({rule}):"]
        for cid in sorted(world.chests):
            r = room_of(world, cid)
            mark = "active" if cid == world.chest.active else ("can go" if cid in cands else "-")
            d = dist.get(r)
            lines.append(f"  #{cid} {room_name(world, cid)}: {mark} · locked doors away "
                         f"{'-' if d is None else d}")
        return lines

    def ok_n(v):
        return None if v >= 0 else "must be 0 or more"

    reg.add("chest", show, help="the lucky chest: active, phase, uses, pool and why weapons are out, next rooms")
    reg.add("chest active", active, args=[Arg("where", REST, help="room name or #id")],
            help="move the active chest (test tool; not a counted move)", example="chest active garden")
    reg.add("chest uses", uses, args=[Arg("n", INT, check=ok_n)], help="set the active chest's use count",
            example="chest uses 2")
    reg.add("chest moves", moves, args=[Arg("n", INT, check=ok_n)],
            help="set how many moves happened (0 = the next is the gentle first move)", example="chest moves 1")
    reg.add("chest next", nxt, args=[Arg("weapon", STR)], help="force the next random roll (legal results only)",
            example="chest next shotgun")
    reg.add("chest last", last, args=[Arg("weapon", STR, help="weapon key or none")],
            help="set the hidden 'last rolled' weapon", example="chest last rifle")
    reg.add("chest expire", exp, help="the rolling / waiting weapon expires now")
    reg.add("chest open", open_, help="test tool: open the chest menu from anywhere (pauses)")
    reg.add("chest close", close_, help="close the chest menu")
    reg.add("chest roll", roll_, args=[Arg("option", CHOICE, choices=list(OPTIONS)),
                                       Arg("weapons", REST, optional=True, default="",
                                           help="the selection, e.g. shotgun,sniper,rifle")],
            help="pay and roll (the menu's Roll button)", example="chest roll pick shotgun,sniper,rifle")
    reg.add("chest take", take_, help="test tool: take the waiting weapon from anywhere (E at the chest)")
    reg.add("chest dispose", dispose_, help="test tool: dispose the waiting weapon from anywhere (F at the chest)")
    reg.add("chest move", move_, args=[Arg("where", REST, optional=True, default=None, help="room or #id")],
            help="move now: by the move rule (counted), or to a room", example="chest move")
    reg.add("chest rooms", rooms, help="every chest: active, where the next move may go, locked doors away")


def texts_name(key: str) -> str:
    from mortui.data import texts
    return texts.WEAPON_NAMES.get(key, key)
