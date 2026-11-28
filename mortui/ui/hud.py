"""In-match HUD (doc 12 C1, C2, C5). Reads the world, never changes it.

Layout:
- Top-left:     Round numeral (Roman, big title font, #a8323c) + coins under it (gold) + merged coin gains
- Bottom-left:  Hearts (broken chunks for missing quarters, up to 7) + shields right above them (Minecraft-style)
                + perk icons above the shields (slice 20, doc 12 C3): bought order, empty slots as faint dashed rings
- Bottom-right: Weapon boxes (1, 2, 3 if present, Q melee) with icon & key, gold outline on held weapon,
                thin reload bar under holstered reloading guns, plain ammo text next to the boxes (the Laser's
                heat bar, the Saber's battery in kJ instead)
- Cursor:       White-gold dot + ring filling with held gun's reload or melee cooldown (hides system cursor)
- Top-center:   the boss health bar while a boss lives (slice 22, doc 12 C1): its name in the title font above a wide
                bar, ticks at the phase lines (the next one, the HP lock line, taller and silver), a short
                light trail where HP was just lost, a gray rim while she can't be hurt (summon / HP lock)
"""

from __future__ import annotations

import math

import pygame

import balance
from mortui.data import texts
from mortui.systems import economy
from mortui.systems import player as player_sys
from mortui.systems import stats as stats_mod
from mortui.weapons import base as wb
from mortui.weapons import upgrades


def _heart_surface(size: int, quarters: int) -> pygame.Surface:
    """Pre-rendered heart icon (0..4 quarters). Missing quarters look like broken chunks (doc 01 §3, doc 12 C5)."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    s = float(size)
    # 4 jagged chunk polygons that together form a classic heart silhouette:
    # q1: top-left lobe, q2: bottom-left, q3: bottom-right, q4: top-right lobe
    cx, cy = s * 0.50, s * 0.50
    chunks = [
        # Chunk 0 (top-left): fills at quarters >= 1
        [(cx, s * 0.30), (s * 0.36, s * 0.14), (s * 0.16, s * 0.18), (s * 0.08, s * 0.36),
         (s * 0.14, s * 0.53), (s * 0.34, s * 0.47), (cx, s * 0.52)],
        # Chunk 1 (bottom-left): fills at quarters >= 2
        [(s * 0.14, s * 0.53), (s * 0.34, s * 0.47), (cx, s * 0.52), (cx, s * 0.90), (s * 0.25, s * 0.72)],
        # Chunk 2 (bottom-right): fills at quarters >= 3
        [(cx, s * 0.52), (s * 0.66, s * 0.47), (s * 0.86, s * 0.53), (s * 0.75, s * 0.72), (cx, s * 0.90)],
        # Chunk 3 (top-right): fills at quarters >= 4
        [(cx, s * 0.30), (s * 0.64, s * 0.14), (s * 0.84, s * 0.18), (s * 0.92, s * 0.36),
         (s * 0.86, s * 0.53), (s * 0.66, s * 0.47), (cx, s * 0.52)],
    ]
    # Broken-chunk offset outward when missing so each missing piece reads as a cracked/broken shard
    offsets = [(-1.0, -0.8), (-0.8, 0.8), (0.8, 0.8), (1.0, -0.8)]
    for i, poly in enumerate(chunks):
        filled = i < quarters
        if filled:
            pygame.draw.polygon(surf, balance.COLOR_HEART_FULL, poly)
            pygame.draw.polygon(surf, balance.COLOR_OUTLINE, poly, 1)
        else:
            ox, oy = offsets[i]
            shifted = [(x + ox, y + oy) for x, y in poly]
            pygame.draw.polygon(surf, balance.COLOR_HEART_EMPTY, shifted)
            pygame.draw.polygon(surf, balance.COLOR_HEART_CRACK, shifted, 1)
    # Top-left highlight when top-left quarter is present
    if quarters >= 1:
        pygame.draw.circle(surf, balance.COLOR_HEART_HI, (round(s * 0.27), round(s * 0.31)), max(1, round(s * 0.08)))
    # Crisp outer contour over filled quarters
    if quarters == 4:
        full = [(cx, s * 0.30), (s * 0.36, s * 0.14), (s * 0.16, s * 0.18), (s * 0.08, s * 0.36),
                (s * 0.14, s * 0.53), (s * 0.25, s * 0.72), (cx, s * 0.90), (s * 0.75, s * 0.72),
                (s * 0.86, s * 0.53), (s * 0.92, s * 0.36), (s * 0.84, s * 0.18), (s * 0.64, s * 0.14)]
        pygame.draw.polygon(surf, balance.COLOR_HEART_FULL, full)
        pygame.draw.circle(surf, balance.COLOR_HEART_HI, (round(s * 0.27), round(s * 0.31)), max(1, round(s * 0.09)))
        pygame.draw.polygon(surf, balance.COLOR_OUTLINE, full, 1)
    return surf.convert_alpha()


def _shield_surface(size: int, quarters: int) -> pygame.Surface:
    """Pre-rendered armor shield icon (0..4 quarters; 1 defense point = 1/4 shield, doc 01 §4)."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    s = float(size)
    cx = s * 0.50
    chunks = [
        # Top-left
        [(s * 0.14, s * 0.14), (cx, s * 0.08), (cx, s * 0.50), (s * 0.16, s * 0.50)],
        # Bottom-left
        [(s * 0.16, s * 0.50), (cx, s * 0.50), (cx, s * 0.92), (s * 0.24, s * 0.74)],
        # Bottom-right
        [(cx, s * 0.50), (s * 0.84, s * 0.50), (s * 0.76, s * 0.74), (cx, s * 0.92)],
        # Top-right
        [(cx, s * 0.08), (s * 0.86, s * 0.14), (s * 0.84, s * 0.50), (cx, s * 0.50)],
    ]
    for i, poly in enumerate(chunks):
        color = balance.COLOR_SHIELD_FULL if i < quarters else balance.COLOR_SHIELD_EMPTY
        pygame.draw.polygon(surf, color, poly)
        pygame.draw.polygon(surf, balance.COLOR_OUTLINE, poly, 1)
    if quarters >= 1:
        pygame.draw.line(surf, balance.COLOR_SHIELD_HI, (round(s * 0.22), round(s * 0.22)),
                         (round(s * 0.44), round(s * 0.18)), max(1, round(s * 0.07)))
    if quarters == 4:
        full = [(s * 0.14, s * 0.14), (cx, s * 0.08), (s * 0.86, s * 0.14), (s * 0.84, s * 0.50),
                (s * 0.76, s * 0.74), (cx, s * 0.92), (s * 0.24, s * 0.74), (s * 0.16, s * 0.50)]
        pygame.draw.polygon(surf, balance.COLOR_SHIELD_FULL, full)
        pygame.draw.line(surf, balance.COLOR_SHIELD_HI, (round(s * 0.22), round(s * 0.22)),
                         (round(s * 0.46), round(s * 0.17)), max(1, round(s * 0.08)))
        pygame.draw.polygon(surf, balance.COLOR_OUTLINE, full, 1)
    return surf.convert_alpha()


