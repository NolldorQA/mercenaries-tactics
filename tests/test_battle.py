import pytest

import config as C
from game import Battle
from hexmap import HexMap
from units import TYPES, Unit, make_side


@pytest.fixture
def battlefield():
    b = Battle(seed=42, speed=500)
    b.map = HexMap({h: "plain" for h in b.map.all_hexes()})
    p, ally = b.alive("player")[:2]
    enemy, other = b.alive("enemy")[:2]
    p.pos, ally.pos, enemy.pos, other.pos = (2, 4), (3, 4), (4, 4), (8, 4)
    b.units = [p, ally, enemy, other]
    b.selected = p
    b.timer = 0
    return b, p, ally, enemy, other


def snapshot(b):
    return ([(u.uid, u.pos, u.hp, u.moved, u.acted, u.defending, u.alive, u.morale, u.escaped, u.body_armor, u.head_armor) for u in b.units],
            b.phase, b.round, b.result, b.anim, b.timer, tuple(b.log), b.rng.getstate(), b.morale_rng.getstate())


@pytest.mark.parametrize("path", [
    [],
    [(2, 4)],
    [(1, 4), (2, 4)],                         # неверная начальная клетка
    [(2, 4), (9, 4)],                         # прыжок
    [(2, 4), (2, 3), (2, 4)],                 # вернуться на исходный гекс
    [(2, 4), (3, 4)],                         # занята союзником
    [(2, 4), (3, 4), (4, 4)],                 # занята врагом
    [(2, 4), (3, 4), (4, 4), (5, 4)],         # пройти сквозь врага
    [(2, 4), (2, 3), (3, 3), (4, 3), (5, 3), (6, 3)],  # слишком далеко
    [(2, 4), (-1, 4)],                        # вне поля
])
def test_illegal_move_does_not_mutate_state(battlefield, path):
    b, p, *_ = battlefield
    before = snapshot(b)
    assert not b.do_move(p, path)
    assert snapshot(b) == before


def test_movement_checks_terrain_cost_and_passability(battlefield):
    b, p, *_ = battlefield
    path = [(2, 4), (2, 3), (3, 3), (4, 3)]
    for h in path[1:]:
        b.map.terrain[h] = "forest"
    assert not b.do_move(p, path)
    b.map.terrain[(2, 3)] = "rock"
    assert not b.do_move(p, path[:2])
    assert not p.moved


def test_legal_move_through_ally_and_no_action_while_animating(battlefield):
    b, p, ally, enemy, _ = battlefield
    enemy.pos = (6, 4)  # этот тест проверяет движение вне зоны контроля
    path = [(2, 4), (3, 4), (3, 3)]
    assert b.do_move(p, path)
    assert not b.do_defend(ally)
    assert not b.end_player_phase()
    path[-1] = (14, 10)  # внешняя мутация входного списка не меняет принятую команду
    b.update(.05)
    assert p.pos == (3, 3)
    assert p.moved and not p.acted
    assert not b.do_move(p, [(3, 3), (2, 3)])
    assert b.do_defend(p)
    assert not b.do_defend(p)


def test_reject_friendly_fire_wrong_side_foreign_unit_and_out_of_range(battlefield):
    b, p, ally, enemy, other = battlefield
    outsider = Unit(999, TYPES["recruit"], "player", (2, 3), "Чужой")
    before = snapshot(b)
    assert not b.do_attack(p, ally)
    assert not b.do_attack(p, p)
    assert not b.do_attack(p, enemy)
    assert not b.do_attack(enemy, p)
    assert not b.do_defend(enemy)
    assert not b.do_move(enemy, [(4, 4), (5, 4)])
    assert not b.do_defend(outsider)
    assert not b.do_attack(p, outsider)
    assert snapshot(b) == before


def test_last_miss_ends_player_phase(battlefield, monkeypatch):
    b, p, ally, enemy, _ = battlefield
    enemy.pos = (2, 3)
    ally.acted = ally.moved = True
    monkeypatch.setattr(b.rng, "randint", lambda low, high: 100)
    hp = enemy.hp
    assert b.do_attack(p, enemy)
    b.update(.05)
    assert enemy.hp == hp
    assert b._pending_end
    b.update(.05)
    assert b.phase == "enemy"
    assert not b._pending_end


def test_nonfinal_miss_selects_ready_fighter(battlefield, monkeypatch):
    b, p, ally, enemy, _ = battlefield
    enemy.pos = (2, 3)
    monkeypatch.setattr(b.rng, "randint", lambda low, high: 100)
    assert b.do_attack(p, enemy)
    b.update(.05)
    assert b.selected is ally
    assert b.phase == "player"
    assert not b._pending_end


def test_defense_lasts_through_opponent_phase_for_both_sides(battlefield):
    b, p, ally, enemy, other = battlefield
    assert b.do_defend(p)
    assert b.end_player_phase()
    assert p.defending
    b.timer = 0
    assert b.do_defend(enemy)
    assert b.do_defend(other)
    b.update(.05)  # начало фазы игрока
    assert b.phase == "player" and b.round == 2
    assert not p.defending and not p.acted and not p.moved
    assert enemy.defending and enemy.acted
    b.timer = 0
    assert b.end_player_phase()
    assert not enemy.defending and not enemy.acted and not enemy.moved


def test_game_over_rejects_commands(battlefield):
    b, p, ally, enemy, other = battlefield
    for u in (enemy, other):
        u.take_damage(u.hp)
    b.check_end()
    assert b.result == "win"
    assert not b.do_defend(p)
    assert not b.do_move(p, [(2, 4), (2, 3)])
    assert not b.end_player_phase()


@pytest.mark.parametrize("side", [True, False])
def test_spawn_capacity(side):
    maximum = C.MAP_ROWS * 2
    assert len(set(Battle._spawn(maximum, side))) == maximum
    with pytest.raises(ValueError):
        Battle._spawn(maximum + 1, side)


def test_dead_unit_has_zero_hp():
    for u in (Unit(1, TYPES["recruit"], "player", (1, 1), "A", hp=0),
              Unit(2, TYPES["recruit"], "player", (1, 1), "B", alive=False)):
        assert not u.alive and u.hp == 0
        assert not u.take_damage(5)
    assert Unit(3, TYPES["recruit"], "player", (1, 1), "C").hp == TYPES["recruit"].hp


def test_duplicate_or_missing_spawn_rejected(battlefield):
    b, *_ = battlefield
    with pytest.raises(ValueError):
        make_side("player", ["recruit"] * 2, [(0, 0)], b.rng)
    with pytest.raises(ValueError):
        make_side("player", ["recruit"] * 2, [(0, 0)] * 2, b.rng)


@pytest.mark.parametrize("seed", [0, 11, 42])
def test_auto_battle_finishes_and_preserves_invariants(seed):
    b = Battle(seed=seed, auto_player=True, speed=500)
    for _ in range(60000):
        b.update(.05)
        if b.anim is None:
            alive = [u for u in b.units if u.active]
            assert len({u.pos for u in alive}) == len(alive)
            assert all(b.map.passable(u.pos) for u in alive)
        assert all((u.hp > 0) == u.alive and 0 <= u.hp <= u.max_hp for u in b.units)
        assert all(-3 <= u.morale <= 1 and 0 <= u.body_armor <= u.loadout.body
                   and 0 <= u.head_armor <= u.loadout.head and (not u.escaped or u.alive) for u in b.units)
        if b.result is not None:
            break
    assert b.result in ("win", "lose")
