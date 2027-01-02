from godot_bridge import Session
from hexmap import TERRAINS
import morale


def command(s, op, **kwargs):
    return s.command({"protocol": 1, "op": op, **kwargs})


def ready(s):
    for _ in range(200):
        state = command(s, "tick")["state"]
        if state["ready"]:
            return state
    raise AssertionError("core did not reach ready")


def test_terrain_data_exactly_matches_authoritative_catalog():
    s = Session()
    rules = command(s, "new")["state"]["terrain_rules"]
    for key, t in TERRAINS.items():
        assert rules[key] == dict(name=t.name, cost=t.move_cost, defense=t.def_bonus,
                                  attack=t.atk_bonus, passable=t.passable,
                                  blocks_sight=t.blocks_sight)


def arrange_attack(s):
    command(s, "new", seed=42)
    b = s.battle
    a, d = b.units[0], b.units[5]
    a.pos, d.pos = (6, 4), (7, 4)
    b.selected = a
    b.timer = 0
    return b, a, d


def test_real_hit_packet_contains_exact_damage_and_only_once():
    s = Session()
    b, a, d = arrange_attack(s)
    starting_hp, starting_armor = d.hp, d.head_armor
    b.rng.randint = lambda lo, hi: lo
    first = command(s, "attack", uid=d.uid)["state"]["fx"]
    assert first[0]["kind"] == "swing"
    seen = []
    for _ in range(30):
        result = command(s, "tick")["state"]
        seen += result["fx"]
        if result["ready"]:
            break
    impact = next(e for e in seen if e["kind"] == "crit")
    assert impact["seq"] > first[0]["seq"]
    assert impact["actor"] == a.uid and impact["target"] == d.uid
    assert impact["hex"] == list(d.pos)
    assert impact["critical"] and not impact["reaction"]
    assert impact["damage"] == starting_hp - d.hp
    assert impact["armor_damage"] == starting_armor - d.head_armor
    assert impact["location"] == "head"
    assert impact["armor_broken"] == (d.head_armor == 0 and impact["armor_damage"] > 0)
    assert command(s, "state")["state"]["fx"] == []


def test_miss_has_no_damage_no_armor_break_and_monotonic_id():
    s = Session()
    b, a, d = arrange_attack(s)
    b.rng.randint = lambda lo, hi: hi
    before = d.hp, d.head_armor, d.body_armor
    first = command(s, "attack", uid=d.uid)["state"]["fx"][0]
    impact = None
    for _ in range(20):
        packet = command(s, "tick")["state"]["fx"]
        impact = next((e for e in packet if e["kind"] == "miss"), impact)
    assert impact and impact["seq"] > first["seq"]
    assert impact["damage"] == impact["armor_damage"] == 0
    assert not impact["armor_broken"] and not impact["critical"]
    assert (d.hp, d.head_armor, d.body_armor) == before


def test_guard_move_payload_and_morale_use_real_unit_ids():
    s = Session()
    command(s, "new")
    state = ready(s)
    selected = state["selected"]
    actor = s.battle.selected
    goal = state["reachable"][0]["hex"]
    moved = command(s, "move", hex=goal)["state"]["fx"]
    assert moved[0]["kind"] == "step" and moved[0]["actor"] == selected
    ready(s)
    guard = command(s, "defend")["state"]["fx"]
    assert guard[0]["kind"] == "guard" and guard[0]["hex"] == goal
    morale.shift(s.battle, actor, -3)
    events = s.snapshot()["fx"]
    e = next(e for e in events if e["kind"] == "panic")
    assert e["morale"] == -3 and e["actor"] == actor.uid and e["hex"] == goal
    assert e["seq"] > guard[0]["seq"]
