"""The clue note and the power rumor (doc 07 §2-§4, doc 02 §6, doc 12 B5 / C1). Pure module: no pygame.

Placement (doc 02 §6), drawn from the `setup` stream after the switch (so older seeds keep their chest and switch):
1. `clue branch`: with CLUE_START_ROOM_CHANCE the note lies in the start room (CLUE_START_ROOM, one of its spots);
   otherwise one spot is rolled in each of CLUE_BRANCH_ROOMS, and the first of the two rooms to be OPENED keeps its
   note: the other one disappears at once (doors.unlock calls `on_unlock`).
2. `clue text`: one clue from the switch room's pool (data/clues.py, 31 per room, sorted by id).
A forced result (`clue <id>`, `clue spot <#id>`) replaces the draw; only legal ones (doc 13 §8.2).

Reveal (doc 07 §3): a note is invisible until the player is within CLUE_REVEAL_DISTANCE tiles (center to center)
AND has line of sight (walls / closed doors and tall `O` obstacles block, low `+` don't: the bullets' rule). It fades
in and out over CLUE_FADE_TIME (game time); no map icon, ever. E (INTERACT_RADIUS, while it is revealed) picks it
up: it leaves the floor, the panel opens; C toggles the panel for the rest of the match. Reading never pauses.

The rumor (doc 07 §2): when round POWER_HINT_AFTER_ROUND ends, in the first POWER_HINT_MATCHES matches of a save
(`power_hint_matches`, counted when it shows), the candidate-rooms rumor appears in the message font and stays
until dismissed (E / click: `dismiss_rumor`). Test mode uses an in-memory save, so its matches never count.

`clue browse` (test mode): the panel shows any of the 93 clues (← / → flip) without changing the match's clue.

`clue showcase <room>` (test tool, slice 25 presentation): a note on EVERY clue spot of that room, each with its own
text (drawn from all 93 clues, no repeats, the `setup` stream). Picking one up shows its text in the panel and
leaves the others on the floor (branch "showcase": no branch rule). A real match never has more than one note.
"""

from __future__ import annotations

import math

import balance
from mortui.data import clues as clue_data
from mortui.world import physics

NOTE_STATES = ("hidden", "shown", "gone", "taken")
SHOWCASE = "showcase"                    # the branch name of `clue showcase` (test tool)


class Note:
    """One note lying on a clue spot."""

    def __init__(self, obj):
        self.obj = obj
        self.id = obj.id
        self.alive = True
        self.alpha = 0.0           # 0 invisible .. 1 fully faded in (the renderer reads it)
        self.sees = False          # in range with line of sight this step
        self.dist = math.inf
        self.why = ""              # why it left the floor (picked up / the other room opened / dev)
        self.state_time = 0.0
        self.clue_id: str | None = None   # its own text (`clue showcase` only); None = the match's clue

    @property
    def x(self) -> float:
        return self.obj.center[0]

    @property
    def y(self) -> float:
        return self.obj.center[1]

    @property
    def state(self) -> str:
        if not self.alive:
            return "taken" if self.why == "taken" else "gone"
        return "shown" if self.alpha > 0 else "hidden"

    def debug_info(self) -> dict:
        return {"note": f"#{self.id}", "state": self.state, "alpha": round(self.alpha, 2), "sees": self.sees,
                "distance": "-" if self.dist == math.inf else round(self.dist, 2), "why": self.why or "-"}


class ClueState:
    def __init__(self):
        self.spots: dict[int, object] = {}        # every clue spot by id
        self.branch: str | None = None            # "start" | "second" | "showcase" | None (no clue this match)
        self.notes: dict[int, Note] = {}          # the 1 or 2 notes of this match, by spot id
        self.kept_room: str | None = None         # second branch: the room that kept its note (opened first)
        self.clue_id: str | None = None
        self.taken = False
        self.taken_at: float | None = None
        self.panel_open = False
        self.browse: int | None = None            # `clue browse`: index into clues.CLUES
        self.rumor: str | None = None             # None | "showing" | "dismissed"

    def debug_info(self) -> dict:
        notes = ", ".join(f"#{n.id} {n.state}" for n in self.notes.values()) or "-"
        return {"clue": self.clue_id or "-", "branch": self.branch or "-", "notes": notes,
                "taken": self.taken, "panel": "open" if self.panel_open else "closed",
                "rumor": self.rumor or "-"}