def _dashed_ring(size: int) -> pygame.Surface:
    """An empty perk slot (doc 12 C3): a faint dashed circle outline."""
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    r = size / 2 - 1.5
    c = size / 2
    circ = 2 * math.pi * r
    n = max(4, int(circ / (balance.HUD_PERK_DASH * 2)))
    color = (*balance.COLOR_HUD_PERK_EMPTY, balance.HUD_PERK_EMPTY_ALPHA)
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n
        pygame.draw.line(surf, color, (c + math.cos(a0) * r, c + math.sin(a0) * r),
                         (c + math.cos(a1) * r, c + math.sin(a1) * r), 2)
    return surf.convert_alpha()


def _lerp3(a, b, c, f: float) -> tuple[int, int, int]:
    """a -> b over the first half, b -> c over the second (f 0..1)."""
    if f <= 0.5:
        lo, hi, k = a, b, f * 2
    else:
        lo, hi, k = b, c, (f - 0.5) * 2
    return tuple(round(lo[i] + (hi[i] - lo[i]) * k) for i in range(3))


def _format_gain(amount: float) -> str:
    sign = "+" if amount >= 0 else "-"
    v = abs(amount)
    if abs(v - round(v)) < 0.05:
        return f"{sign}{texts.price(round(v))}"
    return f"{sign}{v:.1f}"


