# -*- coding: utf-8 -*-
"""Модуль боевого духа (морали): паника от потерь и ранений рядом, воодушевление, бегство."""
from __future__ import annotations

import math
import random

import config as C
from hexmap import distance

MORALE_MIN = -3
MORALE_MAX = 1

LABELS = {
    1: "воодушевлён",
    0: "спокоен",
    -1: "встревожен",
    -2: "сломлен",
    -3: "бежит",
}

HIT_MOD = {
    1: 10,
    0: 0,
    -1: -10,
    -2: -20,
    -3: -30,
}

DEF_MOD = {
    1: 5,
    0: 0,
    -1: -5,
    -2: -10,
    -3: -15,
}


def label(level: int) -> str:
    return LABELS.get(max(MORALE_MIN, min(MORALE_MAX, level)), "спокоен")


def hit_mod(unit) -> int:
    return HIT_MOD.get(unit.morale, 0)


def def_mod(unit) -> int:
    return DEF_MOD.get(unit.morale, 0)


def _clamp_morale(val: int) -> int:
    return max(MORALE_MIN, min(MORALE_MAX, val))


def _roll_check(unit, modifier: int, rng: random.Random) -> bool:
    """Возвращает True, если боец выдержал проверку."""
    chance = max(5, min(95, unit.type.resolve + modifier))
    return rng.randint(1, 100) <= chance


def _has_steady_leader_near(unit, battle) -> bool:
    return any(
        u.active and u.side == unit.side and u is not unit
        and u.leader and u.morale >= 0 and distance(u.pos, unit.pos) == 1
        for u in battle.units
    )


def shift(battle, unit, delta: int, reason: str = ""):
    if not unit.active or delta == 0:
        return
    old = unit.morale
    new = _clamp_morale(old + delta)
    if new == old:
        return
    unit.morale = new
    suffix = f" ({reason})" if reason else ""

    if new < old:
        if new == -3:
            unit.defending = False
            battle.emit("panic", actor=unit.uid, hex=list(unit.pos), morale=new)
            battle.pop_text(unit.pos, "БЕЖИТ!", C.C_HP_BAD, 22)
            battle.add_log(f"{unit.name} в панике бежит с поля боя{suffix}!", C.C_HP_BAD)
            if battle.selected is unit:
                battle.select_next_ready()
        elif new == -2:
            battle.emit("panic", actor=unit.uid, hex=list(unit.pos), morale=new)
            battle.pop_text(unit.pos, "сломлен!", (230, 130, 70), 19)
            battle.add_log(f"{unit.name} сломлен{suffix}.", (230, 130, 70))
        else:
            battle.emit("waver", actor=unit.uid, hex=list(unit.pos), morale=new)
            battle.pop_text(unit.pos, "дрогнул!", C.C_HP_MID, 18)
            battle.add_log(f"{unit.name} встревожен{suffix}.", C.C_MUTED)
    else:
        battle.emit("rally", actor=unit.uid, hex=list(unit.pos), morale=new)
        if new == 1:
            battle.pop_text(unit.pos, "воодушевлён!", C.C_GOLD, 19)
            battle.add_log(f"{unit.name} воодушевлён{suffix}!", C.C_GOLD)
        elif old == -3:
            battle.pop_text(unit.pos, "опомнился", C.C_HP_GOOD, 18)
            battle.add_log(f"{unit.name} взял себя в руки и прекратил бегство.", C.C_HP_GOOD)
        else:
            battle.pop_text(unit.pos, "воспрял", C.C_HP_GOOD, 18)
            battle.add_log(f"{unit.name} восстановил боевой дух ({label(new)}).", C.C_MUTED)


def on_ally_killed(battle, victim):
    """Реакция союзников на гибель бойца: чем ближе к погибшему, тем сильнее паника."""
    leader_died = victim.leader
    for ally in battle.alive(victim.side):
        if ally is victim:
            continue
        d = distance(ally.pos, victim.pos)
        if d > C.MORALE_RADIUS and not leader_died:
            continue

        # Дистанционный штраф: d=1 -> -30, d=2 -> -20, d=3 -> -10, d=4 -> 0
        if d <= C.MORALE_RADIUS:
            penalty = -max(0, (C.MORALE_RADIUS - d) * 10)
            if leader_died:
                penalty -= 10
        else:
            # Гибель Ветерана или Вожака бьёт по морали всего отряда на любой дистанции
            penalty = -15

        if _has_steady_leader_near(ally, battle):
            penalty += C.MORALE_LEADER_BONUS

        if not _roll_check(ally, penalty, battle.morale_rng):
            dist_txt = "рядом" if d <= 2 else "неподалёку"
            if leader_died and d > C.MORALE_RADIUS:
                dist_txt = f"пал {victim.name}"
            else:
                dist_txt = f"погиб {victim.name} {dist_txt}"
            shift(battle, ally, -1, dist_txt)