# ---- data -----------------------------------------------------------------------------------------
def pool(room_name: str) -> list[dict]:
    """The clues pointing to that switch room, sorted by id (L1, L2 ... L31)."""
    return sorted((c for c in clue_data.CLUES if c["room"] == room_name), key=lambda c: (c["id"][0], int(c["id"][1:])))


def clue(cid: str | None) -> dict | None:
    return clue_data.BY_ID.get(cid) if cid else None


def spots_in(world, room_name: str) -> list[int]:
    data = world.map.data
    cs = world.clue
    return [sid for sid, o in cs.spots.items() if data.room_name(data.object_room(o)) == room_name]


def spot_room(world, sid: int) -> str:
    data = world.map.data
    obj = world.clue.spots.get(sid)
    return data.room_name(data.object_room(obj)) if obj is not None else "-"


def _room_letter(world, room_name: str) -> str | None:
    data = world.map.data
    for letter, room in data.rooms.items():
        if room.name == room_name:
            return letter
    return None


# ---- the match's clue -----------------------------------------------------------------------------
def create(world) -> ClueState:
    """At match start (after the power switch): branch, spot(s), clue text from the `setup` stream."""
    cs = ClueState()
    world.clue = cs
    data = world.map.data
    cs.spots = {o.id: o for o in sorted(data.objects, key=lambda o: o.id) if o.type == "clue"}
    from mortui.systems import power
    room = power.switch_room_name(world)
    if not cs.spots or not pool(room):
        world.emit("clue", f"no clue this match (spots {len(cs.spots)}, switch room {room})", what="none")
        return cs
    rng = world.rng
    start = spots_in(world, balance.CLUE_START_ROOM)
    branch = [spots_in(world, r) for r in balance.CLUE_BRANCH_ROOMS]
    if start and (rng.random("setup", "clue branch") < balance.CLUE_START_ROOM_CHANCE or not all(branch)):
        cs.branch = "start"
        picks = [rng.choice("setup", "clue spot", start, key=lambda i: i)]
    else:
        cs.branch = "second"
        picks = [rng.choice("setup", "clue spot", ids, key=lambda i: i) for ids in branch]
    cs.notes = {sid: Note(cs.spots[sid]) for sid in picks}
    cs.clue_id = rng.choice("setup", "clue text", [c["id"] for c in pool(room)], key=_id_order)
    world.emit("clue", f"clue {cs.clue_id} ({room}): {cs.branch} branch, note(s) "
                       + ", ".join(f"#{s} {spot_room(world, s)}" for s in picks),
               what="placed", clue=cs.clue_id, branch=cs.branch, spots=picks)
    for name in balance.CLUE_BRANCH_ROOMS:              # a scenario that starts with a branch room open
        letter = _room_letter(world, name)
        if letter in world.unlocked:
            on_unlock(world, letter, "match start")
    return cs


def _id_order(cid: str):
    return cid[0], int(cid[1:])


def on_unlock(world, letter: str, source: str = "door") -> None:
    """A room was opened (doors.unlock). On the second branch, the first branch room opened keeps its note and
    the note in the other one disappears immediately (doc 02 §6)."""
    cs = getattr(world, "clue", None)
    if cs is None or cs.branch != "second" or cs.kept_room is not None:
        return
    name = world.map.data.room_name(letter)
    if name not in balance.CLUE_BRANCH_ROOMS:
        return
    cs.kept_room = name
    for n in cs.notes.values():
        if n.alive and spot_room(world, n.id) != name:
            _remove(world, n, "other_room")
            world.emit("clue", f"the {name} opened first: the note in the {spot_room(world, n.id)} (#{n.id}) is gone "
                               f"({source})", what="branch", kept=name, gone=n.id)


def _remove(world, n: Note, why: str) -> None:
    n.alive = False
    n.why = why
    n.alpha = 0.0
    n.sees = False
    n.state_time = world.time


def sees(world, n: Note, x: float, y: float) -> tuple[float, bool]:
    """(distance center to center, revealed?) for a player at (x, y): in range and line of sight (# and O
    block, + doesn't: blocks_shots)."""
    dx, dy = n.x - x, n.y - y
    d = math.hypot(dx, dy)
    if d > balance.CLUE_REVEAL_DISTANCE:
        return d, False
    if d < 1e-9:
        return d, True
    return d, physics.ray_tiles(world.map.blocks_shots, x, y, dx / d, dy / d, d) >= d - 1e-9


