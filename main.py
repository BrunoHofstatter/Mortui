"""Mortui — entry point.

    py main.py              play
    py main.py --test       test mode: sandbox, console (~ / F1), dev keys, panels, event log file
    py main.py --seed 7     match seed (random streams)
    py main.py --hidden     no window, no sound (headless runs and checks)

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
    return p.parse_args(argv)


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

    try:
        from mortui.app import App
        App(test_mode=args.test, seed=args.seed).run()
    except Exception:  # noqa: BLE001 - last line of defense, the exe has no console
        import pygame
        pygame.quit()                # close the window first, or it hides the error box
        _fatal("Mortui crashed:\n\n" + traceback.format_exc(), show_box=not args.hidden)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
