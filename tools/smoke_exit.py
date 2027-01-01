"""Отдельный процесс: активный звук, выход мышью, проверка завершения SDL."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame

import main
from menu import ITEMS
from sfx import Sfx


def run():
    # Звук щелчка проигрывается в том же кадре, в котором нажимается "Выход".
    x, y, w, h = next(i.rect for i in ITEMS if i.action == "quit")
    batches = [
        [],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN),
         pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x+w//2, y+h//2))],
    ]
    plays = []
    flips = []
    original_get = pygame.event.get
    original_play = Sfx.play
    original_flip = pygame.display.flip

    def play(self, name):
        assert self.enabled and pygame.mixer.get_init() == (22050, -16, 1)
        plays.append(name)
        original_play(self, name)
        assert pygame.mixer.get_busy()

    def flip():
        flips.append(True)
        original_flip()

    try:
        pygame.event.get = lambda: batches.pop(0) if batches else []
        Sfx.play = play
        pygame.display.flip = flip
        assert main.main(["--headless", "--show-menu", "--frames", "100"]) == 0
        assert plays == ["click"], plays  # на выходе новый звук не создаётся
        assert len(flips) == 1, flips  # после выхода не рисуем кадр
        assert pygame.mixer.get_init() is None
        assert not pygame.display.get_init()
        assert not pygame.font.get_init()
    finally:
        pygame.event.get = original_get
        Sfx.play = original_play
        pygame.display.flip = original_flip
    print("Audio-active menu exit: OK")


if __name__ == "__main__":
    run()
