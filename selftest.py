# -*- coding: utf-8 -*-
"""Проверки без окна: математика гексов, правила боя и авто-бои ИИ против ИИ.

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
from collections import Counter

from hexmap import HexMap, center, distance, neighbors, pixel_to_hex
from units import TYPES, Unit


def check(name, cond):
    if not cond:
        raise AssertionError("ПРОВАЛ: " + name)
    print("  ok  " + name)


def test_hexmath():
    print("Гексы:")
    rng = random.Random(1)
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
        # вся проходимая зона связна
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
    check("стоимость пути <= очкам движения", all(c <= u.loadout.move for c in reach.values()))
    far = max(reach, key=lambda h: distance(u.pos, h))
    path = b.find_path(u, far)
    check("путь непрерывен", all(distance(path[i], path[i + 1]) == 1 for i in range(len(path) - 1)))


def test_rules():
    print("Правила боя:")
    b = Battle(seed=3)
    att = b.alive("player")[0]
    dfn = b.alive("enemy")[0]
    dfn.pos = neighbors(att.pos)[0]
    att.pos = att.pos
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
    foe = b.alive("enemy")[1]
    foe.pos = next(n for n in neighbors(archer.pos) if b.unit_at(n) is None)
    far_target = b.alive("enemy")[2]
    far_target.pos = (archer.pos[0] + 3, archer.pos[1])
    check("лучник достаёт на 3 гекса", combat.in_range(archer, far_target))
    check("мечник не достаёт на 3 гекса", not combat.in_range(att, far_target))

    # детерминизм: одинаковый сид -> одинаковый исход
    def run(seed):
        bb = Battle(seed=seed, auto_player=True, speed=500)
        steps = 0
        while bb.result is None and steps < 60000:
            bb.update(0.05)
            steps += 1
        return bb.result, bb.stats["rounds"], bb.stats["kills"], bb.stats["losses"], bb.stats["fled_player"], bb.stats["fled_enemy"], bb.end_reason, [(u.uid,u.hp,u.morale,u.body_armor,u.head_armor,u.escaped,u.pos) for u in bb.units]
    check("одинаковый сид -> одинаковый бой", run(11) == run(11))


def simulate(n: int):
    if n < 1:
        raise ValueError("Число боёв должно быть положительным")
    print(f"Авто-бои (ИИ за обе стороны), {n} шт.:")
    wins, rounds, losses, kills, stuck = 0, [], [], [], 0
    escaped_p, escaped_e, reasons = [], [], Counter()
    for seed in range(n):
        b = Battle(seed=seed, auto_player=True, speed=500)
        steps = 0
        while b.result is None and steps < 60000:
            b.update(0.05)
            steps += 1
        if b.result is None:
            stuck += 1
            continue
        active = [u for u in b.units if u.active]
        assert len({u.pos for u in active}) == len(active)
        assert all(b.map.passable(u.pos) for u in active)
        assert all(0 <= u.body_armor <= u.loadout.body and 0 <= u.head_armor <= u.loadout.head
                   and -3 <= u.morale <= 1 and (not u.escaped or u.alive) for u in b.units)
        escaped_p.append(b.stats["fled_player"])
        escaped_e.append(b.stats["fled_enemy"])
        reasons[b.end_reason] += 1
        wins += b.result == "win"
        rounds.append(b.stats["rounds"])
        losses.append(b.stats["losses"])
        kills.append(b.stats["kills"])
    check("ни один бой не завис", stuck == 0)
    print(f"  победы братьев: {wins}/{n} ({100*wins/max(1,n):.0f}%)")
    print(f"  раундов в среднем: {statistics.mean(rounds):.1f} (мин {min(rounds)}, макс {max(rounds)})")
    print(f"  убито бандитов: {statistics.mean(kills):.1f} из 5")
    print(f"  потеряно братьев: {statistics.mean(losses):.1f} из 5")
    print(f"  ушли живыми: братья {sum(escaped_p)}, бандиты {sum(escaped_e)}")
    print("  причины завершения:", dict(sorted(reasons.items())))
    return wins / max(1, n)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=200)
    args = p.parse_args()
    test_hexmath()
    test_map()
    test_rules()
    simulate(args.n)
    print("\nВсе проверки прошли.")


if __name__ == "__main__":
    main()

