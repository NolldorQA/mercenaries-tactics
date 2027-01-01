# -*- coding: utf-8 -*-
"""Крошечный синтезатор звуков: никаких файлов, всё генерируется в память.

Если звуковая карта недоступна (или --mute) — просто молча ничего не играем.
"""
from __future__ import annotations

import math
import random
import struct

import pygame

RATE = 22050


def _pack(samples):
    return struct.pack("<%dh" % len(samples), *[int(max(-1.0, min(1.0, s)) * 32000) for s in samples])


def _tone(freq, dur, decay=6.0, kind="sine", vol=0.5, slide=0.0):
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        f = freq * (1.0 + slide * t / max(dur, 1e-6))
        ph = 2 * math.pi * f * t
        if kind == "sine":
            v = math.sin(ph)
        elif kind == "square":
            v = 1.0 if math.sin(ph) > 0 else -1.0
        else:
            v = 2.0 * ((f * t) % 1.0) - 1.0
        out.append(v * vol * math.exp(-decay * t))
    return out


def _noise(dur, decay=14.0, vol=0.4, lp=0.35):
    n = int(RATE * dur)
    out, prev = [], 0.0
    rnd = random.Random(7)
    for i in range(n):
        t = i / RATE
        raw = rnd.uniform(-1, 1)
        prev = prev + lp * (raw - prev)
        out.append(prev * vol * math.exp(-decay * t))
    return out


def _mix(*parts):
    n = max(len(p) for p in parts)
    out = [0.0] * n
    for p in parts:
        for i, v in enumerate(p):
            out[i] += v
    return out


def _seq(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


class Sfx:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.sounds = {}
        self._owns_mixer = False
        if not enabled:
            return
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=RATE, size=-16, channels=1, buffer=512, allowedchanges=0)
                self._owns_mixer = True
            if pygame.mixer.get_init() != (RATE, -16, 1):
                self.enabled = False
                return
            recipes = {
                "click": _tone(880, 0.05, 30, "square", 0.18),
                "step": _noise(0.07, 26, 0.22, 0.18),
                "swing": _noise(0.12, 16, 0.25, 0.5),
                "bow": _mix(_tone(520, 0.12, 22, "saw", 0.22, slide=-0.5), _noise(0.06, 30, 0.15)),
                "hit": _mix(_noise(0.16, 15, 0.5, 0.25), _tone(150, 0.18, 12, "sine", 0.45, slide=-0.4)),
                "crit": _mix(_noise(0.22, 10, 0.55, 0.3), _tone(220, 0.26, 8, "square", 0.32, slide=-0.5)),
                "miss": _noise(0.18, 12, 0.22, 0.6),
                "death": _tone(220, 0.45, 6, "saw", 0.35, slide=-0.7),
                "panic": _mix(_noise(.18, 12, .2), _tone(175, .18, 10, "saw", .12, slide=-.5)),
                "rally": _tone(420, .12, 18, "sine", .18, slide=.3),
                "guard": _tone(320, 0.14, 14, "square", 0.2),
                "win": _seq(_tone(523, 0.16, 5, "square", 0.25), _tone(659, 0.16, 5, "square", 0.25),
                            _tone(784, 0.34, 4, "square", 0.28)),
                "lose": _seq(_tone(392, 0.2, 5, "saw", 0.25), _tone(311, 0.2, 5, "saw", 0.25),
                             _tone(196, 0.5, 3.5, "saw", 0.28)),
            }
            for name, samples in recipes.items():
                self.sounds[name] = pygame.mixer.Sound(buffer=_pack(samples))
        except Exception:
            self.close()

    def close(self):
        """Остановить воспроизведение до освобождения звука и закрытия SDL."""
        self.enabled = False
        if self._owns_mixer:
            self._owns_mixer = False
            try:
                if pygame.mixer.get_init() is not None:
                    pygame.mixer.stop()
            finally:
                self.sounds.clear()
                pygame.mixer.quit()
        else:
            self.sounds.clear()

    def play(self, name: str):
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if snd:
            snd.play()

    def on_event(self, name: str, **kw):
        self.play(name)
