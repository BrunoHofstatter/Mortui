"""Slice 1: input router (closing input is eaten, modal layers take everything) and the event log.
pygame events are plain objects here: no window is opened."""

import os

import pygame

from mortui.core.events import EventBus, LogFile, log_file_name
from mortui.core.input import InputRouter


class FakeConsole:
    """Opens on F1, closes on F1 / Esc / a left click."""
    name, modal, listens_closed = "console", True, True

    def __init__(self):
        self.open = False
        self.got = []

    def is_open(self):
        return self.open

    def handle_event(self, ev):
        if not self.open:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F1:
                self.open = True
                return True
            return False
        self.got.append(ev)
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_F1, pygame.K_ESCAPE):
            self.open = False
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            self.open = False
        return True


class FakeGame:
    name, modal, listens_closed = "game", False, True

    def __init__(self):
        self.got = []

    def is_open(self):
        return False

    def handle_event(self, ev):
        self.got.append(ev)
        return True


def kd(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, scancode=0)


def ku(key):
    return pygame.event.Event(pygame.KEYUP, key=key, mod=0, scancode=0)


def md(button=1):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=(10, 500))


def mu(button=1):
    return pygame.event.Event(pygame.MOUSEBUTTONUP, button=button, pos=(10, 500))


def setup():
    r = InputRouter()
    con, game = FakeConsole(), FakeGame()
    r.add_layer(con)
    r.add_layer(game)
    return r, con, game


def test_the_click_that_closes_the_console_never_reaches_the_game():
    r, con, game = setup()
    r.dispatch(kd(pygame.K_F1))
    assert con.open and r.owner_name() == "console"
    assert r.dispatch(md()) is True
    assert not con.open
    assert r.dispatch(mu()) is True                   # its release is eaten too
    assert game.got == []
    assert r.eaten == 1
    r.dispatch(md())                                  # the next click is the game's
    assert [e.type for e in game.got] == [pygame.MOUSEBUTTONDOWN]


def test_the_key_that_closes_it_is_eaten_with_its_release():
    r, con, game = setup()
    r.dispatch(kd(pygame.K_F1))
    r.dispatch(kd(pygame.K_ESCAPE))
    assert not con.open and pygame.K_ESCAPE in r.blocked_keys
    r.dispatch(ku(pygame.K_ESCAPE))
    assert game.got == [] and not r.blocked_keys


def test_open_console_takes_all_input():
    r, con, game = setup()
    r.dispatch(kd(pygame.K_F1))
    for ev in (kd(pygame.K_w), ku(pygame.K_w), kd(pygame.K_e), pygame.event.Event(pygame.MOUSEMOTION, pos=(1, 1))):
        assert r.dispatch(ev) is True
    assert game.got == []
    assert len(con.got) == 4


def test_closed_console_lets_input_through():
    r, con, game = setup()
    r.dispatch(kd(pygame.K_w))
    r.dispatch(md())
    assert len(game.got) == 2 and con.got == []
    assert r.owner_name() == "game"


def test_event_bus_and_kinds():
    t = [0.0]
    bus = EventBus(lambda: t[0])
    seen, only_hits = [], []
    bus.subscribe(seen.append)
    bus.subscribe(only_hits.append, kinds=["hit"])
    t[0] = 1.5
    bus.emit("hit", "pistol -> zombie#17: 25 dmg", target=17)
    bus.emit("cmd", "console: freeze")
    assert [e.kind for e in seen] == ["hit", "cmd"]
    assert [e.text for e in only_hits] == ["pistol -> zombie#17: 25 dmg"]
    assert seen[0].time == 1.5 and seen[0].data == {"target": 17}
    assert bus.counts == {"hit": 1, "cmd": 1}
    assert "hit" in seen[0].line() and "1.500" in seen[0].line()


def test_log_file_gets_early_lines_then_everything(tmp_path):
    bus = EventBus()
    log = LogFile(str(tmp_path))
    bus.subscribe(log.write)
    bus.emit("error", "before the file")
    path = log.open("my scenario", header=["header"])
    bus.emit("cmd", "after")
    log.close()
    assert os.path.basename(path).endswith("_my_scenario.log")
    lines = open(path, encoding="utf-8").read().splitlines()
    assert lines[0] == "header"
    assert "before the file" in lines[1] and "after" in lines[2]


def test_log_file_name():
    name = log_file_name("r1_basic", 0)
    assert name.endswith("_r1_basic.log") and name[:4].isdigit()
