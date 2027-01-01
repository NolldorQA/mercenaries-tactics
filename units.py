# -*- coding: utf-8 -*-
"""Типы бойцов и сам боец.

Правила намеренно простые: здоровье, атака, защита, урон, движение, дальность.
Никакой усталости, морали и брони — это прототип.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import config as C
from appearance import FighterLook, default_look


@dataclass(frozen=True)
class UnitType:
    key: str
    name: str
    hp: int
    hit: int            # базовый шанс попадания, %
    defense: int        # вычитается из шанса попадания врага
    dmg: tuple[int, int]
    move: int           # очки движения за ход
    rng: int            # дальность атаки в гексах (1 = ближний бой)
    icon: str           # sword | shield | bow | hammer | cleaver | crown
    defend_bonus: int = C.DEFEND_BONUS
    desc: str = ""


TYPES: dict[str, UnitType] = {
    # --- братья (игрок) ---
    #                 имя          HP  атака защ  урон      ход дальн иконка
    "recruit": UnitType("recruit", "Новобранец", 40, 60, 10, (14, 22), 4, 1, "sword",
                        desc="Дёшево и сердито. Держится в строю — живёт дольше."),
    "veteran": UnitType("veteran", "Ветеран", 50, 70, 20, (20, 31), 4, 1, "hammer",
                        desc="Бьёт больно и попадает часто. Береги его."),
    "shield": UnitType("shield", "Щитоносец", 60, 55, 25, (13, 21), 3, 1, "shield",
                       defend_bonus=C.SHIELD_DEFEND_BONUS,
                       desc="Танк. В стойке почти не пробить, держит фланг."),
    "archer": UnitType("archer", "Лучник", 35, 65, 5, (15, 25), 4, 3, "bow",
                       desc="Достаёт на 3 гекса. Враг вплотную сбивает прицел."),
    # --- бандиты (ИИ) ---
    "bandit": UnitType("bandit", "Бандит", 38, 55, 8, (13, 21), 4, 1, "sword",
                       desc="Мясо. Опасен только толпой."),
    "thug": UnitType("thug", "Головорез", 47, 65, 15, (17, 28), 4, 1, "cleaver",
                     desc="Крепкий melee, ищет раненых."),
    "poacher": UnitType("poacher", "Браконьер", 32, 60, 5, (13, 21), 4, 3, "bow",
                        desc="Стреляет издалека, вблизи хилый."),
    "chief": UnitType("chief", "Вожак", 61, 66, 22, (20, 31), 3, 1, "crown",
                      desc="Босс банды. Зазевавшегося убивает с двух ударов."),
}

BROTHER_NAMES = ["Грим", "Хальвар", "Ульф", "Бьорн", "Сигурд", "Рагнар", "Торвальд",
                 "Эрик", "Харек", "Лейф", "Стен", "Одд", "Ингвар", "Хальдан"]
BANDIT_NAMES = ["Кривой", "Крыса", "Хромой", "Ржавый", "Секатор", "Одноглазый",
                "Барсук", "Свистун", "Гнилой", "Тесак", "Ворон", "Клык"]

# стартовые составы
PLAYER_ROSTER = ["veteran", "shield", "archer", "recruit", "recruit"]
ENEMY_ROSTER = ["chief", "thug", "bandit", "bandit", "poacher"]


@dataclass(eq=False)
class Unit:
    uid: int
    type: UnitType
    side: str                 # 'player' | 'enemy'
    pos: tuple[int, int]
    name: str
    hp: int | None = None
    moved: bool = False       # уже перемещался в этом ходу
    acted: bool = False       # уже атаковал/встал в стойку -> ход окончен
    defending: bool = False
    alive: bool = True
    kills: int = 0
    # визуальное состояние
    offset: tuple[float, float] = (0.0, 0.0)
    flash: float = 0.0
    death_t: float = 0.0
    facing: int = 1
    tags: list = field(default_factory=list)
    look: FighterLook | None = None
    reaction_t: float = 0.0

    def __post_init__(self):
        self.hp = self.type.hp if self.hp is None else max(0, min(self.hp, self.type.hp))
        if not self.alive:
            self.hp = 0
        self.alive = self.hp > 0
        if self.look is None:
            self.look = default_look(self.uid, self.type.key)

    # --- свойства -----------------------------------------------------------
    @property
    def max_hp(self) -> int:
        return self.type.hp

    @property
    def hp_frac(self) -> float:
        return max(0.0, self.hp / self.max_hp)

    @property
    def ranged(self) -> bool:
        return self.type.rng > 1

    @property
    def done(self) -> bool:
        return self.acted

    @property
    def can_move(self) -> bool:
        return self.alive and not self.moved and not self.acted

    @property
    def can_act(self) -> bool:
        return self.alive and not self.acted

    @property
    def color(self) -> tuple:
        return C.C_PLAYER if self.side == "player" else C.C_ENEMY

    @property
    def dark(self) -> tuple:
        return C.C_PLAYER_DARK if self.side == "player" else C.C_ENEMY_DARK

    def status_text(self) -> str:
        if not self.alive:
            return "погиб"
        if self.acted:
            return "походил"
        if self.moved:
            return "переместился"
        return "готов"

    def reset_turn(self):
        self.moved = False
        self.acted = False
        self.defending = False

    def take_damage(self, amount: int) -> bool:
        """Возвращает True, если удар убил."""
        if amount < 0:
            raise ValueError("Урон не может быть отрицательным")
        if not self.alive:
            return False
        self.hp -= amount
        self.flash = 0.35
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False


def make_side(side: str, roster: list[str], positions: list[tuple[int, int]],
              rng: random.Random, start_uid: int = 0) -> list[Unit]:
    if len(roster) != len(positions) or len(set(positions)) != len(positions):
        raise ValueError("Каждому бойцу нужна уникальная позиция высадки")
    names = BROTHER_NAMES if side == "player" else BANDIT_NAMES
    pool = names[:]
    rng.shuffle(pool)
    units = []
    for i, (key, pos) in enumerate(zip(roster, positions)):
        t = TYPES[key]
        nm = pool[i % len(pool)]
        units.append(Unit(uid=start_uid + i, type=t, side=side, pos=pos, name=nm,
                          facing=1 if side == "player" else -1))
    return units

