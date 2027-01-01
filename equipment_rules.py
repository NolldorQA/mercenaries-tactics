"""Единый каталог боевых свойств экипировки, без зависимости от Pygame.

Классовые характеристики в units.py соответствуют штатному комплекту.
При замене вычитаем вклад штатного предмета и прибавляем вклад нового.
Прочность и пробитие — абсолютные свойства, а не поправки к классу.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from appearance import Equipment, DEFAULT_GEAR, options


@dataclass(frozen=True)
class WeaponSpec:
    damage: tuple[int, int]
    accuracy: int
    reach: int
    pierce: int
    weight: int


@dataclass(frozen=True)
class ArmorSpec:
    durability: int
    weight: int
    accuracy: int = 0


@dataclass(frozen=True)
class ShieldSpec:
    defense: int
    guard: int
    weight: int


WEAPONS = {
    "sword": WeaponSpec((14, 22), 0, 1, 25, 2),
    "axe": WeaponSpec((15, 25), -4, 1, 32, 3),
    "hammer": WeaponSpec((16, 26), -5, 1, 46, 3),
    "spear": WeaponSpec((12, 20), 6, 2, 22, 3),
    "dagger": WeaponSpec((10, 17), 9, 1, 50, 1),
    "cleaver": WeaponSpec((16, 24), -2, 1, 20, 2),
    "bow": WeaponSpec((15, 25), 0, 3, 20, 2),
    "crossbow": WeaponSpec((19, 29), -6, 4, 42, 4),
}
BODY_ARMOR = {
    "cloth": ArmorSpec(0, 0),
    "padded": ArmorSpec(8, 1),
    "leather": ArmorSpec(12, 2),
    "mail": ArmorSpec(20, 4),
    "plate": ArmorSpec(30, 6),
}
HELMETS = {
    "none": ArmorSpec(0, 0),
    "hood": ArmorSpec(3, 0),
    "leather": ArmorSpec(6, 1),
    "nasal": ArmorSpec(10, 1),
    "open": ArmorSpec(14, 2),
    "closed": ArmorSpec(20, 3, -4),
}
SHIELDS = {
    "none": ShieldSpec(0, 0, 0),
    "round": ShieldSpec(5, 5, 1),
    "kite": ShieldSpec(8, 10, 2),
    "heater": ShieldSpec(7, 8, 2),
}


@dataclass(frozen=True)
class LoadoutStats:
    hit: int
    defense: int
    guard: int
    damage: tuple[int, int]
    move: int
    reach: int
    pierce: int
    weight: int
    body: int
    head: int


def validate_equipment(role: str, gear: Equipment):
    for field in ("weapon", "armor", "helmet", "shield"):
        if getattr(gear, field) not in options(field, role):
            raise ValueError(f"Несовместимая экипировка {role}: {field}")


def weight(gear: Equipment) -> int:
    return sum((WEAPONS[gear.weapon].weight, BODY_ARMOR[gear.armor].weight,
                HELMETS[gear.helmet].weight, SHIELDS[gear.shield].weight))


@lru_cache(maxsize=512)
def stats_for(unit_type, gear: Equipment) -> LoadoutStats:
    default = DEFAULT_GEAR.get(unit_type.key, Equipment())
    w, old_w = WEAPONS[gear.weapon], WEAPONS[default.weapon]
    h, old_h = HELMETS[gear.helmet], HELMETS[default.helmet]
    sh, old_sh = SHIELDS[gear.shield], SHIELDS[default.shield]
    body = BODY_ARMOR[gear.armor]
    total_weight = weight(gear)
    lo = max(1, unit_type.dmg[0] + w.damage[0] - old_w.damage[0])
    hi = max(lo, unit_type.dmg[1] + w.damage[1] - old_w.damage[1])
    return LoadoutStats(
        hit=unit_type.hit + w.accuracy - old_w.accuracy + h.accuracy - old_h.accuracy,
        defense=max(0, unit_type.defense + sh.defense - old_sh.defense),
        guard=max(0, unit_type.defend_bonus + sh.guard - old_sh.guard),
        damage=(lo, hi),
        move=max(2, min(5, unit_type.move + weight(default)//3 - total_weight//3)),
        reach=w.reach, pierce=w.pierce, weight=total_weight,
        body=body.durability, head=h.durability,
    )


def split_damage(raw: int, pierce: int, armor: int) -> tuple[int, int]:
    """HP, износ брони (сумма равна исходному урону; хотя бы 1 HP на попадание)."""
    if raw < 0 or armor < 0 or not 0 <= pierce <= 100:
        raise ValueError("Некорректные параметры повреждения")
    if not raw:
        return 0, 0
    direct = max(1, (raw*pierce + 99)//100)
    absorbed = min(armor, raw-direct)
    return raw-absorbed, absorbed
