"""Loads balance.py (and later dev/scenarios.py, dev/presentation.py) by path (plan §2.5).

- `load_balance()` runs once at start, BEFORE any mortui module that reads balance is imported, and
  puts the module into sys.modules["balance"] so `import balance` works everywhere.
- `reload_balance()` (F5) runs the file on the side and its load_checks(). Only if both pass is the file
  run again INSIDE THE SAME module object (so functions like load_checks see the live values and names
  deleted from the file disappear). Names in balance.RESTART_ONLY keep their old value until a restart.
  Then the refresh hooks run. On any error the old values stay and the error (with its line) is returned.
- The source is always read and compiled fresh: no .pyc cache, so an edit is never missed and nothing
  is written next to the exe.

Pure module: no pygame.
"""

from __future__ import annotations

import builtins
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
    error: str = ""                                    # one readable message, with the line if known
    changed: list[str] = field(default_factory=list)   # names added, changed or removed (and applied)
    restart: list[str] = field(default_factory=list)   # changed but kept old: need a restart
    needs_map: list[str] = field(default_factory=list)  # applied, but baked into the map: need `reload map`


# ---- running the file ----------------------------------------------------------------------------
def _compile(path: str) -> types.CodeType:
    try:
        with open(path, "rb") as f:
            source = f.read()
    except FileNotFoundError:
        raise BalanceError(f"file not found: {path}") from None
    except OSError as e:
        raise BalanceError(f"can't read {path}: {e}") from None
    try:
        return compile(source, path, "exec")
    except SyntaxError as e:
        line = f"line {e.lineno}: " if e.lineno else ""
        raise BalanceError(f"balance.py {line}{e.msg}") from None
    except ValueError as e:  # e.g. null bytes
        raise BalanceError(f"balance.py can't be read as Python: {e}") from None


def _run(code: types.CodeType, namespace: dict, path: str) -> None:
    """Run the file into `namespace`, then its load_checks(). Raises BalanceError with a readable message."""
    try:
        exec(code, namespace)
    except Exception as e:  # noqa: BLE001 - any crash inside the file is the file's fault
        raise BalanceError(f"balance.py {_line_of(e, path)}{type(e).__name__}: {e}") from None
    checks = namespace.get("load_checks")
    if not callable(checks):
        raise BalanceError("balance.py has no load_checks() function")
    try:
        errors = list(checks())
        if not errors:
            # The round template (doc 04 §8) needs the wave rules, which live in the game code (pure, no
            # balance import): the same functions the round director plays with.
            from mortui.systems import roundplan
            errors = roundplan.check_rounds(namespace)
    except Exception as e:  # noqa: BLE001
        raise BalanceError(f"balance.py load_checks() crashed: {_line_of(e, path)}{type(e).__name__}: {e}") from None
    if errors:
        more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
        raise BalanceError(f"balance.py check failed: {errors[0]}{more}")


def _new_namespace(path: str) -> dict:
    return {"__name__": "balance", "__file__": path, "__builtins__": builtins}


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


def _public_values(ns: dict) -> dict:
    return {k: v for k, v in ns.items()
            if not k.startswith("_") and not isinstance(v, types.ModuleType) and not callable(v)}


def _file_names(ns: dict) -> list[str]:
    return [k for k in ns if not (k.startswith("__") and k.endswith("__"))]


# ---- public --------------------------------------------------------------------------------------
def load_balance(path: str | None = None) -> types.ModuleType:
    """First load. Registers the module as sys.modules['balance']. Raises BalanceError on failure.
    If balance is already loaded, it is reloaded in place (never replaced: importers keep the same object)."""
    path = path or paths.BALANCE_FILE
    live = sys.modules.get("balance")
    if live is not None:
        result = reload_balance(path)
        if not result.ok:
            raise BalanceError(result.error)
        return live
    module = types.ModuleType("balance")
    ns = _new_namespace(path)
    _run(_compile(path), ns, path)
    module.__dict__.update(ns)
    sys.modules["balance"] = module
    return module


def reload_balance(path: str | None = None) -> ReloadResult:
    """Hot reload (F5). Old values stay on any error."""
    path = path or paths.BALANCE_FILE
    live = sys.modules.get("balance")
    if live is None:
        try:
            module = load_balance(path)
        except BalanceError as e:
            return ReloadResult(False, str(e))
        result = ReloadResult(True, changed=sorted(_public_values(vars(module))))
        _run_hooks(result)
        return result

    try:
        code = _compile(path)
        _run(code, _new_namespace(path), path)         # on the side: nothing live is touched yet
    except BalanceError as e:
        return ReloadResult(False, str(e))

    ns = live.__dict__
    snapshot = dict(ns)
    old_values = _public_values(snapshot)
    for k in _file_names(ns):
        del ns[k]
    ns["__file__"] = path
    try:
        _run(code, ns, path)                           # again, inside the live module
    except BalanceError as e:                          # can't normally happen (it just passed)
        ns.clear()
        ns.update(snapshot)
        return ReloadResult(False, str(e))

    restart = []
    for name in snapshot.get("RESTART_ONLY", ()):
        if name in old_values and ns.get(name) != old_values[name]:
            ns[name] = old_values[name]
            restart.append(name)
    new_values = _public_values(ns)
    changed = sorted({k for k, v in new_values.items() if k not in old_values or old_values[k] != v}
                     | (old_values.keys() - new_values.keys()))
    needs_map = [k for k in changed if k in ns.get("NEEDS_MAP_RELOAD", ())]
    result = ReloadResult(True, changed=changed, restart=sorted(restart), needs_map=needs_map)
    _run_hooks(result)
    return result


def _run_hooks(result: ReloadResult) -> None:
    errors = []
    for hook in list(_refresh_hooks):
        try:
            hook(result.changed)
        except Exception as e:  # noqa: BLE001 - a broken hook must not lose the reload
            errors.append(f"refresh hook {getattr(hook, '__qualname__', hook)} failed: {e}")
    result.error = "; ".join(errors)


class DataFileError(Exception):
    """A dev data file (dev/scenarios.py, later dev/presentation.py) can't be loaded."""


def load_data_file(path: str, label: str) -> dict:
    """Run a plain-Python data file by path (never imported, so the exe uses the copy next to it).
    Returns its public names. Raises DataFileError with a readable message (and the line if known)."""
    try:
        with open(path, "rb") as f:
            source = f.read()
    except FileNotFoundError:
        raise DataFileError(f"{label}: file not found ({path})") from None
    except OSError as e:
        raise DataFileError(f"{label}: can't read it ({e})") from None
    try:
        code = compile(source, path, "exec")
    except SyntaxError as e:
        line = f"line {e.lineno}: " if e.lineno else ""
        raise DataFileError(f"{label} {line}{e.msg}") from None
    except ValueError as e:
        raise DataFileError(f"{label} can't be read as Python: {e}") from None
    ns = {"__name__": label, "__file__": path, "__builtins__": builtins}
    try:
        exec(code, ns)
    except Exception as e:  # noqa: BLE001 - any crash inside the file is the file's fault
        raise DataFileError(f"{label} {_line_of(e, path)}{type(e).__name__}: {e}") from None
    return {k: v for k, v in ns.items() if not k.startswith("_")}


def add_refresh_hook(fn) -> None:
    """fn(changed_names) runs after every successful reload."""
    if fn not in _refresh_hooks:
        _refresh_hooks.append(fn)


def remove_refresh_hook(fn) -> None:
    if fn in _refresh_hooks:
        _refresh_hooks.remove(fn)