def on_heavy_wound(battle, victim, damage: int):
    """Реакция самого бойца и ближайших союзников на тяжёлое ранение."""
    if not victim.active:
        return
    threshold = max(1, math.ceil(victim.max_hp * C.MORALE_HEAVY_WOUND_FRAC))
    if damage < threshold:
        return

    # Сам раненый проверяет стойкость
    self_pen = -15 + (C.MORALE_LEADER_BONUS if _has_steady_leader_near(victim, battle) else 0)
    if not _roll_check(victim, self_pen, battle.morale_rng):
        shift(battle, victim, -1, "тяжёлая рана")

    # Союзники в радиусе 2 гексов видят тяжёлое ранение товарища
    for ally in battle.alive(victim.side):
        if ally is victim:
            continue
        d = distance(ally.pos, victim.pos)
        if d > 2:
            continue
        pen = -15 if d == 1 else -5
        if _has_steady_leader_near(ally, battle):
            pen += C.MORALE_LEADER_BONUS
        if not _roll_check(ally, pen, battle.morale_rng):
            shift(battle, ally, -1, f"ранен {victim.name}")


def on_enemy_killed(battle, killer):
    """Подъём боевого духа при убийстве врага."""
    if killer.active:
        shift(battle, killer, +1, "убил врага")

    for ally in battle.alive(killer.side):
        if ally is killer or ally.morale >= 0:
            continue
        d = distance(ally.pos, killer.pos)
        if d <= 3 and _roll_check(ally, 10, battle.morale_rng):
            shift(battle, ally, +1, "успех союзника")


def on_phase_start(battle, side: str):
    """Проверки в начале хода стороны: окружение и попытка опомниться от бегства."""
    for u in list(battle.alive(side)):
        enemies_adj = [
            e for e in battle.units
            if e.active and e.side != side and not e.ranged and not e.fleeing and distance(e.pos, u.pos) == 1
        ]
        # Окружение 2+ врагами давит на психику
        if len(enemies_adj) >= 2 and not u.fleeing:
            pen = -(len(enemies_adj) - 1) * 10
            if _has_steady_leader_near(u, battle):
                pen += C.MORALE_LEADER_BONUS
            if not _roll_check(u, pen, battle.morale_rng):
                shift(battle, u, -1, "окружён")
            continue

        # Попытка успокоиться (Rally), если рядом нет врагов
        if not enemies_adj and u.morale < 0:
            bonus = C.MORALE_LEADER_BONUS if _has_steady_leader_near(u, battle) else 0
            if _roll_check(u, bonus, battle.morale_rng):
                shift(battle, u, +1)


def home_edge(unit):
    return 0 if unit.side == "player" else C.MAP_COLS - 1


def plan_flee(unit, battle) -> list:
    """Бегство только по законным маршрутам, с учётом риска перехвата."""
    if not unit.fleeing:
        return []
    if unit.pos[0] == home_edge(unit) or not unit.can_flee_move:
        return [("flee_finish", None)]
    reach = battle.reachable_for(unit, fleeing=True)
    enemies = [u for u in battle.units if u.active and u.side != unit.side]
    zoc = battle.enemy_zoc_hexes(unit.side)
    candidates = []
    for h, cost in reach.items():
        if h == unit.pos:
            continue
        path = battle.find_path(unit, h)
        if len(path) < 2:
            continue
        home_distance = abs(h[0] - home_edge(unit))
        enemy_distance = min((distance(h, e.pos) for e in enemies), default=10)
        exposures = sum(len(battle.zoc_holders_at(step, unit.side)) for step in path[:-1])
        # Край важнее всего; затем приближение к нему и безопасный маршрут.
        score = (h[0] == home_edge(unit), -home_distance*5 - exposures*3
                 + enemy_distance*1.5 - (4 if h in zoc else 0) - cost*.15)
        candidates.append((score, path))
    if not candidates:
        return [("flee_finish", None)]
    path = max(candidates, key=lambda entry: entry[0])[1]
    return [("flee_move", path), ("flee_finish", None)]
