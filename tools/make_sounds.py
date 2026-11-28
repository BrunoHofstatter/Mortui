"""Offline placeholder sound generator (plan Slice 10, doc 00 §16, CLAUDE.md).

Generates simple, recognizable 22050 Hz 16-bit mono .wav placeholder effects in assets/sounds/ using only
Python's standard library (`wave`, `math`, `struct`, `random` with local seeded instances — never global).
Run:  py tools/make_sounds.py
"""

from __future__ import annotations

import math
import os
import random
import struct
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOUNDS_DIR = os.path.join(ROOT, "assets", "sounds")
SAMPLE_RATE = 22050


def _clamp(v: float) -> float:
    return -1.0 if v < -1.0 else (1.0 if v > 1.0 else v)


def _env(t: float, dur: float, attack: float = 0.005, decay: float = 1.0) -> float:
    if t < 0.0 or t >= dur:
        return 0.0
    a = min(1.0, t / attack) if attack > 0 else 1.0
    rem = max(0.0, 1.0 - t / dur)
    return a * (rem ** decay)


def _write_wav(name: str, samples: list[float]) -> str:
    os.makedirs(SOUNDS_DIR, exist_ok=True)
    path = os.path.join(SOUNDS_DIR, f"{name}.wav")
    # Short fade-in/out guard (2 ms) so no file ever clicks at its edges.
    fade = min(len(samples) // 4, int(SAMPLE_RATE * 0.002))
    out = list(samples)
    for i in range(fade):
        k = i / fade
        out[i] *= k
        out[-1 - i] *= k
    peak = max((abs(s) for s in out), default=0.0)
    scale = 0.88 / peak if peak > 0.88 else 1.0
    pcm = struct.pack(f"<{len(out)}h", *(int(_clamp(s * scale) * 32767) for s in out))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return path


def _render(dur: float, fn) -> list[float]:
    n = max(1, int(round(dur * SAMPLE_RATE)))
    inv = 1.0 / SAMPLE_RATE
    return [fn(i * inv, dur) for i in range(n)]


def _lowpass(samples: list[float], alpha: float) -> list[float]:
    out = []
    y = 0.0
    for x in samples:
        y += alpha * (x - y)
        out.append(y)
    return out


def _highpass(samples: list[float], alpha: float) -> list[float]:
    out = []
    y = 0.0
    prev = 0.0
    for x in samples:
        y = alpha * (y + x - prev)
        prev = x
        out.append(y)
    return out


def _mix(*tracks: list[float]) -> list[float]:
    n = max((len(t) for t in tracks), default=0)
    out = [0.0] * n
    for tr in tracks:
        for i, v in enumerate(tr):
            out[i] += v
    return out


def _shift(samples: list[float], delay_s: float) -> list[float]:
    pad = max(0, int(round(delay_s * SAMPLE_RATE)))
    return [0.0] * pad + samples


def _rng(key: str) -> random.Random:
    seed = 2166136261
    for ch in key:
        seed = ((seed ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return random.Random(seed)


# ---- core sound recipes --------------------------------------------------------------------------
def _pistol_shot() -> list[float]:
    r = _rng("pistol_shot")
    noise = _render(0.14, lambda t, d: (r.uniform(-1, 1) * _env(t, d, 0.002, 2.4)))
    crack = _highpass(noise, 0.65)
    punch = _render(0.12, lambda t, d: math.sin(2 * math.pi * (240 * math.exp(-t * 28) + 70) * t)
                    * _env(t, d, 0.002, 1.8) * 0.8)
    return _mix([x * 0.85 for x in crack], punch)


def _pistol_reload() -> list[float]:
    r = _rng("pistol_reload")
    c1 = _render(0.05, lambda t, d: (math.sin(2 * math.pi * 1150 * t) * 0.4 + r.uniform(-0.5, 0.5))
                 * _env(t, d, 0.001, 2.2))
    c2 = _render(0.06, lambda t, d: (math.sin(2 * math.pi * 780 * t) * 0.5 + r.uniform(-0.4, 0.4))
                 * _env(t, d, 0.001, 2.0))
    return _mix(c1, _shift(c2, 0.09))


def _pistol_reloaded() -> list[float]:
    r = _rng("pistol_reloaded")
    c1 = _render(0.04, lambda t, d: (math.sin(2 * math.pi * 1400 * t) * 0.5 + r.uniform(-0.3, 0.3))
                 * _env(t, d, 0.001, 2.5))
    c2 = _render(0.07, lambda t, d: (math.sin(2 * math.pi * 1850 * t) * 0.55 + math.sin(2 * math.pi * 920 * t) * 0.3)
                 * _env(t, d, 0.002, 2.2))
    return _mix(c1, _shift(c2, 0.055))


def _knife_swing() -> list[float]:
    r = _rng("knife_swing")
    raw = _render(0.16, lambda t, d: r.uniform(-1, 1) * math.sin(math.pi * t / d) ** 1.4)
    whoosh = _lowpass(_highpass(raw, 0.82), 0.28)
    tone = _render(0.14, lambda t, d: math.sin(2 * math.pi * (520 - 260 * t / d) * t) * 0.12 * math.sin(math.pi * t / d))
    return _mix([x * 1.1 for x in whoosh], tone)


def _knife_hit() -> list[float]:
    r = _rng("knife_hit")
    slice_s = _highpass(_render(0.10, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.002, 2.6)), 0.75)
    thud = _render(0.11, lambda t, d: math.sin(2 * math.pi * (170 * math.exp(-t * 18) + 65) * t)
                   * _env(t, d, 0.002, 1.8) * 0.75)
    ring = _render(0.09, lambda t, d: math.sin(2 * math.pi * 2400 * t) * _env(t, d, 0.001, 3.0) * 0.25)
    return _mix([x * 0.65 for x in slice_s], thud, ring)


def _weapon_switch() -> list[float]:
    r = _rng("weapon_switch")
    rustle = _lowpass(_render(0.08, lambda t, d: r.uniform(-0.5, 0.5) * _env(t, d, 0.005, 1.6)), 0.35)
    tick = _render(0.035, lambda t, d: math.sin(2 * math.pi * 980 * t) * _env(t, d, 0.001, 2.4) * 0.35)
    return _mix(rustle, _shift(tick, 0.02))


def _gun_empty() -> list[float]:
    return _render(0.055, lambda t, d: (math.sin(2 * math.pi * 1650 * t) * 0.5 + math.sin(2 * math.pi * 2900 * t) * 0.3)
                   * _env(t, d, 0.001, 3.2))


def _hit_creature() -> list[float]:
    r = _rng("hit_creature")
    thud = _render(0.09, lambda t, d: math.sin(2 * math.pi * (155 * math.exp(-t * 20) + 55) * t)
                   * _env(t, d, 0.002, 1.8) * 0.7)
    grit = _lowpass(_render(0.07, lambda t, d: r.uniform(-0.6, 0.6) * _env(t, d, 0.002, 2.2)), 0.30)
    return _mix(thud, grit)


def _kill_creature() -> list[float]:
    r = _rng("kill_creature")
    drop = _render(0.18, lambda t, d: math.sin(2 * math.pi * (140 * math.exp(-t * 10) + 42) * t)
                   * _env(t, d, 0.003, 1.6) * 0.75)
    crunch = _lowpass(_render(0.14, lambda t, d: r.uniform(-0.7, 0.7) * _env(t, d, 0.003, 2.0)), 0.25)
    return _mix(drop, crunch)


def _player_hurt() -> list[float]:
    r = _rng("player_hurt")
    thump = _render(0.20, lambda t, d: math.sin(2 * math.pi * (115 * math.exp(-t * 11) + 42) * t)
                    * _env(t, d, 0.003, 1.7) * 0.9)
    grit = _lowpass(_render(0.14, lambda t, d: r.uniform(-0.7, 0.7) * _env(t, d, 0.002, 2.2)), 0.22)
    return _mix(thump, grit)


def _player_death() -> list[float]:
    def fn(t, d):
        f1 = 146.8 * (1.0 - 0.12 * t / d)
        f2 = 110.0 * (1.0 - 0.14 * t / d)
        return (math.sin(2 * math.pi * f1 * t) * 0.5 + math.sin(2 * math.pi * f2 * t) * 0.45
                + math.sin(2 * math.pi * f2 * 2.02 * t) * 0.2) * _env(t, d, 0.02, 1.5)
    return _render(0.95, fn)


def _player_regen() -> list[float]:
    n1 = _render(0.22, lambda t, d: (math.sin(2 * math.pi * 440 * t) * 0.45 + math.sin(2 * math.pi * 880 * t) * 0.18)
                 * _env(t, d, 0.015, 1.6))
    n2 = _render(0.26, lambda t, d: (math.sin(2 * math.pi * 554.4 * t) * 0.45 + math.sin(2 * math.pi * 1108.8 * t) * 0.15)
                 * _env(t, d, 0.015, 1.6))
    return _mix(n1, _shift(n2, 0.09))


def _heartbeat() -> list[float]:
    lub = _render(0.14, lambda t, d: math.sin(2 * math.pi * (62 * math.exp(-t * 8) + 36) * t)
                  * _env(t, d, 0.008, 2.0) * 0.95)
    dub = _render(0.12, lambda t, d: math.sin(2 * math.pi * (52 * math.exp(-t * 9) + 32) * t)
                  * _env(t, d, 0.008, 2.2) * 0.65)
    return _mix(lub, _shift(dub, 0.145))


def _plank_break() -> list[float]:
    r = _rng("plank_break")
    snap = _render(0.16, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.002, 2.2))
    snap = _lowpass(_highpass(snap, 0.72), 0.55)
    wood = _render(0.15, lambda t, d: (math.sin(2 * math.pi * 230 * t) * 0.5 + math.sin(2 * math.pi * 390 * t) * 0.35)
                   * _env(t, d, 0.002, 2.5))
    splinter = _shift(_highpass(_render(0.10, lambda t, d: r.uniform(-0.7, 0.7) * _env(t, d, 0.002, 2.6)), 0.8), 0.04)
    return _mix(snap, wood, splinter)


def _creature_out() -> list[float]:
    r = _rng("creature_out")
    creak = _render(0.18, lambda t, d: math.sin(2 * math.pi * (190 + 60 * math.sin(t * 28)) * t)
                    * _env(t, d, 0.01, 1.5) * 0.45)
    scrape = _lowpass(_render(0.16, lambda t, d: r.uniform(-0.5, 0.5) * _env(t, d, 0.01, 1.8)), 0.25)
    return _mix(creak, scrape)


def _repair_start() -> list[float]:
    return _render(0.08, lambda t, d: (math.sin(2 * math.pi * 340 * t) * 0.5 + math.sin(2 * math.pi * 690 * t) * 0.25)
                   * _env(t, d, 0.002, 2.4))


def _plank_repair() -> list[float]:
    r = _rng("plank_repair")
    knock = _render(0.10, lambda t, d: (math.sin(2 * math.pi * 280 * t) * 0.55 + math.sin(2 * math.pi * 560 * t) * 0.3)
                    * _env(t, d, 0.002, 2.5))
    ping = _render(0.09, lambda t, d: (math.sin(2 * math.pi * 1950 * t) * 0.35 + r.uniform(-0.25, 0.25))
                   * _env(t, d, 0.001, 3.0))
    return _mix(knock, _shift(ping, 0.01))


def _repair_done() -> list[float]:
    a = _plank_repair()
    chime = _render(0.18, lambda t, d: (math.sin(2 * math.pi * 523.25 * t) * 0.35 + math.sin(2 * math.pi * 659.25 * t) * 0.3)
                    * _env(t, d, 0.005, 1.8))
    return _mix(a, _shift(chime, 0.07))


def _door_open() -> list[float]:
    r = _rng("door_open")
    latch = _render(0.06, lambda t, d: (math.sin(2 * math.pi * 620 * t) * 0.5 + r.uniform(-0.3, 0.3))
                    * _env(t, d, 0.002, 2.4))
    creak = _render(0.36, lambda t, d: (math.sin(2 * math.pi * (155 + 45 * t / d + 12 * math.sin(t * 24)) * t) * 0.45
                                        + math.sin(2 * math.pi * (310 + 90 * t / d) * t) * 0.2)
                    * _env(t, d, 0.02, 1.2))
    return _mix(latch, _shift(creak, 0.04))


def _room_unlock() -> list[float]:
    return _render(0.38, lambda t, d: (math.sin(2 * math.pi * 293.66 * t) * 0.35
                                       + math.sin(2 * math.pi * 440.0 * t) * 0.30
                                       + math.sin(2 * math.pi * 587.33 * t) * 0.20) * _env(t, d, 0.02, 1.7))


def _gate_open() -> list[float]:
    r = _rng("gate_open")
    grind = _lowpass(_render(0.55, lambda t, d: (r.uniform(-0.7, 0.7) * (0.6 + 0.4 * math.sin(t * 36)))
                             * _env(t, d, 0.02, 1.1)), 0.32)
    iron = _render(0.50, lambda t, d: (math.sin(2 * math.pi * 210 * t) * 0.25 + math.sin(2 * math.pi * 473 * t) * 0.2)
                   * _env(t, d, 0.02, 1.5))
    return _mix(grind, iron)


def _gate_slam() -> list[float]:
    r = _rng("gate_slam")
    bang = _render(0.35, lambda t, d: (math.sin(2 * math.pi * 92 * t) * 0.65
                                       + math.sin(2 * math.pi * 247 * t) * 0.4
                                       + math.sin(2 * math.pi * 518 * t) * 0.3) * _env(t, d, 0.002, 2.2))
    rattle = _highpass(_render(0.22, lambda t, d: r.uniform(-0.6, 0.6) * _env(t, d, 0.002, 2.4)), 0.7)
    return _mix(bang, rattle)


def _armor_buy() -> list[float]:
    c1 = _render(0.18, lambda t, d: (math.sin(2 * math.pi * 880 * t) * 0.4 + math.sin(2 * math.pi * 1760 * t) * 0.25)
                 * _env(t, d, 0.002, 2.2))
    c2 = _render(0.24, lambda t, d: (math.sin(2 * math.pi * 1174.66 * t) * 0.45 + math.sin(2 * math.pi * 2349.3 * t) * 0.2)
                 * _env(t, d, 0.002, 2.0))
    return _mix(c1, _shift(c2, 0.06))


def _coin_gain() -> list[float]:
    c1 = _render(0.09, lambda t, d: (math.sin(2 * math.pi * 1567.98 * t) * 0.45
                                     + math.sin(2 * math.pi * 3135.96 * t) * 0.22) * _env(t, d, 0.001, 2.6))
    c2 = _render(0.11, lambda t, d: (math.sin(2 * math.pi * 2093.0 * t) * 0.40
                                     + math.sin(2 * math.pi * 4186.0 * t) * 0.15) * _env(t, d, 0.001, 2.5))
    return _mix(c1, _shift(c2, 0.035))


def _refusal() -> list[float]:
    b1 = _render(0.09, lambda t, d: (math.sin(2 * math.pi * 155 * t) * 0.55 + math.sin(2 * math.pi * 230 * t) * 0.25)
                 * _env(t, d, 0.004, 1.8))
    b2 = _render(0.12, lambda t, d: (math.sin(2 * math.pi * 125 * t) * 0.55 + math.sin(2 * math.pi * 188 * t) * 0.25)
                 * _env(t, d, 0.004, 1.8))
    return _mix(b1, _shift(b2, 0.09))


def _round_start() -> list[float]:
    # Deep Gothic mansion bell toll (doc 12 C6: "with a low bell")
    partials = ((110.0, 0.55, 1.4), (220.0, 0.35, 1.8), (262.0, 0.25, 2.0), (330.0, 0.22, 2.2),
                (445.0, 0.15, 2.6), (590.0, 0.10, 3.0))
    return _render(1.35, lambda t, d: sum(amp * math.sin(2 * math.pi * freq * t) * _env(t, d, 0.006, dec)
                                          for freq, amp, dec in partials))


def _wave_start() -> list[float]:
    return _render(0.45, lambda t, d: (math.sin(2 * math.pi * 165 * t) * 0.45
                                       + math.sin(2 * math.pi * 247.5 * t) * 0.28) * _env(t, d, 0.025, 1.6))


def _round_end() -> list[float]:
    a = _render(0.35, lambda t, d: (math.sin(2 * math.pi * 330 * t) * 0.45 + math.sin(2 * math.pi * 495 * t) * 0.2)
                * _env(t, d, 0.01, 1.8))
    b = _render(0.48, lambda t, d: (math.sin(2 * math.pi * 261.63 * t) * 0.45 + math.sin(2 * math.pi * 392.44 * t) * 0.2)
                * _env(t, d, 0.01, 1.8))
    return _mix(a, _shift(b, 0.16))


def _victory() -> list[float]:
    notes = ((261.63, 0.0), (329.63, 0.12), (392.00, 0.24), (523.25, 0.36))
    tracks = []
    for freq, delay in notes:
        tr = _render(0.75, lambda t, d, f=freq: (math.sin(2 * math.pi * f * t) * 0.45
                                                 + math.sin(2 * math.pi * f * 2 * t) * 0.22
                                                 + math.sin(2 * math.pi * f * 3 * t) * 0.10) * _env(t, d, 0.012, 1.6))
        tracks.append(_shift(tr, delay))
    return _mix(*tracks)


def _match_start() -> list[float]:
    return _render(0.65, lambda t, d: (math.sin(2 * math.pi * 196.0 * t) * 0.45
                                       + math.sin(2 * math.pi * 293.66 * t) * 0.30
                                       + math.sin(2 * math.pi * 392.0 * t) * 0.18) * _env(t, d, 0.015, 1.8))


def _power_on() -> list[float]:
    """A heavy switch clack, then a rising electric hum with a few flicker buzzes (the lights coming on)."""
    r = _rng("power_on")
    clack = _render(0.08, lambda t, d: (math.sin(2 * math.pi * 140 * t) * 0.6 + r.uniform(-0.4, 0.4)) * _env(t, d, 0.001, 2.6))
    hum = _render(1.5, lambda t, d: (math.sin(2 * math.pi * (60 + 60 * min(1.0, t / 0.9)) * t) * 0.32
                                     + math.sin(2 * math.pi * (120 + 120 * min(1.0, t / 0.9)) * t) * 0.16)
                  * min(1.0, t / 0.25) * _env(t, d, 0.01, 0.8))
    buzz = _lowpass(_render(1.2, lambda t, d: r.uniform(-0.5, 0.5) * (1.0 if int(t * 13) % 3 == 0 else 0.0)
                            * _env(t, d, 0.005, 1.0)), 0.5)
    return _mix(clack, _shift(hum, 0.05), _shift(buzz, 0.1))


def _power_off() -> list[float]:
    """A switch clack and a falling hum (test tool: the lights go off)."""
    r = _rng("power_off")
    clack = _render(0.08, lambda t, d: (math.sin(2 * math.pi * 120 * t) * 0.6 + r.uniform(-0.4, 0.4)) * _env(t, d, 0.001, 2.6))
    hum = _render(0.6, lambda t, d: (math.sin(2 * math.pi * (120 - 70 * t / d) * t) * 0.3) * _env(t, d, 0.005, 1.6))
    return _mix(clack, _shift(hum, 0.03))


def _ui_hover() -> list[float]:
    return _render(0.032, lambda t, d: math.sin(2 * math.pi * 1250 * t) * _env(t, d, 0.002, 2.8) * 0.45)


def _ui_click() -> list[float]:
    return _render(0.055, lambda t, d: (math.sin(2 * math.pi * 760 * t) * 0.5 + math.sin(2 * math.pi * 1520 * t) * 0.25)
                   * _env(t, d, 0.002, 2.6))


def _ui_slider() -> list[float]:
    """A short soft tick for a settings slider step (played at the new Effects volume, slice 24)."""
    return _render(0.045, lambda t, d: (math.sin(2 * math.pi * 980 * t) * 0.45 + math.sin(2 * math.pi * 1960 * t) * 0.15)
                   * _env(t, d, 0.002, 3.0))


def _pause_open() -> list[float]:
    a = _render(0.11, lambda t, d: math.sin(2 * math.pi * 392.0 * t) * 0.4 * _env(t, d, 0.005, 2.0))
    b = _render(0.14, lambda t, d: math.sin(2 * math.pi * 523.25 * t) * 0.4 * _env(t, d, 0.005, 2.0))
    return _mix(a, _shift(b, 0.04))


def _pause_close() -> list[float]:
    a = _render(0.10, lambda t, d: math.sin(2 * math.pi * 523.25 * t) * 0.4 * _env(t, d, 0.005, 2.0))
    b = _render(0.14, lambda t, d: math.sin(2 * math.pi * 392.0 * t) * 0.4 * _env(t, d, 0.005, 2.0))
    return _mix(a, _shift(b, 0.04))


# ---- creature family recipes ---------------------------------------------------------------------
def _groan(key: str, pitch: float, dur: float, rasp: float = 0.25) -> list[float]:
    r = _rng(key)
    def fn(t, d):
        f = pitch * (1.0 - 0.18 * t / d + 0.05 * math.sin(t * 19))
        base = math.sin(2 * math.pi * f * t) * 0.55 + math.sin(2 * math.pi * f * 2.03 * t) * 0.30
        base += math.sin(2 * math.pi * f * 3.01 * t) * 0.15
        noise = r.uniform(-1, 1) * rasp
        return (base + noise) * _env(t, d, 0.02, 1.5)
    return _lowpass(_render(dur, fn), 0.38)


def _chitter(key: str, pitch: float, dur: float) -> list[float]:
    r = _rng(key)
    return _highpass(_render(dur, lambda t, d: (math.sin(2 * math.pi * (pitch + 240 * math.sin(t * 90)) * t) * 0.5
                                                + r.uniform(-0.4, 0.4))
                             * (0.5 + 0.5 * math.sin(t * 140)) * _env(t, d, 0.005, 1.8)), 0.72)


def _rattle(key: str, pitch: float, dur: float) -> list[float]:
    r = _rng(key)
    return _render(dur, lambda t, d: (math.sin(2 * math.pi * pitch * t) * 0.45
                                      + math.sin(2 * math.pi * pitch * 1.48 * t) * 0.35
                                      + r.uniform(-0.35, 0.35))
                   * abs(math.sin(t * 48)) * _env(t, d, 0.004, 2.0))


def _screech(key: str, pitch: float, dur: float) -> list[float]:
    return _render(dur, lambda t, d: (math.sin(2 * math.pi * (pitch * (1.0 - 0.30 * t / d)) * t) * 0.55
                                      + math.sin(2 * math.pi * (pitch * 2.02 * (1.0 - 0.30 * t / d)) * t) * 0.25)
                   * _env(t, d, 0.006, 1.7))


def _snarl(key: str, pitch: float, dur: float) -> list[float]:
    r = _rng(key)
    raw = _render(dur, lambda t, d: (math.sin(2 * math.pi * (pitch * (1.0 + 0.15 * math.sin(t * 32))) * t) * 0.55
                                     + r.uniform(-0.5, 0.5)) * _env(t, d, 0.008, 1.7))
    return _lowpass(raw, 0.45)


# ---- slices 13-14: shields, enemy shots, Max Ammo, webs, bombs ---------------------------------------
def _shield_break() -> list[float]:
    """A glassy crack and a falling shimmer (the cyan bubble pops)."""
    r = _rng("shield_break")
    crack = _highpass(_render(0.08, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.001, 2.8)), 0.7)
    shimmer = _render(0.32, lambda t, d: (math.sin(2 * math.pi * (2600 - 1500 * t / d) * t) * 0.3
                                          + math.sin(2 * math.pi * (3900 - 2200 * t / d) * t) * 0.15)
                      * _env(t, d, 0.002, 1.6))
    return _mix([x * 0.7 for x in crack], shimmer)


