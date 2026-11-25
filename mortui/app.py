"""App: window, main loop, dt cap, scene stack (plan §2.1).

Slice 1 adds the clocks, pause owners, timescale and the input router.
"""

from __future__ import annotations

import time

import pygame

import balance
from mortui.data import texts
from mortui.render.assets import Assets
from mortui.render.screen import Screen


class App:
    def __init__(self, test_mode: bool = False):
        pygame.init()
        self.test_mode = test_mode
        self.screen = Screen(texts.GAME_TITLE)
        self.assets = Assets()
        self.clock = pygame.time.Clock()
        self.scenes: list = []
        self.running = True
        self.frame_count = 0

        from mortui.scenes.match import MatchScene
        self.dev = None
        if test_mode:
            from mortui.devmode.devlayer import DevLayer
            self.dev = DevLayer(self)
            for problem in self.screen.problems:
                self.dev.message(problem, balance.COLOR_DEV_ERROR)
        self.push(MatchScene(self, scenario="sandbox"))

    # ---- scenes ----------------------------------------------------------------------------------
    @property
    def scene(self):
        return self.scenes[-1] if self.scenes else None

    def push(self, scene) -> None:
        self.scenes.append(scene)

    def pop(self):
        scene = self.scenes.pop() if self.scenes else None
        if scene is not None:
            scene.close()
        return scene

    # ---- loop ------------------------------------------------------------------------------------
    def run(self) -> None:
        try:
            self.clock.tick()            # don't count the loading time as the first frame
            while self.running:
                real_dt = self.clock.tick(balance.FPS_CAP) / 1000.0
                self.frame(real_dt)
        finally:
            pygame.quit()                # also on a crash, so the error box isn't hidden behind the window

    def frame(self, real_dt: float) -> None:
        """One frame: events, update (dt capped), draw, present."""
        t0 = time.perf_counter()
        dt = min(real_dt, balance.DT_CAP)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            self.screen.handle_event(event)
            if self.dev is not None and self.dev.handle_event(event):
                continue
            if self.scene is not None:
                self.scene.handle_event(event)
        if self.scene is not None:
            self.scene.update(dt)
            self.scene.draw(self.screen.surface)
        work = time.perf_counter() - t0
        if self.dev is not None:
            self.dev.frame_stats(real_dt, work)
            self.dev.draw(self.screen.surface)
        self.screen.present()
        self.frame_count += 1
