"""Dev panels (doc 13 §6.3) and the on-screen event log tail (doc 13 §6.4). Test mode only. Read only.

Panels are text blocks on the LEFT side. F4 shows / hides them all; `panel <name> [on|off]` one of them.
Each panel is a function app -> dict (label -> value) or list of lines. Slices add their own panels
(`player`, `weapons`, `round`...) to PANELS (static names, so scenarios can be checked without a game).
The log tail shows the last DEV_LOG_TAIL events under the panels: `log on|off`, `log filter <kinds>`.
"""

from __future__ import annotations

from collections import deque

import pygame

import balance
from mortui.core.commands import ONOFF, REST, Arg, CommandError
from mortui.core.events import KINDS, Event


class Panels:
    def __init__(self, app):
        self.app = app
        self.funcs: dict[str, callable] = {}
        self.on: set[str] = set()
        for name, fn in PANELS.items():
            self.add(name, fn)
        self.all_on = True
        self.log_on = True
        self.log_kinds: set[str] | None = None            # None = every kind
        self.tail: deque[Event] = deque(maxlen=balance.DEV_LOG_TAIL)
        app.events.subscribe(self._on_event)

    def add(self, name: str, fn) -> None:
        self.funcs[name] = fn
        if name in balance.DEV_PANELS_DEFAULT:
            self.on.add(name)

    def _on_event(self, ev: Event) -> None:
        if self.tail.maxlen != balance.DEV_LOG_TAIL:
            self.tail = deque(self.tail, maxlen=balance.DEV_LOG_TAIL)
        if self.log_kinds is None:
            if ev.kind not in balance.DEV_LOG_TAIL_QUIET:
                self.tail.append(ev)
        elif ev.kind in self.log_kinds:
            self.tail.append(ev)

    # ---- drawing ---------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface, top: int) -> None:
        m = balance.DEV_TEXT_MARGIN
        x, y = m, top
        width = balance.DEV_PANEL_WIDTH
        if self.all_on:
            for name in self.funcs:
                if name not in self.on:
                    continue
                try:
                    content = self.funcs[name](self.app)
                except Exception as e:  # noqa: BLE001 - a broken panel must not crash the game
                    content = [f"panel error: {e}"]
                lines = [f"{k}: {v}" for k, v in content.items()] if isinstance(content, dict) else list(content)
                y = self._box(target, x, y, width, name, lines) + m
        if self.log_on and self.tail:
            lines = [ev.short() for ev in self.tail]
            self._box(target, x, y, width * 2, "log", lines, errors=[ev.kind == "error" for ev in self.tail])

    def _box(self, target, x, y, width, title, lines, errors=None) -> int:
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        font = assets.font("ui", size)
        lh = font.get_linesize()
        h = lh * (len(lines) + 1) + m
        panel = pygame.Surface((width, h), pygame.SRCALPHA)
        panel.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(panel, (x, y))
        blits = [(assets.text("ui", size, title, balance.COLOR_DEV_PANEL_TITLE), (x + m, y + m // 2))]
        yy = y + m // 2 + lh
        for i, line in enumerate(lines):
            color = balance.COLOR_DEV_ERROR if errors and errors[i] else balance.COLOR_DEV_LOG
            text = _fit(font, line, width - 2 * m)
            if text:
                blits.append((assets.text("ui", size, text, color), (x + m, yy)))
            yy += lh
        target.fblits(blits)
        return y + h


def _fit(font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def _clock_panel(app) -> dict:
    info = dict(app.clock.debug_info())
    dev = app.dev
    if dev is not None:
        info["frame work"] = f"{dev.work_ms:.1f} ms"
    info["input to"] = app.input.owner_name()
    info["inputs eaten"] = app.input.eaten
    return info


def _match_panel(app) -> dict:
    scene = app.scene
    world = getattr(scene, "world", None)
    if world is None:
        return {"match": "none"}
    sc = getattr(scene, "scenario_info", None)
    info = {"scenario": sc.id if sc else "-", "seed": world.seed, "difficulty": world.difficulty,
            "commands since load": len(app.commands_since_load)}
    ps = world.power
    if ps.switch is not None:
        from mortui.systems import power as power_sys
        info["power"] = (f"{'on' if ps.on else 'off'} · {power_sys.switch_room_name(world)} #{ps.switch} · offer "
                         f"{', '.join(ps.offer or ()) or '-'} · attempts {ps.attempts}/{balance.POWER_ATTEMPTS}"
                         + (" (paid)" if ps.paid else ""))
    cs = getattr(world, "clue", None)
    if cs is not None and cs.clue_id is not None:
        from mortui.systems import clue as clue_sys
        notes = ", ".join(f"#{n.id} {clue_sys.spot_room(world, n.id)} {n.state}" for n in cs.notes.values())
        info["clue"] = (f"{cs.clue_id} ({clue_sys.clue(cs.clue_id)['style']}) · {cs.branch} branch · {notes}"
                        + (" · panel " + ("open" if cs.panel_open else "closed") if cs.taken else "")
                        + (f" · browse {cs.browse + 1}" if cs.browse is not None else ""))
        info["rumor"] = (f"{cs.rumor or 'not shown'} · counter {app.save.get('power_hint_matches')}/"
                         f"{balance.POWER_HINT_MATCHES}")
    ch = world.chest
    if ch.active is not None:
        from mortui.systems import chest
        info["lucky chest"] = (f"#{ch.active} {chest.room_name(world, ch.active)} · uses {ch.uses}/"
                               f"{balance.LUCKY_CHEST_USES_BEFORE_MOVE} · last rolled {ch.last_rolled or '-'}")
    from mortui.systems import perks
    gb = world.perks.golden
    info["golden bag"] = (f"{gb.position()} · {gb.kills} kills, {gb.lucky} lucky, +{gb.paid:g}"
                          + (" · next forced lucky" if gb.force_next else "")
                          + ("" if perks.has(world.player, "golden_bullets") else " · perk not owned"))
    bob_txt = perks.bob_line(world, world.player) if world.player is not None else ""
    if bob_txt:
        info["bob"] = bob_txt
    forced = world.rng.forced_list()
    info["forced results"] = "; ".join(forced) if forced else "-"
    st = getattr(scene, "stats", None)
    if st is not None:
        info["kills"] = f"{st.kills} · favorite {st.favorite_weapon() or '-'}"
    best = app.save.get(f"best_round_{world.difficulty}")
    info["save"] = ("in memory" if app.save.in_memory else "save.json") + f" · best {best}"
    return info


def _player_panel(app) -> dict | list:
    """Doc 13 §6.3 `player` + §13.1 mouse positions."""
    from mortui.systems import combat
    from mortui.systems import player as ps
    scene = app.scene
    world = getattr(scene, "world", None)
    p = getattr(world, "player", None)
    if p is None:
        return ["no player"]
    now = world.time
    info = {"hp": f"{p.hp:.3f} / {p.max_hp:g}  ·  hearts {ps.display_hearts(p.hp):g}" + ("  ·  DEAD" if p.dead else "")}
    if p.dead:
        regen = "-"
    elif p.hp >= p.max_hp:
        regen = "full"
    elif p.last_damage is not None and now < p.last_damage + balance.REGEN_DELAY - balance.TIME_EPSILON:
        regen = f"starts in {p.last_damage + balance.REGEN_DELAY - now:.2f} s"
    else:
        regen = f"next pulse in {max(0.0, p.next_regen - now):.2f} s"
    info["regen"] = regen + (f"  ·  last damage {now - p.last_damage:.2f} s ago" if p.last_damage is not None else "")
    kb = (p.kbx ** 2 + p.kby ** 2) ** 0.5
    info["hit"] = (f"invulnerable {p.invuln_until - now:.2f} s" if p.invulnerable(now) else "not invulnerable") + (
        f"  ·  knockback {kb:.2f} t/s" if kb else "")
    info["state"] = f"{p.state} {p.state_time:.2f} s  ·  speed {p.speed:.2f} t/s  ·  flags {ps.flags(p) or '-'}"
    rooms = ", ".join(ps.room_names_at(world, p.x, p.y)) or "-"
    info["position"] = f"{p.x:.2f}, {p.y:.2f}  ·  {rooms}"
    m = ps.speed_multipliers(p)
    bonus = ", ".join(f"{b[0]} +{b[1]:g}/+{b[2]:g}" for b in m["bonuses"]) or "no bonus"
    info["speed x"] = (f"walk {m['walk']:g} / cap {balance.SPEED_CAP_WALK:g}  ·  sprint {m['sprint']:g} / cap "
                       f"{balance.SPEED_CAP_SPRINT:g}  ·  {bonus}")
    d = ps.defense(p)
    info["defense"] = f"{d} ({combat.reduction(d) * 100:.0f}%)"
    last = p.last_hit
    if last:
        info["last hit"] = (f"{last['source']} pierce {last['pierce']:g} -> {last['reduction'] * 100:.0f}% "
                            f"blocked, final {last['final']:.2f}")
    # statuses: slows (slice 13: webs), unique boosts; poison gets its own row (slice 29) so slows never truncate it
    from mortui.systems import interact, status
    from mortui.weapons import uniques
    parts = []
    slow_txt = status.describe(p, now)
    if slow_txt != "-":
        parts.append(slow_txt)
    if p.on_web:
        parts.append("on a cobweb")
    boost = uniques.describe_player(p, now)
    if boost:
        parts.append(boost)
    info["statuses"] = "  ·  ".join(parts) if parts else "-"
    poison_txt = status.describe_poison(p, now)
    if poison_txt:
        info["poison"] = poison_txt
    info["interact"] = interact.describe(world, p)
    from mortui.systems import perks
    info["perks"] = perks.describe(world, p)
    sh = perks.shield_line(world, p)
    if sh:
        info["energy shield"] = sh
    bt = perks.bob_line(world, p)
    if bt:
        info["bob"] = bt
    info["repair"] = perks.repair_line(p)
    info["side panel"] = world.panel.debug_info(now)
    if p.forced_move is not None or p.forced_aim is not None or p.forced_use:
        info["test"] = " ".join(x for x in ("walk" if p.forced_move else "", "aim" if p.forced_aim else "") if x)
    if p.forced_use:
        info["test"] = (info.get("test", "") + " use").strip()
    (wx, wy), (ix, iy) = app.screen.mouse()
    cam = getattr(scene, "camera", None)
    if cam is not None:
        mx, my = cam.screen_to_world(ix, iy)
        px = balance.TILE_PX
        info["mouse"] = f"win {wx:.0f},{wy:.0f} · screen {ix:.0f},{iy:.0f} · world {mx / px:.2f},{my / px:.2f}"
    return info


def _weapons_panel(app) -> list:
    """Doc 13 §6.3 `weapons`: every owned weapon, held or not, with its timers; the wallet."""
    from mortui.systems import economy
    from mortui.weapons import base as wb
    world = getattr(app.scene, "world", None)
    p = getattr(world, "player", None)
    if p is None or p.weapons is None:
        return ["no player"]
    lo = p.weapons
    now = world.time
    rows = wb.describe(world, p)
    extra = []
    if lo.switching(now):
        extra.append(f"switching {lo.switch_end - now:.2f} s")
    if lo.press_time is not None:
        extra.append(f"click buffered {now - lo.press_time:.2f} s ago")
    if lo.alt_time is not None:
        extra.append(f"right click buffered {now - lo.alt_time:.2f} s ago")
    if lo.infammo:
        extra.append("infammo")
    if lo.forced_trigger:
        extra.append(f"trigger {lo.forced_trigger}")
    if p.sprinting:
        extra.append("sprinting: guns can't fire")
    rows.append("  ·  ".join(extra) if extra else "ready to act")
    from mortui.systems import perks
    rows.extend("perk: " + part for part in perks.effects_line(p).split("  ·  "))
    from mortui.systems import machines
    for i, which in enumerate(machines.panel_slots(p)):
        if which is not None:
            rows.append(f"upgrade {'Q' if i == machines.QKEY else i + 1}: {machines.describe_weapon(world, p, which)}")
    w = world.wallet
    rows.append(f"coins {w.coins:g} (shown {economy.shown(w.coins)})  ·  earned {w.earned:g}  ·  spent {w.spent:g}")
    return rows


def _dummy_panel(app) -> dict | list:
    """Doc 13 §13.5 firing lane: burst / DPS, the last kill (hits, time, coins), ammo used."""
    world = getattr(app.scene, "world", None)
    dev = app.dev
    if world is None or dev is None:
        return ["no match"]
    dummies = [c for c in world.creatures if c.family == "dummy"]
    p = world.player
    info = dev.lane.lines(world.time, p.weapons.held_key() if p is not None and p.weapons else "")
    if not dummies:
        info["dummies"] = "none ('dummy' places one in front of you)"
        return info
    near = sorted(dummies, key=lambda c: ((c.x - p.x) ** 2 + (c.y - p.y) ** 2, c.id))[:3]
    for c in near:
        edge = max(0.0, ((c.x - p.x) ** 2 + (c.y - p.y) ** 2) ** 0.5 - c.hitbox - p.hitbox)
        hp = "dead" if c.dead else ("inf" if c.max_hp == float("inf") else f"{c.hp:g}/{c.max_hp:g}")
        info[f"#{c.id}"] = f"hp {hp}  ·  {edge:.2f} tiles (edge)  ·  life {c.lives}"
    if len(dummies) > len(near):
        info["more"] = f"{len(dummies) - len(near)} other dummies"
    return info


def _round_panel(app) -> dict | list:
    """Doc 13 §13.3 `round`: round, phase + timers, creatures by status, the alive cap, the barricade queues,
    every planned creature (planned -> queued -> in closet -> alive -> dead), this round's kill coins."""
    from mortui.systems import rounds
    world = getattr(app.scene, "world", None)
    if world is None:
        return ["no match"]
    d = world.rounds
    if d.phase == "off":
        return ["off: 'round <n>' starts one (normal play starts round 1)"] + (
            ["autokill on"] if world.autokill else [])
    info = d.debug_info()
    alive = world.spawn_env.alive_count()
    info["cap"] = f"{alive} alive / {info['cap']}" + (f" · {len(d.held)} held back" if d.held else "")
    queues = []
    for bid in sorted(d.queues):
        q = d.queues[bid]
        why = f" ({q[0].why})" if q and q[0].why else ""
        queues.append(f"#{bid} {len(q)}{why}")
    info["queues"] = " · ".join(queues) or "-"
    if d.last_choice:
        info["last deal"] = ", ".join(f"#{b} {dist}t" for b, dist in d.last_choice) + (
            " (fallback)" if d.last_fallback else "")
    if d.phase in ("waves",):
        info["kill coins"] = f"{world.spawn_env.kill_coins() - d.coins_at_begin:g} this round"
    if d.history:
        h = d.history[-1]
        info["last round"] = f"{h['round']}: {h['time']:.1f} s, {h['killed']} dead, kill coins {h['kill_coins']:g}"
    if world.autokill:
        info["test"] = "autokill on"
    lines = [f"{k}: {v}" for k, v in info.items()]
    return lines + rounds.live_lines(d, balance.DEV_ROUND_PANEL_ENTRIES)


def _room_panel(app) -> dict | list:
    """Doc 13 §6.3 `room`: the room(s) under the player, what is visible / a tease, the fading lights,
    unlocked rooms, seen icons, the darkness image rebuilds."""
    scene = app.scene
    world = getattr(scene, "world", None)
    if world is None:
        return ["no match"]
    vis = world.visibility
    name = world.map.data.room_name
    info = dict(vis.debug_info())
    fading = [f"{name(r)} {vis.levels[r]:.2f}->{vis.target(r):.2f}" for r in vis.letters
              if abs(vis.levels[r] - vis.target(r)) > 1e-6]
    info["fading"] = ", ".join(fading) or "-"
    info["unlocked"] = ", ".join(name(r) for r in sorted(world.unlocked)) or "-"
    rend = getattr(scene, "renderer", None)
    if rend is not None:
        info["creatures"] = f"{rend.creatures_drawn} drawn, {rend.creatures_hidden} hidden (dark rooms)"
        info["light image"] = f"{rend.lighting.rebuilds} rebuilds"
    return info


def _power_panel(app) -> dict | list:
    """Slice 12 `power`: the power look (on / off, the last wave), each room's power level while the wave runs,
    the lights (how many, drawn halos / motes / fireflies / channels), the light image rebuilds, `fx` parts."""
    scene = app.scene
    world = getattr(scene, "world", None)
    if world is None:
        return ["no match"]
    from mortui.systems import power as power_sys
    ps = world.power
    name = world.map.data.room_name
    info = {"power": ("on" if ps.on else "off") + f" · switch #{ps.switch} {power_sys.switch_room_name(world)}",
            "menu": ("open (paused) · " if ps.menu_open else "closed · ") + ps.phase,
            "offer": ", ".join(ps.offer or ()) or "- (drawn on the next E)",
            "last offer": ", ".join(ps.last_offer or ()) or "-",
            "payment": (f"paid · attempt {power_sys.attempt_number(ps)}/{balance.POWER_ATTEMPTS}" if ps.paid else
                        "not paid") + f" · {ps.payments} payment(s), {ps.offers} offer(s)"}
    if ps.task is not None:
        t = world.clock.task_time
        info.update({f"task {k}": v for k, v in ps.task.debug_info(t).items()})
        info["task clock"] = f"{t:.2f} s" + ("" if world.clock.task_running else " (stopped)")
    if ps.history:
        info["history"] = "; ".join(ps.history[-4:])
    if ps.since is not None:
        info["wave"] = (f"from {name(ps.origin)} at {ps.since:.2f} s, "
                        + ("done" if power_sys.wave_done(ps, world.time) else "running"))
        if not power_sys.wave_done(ps, world.time):
            info["rooms"] = ", ".join(f"{name(r)[:8]} {power_sys.room_level(ps, r, world.time):.1f}"
                                      for r in sorted(ps.hops, key=lambda r: (ps.hops[r], r)))
    rend = getattr(scene, "renderer", None)
    if rend is not None:
        info.update({k: v for k, v in rend.lighting.debug_info().items() if k != "power"})
    return info


# name -> fn(app). The order here is the order on screen.
def _chest_panel(app) -> dict | list:
    """Slice 17 (doc 13 §13.7): the active chest, its roll and timers, the pool and why weapons are out, prices,
    where the next move may go."""
    world = getattr(app.scene, "world", None)
    if world is None or world.chest.active is None:
        return {"chest": "none"}
    from mortui.systems import chest
    st, p = world.chest, world.player
    info = {"active": f"#{st.active} {chest.room_name(world, st.active)}", "phase": st.phase,
            "uses": f"{st.uses}/{balance.LUCKY_CHEST_USES_BEFORE_MOVE} · moves {st.moves} · rolls {st.rolls}",
            "last rolled": st.last_rolled or "-", "menu": "open (paused)" if st.menu_open else "closed"}
    now = world.time
    if st.phase == "rolling":
        info["roll"] = f"{st.option} -> {st.weapon} · shows in {max(0.0, st.ready_at - now):.1f} s"
    elif st.phase == "waiting":
        info["waiting"] = f"{st.weapon} · expires in {max(0.0, st.expire_at - now):.1f} s"
    if p is not None:
        info["pool"] = ", ".join(chest.pool(p)) or "-"
        info["out"] = ", ".join(f"{k} ({why})" for k, why in chest.exclusions(st, p).items())
        info["prices"] = " · ".join(f"{o} {chest.price(o)}" + ("x" if chest.option_problem(p, o) else "")
                                    for o in chest.OPTIONS)
    cands, rule = chest.move_candidates(world)
    info["next move"] = f"{rule}: " + ", ".join(chest.room_name(world, c) for c in cands)
    if st.history:
        info["history"] = "; ".join(st.history[-3:])
    return info


def _boss_panel(app) -> dict | list:
    """Slice 22 (doc 13 §13.11): the boss fight (state, gates), the queen (phase, HP, lock line, invulnerability, mode,
    attacks), eggs, brood spots, the big-body field; the queen's own inspector lines."""
    world = getattr(app.scene, "world", None)
    if world is None or not hasattr(world, "boss"):
        return {"boss": "no match"}
    from mortui.systems import boss
    info = world.boss.debug_info(world)
    q = boss.queen(world)
    if q is not None and not q.dead:
        d = q.debug_info(world.time)
        for k in ("mode", "invulnerable", "web", "attacks", "locked hits"):
            if k in d:
                info[f"q {k}"] = d[k]
    if world.boss.autoenter or world.boss.aim:
        info["test"] = " ".join(n for n in ("autoenter", "aim") if getattr(world.boss, n))
    return info


def _machines_panel(app) -> dict | list:
    """Slice 23: the Specialis Machine (both cards, Dragon's Wrath this round, targets in range) and Rota Fortunae
    (the panel's choices, the spin, the results)."""
    world = getattr(app.scene, "world", None)
    if world is None or not hasattr(world, "gamble") or world.player is None:
        return {"machines": "no match"}
    from mortui.systems import machines
    p = world.player
    info = {"power": "on" if world.power.on else "off · Needs power",
            "ammo refill": f"{machines.card_state(world, p, 'ammo')} · {balance.AMMO_REFILL_PRICE:,}",
            "wrath": f"{machines.card_state(world, p, 'wrath')} · {balance.DRAGONS_WRATH_PRICE:,} · "
                     f"{len(machines.wrath_targets(world, p))} in range · round {world.rounds.round}"}
    info.update(world.specialis.debug_info())
    info.update(world.gamble.debug_info(world.time))
    if world.panel.open and world.panel.kind in ("specialis", "rota"):
        info["panel"] = world.panel.debug_info(world.time)
    return info


def _settings_panel(app) -> dict:
    """Slice 24: every setting, where it's saved, what the window and the music really do."""
    from mortui import audio
    from mortui.core import settings as settings_mod
    info = {k: settings_mod.show(k, v) for k, v in settings_mod.values(app.save).items()}
    info["save"] = "in memory (test mode)" if app.save.in_memory else (app.save.path or "save.json")
    w, h = app.screen.window_size()
    info["window"] = f"{'fullscreen' if app.screen.fullscreen else 'window'} {w} x {h} · {app.screen.mode}"
    info["applied"] = (f"shake {'on' if app.fx_shake else 'off'} · fps {'on' if app.show_fps else 'off'} · "
                       f"hints {'on' if app.hints_on else 'off'}")
    m = audio.music_info()
    info["music"] = f"{m.get('mode')} · {m.get('state')} · {m.get('track')}"
    info["music volume"] = m.get("volume", "-")
    scene = app.scene
    if hasattr(scene, "menu"):
        info.update(scene.menu.debug_info())
    pm = getattr(scene, "pause_menu", None)
    if pm is not None and pm.is_open():
        info["pause menu"] = pm.view
    return info


def _presentation_panel(app):
    """Slice 25: the presentation's state (part, slide, dev layer, save, problems)."""
    pres = getattr(app, "presentation", None)
    return pres.debug_info() if pres is not None else ["no presentation"]


PANELS = {"clock": _clock_panel, "player": _player_panel, "match": _match_panel, "weapons": _weapons_panel,
          "dummy": _dummy_panel, "round": _round_panel, "room": _room_panel, "power": _power_panel,
          "chest": _chest_panel, "boss": _boss_panel, "machines": _machines_panel,
          "settings": _settings_panel, "presentation": _presentation_panel}


# ---- commands ------------------------------------------------------------------------------------
def register_commands(reg) -> None:
    def panel_names(ctx):
        dev = getattr(ctx, "dev", None)
        return list(dev.panels.funcs) if dev is not None else list(PANELS)

    def panel(ctx, name, state=None):
        p = ctx.require_dev().panels
        on = (name not in p.on) if state is None else state == "on"
        (p.on.add if on else p.on.discard)(name)
        extra = "" if p.all_on else " (all panels are hidden: F4 / 'panels on')"
        return f"Panel {name} {'on' if on else 'off'}.{extra}"

    def panel_list(ctx):
        p = ctx.require_dev().panels
        return [f"{n}: {'on' if n in p.on else 'off'}" for n in p.funcs]

    def panels(ctx, state=None):
        p = ctx.require_dev().panels
        p.all_on = (not p.all_on) if state is None else state == "on"
        return f"Panels {'shown' if p.all_on else 'hidden'}."

    def log(ctx, state=None):
        p = ctx.require_dev().panels
        p.log_on = (not p.log_on) if state is None else state == "on"
        return f"Event log on screen {'on' if p.log_on else 'off'} (the log file always gets everything)."

    def log_filter(ctx, kinds):
        p = ctx.require_dev().panels
        words = kinds.replace(",", " ").split()
        if words == ["all"]:
            p.log_kinds = None
            return "Event log shows every kind."
        bad = [w for w in words if w not in KINDS]
        if bad:
            from mortui.core.commands import did_you_mean
            raise CommandError(did_you_mean(bad[0], list(KINDS) + ["all"], "event kind"))
        p.log_kinds = set(words)
        p.tail = deque((ev for ev in ctx.events.recent if ev.kind in p.log_kinds), maxlen=balance.DEV_LOG_TAIL)
        return f"Event log shows: {', '.join(sorted(p.log_kinds))}."

    reg.add("panel", panel, args=[Arg("name", "choice", choices=panel_names, what="panel"),
                                  Arg("state", ONOFF, optional=True)],
            help="show / hide one panel (no state = toggle)", example="panel clock off")
    reg.add("panel list", panel_list, help="every panel and whether it's on")
    reg.add("panels", panels, args=[Arg("state", ONOFF, optional=True)],
            help="show / hide all panels (F4)")
    reg.add("log", log, args=[Arg("state", ONOFF, optional=True)],
            help="event log tail on screen on / off")
    reg.add("log filter", log_filter,
            args=[Arg("kinds", REST, choices=lambda ctx: list(KINDS) + ["all"],
                      help=f"one or more of: {', '.join(KINDS)}, or all")],
            help="which event kinds the on-screen log shows", example="log filter cmd error")
