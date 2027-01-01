# -*- coding: utf-8 -*-
"""Главное меню: навигация без зависимости от Pygame; отрисовка отдельно."""
from __future__ import annotations

from dataclasses import dataclass
import math

import config as C


@dataclass(frozen=True)
class MenuItem:
    action: str
    label: str
    rect: tuple[int, int, int, int]


ITEMS = tuple(MenuItem(action, label, (104, 246 + 62 * i, 420, 52))
              for i, (action, label) in enumerate((
                  ("continue", "Продолжить"),
                  ("new", "Новый бой"),
                  ("demo", "Демо: ИИ против ИИ"),
                  ("workshop", "Редактор бойцов"),
                  ("help", "Правила игры"),
                  ("quit", "Выход"),
              )))


@dataclass
class MenuState:
    can_continue: bool = False
    selected: str = "new"

    def available(self, action: str) -> bool:
        return action != "continue" or self.can_continue

    def open(self, can_continue: bool):
        self.can_continue = can_continue
        self.selected = "continue" if can_continue else "new"

    def move(self, delta: int):
        actions = [item.action for item in ITEMS if self.available(item.action)]
        index = actions.index(self.selected) if self.selected in actions else 0
        self.selected = actions[(index + delta) % len(actions)]

    def at(self, pos: tuple[int, int]) -> str | None:
        px, py = pos
        for item in ITEMS:
            x, y, w, h = item.rect
            if self.available(item.action) and x <= px < x + w and y <= py < y + h:
                return item.action
        return None

    def hover(self, pos: tuple[int, int]):
        action = self.at(pos)
        if action:
            self.selected = action

    def activate(self) -> str | None:
        if any(item.action == self.selected for item in ITEMS) and self.available(self.selected):
            return self.selected
        return None


def draw(renderer, state: MenuState):
    """Рисует оригинальное меню в палитре игры, без внешних ассетов."""
    import pygame
    from appearance import default_look
    from model_render import sprite

    canvas = renderer.canvas
    canvas.fill(C.C_BG)
    # Правая часть — стилизованное тактическое поле, не интерактивная карта.
    panel = pygame.Rect(620, 74, C.WINDOW_W - 690, C.WINDOW_H - 148)
    pygame.draw.rect(canvas, (32, 35, 28), panel, border_radius=12)
    pygame.draw.rect(canvas, C.C_PANEL_EDGE, panel, 2, border_radius=12)
    tile = 39
    dx = math.sqrt(3) * tile
    for row in range(9):
        for col in range(7):
            cx = panel.x + 66 + col * dx + (row % 2) * dx / 2
            cy = panel.y + 72 + row * tile * 1.5
            points = [(cx + tile * .96 * math.cos(math.radians(60 * i - 30)),
                       cy + tile * .96 * math.sin(math.radians(60 * i - 30)))
                      for i in range(6)]
            if not all(panel.inflate(-18, -18).collidepoint(p) for p in points):
                continue
            shade = ((row * 17 + col * 13) % 19) - 9
            base = tuple(c + shade for c in (59, 64, 44))
            if (row + col * 2) % 7 == 0:
                base = (48, 62, 43)
            pygame.draw.polygon(canvas, base, points)
            pygame.draw.polygon(canvas, (43, 46, 35), points, 2)
            side = "player" if (col, row) in {(1, 2), (1, 4), (0, 3)} else (
                "enemy" if (col, row) in {(4, 4), (5, 5), (4, 6)} else None)
            if side:
                color = C.C_PLAYER if side == "player" else C.C_ENEMY
                dark = C.C_PLAYER_DARK if side == "player" else C.C_ENEMY_DARK
                pygame.draw.ellipse(canvas, dark, (cx - 25, cy + 11, 50, 23))
                pygame.draw.ellipse(canvas, color, (cx - 25, cy + 11, 50, 23), 2)
                roles = ("shield", "veteran", "archer") if side == "player" else ("chief", "thug", "poacher")
                look = default_look(row * 7 + col, roles[row % 3], 42)
                image = sprite(look, color, 82, side == "enemy")
                canvas.blit(image, image.get_rect(midbottom=(round(cx), round(cy + 26))))
    pygame.draw.line(canvas, C.C_GOLD, (104, 105), (176, 105), 3)
    renderer.text("НАЁМНИКИ", 100, 124, 76, C.C_GOLD, True)
    renderer.text("Тактические сражения на гексах", 104, 205, 25, C.C_MUTED)

    for item in ITEMS:
        enabled = state.available(item.action)
        active = enabled and state.selected == item.action
        x, y, w, h = item.rect
        fill = (73, 60, 38) if active else C.C_PANEL if enabled else (32, 30, 27)
        border = C.C_GOLD if active else C.C_PANEL_EDGE if enabled else (48, 45, 40)
        pygame.draw.rect(canvas, fill, item.rect, border_radius=7)
        pygame.draw.rect(canvas, border, item.rect, 2 if active else 1, border_radius=7)
        if active:
            pygame.draw.rect(canvas, C.C_GOLD, (x + 1, y + 8, 4, h - 16), border_radius=2)
        color = C.C_GOLD if active else C.C_TEXT if enabled else (105, 100, 91)
        renderer.text(item.label, x + 22, y + h // 2, 26, color, active, "midleft")
        if active:
            renderer.text("›", x + w - 22, y + h // 2, 30, C.C_GOLD, True, "midright")

    renderer.text("W / S или стрелки — выбор   Enter — открыть", 104, C.WINDOW_H - 88, 20, C.C_MUTED)
    renderer.text("ЛКМ — открыть   Esc — выход", 104, C.WINDOW_H - 60, 18, C.C_MUTED)
