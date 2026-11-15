# -*- coding: utf-8 -*-
"""Разрешение атаки: шанс попадания, модификаторы, урон, перехват ZoC.

Всё считается в одном модуле — легко читать и легко менять баланс.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import config as C
from hexmap import distance
import morale
from units import Unit


def modifiers(att: Unit, dfn: Unit, battle, zoc_bonus: int = 0) -> list[tuple[str, int]]:
    """Список (название, вклад в шанс попадания) — показывается в панели."""
    mods: list[tuple[str, int]] = [("Атака " + att.type.name, att.type.hit)]

    if zoc_bonus:
        mods.append(("Перехват (ZoC)", zoc_bonus))

    m_att = morale.hit_mod(att)
    if m_att:
        mods.append((f"Дух ({morale.label(att.morale)})", m_att))

    atk_terrain = battle.map.at(att.pos)
    if atk_terrain.atk_bonus:
        mods.append((atk_terrain.name + " (позиция)", atk_terrain.atk_bonus))

    mods.append(("Защита цели", -dfn.type.defense))
    m_dfn = morale.def_mod(dfn)
    if m_dfn:
        mods.append((f"Дух цели ({morale.label(dfn.morale)})", -m_dfn))

    def_terrain = battle.map.at(dfn.pos)
    if def_terrain.def_bonus:
        mods.append((def_terrain.name + " (укрытие)", -def_terrain.def_bonus))
    if dfn.defending:
        mods.append(("Стойка", -dfn.type.defend_bonus))

    if att.ranged:
        if any(e.alive and e.side != att.side and distance(e.pos, att.pos) == 1
               for e in battle.units):
            mods.append(("Враг вплотную", -C.RANGED_MELEE_PENALTY))
    else:
        helpers = sum(1 for u in battle.units
                      if u.alive and u.side == att.side and u is not att
                      and distance(u.pos, dfn.pos) == 1)
        if helpers:
            mods.append(("Окружение", min(C.FLANK_MAX, helpers * C.FLANK_BONUS)))
    return mods


def hit_chance(att: Unit, dfn: Unit, battle, zoc_bonus: int = 0) -> int:
    total = sum(v for _, v in modifiers(att, dfn, battle, zoc_bonus=zoc_bonus))
    return max(C.HIT_MIN, min(C.HIT_MAX, total))


def attack_range(att: Unit, battle=None, pos=None) -> int:
    """Эффективная дальность атаки (стрелок на холме получает +1 гекс, до 4)."""
    rng = att.type.rng
    if att.ranged and battle is not None:
        p = att.pos if pos is None else pos
        if battle.map.at(p).key == "hill":
            rng += C.HILL_RANGE_BONUS
    return rng


def can_attack_from(att: Unit, from_pos, target_pos, battle=None) -> bool:
    """Проверка дистанции и отсутствия скал на линии выстрела."""
    if distance(from_pos, target_pos) > attack_range(att, battle, pos=from_pos):
        return False
    if att.ranged and battle is not None:
        return battle.map.has_line_of_sight(from_pos, target_pos)
    return True


def in_range(att: Unit, dfn: Unit, battle=None) -> bool:
    return can_attack_from(att, att.pos, dfn.pos, battle=battle)


def avg_damage(att: Unit) -> float:
    lo, hi = att.type.dmg
    return (lo + hi) / 2


@dataclass
class AttackResult:
    chance: int
    roll: int
    hit: bool
    crit: bool
    damage: int
    killed: bool


def _roll_attack(att: Unit, dfn: Unit, battle, rng: random.Random, zoc_bonus: int = 0) -> AttackResult:
    chance = hit_chance(att, dfn, battle, zoc_bonus=zoc_bonus)
    roll = rng.randint(1, 100)
    hit = roll <= chance
    crit = hit and roll <= C.CRIT_ROLL
    dmg = 0
    killed = False
    if hit:
        lo, hi = att.type.dmg
        dmg = rng.randint(lo, hi)
        if crit:
            dmg = int(round(dmg * C.CRIT_MULT))
        killed = dfn.take_damage(dmg)
        if killed:
            att.kills += 1
    return AttackResult(chance, roll, hit, crit, dmg, killed)


def resolve(att: Unit, dfn: Unit, battle, rng: random.Random) -> AttackResult:
    return _roll_attack(att, dfn, battle, rng, zoc_bonus=0)


def resolve_zoc(att: Unit, dfn: Unit, battle, rng: random.Random) -> AttackResult:
    """Свободный удар при попытке выйти из зоны контроля."""
    return _roll_attack(att, dfn, battle, rng, zoc_bonus=C.ZOC_HIT_BONUS)