def _enemy_shot_wall() -> list[float]:
    """A bone clattering off a wall."""
    r = _rng("enemy_shot_wall")
    clack = _render(0.07, lambda t, d: (math.sin(2 * math.pi * 1250 * t) * 0.4 + r.uniform(-0.5, 0.5))
                    * _env(t, d, 0.001, 2.6))
    rattle = _render(0.06, lambda t, d: (math.sin(2 * math.pi * 900 * t) * 0.3 + r.uniform(-0.3, 0.3))
                     * _env(t, d, 0.001, 2.4))
    return _mix(clack, _shift(rattle, 0.05))


def _max_ammo_drop() -> list[float]:
    """A heavy box thud and a bright rising chime."""
    thud = _render(0.16, lambda t, d: math.sin(2 * math.pi * (120 * math.exp(-t * 14) + 50) * t) * _env(t, d, 0.002, 1.8))
    chime = _render(0.45, lambda t, d: (math.sin(2 * math.pi * 1046.5 * t) * 0.3 + math.sin(2 * math.pi * 1568 * t) * 0.2)
                    * _env(t, d, 0.004, 1.5))
    return _mix(thud, _shift(chime, 0.06))


def _max_ammo_pickup() -> list[float]:
    """Cartridges rattling into the magazines + a quick rising arpeggio."""
    r = _rng("max_ammo_pickup")
    rattle = _lowpass(_render(0.2, lambda t, d: r.uniform(-0.6, 0.6) * (0.5 + 0.5 * math.sin(t * 160)) * _env(t, d, 0.003, 1.4)), 0.45)
    notes = [_shift(_render(0.12, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.35 * _env(t, d, 0.002, 2.0)), i * 0.06)
             for i, f in enumerate((784.0, 1046.5, 1318.5, 1568.0))]
    return _mix(rattle, *notes)


