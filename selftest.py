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

    # Регрессия: перехват при отступлении сквозь союзника не допускает наложения юнитов
    b_ov = Battle(seed=9)
    for h in [(4, 5), (5, 5), (6, 5), (5, 4)]:
        b_ov.map.terrain[h] = "plain"
    p_retreat = b_ov.alive("player")[0]
    p_ally = b_ov.alive("player")[1]
    e_guard = b_ov.alive("enemy")[0]
    for u in b_ov.units:
        if u not in (p_retreat, p_ally, e_guard):
            u.alive = False
    p_retreat.pos = (4, 5)
    p_ally.pos = (5, 5)
    e_guard.pos = (5, 4)
    from game import MoveAnim
    p_retreat.moved = True
    b_ov.anim = MoveAnim(p_retreat, [(4, 5), (5, 5), (6, 5)], idx=2, t=1.0)
    orig_resolve = combat.resolve_zoc
    try:
        combat.resolve_zoc = lambda att, dfn, btl, rng: combat.AttackResult(
            hit=True, crit=False, damage=1, killed=False, chance=95, roll=1
        )
        done = b_ov.anim.update(0.0, b_ov)
    finally:
        combat.resolve_zoc = orig_resolve
    check("перехват сквозь союзника откатывает на свободный гекс", done and p_retreat.pos == (4, 5))
    alive_positions = [u.pos for u in b_ov.units if u.alive]
    check("после перехвата нет двух юнитов на одном гексе", len(alive_positions) == len(set(alive_positions)))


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



