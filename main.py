# -*- coding: utf-8 -*-
"""Точка входа: главное меню, управление и игровой цикл."""
from __future__ import annotations

import argparse
import math
import os
import sys


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Наёмники — тактический прототип")
    p.add_argument("--seed", type=int, default=None, help="сид первого боя")
    p.add_argument("--auto", action="store_true", help="сразу начать демо (ИИ за обе стороны)")
    p.add_argument("--speed", type=float, default=1.0, help="множитель скорости анимаций")
    p.add_argument("--mute", action="store_true", help="без звука")
    p.add_argument("--headless", action="store_true", help="без окна (SDL dummy), сразу начать бой")
    p.add_argument("--show-menu", action="store_true", help="запустить меню, в том числе в headless")
    p.add_argument("--frames", type=int, default=600, help="сколько кадров крутить в headless")
    p.add_argument("--shot", type=str, default=None, help="сохранить скриншот в конце")
    args = p.parse_args(argv)
    if not math.isfinite(args.speed) or args.speed <= 0:
        p.error("--speed должен быть положительным конечным числом")
    if args.frames <= 0:
        p.error("--frames должен быть положительным")
    if args.auto and args.show_menu:
        p.error("--auto и --show-menu нельзя использовать одновременно")
    return args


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
    from sfx import Sfx
    from menu import MenuState, draw as draw_menu

    pygame.init()
    try:
        screen = pygame.display.set_mode((C.WINDOW_W, C.WINDOW_H))
        pygame.display.set_caption(C.TITLE)
        clock = pygame.time.Clock()
        renderer = Renderer(screen)
        sfx = Sfx(enabled=not args.mute)

        battle = None
        menu = MenuState()
        in_menu = True
        show_help = False
        running = True
        frame = 0
        next_seed = args.seed

        def start_battle(auto=False):
            nonlocal battle, in_menu, show_help, next_seed
            battle = Battle(seed=next_seed, auto_player=auto, speed=args.speed)
            next_seed = None
            battle.on_event = sfx.on_event
            in_menu = False
            show_help = False

        if args.auto or (args.headless and not args.show_menu):
            start_battle(args.auto)

        def open_menu():
            nonlocal in_menu, show_help
            menu.open(battle is not None and battle.result is None)
            in_menu = True
            show_help = False

        def activate(action):
            nonlocal in_menu, show_help, running
            if action is None:
                return
            sfx.play("click")
            if action == "continue" and menu.can_continue:
                in_menu = False
            elif action == "new":
                start_battle()
            elif action == "demo":
                start_battle(True)
            elif action == "help":
                show_help = True
            elif action == "quit":
                running = False

        def hex_at(pos):
            mx, my = pos
            return pixel_to_hex(mx, my) if my > C.HEADER_H and mx < C.FIELD_W else None

        while running:
            dt = min(0.05, clock.tick(C.FPS) / 1000.0)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                    break
                if show_help:
                    if ((ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_h, pygame.K_RETURN))
                            or ev.type == pygame.MOUSEBUTTONDOWN):
                        show_help = False
                    continue
                if in_menu:
                    if ev.type == pygame.KEYDOWN:
                        if ev.key == pygame.K_ESCAPE:
                            running = False
                        elif ev.key in (pygame.K_UP, pygame.K_w):
                            menu.move(-1)
                            sfx.play("click")
                        elif ev.key in (pygame.K_DOWN, pygame.K_s):
                            menu.move(1)
                            sfx.play("click")
                        elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                            activate(menu.activate())
                        elif ev.key == pygame.K_h:
                            show_help = True
                    elif ev.type == pygame.MOUSEMOTION:
                        menu.hover(ev.pos)
                    elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                        activate(menu.at(ev.pos))
                    if not running:
                        break
                    continue

                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        open_menu()
                    elif ev.key == pygame.K_r:
                        start_battle(battle.auto_player)
                    elif ev.key == pygame.K_h:
                        show_help = True
                    elif ev.key == pygame.K_a:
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
                    elif ev.key == pygame.K_d:
                        if battle.player_turn and not battle.busy and battle.selected:
                            battle.do_defend(battle.selected)
                    elif pygame.K_1 <= ev.key <= pygame.K_9:
                        idx = ev.key - pygame.K_1
                        brothers = [u for u in battle.units if u.side == "player"]
                        if idx < len(brothers):
                            battle.select(brothers[idx])
                elif ev.type == pygame.MOUSEBUTTONDOWN:
                    if ev.button == 1:
                        battle.click_hex(hex_at(ev.pos))
                    elif ev.button == 3 and battle.player_turn and not battle.busy and battle.selected:
                        battle.do_defend(battle.selected)

            if in_menu:
                draw_menu(renderer, menu)
                if show_help:
                    renderer.draw_help()
                screen.blit(renderer.canvas, (0, 0))
            else:
                if not show_help and running:
                    battle.update(dt)
                renderer.draw(battle, hex_at(pygame.mouse.get_pos()), show_help)
            pygame.display.flip()

            frame += 1
            if args.headless and frame >= args.frames:
                running = False

        if args.shot:
            pygame.image.save(screen, args.shot)
            print("скриншот:", args.shot)
    finally:
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