def _max_ammo_expire() -> list[float]:
    """A soft falling tone (it vanished)."""
    return _render(0.3, lambda t, d: math.sin(2 * math.pi * (900 - 500 * t / d) * t) * 0.35 * _env(t, d, 0.01, 1.4))


def _web_step() -> list[float]:
    """A sticky, papery stretch."""
    r = _rng("web_step")
    raw = _render(0.22, lambda t, d: r.uniform(-1, 1) * math.sin(math.pi * t / d) ** 2)
    return [x * 0.5 for x in _lowpass(_highpass(raw, 0.55), 0.4)]


def _bomb_fuse() -> list[float]:
    """A sizzling, sparking fuse (0.3 s)."""
    r = _rng("bomb_fuse")
    hiss = _highpass(_render(0.3, lambda t, d: r.uniform(-1, 1) * 0.5 * (0.6 + 0.4 * math.sin(t * 90))), 0.8)
    tick = _render(0.3, lambda t, d: math.sin(2 * math.pi * 2200 * t) * 0.15 * (1 if (t * 20) % 1 < 0.2 else 0))
    return _mix(hiss, tick)


def _bomb_explosion() -> list[float]:
    """A dirty, heavy blast with debris (darker than the player's Tech Charge)."""
    r = _rng("bomb_explosion")
    boom = _render(0.7, lambda t, d: math.sin(2 * math.pi * (70 * math.exp(-t * 4) + 32) * t) * _env(t, d, 0.003, 1.3))
    noise = _lowpass(_render(0.6, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.002, 1.6)), 0.18)
    debris = _highpass(_render(0.4, lambda t, d: r.uniform(-0.5, 0.5) * _env(t, d, 0.02, 2.2)), 0.6)
    return _mix(boom, [x * 0.9 for x in noise], _shift([x * 0.4 for x in debris], 0.08))


