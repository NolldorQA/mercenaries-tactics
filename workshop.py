"""Редактор общего визуального шаблона: данные отдельно от отрисовки."""
from __future__ import annotations

from dataclasses import dataclass
import random

import config as C
import units as U
from appearance import FIELDS, FighterLook, default_look, label, options, random_look


@dataclass(frozen=True)
class Slot:
    uid: int
    role: str
    side: str
    name: str

    @property
    def key(self):
        return self.uid, self.role


class Workshop:
    def __init__(self, seed: int, overrides: dict, units=None):
        self.seed = seed
        self.rng = random.Random(seed ^ 0xACCE55)
        self.slots = []
        if units is None:
            for side, roster, start in (("player", U.PLAYER_ROSTER, 0), ("enemy", U.ENEMY_ROSTER, 100)):
                for i, role in enumerate(roster):
                    self.slots.append(Slot(start + i, role, side, U.TYPES[role].name))
            self.looks = {s.key: default_look(s.uid, s.role, seed) for s in self.slots}
        else:
            self.slots = [Slot(u.uid, u.type.key, u.side, u.name) for u in units]
            self.looks = {(u.uid, u.type.key): u.look for u in units}
        self.looks.update({s.key: overrides[s.key] for s in self.slots if s.key in overrides})
        self.edited: dict[tuple[int, str], FighterLook] = {}
        self.selected = 0
        self.field = 0

    @property
    def slot(self):
        return self.slots[self.selected]

    @property
    def look(self):
        return self.looks[self.slot.key]

    def select(self, delta):
        self.selected = (self.selected + delta) % len(self.slots)

    def move_field(self, delta):
        self.field = (self.field + delta) % len(FIELDS)

    def set_look(self, look):
        self.looks[self.slot.key] = look
        self.edited[self.slot.key] = look

    def adjust(self, delta):
        field = FIELDS[self.field][0]
        choices = options(field, self.slot.role)
        if len(choices) > 1:
            i = choices.index(self.look.value(field))
            self.set_look(self.look.with_value(field, choices[(i + delta) % len(choices)], self.slot.role))

    def randomize(self):
        self.set_look(random_look(self.slot.role, self.rng))

    def reset(self):
        self.set_look(default_look(self.slot.uid, self.slot.role, self.seed))

    def click(self, pos):
        x, y = pos
        if 40 <= x < 295 and 137 <= y < 137 + 47 * min(10, len(self.slots)):
            offset = min(max(self.selected - 9, 0), max(0, len(self.slots) - 10))
            self.selected = offset + (y - 137) // 47
        elif 780 <= x < 1240 and 137 <= y < 137 + 48 * len(FIELDS):
            self.field = (y - 137) // 48
            if 1040 <= x < 1078:
                self.adjust(-1)
            elif 1200 <= x < 1240:
                self.adjust(1)
        elif 780 <= x < 1000 and 642 <= y < 691:
            self.randomize()
        elif 1014 <= x < 1240 and 642 <= y < 691:
            self.reset()
        elif 1014 <= x < 1240 and 712 <= y < 765:
            return "done"
        return None


def draw(renderer, state: Workshop):
    import pygame
    from model_render import sprite

    c = renderer.canvas
    t = renderer.text
    c.fill(C.C_BG)

    def panel(rect):
        pygame.draw.rect(c, C.C_PANEL, rect, border_radius=8)
        pygame.draw.rect(c, C.C_PANEL_EDGE, rect, 1, border_radius=8)

    def button(rect, title, primary=False):
        pygame.draw.rect(c, (75, 60, 37) if primary else (48, 45, 39), rect, border_radius=6)
        pygame.draw.rect(c, C.C_GOLD if primary else C.C_PANEL_EDGE, rect, 1, border_radius=6)
        t(title, rect[0] + rect[2]//2, rect[1] + rect[3]//2, 24,
          C.C_GOLD if primary else C.C_TEXT, primary, "center")

    t("РЕДАКТОР БОЙЦОВ", 40, 30, 45, C.C_GOLD, True)
    t("Внешний вид и экипировка", 42, 78, 24, C.C_MUTED)
    t("ОТРЯДЫ", 40, 111, 22, C.C_MUTED, True)
    t("НАСТРОЙКА", 780, 111, 22, C.C_MUTED, True)
    offset = min(max(state.selected - 9, 0), max(0, len(state.slots) - 10))
    for i, s in enumerate(state.slots[offset:offset + 10]):
        y = 137 + 47 * i
        active = offset + i == state.selected
        col = C.C_PLAYER if s.side == "player" else C.C_ENEMY
        panel((40, y, 255, 43))
        if active:
            pygame.draw.rect(c, C.C_GOLD, (40, y, 255, 43), 2, border_radius=8)
        pygame.draw.rect(c, col, (48, y+8, 5, 27), border_radius=2)
        t(s.name, 64, y+5, 23, C.C_GOLD if active else C.C_TEXT, active)
        t(("Союзник" if s.side == "player" else "Противник") + " · " + U.TYPES[s.role].name,
          64, y+26, 16, C.C_MUTED)

    panel((316, 106, 440, 604))
    col = C.C_PLAYER if state.slot.side == "player" else C.C_ENEMY
    t(U.TYPES[state.slot.role].name, 536, 133, 30, C.C_TEXT, True, "center")
    pygame.draw.ellipse(c, (24, 23, 20), (386, 623, 300, 48))
    pygame.draw.ellipse(c, col, (386, 623, 300, 48), 2)
    image = sprite(state.look, col, 501, state.slot.side == "enemy")
    c.blit(image, image.get_rect(midbottom=(536, 672)))
    t("Только внешний вид — характеристики прежние", 536, 686, 19, C.C_MUTED, False, "center")

    for i, (key, name, _) in enumerate(FIELDS):
        y = 137 + 48*i
        active = i == state.field
        choices = options(key, state.slot.role)
        panel((780, y, 460, 44))
        if active:
            pygame.draw.rect(c, C.C_GOLD, (780, y, 460, 44), 1, border_radius=8)
        t(name, 794, y+22, 23, C.C_GOLD if active else C.C_TEXT, active, "midleft")
        t("‹", 1058, y+22, 31, C.C_GOLD if len(choices)>1 else C.C_PANEL_EDGE, True, "center")
        t(label(key, state.look.value(key)), 1139, y+22, 19, C.C_TEXT if len(choices)>1 else C.C_MUTED, False, "center")
        t("›", 1220, y+22, 31, C.C_GOLD if len(choices)>1 else C.C_PANEL_EDGE, True, "center")
    t("Шлем может скрывать волосы, лицо и шрамы.", 780, 620, 19, C.C_MUTED)
    button((780, 642, 220, 49), "Случайный вид")
    button((1014, 642, 226, 49), "Сбросить")
    button((1014, 712, 226, 53), "Готово", True)
    t("Tab — боец · Вверх/вниз — поле · Влево/вправо — вариант", 40, 730, 22, C.C_MUTED)
    t("R — случайно · Esc / Enter — применить и вернуться", 40, 758, 20, C.C_MUTED)
