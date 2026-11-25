"""Bug record (doc 13 §8.3): everything needed to repeat a problem, in one text file.

Written on a crash (test mode) or with the `bug [note]` command: dev/logs/bug_<time>.txt with the seed,
scenario, difficulty, file hashes of balance.py, the map and dev/scenarios.py, every command run since the
scenario loaded, and the last DEV_BUG_LOG_LINES log lines. `build_text` is pure (no pygame) and tested.
"""

from __future__ import annotations

import hashlib
import os
import platform
import sys
import time

import balance
from mortui.core import paths
from mortui.core.commands import REST, Arg


def file_hash(path: str) -> str:
    """Short sha1 of a file, or 'missing'. Line endings are normalized, so a git checkout hashes the same."""
    try:
        with open(path, "rb") as f:
            data = f.read().replace(b"\r\n", b"\n")
    except OSError:
        return "missing"
    return hashlib.sha1(data).hexdigest()[:balance.DEV_BUG_HASH_CHARS]


def build_text(info: dict, commands: list[str], log_lines: list[str], trace: str | None = None) -> str:
    out = ["Mortui bug record", "=" * 60]
    out += [f"{k}: {v}" for k, v in info.items()]
    out += ["", f"Commands since the scenario loaded ({len(commands)}):"]
    out += [f"  {c}" for c in commands] or ["  (none)"]
    if trace:
        out += ["", "Crash:", trace.rstrip()]
    out += ["", f"Last {len(log_lines)} log lines:"]
    out += log_lines
    return "\n".join(out) + "\n"


def collect(app, reason: str) -> dict:
    scene = app.scene
    world = getattr(scene, "world", None)
    sc = getattr(scene, "scenario_info", None)
    map_base = paths.map_base(balance.MAP_NAME)
    info = {
        "reason": reason,
        "written": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scenario": sc.id if sc else getattr(scene, "scenario", "-"),
        "seed": world.seed if world is not None else "-",
        "difficulty": getattr(world, "difficulty", "-"),
        "game time": f"{app.clock.game_time:.3f} s ({app.clock.ticks} ticks)",
        "timescale": f"{app.clock.timescale:g}",
        "paused by": ", ".join(app.clock.owner_list()) or "-",
        "balance.py": file_hash(paths.BALANCE_FILE),
        "map": f"{balance.MAP_NAME} txt {file_hash(map_base + '.txt')} json {file_hash(map_base + '.json')}",
        "dev/scenarios.py": file_hash(paths.SCENARIOS_FILE),
        "log file": getattr(app.log_file, "path", None) or "-",
        "python": f"{platform.python_version()} ({'exe' if paths.FROZEN else 'source'})",
        "command line": " ".join(sys.argv[1:]) or "-",
    }
    return info


def write(app, reason: str, trace: str | None = None) -> str | None:
    """Write the record. Returns its path, or None if dev/logs can't be written. Never raises."""
    try:
        text = build_text(collect(app, reason), list(app.commands_since_load),
                          [ev.line() for ev in app.events.recent], trace)
        folder = paths.ensure_dir(paths.LOG_DIR)
        if folder is None:
            return None
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(folder, f"bug_{stamp}.txt")
        n = 2
        while os.path.exists(path):
            path = os.path.join(folder, f"bug_{stamp}_{n}.txt")
            n += 1
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path
    except Exception:  # noqa: BLE001 - the bug record must never cause a second crash
        return None


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def bug(ctx, note=None):
        path = write(ctx, f"bug command: {note}" if note else "bug command")
        if path is None:
            from mortui.core.commands import CommandError
            raise CommandError("Couldn't write the bug record (dev/logs not writable?).")
        return f"Bug record written: {os.path.relpath(path, paths.ROOT)}"

    reg.add("bug", bug, args=[Arg("note", REST, optional=True, help="what went wrong, in your words")],
            help="write a bug record (seed, scenario, commands, last log lines) to dev/logs",
            example="bug zombie walked through the piano")
