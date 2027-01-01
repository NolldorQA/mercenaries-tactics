"""Редактор общего визуального шаблона: данные отдельно от отрисовки."""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
import random

import config as C
import units as U
from appearance import FIELDS, FighterLook, default_look, label, options, random_look, Equipment
from equipment_rules import stats_for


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
        self.locked = units is not None
        self.current = {} if units is None else {(u.uid,u.type.key):u for u in units}
        if units is None:
            for side, roster, start in (("player", U.PLAYER_ROSTER, 0), ("enemy", U.ENEMY_ROSTER, 100)):
                for i, role in enumerate(roster):
                    self.slots.append(Slot(start + i, role, side, U.TYPES[role].name))
            self.looks = {s.key: default_look(s.uid, s.role, seed) for s in self.slots}
        else:
            self.slots = [Slot(u.uid, u.type.key, u.side, u.name) for u in units]
            self.looks = {(u.uid, u.type.key): u.look for u in units}
        if not self.locked:
            self.looks.update({s.key: overrides[s.key] for s in self.slots if s.key in overrides})
        self.edited: dict[tuple[int, str], FighterLook] = {}
        self.selected = 0
        self.field = 0
        self.preview = "idle"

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
        if self.locked:
            look = replace(look, equipment=self.look.equipment)
        self.looks[self.slot.key] = look
        self.edited[self.slot.key] = look

    def adjust(self, delta):
        field = FIELDS[self.field][0]
        if self.locked and field in Equipment.__dataclass_fields__:
            return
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
        elif 330 <= x < 746 and 660 <= y < 690:
            self.preview = ("idle","run","attack","guard")[(x-330)//104]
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


@lru_cache(maxsize=1)
def _stage():
    import pygame
    surface=pygame.Surface((436,498),pygame.SRCALPHA)
    for k in range(24,0,-1):
        f=k/24
        v=round(36+27*(1-f))
        w,h=round(400*f),round(400*f)
        pygame.draw.ellipse(surface,(v,v-1,max(30,v-9),255),(218-w//2,207-h//2,w,h))
    return surface


def draw(renderer, state: Workshop):
    import pygame
    from model_render import animated_sprite, animation_rect
    from fighter_anim import FRAME_COUNT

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
    # Камерная подсветка сцены и низкая подставка под модель.
    c.blit(_stage(),(318,154))
    pygame.draw.ellipse(c,(18,18,16),(373,552,326,39))
    # Панель предпросмотра с покадровым циклом выбранного действия.
    pygame.draw.ellipse(c, (24, 23, 20), (386, 541, 300, 48))
    pygame.draw.ellipse(c, col, (386, 541, 300, 48), 2)
    state_name = state.preview
    if state_name == "attack":
        state_name = "ranged" if state.slot.role in ("archer", "poacher") else "melee"
    fps = 6 if state_name in ("idle","guard") else 12
    f = int(pygame.time.get_ticks()/1000*fps)%FRAME_COUNT[state_name]
    # Отдаляем камеру у широких замахов; всё оружие помещается в кадр.
    size = 290 if state_name=="melee" else 385
    anchor_x = 536 + (54 if state.slot.side=="enemy" else -54) if state_name=="melee" else 536
    image = animated_sprite(state.look,col,size,state.slot.side=="enemy",state_name,f)
    previous_clip = c.get_clip()
    c.set_clip(pygame.Rect(318,153,436,440))
    c.blit(image,animation_rect(image,size,anchor_x,563))
    c.set_clip(previous_clip)
    # Вычисляется тем же каталогом, что и действительный бой.
    stats=stats_for(U.TYPES[state.slot.role],state.look.equipment)
    current=state.current.get(state.slot.key)
    body=f"{current.body_armor}/{stats.body}" if current else str(stats.body)
    head=f"{current.head_armor}/{stats.head}" if current else str(stats.head)
    pygame.draw.rect(c,(34,32,28),(327,588,418,64),border_radius=5)
    pygame.draw.rect(c,C.C_PANEL_EDGE,(327,588,418,64),1,border_radius=5)
    values=(f"Атака {stats.hit}%",f"Урон {stats.damage[0]}–{stats.damage[1]}",
            f"Защита {stats.defense}",f"Ход {stats.move}",
            f"Дальн. {stats.reach}",f"Проб. {stats.pierce}%",
            f"Броня {body}",f"Шлем {head}",
            f"Вес {stats.weight}",f"Стойка +{stats.guard}",
            f"Дух {U.TYPES[state.slot.role].resolve}%", "Лидер" if U.TYPES[state.slot.role].leader else "")
    for i,value in enumerate(values):
        t(value,337+(i%4)*103,595+(i//4)*18,17,C.C_TEXT if value else C.C_MUTED)
    for i,(key,label_text) in enumerate((("idle","Покой"),("run","Бег"),("attack","Атака"),("guard","Стойка"))):
        button((330+104*i,660,100,30),label_text,state.preview==key)
    t("В бою меняется только внешность" if state.locked else "Снаряжение влияет на параметры боя", 536, 702, 18, C.C_MUTED, False, "center")

    for i, (key, name, _) in enumerate(FIELDS):
        y = 137 + 48*i
        active = i == state.field
        choices = options(key, state.slot.role)
        if state.locked and key in Equipment.__dataclass_fields__:
            choices = (state.look.value(key),)
        panel((780, y, 460, 44))
        if active:
            pygame.draw.rect(c, C.C_GOLD, (780, y, 460, 44), 1, border_radius=8)
        t(name, 794, y+22, 23, C.C_GOLD if active else C.C_TEXT, active, "midleft")
        t("‹", 1058, y+22, 31, C.C_GOLD if len(choices)>1 else C.C_PANEL_EDGE, True, "center")
        t(label(key, state.look.value(key)), 1139, y+22, 19, C.C_TEXT if len(choices)>1 else C.C_MUTED, False, "center")
        t("›", 1220, y+22, 31, C.C_GOLD if len(choices)>1 else C.C_PANEL_EDGE, True, "center")
    t("Экипировка заблокирована до нового боя." if state.locked else "Пробитие — доля урона мимо брони.", 780, 620, 19, C.C_MUTED)
    button((780, 642, 220, 49), "Случайный вид")
    button((1014, 642, 226, 49), "Сбросить")
    button((1014, 712, 226, 53), "Готово", True)
    t("Tab — боец · Вверх/вниз — поле · Влево/вправо — вариант", 40, 730, 22, C.C_MUTED)
    t("R — случайно · Esc / Enter — применить и вернуться", 40, 758, 20, C.C_MUTED)
