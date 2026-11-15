# -*- coding: utf-8 -*-
"""Проверки без окна: математика гексов, правила боя, ZoC, боевой дух и авто-бои ИИ.

    python selftest.py          # 200 авто-боёв + юнит-проверки
    python selftest.py --n 500  # больше боёв для баланса
"""
from __future__ import annotations

import argparse
import random
import statistics

import combat
import config as C
from game import Battle
from hexmap import HexMap, center, distance, neighbors, pixel_to_hex
import morale
from units import TYPES, Unit


def check(name, cond):
    if not cond:
        raise AssertionError("ПРОВАЛ: " + name)
    print("  ok  " + name)


def test_hexmath():
    print("Гексы:")
    hexes = [(c, r) for r in range(C.MAP_ROWS) for c in range(C.MAP_COLS)]
    check("у внутренних гексов 6 соседей",
          all(len(neighbors(h)) == 6 for h in hexes if 0 < h[0] < C.MAP_COLS - 1 and 0 < h[1] < C.MAP_ROWS - 1))
    check("соседи на расстоянии 1", all(distance(h, n) == 1 for h in hexes for n in neighbors(h)))
    check("расстояние симметрично", all(distance(a, b) == distance(b, a)
                                        for a in hexes[::7] for b in hexes[::11]))
    check("расстояние до себя = 0", all(distance(h, h) == 0 for h in hexes))
    check("пиксель -> гекс -> пиксель", all(pixel_to_hex(*center(h)) == h for h in hexes))


def test_map():
    print("Карта:")
    for seed in range(25):
        m = HexMap.generate(random.Random(seed))
        assert all(m.passable((c, r)) for r in range(C.MAP_ROWS) for c in (0, 1, C.MAP_COLS - 2, C.MAP_COLS - 1))
        start = next(h for h in sorted(m.terrain) if m.passable(h))
        seen, stack = {start}, [start]
        while stack:
            for n in neighbors(stack.pop()):
                if m.passable(n) and n not in seen:
                    seen.add(n)
                    stack.append(n)
        assert seen == {h for h in m.terrain if m.passable(h)}, f"сид {seed}: карта разорвана"
    check("25 карт связны, зоны высадки свободны", True)

    b = Battle(seed=7)
    u = b.alive("player")[0]
    reach = b.reachable_for(u)
    check("в радиус движения входят только проходимые гексы", all(b.map.passable(h) for h in reach))
    check("нельзя встать на занятой гекс", all(b.unit_at(h) is None or h == u.pos for h in reach))
    check("стоимость пути <= очкам движения", all(c <= u.type.move for c in reach.values()))
    far = max(reach, key=lambda h: distance(u.pos, h))
    path = b.map.path(u.pos, far, u.type.move, b.pass_blocked(u), b.enemy_zoc_hexes(u.side))
    check("путь непрерывен", all(distance(path[i], path[i + 1]) == 1 for i in range(len(path) - 1)))


def test_rules():
    print("Правила боя и ZoC:")
    b = Battle(seed=3)
    att = b.alive("player")[0]
    dfn = b.alive("enemy")[0]
    dfn.pos = neighbors(att.pos)[0]
    ch = combat.hit_chance(att, dfn, b)
    check("шанс в пределах 10..95", C.HIT_MIN <= ch <= C.HIT_MAX)

    dfn.defending = True
    check("стойка снижает шанс", combat.hit_chance(att, dfn, b) < ch)
    dfn.defending = False

    base = combat.hit_chance(att, dfn, b)
    helper = b.alive("player")[1]
    helper.pos = next(n for n in neighbors(dfn.pos) if n != att.pos and b.unit_at(n) is None)
    check("окружение даёт +10%", combat.hit_chance(att, dfn, b) == min(C.HIT_MAX, base + C.FLANK_BONUS))

    archer = next(u for u in b.alive("player") if u.ranged)
    archer.pos = (4, 5)
    b.map.terrain[(4, 5)] = "plain"
    b.map.terrain[(5, 5)] = "plain"
    b.map.terrain[(6, 5)] = "plain"
    b.map.terrain[(7, 5)] = "plain"
    b.map.terrain[(8, 5)] = "plain"
    foe = b.alive("enemy")[1]
    foe.pos = (5, 5)
    far_target = b.alive("enemy")[2]
    far_target.pos = (7, 5)
    check("лучник достаёт на 3 гекса", combat.in_range(archer, far_target, b))
    check("мечник не достаёт на 3 гекса", not combat.in_range(att, far_target, b))

    # Скалы перекрывают линию прострела
    b.map.terrain[(5, 5)] = "rock"
    check("скала на пути перекрывает выстрел лучника", not combat.in_range(archer, far_target, b))
    check("линия видимости симметрична",
          all(b.map.has_line_of_sight(x, y) == b.map.has_line_of_sight(y, x)
              for x in [(4, 5), (6, 4), (7, 7)] for y in [(7, 5), (5, 3), (9, 6)]))
    b.map.terrain[(5, 5)] = "plain"

    # Холм увеличивает дальность лучника до 4 гексов
    very_far_target = b.alive("enemy")[3]
    very_far_target.pos = (8, 5)
    check("с луга лучник не достаёт на 4 гекса", not combat.in_range(archer, very_far_target, b))
    b.map.terrain[(4, 5)] = "hill"
    check("с холма лучник достаёт на 4 гекса", combat.in_range(archer, very_far_target, b))
    att.pos = (4, 5)
    check("холм не увеличивает дальность ближнего боя", not combat.in_range(att, far_target, b))

    # Проверка Зон Контроля (ZoC)
    b_zoc = Battle(seed=5)
    p_melee = b_zoc.alive("player")[0]
    p_archer = next(u for u in b_zoc.alive("player") if u.ranged)
    e_melee = b_zoc.alive("enemy")[0]
    e_archer = next(u for u in b_zoc.alive("enemy") if u.ranged)
    p_melee.pos = (5, 5)
    e_melee.pos = (6, 5)
    p_archer.pos = (2, 2)
    e_archer.pos = (3, 2)
    check("мечник создаёт ZoC вокруг себя", e_melee in b_zoc.zoc_holders_at(p_melee.pos, "player"))
    check("стрелок не создаёт ZoC", len(b_zoc.zoc_holders_at(p_archer.pos, "player")) == 0)

    def run(seed):
        bb = Battle(seed=seed, auto_player=True, speed=500)
        steps = 0
        while bb.result is None and steps < 60000:
            bb.update(0.05)
            steps += 1
        return bb.result, bb.stats["rounds"], bb.stats["kills"], bb.stats["losses"]
    check("одинаковый сид -> одинаковый бой", run(11) == run(11))