def update(world, dt: float) -> None:
    """Every game step: each note on the floor checks range + line of sight and fades toward shown / hidden."""
    cs = world.clue
    p = world.player
    if not cs.notes:
        return
    step = dt / balance.CLUE_FADE_TIME if balance.CLUE_FADE_TIME > 0 else 1.0
    for n in cs.notes.values():
        if not n.alive:
            continue
        before = n.sees
        if p is None or p.dead:
            n.dist, n.sees = math.inf, False
        else:
            n.dist, n.sees = sees(world, n, p.x, p.y)
        if n.sees != before:
            n.state_time = world.time
            world.emit("clue", f"note #{n.id} {'revealed' if n.sees else 'out of sight'} at {n.dist:.2f} tiles",
                       what="reveal" if n.sees else "hide", note=n.id, distance=round(n.dist, 2))
        n.alpha = min(1.0, n.alpha + step) if n.sees else max(0.0, n.alpha - step)


def pickable(world, p) -> list[tuple[float, int]]:
    """(distance to the note's spot, id) of notes E can pick up now: revealed and within INTERACT_RADIUS."""
    out = []
    if p is None or p.dead:
        return out
    for n in world.clue.notes.values():
        if not n.alive or not n.sees:
            continue
        rx, ry, w, h = n.obj.rect
        d = math.hypot(max(rx - p.x, 0.0, p.x - (rx + w)), max(ry - p.y, 0.0, p.y - (ry + h)))
        if d <= balance.INTERACT_RADIUS:
            out.append((d, n.id))
    return sorted(out)


def pick_up(world, note_id: int | None = None, source: str = "E") -> bool:
    """E at a revealed note (or `clue give`): it leaves the floor, the other note too, the panel opens."""
    cs = world.clue
    if cs.branch == SHOWCASE:
        return _pick_showcase(world, note_id, source)
    if cs.taken or cs.clue_id is None:
        return False
    alive = [n for n in cs.notes.values() if n.alive]
    if note_id is not None:
        alive.sort(key=lambda n: n.id != note_id)
    for n in alive:
        _remove(world, n, "taken" if n is alive[0] else "other_note")
    cs.taken = True
    cs.taken_at = world.time
    cs.panel_open = True
    c = clue(cs.clue_id)
    where = f" at #{alive[0].id} ({spot_room(world, alive[0].id)})" if alive else ""
    world.emit("clue", f"clue {cs.clue_id} picked up{where} ({source}): {c['text'] if c else ''}",
               what="pickup", clue=cs.clue_id, source=source)
    return True


def _pick_showcase(world, note_id: int | None, source: str) -> bool:
    """Showcase: only that note leaves the floor; its own text becomes the panel's clue."""
    cs = world.clue
    alive = sorted((n for n in cs.notes.values() if n.alive), key=lambda n: (n.id != note_id, n.id))
    if not alive:
        return False
    n = alive[0]
    _remove(world, n, "taken")
    cs.clue_id = n.clue_id
    cs.taken = True
    cs.taken_at = world.time
    cs.panel_open = True
    c = clue(cs.clue_id)
    world.emit("clue", f"showcase note #{n.id} ({spot_room(world, n.id)}) picked up ({source}): {cs.clue_id} "
                       f"{c['text'] if c else ''}", what="pickup", clue=cs.clue_id, source=source)
    return True


def showcase(world, room_name: str, source: str = "dev") -> list[int]:
    """`clue showcase <room>`: a note on every clue spot of the room, each with its own text (no repeats, the
    `setup` stream, candidates sorted by id). Replaces the match's notes. Returns the spot ids."""
    cs = world.clue
    ids = sorted(spots_in(world, room_name))
    if not ids:
        raise ValueError(f"no clue spots in the {room_name} (spots are in the {balance.CLUE_START_ROOM} and "
                         f"{' / '.join(balance.CLUE_BRANCH_ROOMS)})")
    left = sorted((c["id"] for c in clue_data.CLUES), key=_id_order)
    notes = {}
    for sid in ids:
        cid = world.rng.choice("setup", "clue showcase", left, key=_id_order)
        left.remove(cid)
        n = Note(cs.spots[sid])
        n.clue_id = cid
        notes[sid] = n
        if not left:
            left = sorted((c["id"] for c in clue_data.CLUES), key=_id_order)
    cs.notes = notes
    cs.branch = SHOWCASE
    cs.kept_room = None
    cs.taken = False
    cs.taken_at = None
    cs.panel_open = False
    world.emit("clue", f"clue showcase in the {room_name} ({source}): " + ", ".join(
        f"#{sid} {n.clue_id}" for sid, n in notes.items()), what="showcase", spots=ids)
    return ids


