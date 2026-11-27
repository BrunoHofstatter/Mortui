"""Slice 1: command parsing (args, `;`, key=value, set vs add, bad args name the bad part, did you mean,
Tab completion, help)."""

import pytest

from mortui.core.commands import (AMOUNT, CHOICE, FLOAT, INT, ONOFF, REST, Amount, Arg, CommandError,
                                  Registry, split_commands, tokenize)

CREATURES = ["zombie", "hound", "spider", "web_spider"]
ROOMS = ["Music Room", "Master Bedroom", "Library"]


@pytest.fixture
def reg():
    r = Registry()
    calls = []

    def spawn(ctx, kind, n=1, at=None):
        calls.append(("spawn", kind, n, at))
        return f"Spawned {n} {kind}"

    def coins(ctx, amount):
        calls.append(("coins", amount))
        return f"coins {amount}"

    r.add("spawn", spawn, args=[Arg("kind", CHOICE, choices=CREATURES, what="creature"),
                                Arg("n", INT, optional=True, default=1)],
          options=[Arg("at", CHOICE, choices=["ring", "closet"])])
    r.add("coins", coins, args=[Arg("amount", AMOUNT)])
    r.add("tp", lambda ctx, room: calls.append(("tp", room)), args=[Arg("room", CHOICE, choices=lambda ctx: ROOMS,
                                                                        what="room")])
    r.add("cam zoom", lambda ctx, x: calls.append(("zoom", x)), args=[Arg("x", FLOAT)])
    r.add("cam free", lambda ctx: calls.append(("free",)))
    r.add("freeze", lambda ctx, state=None: calls.append(("freeze", state)), args=[Arg("state", ONOFF, optional=True)])
    r.add("step", lambda ctx, n=1: calls.append(("step", n)),
          args=[Arg("n", INT, optional=True, default=1, check=lambda n: None if n >= 1 else "must be 1 or more")])
    r.add("say", lambda ctx, text: calls.append(("say", text)), args=[Arg("text", REST)])
    r.calls = calls
    return r


def test_split_and_tokenize():
    assert split_commands("a 1 ; b 2;c") == ["a 1", "b 2", "c"]
    assert split_commands('say "x ; y" ; b') == ['say "x ; y"', "b"]
    assert tokenize('tp "master bedroom" now') == (["tp", "master bedroom", "now"], False)
    assert tokenize('tp "mas') == (["tp", "mas"], True)


def test_typed_args_defaults_and_options(reg):
    assert reg.run("spawn zombie 3 at=ring") == ["Spawned 3 zombie"]
    assert reg.calls[-1] == ("spawn", "zombie", 3, "ring")
    reg.run("spawn hound")
    assert reg.calls[-1] == ("spawn", "hound", 1, None)
    reg.run("spawn at=closet hound 2")              # options can come anywhere
    assert reg.calls[-1] == ("spawn", "hound", 2, "closet")


def test_semicolon_runs_in_order(reg):
    reg.run("freeze on ; step 3 ; freeze off")
    assert reg.calls == [("freeze", "on"), ("step", 3), ("freeze", "off")]


def test_bad_part_runs_nothing(reg):
    with pytest.raises(CommandError):
        reg.run("freeze on ; spawn hond 3")
    assert reg.calls == []                         # checked first: the good first part didn't run


def test_errors_name_the_bad_part(reg):
    def err(line):
        with pytest.raises(CommandError) as e:
            reg.run(line)
        return str(e.value)

    assert err("spawn hond 3") == "Unknown creature 'hond'. Did you mean 'hound'?"
    assert "Did you mean 'spawn'" in err("spwan zombie")
    assert "'abc'" in err("spawn zombie abc") and "whole number" in err("spawn zombie abc")
    assert "'x'" in err("cam zoom x")
    assert "Did you mean 'zoom'" in err("cam zom 2")
    assert "needs" in err("cam")
    assert "'0'" in err("step 0") and "1 or more" in err("step 0")
    assert "Too many" in err("freeze on off")
    assert err("spawn zombie at2=ring") == "Unknown option for 'spawn' 'at2'. Did you mean 'at'?"
    assert err("spawn").startswith("'spawn' needs <zombie|hound|spider|web_spider>. Usage: spawn")
    assert "closing quote" in err('tp "music')
    assert err("freeze maybe").startswith("Unknown state 'maybe'")


def test_set_vs_add(reg):
    reg.run("coins 5000")
    assert reg.calls[-1] == ("coins", Amount(False, 5000))
    reg.run("coins +500 ; coins -20")
    assert reg.calls[-2:] == [("coins", Amount(True, 500)), ("coins", Amount(True, -20))]
    assert Amount(False, 5000).apply(100) == 5000
    assert Amount(True, 500).apply(100) == 600
    assert Amount(True, -20).apply(100) == 80


