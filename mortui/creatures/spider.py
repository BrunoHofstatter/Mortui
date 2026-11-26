"""Spiders (doc 03 §2 Fast, doc 12 B3). Pure module: no pygame.

All three are the basic melee chaser of creatures/base.py (wind-up, dodge rule, cooldown) with their own stats
(balance.ENEMIES): faster than the player's walk (1.2-1.25x), slower than the sprint, so you either stop
shooting and sprint or spend the knife. What each adds:
- Spider: nothing more (ochre-brown, chunky, thick legs, pale cream eyes; render/rigs.SpiderRig).
- Web Spider: drops a cobweb patch every WEB_DROP_INTERVAL while it moves outside its closet
  (systems/status.py): webs slow ONLY the player (WEB_SLOW_FACTOR) and decay after WEB_DURATION.
- Translucent Spider: drawn at TRANSLUCENT_ALPHA (eyes fully visible), with or without power; it flashes
  to full opacity for TRANSLUCENT_FLASH_TIME after taking damage (`visible_alpha`, read by the renderer).
"""

from __future__ import annotations

import math

import balance
from mortui.creatures.base import Creature
from mortui.systems import status


class Spider(Creature):
    family = "spider"


class WebSpider(Spider):
    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.web_moved = 0.0                 # s spent moving since the last patch
        self.webs_dropped = 0

    def update(self, world, dt: float) -> None:
        super().update(world, dt)
        if self.dead or self.barricade is not None or not world.ai_on:
            return
        if math.hypot(self.vx, self.vy) <= balance.CREATURE_KNOCKBACK_STOP:
            return
        self.web_moved += dt
        if self.web_moved >= balance.WEB_DROP_INTERVAL - balance.TIME_EPSILON:
            self.web_moved -= balance.WEB_DROP_INTERVAL
            x, y = status.web_drop_point(self)
            status.drop_web(world, x, y, self.id)
            self.webs_dropped += 1

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        info["webs"] = f"{self.webs_dropped} dropped · next in {max(0.0, balance.WEB_DROP_INTERVAL - self.web_moved):.2f} s of walking"
        return info


class TranslucentSpider(Spider):
    def visible_alpha(self, now: float) -> float:
        """0..1 opacity of the body (the eyes always 1): full for a moment after damage."""
        if 0 <= now - self.last_damage_time < balance.TRANSLUCENT_FLASH_TIME:
            return 1.0
        return balance.TRANSLUCENT_ALPHA

    def __init__(self, cid: int, key: str, x: float, y: float, origin: str = "dev"):
        super().__init__(cid, key, x, y, origin)
        self.last_damage_time = -1e9

    def on_hit(self, world, hit, removed: float) -> None:
        super().on_hit(world, hit, removed)
        if removed > 0 or hit.damage > 0:
            self.last_damage_time = world.time

    def debug_info(self, now: float | None = None) -> dict:
        info = super().debug_info(now)
        if now is not None:
            info["opacity"] = f"{self.visible_alpha(now):.2f}"
        return info
