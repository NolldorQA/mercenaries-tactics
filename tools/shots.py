# -*- coding: utf-8 -*-
"""Скриншоты для README: старт боя, разгар, итог. Без окна.

    python tools/shots.py
"""
from __future__ import annotations

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

import config as C  # noqa: E402
from game import Battle  # noqa: E402
from hexmap import distance  # noqa: E402
from render import Renderer  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "screenshots")


def tick(b, seconds, dt=0.05):
    for _ in range(int(seconds / dt)):
        b.update(dt)


def main():
    os.makedirs(OUT, exist_ok=True)
    pygame.init()
    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H))
    r = Renderer(screen)

    def save(b, hover, name, help_=False):
        r.draw(b, hover, help_)
        path = os.path.join(OUT, name)
        pygame.image.save(screen, path)
        print("saved", path)

    # 1. начало боя: выбран ветеран, курсор на гексе в лесу
    b = Battle(seed=20261114)
    tick(b, 1.0)
    sel = b.selected
    reach = b.reachable_for(sel)
    hover = max(reach, key=lambda h: (b.map.at(h).def_bonus, -reach[h]))
    save(b, hover, "01_start.png")

    # 2. разгар: доигрываем до 3-го раунда на автопилоте и передаём ход игроку
    b.auto_player = True
    b.speed = 8
    guard = 0
    while not (b.round >= 3 and b.phase == "player" and not b.busy) and b.result is None and guard < 4000:
        b.update(0.05)
        guard += 1
    b.auto_player = False
    b.speed = 1.0
    b.script = []
    ready = [u for u in b.alive("player") if not u.acted and b.targets_for(u)]
    hover = None
    if ready:
        b.selected = ready[0]
        hover = b.targets_for(ready[0])[0].pos
    else:
        b.select_next_ready()
    save(b, hover, "02_fight.png")

    # 3. правила
    save(b, hover, "03_rules.png", help_=True)

    # 4. итог боя
    b.auto_player = True
    b.speed = 60
    guard = 0
    while b.result is None and guard < 60000:
        b.update(0.05)
        guard += 1
    tick(b, 0.6)
    save(b, None, "04_result.png")
    pygame.quit()


if __name__ == "__main__":
    main()
