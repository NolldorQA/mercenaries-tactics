"""Данные внешности и экипировки, независимые от Pygame и боевых правил."""
from __future__ import annotations

from dataclasses import dataclass, replace
import random

SKIN = {
    "light": ("Светлая", (235, 192, 151)),
    "fair": ("Бледная", (218, 166, 133)),
    "olive": ("Оливковая", (183, 147, 104)),
    "tan": ("Смуглая", (174, 115, 78)),
    "brown": ("Коричневая", (133, 87, 58)),
    "deep": ("Тёмная", (92, 60, 45)),
}
HAIR_COLOR = {
    "black": ("Чёрный", (46, 39, 33)),
    "brown": ("Каштановый", (91, 60, 40)),
    "blond": ("Русый", (181, 147, 86)),
    "red": ("Рыжий", (156, 71, 38)),
    "gray": ("Седой", (150, 151, 141)),
}
HAIR = {"bald": "Лысина", "short": "Короткие", "swept": "Зачёс", "long": "Длинные", "crest": "Гребень"}
BEARD = {"none": "Без бороды", "stubble": "Щетина", "short": "Короткая", "long": "Длинная", "braided": "Плетёная"}
TATTOO = {"none": "Нет", "stripes": "Полосы", "geometric": "Геометрия", "cheek": "Знаки на щеке"}
SCAR = {"none": "Нет", "brow": "На брови", "cheek": "На щеке", "nose": "На переносице"}
HELMET = {"none": "Без шлема", "hood": "Капюшон", "leather": "Кожаный", "nasal": "С наносником",
          "open": "Открытый стальной", "closed": "Закрытый стальной"}
ARMOR = {"cloth": "Туника", "padded": "Стёганка", "leather": "Кожаный доспех", "mail": "Кольчуга", "plate": "Латный доспех"}
WEAPON = {"sword": "Меч", "axe": "Топор", "hammer": "Молот", "spear": "Копьё", "dagger": "Кинжал",
          "cleaver": "Тесак", "bow": "Лук", "crossbow": "Арбалет"}
SHIELD = {"none": "Без щита", "round": "Круглый", "kite": "Каплевидный", "heater": "Треугольный"}
MELEE = ("sword", "axe", "hammer", "spear", "dagger", "cleaver")
RANGED = ("bow", "crossbow")
RANGED_ROLES = ("archer", "poacher")

# Порядок полей используется редактором. Каталоги хранят стабильные ключи.
FIELDS = (
    ("skin", "Цвет кожи", SKIN), ("hair", "Причёска", HAIR),
    ("hair_color", "Цвет волос", HAIR_COLOR), ("beard", "Борода", BEARD),
    ("tattoo", "Татуировки", TATTOO), ("scar", "Шрамы", SCAR),
    ("helmet", "Шлем", HELMET), ("armor", "Броня", ARMOR),
    ("weapon", "Оружие", WEAPON), ("shield", "Щит", SHIELD),
)


@dataclass(frozen=True)
class Appearance:
    skin: str = "olive"
    hair: str = "short"
    hair_color: str = "brown"
    beard: str = "short"
    tattoo: str = "none"
    scar: str = "none"


@dataclass(frozen=True)
class Equipment:
    helmet: str = "none"
    armor: str = "cloth"
    weapon: str = "sword"
    shield: str = "none"


@dataclass(frozen=True)
class FighterLook:
    appearance: Appearance = Appearance()
    equipment: Equipment = Equipment()

    def value(self, field: str) -> str:
        return getattr(self.appearance if field in Appearance.__dataclass_fields__ else self.equipment, field)

    def with_value(self, field: str, value: str, role: str) -> FighterLook:
        if value not in options(field, role):
            raise ValueError(f"Недопустимый вариант {field}: {value}")
        if field in Appearance.__dataclass_fields__:
            return replace(self, appearance=replace(self.appearance, **{field: value}))
        return replace(self, equipment=replace(self.equipment, **{field: value}))


def options(field: str, role: str) -> tuple[str, ...]:
    if field == "weapon":
        return RANGED if role in RANGED_ROLES else MELEE
    if field == "shield" and role in RANGED_ROLES:
        return ("none",)
    return tuple(next(catalog for key, _, catalog in FIELDS if key == field))


def label(field: str, key: str) -> str:
    value = next(catalog for name, _, catalog in FIELDS if name == field)[key]
    return value[0] if isinstance(value, tuple) else value


DEFAULT_GEAR = {
    "veteran": Equipment("nasal", "mail", "hammer", "none"),
    "shield": Equipment("open", "mail", "sword", "kite"),
    "archer": Equipment("none", "padded", "bow", "none"),
    "recruit": Equipment("none", "leather", "sword", "round"),
    "chief": Equipment("closed", "plate", "axe", "heater"),
    "thug": Equipment("leather", "leather", "cleaver", "none"),
    "bandit": Equipment("none", "cloth", "axe", "none"),
    "poacher": Equipment("hood", "cloth", "bow", "none"),
}


def default_look(uid: int, role: str, seed: int = 0) -> FighterLook:
    # Отдельный RNG: внешний вид не сдвигает карту, имена, ИИ и боевые броски.
    rng = random.Random((seed * 1009) ^ (uid * 65537) ^ 0xC0FFEE)
    a = Appearance(rng.choice(tuple(SKIN)), rng.choice(tuple(HAIR)),
                   rng.choice(tuple(HAIR_COLOR)), rng.choice(tuple(BEARD)),
                   rng.choice(("none", "none", "stripes", "geometric", "cheek")),
                   rng.choice(("none", "none", "brow", "cheek", "nose")))
    return FighterLook(a, DEFAULT_GEAR.get(role, Equipment()))


def random_look(role: str, rng: random.Random) -> FighterLook:
    look = default_look(0, role)
    for field, _, _ in FIELDS:
        look = look.with_value(field, rng.choice(options(field, role)), role)
    return look
