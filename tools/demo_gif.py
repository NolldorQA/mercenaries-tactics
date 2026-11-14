# -*- coding: utf-8 -*-
"""Собирает демо-GIF: живой кусок боя, чтобы посмотреть без установки Python.

    python tools/demo_gif.py            # 12 секунд, 720x450
    python tools/demo_gif.py --seconds 20 --width 960
Нужен Pillow: pip install pillow
"""
from __future__ import annotations

import argparse
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
from PIL import Image  # noqa: E402

import config as C  # noqa: E402
from game import Battle  # noqa: E402
from render import Renderer  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=20261114)
    p.add_argument("--seconds", type=float, default=12.0)
    p.add_argument("--fps", type=int, default=12)
    p.add_argument("--width", type=int, default=720)
    p.add_argument("--speed", type=float, default=1.7)
    p.add_argument("--skip-rounds", type=int, default=2)
    p.add_argument("--out", type=str, default=os.path.join(ROOT, "screenshots", "demo.gif"))
    a = p.parse_args()

    pygame.init()
    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H))
    r = Renderer(screen)
    b = Battle(seed=a.seed, auto_player=True)

    # проматываем завязку без отрисовки
    b.speed = 60
    guard = 0
    while b.round <= a.skip_rounds and b.result is None and guard < 20000:
        b.update(0.05)
        guard += 1

    b.speed = a.speed
    dt = 1.0 / a.fps
    frames = []
    size = (a.width, int(a.width * C.WINDOW_H / C.WINDOW_W))
    for _ in range(int(a.seconds * a.fps)):
        b.update(dt)
        r.draw(b, None, False)
        raw = pygame.image.tostring(screen, "RGB")
        img = Image.frombytes("RGB", (C.WINDOW_W, C.WINDOW_H), raw).resize(size, Image.LANCZOS)
        frames.append(img.convert("P", palette=Image.ADAPTIVE, colors=64))
        if b.result:
            for _ in range(int(1.5 * a.fps)):     # задержка на итоговом экране
                frames.append(frames[-1])
            break

    frames[0].save(a.out, save_all=True, append_images=frames[1:], duration=int(1000 / a.fps),
                   loop=0, optimize=True, disposal=1)
    print(f"saved {a.out}  ({len(frames)} кадров, {os.path.getsize(a.out)/1e6:.1f} МБ)")
    pygame.quit()


if __name__ == "__main__":
    main()
