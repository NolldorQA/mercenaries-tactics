# -*- coding: utf-8 -*-
"""Разрешение атаки: шанс попадания, модификаторы, урон.

Всё считается одной функцией — легко читать и легко менять баланс.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import config as C
from hexmap import distance
from units import Unit
from equipment_rules import split_damage
import morale


def modifiers(att: Unit, dfn: Unit, battle, zoc_bonus: int = 0) -> list[tuple[str, int]]:
    """Список (название, вклад в шанс попадания) — показывается в панели."""
    mods: list[tuple[str, int]] = [("Атака " + att.type.name, att.loadout.hit)]

    if zoc_bonus:
        mods.append(("Перехват (ZoC)", zoc_bonus))
    m = morale.hit_mod(att)
    if m:
        mods.append(("Боевой дух атаки", m))

    atk_terrain = battle.map.at(att.pos)
    if atk_terrain.atk_bonus:
        mods.append((atk_terrain.name + " (позиция)", atk_terrain.atk_bonus))

    mods.append(("Защита цели", -dfn.loadout.defense))
    m = morale.def_mod(dfn)
    if m:
        mods.append(("Боевой дух цели", -m))
    def_terrain = battle.map.at(dfn.pos)
    if def_terrain.def_bonus:
        mods.append((def_terrain.name + " (укрытие)", -def_terrain.def_bonus))
    if dfn.defending:
        mods.append(("Стойка", -dfn.loadout.guard))

    if att.ranged:
        if any(e.active and not e.fleeing and e.side != att.side and distance(e.pos, att.pos) == 1
               for e in battle.units):
            mods.append(("Враг вплотную", -C.RANGED_MELEE_PENALTY))
    else:
        helpers = sum(1 for u in battle.units
                      if u.active and not u.fleeing and u.side == att.side and u is not att
                      and distance(u.pos, dfn.pos) == 1)
        if helpers:
            mods.append(("Окружение", min(C.FLANK_MAX, helpers * C.FLANK_BONUS)))
    return mods


def hit_chance(att: Unit, dfn: Unit, battle, zoc_bonus: int = 0) -> int:
    total = sum(v for _, v in modifiers(att, dfn, battle, zoc_bonus))
    return max(C.HIT_MIN, min(C.HIT_MAX, total))


def attack_range(att: Unit, battle=None, pos=None) -> int:
    """Дальность оружия; холм добавляет +1 стрелкам, но не копейщикам."""
    rng = att.loadout.reach
    if att.ranged and battle is not None:
        p = att.pos if pos is None else pos
        if battle.map.at(p).key == "hill":
            rng += C.HILL_RANGE_BONUS
    return rng


def can_attack_from(att: Unit, from_pos, target_pos, battle=None) -> bool:
    """Проверка дистанции и отсутствия скал на линии выстрела."""
    d = distance(from_pos, target_pos)
    if not 1 <= d <= attack_range(att, battle, pos=from_pos):
        return False
    if d > 1 and battle is not None:
        return battle.map.has_line_of_sight(from_pos, target_pos)
    return True


def in_range(att: Unit, dfn: Unit, battle=None) -> bool:
    return can_attack_from(att, att.pos, dfn.pos, battle=battle)


def avg_damage(att: Unit) -> float:
    lo, hi = att.loadout.damage
    return (lo + hi) / 2


def damage_preview(att: Unit, dfn: Unit) -> tuple[int, int]:
    """Диапазон потери HP на обычном попадании с учётом обеих зон брони."""
    lo, hi = att.loadout.damage
    pools = (dfn.head_armor, dfn.body_armor)
    return (min(split_damage(lo, att.loadout.pierce, p)[0] for p in pools),
            max(split_damage(hi, att.loadout.pierce, p)[0] for p in pools))


def expected_damage(att: Unit, dfn: Unit) -> tuple[float, float]:
    """Оценка ИИ на попадание (без крита): отдельно здоровье и износ."""
    raw = round(avg_damage(att))
    h_hp,h_armor = split_damage(raw, att.loadout.pierce, dfn.head_armor)
    b_hp,b_armor = split_damage(raw, att.loadout.pierce, dfn.body_armor)
    head = C.HEAD_HIT_CHANCE/100
    return h_hp*head+b_hp*(1-head), h_armor*head+b_armor*(1-head)


@dataclass(frozen=True)
class AttackResult:
    chance: int
    roll: int
    hit: bool
    crit: bool
    damage: int              # фактически потерянное HP (не выше оставшегося)
    killed: bool
    raw_damage: int = 0
    armor_damage: int = 0
    location: str | None = None


def resolve(att: Unit, dfn: Unit, battle, rng: random.Random, zoc_bonus: int = 0) -> AttackResult:
    chance = hit_chance(att, dfn, battle, zoc_bonus)
    roll = rng.randint(1, 100)
    if roll > chance:
        return AttackResult(chance, roll, False, False, 0, False)
    crit = roll <= C.CRIT_ROLL
    lo, hi = att.loadout.damage
    raw = rng.randint(lo, hi)
    if crit:
        raw = int(round(raw * C.CRIT_MULT))
    location = "head" if crit or rng.randint(1, 100) <= C.HEAD_HIT_CHANCE else "body"
    pool_name = "head_armor" if location == "head" else "body_armor"
    hp_damage, armor_damage = split_damage(raw, att.loadout.pierce, getattr(dfn, pool_name))
    setattr(dfn, pool_name, getattr(dfn, pool_name)-armor_damage)
    damage = min(dfn.hp, hp_damage)
    killed = dfn.take_damage(damage)
    if killed:
        att.kills += 1
    return AttackResult(chance, roll, True, crit, damage, killed, raw, armor_damage, location)
