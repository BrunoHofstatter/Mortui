"""Loads balance.py (and later dev/scenarios.py, dev/presentation.py) by path (plan §2.5).

- `load_balance()` runs once at start, BEFORE any mortui module that reads balance is imported, and
  puts the module into sys.modules["balance"] so `import balance` works everywhere.
- `reload_balance()` (F5) loads the file on the side, runs its load_checks(), and only if everything
  passes copies the new values INTO THE SAME module object. Then the refresh hooks run.
  On any error the old values stay and the error (with its line) is returned.

Pure module: no pygame.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import traceback
import types
from dataclasses import dataclass, field

from mortui.core import paths

_refresh_hooks: list = []


class BalanceError(Exception):
    """balance.py could not be loaded (syntax error, crash, or a failed load check)."""


@dataclass
class ReloadResult:
    ok: bool
    error: str = ""                                  # one readable message, with the line if known
    changed: list[str] = field(default_factory=list)  # names whose value changed


def _public_values(module: types.ModuleType) -> dict:
    return {k: v for k, v in vars(module).items()
            if not k.startswith("_") and not isinstance(v, types.ModuleType) and not callable(v)}


def _load_on_side(path: str) -> types.ModuleType:
    """Execute balance.py as a fresh, unregistered module. Raises BalanceError with a readable message."""
    spec = importlib.util.spec_from_file_location("balance_candidate", path)
    if spec is None or spec.loader is None:
        raise BalanceError(f"can't open {path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except FileNotFoundError:
        raise BalanceError(f"file not found: {path}") from None
    except SyntaxError as e:
        line = f"line {e.lineno}: " if e.lineno else ""
        raise BalanceError(f"balance.py {line}{e.msg}") from None
    except Exception as e:  # noqa: BLE001 - any crash inside the file is the file's fault
        raise BalanceError(f"balance.py {_line_of(e, path)}{type(e).__name__}: {e}") from None

    checks = getattr(module, "load_checks", None)
    if checks is None:
        raise BalanceError("balance.py has no load_checks() function")
    try:
        errors = list(checks())
    except Exception as e:  # noqa: BLE001
        raise BalanceError(f"balance.py load_checks() crashed: {_line_of(e, path)}{type(e).__name__}: {e}") from None
    if errors:
        more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
        raise BalanceError(f"balance.py check failed: {errors[0]}{more}")
    return module


def _line_of(exc: BaseException, path: str) -> str:
    for frame in reversed(traceback.extract_tb(exc.__traceback__)):
        if frame.filename and _same_file(frame.filename, path):
            return f"line {frame.lineno}: "
    return ""


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except (TypeError, ValueError):
        return False


def load_balance(path: str | None = None) -> types.ModuleType:
    """First load. Registers the module as sys.modules['balance']. Raises BalanceError on failure."""
    path = path or paths.BALANCE_FILE
    module = _load_on_side(path)
    module.__name__ = "balance"
    sys.modules["balance"] = module
    return module


def reload_balance(path: str | None = None) -> ReloadResult:
    """Hot reload (F5). Old values stay on any error."""
    path = path or paths.BALANCE_FILE
    live = sys.modules.get("balance")
    if live is None:
        try:
            load_balance(path)
            return ReloadResult(True)
        except BalanceError as e:
            return ReloadResult(False, str(e))
    try:
        fresh = _load_on_side(path)
    except BalanceError as e:
        return ReloadResult(False, str(e))

    old = _public_values(live)
    new_values = _public_values(fresh)
    changed = sorted(k for k, v in new_values.items() if k not in old or old[k] != v)
    # Copy everything (functions too, so load_checks stays in step with the values).
    for k, v in vars(fresh).items():
        if k.startswith("__"):
            continue
        setattr(live, k, v)
    errors = []
    for hook in list(_refresh_hooks):
        try:
            hook(changed)
        except Exception as e:  # noqa: BLE001 - a broken hook must not lose the reload
            errors.append(f"{getattr(hook, '__qualname__', hook)}: {e}")
    return ReloadResult(True, "; ".join(f"refresh hook failed: {m}" for m in errors), changed)


def add_refresh_hook(fn) -> None:
    """fn(changed_names) runs after every successful reload."""
    if fn not in _refresh_hooks:
        _refresh_hooks.append(fn)


def remove_refresh_hook(fn) -> None:
    if fn in _refresh_hooks:
        _refresh_hooks.remove(fn)
