"""The one check every slice ends with (plan §4):  py -m dev.check

Runs, in order:  py -m pytest -q  ·  py -m dev.validate  ·  py main.py --test --smoke --hidden
and prints one line per step. Exit code 0 = all green. A failed step prints the end of its output.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAIL_LINES = 40                      # output lines shown for a failed step

STEPS = (
    ("pytest", [sys.executable, "-m", "pytest", "-q"]),
    ("validate", [sys.executable, "-m", "dev.validate"]),
    ("smoke", [sys.executable, "main.py", "--test", "--smoke", "--hidden"]),
)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")    # same bytes in every terminal
    except (AttributeError, ValueError):
        pass
    results = []
    for name, cmd in STEPS:
        print(f"--- {name}: {' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd))}", flush=True)
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        took = time.perf_counter() - t0
        out = (proc.stdout + proc.stderr).rstrip().splitlines()
        ok = proc.returncode == 0
        shown = out[-TAIL_LINES:] if not ok else _summary(name, out)
        for line in shown:
            print("    " + line)
        results.append((name, ok, took, proc.returncode))
    print("--- result")
    for name, ok, took, code in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<9} {took:5.1f} s" + ("" if ok else f"  (exit code {code})"))
    green = all(ok for _, ok, _, _ in results)
    print("CHECK GREEN" if green else "CHECK FAILED")
    return 0 if green else 1


def _summary(name: str, out: list[str]) -> list[str]:
    """For a passed step: just its last line(s), the rest is noise."""
    if name == "smoke":
        return [line for line in out if line.startswith(("PASS", "FAIL", "SMOKE"))]
    return out[-1:]


if __name__ == "__main__":
    sys.exit(main())
