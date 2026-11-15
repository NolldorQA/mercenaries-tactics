# -*- coding: utf-8 -*-
"""Точка входа: окно, ввод, главный цикл.

Запуск:
    python main.py                 # обычный бой
    python main.py --seed 42       # воспроизводимая карта и расклад
    python main.py --auto          # демо: ИИ играет за обе стороны
    python main.py --headless --frames 300 --shot shot.png   # смоук-тест без окна
"""
from __future__ import annotations

import argparse
import os
import sys
import threading

# Физические скан-коды SDL2 — срабатывают независимо от русской/английской раскладки
SCANCODE_A = 4
SCANCODE_D = 7
SCANCODE_H = 11
SCANCODE_R = 21
SCANCODE_ESCAPE = 41


def parse_args(argv=None):
    from config import VERSION
    p = argparse.ArgumentParser(description="Тактический прототип в духе Battle Brothers")
    p.add_argument("--version", action="version", version=f"Наёмники {VERSION}")
    p.add_argument("--seed", type=int, default=None, help="сид генерации боя")
    p.add_argument("--auto", action="store_true", help="ИИ ведёт обе стороны (демо)")
    p.add_argument("--speed", type=float, default=1.0, help="множитель скорости анимаций")
    p.add_argument("--mute", action="store_true", help="без звука")
    p.add_argument("--headless", action="store_true", help="без окна (SDL dummy)")
    p.add_argument("--frames", type=int, default=600, help="сколько кадров крутить в headless")
    p.add_argument("--shot", type=str, default=None, help="сохранить скриншот в конце")
    return p.parse_args(argv)


def _shutdown_pygame(sfx):
    """Безопасное завершение SDL/pygame на Windows без зависания окна (0xCFFFFFFF)."""
    import pygame

    # Мгновенно закрываем окно, чтобы Windows не считал его зависшим
    try:
        pygame.display.quit()
    except Exception:
        pass

    # Выгружаем звук и SDL в фоновом потоке с таймаутом на случай блокировки WASAPI/DirectSound
    def _cleanup():
        try:
            sfx.shutdown()
        except Exception:
            pass
        try:
            pygame.quit()
        except Exception:
            pass

    t = threading.Thread(target=_cleanup, daemon=True)
    t.start()
    t.join(timeout=0.4)


def main(argv=None):
    args = parse_args(argv)
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    import pygame
    import config as C
    from game import Battle
    from hexmap import pixel_to_hex
    from render import Renderer
    import sfx as sfx_mod
    from sfx import Sfx

    if not args.mute and not args.headless:
        sfx_mod.pre_init()

    pygame.init()
    try:
        pygame.key.stop_text_input()
    except Exception:
        pass

    screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H))
    pygame.display.set_caption(C.TITLE)
    clock = pygame.time.Clock()
    renderer = Renderer(screen)
    sfx = Sfx(enabled=not args.mute)

    def new_battle(seed=None):
        b = Battle(seed=seed, auto_player=args.auto, speed=args.speed)
        b.on_event = sfx.on_event
        return b

    battle = new_battle(args.seed)
    show_help = False
    hover_hex = None
    running = True
    frame = 0

    while running:
        dt = min(0.05, clock.tick(C.FPS) / 1000.0)
        mx, my = pygame.mouse.get_pos()
        hover_hex = pixel_to_hex(mx, my) if my > C.HEADER_H and mx < C.FIELD_W else None

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
                break
            elif ev.type == pygame.KEYDOWN:
                sc = getattr(ev, "scancode", None)
                if ev.key == pygame.K_ESCAPE or sc == SCANCODE_ESCAPE:
                    running = False
                    break
                elif ev.key == pygame.K_r or sc == SCANCODE_R:
                    battle = new_battle()
                    show_help = False
                elif ev.key == pygame.K_h or sc == SCANCODE_H:
                    show_help = not show_help
                elif ev.key == pygame.K_a or sc == SCANCODE_A:
                    battle.auto_player = not battle.auto_player
                    battle.script = []
                    battle.add_log("Демо-режим " + ("включён" if battle.auto_player else "выключен"), C.C_GOLD)
                elif ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                    if battle.player_turn and not battle.busy:
                        battle.end_player_phase()
                elif ev.key == pygame.K_TAB:
                    if battle.player_turn and not battle.busy:
                        battle.select_next_ready()
                        sfx.play("click")
                elif ev.key == pygame.K_d or sc == SCANCODE_D:
                    if battle.player_turn and not battle.busy and battle.selected:
                        battle.do_defend(battle.selected)
                elif pygame.K_1 <= ev.key <= pygame.K_9:
                    idx = ev.key - pygame.K_1
                    brothers = [u for u in battle.units if u.side == "player"]
                    if idx < len(brothers):
                        battle.select(brothers[idx])
                        sfx.play("click")
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if show_help:
                    show_help = False
                    continue
                if ev.button == 1 and hover_hex is not None:
                    battle.click_hex(hover_hex)
                elif ev.button == 3 and battle.player_turn and not battle.busy and battle.selected:
                    battle.do_defend(battle.selected)

        if not running:
            break

        battle.update(dt)
        renderer.draw(battle, hover_hex, show_help)
        pygame.display.flip()

        frame += 1
        if args.headless and frame >= args.frames:
            running = False

    if args.shot:
        pygame.image.save(screen, args.shot)
        print("скриншот:", args.shot)

    _shutdown_pygame(sfx)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
