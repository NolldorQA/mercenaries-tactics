# -*- coding: utf-8 -*-
"""Простой ИИ бандитов (и автопилот для братьев в режиме демо).

Логика: перебрать все гексы, куда можно дойти, и оценить каждый
«ожидаемым уроном + позиция - опасность». Никакого планирования наперёд.
"""
from __future__ import annotations

import combat
from hexmap import distance


def _attack_score(unit, target, h, cost, battle) -> float:
    old = unit.pos
    unit.pos = h
    try:
        chance = combat.hit_chance(unit, target, battle)
    finally:
        unit.pos = old
    lo, hi = unit.type.dmg
    ev = chance / 100.0 * (lo + hi) / 2
    score = ev
    if target.hp <= hi:                       # шанс добить
        score += 26 * chance / 100.0
    score += (1.0 - target.hp_frac) * 10      # добиваем раненых
    if target.ranged:
        score += 6                            # выносим стрелков
    if target.type.key == "chief":
        score += 4
    terr = battle.map.at(h)
    score += terr.def_bonus * 0.25 + terr.atk_bonus * 0.2
    enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    danger = sum(1 for e in enemies if distance(h, e.pos) == 1)
    score -= danger * (4.0 if unit.ranged else 1.2)
    if unit.ranged and 2 <= distance(h, target.pos) <= 3:
        score += 4
    score -= cost * 0.3
    return score


def _approach_score(unit, h, cost, battle) -> float:
    enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    if not enemies:
        return -999.0
    dists = [distance(h, e.pos) for e in enemies]
    if unit.ranged:
        want = min(abs(d - 2) for d in dists)     # держим дистанцию 2
    else:
        want = min(dists) - 1                     # вплотную
    terr = battle.map.at(h)
    danger = sum(1 for d in dists if d == 1)
    return -want * 5.0 + terr.def_bonus * 0.3 - danger * (3.0 if unit.ranged else 0.5) - cost * 0.2


def plan(unit, battle) -> list:
    """Вернуть сценарий хода: [('move', path), ('attack', target) | ('defend', None)]."""
    reach = battle.reachable_for(unit)
    enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    if not enemies:
        return [("defend", None)]

    best_attack = None
    for h, cost in reach.items():
        for target in enemies:
            if distance(h, target.pos) <= unit.type.rng:
                s = _attack_score(unit, target, h, cost, battle) + battle.rng.uniform(0, 2)
                if best_attack is None or s > best_attack[0]:
                    best_attack = (s, h, target)

    steps: list = []
    if best_attack:
        _, h, target = best_attack
        if h != unit.pos:
            path = battle.map.path(unit.pos, h, unit.type.move, battle.pass_blocked(unit))
            if len(path) > 1:
                steps.append(("move", path))
        steps.append(("attack", target))
        return steps

    best_pos = None
    for h, cost in reach.items():
        s = _approach_score(unit, h, cost, battle) + battle.rng.uniform(0, 1.5)
        if best_pos is None or s > best_pos[0]:
            best_pos = (s, h)
    h = best_pos[1]
    if h != unit.pos:
        path = battle.map.path(unit.pos, h, unit.type.move, battle.pass_blocked(unit))
        if len(path) > 1:
            steps.append(("move", path))
    steps.append(("defend", None))
    return steps
