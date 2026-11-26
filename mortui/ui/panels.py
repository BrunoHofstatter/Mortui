"""Non-pausing side panels: the shared UI layer (doc 10 §1, doc 12 C1, C4).

Left side, vertically centered, the C4 lacquer look (gold border, corner ornaments), a MENU_OPEN_TIME fade-in with a
border glow, a SIDE_PANEL_FADE_OUT fade-out when it closes (walking away, Esc, bought). No dim: the game keeps
running. The panel's state lives in the WORLD (systems/sidepanel.py); this layer only shows it and turns keys and
clicks into the system's plain functions:
- 1 / 2 / 3 / Q select inside the panel (instead of switching weapons), Esc closes (a second Esc: the pause menu),
- - / + and the mouse wheel adjust (Rota Fortunae's bet; slice 23),
- the mouse belongs to the panel: a left click on a row selects it, on the Buy button buys; any other click, the
  right button and the mouse wheel are eaten (no shooting, no weapon switching),
- E is NOT handled here: the E key goes through systems/interact.py like every other E (key-down only).
Movement keys pass through, so the player walks while it is open.

Subclasses give `kind` (the world panel kind they show) and `render_body(world, p, width) -> Surface`, filling
`self.rows` [(rect, index)] and `self.button` (a widgets.Button) in body coordinates.
"""

from __future__ import annotations

import weakref

import pygame

import balance
from mortui import audio
from mortui.systems import sidepanel
from mortui.ui import widgets

audio.register("side_panel_open", "side_panel_close")

_SELECT_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_q: 3,
                pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2}
_ADJUST_KEYS = {pygame.K_MINUS: -1, pygame.K_KP_MINUS: -1, pygame.K_EQUALS: 1, pygame.K_PLUS: 1,
                pygame.K_KP_PLUS: 1}     # Rota Fortunae: the bet (systems/sidepanel.adjust)


class SidePanelLayer:
    name = "side panel"
    modal = False
    listens_closed = False
    kind = ""

    def __init__(self, app, scene):
        self.app = app
        self._scene = weakref.ref(scene)
        self.elapsed = 0.0
        self.was_open = False
        self.rect = pygame.Rect(0, 0, 1, 1)
        self.body_origin = (0, 0)
        self.rows: list[tuple[pygame.Rect, int]] = []
        self.button: widgets.Button | None = None
        self.last: pygame.Surface | None = None       # the last drawn panel (it fades out from this)
        self.fade_left = 0.0
        app.assets.font("title", balance.FONT_SIZE_SIDE_TITLE)
        app.assets.font("ui", balance.FONT_SIZE_SIDE_TEXT)
        app.assets.font("ui", balance.FONT_SIZE_SIDE_PRICE)
        app.assets.font("ui", balance.FONT_SIZE_SIDE_HINT)

    # ---- for subclasses -------------------------------------------------------------------------------
    def render_body(self, world, p, width: int) -> pygame.Surface:
        return pygame.Surface((width, 1), pygame.SRCALPHA)

    def refresh(self, changed: list[str]) -> None:
        pass

    # ---- shared ---------------------------------------------------------------------------------------
    def world(self):
        scene = self._scene() if self._scene is not None else None
        return getattr(scene, "world", None)

    def is_open(self) -> bool:
        w = self.world()
        return w is not None and w.panel.open and w.panel.kind == self.kind and not self.app.clock.paused

    def shown(self) -> bool:
        w = self.world()
        return w is not None and w.panel.open and w.panel.kind == self.kind

    def close(self) -> None:
        """The scene is going away."""
        self._scene = None
        self.app.input.remove_layer(self)

    def open_k(self) -> float:
        return min(1.0, self.elapsed / balance.MENU_OPEN_TIME) if balance.MENU_OPEN_TIME > 0 else 1.0

    def update(self, dt: float) -> None:
        now_open = self.shown()
        if now_open and not self.was_open:
            self.elapsed = 0.0
            self.fade_left = 0.0
            audio.play("side_panel_open")
        elif self.was_open and not now_open:
            self.fade_left = balance.SIDE_PANEL_FADE_OUT
            audio.play("side_panel_close")
        self.was_open = now_open
        if now_open:
            self.elapsed += dt
            if self.button is not None:
                self.button.update_hover(self._local(self.app.screen.mouse()[1]))
        elif self.fade_left > 0:
            self.fade_left = max(0.0, self.fade_left - dt)

    def _local(self, pos) -> tuple[float, float]:
        return pos[0] - self.body_origin[0], pos[1] - self.body_origin[1]

    def handle_event(self, event) -> bool:
        if not self.is_open():
            return False
        world = self.world()
        p = world.player
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                sidepanel.close(world, "Esc")
                return True
            idx = _SELECT_KEYS.get(event.key)
            if idx is not None:
                sidepanel.select(world, p, idx)
                return True
            step = _ADJUST_KEYS.get(event.key)
            if step is not None and sidepanel.adjust(world, p, step):
                return True
            return False                                  # WASD, Shift, E (systems/interact.py), F...
        if event.type == pygame.MOUSEWHEEL:
            if event.y:
                sidepanel.adjust(world, p, 1 if event.y > 0 else -1)     # the Rota bet; elsewhere nothing
            return True                                   # no weapon switching
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 2:
                return False                              # test mode: inspect / teleport
            if event.button != 1:
                return True
            local = self._local(self.app.screen.to_internal(event.pos))
            if self.button is not None and self.button.hit(local):
                sidepanel.confirm(world, p)
                return True
            for rect, index in self.rows:
                if rect.collidepoint(local):
                    if sidepanel.select(world, p, index) is not None:
                        audio.play("ui_click")
                    return True
            return True                                   # the mouse belongs to the panel: no shot
        return False

    def draw(self, target: pygame.Surface) -> None:
        world = self.world()
        if world is None:
            return
        if self.shown():
            if not self.was_open:
                self.update(0.0)
            p = world.player
            pad = balance.SIDE_PANEL_PAD
            width = balance.SIDE_PANEL_W
            body = self.render_body(world, p, width - 2 * pad)
            h = body.get_height() + 2 * pad
            sh = target.get_height()
            self.rect = pygame.Rect(balance.SIDE_PANEL_LEFT, max(0, (sh - h) // 2), width, h)
            self.body_origin = (self.rect.x + pad, self.rect.y + pad)
            surf = pygame.Surface(self.rect.size, pygame.SRCALPHA)
            k = self.open_k()
            widgets.draw_panel(surf, surf.get_rect(), open_k=k)
            surf.blit(body, (pad, pad))
            if k < 1.0:
                surf.set_alpha(round(255 * k))
            self.last = surf
            target.blit(surf, self.rect.topleft)
        elif self.fade_left > 0 and self.last is not None:
            self.last.set_alpha(round(255 * self.fade_left / balance.SIDE_PANEL_FADE_OUT))
            target.blit(self.last, self.rect.topleft)
