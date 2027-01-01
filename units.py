# -*- coding: utf-8 -*-
"""Типы бойцов и сам боец.

Здоровье, боевой дух, прочность экипировки и эффективные параметры.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import config as C
from appearance import FighterLook, default_look
from equipment_rules import stats_for, validate_equipment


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
    resolve: int = 50
    leader: bool = False


TYPES: dict[str, UnitType] = {
    # --- братья (игрок) ---
    #                 имя          HP  атака защ  урон      ход дальн иконка
    "recruit": UnitType("recruit", "Новобранец", 40, 60, 10, (14, 22), 4, 1, "sword",
                        desc="Дёшево и сердито. Держится в строю — живёт дольше.", resolve=42),
    "veteran": UnitType("veteran", "Ветеран", 50, 70, 20, (20, 31), 4, 1, "hammer",
                        desc="Вдохновляет соседних бойцов и устойчив к панике.", resolve=78, leader=True),
    "shield": UnitType("shield", "Щитоносец", 60, 55, 25, (13, 21), 3, 1, "shield",
                       defend_bonus=C.SHIELD_DEFEND_BONUS,
                       desc="Танк. В стойке почти не пробить, держит фланг.", resolve=62),
    "archer": UnitType("archer", "Лучник", 35, 65, 5, (15, 25), 4, 3, "bow",
                       desc="Стреляет издалека. Враг вплотную сбивает прицел.", resolve=48),
    # --- бандиты (ИИ) ---
    "bandit": UnitType("bandit", "Бандит", 38, 55, 8, (13, 21), 4, 1, "sword",
                       desc="Опасен толпой, может дрогнуть в одиночку.", resolve=40),
    "thug": UnitType("thug", "Головорез", 47, 65, 15, (17, 28), 4, 1, "cleaver",
                     desc="Крепкий боец ближнего боя.", resolve=58),
    "poacher": UnitType("poacher", "Браконьер", 32, 60, 5, (13, 21), 4, 3, "bow",
                        desc="Стреляет издалека, вблизи хилый.", resolve=45),
    "chief": UnitType("chief", "Вожак", 61, 66, 22, (20, 31), 3, 1, "crown",
                      desc="Вожак поддерживает боевой дух банды.", resolve=82, leader=True),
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
    morale: int = 0
    escaped: bool = False
    body_armor: int = field(init=False)
    head_armor: int = field(init=False)

    def __post_init__(self):
        self.hp = self.type.hp if self.hp is None else max(0, min(self.hp, self.type.hp))
        if not self.alive:
            self.hp = 0
        self.alive = self.hp > 0
        if self.look is None:
            self.look = default_look(self.uid, self.type.key)
        validate_equipment(self.type.key, self.look.equipment)
        self.body_armor = self.loadout.body
        self.head_armor = self.loadout.head
        self.morale = max(-3, min(1, self.morale))
        if not self.alive:
            self.escaped = False

    @property
    def loadout(self):
        return stats_for(self.type, self.look.equipment)

    def set_cosmetic(self, look: FighterLook):
        """В бою меняется только внешность; прочность и комплект остаются."""
        if look.equipment != self.look.equipment:
            raise ValueError("Экипировку можно менять только до боя")
        self.look = look

    @property
    def active(self) -> bool:
        return self.alive and not self.escaped

    @property
    def fleeing(self) -> bool:
        return self.active and self.morale == -3

    @property
    def leader(self) -> bool:
        return self.type.leader

    @property
    def can_flee_move(self) -> bool:
        return self.fleeing and not self.moved and not self.acted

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
        return self.active and not self.fleeing and not self.moved and not self.acted

    @property
    def can_act(self) -> bool:
        return self.active and not self.fleeing and not self.acted

    @property
    def color(self) -> tuple:
        return C.C_PLAYER if self.side == "player" else C.C_ENEMY

    @property
    def dark(self) -> tuple:
        return C.C_PLAYER_DARK if self.side == "player" else C.C_ENEMY_DARK

    def status_text(self) -> str:
        if not self.alive:
            return "погиб"
        if self.escaped:
            return "ушёл"
        if self.fleeing:
            return "бежит"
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
        if not self.active:
            return False
        self.hp -= amount
        self.flash = 0.35
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False


def make_side(side: str, roster: list[str], positions: list[tuple[int, int]],
              rng: random.Random, start_uid: int = 0, seed: int = 0,
              looks: dict | None = None) -> list[Unit]:
    if len(roster) != len(positions) or len(set(positions)) != len(positions):
        raise ValueError("Каждому бойцу нужна уникальная позиция высадки")
    names = BROTHER_NAMES if side == "player" else BANDIT_NAMES
    pool = names[:]
    rng.shuffle(pool)
    units = []
    for i, (key, pos) in enumerate(zip(roster, positions)):
        t = TYPES[key]
        nm = pool[i % len(pool)]
        uid = start_uid + i
        look = (looks or {}).get((uid, key), default_look(uid, key, seed))
        units.append(Unit(uid=uid, type=t, side=side, pos=pos, name=nm, look=look,
                          facing=1 if side == "player" else -1))
    return units

