"""The dev layer (test mode only). Slice 0: watermark, FPS / frame time, F5 balance reload with messages.

Slice 1 adds the console and the event log; this layer then shows reload results there too.
"""

from __future__ import annotations

import time

import pygame

import balance
from mortui.core import loader


class DevLayer:
    def __init__(self, app):
        self.app = app
        self.messages: list[tuple[str, tuple, float]] = []   # (text, color, real time it ends)
        self.fps = 0.0
        self.work_ms = 0.0
        app.assets.font("ui", balance.FONT_SIZE_DEV)        # load now, not on the first frame

    # ---- input -----------------------------------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F5:
            self.reload_balance()
            return True
        return False

    def reload_balance(self) -> loader.ReloadResult:
        result = loader.reload_balance()
        n = balance.DEV_RELOAD_SHOW_NAMES

        def names(items):
            return ", ".join(items[:n]) + (" ..." if len(items) > n else "")

        if not result.ok:
            self.message(f"F5 refused, old values kept. {result.error}", balance.COLOR_DEV_ERROR)
        else:
            applied = [k for k in result.changed if k not in result.restart]
            if applied:
                self.message(f"balance reloaded: {len(applied)} changed ({names(applied)})", balance.COLOR_DEV_OK)
            elif not result.restart:
                self.message("balance reloaded: nothing changed", balance.COLOR_DEV_OK)
            if result.needs_map:
                self.message(f"baked into the map, shows after a restart: {names(result.needs_map)}",
                             balance.COLOR_DEV_TEXT)
            if result.restart:
                self.message(f"needs a restart, old value kept: {names(result.restart)}", balance.COLOR_DEV_ERROR)
            if result.error:
                self.message(result.error, balance.COLOR_DEV_ERROR)
        print(f"[dev] reload balance: ok={result.ok} {result.error} changed={result.changed} "
              f"restart={result.restart} needs_map={result.needs_map}")
        return result

    def message(self, text: str, color) -> None:
        self.messages.append((text, tuple(color), time.perf_counter() + balance.DEV_MESSAGE_TIME))

    # ---- per frame -------------------------------------------------------------------------------
    def frame_stats(self, real_dt: float, work_s: float) -> None:
        a = balance.DEV_FPS_SMOOTHING
        if real_dt > 0:
            self.fps = (1 - a) * self.fps + a * (1.0 / real_dt) if self.fps else 1.0 / real_dt
        self.work_ms = (1 - a) * self.work_ms + a * work_s * 1000.0

    def draw(self, target: pygame.Surface) -> None:
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        sw = target.get_width()

        scene = self.app.scene
        scenario = getattr(scene, "scenario", "-")
        mark = assets.text("ui", size, f"TEST · {scenario}", balance.COLOR_DEV_TEXT)
        target.blit(mark, mark.get_rect(midtop=(sw // 2, m // 2)))

        lines = [f"FPS {self.fps:4.0f}  ·  {self.work_ms:4.1f} ms"]
        if scene is not None:
            lines += [f"{k}: {v}" for k, v in scene.debug_info().items()]
        y = m
        for line in lines:
            surf = assets.text("ui", size, line, balance.COLOR_DEV_TEXT)
            target.blit(surf, surf.get_rect(topright=(sw - m, y)))
            y += surf.get_height()

        now = time.perf_counter()
        self.messages = [msg for msg in self.messages if msg[2] > now]
        y = m + mark.get_height() + m
        for text, color, _end in self.messages:
            surf = assets.text("ui", size, text, color)
            box = surf.get_rect(midtop=(sw // 2, y)).inflate(m * 2, m)
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            panel.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
            target.blit(panel, box)
            target.blit(surf, surf.get_rect(center=box.center))
            y += box.height + m // 2
