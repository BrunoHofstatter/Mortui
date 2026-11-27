"""Mortui — entry point.

    py main.py                          play
    py main.py --test                   test mode: sandbox, console (~ / F1), dev keys, panels, log file
    py main.py --test --scenario <id>   load that scenario (dev/scenarios.py)
    py main.py --seed 7 --difficulty hard
    py main.py --presentation           the presentation's part list (rehearsing; add --test for the dev tools)
    Automation (doc 13 §11; implies --test, fixed 1/60 s steps):
    py main.py --test --scenario <id> --run 2 --shots 1,2 --quit --hidden
    py main.py --test --smoke --hidden  every scenario for a few seconds, pass / fail list
    --cmd "<line>" runs one command line after the scenario loaded (e.g. --cmd freeze, --cmd crash).
    Exit code with --quit / --smoke: 0 = no error, 1 = an exception, an error event or a failed check.

Order matters (plan §2.5, §2.8): stdout guard -> flags -> balance.py loaded by path into sys.modules
-> only then the mortui modules that read balance.
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

from mortui.core import paths


def _guard_stdout() -> None:
    """A windowed exe has sys.stdout / sys.stderr = None: any print would crash. Send them to a log file."""
    if sys.stdout is not None and sys.stderr is not None:
        for stream in (sys.stdout, sys.stderr):        # automation output is read as UTF-8 (dev/check.py)
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass
        return
    stream = None
    if paths.ensure_dir(paths.LOG_DIR):
        try:
            stream = open(os.path.join(paths.LOG_DIR, "stdout.log"), "a", encoding="utf-8", buffering=1)
        except OSError:
            stream = None
    if stream is None:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="Mortui")
    p.add_argument("--test", action="store_true", help="test mode (sandbox, dev keys, watermark)")
    p.add_argument("--hidden", action="store_true", help="no window and no sound (headless)")
    p.add_argument("--seed", type=int, default=None, help="match seed (random streams, doc 13 §8)")
    p.add_argument("--scenario", default=None, help="scenario id from dev/scenarios.py (test mode)")
    p.add_argument("--difficulty", choices=("easy", "hard"), default=None, help="instead of the scenario's")
    p.add_argument("--run", type=float, default=None, metavar="S", help="automation: run S seconds of game time")
    p.add_argument("--shots", default=None, metavar="T1,T2", help="automation: screenshots at these game times")
    p.add_argument("--quit", action="store_true", help="automation: quit after --run (exit code 0 / 1)")
    p.add_argument("--smoke", action="store_true", help="automation: every scenario for a few seconds")
    p.add_argument("--cmd", default="", metavar="LINE", help="automation: a command line run after loading")
    p.add_argument("--presentation", action="store_true", help="open the presentation's part list (slice 25)")
    args = p.parse_args(argv)
    if args.run is not None and args.run < 0:
        p.error("--run must be 0 or more seconds")
    args.automation = (args.run is not None or bool(args.shots) or args.quit or args.smoke or bool(args.cmd)
                       or (args.hidden and (args.test or args.scenario is not None)))
    if args.automation or args.scenario is not None:
        args.test = True
    if args.hidden and args.automation:
        args.quit = True                         # nobody can close a hidden window
    return args


def _fatal(message: str, show_box: bool) -> None:
    """A readable error for someone who can't read a traceback: log file + a Windows message box."""
    print(message, file=sys.stderr)
    if paths.ensure_dir(paths.LOG_DIR):
        try:
            with open(os.path.join(paths.LOG_DIR, "crash.log"), "a", encoding="utf-8") as f:
                f.write(message + "\n\n")
        except OSError:
            pass
    if show_box and sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message[-1500:], "Mortui — error", 0x10)
        except (AttributeError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _guard_stdout()
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    if args.hidden:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    from mortui.core import loader
    try:
        loader.load_balance()
    except loader.BalanceError as e:
        _fatal(f"Mortui can't start: {e}\n\nFile: {paths.BALANCE_FILE}", show_box=not args.hidden)
        return 1

    from mortui.devmode.automation import parse_shots
    try:
        shot_times = parse_shots(args.shots)
    except ValueError as e:
        print(f"Mortui: --shots: {e}", file=sys.stderr)
        return 2

    app = None
    try:
        from mortui.app import App, AutoOptions
        auto = None
        if args.automation:
            auto = AutoOptions(run=args.run or 0.0, shots=shot_times, quit=args.quit, smoke=args.smoke,
                               cmd=args.cmd)
        app = App(test_mode=args.test, seed=args.seed, scenario=args.scenario, difficulty=args.difficulty, auto=auto,
                  presentation=args.presentation)
        return app.run()
    except Exception:  # noqa: BLE001 - last line of defense, the exe has no console
        import pygame
        pygame.quit()                # close the window first, or it hides the error box
        bug = getattr(app, "bug_path", None)
        extra = f"\n\nBug record: {bug}" if bug else ""
        _fatal("Mortui crashed:\n\n" + traceback.format_exc() + extra, show_box=not args.hidden)
        return 1


if __name__ == "__main__":
    sys.exit(main())
