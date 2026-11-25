"""Match scene. Slice 0: the sandbox map with a free camera (WASD / arrows, Shift = faster).

Later slices add the World (player, creatures, rounds...), the HUD and the camera follow.
"""

from __future__ import annotations

import pygame

import balance
from mortui.core import loader, paths
from mortui.data import texts
from mortui.mapdata import MapData
from mortui.render.camera import Camera
from mortui.render.renderer import Renderer
from mortui.scenes.base import Scene
from mortui.world.mapstate import MapState

_LEFT = (pygame.K_a, pygame.K_LEFT)
_RIGHT = (pygame.K_d, pygame.K_RIGHT)
_UP = (pygame.K_w, pygame.K_UP)
_DOWN = (pygame.K_s, pygame.K_DOWN)


class MatchScene(Scene):
    def __init__(self, app, scenario: str = "sandbox"):
        super().__init__(app)
        self.scenario = scenario
        self.map_data = MapData.load(paths.map_base(balance.MAP_NAME))
        self.state = MapState(self.map_data)
        self.renderer = Renderer(self.state, app.assets)
        px = balance.TILE_PX
        self.camera = Camera(self.state.width * px, self.state.height * px)
        start = self.state.player_start()
        if start is not None:
            cx, cy = start.center
            self.camera.center_on(cx * px, cy * px)
        app.assets.font("title", balance.FONT_SIZE_TITLE)   # load now, not on the first frame
        loader.add_refresh_hook(self._on_reload)

    def _on_reload(self, changed: list[str]) -> None:
        """F5: values this scene copied at creation."""
        self.renderer.refresh(changed)

    def close(self) -> None:
        loader.remove_refresh_hook(self._on_reload)

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        dx = any(keys[k] for k in _RIGHT) - any(keys[k] for k in _LEFT)
        dy = any(keys[k] for k in _DOWN) - any(keys[k] for k in _UP)
        if dx or dy:
            speed = balance.CAMERA_FREE_SPEED * balance.TILE_PX
            if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
                speed *= balance.CAMERA_FREE_FAST_MULT
            if dx and dy:
                speed *= 0.7071067811865476   # same speed on diagonals
            self.camera.move(dx * speed * dt, dy * speed * dt)

    def draw(self, target: pygame.Surface) -> None:
        self.renderer.draw(target, self.camera)
        # Placeholder title until the HUD / start screen exist (slice 9). Shows the title font works.
        title = self.app.assets.text("title", balance.FONT_SIZE_TITLE, texts.GAME_TITLE, balance.COLOR_TITLE_TEXT)
        target.blit(title, (balance.DEV_TEXT_MARGIN * 2, balance.DEV_TEXT_MARGIN))

    def debug_info(self) -> dict:
        cx, cy = self.camera.center
        px = balance.TILE_PX
        tx, ty = int(cx // px), int(cy // px)
        rooms = self.state.rooms_at(tx, ty)
        return {
            "scenario": self.scenario,
            "camera tile": f"{tx},{ty}",
            "tile": self.state.kind_name(tx, ty),
            "room": ",".join(self.map_data.room_name(r) for r in rooms) or "-",
            "chunks": f"{self.renderer.chunks_drawn}/{len(self.renderer.chunks.chunks)}",
        }