def _poison_apply() -> list[float]:
    """Slice 29: wet toxic hiss + low bubbling sizzle when poisoned."""
    r = _rng("poison_apply")
    hiss = _highpass(_render(0.32, lambda t, d: r.uniform(-0.7, 0.7) * _env(t, d, 0.005, 1.5)), 0.55)
    bub1 = _render(0.12, lambda t, d: math.sin(2 * math.pi * (280 + 340 * t / d) * t) * 0.4 * _env(t, d, 0.004, 1.6))
    bub2 = _render(0.11, lambda t, d: math.sin(2 * math.pi * (340 + 420 * t / d) * t) * 0.35 * _env(t, d, 0.004, 1.7))
    return _mix([x * 0.55 for x in hiss], bub1, _shift(bub2, 0.09))


def _poison_tick() -> list[float]:
    """Slice 29: short subtle bubbling sting on each poison tick."""
    r = _rng("poison_tick")
    pop = _render(0.11, lambda t, d: math.sin(2 * math.pi * (240 + 280 * t / d) * t) * 0.45 * _env(t, d, 0.003, 2.0))
    fizz = _highpass(_render(0.10, lambda t, d: r.uniform(-0.4, 0.4) * _env(t, d, 0.002, 2.2)), 0.65)
    return _mix(pop, [x * 0.45 for x in fizz])


def _splasher_splash() -> list[float]:
    """Slice 29: glass flask shatter + wet purple alchemical splash."""
    r = _rng("splasher_splash")
    shatter = _highpass(_render(0.18, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.001, 2.2)), 0.72)
    tinkle = _render(0.24, lambda t, d: (math.sin(2 * math.pi * 2450 * t) * 0.28
                                         + math.sin(2 * math.pi * 3620 * t) * 0.22
                                         + math.sin(2 * math.pi * 4890 * t) * 0.14) * _env(t, d, 0.001, 2.4))
    wet = _lowpass(_render(0.26, lambda t, d: r.uniform(-0.85, 0.85) * _env(t, d, 0.008, 1.4)), 0.30)
    return _mix([x * 0.65 for x in shatter], tinkle, _shift(wet, 0.02))


def _enemy_sounds() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    specs = {
        "zombie":             ("groan", 112),
        "poison_zombie":      ("groan", 104),
        "carrier_zombie":     ("groan", 92),
        "baby_zombie":        ("groan", 195),
        "spider":             ("chitter", 820),
        "web_spider":         ("chitter", 740),
        "translucent_spider": ("chitter", 960),
        "tank":               ("groan", 68),
        "skeleton":           ("rattle", 620),
        "splasher":           ("rattle", 520),
        "bomb_skeleton":      ("rattle", 880),
        "volatile_bomber":    ("rattle", 940),
        "bat":                ("screech", 1450),
        "zigzag_bat":         ("screech", 1620),
        "hound":              ("snarl", 220),
    }
    for key, (kind, pitch) in specs.items():
        if kind == "groan":
            out[f"{key}_windup"] = _groan(f"{key}_w", pitch * 1.15, 0.22, 0.28)
            out[f"{key}_attack"] = _groan(f"{key}_a", pitch * 0.90, 0.16, 0.40)
            out[f"{key}_death"] = _groan(f"{key}_d", pitch * 0.72, 0.34, 0.32)
        elif kind == "chitter":
            out[f"{key}_windup"] = _chitter(f"{key}_w", pitch * 1.1, 0.15)
            out[f"{key}_attack"] = _chitter(f"{key}_a", pitch * 0.9, 0.12)
            out[f"{key}_death"] = _chitter(f"{key}_d", pitch * 0.65, 0.22)
        elif kind == "rattle":
            out[f"{key}_windup"] = _rattle(f"{key}_w", pitch * 1.1, 0.18)
            out[f"{key}_attack"] = _rattle(f"{key}_a", pitch * 0.95, 0.14)
            out[f"{key}_death"] = _rattle(f"{key}_d", pitch * 0.75, 0.26)
        elif kind == "screech":
            out[f"{key}_windup"] = _screech(f"{key}_w", pitch * 1.05, 0.14)
            out[f"{key}_attack"] = _screech(f"{key}_a", pitch * 0.92, 0.12)
            out[f"{key}_death"] = _screech(f"{key}_d", pitch * 0.70, 0.22)
        else:
            out[f"{key}_windup"] = _snarl(f"{key}_w", pitch * 1.1, 0.16)
            out[f"{key}_attack"] = _snarl(f"{key}_a", pitch * 0.95, 0.14)
            out[f"{key}_death"] = _snarl(f"{key}_d", pitch * 0.75, 0.26)
    return out


# ---- slices 15-16: the chest guns and melee weapons ------------------------------------------------
def _gun_shot(key: str, crack_dur: float, punch_hz: float, punch_dur: float, crack_gain: float = 0.85,
              boom: float = 0.0) -> list[float]:
    """A pistol-like shot with its own size: crack length, punch pitch / length, optional low boom."""
    r = _rng(f"{key}_shot")
    noise = _render(crack_dur, lambda t, d: (r.uniform(-1, 1) * _env(t, d, 0.002, 2.2)))
    crack = _highpass(noise, 0.6)
    punch = _render(punch_dur, lambda t, d: math.sin(2 * math.pi * (punch_hz * math.exp(-t * 22) + 55) * t)
                    * _env(t, d, 0.002, 1.6) * 0.85)
    tracks = [[x * crack_gain for x in crack], punch]
    if boom:
        body = _lowpass(_render(punch_dur * 1.6, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.004, 1.4)), 0.08)
        tracks.append([x * boom for x in body])
    return _mix(*tracks)


