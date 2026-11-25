"""Input router (plan §2.2, doc 00 §3): one place decides who gets each event.

Layers are asked in priority order (console > pausing menu > side panel > game). A layer that is OPEN
and `modal` takes every event, used or not. A closed layer is still asked if it `listens_closed`
(the console waits for its open key).

Closing a screen EATS that input: the key or button that closed a layer is blocked until it is
released, both for events (its KEYUP / MOUSEBUTTONUP never arrive) and for polling (`key_held`,
`mouse_held` return False for it). So the click that closes the console never fires a gun.

Gameplay code polls through the router, never through pygame.key.get_pressed() directly.
"""

from __future__ import annotations

from typing import Protocol

import pygame


class Layer(Protocol):
    name: str
    modal: bool              # takes all input while open
    listens_closed: bool     # asked even while closed (e.g. for its open key)

    def is_open(self) -> bool: ...
    def handle_event(self, event) -> bool: ...


class InputRouter:
    def __init__(self):
        self.layers: list = []                 # highest priority first
        self.blocked_keys: set[int] = set()
        self.blocked_buttons: set[int] = set()
        self.eaten = 0                         # events eaten because a layer closed or a scene changed
        self._dispatching = None

    def eat_current(self) -> None:
        """Block the currently dispatched key / mouse button until released (e.g. clicking Play on a menu
        must never fire a gun on frame 1 of the new match, plan §2.2)."""
        ev = self._dispatching
        if ev is not None and ev.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self._block(ev)
            self.eaten += 1

    def add_layer(self, layer, index: int | None = None) -> None:
        if index is None:
            self.layers.append(layer)
        else:
            self.layers.insert(index, layer)

    def remove_layer(self, layer) -> None:
        if layer in self.layers:
            self.layers.remove(layer)

    def modal_open(self) -> str | None:
        """Name of the open modal layer that has the input, or None (the game has it)."""
        for layer in self.layers:
            if layer.modal and layer.is_open():
                return layer.name
        return None

    def owner_name(self) -> str:
        return self.modal_open() or "game"

    # ---- events ----------------------------------------------------------------------------------
    def dispatch(self, event) -> bool:
        """Give one event to the right layer. Returns True if a layer used or swallowed it."""
        t = event.type
        if t == pygame.KEYUP and event.key in self.blocked_keys:
            self.blocked_keys.discard(event.key)
            return True
        if t == pygame.MOUSEBUTTONUP and event.button in self.blocked_buttons:
            self.blocked_buttons.discard(event.button)
            return True
        if t in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self._unblock_released()
        prev = self._dispatching
        self._dispatching = event
        try:
            for layer in self.layers:
                was_open = layer.is_open()
                if not was_open and not layer.listens_closed:
                    continue
                used = layer.handle_event(event)
                if was_open and not layer.is_open():
                    self._block(event)                 # the input that closed it never reaches anything else
                    self.eaten += 1
                    return True
                if used or (was_open and layer.modal):
                    return True
            return False
        finally:
            self._dispatching = prev

    def _block(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            self.blocked_keys.add(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.blocked_buttons.add(event.button)

    def _unblock_released(self) -> None:
        """A key released while the window had no focus never sends KEYUP: drop blocks not held any more."""
        if not pygame.display.get_init():
            return
        if self.blocked_keys:
            held = pygame.key.get_pressed()
            self.blocked_keys = {k for k in self.blocked_keys if _held(held, k)}
        if self.blocked_buttons:
            buttons = pygame.mouse.get_pressed(5)
            self.blocked_buttons = {b for b in self.blocked_buttons if 1 <= b <= 5 and buttons[b - 1]}

    # ---- polling (for held keys / buttons) -------------------------------------------------------
    def key_held(self, key: int) -> bool:
        if self.modal_open() or key in self.blocked_keys:
            return False
        return _held(pygame.key.get_pressed(), key)

    def any_key_held(self, keys) -> bool:
        return any(self.key_held(k) for k in keys)

    def mouse_held(self, button: int) -> bool:
        if self.modal_open() or button in self.blocked_buttons or not 1 <= button <= 5:
            return False
        return bool(pygame.mouse.get_pressed(5)[button - 1])


def _held(pressed, key: int) -> bool:
    try:
        return bool(pressed[key])
    except IndexError:
        return False
