"""Turns design/07-power-clues.md into mortui/data/clues.py (plan §2.5, doc 07 §3-§4; slice 19).

    py tools/extract_clues.py           writes mortui/data/clues.py
    py tools/extract_clues.py --check   only checks: exit 1 if the generated file is missing or out of date

The doc's layout: `# ROOM` headings (LIBRARY, MASTER BEDROOM, TAXIDERMY ROOM), `## Style` headings, then one clue
per `**L1.**` marker: its text on the same line (or, for acrostics, the `*lines*` under it), and an optional
`→ solution` line (for us only; it is never shown in game). Markdown marks (`**`, `*`) are removed.

Display rules (doc 07-power-clues header):
    first_letter   every word capitalized (as written in the doc)
    numbers        only the numbers ("12 · 9 · 2")
    lines          acrostics: one line per row, the line breaks kept (the first letters spell the word)
    plain          everything else
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "design", "07-power-clues.md")
TARGET = os.path.join(ROOT, "mortui", "data", "clues.py")

# `## Style` heading -> (style key, display rule)
STYLES = {
    "walking routes": ("walking_route", "plain"),
    "door connections": ("door_connections", "plain"),
    "position chains": ("position_chain", "plain"),
    "riddles": ("riddle", "plain"),
    "anagram": ("anagram", "plain"),
    "first-letter sentences": ("first_letter", "first_letter"),
    "acrostics": ("acrostic", "lines"),
    "numbers": ("numbers", "numbers"),
    "geometry": ("geometry", "plain"),
}
# doc 07 §4: clues per room and style
STYLE_COUNTS = {"walking_route": 4, "door_connections": 4, "position_chain": 6, "riddle": 8, "anagram": 1,
                "first_letter": 2, "acrostic": 2, "numbers": 2, "geometry": 2}
PER_ROOM = 31
ID_LETTERS = {"Library": "L", "Master Bedroom": "M", "Taxidermy Room": "T"}

_MARK = re.compile(r"^\*\*([A-Z])(\d+)\.\*\*\s*(.*)$")
_NUMBER = re.compile(r"-?\d+")


def _strip_md(text: str) -> str:
    return text.replace("**", "").replace("*", "").strip()


def _room_name(heading: str) -> str:
    return " ".join(w.capitalize() for w in heading.split())


def _capitalize_words(text: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def display_text(raw_lines: list[str], rule: str) -> str:
    """The text the panel shows, from the clue's raw lines (markdown marks still in)."""
    lines = [_strip_md(x) for x in raw_lines if _strip_md(x)]
    if rule == "lines":
        return "\n".join(lines)
    text = " ".join(lines)
    if rule == "first_letter":
        return _capitalize_words(text)
    if rule == "numbers":
        return " · ".join(_NUMBER.findall(text))
    return text


def parse(md: str) -> tuple[list[dict], list[str]]:
    """(clues in doc order, problems). Each clue: id, room, style, display, text, solution."""
    clues: list[dict] = []
    problems: list[str] = []
    room = style = rule = None
    cur: dict | None = None

    def close():
        nonlocal cur
        if cur is not None:
            cur["text"] = display_text(cur.pop("raw"), cur["display"])
            if not cur["text"]:
                problems.append(f"{cur['id']}: empty text")
            clues.append(cur)
        cur = None

    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# ") and not s.startswith("## "):
            close()
            name = s[2:].strip()
            room = _room_name(name) if name.isupper() else None
            style = None
            continue
        if s.startswith("## "):
            close()
            got = STYLES.get(s[3:].strip().lower())
            if got is None and room is not None:
                problems.append(f"{room}: unknown style heading {s[3:].strip()!r}")
            style, rule = got if got else (None, None)
            continue
        if room is None or style is None:
            continue
        m = _MARK.match(s)
        if m:
            close()
            letter, num, rest = m.group(1), int(m.group(2)), m.group(3)
            if ID_LETTERS.get(room) != letter:
                problems.append(f"{letter}{num}: id letter doesn't match its room {room}")
            cur = {"id": f"{letter}{num}", "room": room, "style": style, "display": rule, "raw": [rest] if rest else [],
                   "solution": ""}
            continue
        if cur is None:
            continue
        if s.startswith("→"):
            cur["solution"] = _strip_md(s[1:])
        elif s.startswith("---"):
            close()
        elif s and not cur["solution"]:
            cur["raw"].append(s)
    close()
    return clues, problems + check(clues)


def check(clues: list[dict]) -> list[str]:
    """The doc 07 §4 counts: 31 per room, the style counts, unique ids 1..31 per room."""
    out = []
    ids = [c["id"] for c in clues]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        out.append(f"duplicate ids: {', '.join(dup)}")
    for room, letter in ID_LETTERS.items():
        mine = [c for c in clues if c["room"] == room]
        if len(mine) != PER_ROOM:
            out.append(f"{room}: {len(mine)} clues (want {PER_ROOM})")
        want = {f"{letter}{i}" for i in range(1, PER_ROOM + 1)}
        got = {c["id"] for c in mine}
        if got != want:
            out.append(f"{room}: ids missing {sorted(want - got)} / extra {sorted(got - want)}")
        for style, n in STYLE_COUNTS.items():
            k = sum(1 for c in mine if c["style"] == style)
            if k != n:
                out.append(f"{room}: {k} {style} clues (want {n})")
    return out


def _id_key(cid: str) -> tuple:
    return cid[0], int(cid[1:])


def render(clues: list[dict]) -> str:
    rooms = tuple(ID_LETTERS)
    out = ['"""The 93 power clues (doc 07-power-clues). GENERATED by tools/extract_clues.py: do not edit by hand;',
           'change design/07-power-clues.md and run `py tools/extract_clues.py`.',
           "",
           "Each clue: id (L / M / T + 1..31), room (the switch room it points to), style (doc 07 §4), display (how",
           "the panel shows it: plain | first_letter | numbers | lines), text (what the player reads) and solution",
           '(for us only: the dev panels; never shown in game, empty for riddles)."""',
           "",
           f"ROOMS = {rooms!r}",
           "",
           "CLUES = ("]
    for c in sorted(clues, key=lambda c: (rooms.index(c["room"]), _id_key(c["id"]))):
        out.append("    {" + ", ".join(f"{k!r}: {c[k]!r}" for k in ("id", "room", "style", "display", "text",
                                                                     "solution")) + "},")
    out.append(")")
    out.append("")
    out.append('BY_ID = {c["id"]: c for c in CLUES}')
    out.append("")
    return "\n".join(out)


def generate() -> tuple[str, list[str]]:
    with open(SOURCE, encoding="utf-8") as f:
        clues, problems = parse(f.read())
    return render(clues), problems


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    text, problems = generate()
    for p in problems:
        print(f"ERROR  {p}")
    if problems:
        return 1
    if "--check" in argv:
        try:
            with open(TARGET, encoding="utf-8") as f:
                same = f.read() == text
        except OSError:
            same = False
        print("clues.py is up to date" if same else "clues.py is OUT OF DATE: run py tools/extract_clues.py")
        return 0 if same else 1
    with open(TARGET, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {os.path.relpath(TARGET, ROOT)}: {text.count(chr(10) + '    {')} clues")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
