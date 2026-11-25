"""Performance tools (doc 13 §10, plan §2.7). Test mode only; they measure, they never change the game.

- F2 / `perf`: the performance overlay (right side): FPS and a frame-time graph of the last
  DEV_PERF_GRAPH_TIME s with the 16.7 ms line, average and worst frame; time per part (update, draw, flow
  field build + tiles visited + builds per second, creature AI, spatial hash queries / candidates), chunks
  drawn, creatures alive / drawn, cached rotations and texts. The frame time is measured between real
  frame boundaries (wall clock), so automation's fixed step never shows up as 16.7 ms. F10 hides it like
  every diagnostic; it keeps measuring (and `perf log` keeps writing) while hidden.
- `perf log on`: every PERF_LOG_INTERVAL s of game time a `dev` line with the wall-clock numbers goes to
  the log file (perf_fullmap uses it).
- `profile <seconds>`: cProfile for that long (real time), the top PROFILE_TOP functions written to
  dev/logs/profile_<time>.txt.
- `bench flow [route]`: builds the ground field right now from the player's tile (or from every room in
  turn), once in one shot and once on the per-frame budget, and logs tiles, times and steps.
"""

from __future__ import annotations

import cProfile
import io
import os
import pstats
import time
from collections import deque

import pygame

import balance
from mortui.core import paths
from mortui.core.commands import CHOICE, FLOAT, ONOFF, Arg, CommandError
from mortui.world import flowfield