def test_names_any_case_and_unique_start(reg):
    reg.run("tp lib")
    assert reg.calls[-1] == ("tp", "Library")
    reg.run('tp "master bedroom"')
    assert reg.calls[-1] == ("tp", "Master Bedroom")
    with pytest.raises(CommandError, match="could be"):
        reg.run("tp m")                             # Music Room or Master Bedroom


def test_rest_and_subcommands(reg):
    reg.run("say hello there ; cam free ; cam zoom 0.5")
    assert reg.calls == [("say", "hello there"), ("free",), ("zoom", 0.5)]


def test_check_returns_text(reg):
    assert reg.check("freeze") is None
    assert "Unknown command" in reg.check("nope")


def test_tab_completion(reg):
    assert reg.complete("sp") == ("spawn ", [])
    assert reg.complete("spawn ho") == ("spawn hound ", [])
    line, options = reg.complete("spawn ")
    assert line == "spawn " and "zombie" in options and "web_spider" in options
    assert reg.complete("cam z") == ("cam zoom ", [])
    assert reg.complete("tp mu") == ('tp "Music Room" ', [])
    assert reg.complete("spawn zombie 2 a") == ("spawn zombie 2 at=", [])
    assert reg.complete("spawn zombie 2 at=r") == ("spawn zombie 2 at=ring ", [])
    assert reg.complete("freeze on ; ste") == ("freeze on ; step ", [])
    assert reg.complete("xyz") == ("xyz", [])


def test_help(reg):
    lines = reg.help_lines()
    assert any("spawn" in ln for ln in lines) and any("cam" in ln for ln in lines)
    cam = reg.help_lines("cam")
    assert any(ln.startswith("cam free") for ln in cam) and any(ln.startswith("cam zoom <x>") for ln in cam)
    with pytest.raises(CommandError, match="Did you mean 'spawn'"):
        reg.help_lines("spwn")
    assert reg.run("echo hi") == ["hi"]


def test_registering_twice_is_a_bug():
    r = Registry()
    with pytest.raises(ValueError):
        r.add("help", lambda ctx: None)


def test_every_game_command_has_help():
    """The real registry (all slices' register_commands): every command has a help line."""
    from mortui.app import build_registry
    r = build_registry()
    for name, cmd in r.commands.items():
        assert cmd.help, f"{name} has no help line"
    for name in ("freeze", "step", "timescale", "timescale next", "spike", "reload balance", "reload map",
                 "reload assets", "reload scenarios", "cam free", "cam zoom", "cam follow", "window", "rng log",
                 "console_freeze", "panel", "panels", "log", "log filter",
                 # slice 2
                 "scenario", "scenario list", "scenario load", "scenario reset", "overlay", "overlay list",
                 "overlay clear", "hideall", "shot", "bug", "crash", "checks", "save show", "save set",
                 "save reset"):
        assert name in r.commands, name


@pytest.mark.filterwarnings("ignore:pygame.init")      # key names only; no window needed
def test_dev_keys_file_loads_and_every_line_checks():
    """Load check for dev/scenarios.py -> DEV_KEYS: known keys, valid command lines."""
    import pygame

    from mortui.app import build_registry
    from mortui.core import loader, paths
    from mortui.devmode.devlayer import parse_key
    r = build_registry()
    keys = loader.load_data_file(paths.SCENARIOS_FILE, "dev/scenarios.py")["DEV_KEYS"]
    assert keys
    for name, line in keys.items():
        code, _mods = parse_key(name)
        assert code != pygame.K_F1, name
        assert r.check(line) is None, f"{name}: {r.check(line)}"
    assert parse_key("shift+F5") == (pygame.K_F5, frozenset({"shift"}))
    with pytest.raises(ValueError):
        parse_key("F55")
    with pytest.raises(ValueError):
        parse_key("hyper+F5")


def test_free_text_commands_take_known_options_only_before_the_text():
    r = Registry()
    r.add("say", lambda ctx, text, kind="announce": f"{kind}: {text}", args=[Arg("text", REST)],
          options=[Arg("kind", CHOICE, default="announce", choices=["announce", "hint"])])
    assert r.run("say kind=hint Hold E to repair.", None) == ["hint: Hold E to repair."]
    assert r.run("say Hold E kind=hint", None) == ["announce: Hold E kind=hint"]   # after the text: text
    assert r.run("say a=b c", None) == ["announce: a=b c"]                         # unknown key: text
