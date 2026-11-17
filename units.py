# -*- coding: utf-8 -*-
"""Типы бойцов и сам боец."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import config as C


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
    resolve: int = 50   # стойкость (базовый шанс выдержать проверку боевого духа, %)
    defend_bonus: int = C.DEFEND_BONUS
    desc: str = ""
    sprite: str | None = None


TYPES: dict[str, UnitType] = {
    # --- братья (игрок) ---
    #                 имя          HP  атака защ  урон      ход дальн иконка  стойк
    "recruit": UnitType("recruit", "Новобранец", 40, 60, 10, (14, 22), 4, 1, "sword", resolve=42,
                        desc="Дёшево и сердито. Держится в строю — живёт дольше.",
                        sprite="recruit"),
    "veteran": UnitType("veteran", "Ветеран", 50, 70, 20, (20, 31), 4, 1, "hammer", resolve=78,
                        desc="Бьёт больно и попадает часто. Вдохновляет новичков рядом.",
                        sprite="veteran"),
    "shield": UnitType("shield", "Щитоносец", 60, 55, 25, (13, 21), 3, 1, "shield", resolve=62,
                       defend_bonus=C.SHIELD_DEFEND_BONUS,
                       desc="Танк. В стойке почти не пробить, держит фланг.",
                       sprite="tank"),
    "archer": UnitType("archer", "Лучник", 35, 65, 5, (15, 25), 4, 3, "bow", resolve=48,
                       desc="Достаёт на 3 гекса (с холма — на 4). Враг вплотную сбивает прицел.",
                       sprite="archer"),
    # --- бандиты (ИИ) ---
    "bandit": UnitType("bandit", "Бандит", 38, 55, 8, (13, 21), 4, 1, "sword", resolve=40,
                       desc="Мясо. Опасен только толпой, легко дрогнет.",
                       sprite="bandit"),
    "thug": UnitType("thug", "Головорез", 47, 65, 15, (17, 28), 4, 1, "cleaver", resolve=58,
                     desc="Крепкий melee, ищет раненых."),
    "poacher": UnitType("poacher", "Браконьер", 32, 60, 5, (13, 21), 4, 3, "bow", resolve=45,
                        desc="Стреляет издалека, вблизи хилый.",
                        sprite="poacher"),
    "chief": UnitType("chief", "Вожак", 61, 66, 22, (20, 31), 3, 1, "crown", resolve=82,
                      desc="Босс банды. Удерживает сброд от бегства, пока жив."),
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
    hp: int = 0
    morale: int = 0           # +1 воодушевлён | 0 спокоен | -1 встревожен | -2 сломлен | -3 бежит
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

    def __post_init__(self):
        if self.hp <= 0:
            self.hp = self.type.hp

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
    def leader(self) -> bool:
        return self.type.key in ("veteran", "chief")

    @property
    def fleeing(self) -> bool:
        return self.alive and self.morale <= -3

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
        self.hp -= amount
        self.flash = 0.35
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False


def make_side(side: str, roster: list[str], positions: list[tuple[int, int]],
              rng: random.Random, start_uid: int = 0) -> list[Unit]:
    names = BROTHER_NAMES if side == "player" else BANDIT_NAMES
    pool = names[:]
    rng.shuffle(pool)
    units = []
    for i, (key, pos) in enumerate(zip(roster, positions)):
        t = TYPES[key]
        nm = pool[i % len(pool)]
        facing = 1 if side == "player" else -1
        units.append(Unit(uid=start_uid + i, type=t, side=side, pos=pos, name=nm, facing=facing))
    return units