def _clicks(key: str, freqs: tuple, gaps: tuple, dur: float = 0.05) -> list[float]:
    """Mechanical clicks (reloads, pumps, bolts): one per freq, `gaps` seconds apart."""
    r = _rng(key)
    out: list[float] = []
    at = 0.0
    for f, gap in zip(freqs, (0.0,) + gaps):
        at += gap
        c = _render(dur, lambda t, d, f=f: (math.sin(2 * math.pi * f * t) * 0.45 + r.uniform(-0.45, 0.45))
                    * _env(t, d, 0.001, 2.2))
        out = _mix(out, _shift(c, at))
    return out


def _zap(key: str, f0: float, f1: float, dur: float, buzz: float = 0.25) -> list[float]:
    """A sci-fi zap: a sine sweeping f0 -> f1 with a square-ish buzz on top."""
    r = _rng(key)

    def fn(t, d):
        f = f0 + (f1 - f0) * (t / d)
        ph = 2 * math.pi * f * t
        sq = 1.0 if math.sin(ph * 0.5) > 0 else -1.0
        return (math.sin(ph) * 0.7 + sq * buzz + r.uniform(-0.08, 0.08)) * _env(t, d, 0.002, 1.6)
    return _render(dur, fn)


def _whoosh(key: str, dur: float, low: float, tone_hz: float, tone_gain: float) -> list[float]:
    r = _rng(key)
    raw = _render(dur, lambda t, d: r.uniform(-1, 1) * math.sin(math.pi * t / d) ** 1.4)
    whoosh = _lowpass(_highpass(raw, 0.8), low)
    tone = _render(dur, lambda t, d: math.sin(2 * math.pi * (tone_hz - tone_hz * 0.5 * t / d) * t) * tone_gain
                   * math.sin(math.pi * t / d))
    return _mix([x * 1.1 for x in whoosh], tone)


def _thud(key: str, hz: float, dur: float, crunch: float) -> list[float]:
    r = _rng(key)
    thud = _render(dur, lambda t, d: math.sin(2 * math.pi * (hz * math.exp(-t * 16) + 45) * t) * _env(t, d, 0.002, 1.5))
    grit = _highpass(_render(dur * 0.6, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.001, 2.6)), 0.7)
    return _mix(thud, [x * crunch for x in grit])


def _hum(key: str, hz: float, dur: float, sweep: float) -> list[float]:
    """The saber: a buzzing hum that bends in pitch as it swings."""
    r = _rng(key)

    def fn(t, d):
        f = hz * (1.0 + sweep * math.sin(math.pi * t / d))
        ph = 2 * math.pi * f * t
        return (math.sin(ph) * 0.5 + math.sin(ph * 2.01) * 0.25 + r.uniform(-0.06, 0.06)) * math.sin(math.pi * t / d)
    return _render(dur, fn)


def _chest_sounds() -> dict[str, list[float]]:
    """Lucky chest (slice 17): menu open / close, the 3 s roll, the weapon appearing, take, dispose, expire, move."""
    out: dict[str, list[float]] = {}
    creak_r = _rng("chest_creak")
    creak = _lowpass(_render(0.35, lambda t, d: (math.sin(2 * math.pi * (180 + 90 * math.sin(t * 23)) * t) * 0.5
                                                  + creak_r.uniform(-0.2, 0.2)) * _env(t, d, 0.02, 1.2)), 0.5)
    out["chest_menu_open"] = _mix(creak, _shift(_render(0.25, lambda t, d: math.sin(2 * math.pi * 1318.5 * t) * 0.25
                                                        * _env(t, d, 0.004, 1.6)), 0.12))
    out["chest_menu_close"] = _render(0.14, lambda t, d: math.sin(2 * math.pi * (700 - 300 * t / d) * t) * 0.3
                                      * _env(t, d, 0.003, 1.5))
    notes = (523.25, 659.25, 783.99, 1046.5, 783.99, 659.25)
    ticks = [_shift(_render(0.09, lambda t, d, f=f: (math.sin(2 * math.pi * f * t) * 0.3
                                                    + math.sin(2 * math.pi * f * 2 * t) * 0.1) * _env(t, d, 0.002, 2.2)),
                    i * 0.1) for i, f in enumerate(notes * 5)]
    out["chest_roll"] = _mix(*ticks)                                   # a music-box whirl, ~3 s
    out["chest_ready"] = _mix(*[_shift(_render(0.5, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.3
                                               * _env(t, d, 0.003, 1.3)), i * 0.05)
                                for i, f in enumerate((783.99, 1046.5, 1318.5, 1568.0))])
    out["chest_take"] = _mix(_clicks("chest_take", (900, 1400), (0.06,)),
                             _shift(_render(0.2, lambda t, d: math.sin(2 * math.pi * 1568 * t) * 0.25
                                            * _env(t, d, 0.002, 1.8)), 0.06))
    r = _rng("chest_dispose")
    out["chest_dispose"] = _lowpass(_render(0.3, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.005, 1.6)), 0.3)
    out["chest_expire"] = _render(0.45, lambda t, d: math.sin(2 * math.pi * (1046.5 - 600 * t / d) * t) * 0.3
                                  * _env(t, d, 0.01, 1.2))
    r2 = _rng("chest_move")
    chain = _highpass(_render(0.5, lambda t, d: r2.uniform(-1, 1) * (0.5 + 0.5 * math.sin(t * 90)) ** 4
                              * _env(t, d, 0.005, 1.0)), 0.6)
    out["chest_move"] = _mix([x * 0.6 for x in chain], _render(0.6, lambda t, d: math.sin(2 * math.pi * 110 * t) * 0.4
                                                             * _env(t, d, 0.01, 1.5)))
    return out


def _power_sounds() -> dict[str, list[float]]:
    """Power menu & tasks (slice 18): menu open / close, the lever, Ready, a good / bad input, win, fail."""
    out: dict[str, list[float]] = {}
    out["power_menu_open"] = _mix(_clicks("power_menu_open", (520, 780), (0.05,)),
                                  _shift(_hum("power_menu_hum", 120, 0.3, 0.2), 0.04))
    out["power_menu_close"] = _clicks("power_menu_close", (780, 460), (0.05,))
    out["power_lever"] = _mix(_thud("power_lever", 160, 0.18, 0.5),
                              _shift(_zap("power_lever_spark", 2600, 900, 0.22, 0.6), 0.08))
    out["task_ready"] = _mix(*[_shift(_render(0.12, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.3
                                              * _env(t, d, 0.003, 1.4)), i * 0.09)
                               for i, f in enumerate((659.25, 987.77))])
    out["task_good"] = _render(0.1, lambda t, d: math.sin(2 * math.pi * 1318.5 * t) * 0.28 * _env(t, d, 0.002, 1.8))
    out["task_bad"] = _render(0.22, lambda t, d: (math.sin(2 * math.pi * 140 * t) * 0.4
                                                  + math.sin(2 * math.pi * 147 * t) * 0.3) * _env(t, d, 0.004, 1.2))
    out["task_win"] = _mix(*[_shift(_render(0.35, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.28
                                            * _env(t, d, 0.004, 1.3)), i * 0.1)
                             for i, f in enumerate((523.25, 659.25, 783.99, 1046.5))])
    out["task_fail"] = _mix(*[_shift(_render(0.3, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.3
                                             * _env(t, d, 0.004, 1.2)), i * 0.16)
                              for i, f in enumerate((392.0, 311.13, 233.08))])
    return out


