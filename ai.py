"""ИИ оценивает выстрелы, позиции, угрозу перехвата и прикрытие."""
from __future__ import annotations

import combat
import config as C
import morale
from hexmap import distance


def _route_risk(unit, path, battle):
    old = unit.pos
    risk = 0.0
    try:
        for h in path[:-1]:
            unit.pos = h
            for attacker in battle.zoc_holders_at(h, unit.side):
                chance = combat.hit_chance(attacker, unit, battle, C.ZOC_HIT_BONUS) / 100
                hp, wear = combat.expected_damage(attacker, unit)
                risk += chance * (hp + wear*.35 + (14 if unit.hp <= combat.damage_preview(attacker, unit)[1] else 6))
    finally:
        unit.pos = old
    return risk


def _attack_score(unit, target, h, cost, battle):
    old = unit.pos
    unit.pos = h
    try:
        chance = combat.hit_chance(unit, target, battle)
    finally:
        unit.pos = old
    hp, wear = combat.expected_damage(unit, target)
    _, hi = combat.damage_preview(unit, target)
    score = chance / 100 * (hp + wear*.42)
    if target.hp <= hi:
        score += 26 * chance / 100
    score += (1 - target.hp_frac) * 10
    if target.ranged:
        score += 6
    if target.leader:
        score += 5
    if target.morale < 0 and not target.fleeing:
        score += abs(target.morale)*2
    if target.fleeing:
        score -= 6  # сначала активные угрозы
    terr = battle.map.at(h)
    score += terr.def_bonus * .25 + terr.atk_bonus * .2
    engaged = [e for e in battle.units if e.active and not e.fleeing and e.side != unit.side and distance(h, e.pos) == 1]
    if unit.ranged:
        score -= len(engaged) * 7
        if 2 <= distance(h, target.pos) <= combat.attack_range(unit, battle, h):
            score += 4
        if terr.key == "hill":
            score += 4
    else:
        score += sum(4 for e in engaged if e.ranged)
        score -= max(0, len(engaged) - 1) * 2
    if unit.morale < 0 and any(a.active and a.side == unit.side and a is not unit and a.leader
                               and a.morale >= 0 and distance(h, a.pos) == 1 for a in battle.units):
        score += 3
    return score - cost * .3


def _approach_score(unit, h, cost, battle, enemies):
    dists = [distance(h, e.pos) for e in enemies]
    closest = min(dists)
    # Без доступной атаки важнее продолжить сближение, чем стоять за скалой.
    want = min(abs(d - 2) for d in dists) if unit.ranged else closest - 1
    terr = battle.map.at(h)
    sight = any(battle.map.has_line_of_sight(h, e.pos) for e in enemies) if unit.ranged else True
    return (-want * 6 + terr.def_bonus * .2 - cost * .2
            - sum(d == 1 for d in dists) * (3 if unit.ranged else .5)
            + (2 if sight else -4))


def plan(unit, battle) -> list:
    if unit.fleeing:
        return morale.plan_flee(unit, battle)
    enemies = [e for e in battle.units if e.active and e.side != unit.side]
    if not enemies:
        return [("defend", None)]
    reach = battle.reachable_for(unit)
    # Один поиск пути на актёра вместо Дейкстры на каждый кандидат.
    if unit.can_move:
        _, prev = battle.map.movement_field(unit.pos, unit.loadout.move, battle.pass_blocked(unit),
                                            battle.enemy_zoc_hexes(unit.side))
    else:
        prev = {}

    def route(h):
        chain = [h]
        while chain[-1] != unit.pos:
            chain.append(prev[chain[-1]])
        return chain[::-1]

    paths = {h: route(h) for h in reach}
    risks = {h: _route_risk(unit, path, battle) for h, path in paths.items()}
    best_attack = None
    for h, cost in reach.items():
        for target in enemies:
            if combat.can_attack_from(unit, h, target.pos, battle):
                score = _attack_score(unit, target, h, cost, battle) - risks[h] * 1.35 + battle.rng.uniform(0, 2)
                if best_attack is None or score > best_attack[0]:
                    best_attack = (score, h, target)
    if best_attack:
        _, h, target = best_attack
        return ([("move", paths[h])] if h != unit.pos else []) + [("attack", target)]

    # Если не можем атаковать, не позволяем штрафу за угрозу полностью заблокировать движение.
    candidates = [h for h in reach if h != unit.pos] or [unit.pos]
    h = max(candidates, key=lambda p: _approach_score(unit, p, reach[p], battle, enemies)
            - min(8, risks[p] * .25) + battle.rng.uniform(0, 1.5))
    return ([("move", paths[h])] if h != unit.pos else []) + [("defend", None)]