class Perf:
    def __init__(self, app):
        self.app = app
        self.on = False
        self.log_on = False
        self.frames: deque = deque()         # (real time, frame ms, update ms, draw ms, flow ms, nodes, ai ms, cand,
                                             #  work ms = everything the frame did before present)
        self.builds: deque = deque()         # real times a field finished
        self._last_builds = None
        self._log_acc: list = []
        self._next_log: float | None = None
        self.profiler: cProfile.Profile | None = None
        self.profile_end = 0.0
        self.profile_seconds = 0.0
        self._last_frame: float | None = None

    # ---- per frame -------------------------------------------------------------------------------
    def frame(self, real_dt: float, update_s: float, draw_s: float, work_s: float) -> None:
        now = time.perf_counter()
        frame_ms = (now - self._last_frame) * 1000.0 if self._last_frame is not None else real_dt * 1000.0
        self._last_frame = now
        world = getattr(self.app.scene, "world", None)
        stepped = world is not None and world.perf["steps"] > 0
        flow_ms = ai_ms = 0.0
        nodes = cand = 0
        if world is not None:
            wp = world.perf
            flow_ms, nodes, ai_ms = wp["flow_ms"], wp["flow_nodes"], wp["ai_ms"]
            wp["flow_ms"] = wp["ai_ms"] = 0.0
            wp["flow_nodes"] = 0
            _q, cand = world.spatial.take_stats()
            if self._last_builds is not None and world.flow.builds > self._last_builds:
                self.builds.extend([now] * (world.flow.builds - self._last_builds))
            self._last_builds = world.flow.builds
        row = (now, frame_ms, update_s * 1000.0, draw_s * 1000.0, flow_ms, nodes, ai_ms, cand, work_s * 1000.0)
        self.frames.append(row)
        keep = balance.DEV_PERF_GRAPH_TIME
        while self.frames and self.frames[0][0] < now - keep:
            self.frames.popleft()
        while self.builds and self.builds[0] < now - keep:
            self.builds.popleft()
        if self.log_on and stepped:                 # paused frames don't pile up (game-time report)
            self._log(world, row)
        if world is not None:
            world.perf["steps"] = 0
        if self.profiler is not None and now >= self.profile_end:
            self.stop_profile()

    def reset_match(self) -> None:
        self._last_frame = None                  # loading a match is not a frame
        self._last_builds = None
        self._next_log = None
        self._log_acc = []

    def _log(self, world, row) -> None:
        self._log_acc.append(row)
        if self._next_log is None:
            self._next_log = world.time + balance.PERF_LOG_INTERVAL
        if world.time < self._next_log - balance.TIME_EPSILON:
            return
        self._next_log += balance.PERF_LOG_INTERVAL
        acc, self._log_acc = self._log_acc, []
        n = len(acc)

        def avg(i):
            return sum(r[i] for r in acc) / n

        def worst(i):
            return max(r[i] for r in acc)

        alive = sum(1 for c in world.creatures if not c.dead)
        world.emit("dev", f"perf: {n} frames · frame avg {avg(1):.1f} / max {worst(1):.1f} ms · work avg {avg(8):.2f} / "
                          f"max {worst(8):.2f} ms · update avg "
                          f"{avg(2):.2f} / max {worst(2):.2f} ms · draw avg {avg(3):.2f} ms · flow avg {avg(4):.2f} / "
                          f"max {worst(4):.2f} ms per frame, max {worst(5)} tiles · AI avg {avg(6):.2f} ms · "
                          f"{alive} creatures · builds {world.flow.builds}", what="perf")

    # ---- profiling -------------------------------------------------------------------------------
    def start_profile(self, seconds: float) -> None:
        if self.profiler is not None:
            raise CommandError("A profile is already running.")
        self.profiler = cProfile.Profile()
        self.profile_seconds = seconds
        self.profile_end = time.perf_counter() + seconds
        self.profiler.enable()

    def stop_profile(self) -> str | None:
        prof, self.profiler = self.profiler, None
        if prof is None:
            return None
        prof.disable()
        out = io.StringIO()
        pstats.Stats(prof, stream=out).sort_stats("cumulative").print_stats(balance.PROFILE_TOP)
        folder = paths.ensure_dir(paths.LOG_DIR)
        if folder is None:
            self.app.events.emit("error", f"profile not saved: can't write {paths.LOG_DIR}")
            return None
        path = os.path.join(folder, f"profile_{time.strftime('%Y%m%d_%H%M%S')}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"Mortui profile, {self.profile_seconds:g} s real time, top {balance.PROFILE_TOP} by cumulative time\n")
            f.write(out.getvalue())
        rel = os.path.relpath(path, paths.ROOT)
        self.app.events.emit("dev", f"profile saved: {rel}")
        if self.app.dev is not None:
            self.app.dev.message(f"Profile saved: {rel}", balance.COLOR_DEV_OK)
        return rel

    # ---- drawing ---------------------------------------------------------------------------------
    def draw(self, target: pygame.Surface, top: int) -> None:
        if not self.on or not self.frames:
            return
        assets = self.app.assets
        size = balance.FONT_SIZE_DEV
        m = balance.DEV_TEXT_MARGIN
        gw, gh = balance.PERF_GRAPH_SIZE
        sw = target.get_width()
        x0 = sw - gw - m
        frames = list(self.frames)
        n = len(frames)
        span = max(1e-6, frames[-1][0] - frames[0][0])

        def avg(i):
            return sum(r[i] for r in frames) / n

        worst = max(r[1] for r in frames)
        fps = n / span if n > 1 else 0.0
        scene = self.app.scene
        world = getattr(scene, "world", None)
        renderer = getattr(scene, "renderer", None)
        lines = [f"FPS {fps:.0f} · frame avg {avg(1):.1f} ms · worst {worst:.1f} ms ({balance.DEV_PERF_GRAPH_TIME:g} s)",
                 f"work {avg(8):.2f} ms (update {avg(2):.2f} · draw {avg(3):.2f}) per frame",
                 f"flow build {avg(4):.2f} ms · max {max(r[4] for r in frames):.2f} ms · "
                 f"{avg(5):.0f} tiles · {len(self.builds) / balance.DEV_PERF_GRAPH_TIME:.1f} builds/s",
                 f"AI {avg(6):.2f} ms · collisions {avg(7):.0f} hash candidates"]
        if world is not None:
            alive = sum(1 for c in world.creatures if not c.dead)
            drawn = getattr(renderer, "creatures_drawn", 0)
            chunks = getattr(renderer, "chunks_drawn", 0)
            fx_text = (f"effects {len(renderer.effects.items)} · particles {len(renderer.effects.particles)} · "
                       f"decals {len(renderer.effects.decals)}") if renderer else "effects 0"
            lines.append(f"chunks {chunks} · creatures {alive} alive / {drawn} drawn · {fx_text}")
            lines.append(f"cached rotations {renderer.cached_rotations() if renderer else 0} · texts "
                         f"{len(assets._texts)}")
            for k, v in world.flow.debug_info().items():
                lines.append(f"flow {k}: {v}")
        lh = assets.font("ui", size).get_linesize()
        h = gh + lh * len(lines) + 2 * m
        panel = pygame.Surface((gw + 2 * m, h), pygame.SRCALPHA)
        panel.fill((0, 0, 0, balance.DEV_PANEL_ALPHA))
        target.blit(panel, (x0 - m, top))
        # frame-time graph: one bar per frame, placed by its time
        gy = top + m
        t_end = frames[-1][0]
        keep = balance.DEV_PERF_GRAPH_TIME
        top_ms = balance.PERF_GRAPH_MAX_MS
        for r in frames:
            bx = x0 + round((1 - (t_end - r[0]) / keep) * (gw - 1))
            bh = min(gh, round(r[1] / top_ms * gh))
            color = balance.COLOR_PERF_OVER if r[1] > balance.PERF_TARGET_MS else balance.COLOR_PERF_GRAPH
            pygame.draw.line(target, color, (bx, gy + gh), (bx, gy + gh - bh))
        ly = gy + gh - round(balance.PERF_TARGET_MS / top_ms * gh)
        pygame.draw.line(target, balance.COLOR_PERF_LINE, (x0, ly), (x0 + gw, ly))
        y = gy + gh + m // 2
        for line in lines:
            surf = assets.text("ui", size, line, balance.COLOR_DEV_TEXT)
            target.blit(surf, (x0, y))
            y += lh


# ---- bench ---------------------------------------------------------------------------------------
def bench_flow(world, roots: list[tuple[str, float, float]]) -> list[str]:
    """Build the ground field from each root now: one shot, then on the per-frame budget. Logs and
    returns one line per root. The live field is not touched."""
    grid = flowfield.Grid.from_map(world.map)        # its own copy: the live grid and field stay as they are
    budget = balance.FLOW_NODES_PER_FRAME
    lines = []
    for name, x, y in roots:
        root = grid.root_for(x, y)
        if root is None:
            lines.append(f"bench flow {name}: no walkable tile there")
            continue
        t0 = time.perf_counter()
        dist = flowfield.bfs(grid, root)
        one_ms = (time.perf_counter() - t0) * 1000.0
        reached = sum(1 for d in dist if d >= 0)
        b = flowfield.Builder(grid)
        b.request(root, world.map.revision)
        steps, worst = 0, 0.0
        while b.running():
            b.step(budget)
            steps += 1
            worst = max(worst, b.ms_last)
        line = (f"bench flow {name}: {reached} tiles · one shot {one_ms:.1f} ms · budgeted {steps} frame(s) of "
                f"{budget} tiles, worst {worst:.2f} ms/frame, total {b.field.build_ms:.1f} ms")
        world.emit("dev", line, what="bench")
        lines.append(line)
    return lines


def register_commands(reg) -> None:
    def perf(ctx, state=None):
        dev = ctx.require_dev()
        dev.perf.on = (not dev.perf.on) if state is None else state == "on"
        return f"Performance overlay {'on' if dev.perf.on else 'off'} (F2; it stays visible under F10)."

    def perf_log(ctx, state):
        dev = ctx.require_dev()
        dev.perf.log_on = state == "on"
        dev.perf.reset_match()
        return (f"perf log {state}" + (f": a line every {balance.PERF_LOG_INTERVAL:g} s of game time in the log file."
                                       if dev.perf.log_on else "."))

    def profile(ctx, seconds):
        dev = ctx.require_dev()
        dev.perf.start_profile(seconds)
        return f"Profiling for {seconds:g} s (real time): dev/logs/profile_<time>.txt."

    def bench(ctx, what="here"):
        world = ctx.require_world()
        p = world.player
        if what == "route":
            pts = world.map.data.room_label_points()
            roots = [(world.map.data.room_name(k), *pts[k]) for k in sorted(pts)]
        else:
            if p is None:
                raise CommandError("No player: use 'bench flow route'.")
            roots = [("player tile", p.x, p.y)]
        return bench_flow(world, roots)

    reg.add("perf", perf, args=[Arg("state", ONOFF, optional=True)], help="F2 performance overlay")
    reg.add("perf log", perf_log, args=[Arg("state", ONOFF)], help="wall-clock numbers to the log file every second")
    reg.add("profile", profile, args=[Arg("seconds", FLOAT, check=lambda v: None if 0 < v <= 600 else "must be 0..600")],
            help="cProfile for that long; top functions to dev/logs/profile_<time>.txt", example="profile 5")
    reg.add("bench flow", bench, args=[Arg("what", CHOICE, optional=True, default="here", choices=["here", "route"])],
            help="build the ground field now (one shot + budgeted) from here or every room; logs the times",
            example="bench flow route")