def _clue_sounds() -> dict[str, list[float]]:
    """Clue note & rumor (slice 19): the note fading in, picking it up (paper), the panel, the rumor's whisper."""
    out: dict[str, list[float]] = {}
    out["clue_reveal"] = _mix(*[_shift(_render(0.4, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.16
                                               * _env(t, d, 0.03, 1.4)), i * 0.07)
                                for i, f in enumerate((880.0, 1174.66))])
    r = _rng("clue_pickup")
    rustle = _highpass(_render(0.28, lambda t, d: r.uniform(-1, 1) * (0.5 + 0.5 * math.sin(t * 140)) ** 2
                               * _env(t, d, 0.01, 1.3)), 0.7)
    out["clue_pickup"] = _mix([x * 0.5 for x in rustle], _shift(_render(0.18, lambda t, d: math.sin(
        2 * math.pi * 1046.5 * t) * 0.2 * _env(t, d, 0.003, 1.6)), 0.12))
    r2 = _rng("clue_panel")
    out["clue_panel"] = _highpass(_render(0.12, lambda t, d: r2.uniform(-1, 1) * 0.4 * _env(t, d, 0.004, 1.8)), 0.6)
    r3 = _rng("rumor")
    out["rumor"] = _mix(_lowpass(_render(0.9, lambda t, d: r3.uniform(-1, 1) * 0.25 * _env(t, d, 0.2, 1.0)), 0.08),
                        _render(0.9, lambda t, d: math.sin(2 * math.pi * 220 * t) * 0.12 * _env(t, d, 0.25, 1.0)))
    return out


def _perk_sounds() -> dict[str, list[float]]:
    """Perks & side panels (slice 20): drinking the tonic (gulps + a rising chime), a Golden Bullets lucky kill (coin
    sparkle), losing a perk (falling tone), the side panel sliding open / shut (soft wooden clicks)."""
    out: dict[str, list[float]] = {}
    gulps = [_shift(_render(0.09, lambda t, d: math.sin(2 * math.pi * (180 - 400 * t) * t) * 0.45
                            * _env(t, d, 0.005, 1.5)), i * 0.16) for i in range(3)]
    chime = _shift(_render(0.4, lambda t, d: (math.sin(2 * math.pi * (660 + 500 * t) * t) * 0.18
                                             + math.sin(2 * math.pi * 1320 * t) * 0.08) * _env(t, d, 0.01, 1.3)), 0.5)
    out["perk_drink"] = _mix(*gulps, chime)
    out["perk_golden"] = _mix(*[_shift(_render(0.22, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.26
                                               * _env(t, d, 0.002, 1.6)), i * 0.06)
                                for i, f in enumerate((1318.5, 1760.0, 2093.0))])
    out["perk_lose"] = _render(0.35, lambda t, d: math.sin(2 * math.pi * (520 - 600 * t) * t) * 0.28
                               * _env(t, d, 0.005, 1.2))
    out["side_panel_open"] = _clicks("side_panel_open", (520, 760), (0.05,))
    out["side_panel_close"] = _clicks("side_panel_close", (700, 460), (0.05,))
    # Slice 21: the Upgrade Machine (an anvil clang + rising sparkle), the Knife stab, stun, bleed.
    clang = _render(0.5, lambda t, d: (math.sin(2 * math.pi * 880 * t) * 0.22 + math.sin(2 * math.pi * 1390 * t) * 0.14
                                       + math.sin(2 * math.pi * 2210 * t) * 0.08) * _env(t, d, 0.001, 2.2))
    sparkle = _mix(*[_shift(_render(0.12, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.12
                                    * _env(t, d, 0.002, 1.5)), 0.12 + i * 0.05)
                     for i, f in enumerate((1568.0, 1976.0, 2349.0, 2637.0))])
    out["upgrade_buy"] = _mix(clang, sparkle)
    out["knife_stab"] = _render(0.18, lambda t, d: (math.sin(2 * math.pi * (1800 - 5000 * t) * t) * 0.25
                                                    + math.sin(2 * math.pi * 230 * t) * 0.2 * (t < 0.06))
                                * _env(t, d, 0.002, 1.4))
    out["creature_stun"] = _mix(*[_shift(_render(0.1, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.16
                                                 * _env(t, d, 0.002, 1.3)), i * 0.07)
                                  for i, f in enumerate((1200.0, 1500.0, 1200.0))])
    out["bleed_start"] = _render(0.25, lambda t, d: math.sin(2 * math.pi * (300 - 400 * t) * t) * 0.24
                                 * _env(t, d, 0.004, 1.3))
    out["bleed_tick"] = _render(0.07, lambda t, d: math.sin(2 * math.pi * 190 * t) * 0.12 * _env(t, d, 0.002, 1.5))
    # Slice 35: Energy Shield break / recharge, Heaven's TP celestial teleport, Sacrifice of Arms dark chord.
    r_sb = _rng("player_shield_break")
    sb_crack = _highpass(_render(0.10, lambda t, d: r_sb.uniform(-1, 1) * _env(t, d, 0.001, 2.5)), 0.72)
    sb_ring = _render(0.38, lambda t, d: (math.sin(2 * math.pi * (2200 - 1350 * t / d) * t) * 0.34
                                          + math.sin(2 * math.pi * (3300 - 1900 * t / d) * t) * 0.18)
                      * _env(t, d, 0.002, 1.5))
    out["player_shield_break"] = _mix([x * 0.65 for x in sb_crack], sb_ring)
    out["player_shield_ready"] = _mix(*[_shift(_render(0.26, lambda t, d, f=f: (
        math.sin(2 * math.pi * f * t) * 0.28 + math.sin(2 * math.pi * f * 2.0 * t) * 0.12)
        * _env(t, d, 0.004, 1.6)), i * 0.06) for i, f in enumerate((880.0, 1174.66, 1760.0))])
    tp_sweep = _render(0.55, lambda t, d: (math.sin(2 * math.pi * (420 + 1300 * (t / d) ** 1.3) * t) * 0.24
                                           + math.sin(2 * math.pi * (840 + 2600 * (t / d) ** 1.3) * t) * 0.12)
                       * _env(t, d, 0.015, 1.3))
    tp_chime = _mix(*[_shift(_render(0.32, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.22
                                     * _env(t, d, 0.004, 1.4)), 0.08 + i * 0.055)
                      for i, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0))])
    out["heavens_tp"] = _mix(tp_sweep, tp_chime)
    out["perk_sacrifice"] = _mix(
        _render(0.55, lambda t, d: (math.sin(2 * math.pi * 130.81 * t) * 0.36
                                    + math.sin(2 * math.pi * 155.56 * t) * 0.28
                                    + math.sin(2 * math.pi * 196.0 * t) * 0.22) * _env(t, d, 0.008, 1.4)),
        _shift(_render(0.24, lambda t, d: math.sin(2 * math.pi * (1400 - 900 * t / d) * t) * 0.22
                       * _env(t, d, 0.002, 2.0)), 0.03),
    )
    # Slice 36: Bob the Builder? plank wall build, crumble, cooldown ready, boss smash.
    r_bb = _rng("bob_build")
    thumps = [_shift(_mix(
        _render(0.08, lambda t, d, f=210 + i * 32: math.sin(2 * math.pi * f * t) * 0.42 * _env(t, d, 0.002, 2.4)),
        _lowpass(_render(0.06, lambda t, d: r_bb.uniform(-0.5, 0.5) * _env(t, d, 0.001, 2.5)), 0.45),
    ), i * 0.045) for i in range(4)]
    out["bob_build"] = _mix(*thumps)
    r_bc = _rng("bob_crumble")
    clatter = [_shift(_mix(
        _render(0.11, lambda t, d, f=260 - i * 28: math.sin(2 * math.pi * f * t) * 0.30 * _env(t, d, 0.002, 2.2)),
        _lowpass(_render(0.10, lambda t, d: r_bc.uniform(-0.6, 0.6) * _env(t, d, 0.002, 2.0)), 0.40),
    ), i * 0.055) for i in range(5)]
    out["bob_crumble"] = _mix(*clatter)
    out["bob_ready"] = _mix(*[_shift(_render(0.16, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.26
                                             * _env(t, d, 0.003, 1.8)), i * 0.05)
                              for i, f in enumerate((587.33, 880.0))])
    r_bs = _rng("bob_boss_smash")
    boom = _render(0.32, lambda t, d: math.sin(2 * math.pi * (120 * math.exp(-t * 9) + 38) * t) * 0.75
                   * _env(t, d, 0.003, 1.6))
    shatter = _highpass(_render(0.28, lambda t, d: r_bs.uniform(-0.9, 0.9) * _env(t, d, 0.002, 2.0)), 0.55)
    out["bob_boss_smash"] = _mix(boom, shatter, _shift(clatter[0], 0.04), _shift(clatter[2], 0.09))
    return out