def toggle_panel(world, state: bool | None = None, source: str = "C") -> bool:
    """C: the panel open / closed (only once the note is picked up, or while browsing). Returns the new state."""
    cs = world.clue
    if not cs.taken and cs.browse is None:
        return False
    cs.panel_open = (not cs.panel_open) if state is None else state
    world.emit("clue", f"clue panel {'open' if cs.panel_open else 'closed'} ({source})", what="panel",
               open=cs.panel_open)
    return cs.panel_open


def shown_clue(world) -> dict | None:
    """What the panel shows: the browsed clue, else the picked-up one (None: no panel)."""
    cs = world.clue
    if cs.browse is not None:
        return clue_data.CLUES[cs.browse % len(clue_data.CLUES)]
    if cs.taken:
        return clue(cs.clue_id)
    return None


def panel_visible(world) -> bool:
    cs = world.clue
    return shown_clue(world) is not None and (cs.panel_open or cs.browse is not None)


def set_clue(world, cid: str, source: str = "dev") -> None:
    """`clue <id>`: the match's clue text. Only one from the switch room's pool (doc 13 §8.2)."""
    from mortui.systems import power
    cs = world.clue
    c = clue(cid)
    room = power.switch_room_name(world)
    if c is None:
        raise ValueError(f"no clue {cid!r} (L1-L31, M1-M31, T1-T31)")
    if c["room"] != room:
        raise ValueError(f"{cid} points to the {c['room']}, but the switch is in the {room} "
                         f"('power room' first, or one of {pool(room)[0]['id'][0]}1-{pool(room)[0]['id'][0]}31)")
    cs.clue_id = cid
    world.emit("clue", f"clue forced: {cid} ({source})", what="forced", clue=cid)


def set_spot(world, sid: int, source: str = "dev") -> None:
    """`clue spot <#id>`: the note lies there (the start room: the start branch; a branch room: the second
    branch, its pair keeps its spot or takes that room's first one). The note is back on the floor."""
    cs = world.clue
    if sid not in cs.spots:
        raise ValueError(f"#{sid} isn't a clue spot ({len(cs.spots)} spots)")
    room = spot_room(world, sid)
    if room == balance.CLUE_START_ROOM:
        picks = [sid]
        cs.branch = "start"
    elif room in balance.CLUE_BRANCH_ROOMS:
        other = [r for r in balance.CLUE_BRANCH_ROOMS if r != room][0]
        keep = [n.id for n in cs.notes.values() if spot_room(world, n.id) == other]
        pair = keep[0] if keep else (spots_in(world, other) or [None])[0]
        picks = sorted(s for s in (sid, pair) if s is not None)
        cs.branch = "second"
    else:
        raise ValueError(f"#{sid} is in the {room}: clue spots are only in the {balance.CLUE_START_ROOM} and "
                         f"{' / '.join(balance.CLUE_BRANCH_ROOMS)}")
    cs.notes = {s: Note(cs.spots[s]) for s in picks}
    cs.kept_room = None
    cs.taken = False
    cs.taken_at = None
    cs.panel_open = False
    world.emit("clue", f"clue spot forced: #{sid} ({room}), {cs.branch} branch ({source})", what="forced_spot",
               spots=picks)
    if cs.branch == "second":
        for name in balance.CLUE_BRANCH_ROOMS:
            letter = _room_letter(world, name)
            if letter in world.unlocked:
                on_unlock(world, letter, source)