def test_morale():
    print("Боевой дух:")
    b = Battle(seed=9)
    enemies = b.alive("enemy")
    victim = next(u for u in enemies if u.type.key == "bandit")
    near_ally = next(u for u in enemies if u is not victim and u.type.key == "bandit")
    far_ally = next(u for u in enemies if u is not victim and u is not near_ally)

    victim.pos = (7, 5)
    near_ally.pos = (8, 5)     # дистанция 1 -> штраф -30%
    far_ally.pos = (13, 5)     # дистанция 6 -> вне радиуса реакции

    # Принудительно ставим seed с гарантированным провалом проверки для near_ally
    b.rng = random.Random(1)
    victim.alive = False
    morale.on_ally_killed(b, victim)
    check("гибель рядом снижает боевой дух соседа", near_ally.morale < 0)
    check("боец далеко от погибшего рядового не теряет дух", far_ally.morale == 0)

    # Убийство врага поднимает мораль убийцы
    killer = b.alive("player")[0]
    killer.morale = 0
    morale.on_enemy_killed(b, killer)
    check("убийство врага воодушевляет бойца", killer.morale == 1)

    # Бегущий боец теряет ZoC и его бегство засчитывается как победа, если все враги бегут
    b2 = Battle(seed=14)
    p0 = b2.alive("player")[0]
    e0 = b2.alive("enemy")[0]
    p0.pos = (5, 5)
    e0.pos = (6, 5)
    e0.morale = -3
    check("бегущий боец не держит ZoC", e0 not in b2.zoc_holders_at(p0.pos, "player"))

    for e in b2.alive("enemy"):
        e.morale = -3
    b2.check_end()
    check("если все враги бегут — засчитывается победа", b2.result == "win")


def simulate(n: int):
    print(f"Авто-бои (ИИ за обе стороны), {n} шт.:")
    wins, rounds, losses, kills, stuck = 0, [], [], [], 0
    for seed in range(n):
        b = Battle(seed=seed, auto_player=True, speed=500)
        steps = 0
        while b.result is None and steps < 60000:
            b.update(0.05)
            steps += 1
        if b.result is None:
            stuck += 1
            continue
        wins += b.result == "win"
        rounds.append(b.stats["rounds"])
        losses.append(b.stats["losses"])
        kills.append(b.stats["kills"])
    check("ни один бой не завис", stuck == 0)
    print(f"  победы братьев: {wins}/{n} ({100*wins/max(1,n):.0f}%)")
    print(f"  раундов в среднем: {statistics.mean(rounds):.1f} (мин {min(rounds)}, макс {max(rounds)})")
    print(f"  убито бандитов: {statistics.mean(kills):.1f} из 5")
    print(f"  потеряно братьев: {statistics.mean(losses):.1f} из 5")
    return wins / max(1, n)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=200)
    args = p.parse_args()
    test_hexmath()
    test_map()
    test_rules()
    test_morale()
    simulate(args.n)
    print("\nВсе проверки прошли.")


if __name__ == "__main__":
    main()