def _unique_sounds() -> dict[str, list[float]]:
    """Slice 27: the Sniper headshot (a hard crack + a bright ping), the Rainbow trail (a soft shimmering sweep), the
    speed trail boost (a quick rising whoosh)."""
    out: dict[str, list[float]] = {}
    r = _rng("sniper_crit")
    crack = _highpass(_render(0.08, lambda t, d: r.uniform(-1, 1) * 0.5 * _env(t, d, 0.001, 2.5)), 0.6)
    ping = _render(0.35, lambda t, d: (math.sin(2 * math.pi * 2637.0 * t) * 0.22 + math.sin(2 * math.pi * 3520.0 * t)
                                        * 0.1) * _env(t, d, 0.002, 1.8))
    out["sniper_crit"] = _mix(crack, ping)
    out["rainbow_trail"] = _mix(*[_shift(_render(0.3, lambda t, d, f=f: math.sin(2 * math.pi * (f + 400 * t) * t) * 0.1
                                                 * math.sin(math.pi * t / d)), i * 0.04)
                                  for i, f in enumerate((880.0, 1108.7, 1318.5, 1760.0))])
    r2 = _rng("speed_trail_on")
    out["speed_trail_on"] = _mix(_highpass(_render(0.35, lambda t, d: r2.uniform(-1, 1) * 0.25 * math.sin(math.pi * t / d)),
                                           0.4),
                                 _render(0.3, lambda t, d: math.sin(2 * math.pi * (500 + 1800 * t) * t) * 0.16
                                         * _env(t, d, 0.01, 1.4)))
    # Slice 28: Ray Gun rear shot (deeper reversed alien zap), Saber block (crisp plasma clang), Saber reflect (bright deflection).
    out["ray_gun_rear"] = _mix(_zap("ray_gun_rear", 240, 1180, 0.28, 0.28), _thud("ray_gun_rear_thump", 110, 0.14, 0.2))
    r3 = _rng("saber_block")
    spark = _highpass(_render(0.14, lambda t, d: r3.uniform(-1, 1) * 0.45 * _env(t, d, 0.001, 2.2)), 0.55)
    clang = _render(0.22, lambda t, d: (math.sin(2 * math.pi * 660.0 * t) * 0.35
                                        + math.sin(2 * math.pi * 1320.0 * t) * 0.22) * _env(t, d, 0.002, 2.0))
    out["saber_block"] = _mix(spark, clang)
    out["saber_reflect"] = _mix(_zap("saber_reflect", 420, 2200, 0.24, 0.2),
                                _render(0.26, lambda t, d: math.sin(2 * math.pi * 1760.0 * t) * 0.22
                                        * _env(t, d, 0.002, 1.8)))
    return out


def _machine_sounds() -> dict[str, list[float]]:
    """Slice 23: the Specialis Machine (refill clatter, Dragon's Wrath roar + whoosh) and Rota Fortunae (a ticking
    spin that slows down over GAMBLE_SPIN_TIME, a win chime, a lose thud)."""
    out: dict[str, list[float]] = {}
    out["specialis_refill"] = _mix(_clicks("specialis_refill", (900, 700, 1100, 800), (0.06, 0.07, 0.09)),
                                   _shift(_render(0.3, lambda t, d: math.sin(2 * math.pi * 1318.5 * t) * 0.16
                                                  * _env(t, d, 0.004, 1.5)), 0.3))
    r = _rng("dragons_wrath")
    roar = _lowpass(_render(1.3, lambda t, d: (r.uniform(-1, 1) * 0.7 + math.sin(2 * math.pi * (70 + 30 * t) * t)
                                               * 0.5) * _env(t, d, 0.05, 1.1)), 0.12)
    r2 = _rng("dragons_wrath_whoosh")
    whoosh = _highpass(_render(0.8, lambda t, d: r2.uniform(-1, 1) * 0.35 * math.sin(math.pi * t / d)), 0.5)
    out["dragons_wrath"] = _mix(roar, whoosh, _thud("dragons_wrath_boom", 120, 0.5, 0.4))
    ticks: list[float] = []
    at, gap = 0.0, 0.045
    while at < 2.9:
        ticks = _mix(ticks, _shift(_clicks(f"rota_tick_{int(at * 1000)}", (2200,), (), 0.02), at))
        at += gap
        gap *= 1.09
    out["rota_spin"] = ticks
    out["rota_win"] = _mix(*[_shift(_render(0.3, lambda t, d, f=f: math.sin(2 * math.pi * f * t) * 0.26
                                            * _env(t, d, 0.003, 1.4)), i * 0.08)
                             for i, f in enumerate((783.99, 987.77, 1174.66, 1567.98))])
    out["rota_lose"] = _mix(_thud("rota_lose", 140, 0.35, 0.2),
                            _render(0.45, lambda t, d: math.sin(2 * math.pi * (330 - 260 * t) * t) * 0.22
                                    * _env(t, d, 0.005, 1.2)))
    return out


def _boss_sounds() -> dict[str, list[float]]:
    """Slice 22: the Spider Queen (low, big chitters), her entrance and summon, egg sacs, the HP lock's clink."""
    out: dict[str, list[float]] = {}
    out["spider_queen_windup"] = _mix(_chitter("spider_queen_w", 380, 0.3), _groan("spider_queen_wg", 90, 0.3, 0.2))
    out["spider_queen_attack"] = _mix(_chitter("spider_queen_a", 300, 0.2), _thud("spider_queen_at", 140, 0.14, 0.3))
    out["spider_queen_death"] = _mix(_chitter("spider_queen_d", 220, 0.9), _groan("spider_queen_dg", 60, 1.0, 0.35))
    r = _rng("queen_drop")
    hiss = _highpass(_render(1.0, lambda t, d: r.uniform(-1, 1) * 0.22 * (t / d)), 0.9)
    out["queen_drop"] = _mix(hiss, _zap("queen_drop_tone", 900, 260, 1.0, 0.05))
    out["queen_land"] = _thud("queen_land", 70, 0.4, 0.6)
    out["queen_roar"] = _mix(_groan("queen_roar", 70, 0.7, 0.45), _chitter("queen_roar_c", 460, 0.5))
    r = _rng("queen_web_splat")
    out["queen_web_splat"] = _lowpass(_render(0.16, lambda t, d: r.uniform(-1, 1) * 0.5 * _env(t, d, 0.002, 1.6)), 0.25)
    r = _rng("egg_burst")
    pop = _render(0.2, lambda t, d: r.uniform(-1, 1) * 0.45 * _env(t, d, 0.001, 2.2))
    out["egg_burst"] = _mix(_lowpass(pop, 0.35), _thud("egg_burst_t", 180, 0.12, 0.2))
    out["boss_lock"] = _render(0.09, lambda t, d: (math.sin(2 * math.pi * 1900 * t) * 0.12
                                                   + math.sin(2 * math.pi * 2600 * t) * 0.07) * _env(t, d, 0.001, 1.8))
    return out


