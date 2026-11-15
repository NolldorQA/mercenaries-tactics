# -*- coding: utf-8 -*-
"""ИИ бандитов (и автопилот для братьев в режиме демо) с учётом ZoC и боевого духа."""
from __future__ import annotations

import combat
import config as C
from hexmap import distance
import morale


def _zoc_exit_penalty(unit, path: list, battle) -> float:
    """Штраф за выход из вражеских ZoC по ходу маршрута."""
    if len(path) < 2:
        return 0.0
    penalty = 0.0
    for step_hex in path[:-1]:
        holders = battle.zoc_holders_at(step_hex, unit.side)
        for att in holders:
            chance = combat.hit_chance(att, unit, battle, zoc_bonus=C.ZOC_HIT_BONUS) / 100.0
            lo, hi = att.type.dmg
            ev = chance * (lo + hi) / 2.0
            penalty += ev * 1.6 + chance * (14.0 if unit.hp <= hi else 6.0)
    return penalty


def _attack_score(unit, target, h, cost, path, battle) -> float:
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
        score += 7                            # выносим и связываем стрелков
    if target.type.key in ("chief", "veteran"):
        score += 5                            # убийство лидера обрушит мораль врага
    if target.morale < 0 and not target.fleeing:
        score += abs(target.morale) * 3.0     # дожимаем дрогнувших

    terr = battle.map.at(h)
    score += terr.def_bonus * 0.25 + terr.atk_bonus * 0.2

    enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    engaged_by = [e for e in enemies if distance(h, e.pos) == 1 and not e.fleeing]

    if unit.ranged:
        score -= len(engaged_by) * 8.0
        if terr.key == "hill":
            score += 3.0
        max_rng = combat.attack_range(unit, battle, pos=h)
        if 2 <= distance(h, target.pos) <= max_rng:
            score += 4
        if terr.key == "hill":
            score += 2.5
    else:
        locked_ranged = sum(1 for e in engaged_by if e.ranged)
        score += locked_ranged * 5.5
        if len(engaged_by) >= 3:
            score -= (len(engaged_by) - 2) * 3.0

    score -= _zoc_exit_penalty(unit, path, battle)
    score -= cost * 0.3
    return score


def _approach_score(unit, h, cost, path, battle) -> float:
    enemies = [e for e in battle.units if e.alive and e.side != unit.side and not e.fleeing]
    if not enemies:
        enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    if not enemies:
        return -999.0
    dists = [distance(h, e.pos) for e in enemies]
    if unit.ranged:
        want = min(abs(d - 2) for d in dists)
    else:
        want = min(dists) - 1
    terr = battle.map.at(h)
    engaged_by = [e for e in enemies if distance(h, e.pos) == 1]

    score = -want * 5.0 + terr.def_bonus * 0.35 - cost * 0.2
    if unit.ranged:
        score -= len(engaged_by) * 8.0
        if terr.key == "hill":
            score += 3.0
    else:
        score += sum(4.0 for e in engaged_by if e.ranged)
        if len(engaged_by) >= 3:
            score -= (len(engaged_by) - 2) * 2.5

    score -= _zoc_exit_penalty(unit, path, battle)
    return score


def plan(unit, battle) -> list:
    """Вернуть сценарий хода: [('move', path), ('attack', target) | ('defend', None) | ('pass', None)]."""
    if unit.fleeing:
        return morale.plan_flee(unit, battle)

    reach = battle.reachable_for(unit)
    enemies = [e for e in battle.units if e.alive and e.side != unit.side]
    if not enemies:
        return [("defend", None)]

    zoc = battle.enemy_zoc_hexes(unit.side)
    blocked = battle.pass_blocked(unit)
    paths = {h: (battle.map.path(unit.pos, h, unit.type.move, blocked, zoc) if h != unit.pos else [unit.pos])
             for h in reach}

    best_attack = None
    for h, cost in reach.items():
        path = paths[h]
        if not path:
            continue
        for target in enemies:
            if combat.can_attack_from(unit, h, target.pos, battle):
                s = _attack_score(unit, target, h, cost, path, battle) + battle.rng.uniform(0, 2)
                if best_attack is None or s > best_attack[0]:
                    best_attack = (s, h, target, path)

    steps: list = []
    if best_attack:
        _, h, target, path = best_attack
        if h != unit.pos and len(path) > 1:
            steps.append(("move", path))
        steps.append(("attack", target))
        return steps

    best_pos = None
    for h, cost in reach.items():
        path = paths[h]
        if not path:
            continue
        s = _approach_score(unit, h, cost, path, battle) + battle.rng.uniform(0, 1.5)
        if best_pos is None or s > best_pos[0]:
            best_pos = (s, h, path)

    if best_pos:
        _, h, path = best_pos
        if h != unit.pos and len(path) > 1:
            steps.append(("move", path))
    steps.append(("defend", None))
    return steps