def on_switch_moved(world) -> None:
    """`power room`: the clue follows the switch: the same number from the new room's pool (no new draw)."""
    from mortui.systems import power
    cs = world.clue
    if cs.clue_id is None:
        return
    room = power.switch_room_name(world)
    mine = pool(room)
    if not mine:
        return
    num = int(cs.clue_id[1:])
    new = next((c["id"] for c in mine if int(c["id"][1:]) == num), mine[0]["id"])
    if new != cs.clue_id:
        old, cs.clue_id = cs.clue_id, new
        world.emit("clue", f"the switch moved to the {room}: clue {old} -> {new}", what="forced", clue=new)


# ---- the rumor (doc 07 §2) --------------------------------------------------------------------------
def rumor_due(round_ended: int, shown_matches: int) -> bool:
    return round_ended == balance.POWER_HINT_AFTER_ROUND and shown_matches < balance.POWER_HINT_MATCHES


def round_ended(world, round_no: int, save) -> bool:
    """The end of a round: the rumor shows (and this match counts in the save) in the first matches."""
    cs = world.clue
    if cs.rumor is not None:
        return False
    shown = int(save.get("power_hint_matches") or 0)
    if not rumor_due(round_no, shown):
        return False
    save.set("power_hint_matches", shown + 1)
    show_rumor(world, f"round {round_no} ended, match {shown + 1}/{balance.POWER_HINT_MATCHES}")
    return True


def show_rumor(world, source: str = "dev") -> None:
    world.clue.rumor = "showing"
    world.emit("announce", f"rumor ({source})", msg_kind="rumor", key="rumor_r1", tag="rumor_r1",
               duration=math.inf)


def dismiss_rumor(world, source: str = "E") -> bool:
    cs = world.clue
    if cs.rumor != "showing":
        return False
    cs.rumor = "dismissed"
    world.emit("clue", f"rumor dismissed ({source})", what="rumor_dismissed", tag="rumor_r1")
    return True


def describe(world) -> list[str]:
    cs = world.clue
    c = clue(cs.clue_id)
    lines = [f"Clue {cs.clue_id or '-'} ({c['room'] if c else '-'}, {c['style'] if c else '-'}) · {cs.branch or '-'} "
             f"branch · taken {cs.taken} · panel {'open' if cs.panel_open else 'closed'} · rumor {cs.rumor or '-'}"]
    for n in cs.notes.values():
        lines.append(f"  note #{n.id} {spot_room(world, n.id)}: {n.state}, alpha {n.alpha:.2f}, "
                     f"{'-' if n.dist == math.inf else f'{n.dist:.2f}'} tiles, sees {n.sees}"
                     + (f" ({n.why})" if n.why else "") + (f", text {n.clue_id}" if n.clue_id else ""))
    if c:
        lines.append(f"  text: {c['text']}")
        if c["solution"]:
            lines.append(f"  solution (dev only): {c['solution']}")
    return lines