def _weapon_sounds() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    out["shotgun_shot"] = _gun_shot("shotgun", 0.24, 150, 0.22, 0.95, boom=0.8)
    out["shotgun_reload"] = _clicks("shotgun_reload", (620, 540, 600), (0.16, 0.16), 0.06)
    out["shotgun_reloaded"] = _clicks("shotgun_reloaded", (420, 980), (0.09,), 0.07)        # pump: chk-chk
    out["sniper_shot"] = _gun_shot("sniper", 0.30, 300, 0.26, 1.0, boom=0.6)
    out["sniper_reload"] = _clicks("sniper_reload", (900, 700), (0.14,))
    out["sniper_reloaded"] = _clicks("sniper_reloaded", (1300, 560, 1500), (0.08, 0.1))      # bolt back, forward
    out["rifle_shot"] = _gun_shot("rifle", 0.09, 260, 0.08, 0.8)
    out["rifle_reload"] = _clicks("rifle_reload", (1050, 760), (0.12,))
    out["rifle_reloaded"] = _clicks("rifle_reloaded", (1500, 1900), (0.06,))
    out["rainbow_shot"] = _mix(_gun_shot("rainbow", 0.08, 330, 0.07, 0.7),
                               _zap("rainbow_shimmer", 1800, 2600, 0.07, 0.05))
    out["rainbow_reload"] = _clicks("rainbow_reload", (980, 820, 700), (0.2, 0.25))
    out["rainbow_reloaded"] = _clicks("rainbow_reloaded", (1600, 2100), (0.07,))
    out["slime_gun_shot"] = _mix(_zap("slime", 360, 96, .2, .4), _thud("slime", 95, .15, .3))
    out["slime_gun_reload"] = _zap("slime_reload", 190, 350, .25, .16)
    out["slime_gun_reloaded"] = _zap("slime_ready", 320, 520, .13, .15)
    out["slime_bounce"] = _zap("slime_bounce", 460, 210, .10, .22)
    out["burn_start"] = _thud("burn_start", 190, .18, .64)
    out["burn_tick"] = _thud("burn_tick", 210, .08, .42)
    out["pulse_cannon_shot"] = _mix(_zap("pulse", 820, 200, 0.28, 0.3), _thud("pulse", 75, 0.2, 0.22))
    out["pulse_cannon_reload"] = _zap("pulse_load", 150, 480, 0.20, 0.14)
    out["pulse_cannon_reloaded"] = _zap("pulse_ready", 480, 820, 0.13, 0.12)
    out["pulse_cannon_recall"] = _mix(_zap("pulse_recall", 240, 960, 0.22, 0.28),
                                      _zap("pulse_recall_hi", 620, 1340, 0.16, 0.14))
    out["pulse_charge_stage"] = _mix(_zap("pulse_stage", 520, 1180, 0.12, 0.18),
                                     _render(0.11, lambda t, d: math.sin(2 * math.pi * 1046.5 * t) * 0.22
                                             * _env(t, d, 0.002, 2.2)))
    out["ray_gun_shot"] = _mix(_zap("ray_gun_shot", 1400, 180, 0.32, 0.3), _thud("ray_gun_thump", 90, 0.18, 0.2))
    out["ray_gun_reload"] = _zap("ray_gun_reload", 200, 900, 0.3, 0.1)
    out["ray_gun_reloaded"] = _zap("ray_gun_reloaded", 900, 1500, 0.12, 0.05)
    out["laser_shot"] = _zap("laser_shot", 2400, 700, 0.11, 0.12)
    r = _rng("laser_overheat")
    hiss = _highpass(_render(0.6, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.01, 1.2)), 0.85)
    out["laser_overheat"] = _mix(_zap("laser_overheat_tone", 900, 160, 0.55, 0.35), [x * 0.6 for x in hiss])
    out["laser_cooled"] = _mix(_zap("laser_cooled", 700, 1400, 0.09, 0.05),
                               _shift(_zap("laser_cooled2", 1400, 1900, 0.08, 0.05), 0.08))
    out["hammer_swing"] = _whoosh("hammer_swing", 0.26, 0.16, 220, 0.18)
    out["hammer_hit"] = _thud("hammer_hit", 120, 0.24, 0.55)
    out["saber_swing"] = _mix(_hum("saber_swing", 150, 0.2, 0.35), [x * 0.5 for x in _whoosh("saber_w", 0.2, 0.3,
                                                                                           600, 0.0)])
    r = _rng("saber_hit")
    crackle = _highpass(_render(0.14, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.001, 2.0)), 0.6)
    out["saber_hit"] = _mix(_hum("saber_hit_hum", 210, 0.16, 0.1), [x * 0.7 for x in crackle])
    out["saber_hilt"] = _thud("saber_hilt", 260, 0.1, 0.3)
    # Slice 33: Tech Charge (throw whoosh + click, magnetic land + arm beep, remote clack + clean bright blast)
    out["tech_charge_shot"] = _mix(_whoosh("c4_throw", 0.15, 0.32, 420, 0.12),
                                   _clicks("c4_arm_click", (1250,), (), 0.03))
    out["tech_charge_land"] = _mix(_thud("c4_land", 190, 0.08, 0.45),
                                   _shift(_render(0.08, lambda t, d: math.sin(2 * math.pi * 1560 * t) * 0.28
                                                  * _env(t, d, 0.002, 2.2)), 0.03))
    r = _rng("tech_charge_detonate")
    c4_click = _clicks("c4_clacker", (1850, 2400), (0.018,), 0.025)
    c4_boom = _render(0.42, lambda t, d: (math.sin(2 * math.pi * (120 * math.exp(-t * 9) + 38) * t) * 0.85
                                          + r.uniform(-0.8, 0.8) * _env(t, d, 0.002, 1.8)) * _env(t, d, 0.002, 1.5))
    c4_crack = _highpass(_render(0.18, lambda t, d: r.uniform(-1, 1) * _env(t, d, 0.001, 2.5)), 0.70)
    out["tech_charge_detonate"] = _mix(c4_click, _shift(_mix(_lowpass(c4_boom, 0.48), [x * 0.65 for x in c4_crack]), 0.025))
    # Slice 34: Robotic Boomerang (servo throw whoosh, rising recall chime, magnetic catch snap, high-speed spin buzz)
    out["boomerang_shot"] = _mix(_whoosh("bm_throw", 0.20, 0.35, 580, 0.15),
                                 _zap("bm_gyro", 420, 960, 0.14, 0.14))
    out["boomerang_recall"] = _mix(_zap("bm_recall_a", 340, 1280, 0.18, 0.22),
                                   _shift(_zap("bm_recall_b", 760, 1620, 0.12, 0.14), 0.05))
    out["boomerang_catch"] = _mix(_thud("bm_catch_t", 240, 0.08, 0.45),
                                  _clicks("bm_catch_c", (1350, 1980), (0.03,), 0.04))
    out["boomerang_spin"] = _mix(_hum("bm_spin_h", 260, 0.34, 0.30),
                                 _whoosh("bm_spin_w", 0.34, 0.42, 820, 0.18),
                                 _zap("bm_spin_z", 540, 1420, 0.22, 0.16))
    return out


def build_all() -> list[str]:
    bank: dict[str, list[float]] = {
        "pistol_shot": _pistol_shot(),
        "pistol_reload": _pistol_reload(),
        "pistol_reloaded": _pistol_reloaded(),
        "knife_swing": _knife_swing(),
        "knife_hit": _knife_hit(),
        "weapon_switch": _weapon_switch(),
        "gun_empty": _gun_empty(),
        "hit_creature": _hit_creature(),
        "kill_creature": _kill_creature(),
        "player_hurt": _player_hurt(),
        "player_death": _player_death(),
        "player_regen": _player_regen(),
        "heartbeat": _heartbeat(),
        "plank_break": _plank_break(),
        "creature_out": _creature_out(),
        "repair_start": _repair_start(),
        "plank_repair": _plank_repair(),
        "repair_done": _repair_done(),
        "door_open": _door_open(),
        "room_unlock": _room_unlock(),
        "gate_open": _gate_open(),
        "gate_slam": _gate_slam(),
        "armor_buy": _armor_buy(),
        "coin_gain": _coin_gain(),
        "refusal": _refusal(),
        "round_start": _round_start(),
        "wave_start": _wave_start(),
        "round_end": _round_end(),
        "victory": _victory(),
        "match_start": _match_start(),
        "power_on": _power_on(),
        "power_off": _power_off(),
        "ui_hover": _ui_hover(),
        "ui_click": _ui_click(),
        "ui_slider": _ui_slider(),
        "pause_open": _pause_open(),
        "pause_close": _pause_close(),
        "shield_break": _shield_break(),
        "enemy_shot_wall": _enemy_shot_wall(),
        "max_ammo_drop": _max_ammo_drop(),
        "max_ammo_pickup": _max_ammo_pickup(),
        "max_ammo_expire": _max_ammo_expire(),
        "web_step": _web_step(),
        "bomb_fuse": _bomb_fuse(),
        "bomb_explosion": _bomb_explosion(),
        "poison_apply": _poison_apply(),
        "poison_tick": _poison_tick(),
        "hound_tick": _poison_tick(),
        "splasher_splash": _splasher_splash(),
    }
    bank.update(_enemy_sounds())
    bank.update(_weapon_sounds())
    bank.update(_chest_sounds())
    bank.update(_power_sounds())
    bank.update(_clue_sounds())
    bank.update(_perk_sounds())
    bank.update(_boss_sounds())
    bank.update(_machine_sounds())
    bank.update(_unique_sounds())
    written = []
    for name in sorted(bank):
        written.append(_write_wav(name, bank[name]))
    return written


def main() -> int:
    written = build_all()
    total_kb = sum(os.path.getsize(p) for p in written) / 1024.0
    print(f"Generated {len(written)} placeholder sounds in {SOUNDS_DIR} ({total_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