def test_sprites():
    print("Спрайты и анимации:")
    import json
    import os
    import sys
    import types
    from game import AttackAnim, MoveAnim

    assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    meta_path = os.path.join(assets_dir, "tank.json")
    sheet_path = os.path.join(assets_dir, "tank.png")
    check("файлы атласа assets/tank.json и assets/tank.png существуют",
          os.path.isfile(meta_path) and os.path.isfile(sheet_path))

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    anims_meta = meta.get("animations", {})
    check("в метаданных есть idle (4), attack (5), run (6), death (6)",
          len(anims_meta.get("idle", {}).get("frames", [])) == 4
          and len(anims_meta.get("attack", {}).get("frames", [])) == 5
          and len(anims_meta.get("run", {}).get("frames", [])) == 6
          and len(anims_meta.get("death", {}).get("frames", [])) == 6)

    has_pygame = True
    try:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame
        pygame.init()
        pygame.display.set_mode((320, 240))
    except ModuleNotFoundError:
        has_pygame = False
        # Минимальная заглушка pygame для проверки логики SpriteBank/SpriteSet без GUI
        class _DummyRect:
            def __init__(self, x, y, w, h):
                self.x, self.y, self.width, self.height = x, y, w, h

        class _DummySurface:
            def __init__(self, size, flags=0):
                self._w, self._h = size
            def get_size(self):
                return (self._w, self._h)
            def get_width(self):
                return self._w
            def get_height(self):
                return self._h
            def convert_alpha(self):
                return self
            def subsurface(self, rect):
                return _DummySurface((rect.width, rect.height))
            def copy(self):
                return _DummySurface((self._w, self._h))
            def fill(self, *args, **kwargs):
                pass
            def blit(self, *args, **kwargs):
                pass

        dummy_pg = types.ModuleType("pygame")
        dummy_pg.SRCALPHA = 65536
        dummy_pg.BLEND_RGBA_MULT = 1
        dummy_pg.BLEND_RGBA_ADD = 2
        dummy_pg.Rect = _DummyRect
        dummy_pg.Surface = _DummySurface
        dummy_pg.display = types.SimpleNamespace(get_surface=lambda: None)
        dummy_pg.image = types.SimpleNamespace(load=lambda p: _DummySurface((903, 544)))
        dummy_pg.transform = types.SimpleNamespace(
            smoothscale=lambda s, sz: _DummySurface(sz),
            scale=lambda s, sz: _DummySurface(sz),
            flip=lambda s, fx, fy: _DummySurface(s.get_size()),
        )
        sys.modules["pygame"] = dummy_pg

    from sprites import SpriteBank

    bank = SpriteBank(assets_dir)
    tank = bank.get("tank")
    check("атлас щитоносца (tank) загружается через SpriteBank", tank is not None)
    check("у спрайта есть все 4 анимации", all(k in tank.animations for k in ("idle", "attack", "run", "death")))

    b = Battle(seed=4)
    rec_meta_path = os.path.join(assets_dir, "recruit.json")
    rec_sheet_path = os.path.join(assets_dir, "recruit.png")
    check("файлы атласа assets/recruit.json и assets/recruit.png существуют",
          os.path.isfile(rec_meta_path) and os.path.isfile(rec_sheet_path))

    with open(rec_meta_path, "r", encoding="utf-8") as f:
        rec_meta = json.load(f)
    rec_anims = rec_meta.get("animations", {})
    check("в метаданных recruit есть idle (4), attack (5), run (5), death (6)",
          len(rec_anims.get("idle", {}).get("frames", [])) == 4
          and len(rec_anims.get("attack", {}).get("frames", [])) == 5
          and len(rec_anims.get("run", {}).get("frames", [])) == 5
          and len(rec_anims.get("death", {}).get("frames", [])) == 6)

    recruit_set = bank.get("recruit")
    check("атлас новобранца (recruit) загружается через SpriteBank", recruit_set is not None)
    check("у спрайта recruit есть все 4 анимации",
          all(k in recruit_set.animations for k in ("idle", "attack", "run", "death")))

    vet_meta_path = os.path.join(assets_dir, "veteran.json")
    vet_sheet_path = os.path.join(assets_dir, "veteran.png")
    check("файлы атласа assets/veteran.json и assets/veteran.png существуют",
          os.path.isfile(vet_meta_path) and os.path.isfile(vet_sheet_path))

    with open(vet_meta_path, "r", encoding="utf-8") as f:
        vet_meta = json.load(f)
    vet_anims = vet_meta.get("animations", {})
    check("в метаданных veteran есть idle (4), attack (6), run (5), death (6)",
          len(vet_anims.get("idle", {}).get("frames", [])) == 4
          and len(vet_anims.get("attack", {}).get("frames", [])) == 6
          and len(vet_anims.get("run", {}).get("frames", [])) == 5
          and len(vet_anims.get("death", {}).get("frames", [])) == 6)

    veteran_set = bank.get("veteran")
    check("атлас ветерана (veteran) загружается через SpriteBank", veteran_set is not None)
    check("у спрайта veteran есть все 4 анимации",
          all(k in veteran_set.animations for k in ("idle", "attack", "run", "death")))

    arch_meta_path = os.path.join(assets_dir, "archer.json")
    arch_sheet_path = os.path.join(assets_dir, "archer.png")
    check("файлы атласа assets/archer.json и assets/archer.png существуют",
          os.path.isfile(arch_meta_path) and os.path.isfile(arch_sheet_path))

    with open(arch_meta_path, "r", encoding="utf-8") as f:
        arch_meta = json.load(f)
    arch_anims = arch_meta.get("animations", {})
    check("в метаданных archer есть idle (4), attack (6), run (6), death (6)",
          len(arch_anims.get("idle", {}).get("frames", [])) == 4
          and len(arch_anims.get("attack", {}).get("frames", [])) == 6
          and len(arch_anims.get("run", {}).get("frames", [])) == 6
          and len(arch_anims.get("death", {}).get("frames", [])) == 6)

    archer_set = bank.get("archer")
    check("атлас лучника (archer) загружается через SpriteBank", archer_set is not None)
    check("у спрайта archer есть все 4 анимации",
          all(k in archer_set.animations for k in ("idle", "attack", "run", "death")))

    archer_unit = next((u for u in b.alive("player") if u.type.key == "archer"), None)
    check("лучник отряда использует спрайт archer",
          archer_unit is not None and archer_unit.type.sprite == "archer")
    a_anim, _, _ = archer_set.select_frame(archer_unit, b, 0.2)
    check("у лучника в покое выбирается анимация idle", a_anim == "idle")

    bandit_meta_path = os.path.join(assets_dir, "bandit.json")
    bandit_sheet_path = os.path.join(assets_dir, "bandit.png")
    check("файлы атласа assets/bandit.json и assets/bandit.png существуют",
          os.path.isfile(bandit_meta_path) and os.path.isfile(bandit_sheet_path))

    with open(bandit_meta_path, "r", encoding="utf-8") as f:
        bandit_meta = json.load(f)
    bandit_anims = bandit_meta.get("animations", {})
    check("в метаданных bandit есть idle (4), attack (5), run (6), death (6)",
          len(bandit_anims.get("idle", {}).get("frames", [])) == 4
          and len(bandit_anims.get("attack", {}).get("frames", [])) == 5
          and len(bandit_anims.get("run", {}).get("frames", [])) == 6
          and len(bandit_anims.get("death", {}).get("frames", [])) == 6)

    bandit_set = bank.get("bandit")
    check("атлас бандита (bandit) загружается через SpriteBank", bandit_set is not None)
    check("у спрайта bandit есть все 4 анимации",
          all(k in bandit_set.animations for k in ("idle", "attack", "run", "death")))

    bandit_unit = next((u for u in b.alive("enemy") if u.type.key == "bandit"), None)
    check("бандиты вражеского отряда используют спрайт bandit и смотрят влево",
          bandit_unit is not None and bandit_unit.type.sprite == "bandit" and bandit_unit.facing == -1)
    bd_anim, _, _ = bandit_set.select_frame(bandit_unit, b, 0.2)
    check("у бандита в покое выбирается анимация idle", bd_anim == "idle")

    veteran_unit = next((u for u in b.alive("player") if u.type.key == "veteran"), None)
    check("ветеран отряда использует спрайт veteran",
          veteran_unit is not None and veteran_unit.type.sprite == "veteran")
    v_anim, _, _ = veteran_set.select_frame(veteran_unit, b, 0.2)
    check("у ветерана в покое выбирается анимация idle", v_anim == "idle")
    poacher_meta_path = os.path.join(assets_dir, "poacher.json")
    poacher_sheet_path = os.path.join(assets_dir, "poacher.png")
    check("файлы атласа assets/poacher.json и assets/poacher.png существуют",
          os.path.isfile(poacher_meta_path) and os.path.isfile(poacher_sheet_path))

    with open(poacher_meta_path, "r", encoding="utf-8") as f:
        poacher_meta = json.load(f)
    poacher_anims = poacher_meta.get("animations", {})
    check("в метаданных poacher есть idle (4), attack (6), run (6), death (6)",
          len(poacher_anims.get("idle", {}).get("frames", [])) == 4
          and len(poacher_anims.get("attack", {}).get("frames", [])) == 6
          and len(poacher_anims.get("run", {}).get("frames", [])) == 6
          and len(poacher_anims.get("death", {}).get("frames", [])) == 6)

    poacher_set = bank.get("poacher")
    check("атлас браконьера (poacher) загружается через SpriteBank", poacher_set is not None)
    check("у спрайта poacher есть все 4 анимации",
          all(k in poacher_set.animations for k in ("idle", "attack", "run", "death")))

    poacher_unit = next((u for u in b.alive("enemy") if u.type.key == "poacher"), None)
    check("браконьер вражеского отряда использует спрайт poacher и смотрит влево",
          poacher_unit is not None and poacher_unit.type.sprite == "poacher" and poacher_unit.facing == -1)
    p_anim, _, _ = poacher_set.select_frame(poacher_unit, b, 0.2)
    check("у браконьера в покое выбирается анимация idle", p_anim == "idle")
    shield = next((u for u in b.alive("player") if u.type.key == "shield"), None)
    enemy = b.alive("enemy")[0]
    recruit_unit = next((u for u in b.alive("player") if u.type.key == "recruit"), None)
    check("новобранцы отряда используют спрайт recruit",
          recruit_unit is not None and recruit_unit.type.sprite == "recruit")
    check("щитоносец отряда использует спрайт tank и смотрит вправо", shield is not None and shield.facing == 1)
    check("враги на старте смотрят влево", enemy.facing == -1)

    anim_name, _, _ = tank.select_frame(shield, b, 0.2)
    check("в покое выбирается анимация idle", anim_name == "idle")

    b.anim = MoveAnim(shield, [shield.pos, (shield.pos[0] + 1, shield.pos[1])])
    anim_name, _, _ = tank.select_frame(shield, b, 0.2)
    check("при движении выбирается анимация run", anim_name == "run")

    b.anim = AttackAnim(shield, enemy, impact_t=0.45)
    b.anim.t = 0.5
    anim_name, _, _ = tank.select_frame(shield, b, 0.2)
    check("при ударе выбирается анимация attack", anim_name == "attack")
    b.anim = None

    shield.alive = False
    shield.death_t = 0.8
    anim_name, _, fr_death = tank.select_frame(shield, b, 0.2)
    check("после гибели выбирается анимация death", anim_name == "death")
    surf, ax, ay = fr_death.surface(-1, acted=True, flashing=True)
    check("генерация зеркального/вспыхнувшего кадра работает", surf.get_width() > 0 and ax > 0 and ay > 0)

    if has_pygame:
        import pygame
        pygame.quit()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=200)
    args = p.parse_args()
    test_hexmath()
    test_map()
    test_rules()
    test_morale()
    test_sprites()
    simulate(args.n)
    print("\nВсе проверки прошли.")


if __name__ == "__main__":
    main()