# ---- commands (doc 13 §13.8) --------------------------------------------------------------------------
def register_commands(reg) -> None:
    from mortui.core.commands import CHOICE, ONOFF, STR, Arg, CommandError

    def clue_show(ctx, cid=None):
        world = ctx.require_world()
        if cid is None:
            return describe(world)
        try:
            set_clue(world, cid.upper())
        except ValueError as e:
            raise CommandError(str(e)) from None
        return f"Clue {cid.upper()}: {clue(cid.upper())['text']}"

    def clue_spot(ctx, spot=None):
        world = ctx.require_world()
        cs = world.clue
        if spot is None:
            data = world.map.data
            by_room: dict[str, list[str]] = {}
            for sid, o in cs.spots.items():
                by_room.setdefault(data.room_name(data.object_room(o)), []).append(f"#{sid}")
            return [f"Clue spots ({len(cs.spots)}):"] + [f"  {r}: {' '.join(ids)}" for r, ids in sorted(by_room.items())]
        try:
            set_spot(world, int(str(spot).lstrip("#")))
        except ValueError as e:
            raise CommandError(str(e)) from None
        return f"Note on #{str(spot).lstrip('#')} ({cs.branch} branch: " + ", ".join(
            f"#{n.id} {spot_room(world, n.id)}" for n in cs.notes.values()) + ")."

    def clue_give(ctx):
        world = ctx.require_world()
        if not pick_up(world, source="clue give"):
            raise CommandError("Already picked up (or no clue this match).")
        return f"Picked up {world.clue.clue_id}: the panel is open (C toggles it)."

    def clue_panel(ctx, state=None):
        world = ctx.require_world()
        if not world.clue.taken and world.clue.browse is None:
            raise CommandError("No note picked up yet ('clue give').")
        got = toggle_panel(world, None if state is None else state == "on", "command")
        return f"Clue panel {'open' if got else 'closed'}."

    def clue_browse(ctx, where=None):
        world = ctx.require_world()
        cs = world.clue
        n = len(clue_data.CLUES)
        if where == "off":
            cs.browse = None
            return "Browse off: the panel shows the match's clue again."
        if where in (None, "on"):
            cs.browse = 0 if cs.browse is None else cs.browse
        elif where == "next":
            cs.browse = ((cs.browse or 0) + 1) % n if cs.browse is not None else 0
        elif where == "prev":
            cs.browse = ((cs.browse or 0) - 1) % n if cs.browse is not None else n - 1
        else:
            want = where.upper()
            if want in clue_data.BY_ID:
                cs.browse = [c["id"] for c in clue_data.CLUES].index(want)
            else:
                try:
                    cs.browse = (int(where) - 1) % n
                except ValueError:
                    raise CommandError(f"'{where}': a clue id (L7), a number 1-{n}, next, prev, on or off.") from None
        c = clue_data.CLUES[cs.browse]
        return f"Browsing {cs.browse + 1}/{n}: {c['id']} ({c['style']}) – <- / -> flip, 'clue browse off' ends it."

    def hint_reset(ctx):
        world = getattr(ctx.scene, "world", None)
        ctx.save.set("power_hint_matches", 0)
        if world is not None and world.clue.rumor == "dismissed":
            world.clue.rumor = None
        return ("Power-hint counter reset (" + ("in memory: test mode never touches save.json" if ctx.save.in_memory
                                                else "save.json") + "): the rumor shows again after round "
                f"{balance.POWER_HINT_AFTER_ROUND} in the next {balance.POWER_HINT_MATCHES} matches.")

    def rumor(ctx, state=None):
        world = ctx.require_world()
        if state == "off":
            if not dismiss_rumor(world, "command"):
                raise CommandError("No rumor is showing.")
            return "Rumor dismissed."
        show_rumor(world, "command")
        return "Rumor queued (it waits for E or a click)."

    reg.add("clue", clue_show, args=[Arg("cid", STR, optional=True, help="force the clue text: L1-L31, M1-M31, T1-T31")],
            help="the clue: id, branch, notes, text, solution; with an id: force the text (switch room's pool only)",
            example="clue L9")
    reg.add("clue spot", clue_spot, args=[Arg("spot", STR, optional=True, help="#id of a clue spot")],
            help="list the clue spots, or put the note on one (a branch room: the second branch)",
            example="clue spot #95")
    def spot_rooms():
        return (balance.CLUE_START_ROOM,) + tuple(balance.CLUE_BRANCH_ROOMS)

    def rooms_with_spots(ctx):
        return [r.split()[0].lower() for r in spot_rooms()]          # music, dining, trophy

    def clue_showcase(ctx, room):
        world = ctx.require_world()
        name = next((r for r in spot_rooms() if r.split()[0].lower() == room.lower()), room)
        try:
            ids = showcase(world, name, "command")
        except ValueError as e:
            raise CommandError(str(e)) from None
        return f"{len(ids)} notes in the {name}, each with its own text (E picks one up, the rest stay)."

    reg.add("clue showcase", clue_showcase, args=[Arg("room", CHOICE, choices=rooms_with_spots, what="room")],
            help="test tool (presentation): a note on every clue spot of a room, each with its own random text",
            example="clue showcase dining")
    reg.add("clue give", clue_give, help="pick the note up from anywhere (the panel opens)")
    reg.add("clue panel", clue_panel, args=[Arg("state", ONOFF, optional=True)], help="the C key: panel open / closed")
    reg.add("clue browse", clue_browse, args=[Arg("where", STR, optional=True,
                                                  help="on | off | next | prev | a clue id | 1-93")],
            help="show every clue (all 93) in the real panel and next to the Tab map, <- / -> flip",
            example="clue browse L26")
    reg.add("hint reset", hint_reset, help="reset the power-hint counter in the test save (the rumor shows again)")
    reg.add("rumor", rumor, args=[Arg("state", CHOICE, optional=True, choices=["on", "off"])],
            help="test tool: show the round-1 power rumor now (off = dismiss it, like E / click)")