class Hud:
    _ASSET_KEYS = ("HUD_HEART_SIZE", "HUD_SHIELD_SIZE", "HUD_SLOT_SIZE", "COLOR_HUD_BOX_BG", "HUD_BOX_ALPHA",
                   "COLOR_HEART_FULL", "COLOR_HEART_HI", "COLOR_HEART_EMPTY", "COLOR_HEART_CRACK",
                   "COLOR_SHIELD_FULL", "COLOR_SHIELD_HI", "COLOR_SHIELD_EMPTY", "COLOR_OUTLINE",
                   "WEAPONS", "SVG_SCALE", "HUD_PERK_SIZE", "HUD_PERK_DASH", "COLOR_HUD_PERK_EMPTY",
                   "HUD_PERK_EMPTY_ALPHA", "HUD_PERK_RING_WIDTH", "HUD_PERK_DIM_ALPHA",
                   "COLOR_HUD_PERK_RING_BG", "COLOR_HUD_PERK_SHIELD_RING", "PERK_ORDER")

    def __init__(self, app):
        self.app = app
        self.cursor_hidden = None
        self._hearts: list[pygame.Surface] = []
        self._shields: list[pygame.Surface] = []
        self._weapon_icons: dict[str, pygame.Surface] = {}
        self._slot_bg: pygame.Surface | None = None
        # Merged coin popup state (doc 12 C2: added up over COIN_POPUP_MERGE_TIME)
        self._popup_amount = 0.0
        self._popup_time = -999.0
        self._popup_kind = ""              # "gain" | "loss"
        self._boss_trail: tuple[int, float, float] | None = None    # (boss id, shown HP, game time) look only
        app.assets.font("title", balance.FONT_SIZE_ROUND)
        app.assets.font("ui", balance.FONT_SIZE_COINS)
        app.assets.font("ui", balance.FONT_SIZE_COIN_GAIN)
        app.assets.font("ui", balance.FONT_SIZE_AMMO)
        app.assets.font("ui", balance.FONT_SIZE_OVERHEAT)
        app.assets.font("ui", balance.HUD_SLOT_KEY_FONT_SIZE)
        app.assets.font("title", balance.FONT_SIZE_BOSS_NAME)
        self.load()
        app.events.subscribe(self._on_coins, kinds=("coins",))

    def load(self) -> None:
        self._hearts = [_heart_surface(balance.HUD_HEART_SIZE, q) for q in range(5)]
        self._shields = [_shield_surface(balance.HUD_SHIELD_SIZE, q) for q in range(5)]
        bw, bh = balance.HUD_SLOT_SIZE
        self._slot_bg = pygame.Surface((bw, bh), pygame.SRCALPHA)
        self._slot_bg.fill((*balance.COLOR_HUD_BOX_BG, balance.HUD_BOX_ALPHA))
        iw, ih = max(8, bw - 14), max(8, bh - 14)
        self._weapon_icons = {key: self.app.assets.image(f"{key}_icon", (iw, ih)) for key in balance.WEAPONS}
        ps = balance.HUD_PERK_SIZE
        self._perk_icons = {key: self.app.assets.image(f"perk_{key}", (ps, ps)) for key in balance.PERK_ORDER}
        self._perk_empty = _dashed_ring(ps)

    def refresh(self, changed: list[str]) -> None:
        if any(k in changed for k in self._ASSET_KEYS):
            self.load()

    def _on_coins(self, ev) -> None:
        reason = ev.data.get("reason", "")
        if reason == "dev":
            return
        amount = float(ev.data.get("amount", 0.0))
        if abs(amount) < 1e-9:
            return
        now = ev.time
        kind = "gain" if amount > 0 else "loss"
        if self._popup_kind == kind and now - self._popup_time <= balance.COIN_POPUP_MERGE_TIME:
            self._popup_amount += amount
            self._popup_time = now
        else:
            self._popup_kind = kind
            self._popup_amount = amount
            self._popup_time = now

    def set_cursor(self, show_system: bool) -> None:
        """The crosshair replaces the system cursor; menus show it again."""
        hide = not show_system
        if hide != self.cursor_hidden:
            pygame.mouse.set_visible(not hide)
            self.cursor_hidden = hide

    def close(self) -> None:
        self.app.events.unsubscribe(self._on_coins)
        self.set_cursor(True)

    def draw(self, target: pygame.Surface, world, menu_open: bool) -> None:
        self.set_cursor(menu_open)
        p = world.player
        if p is None or p.weapons is None:
            return
        self._top_left(target, world)
        self._boss_bar(target, world)
        self._bottom_left(target, world, p)
        self._bottom_right(target, world, p)
        if not menu_open and not p.dead:
            _window, mouse = self.app.screen.mouse()
            self._crosshair(target, mouse, wb.ring_progress(world, p), wb.pulse_charge_info(world, p), world.time)

    # ---- top-left: round Roman numeral + coins + merged gains ------------------------------------
    def _top_left(self, target: pygame.Surface, world) -> None:
        assets = self.app.assets
        m = balance.HUD_MARGIN
        x, y = m, m
        r = stats_mod.display_round(world)
        if r > 0:
            rom = texts.roman(r)
            shadow = assets.text("title", balance.FONT_SIZE_ROUND, rom, balance.COLOR_OUTLINE)
            surf = assets.text("title", balance.FONT_SIZE_ROUND, rom, balance.COLOR_ROUND_TEXT)
            target.blit(shadow, (x + 2, y + 2))
            target.blit(surf, (x, y))
            y += surf.get_height() + 2

        # Coins balance
        shown_coins = economy.shown(world.wallet.coins)
        cr = balance.COIN_ICON_RADIUS
        coin_text = texts.price(shown_coins)
        c_shadow = assets.text("ui", balance.FONT_SIZE_COINS, coin_text, balance.COLOR_OUTLINE)
        c_surf = assets.text("ui", balance.FONT_SIZE_COINS, coin_text, balance.COLOR_COINS)
        cy = y + c_surf.get_height() // 2
        pygame.draw.circle(target, balance.COLOR_COINS, (x + cr, cy), cr)
        pygame.draw.circle(target, balance.COLOR_OUTLINE, (x + cr, cy), cr, 1)
        tx = x + cr * 2 + 8
        target.blit(c_shadow, (tx + 1, y + 1))
        target.blit(c_surf, (tx, y))

        # Merged coin gain / loss popup next to coins
        if self._popup_kind and abs(self._popup_amount) >= 1e-6:
            age = world.time - self._popup_time
            total_life = balance.COIN_POPUP_HOLD_TIME + balance.COIN_POPUP_FADE_TIME
            if 0.0 <= age < total_life:
                alpha = 1.0
                if age > balance.COIN_POPUP_HOLD_TIME:
                    alpha = max(0.0, 1.0 - (age - balance.COIN_POPUP_HOLD_TIME) / balance.COIN_POPUP_FADE_TIME)
                color = balance.COLOR_COIN_GAIN if self._popup_kind == "gain" else balance.COLOR_COIN_LOSS
                g_surf = assets.text("ui", balance.FONT_SIZE_COIN_GAIN, _format_gain(self._popup_amount), color)
                if alpha < 1.0:
                    g_surf = g_surf.copy()
                    g_surf.set_alpha(round(255 * alpha))
                gx = tx + c_surf.get_width() + 10
                gy = cy - g_surf.get_height() // 2
                target.blit(g_surf, (gx, gy))

    # ---- top-center: the boss health bar (doc 12 C1) ----------------------------------------------
    def _boss_bar(self, target: pygame.Surface, world) -> None:
        from mortui.systems import boss as boss_sys
        q = boss_sys.queen(world)
        if q is None:
            self._boss_trail = None
            return
        now = world.time
        hp = max(0.0, q.hp)
        frac = hp / q.max_hp if q.max_hp else 0.0
        trail = self._boss_trail
        if trail is None or trail[0] != q.id:
            shown = hp
        else:
            k = min(1.0, max(0.0, (now - trail[2]) / balance.BOSS_BAR_TRAIL_TIME))
            shown = max(hp, trail[1] + (hp - trail[1]) * k)
        self._boss_trail = (q.id, shown, now)
        bw, bh = balance.BOSS_BAR_SIZE
        sw = target.get_width()
        x, y = sw // 2 - bw // 2, balance.BOSS_BAR_Y
        name = texts.BOSS_NAMES.get(q.key, q.key)
        assets = self.app.assets
        shadow = assets.text("title", balance.FONT_SIZE_BOSS_NAME, name, balance.COLOR_OUTLINE)
        surf = assets.text("title", balance.FONT_SIZE_BOSS_NAME, name, balance.COLOR_BOSS_NAME)
        r = surf.get_rect(midbottom=(sw // 2, y - 2))
        target.blit(shadow, r.move(2, 2))
        target.blit(surf, r)
        bg = pygame.Surface((bw, bh), pygame.SRCALPHA)
        bg.fill((*balance.COLOR_BOSS_BAR_BG, balance.BOSS_BAR_ALPHA))
        target.blit(bg, (x, y))
        line = q.line() if not q.dead else 0.0
        tw = round(bw * shown / q.max_hp) if q.max_hp else 0
        if tw > 0:
            pygame.draw.rect(target, balance.COLOR_BOSS_BAR_TRAIL, (x, y, tw, bh))
        fw = round(bw * frac)
        if fw > 0:
            pygame.draw.rect(target, balance.COLOR_BOSS_BAR, (x, y, fw, bh))
        for f in q.bstats["phases"][1:]:
            tx = x + round(bw * f)
            nxt = line > 0 and abs(q.max_hp * f - line) < 1e-6        # the HP lock line: she can't drop below it yet
            color = balance.COLOR_BOSS_BAR_LOCK if nxt else balance.COLOR_BOSS_BAR_TICK
            pygame.draw.line(target, color, (tx, y - (5 if nxt else 2)), (tx, y + bh + (4 if nxt else 1)), 3 if nxt else 2)
        locked = not q.dead and (q.invulnerable(now) or 0 <= now - q.locked_at < balance.HP_LOCK_FLASH_TIME)
        rim = balance.COLOR_HP_LOCK if locked else balance.COLOR_OUTLINE
        pygame.draw.rect(target, rim, (x - 1, y - 1, bw + 2, bh + 2), 2)

    # ---- bottom-left: hearts (blink at low HP, doc 12 C2) + shields above (Minecraft-style) ------
    def _bottom_left(self, target: pygame.Surface, world, p) -> None:
        m = balance.HUD_MARGIN
        sh = target.get_height()
        hs = balance.HUD_HEART_SIZE
        hg = balance.HUD_HEART_GAP
        max_hearts = min(balance.HUD_MAX_HEARTS, max(1, math.ceil(p.max_hp / 4)))
        quarters = player_sys.display_quarters(p.hp)
        hy = sh - m - hs
        heart_alpha = 255
        if not p.dead and p.hp <= balance.LOW_HP_THRESHOLD:
            phase = 0.5 + 0.5 * math.cos(world.time * 2.0 * math.pi / balance.LOW_HP_BLINK_PERIOD)
            lo = balance.LOW_HP_BLINK_MIN_ALPHA
            heart_alpha = round(lo + (255 - lo) * phase)
        blits = []
        if heart_alpha >= 255:
            for i in range(max_hearts):
                q = max(0, min(4, quarters - i * 4))
                blits.append((self._hearts[q], (m + i * (hs + hg), hy)))
        else:
            for i in range(max_hearts):
                q = max(0, min(4, quarters - i * 4))
                surf = self._hearts[q]
                surf.set_alpha(heart_alpha)
                target.blit(surf, (m + i * (hs + hg), hy))
                surf.set_alpha(None)

        defn = player_sys.defense(p)
        if defn > 0:
            ss = balance.HUD_SHIELD_SIZE
            sg = balance.HUD_SHIELD_GAP
            sy = hy - balance.HUD_ROW_GAP - ss
            for i in range(balance.HUD_MAX_SHIELDS):
                q = max(0, min(4, defn - i * 4))
                blits.append((self._shields[q], (m + i * (ss + sg), sy)))
        top = hy
        if defn > 0:
            top = hy - balance.HUD_ROW_GAP - balance.HUD_SHIELD_SIZE
        from mortui.systems import perks
        ps, pg = balance.HUD_PERK_SIZE, balance.HUD_PERK_GAP
        py = top - balance.HUD_ROW_GAP - ps
        owned = perks.owned(p)
        now = world.time
        ring_draws: list[tuple[int, int, float | None, float, tuple]] = []
        for i in range(max(perks.slots(p), len(owned))):
            px_x = m + i * (ps + pg)
            if i < len(owned):
                pkey = owned[i]
                icon = self._perk_icons.get(pkey)
                if icon is None:
                    continue
                if pkey == "energy_shield":
                    prog = perks.shield_recharge_progress(p, now)
                    if prog is not None:
                        if blits:
                            target.fblits(blits)
                            blits.clear()
                        icon.set_alpha(balance.HUD_PERK_DIM_ALPHA)
                        target.blit(icon, (px_x, py))
                        icon.set_alpha(255)
                        ring_draws.append((px_x, py, prog, 0.0, balance.COLOR_HUD_PERK_SHIELD_RING))
                    else:
                        blits.append((icon, (px_x, py)))
                        age = now - p.shield_recharged_at
                        if 0.0 <= age < balance.PLAYER_SHIELD_RING_TIME:
                            ring_draws.append((px_x, py, None, 1.0 - age / balance.PLAYER_SHIELD_RING_TIME,
                                               balance.COLOR_HUD_PERK_SHIELD_RING))
                elif pkey == "bob_the_builder":
                    prog = perks.bob_cooldown_progress(p, now)
                    if prog is not None:
                        if blits:
                            target.fblits(blits)
                            blits.clear()
                        icon.set_alpha(balance.HUD_PERK_DIM_ALPHA)
                        target.blit(icon, (px_x, py))
                        icon.set_alpha(255)
                        ring_draws.append((px_x, py, prog, 0.0, balance.COLOR_HUD_PERK_BOB_RING))
                    else:
                        blits.append((icon, (px_x, py)))
                        age = now - p.bob_recharged_at
                        if 0.0 <= age < balance.BOB_READY_RING_TIME:
                            ring_draws.append((px_x, py, None, 1.0 - age / balance.BOB_READY_RING_TIME,
                                               balance.COLOR_HUD_PERK_BOB_RING))
                else:
                    blits.append((icon, (px_x, py)))
            elif self._perk_empty is not None:
                blits.append((self._perk_empty, (px_x, py)))
        if blits:
            target.fblits(blits)
        rw = balance.HUD_PERK_RING_WIDTH
        for rx, ry, prog, flash, rcol in ring_draws:
            cx, cy = rx + ps // 2, ry + ps // 2
            rad = ps // 2 + 2
            rect = pygame.Rect(cx - rad, cy - rad, rad * 2, rad * 2)
            if prog is not None:
                pygame.draw.circle(target, balance.COLOR_HUD_PERK_RING_BG, (cx, cy), rad, rw)
                if prog > 0.0:
                    end = math.pi / 2
                    start = end - 2 * math.pi * prog
                    pygame.draw.arc(target, rcol, rect, start, end, rw)
            elif flash > 0.0:
                col = tuple(min(255, round(c + (255 - c) * 0.45 * flash)) for c in rcol)
                pygame.draw.circle(target, col, (cx, cy), rad + round(3 * (1.0 - flash)), max(1, round(rw * flash)))

    # ---- bottom-right: weapon boxes + holstered reload bar + ammo text ---------------------------
    def _bottom_right(self, target: pygame.Surface, world, p) -> None:
        lo = p.weapons
        assets = self.app.assets
        sw, sh = target.get_size()
        m = balance.HUD_MARGIN
        bw, bh = balance.HUD_SLOT_SIZE
        gap = balance.HUD_SLOT_GAP
        bar_h = balance.HUD_RELOAD_BAR_H
        now = world.time

        entries: list[tuple[str, object, bool, float | None]] = []
        for i, gun in enumerate(lo.slots):
            held = lo.held == i
            prog = None
            if gun is not None and gun.reloading and not held:
                total = gun.reload_end - gun.reload_start
                prog = min(1.0, max(0.0, (now - gun.reload_start) / total)) if total > 0 else 1.0
            entries.append((str(i + 1), gun, held, prog))
        entries.append((texts.HUD_MELEE_KEY, lo.melee, lo.held == wb.MELEE, None))
        stab = wb.stab_progress(world, p)            # Knife U3: the stab recharging (a red bar under the Q box)

        total_w = len(entries) * bw + max(0, len(entries) - 1) * gap
        x0 = sw - m - total_w
        y0 = sh - m - bh - bar_h - 3
        for idx, (key_lbl, w, held, holstered_prog) in enumerate(entries):
            bx = x0 + idx * (bw + gap)
            rect = pygame.Rect(bx, y0, bw, bh)
            target.blit(self._slot_bg, rect.topleft)
            border = balance.COLOR_HUD_BOX_ACTIVE if held else balance.COLOR_HUD_BOX_BORDER
            pygame.draw.rect(target, border, rect, balance.HUD_SLOT_BORDER_PX if held else 1)
            if w is not None:
                icon = self._weapon_icons.get(w.key)
                if icon is not None:
                    dim = False
                    if isinstance(w, wb.Gun) and w.key == "boomerang":
                        from mortui.weapons import boomerang as bm_mod
                        dim = bm_mod.active_for(world, w) is not None
                    if dim:
                        icon.set_alpha(balance.BOOMERANG_HUD_DIM_ALPHA)
                        target.blit(icon, icon.get_rect(center=(rect.centerx + 3, rect.centery + 2)))
                        icon.set_alpha(255)
                    else:
                        target.blit(icon, icon.get_rect(center=(rect.centerx + 3, rect.centery + 2)))
            kcolor = balance.COLOR_HUD_BOX_ACTIVE if held else balance.COLOR_MENU_MUTED
            ksurf = assets.text("ui", balance.HUD_SLOT_KEY_FONT_SIZE, key_lbl, kcolor)
            target.blit(ksurf, (rect.left + 4, rect.top + 2))
            if w is not None and upgrades.max_level(w.key):
                self._upgrade_pips(target, rect, w)
            bar_color = balance.COLOR_HUD_RELOAD_BAR
            if w is lo.melee and stab is not None:
                holstered_prog, bar_color = stab, balance.COLOR_HUD_STAB_BAR
            if holstered_prog is not None:
                bar_rect = pygame.Rect(rect.left, rect.bottom + 3, rect.w, bar_h)
                pygame.draw.rect(target, balance.COLOR_HUD_RELOAD_BG, bar_rect)
                fill_w = round(rect.w * holstered_prog)
                if fill_w > 0:
                    pygame.draw.rect(target, bar_color, (bar_rect.left, bar_rect.top, fill_w, bar_h))

        # Ammo next to the weapon boxes (doc 12 C1, C5): plain text "6 / 48" (no red warnings), the Laser's heat
        # bar, Tech Charge count + blinking amber dots per placed charge, Boomerang no number, Saber battery in kJ.
        w = lo.held_weapon()
        right, mid_y = x0 - 14, y0 + bh // 2
        if isinstance(w, wb.Gun) and w.heat is not None:
            self._heat_bar(target, world, w, right, mid_y)
        elif isinstance(w, wb.Gun):
            mode = wb.wstats(w).get("ammo", "mag")
            if mode == "charges":
                from mortui.weapons import tech_charge as c4_mod
                placed = c4_mod.active_for(world, w)
                self._ammo_text(target, str(w.reserve), balance.COLOR_AMMO_TEXT, right, mid_y)
                if placed:
                    # Small blinking amber dot per placed charge (left of the count, doc 12 C5)
                    num_w = assets.text("ui", balance.FONT_SIZE_AMMO, str(w.reserve), balance.COLOR_AMMO_TEXT).get_width()
                    dot_r = balance.HUD_C4_DOT_PX
                    dot_gap = balance.HUD_C4_DOT_GAP
                    base_x = right - num_w - 14
                    for idx, ch in enumerate(placed):
                        dx = base_x - idx * dot_gap
                        fast = ch.double_blast and ch.blasts_left == 1
                        period = balance.C4_BLINK_FAST_PERIOD if fast else balance.C4_BLINK_PERIOD
                        lit = ch.state == "landed" and ((now % period) / period) < 0.55
                        pygame.draw.circle(target, balance.COLOR_OUTLINE, (dx, mid_y), dot_r + 2)
                        col = balance.COLOR_C4_AMBER if lit else (120, 82, 24)
                        pygame.draw.circle(target, col, (dx, mid_y), dot_r)
                        if lit:
                            pygame.draw.circle(target, balance.COLOR_C4_AMBER_CORE, (dx - 1, mid_y - 1), max(1, dot_r // 2))
            elif mode == "none":
                pass                                      # Boomerang: no ammo number (doc 12 C5)
            else:
                self._ammo_text(target, f"{w.mag} / {w.reserve}", balance.COLOR_AMMO_TEXT, right, mid_y)
        elif isinstance(w, wb.MeleeWeapon) and w.battery is not None:
            text = texts.HUD_BATTERY_EMPTY if w.hilt() else texts.HUD_BATTERY.format(kj=w.battery)
            color = balance.COLOR_SABER_LOW if w.battery <= balance.SABER_LOW_KJ else balance.COLOR_AMMO_TEXT
            self._ammo_text(target, text, color, right, mid_y)

    def _upgrade_pips(self, target, rect: pygame.Rect, w) -> None:
        """The weapon's upgrade level: one small pip per upgrade (gold = bought), bottom-right inside its box."""
        n = upgrades.max_level(w.key)
        s, g = balance.HUD_UPGRADE_PIP_PX, balance.HUD_UPGRADE_PIP_GAP
        x = rect.right - 4 - n * s - (n - 1) * g
        y = rect.bottom - 4 - s
        for i in range(n):
            color = balance.COLOR_HUD_UPGRADE_PIP if i < w.level else balance.COLOR_HUD_UPGRADE_PIP_EMPTY
            pygame.draw.rect(target, color, (x + i * (s + g), y, s, s))

    def _ammo_text(self, target, text: str, color, right: int, mid_y: int) -> None:
        assets = self.app.assets
        shadow = assets.text("ui", balance.FONT_SIZE_AMMO, text, balance.COLOR_OUTLINE)
        surf = assets.text("ui", balance.FONT_SIZE_AMMO, text, color)
        ar = surf.get_rect(midright=(right, mid_y))
        target.blit(shadow, ar.move(1, 1))
        target.blit(surf, ar)

    def _heat_bar(self, target, world, gun, right: int, mid_y: int) -> None:
        """One segment per shot of the bar, white -> orange -> red as it fills; on overheat the whole bar flashes
        red with OVERHEAT above it while it drains (doc 12 C5)."""
        st = wb.wstats(gun)                               # heat shots grow with the upgrades (7 -> 10)
        n = st["heat_shots"]
        sw, sh = balance.HUD_HEAT_SEGMENT
        gap = balance.HUD_HEAT_GAP
        width = n * sw + (n - 1) * gap
        x = right - width
        y = mid_y - sh // 2
        now = world.time
        locked = gun.heat.locked(now)
        heat = gun.heat.heat
        flash_on = locked and int(now / balance.HUD_OVERHEAT_BLINK) % 2 == 0
        for i in range(n):
            rect = pygame.Rect(x + i * (sw + gap), y, sw, sh)
            pygame.draw.rect(target, balance.COLOR_HEAT_EMPTY, rect)
            fill = min(1.0, max(0.0, heat - i))           # this segment's share of the heat (0..1)
            if fill > 0:
                if locked:
                    color = balance.COLOR_HEAT_OVERHEAT if flash_on else balance.COLOR_HEAT_HOT
                else:
                    f = i / max(1, n - 1)
                    color = _lerp3(balance.COLOR_HEAT_COOL, balance.COLOR_HEAT_WARM, balance.COLOR_HEAT_HOT, f)
                h = max(1, round(sh * fill))
                pygame.draw.rect(target, color, (rect.left, rect.bottom - h, sw, h))
            pygame.draw.rect(target, balance.COLOR_OUTLINE, rect, 1)
        if locked:
            color = balance.COLOR_HEAT_OVERHEAT if flash_on else balance.COLOR_HEAT_HOT
            surf = self.app.assets.text("ui", balance.FONT_SIZE_OVERHEAT, texts.HUD_OVERHEAT, color)
            target.blit(surf, surf.get_rect(midbottom=(x + width // 2, y - 3)))

    # ---- crosshair (doc 12 C2 + Pulse Cannon U2/U3 2-stage charge ring) --------------------------
    def _crosshair(self, target, pos, progress: float | None, charge=None, now: float = 0.0) -> None:
        x, y = round(pos[0]), round(pos[1])
        r = balance.CROSSHAIR_RING_PX
        width = balance.CROSSHAIR_RING_WIDTH
        color = balance.COLOR_CROSSHAIR
        rect = pygame.Rect(x - r, y - r, 2 * r, 2 * r)
        if progress is None:
            pygame.draw.circle(target, color, (x, y), r, width)
        else:
            pygame.draw.circle(target, balance.COLOR_CROSSHAIR_RING_BG, (x, y), r, width)
            if progress > 0:
                end = math.pi / 2
                start = end - 2 * math.pi * progress
                pygame.draw.arc(target, color, rect, start, end, width)
        # Pulse Cannon U2/U3 charge gauge around the crosshair: 2 clear half-ring stages (0 -> Stage 1 -> Stage 2)
        if charge is not None and progress is None:
            held, stage, _frac = charge
            t1, t2 = balance.PULSE_CHARGE_STAGES[0][0], balance.PULSE_CHARGE_STAGES[1][0]
            s1 = min(1.0, held / t1) if t1 > 0 else 1.0
            s2 = min(1.0, max(0.0, (held - t1) / max(1e-6, t2 - t1)))
            cr = r + 5
            crect = pygame.Rect(x - cr, y - cr, 2 * cr, 2 * cr)
            cw = balance.PULSE_CROSSHAIR_WIDTH
            gap = math.radians(balance.PULSE_CROSSHAIR_GAP_DEG)
            # Two semicircular segments: right half (Stage 1: top -> bottom clockwise) & left half (Stage 2: bottom -> top)
            pulse_hi = stage >= 2 and int(now * 14.0) % 2 == 0
            # Background tracks
            a1_top, a1_bot = math.pi / 2 - gap / 2, -math.pi / 2 + gap / 2
            a2_bot, a2_top = -math.pi / 2 - gap / 2, -3 * math.pi / 2 + gap / 2
            pygame.draw.arc(target, balance.COLOR_CROSSHAIR_RING_BG, crect, a1_bot, a1_top, cw)
            pygame.draw.arc(target, balance.COLOR_CROSSHAIR_RING_BG, crect, a2_top, a2_bot, cw)
            if s1 > 0:
                span1 = a1_top - a1_bot
                c1 = balance.COLOR_PULSE_CHARGE_MAX if (stage >= 1 and (stage < 2 or pulse_hi)) else balance.COLOR_PULSE_CHARGE
                pygame.draw.arc(target, c1, crect, a1_top - span1 * s1, a1_top, cw)
            if s2 > 0:
                span2 = a2_bot - a2_top
                c2 = balance.COLOR_PULSE_CHARGE_MAX if pulse_hi else balance.COLOR_PULSE_CHARGE
                pygame.draw.arc(target, c2, crect, a2_bot - span2 * s2, a2_bot, cw)
            # Two crisp stage pips directly under the crosshair so stage 0 / 1 / 2 is readable at a glance
            py_pip = y + cr + 5
            for idx, dx_pip in enumerate((-4, 4), 1):
                lit = stage >= idx
                pcol = balance.COLOR_PULSE_CHARGE_MAX if (lit and (idx == 2 or stage >= 2)) else (
                    balance.COLOR_PULSE_CHARGE if lit else balance.COLOR_CROSSHAIR_RING_BG)
                pygame.draw.circle(target, balance.COLOR_OUTLINE, (x + dx_pip, py_pip), 3)
                pygame.draw.circle(target, pcol, (x + dx_pip, py_pip), 2)
        pygame.draw.circle(target, color, (x, y), balance.CROSSHAIR_DOT_PX)
