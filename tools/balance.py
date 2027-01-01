# -*- coding: utf-8 -*-
"""Быстрый замер баланса: гоняет авто-бои и печатает винрейт/длину боя.

    python tools/balance.py            # текущий конфиг, 300 боёв
    python tools/balance.py --n 600
    python tools/balance.py --sweep    # перебор нескольких вариантов состава
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import units as U  # noqa: E402
from game import Battle  # noqa: E402


def run(n: int, seed0: int = 0):
    if n < 1:
        raise ValueError("Число боёв должно быть положительным")
    wins, rounds, losses, kills = 0, [], [], []
    fled_p, fled_e, routs = 0, 0, 0
    for seed in range(seed0, seed0 + n):
        b = Battle(seed=seed, auto_player=True, speed=500)
        steps = 0
        while b.result is None and steps < 60000:
            b.update(0.05)
            steps += 1
        if b.result is None:
            raise RuntimeError(f"Бой не завершился (seed={seed})")
        wins += b.result == "win"
        fled_p += b.stats["fled_player"]
        fled_e += b.stats["fled_enemy"]
        routs += b.end_reason == "rout"
        rounds.append(b.stats["rounds"])
        losses.append(b.stats["losses"])
        kills.append(b.stats["kills"])
    return dict(win=wins / n, rounds=statistics.mean(rounds),
                losses=statistics.mean(losses), kills=statistics.mean(kills),
                rmin=min(rounds), rmax=max(rounds), fled_p=fled_p, fled_e=fled_e, routs=routs)


def show(tag, st):
    print(f"{tag:<34} побед {st['win']*100:5.1f}%   раундов {st['rounds']:4.1f} "
          f"({st['rmin']}–{st['rmax']})   потерь {st['losses']:.2f}   убито {st['kills']:.2f}"
          f"   бежали {st['fled_p']}/{st['fled_e']}   разгромов духа {st['routs']}")


def sweep(n):
    base_p, base_e = U.PLAYER_ROSTER[:], U.ENEMY_ROSTER[:]
    base_types = dict(U.TYPES)

    def reset():
        U.PLAYER_ROSTER, U.ENEMY_ROSTER = base_p[:], base_e[:]
        U.TYPES.clear()
        U.TYPES.update(base_types)

    variants = []
    variants.append(("база 5 vs 5 (с вожаком)", lambda: None))
    variants.append(("5 vs 4 (убрали бандита)", lambda: U.ENEMY_ROSTER.remove("bandit")))
    variants.append(("5 vs 5 без вожака (2 головореза)",
                     lambda: (U.ENEMY_ROSTER.remove("chief"), U.ENEMY_ROSTER.append("thug"))))
    variants.append(("6 братьев vs 5 бандитов", lambda: U.PLAYER_ROSTER.append("recruit")))

    def weaker_chief():
        t = U.TYPES["chief"]
        U.TYPES["chief"] = dataclasses.replace(t, hp=max(1, t.hp - 10), dmg=(14, 22))
    variants.append(("5 vs 5, вожак слабее", weaker_chief))

    def buff_brothers():
        for k, dh, dhit in (("recruit", 5, 5), ("veteran", 5, 0), ("archer", 5, 0)):
            t = U.TYPES[k]
            U.TYPES[k] = dataclasses.replace(t, hp=t.hp + dh, hit=t.hit + dhit)
    variants.append(("5 vs 5, братья крепче", buff_brothers))

    def combo():
        U.ENEMY_ROSTER.remove("bandit")
        weaker_chief()
    variants.append(("5 vs 4 + вожак слабее", combo))

    def combo2():
        U.ENEMY_ROSTER.remove("bandit")
        buff_brothers()
    variants.append(("5 vs 4 + братья крепче", combo2))

    try:
        for tag, fn in variants:
            reset()
            fn()
            show(tag, run(n))
    finally:
        reset()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=300)
    p.add_argument("--sweep", action="store_true")
    a = p.parse_args()
    if a.sweep:
        sweep(a.n)
    else:
        show("текущий конфиг", run(a.n))


if __name__ == "__main__":
    main()

